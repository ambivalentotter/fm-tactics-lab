"""The EXE is the compiled shell plus the payload: the same files give the same payload, only changed Rust sources compile."""
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import shell


class ShellTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def write(self, name, content):
        path = self.root/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def test_an_unchanged_source_keeps_its_time_in_a_new_checkout(self):
        for name in ('tauri/src/main.rs', 'tauri/src/old.rs', 'assets/app-icon.ico'):
            self.write(f'tree/{name}', name.encode())
        tree, stage = self.root/'tree', self.root/'stage'
        shell.copy_sources(stage, tree)
        generated = self.write('stage/tauri/gen/schema.json', b'made by the build')
        os.utime(stage/'tauri/src/main.rs', (1, 1))
        self.write('tree/tauri/src/main.rs', b'tauri/src/main.rs')
        (tree/'tauri/src/old.rs').unlink()
        self.write('tree/assets/app-icon.ico', b'changed')
        shell.copy_sources(stage, tree)
        self.assertEqual((stage/'tauri/src/main.rs').stat().st_mtime, 1)
        self.assertFalse((stage/'tauri/src/old.rs').exists())
        self.assertEqual((stage/'assets/app-icon.ico').read_bytes(), b'changed')
        self.assertTrue(generated.is_file())
        self.assertEqual(list((stage/'tauri/capabilities').iterdir()), [])

    def test_payload_depends_on_the_contents_only_and_a_spoiled_cache_is_refused(self):
        parts = {'python/a.dll': self.write('a', b'a' * 5000), 'engine/b.exe': self.write('b', b'b' * 5000)}
        sources = {'source/page.js': self.write('page', b'let a')}
        payloads = [self.root/f'{index}.zip' for index in range(4)]
        shell.write_payload(payloads[0], parts, sources, self.root)
        os.utime(parts['python/a.dll'], (10 ** 9, 10 ** 9))
        shell.write_payload(payloads[1], parts, sources, self.root)
        self.assertEqual(payloads[0].read_bytes(), payloads[1].read_bytes())
        packed, = self.root.glob('parts-*')
        sources['source/page.js'].write_bytes(b'let b')
        shell.write_payload(payloads[2], parts, sources, self.root)
        with zipfile.ZipFile(payloads[2]) as archive:
            self.assertEqual(archive.namelist(), ['engine/b.exe', 'python/a.dll', 'source/page.js'])
            self.assertEqual(archive.read('source/page.js'), b'let b')
        with zipfile.ZipFile(packed, 'w') as archive:
            archive.writestr('engine/b.exe', b'b' * 5000)
            archive.writestr('python/a.dll', b'x' * 5000)
        with self.assertRaises(SystemExit):
            shell.write_payload(payloads[3], parts, sources, self.root)
        self.assertFalse(packed.exists())

    def test_a_changed_part_gets_a_new_cache(self):
        parts = {'python/a.dll': self.write('a', b'old')}
        shell.write_payload(self.root/'1.zip', parts, {}, self.root)
        parts['python/a.dll'].write_bytes(b'new')
        shell.write_payload(self.root/'2.zip', parts, {}, self.root)
        self.assertEqual(len(list(self.root.glob('parts-*'))), 1)
        with zipfile.ZipFile(self.root/'2.zip') as archive:
            self.assertEqual(archive.read('python/a.dll'), b'new')

    def test_the_exe_holds_the_payload(self):
        payload, exe = self.write('payload.zip', os.urandom(300_001)), self.root/'out/lab.exe'
        receipt = shell.write_exe(Path(sys.executable), payload, exe)
        self.assertEqual(shell.read_payload(exe), payload.read_bytes())
        self.assertEqual(receipt['bytes'], exe.stat().st_size)
        self.assertEqual([path.name for path in exe.parent.iterdir()], ['lab.exe'])

    def test_the_page_has_no_inline_script(self):
        """The window's policy allows scripts from files only; nothing adds hashes for others."""
        page = (ROOT/'src/tactics_ui/index.html').read_text('utf8')
        self.assertEqual([tag for tag in re.findall(r'<script[^>]*>', page) if 'src=' not in tag], [])
        self.assertNotRegex(page, r'<style|\son\w+=')


if __name__ == '__main__':
    unittest.main()
