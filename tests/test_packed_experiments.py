"""Experiments whose match logs are packed work as with loose logs: play, resume, checks, downloads, deletion."""
import hashlib
import json
import shutil
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from server_inputs import app, stop_packing
import desktop_match_files as match_files
import desktop_match_log as log
import desktop_packing as packing
import desktop_resume
import desktop_warm_batch as warm
import match_packs
from test_packing import HANGING, everything, wait
from test_pause import PauseCase
from test_history import match


class PackedCase(PauseCase):
    def setUp(self):
        super().setUp()
        for patcher in (patch.object(packing, 'GROUP', 2), patch.object(match_packs, 'FILES_PER_PACK', 2)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def packed(self):
        """Wait until nothing is left to pack."""
        wait(lambda: not app.PACKING.busy())

    def play(self, count=5):
        job = self.begin(count)
        self.work()
        self.packed()
        return job, job['_dir']

    def loose_logs(self, folder):
        return sorted(path.name for path in folder.iterdir() if '.jsonl' in path.name)

    def damage(self, pack, at=200):
        content = bytearray(pack.read_bytes())
        content[at] ^= 1
        pack.write_bytes(content)

    def download(self, name):
        value, status, kind = app.TacticsApi(f'/api/jobs/{self.id}/logs/{name}').get()
        self.assertEqual(kind.split(';')[0], 'application/x-ndjson')
        return value


class PackedExperiments(PackedCase):
    def test_a_new_experiment_is_packed_and_its_results_are_the_same(self):
        def results(folder):
            return (folder / log.LOG).read_bytes()
        with patch.object(app.PACKING, 'begin'):
            _, loose = self.play()
        self.assertEqual(len(self.loose_logs(loose)), 5)
        job, folder = self.play()
        self.assertEqual(self.loose_logs(folder), [])
        self.assertEqual(results(folder), results(loose))
        self.assertTrue({run['log'] for run in job['runs']} <= set(match_files.packed_in(folder).files))
        for run in job['runs']:
            self.assertEqual(self.download(run['log']), f"log {run['seed']}".encode())
        # After a restart as well.
        before = everything(folder)
        self.start()
        self.packed()
        self.assertEqual(everything(folder), before)
        for run in app.saved_runs(app.JOBS[self.id]):
            self.assertEqual(self.download(run['log']), f"log {run['seed']}".encode())
        self.assertIn('scenarios', self.get(f'/api/jobs/{self.id}/export'))

    def test_pause_restart_and_resume_with_packed_matches(self):
        job = self.begin(7)
        self.stops[5] = ['/api/pause']
        self.work()
        self.packed()
        folder = job['_dir']
        self.assertEqual(job['status'], 'paused')
        before = everything(folder)
        # Whatever the thread did not get to, and the inputs too: the engine needs those as files.
        match_packs.pack_experiment(folder)
        self.assertFalse((folder / 'B.bin').exists())
        self.start()
        self.assertEqual({name: match_files.read(folder, name) for name in before if name not in log.FILES},
                         {name: content for name, content in before.items() if name not in log.FILES})
        self.resume()
        self.assertEqual((folder / 'B.bin').read_bytes(), before['B.bin'])
        self.work()
        self.packed()
        job = app.JOBS[self.id]
        self.assertEqual((job['status'], self.played, len(job['runs'])), ('complete', [1, 2, 3, 4, 5, 6, 7], 7))
        self.assertEqual(self.loose_logs(folder), [])
        names = [entry.name for pack in match_packs.packs(folder) for entry in match_packs.header(pack).entries]
        self.assertEqual(len(names), len(set(names)))
        self.assertFalse((folder / 'B.bin').exists())  # the copy put back for the engine is gone again

    def test_the_engine_finds_the_inputs_that_were_packed(self):
        job = self.begin(6)
        self.stops[3] = ['/api/cancel']
        self.work()
        self.packed()
        folder = job['_dir']
        self.assertEqual(job['status'], 'cancelled')
        self.assertFalse((folder / 'B.bin').exists())
        tidied, found = threading.Event(), []
        real_skip, real_run, real_write = app.PACKING._skip_packed, app.DesktopWarmRunner.run, match_packs.write
        def skip(directory):
            real_skip(directory)
            tidied.set()
        def run(runner, tasks, *rest):
            # The thread has looked through the folder, and again after an error, before the engine reads.
            self.assertTrue(tidied.wait(HANGING))
            found.extend(task['config'].read_bytes() for task in tasks)
            return real_run(runner, tasks, *rest)
        for fail in (False, True):
            tidied.clear()
            self.resume()
            self.stops[len(self.played) + 1] = ['/api/cancel']
            failures = [OSError('disk full')] if fail else []
            def play(running):
                if failures:
                    raise failures.pop()
                return False
            with patch.object(app.PACKING, '_skip_packed', skip), patch.object(app.DesktopWarmRunner, 'run', run), \
                    patch.object(app.PACKING, '_play', play), patch.object(packing, 'RETRY_SECONDS', 0):
                self.work()
            self.assertFalse(failures)
            self.packed()
        self.assertEqual(len(found), 3 + 2)
        self.assertEqual(set(found), {match_files.read(folder, 'B.bin')})

    def test_inputs_are_packed_again_when_nothing_more_is_played(self):
        # A resume puts the inputs back before it finds that every match is played.
        job, folder = self.play(4)
        del job['pack_logs']  # one packed with the button
        before = everything(folder)
        self.assertFalse((folder / 'B.bin').exists())
        self.assertIn('error', self.resume(400))
        self.packed()
        self.assertFalse((folder / 'B.bin').exists())
        self.assertEqual(everything(folder), before)
        # A paused experiment that is cancelled is finished as well.
        job = self.begin(4)
        self.stops[len(self.played) + 3] = ['/api/pause']
        self.work()
        self.packed()
        self.assertEqual(job['status'], 'paused')
        self.assertTrue((job['_dir'] / 'B.bin').exists())
        self.post('/api/cancel', {'id': self.id})
        self.packed()
        self.assertFalse((job['_dir'] / 'B.bin').exists())
        self.assertEqual(self.loose_logs(job['_dir']), [])

    def test_a_pack_that_is_held_for_a_moment_is_not_called_damaged(self):
        job, folder = self.play(4)
        match_files.INDEXES.clear()
        real, held = match_packs.header, [2]
        def header(pack):
            if held[0]:
                held[0] -= 1
                raise PermissionError(13, 'in use')
            return real(pack)
        with patch.object(match_packs, 'header', header):
            later = desktop_resume.check_finished_runs(job, {'B': {}}, None, lambda *_: None)
        self.assertEqual(len(later), 3)
        self.assertEqual(match_files.packed_in(folder).damaged, [])

    def test_a_last_save_that_fails_leaves_the_app_usable(self):
        job = self.begin(3)
        real = app.persist
        def persist(saved):
            if saved.get('finished'):
                raise OSError('disk full')
            return real(saved)
        with patch.object(app, 'persist', persist), self.assertRaises(OSError):
            self.work()
        before = everything(job['_dir'])
        self.packed()
        self.assertTrue(self.get('/api/desktop-idle')['idle'])
        self.assertEqual(everything(job['_dir']), before)

    def test_deleting_tries_again_while_a_file_is_read(self):
        with patch.object(app.PACKING, 'begin'):
            job, folder = self.play(3)
        stream = open(folder / log.LOG, 'rb')
        def sleep(seconds):
            stream.close()
        with patch.object(app.time, 'sleep', sleep):
            self.post('/api/jobs/delete', {'id': self.id})
        self.assertFalse(folder.exists())

    def test_a_damaged_pack_keeps_the_results_and_names_the_matches(self):
        job = self.begin(6)
        self.stops[4] = ['/api/pause']
        self.work()
        self.packed()
        folder = job['_dir']
        match_packs.pack_experiment(folder)
        packs = match_packs.packs(folder)
        names = [entry.name for entry in match_packs.header(packs[0]).entries if entry.name.endswith('.jsonl')]
        content = packs[0].read_bytes()
        # The data; the beginning, so that not even the names can be read; and the last byte or half of it cut off.
        for where in (200, 5, slice(-1), slice(len(content) // 2)):
            if isinstance(where, slice):
                packs[0].write_bytes(content[where])
            else:
                self.damage(packs[0], where)
            self.start()
            saved = (folder / log.LOG).read_bytes()
            runs = app.saved_runs(app.JOBS[self.id])
            self.assertEqual(len(runs), 4)
            self.assertEqual(self.get(f'/api/jobs/{self.id}')['completed'], 4)
            self.resume()
            self.work()
            job = app.JOBS[self.id]
            self.assertEqual((job['status'], len(job['runs']), len(self.played)), ('error', 4, 4))
            self.assertIn('日志已损坏', job['error'])
            for run in runs:
                self.assertEqual(run['log'] in names, f"种子 {run['seed']}" in job['error'])
            self.assertEqual((folder / log.LOG).read_bytes(), saved)
            value, status, _ = app.TacticsApi(f'/api/jobs/{self.id}/logs/{names[0]}').get()
            self.assertEqual(status, 500)
            packs[0].write_bytes(content)
            job['status'] = 'paused'
            app.persist(job)
        self.start()
        self.resume()
        self.work()
        self.assertEqual((app.JOBS[self.id]['status'], self.played), ('complete', [1, 2, 3, 4, 5, 6]))

    def test_a_match_is_retested_from_a_packed_experiment(self):
        def retest():
            old = app.JOBS[self.id]
            old.update(experiment_type='save_opponents', schedule={'B': {
                'group': 'B', 'opponent': 'X', 'opponent_key': 'x', 'venue': 'H', 'tested_side': 0}})
            new = app.JOBS[self.post('/api/jobs/retest', {'id': self.id, 'variant': 'B', 'count': 2}, 202)['id']]
            self.work()
            self.packed()
            self.assertIsNone(new.get('error'))
            return new['status'], new['name'], [run['seed'] for run in new['runs']], app.encode_scenario(
                json.loads((new['_dir'] / 'B.json').read_text(encoding='utf8')))
        with patch.object(app.PACKING, 'begin'):
            self.play(3)
            loose = retest()
        self.assertEqual(loose[0], 'complete')
        folder = self.play(3)[1]
        before = everything(folder)
        self.assertEqual(self.loose_logs(folder), [])
        self.assertEqual(retest(), loose)
        self.assertEqual(everything(folder), before)

    def test_the_checks_of_a_resume_read_packs_as_loose_files(self):
        job, folder = self.play(6)
        copy = self.runs / 'copy'
        shutil.copytree(folder, copy)
        self.assertEqual(match_packs.unpack(copy), [])
        def later(directory, runs):
            return desktop_resume.check_finished_runs({**job, '_dir': directory, 'runs': runs}, {'B': {}}, None, lambda *_: None)
        self.assertEqual(later(folder, job['runs']), later(copy, job['runs']))
        wrong = [{**run, 'log_sha256': '0' * 64} if run['seed'] == 4 else run for run in job['runs']]
        for directory in (folder, copy):
            with self.assertRaisesRegex(ValueError, '已完成比赛日志已改变：B · 种子 4'):
                later(directory, wrong)
        # The full check sees the same rows.
        content = '{"event":"a","name":"张三"}\n{"event":"b"}\n'.encode('utf8')
        name = '0009_B_seed_9.jsonl'
        (copy / name).write_bytes(content)
        match_packs.write(copy, [name])
        seen = []
        with patch.object(warm, 'inspect_log', lambda path, rows: seen.append(rows)):
            warm.inspect_saved_run(copy, {'log': name})
            (copy / name).unlink()
            warm.inspect_saved_run(copy, {'log': name})
        self.assertEqual(seen[0], seen[1])
        self.assertEqual(seen[0][0]['name'], '张三')

    def test_a_crash_before_the_last_pack_is_finished_at_the_next_start(self):
        with patch.object(app.PACKING, 'end'):
            job = self.begin(5)
            self.work()
        folder = job['_dir']
        before = everything(folder)
        stop_packing()
        self.assertTrue(self.loose_logs(folder))
        self.start()
        self.packed()
        self.assertEqual((self.loose_logs(folder), everything(folder)), ([], before))

    def test_deleting_waits_for_the_pack_in_hand(self):
        entered, go, real = threading.Event(), threading.Event(), match_packs.write
        def slow(*values):
            entered.set()
            go.wait(HANGING)
            return real(*values)
        job = self.begin(2)
        with patch.object(match_packs, 'write', slow):
            self.work()
            self.assertTrue(entered.wait(HANGING))
            deleting = threading.Thread(target=self.post, args=('/api/jobs/delete', {'id': self.id}))
            deleting.start()
            go.set()
            deleting.join(60)
        self.assertFalse(job['_dir'].exists())
        self.assertNotIn(self.id, app.JOBS)

    def test_the_data_folder_cannot_be_changed_while_files_are_packed(self):
        self.assertTrue(self.get('/api/desktop-idle')['idle'])
        app.PACKING.folders.append(Path('nowhere'))
        self.assertFalse(self.get('/api/desktop-idle')['idle'])
        app.PACKING.folders.clear()


class EarlierExperiments(PackedCase):
    """The button: finished experiments of both formats, also those too old for the list."""
    def old(self, name, status='complete'):
        folder, job = self.save(name, status)
        for run in job['runs']:
            new = f"0000_B_seed_{run['seed']}.jsonl"
            (folder / run['log']).rename(folder / new)
            (folder / (new + '.worker_done')).write_text('{}')
            run['log'] = new
        (folder / 'summary.json').write_text(json.dumps(job), encoding='utf8')
        return folder

    def test_finished_experiments_of_both_formats(self):
        old, paused, stopped = self.old('old'), self.old('paused', 'paused'), self.old('stopped', 'interrupted')
        with patch.object(app.PACKING, 'begin'):
            self.play()
        new = app.JOBS[self.id]['_dir']
        del app.JOBS[self.id]['pack_logs']  # as version 16 left it
        app.persist(app.JOBS[self.id])
        self.start()
        self.assertFalse(app.PACKING.busy())
        beyond = self.old('beyond')   # not in the list
        going = self.old('going', 'running')
        folders = {folder: everything(folder) for folder in (old, new, beyond, paused, stopped, going)}
        size = sum(path.stat().st_size for folder in folders for path in folder.rglob('*') if path.is_file())
        self.assertIsNone(self.get('/api/match-packs')['report'])
        self.post('/api/match-packs/start', {})
        wait(lambda: not self.get('/api/match-packs')['report']['active'])
        self.packed()
        report = self.get('/api/match-packs')['report']
        self.assertEqual((report['problems'], report['done']), ([], report['total']))
        left = sum(path.stat().st_size for folder in folders for path in folder.rglob('*') if path.is_file())
        self.assertEqual(report['saved'], size - left)
        for folder, before in folders.items():
            self.assertEqual(everything(folder), before, folder.name)
            self.assertEqual(bool(match_packs.packs(folder)), folder in (old, new, beyond), folder.name)
        # The old format is shown and read as before.
        self.id = 'old'
        self.assertEqual(len(app.saved_runs(app.JOBS['old'])), 3)
        self.assertEqual(self.download('0000_B_seed_2.jsonl'), b'log 2')
        self.post('/api/jobs/delete', {'id': 'old'})
        self.assertFalse(old.exists())

    def test_the_work_can_be_stopped_and_taken_up_again(self):
        folders = [self.old(name) for name in ('a', 'b', 'c')]
        self.start()
        folders = {folder: everything(folder) for folder in folders}
        real, made = match_packs.write, []
        def write(*values):
            made.append(real(*values))
            if len(made) == 2:
                app.PACKING.cancel()
            return made[-1]
        with patch.object(match_packs, 'write', write):
            self.post('/api/match-packs/start', {})
            self.packed()
        self.assertTrue(self.get('/api/match-packs')['report']['cancelled'])
        self.assertEqual(len(made), 2)
        self.assertEqual({folder: everything(folder) for folder in folders}, folders)
        self.post('/api/match-packs/start', {})
        self.packed()
        self.assertEqual({folder: everything(folder) for folder in folders}, folders)
        self.assertEqual([self.loose_logs(folder) for folder in folders], [[], [], []])


if __name__ == '__main__':
    unittest.main()
