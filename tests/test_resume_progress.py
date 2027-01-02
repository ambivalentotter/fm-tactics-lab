"""What the page can show while an experiment is being continued, and what is checked before its matches go on."""
import hashlib
import threading
import unittest
from unittest.mock import patch

from server_inputs import app
import desktop_resume
import test_queue


class CheckTests(unittest.TestCase):
    """Made-up matches, each with a tactic of its own as in a search."""
    def setUp(self):
        import tempfile
        from pathlib import Path
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, runs = Path(folder.name), []
        for seed in range(60):
            path = self.folder/f'{seed}.jsonl'
            path.write_bytes(b'match %d' % seed)
            runs.append({'variant': f's0-{seed}', 'seed': seed, 'log': path.name, 'result': seed,
                         'log_sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
        self.job = {'_dir': self.folder, 'runs': runs, '_log': {}}

    def check(self, progress=lambda done, total: None):
        known = {run['variant']: {} for run in self.job['runs']}
        with patch.object(desktop_resume, 'inspect_saved_run', side_effect=lambda folder, run, _: {'result': run['result']}) as replay:
            later = desktop_resume.check_finished_runs(self.job, known, None, progress)
            return later, [call.args[1]['seed'] for call in replay.call_args_list], known

    def test_a_search_goes_on_after_a_few_replays_and_every_other_match_is_replayed_beside_it(self):
        # Also where an earlier continuation has replayed them: each tactic is replayed again, as before.
        for validated in (0, 50):
            self.job['validated_runs'] = validated
            later, replayed, known = self.check()
            self.assertEqual(sorted(replayed), list(range(desktop_resume.REPLAYED_FIRST)))
            self.assertEqual(sorted(replayed+[run['seed'] for _, run in later]), list(range(60)))
            self.assertEqual([index for index, _ in later], [run['seed'] for _, run in later])
        with patch.object(desktop_resume, 'inspect_saved_run', side_effect=lambda folder, run, _: {'result': 0}):
            check = desktop_resume.BackgroundCheck(self.job, known, None, later, threading.RLock(), lambda: None).start()
            self.assertIn('种子 24', check.finish(False))
        self.assertEqual(self.job['validated_runs'], 50)

    def test_every_log_is_read_before_anything_goes_on(self):
        (self.folder/'59.jsonl').write_bytes(b'edited')
        with self.assertRaisesRegex(ValueError, '种子 59'):
            self.check()

    def test_the_progress_begins_at_once_and_counts_the_matches(self):
        seen = []
        self.check(lambda done, total: seen.append((done, total)))
        self.assertEqual(seen[0], (0, 60))
        self.assertEqual(seen, sorted(seen))


class ShownTests(test_queue.QueueCase):
    def paused(self, **more):
        key = self.add(**more)
        self.allow(key, 2)
        self.until(lambda: app.JOBS[key]['completed'] == 2)
        self.post('/api/pause', {'id': key})
        self.until(lambda: app.JOBS[key]['status'] == 'paused' and key not in app.POOL.playing)
        return key

    def row(self, key):
        return next(row for row in self.get('/api/queue')['experiments'] if row['id'] == key)

    def test_reading_and_checking_are_shown_from_the_request_on(self):
        key, seen = self.paused(), []
        reads, checks = app.read_inputs, app.check_finished_runs

        def reading(job, *rest, **more):
            seen.append(('read', self.row(key)['status'], self.row(key)['resuming'], self.get('/api/jobs/'+key)['resuming']))
            return reads(job, *rest, **more)

        def checking(job, known, planned, progress):
            def told(done, total):
                progress(done, total)
                seen.append(('check', self.row(key)['status'], self.row(key)['resuming'], self.get('/api/jobs/'+key)['resuming']))
            return checks(job, known, planned, told)
        with patch.object(app, 'read_inputs', reading), patch.object(app, 'check_finished_runs', checking):
            self.post('/api/resume', {'id': key, 'workers': 4}, 202)
            self.until(lambda: '_runner' in app.JOBS[key])
        start = {'done': 0, 'total': None}
        self.assertEqual(seen[0], ('read', 'paused', start, start))
        self.assertEqual(seen[1][2:], ({'done': 0, 'total': 2},)*2)
        self.assertIsNone(app.JOBS[key]['resuming'])
        self.free = True
        self.ended(key)

    def test_nothing_is_left_of_it_when_it_cannot_go_on(self):
        key = self.paused()
        with patch.object(app, 'read_inputs', side_effect=ValueError('changed')):
            self.assertEqual(self.post('/api/resume', {'id': key, 'workers': 4}, 400)['error'], 'changed')
        self.assertEqual((app.JOBS[key]['status'], app.JOBS[key]['resuming']), ('paused', None))
        with patch.object(app, 'check_finished_runs', side_effect=ValueError('edited')):
            self.post('/api/resume', {'id': key, 'workers': 4}, 202)
            self.ended(key, status='error')
        self.assertIsNone(app.JOBS[key]['resuming'])

    def test_one_that_first_waits_for_another_shows_it_when_its_turn_comes(self):
        key = self.paused()
        other = self.add(count=3)
        self.until(lambda: self.order[-1:] == [other])
        self.post('/api/resume', {'id': key, 'workers': 4}, 202)
        self.assertEqual((self.row(key)['state'], self.row(key)['completed'], self.row(key)['resuming']), ('waiting', 2, None))
        seen, reads = [], app.read_inputs

        def reading(job, *rest, **more):
            seen.append((self.row(key)['state'], self.row(key)['resuming']))
            return reads(job, *rest, **more)
        with patch.object(app, 'read_inputs', reading):
            self.free = True
            self.ended(other, key)
        self.assertEqual(seen, [('playing', {'done': 0, 'total': None})])


if __name__ == '__main__':
    unittest.main()
