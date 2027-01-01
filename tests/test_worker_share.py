"""One number of workers, shared by the experiments that play at the same time."""
import json
import threading
import time
import unittest
from unittest.mock import patch

import source_path
import desktop_warm_batch as warm
import fm27_batch
from desktop_queue import Pace, WorkerShare
from test_fed_engines import ABLE, FedEngines


class ShareTests(unittest.TestCase):
    def members(self, *limits, demand=None):
        share = WorkerShare()
        members = [share.join(limit) for limit in limits]
        for member, wanted in zip(members, demand or limits):
            member.demand = lambda wanted=wanted: wanted
        return share, members

    def test_an_even_split_within_the_largest_number_set(self):
        for limits, demand, targets in (((8,), None, [8]), ((8, 8), None, [4, 4]), ((5, 5), None, [3, 2]), ((8, 2), None, [6, 2]),
                                        ((8, 8, 8), None, [3, 3, 2]), ((8, 8), (1, 8), [1, 7]), ((8, 8), (0, 8), [0, 8]),
                                        ((4, 4, 4, 4), None, [1, 1, 1, 1])):
            share, members = self.members(*limits, demand=demand)
            self.assertEqual([member.target() for member in members], targets, (limits, demand))

    def test_slots_are_never_more_than_the_total(self):
        share, (a, b) = self.members(4, 4)
        self.assertEqual([a.take() for _ in range(3)], [True, True, False])
        self.assertEqual([b.take() for _ in range(3)], [True, True, False])

    def test_a_late_starter_gets_slots_only_when_the_other_has_given_them_back(self):
        share = WorkerShare()
        a = share.join(4)
        self.assertEqual([a.take() for _ in range(5)], [True] * 4 + [False])
        b = share.join(4)
        self.assertFalse(b.take())
        self.assertTrue(a.excess())
        self.assertEqual([a.claim() for _ in range(3)], [True, True, False])
        self.assertFalse(a.excess())
        self.assertFalse(b.take())  # the engines on their way out still run
        a.give(leaving=True)
        self.assertEqual([b.take(), b.take()], [True, False])
        a.give(leaving=True)
        self.assertTrue(b.take())
        self.assertFalse(a.take())
        b.leave()
        self.assertTrue(a.take())

    def test_nothing_is_given_up_when_nobody_wants_it(self):
        share, (a, b) = self.members(4, 4, demand=(4, 0))
        for _ in range(4):
            self.assertTrue(a.take())
        a.demand = lambda: 1
        self.assertFalse(a.excess())
        b.demand = lambda: 4
        self.assertTrue(a.excess())

    def test_the_speed_starts_again_when_another_experiment_starts_or_ends(self):
        share = WorkerShare()
        share.join(4)
        pace = Pace(share)
        self.assertEqual(pace(10, 20), (10, 20))
        other = share.join(4)
        self.assertEqual(pace(11, 21), (10, 20))   # too few matches at the new speed to say anything
        self.assertEqual(pace(20, 24), (10, 20))
        self.assertEqual(pace(31, 31), (20, 10))
        other.leave()
        self.assertEqual(pace(40, 35), (20, 10))
        self.assertEqual(pace(60, 50), (20, 15))
        self.assertEqual(Pace(None)(5, 6), (5, 6))


class SharedEngines(FedEngines):
    """Two experiments with engines of their own and one number of workers."""
    def setUp(self):
        super().setUp()
        self.share = WorkerShare()
        self.share.patience = .2
        self.started = []
        self.most = self.seen = 0
        self.watching = threading.Event()

    def own(self, name, workers=4, able=ABLE, **rules):
        runner = self.runner(workers, able, **rules)
        runner.slots = self.share.join(workers)
        runner.slots.demand = runner.wanted
        folder = self.root/name
        folder.mkdir()
        results = []

        def tasks(seeds):
            return [{**task, 'path': folder/task['path'].name} for task in self.tasks(seeds)]
        return runner, tasks, results

    def watch(self):
        """Slots in use and engines alive, from the start to the end."""
        def look():
            while not self.watching.wait(.02):
                self.most = max(self.most, sum(member.used for member in self.share.members))
                self.seen = max(self.seen, self.running())
        thread = threading.Thread(target=look)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.watching.set)

    def popen(self, command, **options):
        process = super().popen(command, **options)
        self.started.append(process)
        return process

    def running(self):
        return sum(process.poll() is None for process in list(self.started))

    def gone(self):
        self.assertEqual(self.running(), 0)
        self.assertEqual([thread.name for thread in threading.enumerate() if thread.name.startswith('fm27-desktop')], [])

    def play(self, runner, tasks, results, hold=False):
        def go():
            try:
                if hold:
                    with runner.hold_engines():
                        runner.run(tasks, results.append)
                else:
                    runner.run(tasks, results.append)
            finally:
                runner.slots.leave()
        thread = threading.Thread(target=go)
        thread.start()
        return thread

    def until(self, test, seconds=60):
        end = time.time()+seconds
        while time.time() < end and not test():
            time.sleep(.02)
        self.assertTrue(test())

    def test_two_share_the_workers_and_the_last_one_gets_them_all(self):
        every = {str(seed): .2 for seed in range(400)}
        a, tasks_a, done_a = self.own('a', match=every)
        b, tasks_b, done_b = self.own('b', match=every)
        self.share.several = True
        self.watch()
        second = self.play(b, tasks_b(range(200, 230)), done_b)
        first = self.play(a, tasks_a(range(100)), done_a)
        self.until(lambda: a.slots.used == 2 and b.slots.used == 2)
        self.until(lambda: len({run['worker'] for run in done_a}) == 2)
        shared = {run['worker'] for run in done_a}
        second.join()
        self.until(lambda: a.slots.used == 4)
        before = len(done_a)
        first.join()
        self.assertEqual(sorted(run['seed'] for run in done_a), list(range(100)))
        self.assertEqual(sorted(run['seed'] for run in done_b), list(range(200, 230)))
        self.assertLessEqual(self.most, 4)
        self.assertLessEqual(self.seen, 4)
        # The engines it had play on beside the new ones.
        self.assertLessEqual(shared, {run['worker'] for run in done_a[before:]})
        self.gone()

    def test_an_experiment_that_starts_later_takes_over_its_part(self):
        every = {str(seed): .1 for seed in range(400)}
        a, tasks_a, done_a = self.own('a', match=every)
        self.share.several = True
        self.watch()
        first = self.play(a, tasks_a(range(200)), done_a)
        self.until(lambda: a.slots.used == 4 and len(done_a) > 4)
        b, tasks_b, done_b = self.own('b', match=every)
        second = self.play(b, tasks_b(range(200, 260)), done_b)
        self.until(lambda: a.slots.used == 2 and b.slots.used == 2)
        second.join()
        first.join()
        self.assertEqual((len(done_a), len(done_b)), (200, 60))
        self.assertEqual(len({run['seed'] for run in done_a}), 200)
        self.assertFalse([run for run in done_a+done_b if run.get('failed')])
        self.assertLessEqual(self.most, 4)
        self.assertLessEqual(self.seen, 4)
        self.gone()

    def test_idle_engines_between_rounds_lend_their_workers_and_get_them_back(self):
        every = {str(seed): .1 for seed in range(400)}
        a, tasks_a, done_a = self.own('a', match=every)
        b, tasks_b, done_b = self.own('b', match=every)
        self.share.several = True
        with a.hold_engines():
            a.run(tasks_a(range(20)), done_a.append)
            second = self.play(b, tasks_b(range(200, 360)), done_b)
            self.until(lambda: b.slots.used == 4)
            a.run(tasks_a(range(20, 60)), done_a.append)
            self.assertFalse(second.is_alive() and not done_b)
        a.slots.leave()
        second.join()
        self.assertEqual((len(done_a), len(done_b)), (60, 160))
        self.gone()

    def test_a_cancelled_experiment_leaves_the_other_alone(self):
        every = {str(seed): .1 for seed in range(400)}
        a, tasks_a, done_a = self.own('a', match=every)
        b, tasks_b, done_b = self.own('b', match=every)
        first, second = self.play(a, tasks_a(range(100)), done_a), self.play(b, tasks_b(range(200, 300)), done_b)
        self.until(lambda: len(done_a) > 3 and len(done_b) > 3)
        a.cancel()
        first.join()
        second.join()
        self.assertLess(len(done_a), 100)
        self.assertEqual(len(done_b), 100)
        self.gone()

    def test_older_hosts_keep_to_the_total_too(self):
        old = {**ABLE, 'event_telemetry_version': 0}
        a, tasks_a, done_a = self.own('a', able=old)
        b, tasks_b, done_b = self.own('b', able=old)
        self.watch()
        first, second = self.play(a, tasks_a(range(30)), done_a), self.play(b, tasks_b(range(200, 230)), done_b)
        first.join()
        second.join()
        self.assertEqual((len(done_a), len(done_b)), (30, 30))
        self.assertLessEqual(self.most, 4)
        self.gone()


# The tests of one experiment's engines are run from their own file.
for name in [name for name in dir(FedEngines) if name.startswith('test_')]:
    setattr(SharedEngines, name, None)
del FedEngines


class AutomaticTests(unittest.TestCase):
    def test_the_places_of_matches_already_playing_count_as_free(self):
        limits = {'logical_processors': 8, 'resource_suggested_maximum': 1}
        with patch.object(fm27_batch, 'worker_limits', return_value=limits), patch.object(fm27_batch.os, 'name', 'other'):
            self.assertEqual([fm27_batch.automatic_workers(own=own) for own in (0, 4, 20)], [1, 5, 8])
            self.assertEqual(fm27_batch.automatic_workers(1, own=4), max(1, 1024//fm27_batch.WORKER_MIB))


class EpisodeTests(unittest.TestCase):
    def test_set_piece_episodes_take_their_workers_from_the_same_total(self):
        share, playing, most = WorkerShare(), [0], [0]
        lock = threading.Lock()

        def one(runner, task):
            with lock:
                playing[0] += 1
                most[0] = max(most[0], playing[0])
            time.sleep(.01)
            with lock:
                playing[0] -= 1
            return {'seed': task['seed']}
        results = []
        with patch.object(fm27_batch.BatchRunner, 'one', one):
            threads = []
            for first in (0, 100):
                runner = fm27_batch.BatchRunner('.', 4)
                runner.slots = share.join(4)
                tasks = [{'seed': first+index} for index in range(40)]

                def go(runner=runner, tasks=tasks):
                    runner.run(tasks, results.append)
                    runner.slots.leave()
                threads.append(threading.Thread(target=go))
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(len(results), 80)
        self.assertLessEqual(most[0], 4)


if __name__ == '__main__':
    unittest.main()
