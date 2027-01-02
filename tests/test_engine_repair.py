"""Engines that crash or stand still, and matches that fail, are replaced without ending the run."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import source_path
import desktop_engine_work as work
import desktop_warm_batch as warm

FAKE = str(Path(__file__).with_name('fake_engine.py'))
POPEN = subprocess.Popen
ABLE = dict(protocol=2, max_jobs=1000000, execution_context_reset=True, per_match_resource_release=True, event_telemetry_version=1)


class Repair(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.runs, self.home, self.bad = self.root/'run', self.root/'home', {}
        for folder in (self.runs, self.home, self.root/'fm27_native'):
            folder.mkdir()
        (self.root/'fm27_native/FM27Simulator.exe').write_bytes(b'fake')
        for context in (patch.object(warm.subprocess, 'Popen', self.popen), patch.object(warm, 'own_child_processes'),
                        patch.object(warm, 'require_space'), patch.dict(os.environ, FAKE_ENGINE_HOME=str(self.home))):
            context.start()
            self.addCleanup(context.stop)

    def popen(self, command, **options):
        return POPEN([sys.executable, '-S', FAKE, *command[1:]], **{**options, 'cwd': str(self.root)})

    def runner(self, workers=2, able=ABLE, **rules):
        (self.home/'rules.json').write_text(json.dumps(rules))
        warm.DesktopWarmRunner._capabilities_cache.clear()
        with patch.object(warm.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, json.dumps(able).encode(), b'')):
            runner = warm.DesktopWarmRunner(self.root, workers)
        runner.start_backoff, runner.cleanup_timeout = .01, 1
        runner.postprocess = self.check
        return runner

    def check(self, task, rows, receipt, path, ack, *_):
        if self.bad.get(task['seed'], 0):
            self.bad[task['seed']] -= 1
            raise ValueError('made-up fault')
        return dict(seed=task['seed'], played=task.get('played_seed', task['seed']), log=path.name)

    def once(self, *names):
        for index, name in enumerate(names):
            (self.home/f'{name}.{index}').write_text('')

    def play(self, runner, seeds):
        results = []
        tasks = [dict(path=self.runs/f'{seed}.jsonl', config=self.root/'c.bin', seed=seed, scenario={}, variant='B',
                      event_details=False, key=str(seed)) for seed in seeds]
        try:
            with runner.hold_engines():
                runner.run(tasks, results.append)
        finally:
            self.assertFalse([t for t in threading.enumerate() if t.name.startswith('fm27-desktop')])
        return results

    def whole(self, results, seeds):
        """Every match once, each with its own seed."""
        self.assertEqual([(r['seed'], r['played']) for r in sorted(results, key=lambda r: r['seed'])], [(s, s) for s in seeds])

    def faults(self, runner):
        kept = [json.loads(p.read_text(encoding='utf8')) for p in self.runs.glob('worker_sessions/*/lifetime.json')]
        found = [record['fault'] for record in kept if 'fault' in record]
        self.assertEqual(len(found), len([1 for record in runner.session_diagnostics if 'fault' in record]))
        return found

    def test_engines_that_crash_at_the_start_are_started_again(self):
        self.once('crash_start', 'crash_start')
        runner = self.runner()
        self.whole(self.play(runner, range(8)), range(8))
        faults = self.faults(runner)
        self.assertEqual((runner.engine_restarts, len(faults), runner.replays), (2, 2, {}))
        self.assertIn('0xC0000005 (game_plugin.dll)', faults[0]['cause'])

    def test_a_crash_in_a_match_plays_it_again_with_its_seed(self):
        for able in (ABLE, {**ABLE, 'event_telemetry_version': 0}):
            with self.subTest(fed=able is ABLE):
                first = 0 if able is ABLE else 100
                seeds = range(first, first + 30)
                self.once(f'crash_{first + 5}')
                runner = self.runner(able=able)
                self.assertEqual(runner.feeds, able is ABLE)
                results = self.play(runner, seeds)
                self.whole(results, seeds)
                name = f'{first + 5}.jsonl'
                self.assertEqual((runner.engine_restarts, runner.replays), (1, {name: 1}))
                # The broken log stays beside the new one.
                self.assertEqual(next(r['log'] for r in results if r['seed'] == first + 5), f'{first + 5}.resume1.jsonl')
                self.assertTrue((self.runs/name).exists())
                self.assertEqual([(t['seed'], t['attempts']) for t in runner.troubles], [(first + 5, 1)])

    def test_a_crash_after_a_match_keeps_that_match(self):
        self.once('crash_after_3')
        runner = self.runner()
        self.whole(self.play(runner, range(20)), range(20))
        self.assertEqual((runner.engine_restarts, runner.replays), (1, {}))

    def test_an_engine_that_stands_still_is_replaced(self):
        self.once('hang_1')
        runner = self.runner()
        runner.timeout = 2
        self.whole(self.play(runner, range(4)), range(4))
        self.assertEqual((runner.engine_restarts, runner.replays), (1, {'1.jsonl': 1}))
        self.assertIn('没有进展', self.faults(runner)[0]['cause'])

    def test_a_match_that_failed_three_times_gets_another_seed(self):
        self.once(*['crash_5'] * 3)
        runner = self.runner()
        results = self.play(runner, range(8))
        self.assertEqual(sorted(r['seed'] for r in results), list(range(8)))
        self.assertEqual({r['seed']: r['played'] for r in results if r['seed'] != r['played']}, {5: warm.replacement_seed(5)})
        self.assertEqual((runner.replays, runner.set_aside), ({'5.jsonl': 3}, 1))

    def test_a_match_that_fails_with_every_seed_ends_the_run_and_names_the_cause(self):
        self.once(*['crash_5'] * 3, *[f'crash_{warm.replacement_seed(5)}'] * 3)
        with self.assertRaisesRegex(RuntimeError, '种子 5 的比赛试了 6 次.*0xC0000005'):
            self.play(self.runner(), range(8))

    def test_a_run_whose_engines_never_start_ends_and_names_the_cause(self):
        self.once(*['crash_start'] * 40)
        runner = self.runner()
        with self.assertRaisesRegex(RuntimeError, '连续 5 次.*0xC0000005'):
            self.play(runner, range(8))
        self.assertLessEqual(len(list(self.home.glob('started_*'))), 10)

    def test_a_match_that_fails_its_checks_is_played_again(self):
        for able in (ABLE, {**ABLE, 'event_telemetry_version': 0}):
            with self.subTest(fed=able is ABLE):
                first = 0 if able is ABLE else 100
                # The last one is checked when the other engines may have closed already.
                self.bad = {first + 1: 1, first + 5: 2}
                runner = self.runner(able=able)
                self.whole(self.play(runner, range(first, first + 6)), range(first, first + 6))
                self.assertEqual(runner.replays, {f'{first + 1}.jsonl': 1, f'{first + 5}.jsonl': 2})
                self.assertIn('made-up fault', runner.troubles[0]['errors'][0])

    def test_a_crash_while_the_run_is_stopped_is_no_failure(self):
        self.once('crash_1')
        runner = self.runner(workers=1, match={'0': .1})
        real = warm.EngineSessions.fault

        def fault(engines, task, cause):
            runner.cancel()
            return real(engines, task, cause)
        with patch.object(warm.EngineSessions, 'fault', fault):
            results = self.play(runner, range(4))
        self.assertEqual([r['seed'] for r in results if not r.get('failed')], [0])
        self.assertFalse([r for r in results if r.get('failed')])


class Work(unittest.TestCase):
    """The clock and the processor time are made up."""
    def look(self, used, limit=80, until=1000):
        watch = work.EngineWork(1, lambda pid: used(self.now))
        for self.now in range(until):
            if watch.stuck(limit, 0, self.now):
                return self.now

    def test_a_slow_engine_is_not_a_hanging_one(self):
        self.assertIsNone(self.look(lambda now: now * .05, until=700))

    def test_an_engine_without_work_is_noticed(self):
        self.assertLessEqual(self.look(lambda now: 3), 100)
        self.assertLessEqual(self.look(lambda now: min(now, 30)), 200)

    def test_an_engine_that_only_waits_in_a_loop_is_noticed_in_the_end(self):
        found = self.look(lambda now: now * .05, until=2000)
        self.assertTrue(800 <= found <= 820, found)

    def test_an_engine_that_runs_in_circles_is_noticed(self):
        self.assertLessEqual(self.look(lambda now: now), 110)

    def test_without_a_measure_the_clock_counts(self):
        self.assertLessEqual(self.look(lambda now: None), 100)

    def test_a_gap_in_which_the_computer_slept_does_not_count(self):
        watch = work.EngineWork(1, lambda pid: 3)
        self.assertFalse(any(watch.stuck(80, 0, now) for now in (*range(60), *range(5000, 5060))))

    def test_progress_begins_the_count_again(self):
        watch = work.EngineWork(1, lambda pid: 3)
        self.assertFalse(any(watch.stuck(80, now // 50 * 50, now) for now in range(1000)))

    def test_the_time_of_an_engine_and_of_what_it_started_is_counted(self):
        code = "import subprocess,sys;subprocess.run([sys.executable,'-S','-c','import time\\nwhile time.process_time()<1:pass\\ntime.sleep(20)'])"
        process = POPEN([sys.executable, '-S', '-c', code])
        try:
            end = time.time() + 60
            while (work.used(process.pid) or 0) < 1 and time.time() < end:
                time.sleep(.1)
            self.assertGreaterEqual(work.used(process.pid), 1)
        finally:
            subprocess.run(['taskkill', '/T', '/F', '/PID', str(process.pid)], capture_output=True)


if __name__ == '__main__':
    unittest.main()
