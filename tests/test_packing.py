"""Packing match logs: nothing is lost whatever happens between writing a pack and deleting the loose files."""
import errno
import faulthandler
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import source_path
import desktop_match_files as match_files
import desktop_packing as packing
import match_packs

LONG = ('{"event":"phase","players":[1,2,3],"name":"Zoë 张三"}\n' * 50000).encode('utf8')  # more than one read


def make(folder, count=7):
    """A finished experiment's files, with unusual content. Returns its matches."""
    folder.mkdir()
    contents = {0: b'', 1: LONG, 2: '{"name":"张三 Ærø"}\r\n'.encode('utf8'), 3: bytes(range(256))}
    runs = []
    for seed in range(count):
        name = f'{seed:04d}_B 主_seed_{seed}.jsonl'
        content = contents.get(seed, b'{"event":"x","seed":%d}\n' % seed)
        (folder / name).write_bytes(content)
        (folder / (name + '.worker_done')).write_bytes(b'{"index": %d}' % seed)
        runs.append({'log': name, 'sequence': count - seed, 'log_sha256': hashlib.sha256(content).hexdigest()})
    (folder / 'B.bin').write_bytes(b'listed')
    (folder / 'C.bin').write_bytes(b'made on the way')
    (folder / 'B.json').write_text('{}')
    (folder / 'B.phases.json').write_text('{"phases": 1}')
    (folder / 'provenance.json').write_text('{"config_hashes": {"B": "x"}}')
    (folder / 'matches.log').write_bytes(b'results')
    (folder / '0009_B_seed_9.jsonl').write_bytes(b'damaged attempt, in no result')
    session = folder / 'worker_sessions' / ('a' * 32)
    session.mkdir(parents=True)
    for name in ('manifest.txt', 'session.jsonl', 'lifetime.json', 'startup_receipt.json'):
        (session / name).write_text(name)
    return runs


def everything(folder):
    """The content of every file of an experiment, loose or packed."""
    loose = {path.relative_to(folder).as_posix(): path.read_bytes() for path in folder.rglob('*')
             if path.is_file() and path.parent.name != 'packs'}
    return {**{name: match_files.read(folder, name) for name in match_files.packed_in(folder).files}, **loose}


def server(folder, runs, **job):
    """As much of the server as packing asks for."""
    job = {'id': 'one', '_dir': folder, 'status': 'complete', 'runs': runs, **job}
    return SimpleNamespace(LOCK=threading.RLock(), JOBS={'one': job},
                           POOL=SimpleNamespace(clashing=lambda: [job] if job['status'] in ('queued', 'running') else []),
                           packing_allowed=lambda job: job['status'] in packing.FINISHED and '_runner' not in job,
                           runs_to_pack=lambda directory, job: job['runs']), job


HANGING = 900  # seconds: no test waits for a time, this only ends one that would never end


def wait(condition):
    end = time.monotonic() + HANGING
    while not condition():
        if time.monotonic() > end:
            faulthandler.dump_traceback()  # where each thread is
            raise AssertionError('nothing happened')
        time.sleep(.01)


def pack(folder, runs, **job):
    """Pack a finished experiment and wait for it. Returns what the button would show."""
    worker = packing.Packing(server(folder, runs, **job)[0])
    worker.pack_all([folder])
    wait(lambda: not worker.status()['active'] and not worker.busy())
    return worker.status()


CHILD = """
import os, sys
from pathlib import Path
sys.path[:0] = [{tests!r}, *{paths!r}]
import json
import test_packing as t
left = int(sys.argv[2])
def step(function):
    def call(*values, **options):
        global left
        if left == 0:
            os._exit(77)
        left -= 1
        return function(*values, **options)
    return call
for owner, name in ((os, 'fsync'), (os, 'rename'), (os, 'remove'), (t.match_packs, 'write'), (t.match_packs, 'remove_loose'),
                    (t.match_packs, '_new_pack_path'), (t.match_packs, 'verify'), (t.match_packs, '_regular'), (t.match_packs, '_files')):
    setattr(owner, name, step(getattr(owner, name)))
held = t.match_packs._held
import contextlib
@contextlib.contextmanager
def stepped(path):
    # Before and after the deletion of each file.
    with held(path) as (stream, delete):
        yield stream, step(lambda: (delete(), step(lambda: None)()))
t.match_packs._held = stepped
t.match_packs.FILES_PER_PACK = 4
report = t.pack(Path(sys.argv[1]), json.loads(Path(sys.argv[3]).read_text()))
os._exit(1 if report['problems'] else 0)
"""


class BreaksTests(unittest.TestCase):
    def rests(self, work, hurry=False):
        """How long it rested after pieces of work of these lengths."""
        breaks, found, now = packing.Breaks(), [], [0.]
        breaks.hurry = SimpleNamespace(wait=found.append)
        with patch.object(packing.time, 'perf_counter', lambda: now[0]):
            for seconds in work:
                with breaks:
                    now[0] += seconds
        return [round(rest, 6) for rest in found]

    def test_it_rests_as_long_as_it_works(self):
        self.assertEqual(self.rests([.05, .03]), [.05, .03])
        self.assertEqual(self.rests([.004] * 6), [.012, .012])  # small pieces share a rest
        self.assertEqual(self.rests([9]), [.2])

    def test_the_rests_end_when_somebody_waits_for_the_folder(self):
        worker = packing.Packing(SimpleNamespace())
        folder, seen = Path('folder'), []

        def step():
            seen.append(worker.breaks.hurry.wait(HANGING))
            with worker.turn:
                worker.active = None
                worker.turn.notify_all()
        worker.active = folder
        thread = threading.Thread(target=step)
        thread.start()
        worker.release(folder)
        thread.join()
        self.assertEqual((seen, worker.breaks.hurry.is_set()), ([True], False))


class PackingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.folder = self.root / 'one'
        self.runs = make(self.folder)
        self.before = everything(self.folder)
        for grouping in (patch.object(packing, 'GROUP', 4), patch.object(match_packs, 'FILES_PER_PACK', 4)):
            grouping.start()
            self.addCleanup(grouping.stop)

    def loose(self):
        return {path.relative_to(self.folder).as_posix() for path in self.folder.rglob('*')
                if path.is_file() and path.parent.name != 'packs'}

    KEPT = {'B.json', 'provenance.json', 'matches.log', f"worker_sessions/{'a' * 32}/startup_receipt.json"}

    def test_every_file_comes_back_and_what_the_app_opens_stays_loose(self):
        report = pack(self.folder, self.runs)
        self.assertEqual(report['problems'], [])
        self.assertEqual(self.loose(), self.KEPT)
        self.assertEqual(everything(self.folder), self.before)
        self.assertEqual(report['files'], len(self.before) - len(self.KEPT))
        # A second time there is nothing to do.
        self.assertEqual((pack(self.folder, self.runs)['files'], everything(self.folder)), (0, self.before))

    def test_a_process_killed_at_any_step_loses_nothing(self):
        script, rows = self.root / 'child.py', self.root / 'runs.json'
        script.write_text(CHILD.format(tests=str(Path(__file__).parent), paths=sys.path), encoding='utf8')
        runs = make(self.root / 'few', 4)
        before = everything(self.root / 'few')
        rows.write_text(json.dumps(runs))
        step = 0
        while True:
            folder = self.root / f'killed{step}'
            make(folder, 4)
            result = subprocess.run([sys.executable, '-B', str(script), str(folder), str(step), str(rows)],
                                    stderr=subprocess.PIPE, timeout=HANGING)
            match_files.INDEXES.clear()
            with self.subTest(step=step):
                self.assertIn(result.returncode, (0, 77), result.stderr)
                self.assertEqual(everything(folder), before)
                self.assertEqual(pack(folder, runs)['problems'], [])
                self.assertEqual(everything(folder), before)
                names = [entry.name for made in match_packs.packs(folder) for entry in match_packs.header(made).entries]
                self.assertEqual(len(names), len(set(names)))
                self.assertFalse(set(names) & {path.relative_to(folder).as_posix() for path in folder.rglob('*') if path.parent.name != 'packs'})
                self.assertFalse(list(folder.rglob('*.partial')))
            if result.returncode == 0:
                break
            step += 1
        self.assertGreater(step, 40)

    def test_a_full_disk_leaves_the_loose_files(self):
        with patch.object(os, 'fsync', side_effect=OSError(errno.ENOSPC, 'No space left on device')):
            report = pack(self.folder, self.runs)
        self.assertEqual(report['files'], 0)
        self.assertIn('No space left', report['problems'][0])
        self.assertEqual({name: (self.folder / name).read_bytes() for name in self.loose()}, self.before)
        self.assertEqual(pack(self.folder, self.runs)['problems'], [])
        self.assertEqual(everything(self.folder), self.before)

    def test_a_file_held_by_another_program_is_deleted_the_next_time(self):
        name = self.runs[4]['log']
        with open(self.folder / name, 'rb'):
            report = pack(self.folder, self.runs)
            self.assertEqual(len(report['problems']), 1)
            self.assertEqual(self.loose(), self.KEPT | {name})
            self.assertEqual(everything(self.folder), self.before)
        self.assertEqual(pack(self.folder, self.runs)['problems'], [])
        self.assertEqual((self.loose(), everything(self.folder)), (self.KEPT, self.before))

    def test_a_loose_file_that_differs_is_never_deleted(self):
        pack(self.folder, self.runs)
        name = self.runs[5]['log']
        (self.folder / name).write_bytes(b'other content')
        report = pack(self.folder, self.runs)
        self.assertTrue(report['problems'][0].endswith('differs from the packed file'))
        self.assertEqual(match_files.read(self.folder, name), b'other content')
        self.assertEqual(match_files.contents(match_files.packed_in(self.folder).files[name].pack)[name], self.before[name])

    def test_a_log_that_is_not_as_recorded_stays_loose(self):
        name = self.runs[5]['log']
        (self.folder / name).write_bytes(b'changed')
        report = pack(self.folder, self.runs)
        self.assertEqual(len(report['problems']), 1)
        self.assertIn(name, self.loose())
        self.assertNotIn(name, match_files.packed_in(self.folder).files)

    def test_a_pack_that_reads_back_wrong_costs_no_file(self):
        real = match_packs.write
        def damaged(*values):
            made = real(*values)
            content = bytearray(made.read_bytes())
            content[200] ^= 1
            made.write_bytes(content)
            return made
        with patch.object(match_packs, 'write', damaged):
            report = pack(self.folder, self.runs)
        self.assertEqual(report['files'], 0)
        self.assertEqual({name: (self.folder / name).read_bytes() for name in self.loose()}, self.before)

    def test_only_finished_experiments_are_packed(self):
        for status in ('paused', 'interrupted', 'error', 'running', 'queued'):
            worker = packing.Packing(server(self.folder, self.runs, status=status)[0])
            worker.pack_all([self.folder])
            if status in ('running', 'queued'):
                wait(lambda: worker.status().get('waiting'))
                worker.cancel()
            wait(lambda: not worker.busy())
            self.assertEqual(self.loose(), set(self.before), status)

    def test_release_waits_for_the_step_in_hand_and_ends_the_work(self):
        entered, go = threading.Event(), threading.Event()
        real = match_packs.write
        def slow(*values, **options):
            entered.set()
            go.wait(HANGING)
            return real(*values, **options)
        worker = packing.Packing(server(self.folder, self.runs)[0])
        with patch.object(match_packs, 'write', slow):
            worker.pack_all([self.folder])
            entered.wait(HANGING)
            released = threading.Thread(target=worker.release, args=(self.folder,))
            released.start()
            self.assertTrue(released.is_alive())
            go.set()
            released.join(60)
            self.assertIsNone(worker.active)
            wait(lambda: not worker.busy())
        self.assertEqual(len(match_packs.packs(self.folder)), 1)
        self.assertEqual(everything(self.folder), self.before)

    def test_a_step_that_was_planned_before_a_release_is_not_done(self):
        app, job = server(self.folder, self.runs)
        worker = packing.Packing(app)
        real, going = worker._step, []
        def step(directory, playing=False):
            # Between choosing the files and the step the experiment is released, continued and paused.
            if match_packs.packs(self.folder) and not going:
                going.append(1)
                worker.release(directory)
                job.update(pack_logs=True, _log={'records': 0})
                worker.begin(job)
                worker.end({**job, 'status': 'paused'})
            return real(directory, playing)
        with patch.object(worker, '_step', step):
            worker.pack_all([self.folder])
            wait(lambda: going)
            with worker.turn:
                worker.playing.clear()
            wait(lambda: worker.thread is None)
        self.assertEqual(len(match_packs.packs(self.folder)), 1)
        self.assertEqual(everything(self.folder), self.before)

    def test_an_unexpected_error_does_not_stop_the_others(self):
        other = self.root / 'other'
        runs = make(other)
        before = everything(other)
        app, _ = server(self.folder, self.runs)
        app.JOBS['two'] = {'id': 'two', '_dir': other, 'status': 'complete', 'runs': runs}
        real = app.runs_to_pack
        def failing(directory, job):
            if directory == self.folder:
                raise MemoryError
            return real(directory, job)
        app.runs_to_pack = failing
        worker = packing.Packing(app)
        worker.pack_all([self.folder, other])
        wait(lambda: not worker.busy())
        self.assertFalse(worker.status()['active'])
        self.assertEqual(self.loose(), set(self.before))
        self.assertTrue(match_packs.packs(other))
        self.assertEqual(everything(other), before)

    def test_nothing_to_pack_ends_at_once(self):
        worker = packing.Packing(server(self.folder, self.runs)[0])
        worker.pack_all([])
        self.assertEqual((worker.status()['active'], worker.busy()), (False, False))

    def order(self, **job):
        """Pack a finished experiment; the kinds of files in the order they were deleted."""
        kinds, real = [], match_packs.remove_loose
        def remove(directory, pack, *rest):
            kinds.append(match_packs.kind(match_packs.header(pack).entries[0].name))
            return real(directory, pack, *rest)
        with patch.object(match_packs, 'remove_loose', remove):
            report = pack(self.folder, self.runs, **job)
        return kinds, report

    def test_inputs_go_before_logs(self):
        # Versions 15 and 16 stop harmlessly at a missing input, but save an experiment without its logs as failed.
        kinds, _ = self.order()
        self.assertEqual(kinds[0], 'inputs')
        self.assertEqual(kinds.count('inputs'), 1)
        # The same when deletions that were interrupted are finished.
        for name, content in self.before.items():
            if name not in self.KEPT:
                match_files.restore(self.folder, name)
        kinds, _ = self.order()
        self.assertEqual((kinds[0], kinds.count('inputs')), ('inputs', 1))
        self.assertEqual((self.loose(), everything(self.folder)), (self.KEPT, self.before))

    def test_logs_stay_loose_while_an_input_cannot_be_packed(self):
        with open(self.folder / 'B.bin', 'rb'):
            kinds, report = self.order()
        self.assertEqual((kinds, len(report['problems'])), (['inputs'], 1))
        self.assertEqual(self.loose(), set(self.before) - {'C.bin'})
        self.assertEqual(self.order()[1]['problems'], [])
        self.assertEqual((self.loose(), everything(self.folder)), (self.KEPT, self.before))

    def test_while_playing_only_recorded_matches_go_and_no_lock_is_held(self):
        app, job = server(self.folder, [], status='running', pack_logs=True, _log={'records': 0})
        worker = packing.Packing(app)
        worker.begin(job)
        self.addCleanup(worker.release, self.folder)
        runs = sorted(self.runs, key=lambda run: run['sequence'])
        entered, go = threading.Event(), threading.Event()
        real = match_packs.write
        def slow(*values, **options):
            entered.set()
            go.wait(HANGING)
            return real(*values, **options)
        with patch.object(match_packs, 'write', slow):
            for run in runs[:5]:
                worker.add(job, run)
            time.sleep(.1)
            self.assertFalse(entered.is_set())  # finished, but not in matches.log yet
            job['_log'] = {'records': 5}
            self.assertTrue(entered.wait(HANGING))
            # While a pack is made the match loop gets its lock and hands on the next matches.
            self.assertTrue(app.LOCK.acquire(timeout=HANGING))
            app.LOCK.release()
            for run in runs[5:]:
                worker.add(job, run)
            go.set()
            wait(lambda: len(match_packs.packs(self.folder)) == 1 and not worker.active and len(worker.playing[self.folder].waiting) == 3)
        first = {name for run in runs[:4] for name in (run['log'], run['log'] + '.worker_done')}
        self.assertEqual(self.loose(), set(self.before) - first)
        job['status'] = 'complete'
        job['runs'] = self.runs
        worker.end(job)
        wait(lambda: not worker.busy())
        self.assertEqual((self.loose(), everything(self.folder)), (self.KEPT, self.before))

    def test_a_pause_leaves_the_rest_loose(self):
        app, job = server(self.folder, self.runs, status='running', pack_logs=True, _log={'records': 7})
        worker = packing.Packing(app)
        worker.begin(job)
        wait(lambda: len(worker.playing[self.folder].waiting) == 3 and not worker.active)
        job['status'] = 'paused'
        worker.end(job)
        wait(lambda: not worker.busy())
        self.assertEqual(len(match_packs.packs(self.folder)), 1)
        self.assertEqual(everything(self.folder), self.before)

    def two(self):
        """Two running experiments, with unusual files of the same names."""
        other = self.root / 'two'
        runs = make(other)
        app, one = server(self.folder, [], status='running', pack_logs=True, _log={'records': 7})
        two = app.JOBS['two'] = {**one, 'id': 'two', '_dir': other, 'runs': []}
        app.POOL.clashing = lambda: [job for job in app.JOBS.values() if job['status'] in ('queued', 'running')]
        worker = packing.Packing(app)
        worker.begin(one)
        worker.begin(two)
        return worker, one, two, sorted(self.runs, key=lambda run: run['sequence']), sorted(runs, key=lambda run: run['sequence'])

    def test_two_at_once_are_packed_each_in_its_own_folder(self):
        worker, one, two, first, second = self.two()
        before = everything(two['_dir'])
        for run, other in zip(first, second):  # their matches finish by turns
            worker.add(one, run)
            worker.add(two, other)
        wait(lambda: all(len(match_packs.packs(job['_dir'])) == 1 for job in (one, two)) and not worker.active)
        self.assertEqual([len(worker.playing[job['_dir']].waiting) for job in (one, two)], [3, 3])
        # The end of one is not the end of the other.
        one.update(status='complete', runs=self.runs)
        worker.end(one)
        self.assertEqual(list(worker.playing), [two['_dir']])
        self.assertTrue(worker.busy())
        two.update(status='complete', runs=second)
        worker.end(two)
        wait(lambda: not worker.busy())
        for folder, content in ((self.folder, self.before), (two['_dir'], before)):
            self.assertEqual(everything(folder), content)
            self.assertFalse([path for path in folder.iterdir() if '.jsonl' in path.name and not path.name.startswith('0009')])

    def test_a_finished_one_does_not_wait_for_the_other(self):
        # Its logs are packed in part. Versions 15 and 16 would save it as failed if its inputs stayed until a long queue ends.
        worker, one, two, first, second = self.two()
        for run in first:
            worker.add(one, run)
        wait(lambda: len(match_packs.packs(self.folder)) == 1 and not worker.active)
        kinds, real = [], match_packs.remove_loose
        def remove(directory, pack, *rest):
            kinds.append(match_packs.kind(match_packs.header(pack).entries[0].name))
            return real(directory, pack, *rest)
        with patch.object(match_packs, 'remove_loose', remove):
            one.update(status='complete', runs=self.runs)
            worker.end(one)
            wait(lambda: self.folder not in worker.folders)
        self.assertEqual((kinds[0], kinds.count('inputs')), ('inputs', 1))
        self.assertEqual((self.loose(), everything(self.folder)), (self.KEPT, self.before))
        # Those of the button do wait, and hold up no other.
        third = self.root / 'three'
        job = worker.app.JOBS['three'] = {**one, 'id': 'three', '_dir': third, 'runs': make(third)}
        worker.pack_all([third])
        wait(lambda: worker.status().get('waiting') or not worker.playing[two['_dir']].waiting)
        for run in second:
            worker.add(two, run)
        wait(lambda: len(match_packs.packs(two['_dir'])) == 1 and not worker.active)
        self.assertEqual(match_packs.packs(job['_dir']), [])
        two.update(status='complete', runs=second)
        worker.end(two)
        wait(lambda: not worker.busy())
        self.assertTrue(match_packs.packs(third))
        self.assertFalse(worker.status()['active'])

    def test_one_paused_while_the_other_goes_on(self):
        worker, one, two, first, second = self.two()
        before = everything(two['_dir'])
        for run in first[:3]:
            worker.add(one, run)
        one['status'] = 'paused'
        worker.end(one)
        for run in second:
            worker.add(two, run)
        worker.add(one, first[3])  # late, after its end: it is not put with the other's
        wait(lambda: len(match_packs.packs(two['_dir'])) == 1 and not worker.active)
        self.assertEqual((match_packs.packs(self.folder), self.loose()), ([], set(self.before)))
        two.update(status='complete', runs=second)
        worker.end(two)
        wait(lambda: not worker.busy())
        self.assertEqual((everything(two['_dir']), everything(self.folder)), (before, self.before))
        self.assertEqual(self.loose(), set(self.before))
        # Continued, it is packed from where it was.
        one.update(status='running', runs=first[:3])
        worker.begin(one)
        for run in first[3:]:
            worker.add(one, run)
        wait(lambda: len(match_packs.packs(self.folder)) == 1 and not worker.active)
        one.update(status='complete', runs=self.runs)
        worker.end(one)
        wait(lambda: not worker.busy())
        self.assertEqual((self.loose(), everything(self.folder)), (self.KEPT, self.before))

    def test_releasing_one_does_not_wait_for_a_pack_of_the_other(self):
        worker, one, two, first, second = self.two()
        before = everything(two['_dir'])
        entered, go = threading.Event(), threading.Event()
        real = match_packs.write
        def slow(*values, **options):
            entered.set()
            go.wait(HANGING)
            return real(*values, **options)
        with patch.object(match_packs, 'write', slow):
            for run in second:
                worker.add(two, run)
            self.assertTrue(entered.wait(HANGING))
            one.update(status='cancelled')
            worker.end(one)
            worker.release(self.folder)  # would never return if it waited
            self.assertEqual(worker.active, two['_dir'])
            go.set()
            two.update(status='complete', runs=second)
            worker.end(two)
            wait(lambda: not worker.busy())
        self.assertEqual((self.loose(), everything(two['_dir'])), (set(self.before), before))

    def test_a_problem_with_one_does_not_hold_up_the_other(self):
        worker, one, two, first, second = self.two()
        real = match_packs.write
        def failing(directory, *values, **options):
            if directory == self.folder:
                raise OSError('disk is full')
            return real(directory, *values, **options)
        with patch.object(match_packs, 'write', failing):
            for run, other in zip(first, second):
                worker.add(one, run)
                worker.add(two, other)
            wait(lambda: len(match_packs.packs(two['_dir'])) == 1 and not worker.active)
            self.assertEqual((match_packs.packs(self.folder), self.loose()), ([], set(self.before)))
            for job in (one, two):
                job['status'] = 'paused'
                worker.end(job)
            wait(lambda: not worker.busy())

    def test_experiments_of_earlier_versions_are_not_packed_by_themselves(self):
        for job in ({'_one_file': True, 'pack_logs': True}, {}):
            app, job = server(self.folder, self.runs, status='running', _log={'records': 7}, **job)
            worker = packing.Packing(app)
            worker.begin(job)
            self.assertEqual(worker.playing, {})


if __name__ == '__main__':
    unittest.main()
