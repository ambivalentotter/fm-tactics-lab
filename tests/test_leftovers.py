"""Errors of earlier readings block nothing, and leftovers go without touching anything else."""
import json
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import source_path  # noqa: F401  (src and a place for the engine, which no test starts)
import desktop_save_mode as saves
from desktop_storage import LEFT_OVER_SECONDS

KEY = '0123456789abcdef'


class LeftoverTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.lib = saves.SaveLibrary(SimpleNamespace(RUNS=Path(temporary.name)/'runs'))
        self.addCleanup(self.lib.pool.shutdown)
        self.folder = self.lib.root/KEY
        self.folder.mkdir()
        self.calls = []
        self.now = time.monotonic()
        for target, value in ((self.lib, dict(check_binding=lambda folder: None, index_data=lambda folder: {},
                                              opponent_report=lambda path: None, inspect_opponents=self.fail_reading,
                                              build_league_report=self.fail_reading,
                                              _league_entry=lambda folder, league: ({}, {}), _league_report=lambda folder, league: None,
                                              real_library=lambda key, league: None)),
                              (saves.time, dict(monotonic=lambda: self.now))):
            for name, new in value.items():
                change = patch.object(target, name, new)
                change.start()
                self.addCleanup(change.stop)

    def fail_reading(self, *args):
        self.calls.append(args)
        raise ValueError('reading failed')

    def finish(self):
        """Every reading given to the single reader has ended."""
        self.lib.pool.submit(lambda: None).result(timeout=30)

    def put(self, name, value='', age=0):
        path = self.folder/name
        path.parent.mkdir(exist_ok=True)
        path.write_text(value if isinstance(value, str) else json.dumps(value), encoding='utf8')
        os.utime(path, (time.time()-age,)*2)
        return path

    def test_two_pages_see_the_error_and_a_later_request_reads_again(self):
        for name, ask in (('opponent_progress_5', lambda: self.lib.begin_opponents(KEY, 5)),
                          ('league_progress_'+self.lib._league_token('17:200:2026'), lambda: self.lib.begin_league(KEY, '17:200:2026'))):
            with self.subTest(name=name):
                self.calls.clear()
                # What an earlier start of the app left on disk, whatever it says, starts a new reading.
                for left in ({'status': 'error', 'stage': 'old', 'profile': self.lib.OPPONENT_PROFILE}, '{"status": "err'):
                    self.put(name+'.json', left)
                    self.assertEqual(ask()['status'], 'reading')
                    self.finish()
                    # A hidden window may ask only once a minute: the error waits for it.
                    self.now += 60
                    for page in range(2):
                        self.assertEqual(ask(), {'status': 'error', 'stage': 'reading failed'})
                    self.assertFalse((self.folder/(name+'.json')).exists())
                    self.now += self.lib.FAILED_SECONDS
                self.assertEqual(len(self.calls), 2)
                self.assertEqual(ask()['status'], 'reading')
                self.finish()
                self.assertEqual(len(self.calls), 3)

    def test_a_failed_generation_is_reported_the_same_way(self):
        league = '17:200:2026'
        progress = self.lib._real_progress_path(self.folder, league)
        ask = lambda: self.lib.real_generation_status(KEY, league)
        self.lib.write(progress, {'status': 'error', 'stage': 'old'})
        self.assertEqual(ask()['status'], 'idle')
        self.lib.real_generation_lock.acquire()
        self.lib.real_active = {'key': KEY, 'league': league, 'token': 'a'}
        self.assertTrue(self.lib.busy())
        self.lib._real_finish('a', progress, {'status': 'error', 'stage': 'failed', 'done': 0, 'total': 2})
        self.assertFalse(self.lib.busy())
        self.now += 60
        self.assertEqual([ask()['stage'], ask()['stage']], ['failed', 'failed'])
        self.now += self.lib.FAILED_SECONDS
        self.assertEqual(ask()['status'], 'idle')

    def test_only_leftovers_are_removed(self):
        old, new = LEFT_OVER_SECONDS+60, LEFT_OVER_SECONDS-60
        kept = [self.put('dataset.json', '{}', old), self.put('opponents_1.json', '{}', old),
                self.put('opponent_progress_1.json', {'status': 'complete'}, old),
                self.put('opponent_progress_2.json', {'status': 'reading'}, new),
                self.put('progress.json', {'status': 'error'}, old), self.put('rosters/5.json', '[]', old),
                self.put('fresh.tmp', 'x', new), self.put('coach_presets/fresh.tmp', 'x', new),
                self.put('tactics/mine.tmp', 'x', old)]
        outside = self.lib.root/'notes.tmp'
        outside.write_text('x')
        os.utime(outside, (time.time()-old,)*2)
        errors = [self.put('opponent_progress_3.json', {'status': 'error'}), self.put('league_progress_a.json', '[]', old),
                  self.put('league_progress_b.json', {'status': 'reading'}, old), self.put('real_progress_c.json', {'status': 'error'}, old)]
        temporary = [self.put('left.tmp', 'abc', old), self.put('league_presets/a.tmp', 'de', old), self.put('rosters/5.tmp', '', old)]
        size = sum(path.stat().st_size for path in errors+temporary)
        self.assertEqual(self.lib.remove_leftovers(), dict(errors=4, temporary=3, bytes=size, failed=0))
        self.assertTrue(all(path.exists() for path in kept+[outside]))
        self.assertFalse(any(path.exists() for path in errors+temporary))
        self.assertEqual(self.lib.remove_leftovers(), dict(errors=0, temporary=0, bytes=0, failed=0))

    def test_a_file_in_use_is_counted(self):
        path = self.put('opponent_progress_3.json', {'status': 'error'})
        with patch.object(type(path), 'unlink', side_effect=PermissionError):
            self.assertEqual(self.lib.remove_leftovers()['failed'], 1)
        self.assertTrue(path.exists())

    def test_an_interrupted_import_says_so(self):
        self.put('progress.json', {'status': 'reading', 'stage': 'x'})
        self.assertEqual(self.lib.status(KEY)['status'], 'error')
        self.assertIn('请重新读取', self.lib.status(KEY)['stage'])


if __name__ == '__main__':
    unittest.main()
