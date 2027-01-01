"""Another number of workers for experiments while they play."""
import threading
import time
import unittest
from unittest.mock import patch

from server_inputs import app
import desktop_queue
import desktop_series as series
import fm27_batch
import test_queue
import test_series
import test_worker_share
from desktop_queue import WorkerShare
from test_fed_engines import ABLE


class ShareTests(unittest.TestCase):
    def test_with_fewer_workers_the_surplus_closes_also_when_nobody_waits_for_it(self):
        share = WorkerShare()
        a = share.join(4)
        self.assertEqual([a.take() for _ in range(5)], [True] * 4 + [False])
        share.resize(1)
        self.assertTrue(a.excess())
        self.assertEqual([a.claim() for _ in range(4)], [True, True, True, False])
        for _ in range(3):
            self.assertTrue(share.settling(1))
            self.assertFalse(a.take())
            a.give(leaving=True)
        self.assertFalse(a.excess())
        self.assertFalse(share.settling(1))
        share.resize(3)
        self.assertEqual([a.take() for _ in range(3)], [True, True, False])
        self.assertTrue(share.settling(1))   # the new engines have no match yet
        self.assertFalse(share.settling(3))

    def test_several_experiments_give_up_as_many_as_there_are_too_many(self):
        share = WorkerShare()
        a, b = share.join(8), share.join(8)
        self.assertEqual([part.take() for part in (a, b) * 4], [True] * 8)
        share.resize(4)
        self.assertEqual([[part.claim() for _ in range(3)] for part in (a, b)], [[True, True, False]] * 2)


class EngineTests(test_worker_share.SharedEngines):
    """With stand-ins for the engine: every match once, and as many engines as asked for."""
    def begin(self, matches, workers, hold=False, **more):
        every = {str(seed): .1 for seed in range(matches)}
        runner, tasks, done = self.own('a', workers, match=every, **more)
        runner.slots.resize = runner.resize
        return runner, self.play(runner, tasks(range(matches)), done, hold), done

    def finish(self, thread, done, matches):
        thread.join()
        self.assertEqual(sorted(run['seed'] for run in done), list(range(matches)))
        self.assertFalse([run for run in done if run.get('failed')])
        self.gone()

    def test_fewer_and_more_engines_while_matches_are_played(self):
        for hold in (False, True):
            with self.subTest(hold=hold):
                (self.root/'a').exists() and (self.root/'a').rename(self.root/'before')
                runner, thread, done = self.begin(240, 4, hold)
                self.until(lambda: self.running() == 4 and len(done) > 4)
                engines = len(self.started)
                self.share.resize(1)
                self.until(lambda: self.running() == 1)
                self.assertEqual(len(self.started), engines)  # none was started anew for it
                before = len(done)
                self.until(lambda: len(done) > before+3)
                self.assertEqual((self.running(), runner.slots.used), (1, 1))
                self.share.resize(6)  # more than it began with
                self.until(lambda: self.running() == 6)
                self.finish(thread, done, 240)

    def test_fewer_workers_while_the_engines_still_start(self):
        runner, thread, done = self.begin(40, 4, start=1)
        self.until(lambda: len(self.started) >= 1)
        self.share.resize(1)
        self.until(lambda: runner.slots.used == 1)
        self.finish(thread, done, 40)

    def test_engines_between_rounds_close_and_come_back(self):
        runner, tasks, done = self.own('a')
        runner.slots.resize = runner.resize
        with runner.hold_engines():
            runner.run(tasks(range(12)), done.append)
            self.share.resize(2)
            self.until(lambda: self.running() == 2)
            self.share.resize(5)
            # These matches take no time: four engines could play them all before the fifth is there. So they
            # are held back until it is, and the engines kept waiting for them do not count as idle.
            self.share.patience = 60
            five = lambda task: self.until(lambda: runner.slots.used == 5)
            runner.run([{**task, 'prepare': five} for task in tasks(range(12, 60))], done.append)
        runner.slots.leave()
        self.assertEqual(sorted(run['seed'] for run in done), list(range(60)))
        self.gone()

    def test_matches_no_engine_holds_are_taken_back_and_the_engines_play_on(self):
        runner, tasks, done = self.own('a', match={str(seed): .1 for seed in range(200)})
        every, asked = tasks(range(200)), []
        self.assertFalse(runner.take_back())

        def follow(active):
            if len(done) >= 20 and not asked:
                asked.append(runner.take_back())
        with runner.hold_engines():
            runner.run(every, done.append, follow)
            self.assertEqual(asked, [True])
            first = {run['seed'] for run in done}
            # What they played, and what each of the four held at that moment.
            self.assertTrue(20 <= len(done) <= 20+4*8, len(done))
            self.assertEqual(self.running(), 4)
            runner.run([task for task in every if task['seed'] not in first and task['seed'] % 2], done.append)
        runner.slots.leave()
        seeds = [run['seed'] for run in done]
        self.assertEqual((len(seeds), set(seeds)), (len(set(seeds)), first | set(range(1, 200, 2))))
        self.assertEqual(len(self.started), 4)
        self.gone()

    def test_set_piece_episodes_follow_too(self):
        playing, most, lock = [0], [0], threading.Lock()

        def one(runner, task):
            with lock:
                playing[0] += 1
                most[0] = max(most[0], playing[0])
            time.sleep(.02)
            with lock:
                playing[0] -= 1
            return {'seed': task['seed']}
        done = []
        with patch.object(fm27_batch.BatchRunner, 'one', one):
            runner = fm27_batch.BatchRunner('.', 4)
            runner.slots = self.share.join(4)
            runner.slots.demand, runner.slots.resize = runner.wanted, runner.resize
            thread = self.play(runner, [{'seed': seed} for seed in range(300)], done)
            self.until(lambda: most[0] == 4)
            self.share.resize(1)
            self.until(lambda: playing[0] <= 1)
            most[0] = 0
            before = len(done)
            self.until(lambda: len(done) > before+10)
            self.assertEqual(most[0], 1)
            self.share.resize(7)
            self.until(lambda: most[0] == 7)
            thread.join()
        self.assertEqual(sorted(run['seed'] for run in done), list(range(300)))


for name in [name for name in dir(test_worker_share.SharedEngines) if name.startswith('test_')]:
    setattr(EngineTests, name, None)


def resize(runner, workers):
    runner.workers = workers


class ChangeTests(test_queue.QueueCase):
    def setUp(self):
        super().setUp()
        app.DesktopWarmRunner.resize = resize

    def change(self, workers, status=200):
        return self.post('/api/queue/workers', {'workers': workers}, status)

    def workers(self):
        return self.get('/api/queue')['workers']

    def test_it_is_applied_to_what_plays_and_to_nothing_else(self):
        self.assertFalse(self.workers()['resizable'])
        self.assertEqual(self.change(3, 400)['error'], '没有正在进行的实验')
        a, b = self.add(), self.add()
        self.until(lambda: self.order == [a])
        self.assertEqual((self.workers()['number'], self.workers()['resizable']), (4, True))
        self.assertEqual(self.change(2)['workers']['number'], 2)
        runner = app.JOBS[a]['_runner']
        self.assertEqual((runner.workers, runner.slots.limit, app.JOBS[a]['workers'], app.JOBS[b]['workers']), (2, 2, 2, 4))
        for wrong in (0, 257, 1.5, '3', None):
            self.change(wrong, 400)
        self.allow(a)
        self.allow(b)
        self.ended(a, b)
        self.assertEqual((len(self.played[a]), len(set(self.played[a]))), (4, 4))

    def test_it_holds_after_a_pause_and_after_a_restart(self):
        a = self.add()
        self.until(lambda: self.order == [a])
        self.change(2)
        self.post('/api/pause', {'id': a})
        self.ended(a, status='paused')
        self.post('/api/resume', {'id': a, 'workers': 6}, 202)
        self.until(lambda: '_runner' in app.JOBS[a])
        self.assertEqual((app.JOBS[a]['workers'], app.JOBS[a]['_runner'].workers), (2, 2))
        self.post('/api/pause', {'id': a})
        self.ended(a, status='paused')
        test_queue.RestartTests.reopen(self)
        self.post('/api/resume', {'id': a, 'workers': 6}, 202)
        self.assertEqual(app.JOBS[a]['workers'], 2)
        # Without a change the number on the page counts, as before.
        b = self.add()
        self.allow(a)
        self.until(lambda: b in self.order)
        self.post('/api/pause', {'id': b})
        self.ended(b, status='paused')
        self.post('/api/resume', {'id': b, 'workers': 6}, 202)
        self.assertEqual(app.JOBS[b]['workers'], 6)

    def test_experiments_that_play_at_once_share_the_new_number(self):
        self.at_once(2)
        a, b = self.add(), self.add(workers=2)
        self.until(lambda: {a, b} <= set(self.order))
        self.assertEqual(self.workers()['number'], 4)
        self.assertEqual(self.change(1, 400)['error'], '同时进行 2 项实验，并行数至少为 2')
        self.change(7)
        targets = app.POOL.share.targets
        with app.POOL.share.lock:
            self.assertEqual(sorted(targets().values()), [3, 4])

    def test_while_finished_matches_are_checked_the_new_number_is_kept_for_the_engines(self):
        a = self.add()
        self.until(lambda: self.order == [a])
        self.allow(a, 2)
        self.until(lambda: len(self.played.get(a, ())) == 2)
        self.post('/api/pause', {'id': a})
        self.ended(a, status='paused')
        seen, go = threading.Event(), threading.Event()
        check = app.check_finished_runs

        def slow(*args):
            seen.set()
            go.wait()
            return check(*args)
        with patch.object(app, 'check_finished_runs', slow):
            self.post('/api/resume', {'id': a, 'workers': 4}, 202)
            seen.wait()
            self.assertTrue(self.workers()['resizable'])
            self.change(3)
            go.set()
            self.until(lambda: '_runner' in app.JOBS[a])
        self.assertEqual((app.JOBS[a]['_runner'].workers, app.JOBS[a]['_slots'].limit), (3, 3))

    def test_an_older_engine_keeps_its_number(self):
        with patch.object(app.DesktopWarmRunner, 'feeds', False, create=True):
            a = self.add()
            self.until(lambda: self.order == [a])
            self.assertFalse(self.workers()['resizable'])
            self.assertEqual(self.change(2, 400)['error'], '此实验进行中不能更改并行数')
            self.assertEqual(app.JOBS[a]['workers'], 4)

    def test_more_matches_for_a_finished_experiment_use_the_number_on_the_page(self):
        self.assertEqual(desktop_queue.own_workers({'workers': 3, 'workers_changed': True}, 8), 3)
        self.assertEqual(desktop_queue.own_workers({'workers': 3}, 8), 8)


class SeriesTests(test_series.SearchCase):
    def setUp(self):
        super().setUp()
        app.DesktopWarmRunner.resize = resize

    def test_the_later_searches_and_the_final_round_follow(self):
        self.stops = {3: [('/api/queue/workers', None)]}
        post = self.post
        self.post = lambda path, data, status=200: post(path, {'workers': 3} if path == '/api/queue/workers' else data, status)
        self.begin(workers=1)
        self.work()
        self.assertEqual([(job['status'], job['workers'], bool(job.get('workers_changed'))) for job in self.jobs()], [('complete', 3, True)] * 3)

    def test_the_final_round_has_the_last_number_chosen(self):
        post, chosen = self.post, iter((3, 6))
        self.post = lambda path, data, status=200: post(path, {'workers': next(chosen)} if path == '/api/queue/workers' else data, status)
        second = []

        def resized(app_, job, real=series.settled):
            if not second:  # the first search has ended: the next choice comes while the second one plays
                second.append(job['id'])
                self.stops[len(self.played) + 20] = [('/api/queue/workers', None)]
            return real(app_, job)
        self.stops = {3: [('/api/queue/workers', None)]}
        with patch.object(series, 'settled', resized):
            self.begin(workers=1)
            self.work()
        self.assertEqual([(job['status'], job['workers']) for job in self.jobs()], [('complete', 3), ('complete', 6), ('complete', 6)])


for base, case in ((test_queue.QueueCase, ChangeTests), (test_series.SearchCase, SeriesTests)):
    assert not [name for name in dir(base) if name.startswith('test_')]

if __name__ == '__main__':
    unittest.main()
