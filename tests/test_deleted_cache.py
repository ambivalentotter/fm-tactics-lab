"""Deleting an experiment also removes what was prepared from it for the results of all experiments."""
import ast
from contextlib import nullcontext
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import source_path  # noqa: F401  (src and a place for the engine, which no test starts)
import desktop_combined_results as combined

SERVER = Path(__file__).resolve().parents[1]/'src/fm27_tactics_server.py'


class DeletedCacheTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.app = SimpleNamespace(RUNS=Path(temporary.name)/'runs', JOBS={}, LOCK=nullcontext(), DEFAULT={})
        self.cache = Path(temporary.name)/combined.CACHE
        self.cache.mkdir()
        self.store = combined._store(self.app)
        self.addCleanup(combined._stores.clear)
        self.addCleanup(self.store.close)
        for key in ('one', 'two'):
            directory = self.app.RUNS/key
            directory.mkdir(parents=True)
            self.app.JOBS[key] = {'id': key, 'status': 'complete', 'completed': 1, '_dir': directory}
            with self.store.change() as change:
                change.experiment(key, folder=key)
                change.done('')
            for ending in ('json', 'names', 'part'):
                (self.cache/f'{key}.{ending}').write_text('{}', encoding='utf8')

    def files(self):
        return sorted(path.name for path in self.cache.iterdir())

    def delete(self, key, remove=shutil.rmtree):
        """The server's own answer to a deletion; the server cannot be imported without the game's files."""
        tree = ast.parse(SERVER.read_text('utf8'))
        branch = next(node for node in ast.walk(tree) if isinstance(node, ast.If)
                      and ast.unparse(node.test) == "path == '/api/jobs/delete'")
        answer = ast.parse('def answer(self,data):pass').body[0]
        answer.body = branch.body
        names = {**vars(self.app), 'PACKING': Mock(), 'remove_folder': remove, 'replace_file': None, 'persist': None,
                 'sys': sys, '__name__': 'the_server'}
        with patch.dict(sys.modules, the_server=self.app):
            exec(compile(ast.fix_missing_locations(ast.Module(body=[answer], type_ignores=[])), '<delete>', 'exec'), names)
            return names['answer'](SimpleNamespace(send=lambda value, status=200: (value, status)), {'id': key})

    def test_its_files_go_and_those_of_others_stay(self):
        self.assertEqual(self.delete('one'), ({'id': 'one'}, 200))
        self.assertEqual(self.files(), ['two.json', 'two.names', 'two.part'])
        for _, _, _, drop in combined._sync(self.app, self.store):
            drop()
        self.assertEqual(list(self.store.experiments(0)), ['two'])

    def test_an_experiment_that_could_not_be_deleted_keeps_them(self):
        def held(directory):
            raise PermissionError('held')
        self.assertEqual(self.delete('one', held)[1], 500)
        self.assertEqual((len(self.files()), len(self.store.experiments(0))), (6, 2))

    def test_an_experiment_without_such_files_is_deleted_too(self):
        shutil.rmtree(self.cache)
        self.assertEqual(self.delete('one')[1], 200)

    def test_reading_an_experiment_while_it_is_deleted_leaves_nothing(self):
        job = self.app.JOBS['one']
        data = {'tactics': [], 'settings': [], 'inputs': [], 'matches': [], 'excluded': {}}

        def prepare(*_):
            self.delete('one')
            return data
        with patch.object(combined, '_finished', side_effect=lambda *_: iter([{'variant': 'B', 'seed': 1, 'result': {'score': [0, 0]}}])),\
                patch.object(combined, 'prepare', side_effect=prepare) as prepared:
            combined._build(self.app, self.store, job)
            self.assertEqual(self.files(), ['two.json', 'two.names', 'two.part'])
            # One that was still waiting to be read is not read at all.
            combined._build(self.app, self.store, job)
            self.assertEqual(prepared.call_count, 1)
            self.assertEqual(self.store.experiments(0)['one'][0], '')
            # The others are taken in as before.
            combined._build(self.app, self.store, self.app.JOBS['two'])
        self.assertEqual(self.store.experiments(0)['two'][0], combined._key(self.app.JOBS['two']))


if __name__ == '__main__':
    unittest.main()
