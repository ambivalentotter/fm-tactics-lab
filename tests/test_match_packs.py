"""Tests for match_packs.py. Made-up files only."""
import builtins
import errno
import hashlib
import os
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import match_packs as mp

MARK = '{"released":true,"exit_code":0,"index":%d,"pid":77}\n'


def log(seed, lines=60):
    rng = random.Random(seed)
    return ''.join(f'{{"event":"phase_cell_observation","seed":{seed},"player":{i % 22},"x":{rng.random():.6f},"name":"Müller 王"}}\n'
                   for i in range(lines)).encode('utf8')


def experiment(root, matches=70, sessions=2):
    root.mkdir(parents=True)
    rng = random.Random(1)
    content = {}
    for i in range(matches):
        name = f'{i:04}_基准 Ä_seed_{i}.jsonl' if i % 7 == 0 else f'{i:04}_T0-0_seed_{i}{".resume1" if i % 5 == 0 else ""}.jsonl'
        content[name] = log(i)
        content[name + '.worker_done'] = (MARK % i).encode()
    base = rng.randbytes(9000)
    for i in range(5):
        content[f'T{i}-0.bin'] = base + bytes([i])
        content[f'T{i}-0.json'] = b'{"tactic":%d}' % i
        content[f'T{i}-0.phases.json'] = b'{"phases":%d}' % i
    for i in range(sessions):
        s = f'worker_sessions/{i:032x}/'
        content.update({s + 'manifest.txt': b'FM27DW2\n64\n', s + 'session.jsonl': b'{}\n', s + 'startup_receipt.json': b'{"a":1}'})
        content[s + ('failure.json' if i % 2 else 'lifetime.json')] = b'{}'
    content['worker_sessions/' + 'f' * 32 + '/manifest.txt'] = b'still running'
    content.update({'experiment.json': b'{}', 'matches.log': b'x' * 50, 'provenance.json': b'{}', 'summary.json': b'{}'})
    for number, (name, data) in enumerate(content.items()):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        os.utime(path, ns=(1_798_000_000_123_456_700 + number * 1_000_000_100,) * 2)
    return root


def state(root):
    """{name: (bytes, mtime)} of everything outside packs/."""
    return {n: ((root / n).read_bytes(), s.st_mtime_ns) for n, s in mp.loose_files(root).items()}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='match-packs-'))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / 'run'

    def everything_there(self, before):
        """Each file is loose or in a pack, with the right bytes, whatever state the packing is in."""
        for name, (data, _) in before.items():
            self.assertEqual(mp.read(self.root, name), data, name)

    def restored(self, before):
        self.assertEqual(mp.unpack(self.root), [])
        self.assertEqual(state(self.root), before)
        self.assertFalse((self.root / 'packs').exists())


class RoundTrip(Base):
    def test_experiment(self):
        before = state(experiment(self.root))
        self.assertEqual(mp.pack_experiment(self.root), [])
        loose = set(mp.loose_files(self.root))
        self.assertEqual({n for n in before if n not in loose}, {n for n in before if mp.kind(n) and 'ffff' not in n})
        self.everything_there(before)
        places = mp.index(self.root)
        self.assertEqual(places.damaged, [])
        for name in set(before) - loose:
            self.assertTrue(mp.exists(self.root, name))
            self.assertEqual(places.files[name].sha256, hashlib.sha256(before[name][0]).hexdigest())
        for pack in mp.packs(self.root):
            self.assertEqual(mp.read_all(pack), {n: before[n][0] for n, _ in mp.check(pack)})
        again = [p.name for p in mp.packs(self.root)]
        self.assertEqual(mp.pack_experiment(self.root), [])
        self.assertEqual([p.name for p in mp.packs(self.root)], again)
        self.restored(before)

    def test_unusual_names_and_sizes(self):
        self.root.mkdir()
        names = {'leer.bin': b'', ' führend.bin': b'\0', "a'b%20&;,=+[]{}~`!@#$^().bin": b'\r\n\x1a\r', 'e\u0301.bin': b'1', '\u00e9.bin': b'2',
                 '\U0001f600.bin': b'3', '\ud800 lone.bin': b'4', 'x' * 180 + '.bin': b'5', 'RTL\u202egnp.bin': b'6', '.bin': b'7',
                 'sub/ä/deep.bin': b'8', 'a.b.c.partial': b'9', 'packs2/x.bin': b'10', 'x.packs': b''}
        for name, data in names.items():
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_bytes(data)
            os.utime(self.root / name, ns=(1_234_567_891, 123_456_700))
        before = state(self.root)
        self.assertEqual(set(before), set(names))
        pack = mp.write(self.root, names)
        self.assertEqual(mp.remove_loose(self.root, pack), (list(names), []))
        self.assertEqual(state(self.root), {})
        self.everything_there(before)
        self.restored(before)

    def test_only_empty_files(self):
        self.root.mkdir()
        for i in range(3):
            (self.root / f'{i}.bin').touch()
        before = state(self.root)
        self.assertEqual(mp.pack_experiment(self.root), [])
        self.everything_there(before)
        self.restored(before)

    def test_large_and_incompressible(self):
        self.root.mkdir()
        rng = random.Random(3)
        (self.root / 'a_seed_1.jsonl').write_bytes(b'0' * 70_000_000 + b'end')
        with open(self.root / 'b_seed_2.jsonl', 'wb') as out:
            for _ in range(20):
                out.write(rng.randbytes(1 << 20))
        (self.root / 'c_seed_3.jsonl').write_bytes(b'')
        (self.root / 'd_seed_4.jsonl').write_bytes(rng.randbytes(1 << 20))
        before = state(self.root)
        self.assertEqual(mp.pack_experiment(self.root), [])
        self.assertEqual(len(mp.packs(self.root)), 2)
        self.everything_there(before)
        self.restored(before)

    def test_names_that_lead_elsewhere(self):
        self.root.mkdir()
        for name in ('../x', '/x', 'C:/x', 'C:x', 'a/../b', 'a//b', './a', 'a\\b', '', 'packs/x', 'PACKS/x' if mp.WINDOWS else 'packs/y', 'a:stream', 'a\0b'):
            with self.assertRaises(ValueError, msg=name):
                mp.write(self.root, [name])
            with self.assertRaises(ValueError, msg=name):
                mp.read(self.root, name)
        self.assertFalse((self.root / 'packs').exists())


class Refusals(Base):
    def setUp(self):
        super().setUp()
        self.before = state(experiment(self.root, 4))
        self.logs = sorted(n for n in self.before if n.endswith('.jsonl') and '/' not in n)

    def test_recorded_hash(self):
        good = {n: hashlib.sha256(self.before[n][0]).hexdigest() for n in self.logs}
        with self.assertRaises(mp.Changed):
            mp.write(self.root, self.logs, dict(good, **{self.logs[2]: '0' * 64}))
        self.assertEqual(os.listdir(self.root / 'packs'), [mp.LOCK])
        mp.write(self.root, self.logs, good)
        self.assertEqual(state(self.root), self.before)

    def test_already_packed(self):
        mp.write(self.root, self.logs)
        with self.assertRaises(mp.AlreadyPacked):
            mp.write(self.root, self.logs[:1])
        with self.assertRaises(ValueError):
            mp.write(self.root, [self.logs[0], self.logs[0]])

    def test_changed_after_packing(self):
        pack = mp.write(self.root, self.logs)
        a, b, c = (self.root / n for n in self.logs[:3])
        a.write_bytes(b'new' + self.before[self.logs[0]][0][3:])
        os.utime(a, ns=(self.before[self.logs[0]][1],) * 2)      # same length, same time, other bytes
        with open(b, 'ab') as out:
            out.write(b'more')
        os.utime(c, ns=(1, 1000))
        removed, kept = mp.remove_loose(self.root, pack)
        self.assertEqual({n for n, _ in kept}, set(self.logs[:3]))
        self.assertEqual(removed, self.logs[3:])
        self.assertTrue(mp.read(self.root, self.logs[0]).startswith(b'new'))
        kept = [a.read_bytes(), b.read_bytes()]
        self.assertNotEqual(mp.unpack(self.root), [])            # never overwrites, keeps the pack
        self.assertEqual([a.read_bytes(), b.read_bytes()], kept)
        self.assertEqual(mp.packs(self.root), [pack])

    def test_changes_while_packing(self):
        victim = self.root / self.logs[1]
        real = mp.lzma.LZMACompressor
        with mock.patch.object(mp.lzma, 'LZMACompressor') as fake:
            packer = real(mp.lzma.FORMAT_XZ, check=mp.lzma.CHECK_NONE, preset=3)
            count = iter(range(100))

            def compress(piece):
                if next(count) == 1:
                    with open(victim, 'ab') as out:
                        out.write(b'x')
                return packer.compress(piece)
            fake.return_value = mock.Mock(compress=compress, flush=packer.flush)
            with self.assertRaises(mp.Changed):
                mp.write(self.root, self.logs)
        self.assertEqual(os.listdir(self.root / 'packs'), [mp.LOCK])

    @unittest.skipUnless(mp.WINDOWS, 'Windows locks')
    def test_locked_files(self):
        pack = mp.write(self.root, self.logs)
        with open(self.root / self.logs[0], 'rb'):
            removed, kept = mp.remove_loose(self.root, pack)
            self.assertEqual([n for n, _ in kept], [self.logs[0]])
        os.chmod(self.root / self.logs[0], 0o444)
        self.assertEqual(len(mp.remove_loose(self.root, pack).kept), 1)
        os.chmod(self.root / self.logs[0], 0o666)
        self.assertEqual(mp.remove_loose(self.root, pack), ([self.logs[0]], []))
        self.restored(self.before)

    @unittest.skipUnless(mp.WINDOWS, 'Windows locks')
    def test_nobody_writes_while_it_is_compared(self):
        pack = mp.write(self.root, self.logs)
        with mp._held(self.root / self.logs[0]) as (stream, delete):
            with self.assertRaises(PermissionError):
                open(self.root / self.logs[0], 'ab')
            self.assertEqual(mp.read(self.root, self.logs[0]), self.before[self.logs[0]][0])  # read from the pack meanwhile
        self.assertTrue((self.root / self.logs[0]).exists())
        self.assertTrue(pack.exists())

    def test_full_disk(self):
        real = open
        for limit in (0, 500, 4000):
            def limited(path, mode='r', *a, **k):
                stream = real(path, mode, *a, **k)
                if 'x' not in mode:
                    return stream
                wrapper, left = mock.MagicMock(wraps=stream), [limit]

                def write(data):
                    left[0] -= len(data)
                    if left[0] < 0:
                        raise OSError(errno.ENOSPC, 'disk full')
                    return stream.write(data)
                wrapper.write = write
                wrapper.__enter__.return_value = wrapper
                wrapper.__exit__.side_effect = lambda *e: stream.close()
                return wrapper
            with mock.patch.object(builtins, 'open', limited), self.assertRaises(OSError):
                mp.pack_experiment(self.root)
            self.assertFalse([n for n in os.listdir(self.root / 'packs') if n.endswith('.partial')])
            self.everything_there(self.before)
            self.restored(self.before)
        mp.pack_experiment(self.root)
        packed = [p.read_bytes() for p in mp.packs(self.root)]
        with mock.patch.object(builtins, 'open', limited):
            self.assertNotEqual(mp.unpack(self.root), [])
        self.everything_there(self.before)
        self.assertTrue(set(p.read_bytes() for p in mp.packs(self.root)) <= set(packed))
        self.restored(self.before)

    def test_disk_returns_other_bytes(self):
        real = os.fsync

        def fsync(number):
            real(number)
            os.lseek(number, 200, 0)
            os.write(number, b'\xff\x00\xff')
        with mock.patch.object(mp.os, 'fsync', fsync):
            self.assertEqual({n for n, _ in mp.pack_experiment(self.root)}, {n for n in self.before if mp.kind(n) and 'ffff' not in n})
        self.assertEqual(mp.packs(self.root), [])
        self.assertEqual(state(self.root), self.before)

    def test_cancel(self):
        for steps in range(0, 60, 3):
            count = iter(range(10000))
            try:
                mp.pack_experiment(self.root, cancelled=lambda: next(count) >= steps)
            except mp.Cancelled:
                pass
            self.assertFalse([n for n in os.listdir(self.root / 'packs') if n.endswith('.partial')])
            self.everything_there(self.before)
        mp.pack_experiment(self.root)
        self.restored(self.before)


class Damage(Base):
    def setUp(self):
        super().setUp()
        self.before = state(experiment(self.root, 6))
        mp.pack_experiment(self.root)
        self.pack = next(p for p in mp.packs(self.root) if any(e.name.endswith('.worker_done') for e in mp.header(p).entries))
        self.names = [e.name for e in mp.header(self.pack).entries]
        self.whole = self.pack.read_bytes()

    def unharmed(self):
        """Nothing wrong is ever returned, and files outside this pack are not concerned."""
        for name, (data, _) in self.before.items():
            try:
                self.assertEqual(mp.read(self.root, name), data)
            except mp.PackDamaged:
                self.assertIn(name, self.names)

    def test_every_byte_matters(self):
        size = len(self.whole)
        places = {*range(0, mp.PREFIX_SIZE, 3), *range(mp.PREFIX_SIZE, size, max(1, size // 60)), size - 1}
        for place in sorted(places):
            damaged = bytearray(self.whole)
            damaged[place] ^= 0x10
            self.pack.write_bytes(damaged)
            os.utime(self.pack, ns=(place + 1, (place + 1) * 1000))
            with self.assertRaises(mp.PackError, msg=place):
                mp.verify(self.pack)
            for name in self.names:
                (self.root / name).write_bytes(self.before[name][0])
                os.utime(self.root / name, ns=(self.before[name][1],) * 2)
            with self.assertRaises(mp.PackError, msg=place):
                mp.remove_loose(self.root, self.pack)
            for name in self.names:
                self.assertTrue((self.root / name).exists())
                os.remove(self.root / name)
            self.unharmed()

    def test_cut_off(self):
        for size in {0, 1, 50, mp.PREFIX_SIZE - 1, mp.PREFIX_SIZE, mp.PREFIX_SIZE + 1, len(self.whole) // 2, len(self.whole) - 1}:
            self.pack.write_bytes(self.whole[:size])
            with self.assertRaises(mp.PackError):
                mp.verify(self.pack)
            self.assertEqual([p for p, _ in mp.index(self.root).damaged], [self.pack])
            self.unharmed()
            with self.assertRaises(mp.PackDamaged):
                mp.read(self.root, self.names[0])
        self.pack.write_bytes(self.whole + b'x')
        with self.assertRaises(mp.PackError):
            mp.verify(self.pack)

    def test_salvage_and_unpack(self):
        damaged = bytearray(self.whole)
        damaged[mp.PREFIX_SIZE + mp.header(self.pack).data_length * 2 // 3] ^= 1
        self.pack.write_bytes(damaged)
        found = mp.salvage(self.pack)
        self.assertTrue(found)
        for name, data in found.items():
            self.assertEqual(data, self.before[name][0])
        self.assertTrue(mp.unpack(self.root))
        self.assertEqual(mp.packs(self.root), [self.pack])     # the others were restored and are gone
        for name, value in state(self.root).items():
            self.assertEqual(value, self.before[name])
        self.assertTrue(set(self.before) - set(state(self.root)) < set(self.names))

    def test_newer_format(self):
        prefix = bytearray(self.whole[:mp.PREFIX.size])
        prefix[8] = 2
        self.pack.write_bytes(prefix + hashlib.sha256(prefix).digest() + self.whole[mp.PREFIX_SIZE:])
        with self.assertRaisesRegex(mp.PackError, 'newer version'):
            mp.verify(self.pack)


class OddFolders(Base):
    def test_a_stop_between_the_packs_of_sessions(self):
        before = state(experiment(self.root, 2, 60))
        sessions = [n for n in before if mp.kind(n) == 'sessions' and 'ffff' not in n]
        first = next(g for g in mp.groups(mp.loose_files(self.root)) if g[0] in sessions)
        self.assertLess(len(first), len(sessions))
        mp.remove_loose(self.root, mp.write(self.root, first))
        self.assertEqual(mp.pack_experiment(self.root), [])
        self.assertFalse(set(sessions) & set(mp.loose_files(self.root)))
        self.restored(before)

    def test_one_bad_pack_or_file_does_not_stop_the_rest(self):
        before = state(experiment(self.root, 6))
        bad = mp.write(self.root, ['T0-0.bin', 'T1-0.bin'])
        whole = bad.read_bytes()
        bad.write_bytes(whole[:-9])
        (self.root / 'packs/000009-aaaaaaaa.fm27pack').mkdir()
        kept = mp.pack_experiment(self.root)
        self.assertEqual({Path(n).name for n, _ in kept}, {bad.name, '000009-aaaaaaaa.fm27pack'})
        self.assertGreater(len(mp.packs(self.root)), 3)
        self.everything_there(before)
        self.assertTrue(mp.unpack(self.root))
        self.assertEqual(state(self.root), before)
        with self.assertRaises(mp.PackDamaged):
            mp.exists(self.root, 'never there.bin')

    @unittest.skipUnless(mp.WINDOWS, 'Windows locks')
    def test_a_file_that_cannot_be_read_stays_alone(self):
        before = state(experiment(self.root, 6))
        victim = next(n for n in before if n.endswith('_seed_3.jsonl'))
        with mp._held(self.root / victim):
            self.assertEqual({n for n, _ in mp.pack_experiment(self.root)}, {victim})
            self.assertFalse(set(mp.loose_files(self.root)) & {n for n in before if n.endswith('_seed_2.jsonl')})
        self.assertEqual(mp.pack_experiment(self.root), [])
        self.restored(before)

    def test_nothing_to_pack(self):
        self.root.mkdir()
        (self.root / 'summary.json').write_bytes(b'{}')
        self.assertEqual(mp.pack_experiment(self.root), [])
        self.assertEqual(os.listdir(self.root), ['summary.json'])

    def test_a_pack_that_goes_while_it_is_read(self):
        before = state(experiment(self.root, 2))
        mp.pack_experiment(self.root)
        real, name = mp.read_packed, 'T0-0.bin'

        def gone(pack, wanted):
            with mock.patch.object(mp, 'read_packed', real):
                mp.unpack(self.root)
            raise PermissionError('being deleted')
        with mock.patch.object(mp, 'read_packed', gone):
            self.assertEqual(mp.read(self.root, name), before[name][0])

    def test_a_name_that_cannot_be_created(self):
        before = state(experiment(self.root, 3))
        mp.pack_experiment(self.root)
        real = os.rename

        def rename(a, b):
            if str(b).endswith('T1-0.bin'):
                raise OSError('no')
            real(a, b)
        with mock.patch.object(mp.os, 'rename', rename):
            self.assertEqual([n for n, _ in mp.unpack(self.root)], ['T1-0.bin'])
        self.assertEqual(set(before) - set(state(self.root)), {'T1-0.bin'})
        self.restored(before)

    @unittest.skipUnless(mp.WINDOWS, 'junctions')
    def test_links_are_not_followed(self):
        outside = self.tmp / 'outside'
        outside.mkdir()
        (outside / 'manifest.txt').write_bytes(b'other')
        (outside / 'lifetime.json').write_bytes(b'{}')
        before = state(experiment(self.root, 2))
        import _winapi
        _winapi.CreateJunction(str(outside), str(self.root / 'worker_sessions/link'))
        _winapi.CreateJunction(str(self.root), str(self.root / 'worker_sessions/loop'))
        self.assertEqual(mp.pack_experiment(self.root), [])
        self.assertEqual((outside / 'manifest.txt').read_bytes(), b'other')
        self.restored(before)

    def test_files_of_others_in_packs(self):
        before = state(experiment(self.root, 2))
        mp.pack_experiment(self.root)
        (self.root / 'packs/my notes.partial').write_bytes(b'mine')
        (self.root / 'packs' / ('0' * 32 + '.partial')).write_bytes(b'left over')
        mp.clean(self.root)
        self.assertEqual(mp.unpack(self.root), [])
        self.assertEqual(state(self.root), before)
        self.assertIn('my notes.partial', os.listdir(self.root / 'packs'))
        self.assertNotIn('0' * 32 + '.partial', os.listdir(self.root / 'packs'))

    def test_command_on_the_wrong_folder(self):
        experiment(self.root, 2)
        for command in ('list', 'verify', 'unpack'):
            self.assertEqual(mp.main([command, str(self.root)]), 1)
            self.assertEqual(mp.main([command, str(self.tmp / 'missing')]), 1)
        self.assertFalse((self.root / 'packs').exists())


KILLER = '''
import os,sys
sys.path.insert(0,sys.argv[1])
import match_packs as mp
left=int(sys.argv[4])
def local(frame,event,arg):
    global left
    if event=='line':
        left-=1
        if left==0:os._exit(9)
    return local
sys.settrace(lambda frame,event,arg:local if frame.f_code.co_filename.endswith('match_packs.py') else None)
getattr(mp,sys.argv[2])(sys.argv[3])
sys.settrace(None);print(int(sys.argv[4])-left)
'''


class Killed(Base):
    """The process ends at many different lines of the module, without any clean-up."""
    def run_killed(self, action, line):
        done = subprocess.run([sys.executable, '-B', '-c', KILLER, str(Path(mp.__file__).parent), action, str(self.root), str(line)],
                              capture_output=True, text=True)
        self.assertIn(done.returncode, (0, 9), done.stderr)
        return int(done.stdout) if done.returncode == 0 else None

    def killed_everywhere(self, action, prepare, points):
        source = experiment(self.tmp / 'source', 3, 1)
        before = state(source)
        shutil.copytree(source, self.root)
        prepare(self.root)
        lines = self.run_killed(action, 10**9)
        for line in sorted(random.Random(5).sample(range(1, lines), min(points, lines - 1))):
            shutil.rmtree(self.root)
            shutil.copytree(source, self.root)
            prepare(self.root)
            self.run_killed(action, line)
            self.everything_there(before)
            getattr(mp, action)(self.root)          # the next start finishes it
            self.everything_there(before)
            self.assertFalse(list(self.root.rglob('*.partial')))
            self.restored(before)

    def test_while_packing(self):
        self.killed_everywhere('pack_experiment', lambda root: None, int(os.environ.get('KILL_POINTS', 20)))

    def test_while_unpacking(self):
        self.killed_everywhere('unpack', mp.pack_experiment, int(os.environ.get('KILL_POINTS', 20)))


class TogetherAndAlone(Base):
    def test_two_packers(self):
        before = state(experiment(self.root, 130))
        errors = []

        def work():
            for _ in range(3):
                try:
                    mp.pack_experiment(self.root)
                except (mp.PackError, OSError):
                    pass                              # the other one was quicker
                except BaseException as error:
                    errors.append(error)
        threads = [threading.Thread(target=work) for _ in range(2)]
        for t in threads:
            t.start()
        while any(t.is_alive() for t in threads):
            self.everything_there(before)
        self.assertEqual(errors, [])
        mp.pack_experiment(self.root)
        self.everything_there(before)
        self.restored(before)

    def test_packing_and_unpacking_at_once(self):
        before = state(experiment(self.root, 12))
        errors = []

        def work(action):
            for _ in range(15):
                try:
                    action(self.root)
                except (mp.PackError, OSError):
                    pass
                except BaseException as error:
                    errors.append(error)
        threads = [threading.Thread(target=work, args=(a,)) for a in (mp.pack_experiment, mp.unpack)]
        for t in threads:
            t.start()
        while any(t.is_alive() for t in threads):
            self.everything_there(before)
        self.assertEqual(errors, [])
        self.restored(before)

    def test_one_at_a_time(self):
        before = state(experiment(self.root, 3))
        pack = mp.write(self.root, ['T0-0.bin'])
        with mp._alone(self.root):
            for action in (lambda: mp.write(self.root, ['T1-0.bin']), lambda: mp.remove_loose(self.root, pack),
                           lambda: mp.unpack(self.root), lambda: mp.pack_experiment(self.root)):
                with self.assertRaises(mp.Busy):
                    action()
            self.assertEqual(mp.main(['unpack', str(self.root)]), 1)
            self.everything_there(before)
        self.restored(before)

    def test_command_beside_the_packs(self):
        before = state(experiment(self.root, 5))
        mp.pack_experiment(self.root)
        shutil.copy(mp.__file__, self.root / 'packs/unpack.py')
        for command in ('list', 'verify'):
            self.assertEqual(subprocess.run([sys.executable, mp.__file__, command, str(self.root)], capture_output=True).returncode, 0)
        done = subprocess.run([sys.executable, str(self.root / 'packs/unpack.py')], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(state(self.root), before)
        self.assertFalse((self.root / 'packs').exists())

    def test_read_with_plain_xz(self):
        """The data can be read without this module: skip 128 bytes, unpack as xz."""
        import lzma
        experiment(self.root, 3)
        mp.pack_experiment(self.root)
        for pack in mp.packs(self.root):
            data = lzma.LZMADecompressor().decompress(pack.read_bytes()[128:])
            self.assertEqual(data, b''.join(mp.read_all(pack).values()))


if __name__ == '__main__':
    unittest.main()
