"""Why the data folder cannot be changed now: packing is named only if nothing else is in the way."""
import ast
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
import unittest
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]


def answer(packing=False, asked=False, reading=False, reading_real=False, experiments=()):
    """What the server itself says; it cannot be imported without the game's files."""
    tree = ast.parse((ROOT/'src/fm27_tactics_server.py').read_text('utf8'))
    get = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == 'get')
    names = {'urlparse': urlparse, 'LOCK': nullcontext(), 'PACKING': SimpleNamespace(busy=lambda: packing, status=lambda: {'active': True} if asked else None),
             'SAVE_LIBRARY': SimpleNamespace(active=reading, real_active=reading_real),
             'POOL': SimpleNamespace(clashing=lambda: list(experiments))}
    exec(compile(ast.Module(body=[get], type_ignores=[]), '<get>', 'exec'), names)
    return names['get'](SimpleNamespace(path='/api/desktop-idle', send=lambda value: value))


class DataFolderReasonTests(unittest.TestCase):
    def test_packing_is_the_reason_only_if_it_is_the_only_one(self):
        self.assertEqual(answer(), {'idle': True, 'packing': False, 'stoppable': False})
        self.assertEqual(answer(packing=True), {'idle': False, 'packing': True, 'stoppable': False})
        # Started by hand, it has a Stop button.
        self.assertEqual(answer(packing=True, asked=True), {'idle': False, 'packing': True, 'stoppable': True})
        self.assertEqual(answer(packing=True, asked=True, experiments=['job']), {'idle': False, 'packing': False, 'stoppable': False})
        # The logs of a running experiment are packed too: then the matches are what to wait for.
        self.assertEqual(answer(packing=True, experiments=['job']), {'idle': False, 'packing': False, 'stoppable': False})
        self.assertEqual(answer(packing=True, reading=True), {'idle': False, 'packing': False, 'stoppable': False})
        self.assertEqual(answer(reading_real=True), {'idle': False, 'packing': False, 'stoppable': False})

    def test_the_app_says_so_in_both_languages(self):
        app = (ROOT/'tauri/src/main.rs').read_text('utf8')
        for part in ('["stoppable"]', '“停止”', 'press Stop', '["packing"]', '"正在压缩实验，请等待完成后再更改数据目录。"',
                     '"Experiments are being compressed. Wait for this to finish before changing the data folder."'):
            self.assertTrue(part in app, part)


if __name__ == '__main__':
    unittest.main()
