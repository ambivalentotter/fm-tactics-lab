"""Opening the data folder, and removing what interrupted work left there and nothing else."""
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from server_inputs import app
import desktop_player_display
import desktop_save_mode
from desktop_storage import LEFT_OVER_SECONDS


class DataFolderTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.data = Path(temporary.name)
        (self.data/'runs').mkdir()
        self.jobs = {}
        for name, value in dict(RUNS=self.data/'runs', JOBS=self.jobs).items():
            self.change(app, name, value)
        self.library = desktop_save_mode.SaveLibrary(app)
        self.addCleanup(self.library.pool.shutdown)
        self.change(app, 'SAVE_LIBRARY', self.library)

    def change(self, target, name, value):
        change = patch.object(target, name, value, create=True)
        change.start()
        self.addCleanup(change.stop)

    def post(self, path):
        """(answer, status code) of a request of the page."""
        return (app.TacticsApi(path).post({})+(200,))[:2]

    def put(self, name, age=2*LEFT_OVER_SECONDS):
        path = self.data/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(name.encode())
        os.utime(path, (time.time()-age,)*2)
        return path

    def test_everything_of_the_user_stays(self):
        save = 'save_library/0123456789abcdef/'
        kept = [self.put(name) for name in (
            'imports/a/input.fmf', 'imports/a/native_import.jsonl', 'imports/a/x.tmp', 'exports/b/My tactic.fmf', 'exports/b/tactic.tac',
            'runs/job/summary.json', 'runs/job/summary.pending.json', 'runs/job/matches.bin', 'runs/job/1.jsonl', 'runs/job/1.jsonl.worker_done',
            save+'dataset.json', save+'rosters/5.json', save+'opponents_5.json', save+'selected_source.json', 'save_library/latest.json',
            'tactics-workspace.json', 'game-root.txt', 'source-plan.key')]
        kept.append(self.put('runs/job/new.tmp', age=5))
        left = [self.put('runs/job/summary.json.ab12.tmp'), self.put(save+'dataset.tmp')]
        error = self.put(save+'opponent_progress_5.json')
        error.write_text('{"status": "error"}')
        size = sum(path.stat().st_size for path in left+[error])
        self.assertEqual(self.post('/api/data-directory/leftovers'), (dict(errors=1, temporary=2, bytes=size, failed=0), 200))
        self.assertEqual({path for path in self.data.rglob('*') if path.is_file()}, set(kept))
        for path in kept:
            self.assertEqual(path.read_bytes(), path.relative_to(self.data).as_posix().encode())

    def test_nothing_is_removed_while_something_runs(self):
        left = self.put('runs/job/a.tmp')

        def refused():
            answer, status = self.post('/api/data-directory/leftovers')
            self.assertEqual((status, left.exists()), (400, True))
            self.assertIn('有操作正在进行', answer['error'])
        for job in ({'status': 'queued'}, {'status': 'running'}, {'status': 'cancelled', '_runner': 1}, {'status': 'paused', 'preparing': True}):
            self.jobs['one'] = job
            refused()
        self.jobs.clear()
        for name in ('active', 'real_active'):
            setattr(self.library, name, 'x')
            refused()
            setattr(self.library, name, None)
        with self.library.real_generation_lock:
            refused()
        ready, done = threading.Event(), threading.Event()

        def read_names():
            with desktop_player_display.LOCK:
                ready.set()
                done.wait(30)
        reader = threading.Thread(target=read_names)
        reader.start()
        ready.wait(30)
        refused()
        done.set()
        reader.join()
        self.jobs['one'] = {'status': 'complete'}
        self.assertEqual(self.post('/api/data-directory/leftovers')[0]['temporary'], 1)
        self.assertFalse(left.exists())

    def test_the_folder_is_opened_or_the_reason_is_given(self):
        with patch.object(app.os, 'startfile', create=True) as start:
            self.assertEqual(self.post('/api/data-directory/open'), ({'path': str(self.data.resolve())}, 200))
            start.assert_called_once_with(str(self.data.resolve()))
            start.side_effect = OSError(5, 'Access denied')
            self.assertEqual(self.post('/api/data-directory/open'), ({'error': '无法打开数据目录：Access denied'}, 400))
            with patch.object(app, 'RUNS', self.data/'gone/runs'):
                self.assertIn('数据目录不存在', self.post('/api/data-directory/open')[0]['error'])


if __name__ == '__main__':
    unittest.main()
