"""Experiments that end without one finished match leave nothing behind; everything else on disk stays as it is."""
import json
import threading
import time
import unittest

from server_inputs import app
import test_queue

unkept = app.desktop_unkept


class UnkeptCase(test_queue.QueueCase):
    def setUp(self):
        super().setUp()
        unkept.RECORDS.clear()
        unkept.HIDDEN.clear()

    def finish(self):
        super().finish()
        self.until(lambda: not any(thread.name == 'fm27-unkept' for thread in threading.enumerate()), 40)

    def gone(self, key, folder):
        self.until(lambda: not folder.exists())
        self.assertNotIn(key, app.JOBS)
        self.assertNotIn(key, [row['id'] for row in self.get('/api/jobs?brief=1')])

    def files(self):
        return {path: path.read_bytes() for path in self.runs.rglob('*') if path.is_file()}


class EndedTests(UnkeptCase):
    def test_one_cancelled_or_failed_without_a_match_is_gone_and_still_says_why(self):
        a, b, c, d = self.add(), self.add(), self.add(), self.add()
        folders = {key: app.JOBS[key]['_dir'] for key in (a, b, c, d)}
        self.until(lambda: self.order == [a])
        self.broken.add(b)
        self.post('/api/cancel', {'id': d})
        self.gone(d, folders[d])
        self.post('/api/cancel', {'id': a})
        self.allow(b)
        self.allow(c)
        self.ended(c)
        self.gone(a, folders[a])
        self.gone(b, folders[b])
        self.assertTrue(folders[c].exists())
        told = self.get('/api/jobs/'+b)
        self.assertEqual((told['status'], told['unkept'], told['error']), ('error', True, 'engine is gone'))
        self.assertNotIn('runs', told)
        self.assertEqual([(row['id'], row['status']) for row in self.get('/api/queue')['ended']],
                         [(d, 'cancelled'), (a, 'cancelled'), (b, 'error')])
        json.dumps(self.get('/api/queue'))

    def test_one_with_a_finished_match_stays(self):
        a, b = self.add(), self.add()
        self.allow(a, 1)
        self.until(lambda: app.JOBS[a]['completed'] == 1)
        self.post('/api/cancel', {'id': a})
        self.broken.add(b)
        self.until(lambda: self.order == [a, b])
        folder = app.JOBS[a]['_dir']
        self.ended(a, status='cancelled')
        self.assertTrue((folder/'matches.log').stat().st_size)
        self.assertEqual(len(self.get('/api/jobs/'+a)['runs']), 1)
        self.assertNotIn('unkept', app.JOBS[a])

    def test_paused_and_waiting_ones_without_a_match_stay(self):
        a, b = self.add(), self.add()
        self.until(lambda: self.order == [a])
        self.post('/api/pause', {'id': a})
        self.until(lambda: self.states()['paused'] == [a])
        self.assertTrue(app.JOBS[a]['_dir'].exists())
        self.assertTrue(app.JOBS[b]['_dir'].exists())
        folder = app.JOBS[a]['_dir']
        self.post('/api/cancel', {'id': a})
        self.gone(a, folder)

    def test_a_folder_that_is_not_the_experiments_own_or_holds_a_match_is_never_deleted(self):
        for number, spoil in enumerate(('log', 'saved', 'other', 'outside')):
            with self.subTest(spoil):
                first, a = self.add(), self.add()
                job = app.JOBS[a]
                folder = job['_dir']
                if spoil == 'log':
                    (folder/'matches.log').write_bytes(b'{"seed":1}\n')
                elif spoil == 'saved':
                    (folder/'summary.json').write_text(json.dumps({'id': a, 'completed': 2}), encoding='utf8')
                elif spoil == 'other':
                    (folder/'summary.json').write_text(json.dumps({'id': 'else', 'completed': 0}), encoding='utf8')
                else:
                    with app.LOCK:
                        job['_dir'] = folder = folder.rename(self.runs.parent/folder.name)
                self.post('/api/cancel', {'id': a})
                time.sleep(.3)
                self.assertTrue(folder.exists())
                self.assertEqual((a in app.JOBS, app.JOBS[a]['status'], 'unkept' in app.JOBS[a]), (True, 'cancelled', False))
                self.post('/api/cancel', {'id': first})

    def test_a_number_in_a_name_is_not_given_twice(self):
        with app.LOCK:
            job = {'id': 'x', 'name': 'Mine #03', 'auto_name_base': 'Mine', 'auto_name_number': 3, '_dir': self.runs/'x'}
            unkept.remember(app, job)
        self.assertEqual(json.loads((self.runs/'names.json').read_text(encoding='utf8')), {'Mine': 3})
        unkept.HIDDEN.clear()
        found = app.experiment_context.numbered_name('Mine', [*app.JOBS.values(), *unkept.named(app)])
        self.assertIn('#04', json.dumps(found, ensure_ascii=False))

    def test_a_folder_in_use_is_deleted_as_soon_as_it_is_free(self):
        a, b = self.add(), self.add()
        folder = app.JOBS[b]['_dir']
        held = open(folder/'provenance.json' if (folder/'provenance.json').exists() else next(p for p in folder.iterdir() if p.is_file()), 'rb')
        try:
            self.post('/api/cancel', {'id': b})
            time.sleep(.4)
            self.assertNotIn(b, app.JOBS)
        finally:
            held.close()
        self.gone(b, folder)


class StartTests(UnkeptCase):
    def old(self, key, status, **changes):
        folder, _ = self.save(key, status=status, completed=0, runs=[])
        saved = json.loads((folder/'summary.json').read_text(encoding='utf8'))
        (folder/'summary.json').write_text(json.dumps({**saved, **changes}), encoding='utf8')
        return folder

    def test_earlier_ones_without_a_match_are_left_out_and_their_files_untouched(self):
        for status in unkept.ENDED:
            self.old(status, status, fork_version=18, auto_name_base='Old', auto_name_number=7, name='Old #07')
        self.save('kept')
        # Derived files of the one in the list are written at the start.
        before = {path: content for path, content in self.files().items() if path.parent.name != 'kept'}
        for _ in range(2):
            self.start()
            self.assertEqual([row['id'] for row in self.get('/api/jobs?brief=1')], ['kept'])
        time.sleep(.2)
        after = self.files()
        self.assertEqual({path: after.get(path) for path in before}, before)
        self.assertEqual(self.get('/api/queue')['ended'], [])
        found = app.experiment_context.numbered_name('Old', [*app.JOBS.values(), *unkept.named(app)])
        self.assertIn('#08', json.dumps(found, ensure_ascii=False))

    def test_one_interrupted_while_it_was_prepared_is_said_and_gone_and_paused_ones_stay(self):
        folder = self.runs/'20270101_000000_two'
        self.old('two', 'queued', preparing=True, fork_version=app.FORK_VERSION).rename(folder)
        waiting = self.old('three', 'paused', fork_version=app.FORK_VERSION)
        self.start()
        self.gone('two', folder)
        self.assertEqual([(row['id'], row['status']) for row in self.get('/api/queue')['ended']], [('two', 'interrupted')])
        self.assertIn('three', app.JOBS)
        self.assertTrue(waiting.exists())

    def test_what_could_not_be_deleted_is_deleted_at_the_next_start_without_a_word(self):
        folder = self.runs/'20270101_000000_two'
        self.old('two', 'cancelled', unkept=True, fork_version=app.FORK_VERSION).rename(folder)
        self.start()
        self.gone('two', folder)
        self.assertEqual(self.get('/api/queue')['ended'], [])


if __name__ == '__main__':
    unittest.main()
