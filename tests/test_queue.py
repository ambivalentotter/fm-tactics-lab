"""The queue of experiments: order, several at once, pausing, failures and a restart."""
import hashlib
import json
import threading
import time
import unittest
from unittest.mock import patch

from server_inputs import app, scenario, stop_packing
import desktop_match_files as match_files
import desktop_packing as packing
import desktop_queue
import desktop_resume
import match_packs
from test_history import HistoryCase, match


class QueueCase(HistoryCase):
    def setUp(self):
        super().setUp()
        for patcher in (patch.object(app.POOL, 'submit', lambda *call: desktop_queue.ExperimentQueue.submit(app.POOL, *call)),
                        patch.object(desktop_resume, 'validate_saved_run')):
            patcher.start()
            self.addCleanup(patcher.stop)
        app.POOL.reset()
        app.POOL.playing.clear()
        test = self
        self.steps, self.played, self.inputs, self.order, self.broken = {}, {}, {}, [], set()
        self.free = False

        class Runner:
            """Plays one match each time the test allows one."""
            counted_sessions = True

            def __init__(self, root, workers, **_):
                self.workers, self.stop, self.asked = workers, threading.Event(), 0

            def wanted(self):
                return self.asked

            def cancel(self):
                self.stop.set()

            def run(self, tasks, result, progress):
                self.asked = len(tasks)
                for task in tasks:
                    name = task['path'].parent.name.rsplit('_', 1)[-1]
                    if name not in test.order:
                        test.order.append(name)
                    while not test.free and not test.step(name).acquire(timeout=.01):
                        progress([])
                        if self.stop.is_set():
                            return
                    if name in test.broken:
                        raise OSError('engine is gone')
                    test.played.setdefault(name, []).append((task['variant'], task['seed']))
                    test.inputs.setdefault(name, set()).add(hashlib.sha256(task['config'].read_bytes()).hexdigest())
                    task['path'].write_text(f"log {task['seed']}", encoding='utf8')
                    xg = int(hashlib.sha256(f"{task['variant']} {task['seed']}".encode()).hexdigest()[:4], 16)/20000
                    teams = [{'xg': xg, 'possession': .5, 'shots': 9, 'shots_on_target': 3, 'completed_passes': 5, 'passes': 10}] * 2
                    teams[1] = {**teams[1], 'xg': 1.6}
                    result({**match(task['seed'], 0), 'verified': True, 'variant': task['variant'], 'log': task['path'].name,
                            'log_sha256': hashlib.sha256(task['path'].read_bytes()).hexdigest(), 'statistics': {'teams': teams}})
                    self.asked -= 1
                    progress([])
        for name in ('DesktopWarmRunner', 'BatchRunner'):
            patcher = patch.object(app, name, Runner)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(self.finish)

    def finish(self):
        """Let everything end, whatever a test left behind."""
        self.free = True
        app.POOL.change(held=False)
        for key in [entry.job['id'] for entry in app.POOL.waiting]:
            self.post('/api/cancel', {'id': key})
        self.until(lambda: not app.POOL.playing)
        app.POOL.reset()
        stop_packing()

    def step(self, name):
        return self.steps.setdefault(name, threading.Semaphore(0))

    def allow(self, name, count=100):
        for _ in range(count):
            self.step(name).release()

    def until(self, test, seconds=20):
        end = time.time()+seconds
        while time.time() < end and not test():
            time.sleep(.01)
        self.assertTrue(test())

    def add(self, name='Mine', count=4, workers=4, **more):
        return self.post('/api/run', {'scenario': scenario(name), 'workers': workers, 'seed_mode': 'fixed', 'first_seed': 1, 'count': count,
                                      **more}, 202)['id']

    def start_plan(self, name='Mine', **changes):
        return self.post('/api/run-tactical-screen', dict(scenario=scenario(name), side=0, home_away=True, opponents='current', phases=[0], workers=4,
                                                          seed_mode='fixed', first_seed=7, **changes), 202)['id']

    def states(self):
        rows = self.get('/api/queue')['experiments']
        return {state: [row['id'] for row in rows if row['state'] == state] for state in ('playing', 'waiting', 'paused')}

    def job(self, name):
        """An experiment, or how it ended if it is not kept."""
        return app.JOBS.get(name) or app.desktop_unkept.told(name)

    def ended(self, *names, status='complete'):
        self.until(lambda: all(self.job(name)['status'] == status and name not in app.POOL.playing for name in names))

    def at_once(self, number):
        return self.post('/api/queue/settings', {'at_once': number})


class OrderTests(QueueCase):
    def test_experiments_play_one_after_another_in_the_order_they_were_added(self):
        a, b, c = self.add(), self.add(), self.add()
        self.until(lambda: self.order == [a])
        self.assertEqual(self.states(), {'playing': [a], 'waiting': [b, c], 'paused': []})
        self.assertEqual(app.JOBS[b]['stage'], '在队列中等待')
        self.allow(a)
        self.ended(a)
        self.until(lambda: self.order == [a, b])
        self.assertIsNone(app.JOBS[b]['stage'])
        self.allow(b)
        self.allow(c)
        self.ended(a, b, c)
        self.assertEqual(self.states(), {'playing': [], 'waiting': [], 'paused': []})
        self.assertEqual(len(self.played[c]), 4)

    def test_waiting_ones_can_be_moved_and_removed(self):
        a, b, c, d = (self.add() for _ in range(4))
        self.post('/api/queue/move', {'id': d, 'place': 0})
        self.assertEqual(self.states()['waiting'], [d, b, c])
        self.post('/api/queue/move', {'id': d, 'place': 1})
        self.assertEqual(self.states()['waiting'], [b, d, c])
        self.post('/api/queue/move', {'id': b, 'place': 99})
        self.assertEqual(self.states()['waiting'], [d, c, b])
        self.assertEqual(self.post('/api/queue/move', {'id': a, 'place': 0}, 400)['error'], '该实验不在等待中')
        self.post('/api/queue/move', {'id': 'nothing', 'place': 0}, 400)
        self.post('/api/cancel', {'id': c})
        self.assertEqual((self.states()['waiting'], self.job(c)['status']), ([d, b], 'cancelled'))
        self.assertEqual(self.post('/api/jobs/delete', {'id': b}, 409)['error'], '请等待实验结束或取消后再删除')
        self.free = True
        self.ended(a, d, b)
        self.assertEqual(self.order, [a, d, b])
        self.assertNotIn(c, self.played)

    def test_what_was_added_does_not_change_afterwards(self):
        mine = scenario('First')
        a = self.add()
        b = self.post('/api/run', {'scenario': mine, 'workers': 4, 'seed_mode': 'fixed', 'first_seed': 7, 'count': 3}, 202)['id']
        expected = hashlib.sha256(app.encode_scenario(app.validate_scenario(mine))).hexdigest()
        mine['teams'][0]['mentality'] = 6
        mine['teams'][0]['tactic_name'] = 'Second'
        self.free = True
        self.ended(a, b)
        self.assertEqual((self.inputs[b], self.played[b]), ({expected}, [('B', 7), ('B', 8), ('B', 9)]))

    def test_one_that_waited_is_read_back_from_its_folder(self):
        a, b = self.add(), self.add(count=3)
        self.assertIsNone(app.POOL.waiting[0].call)
        self.free = True
        self.ended(a, b)
        self.assertEqual(self.played[b], [('B', 1), ('B', 2), ('B', 3)])

    def test_a_waiting_experiment_whose_files_were_changed_fails_and_the_next_one_starts(self):
        a, b, c = self.add(), self.add(), self.add()
        (app.JOBS[b]['_dir']/'B.bin').write_bytes(b'other')
        self.free = True
        self.ended(a, c)
        self.assertEqual((self.job(b)['status'], self.job(b)['error']), ('error', '保存的战术输入已改变'))
        self.assertNotIn(b, self.played)

    def test_the_tactics_of_one_that_waited_are_checked_when_its_turn_comes(self):
        a, b, c, d = self.add(), self.add('Second'), self.add(), self.start_plan(
            'Lab', plan='automatic', kind='role', slots=[9], groups=[], target=.32, confidence=.8, direction='improve', interactions='flag')
        real = app.legality.judge

        def judge(server, tactic, base=None):
            found = real(server, tactic, base)
            if (tactic.get('tactic_name') or '') in ('Second', 'Lab'):
                found.append(dict(level='illegal', kind='rule', phase=0, slot=1, text='changed rule'))
            return found
        with patch.object(app.legality, 'judge', judge):
            self.free = True
            self.ended(a, c)
            self.ended(b, d, status='error')
        for key in (b, d):
            self.assertIn('changed rule', self.job(key)['error'])
            self.assertNotIn(key, self.played)

    def test_one_with_the_players_state_from_a_save_can_wait_and_pause(self):
        value = scenario()
        for side, team in enumerate(value['teams']):
            team['roster_size'] = 20
            for index, player in enumerate(team['players']):
                player['source_uid'] = 1000*(side+1)+index
        value['save_player_state'] = {str(1000*(side+1)+index): {'condition': 9000} for side in (0, 1) for index in range(20)}
        a, b = self.add(), self.post('/api/run', {'scenario': value, 'workers': 1, 'seed_mode': 'fixed', 'first_seed': 1, 'count': 4}, 202)['id']
        self.allow(a)
        self.allow(b, 2)
        self.until(lambda: len(self.played.get(b, ())) == 2)
        self.assertTrue(self.post('/api/pause', {'id': b})['accepted'])
        self.ended(b, status='paused')
        self.free = True
        self.post('/api/resume', {'id': b, 'workers': 1}, 202)
        self.ended(b)
        self.assertEqual(self.played[b], [('B', seed) for seed in (1, 2, 3, 4)])

    def test_a_failure_or_a_cancel_does_not_stop_the_queue(self):
        a, b, c = self.add(), self.add(), self.add()
        self.until(lambda: self.order == [a])
        self.broken.add(b)
        self.post('/api/cancel', {'id': a})
        self.allow(b)
        self.allow(c)
        self.ended(c)
        self.assertEqual([self.job(key)['status'] for key in (a, b, c)], ['cancelled', 'error', 'complete'])
        self.assertIn('engine is gone', self.job(b)['error'])

    def test_an_error_before_the_first_match_does_not_stop_the_queue(self):
        a, b = self.add(), self.add()
        with patch.object(app, 'native_host', side_effect=OSError('no host')):
            self.free = True
            self.until(lambda: self.job(b)['status'] == 'error')
        self.assertEqual(app.JOBS[a]['status'], 'complete')


class PauseTests(QueueCase):
    def test_pausing_lets_the_next_one_start_and_resuming_puts_it_at_the_front(self):
        a, b, c = self.add(), self.add(), self.add()
        self.allow(a, 2)
        self.until(lambda: app.JOBS[a]['completed'] == 2)
        self.assertTrue(self.post('/api/pause', {'id': a})['accepted'])
        self.until(lambda: self.order == [a, b])
        self.assertEqual(self.states(), {'playing': [b], 'waiting': [c], 'paused': [a]})
        self.post('/api/resume', {'id': a, 'workers': 4}, 202)
        self.assertEqual(self.states(), {'playing': [b], 'waiting': [a, c], 'paused': []})
        self.assertEqual(self.post('/api/resume', {'id': a, 'workers': 4}, 400)['error'], '该实验正在运行或已在队列中')
        self.free = True
        self.ended(a, b, c)
        self.assertEqual(sorted(self.played[a]), [('B', seed) for seed in (1, 2, 3, 4)])

    def test_one_resumed_while_its_last_turn_ends_does_not_play_twice(self):
        self.at_once(3)
        a = self.add()
        self.until(lambda: self.order == [a])
        self.post('/api/pause', {'id': a})
        self.ended(a, status='paused')
        app.POOL.playing[a] = app.JOBS[a]
        self.post('/api/resume', {'id': a, 'workers': 4}, 202)
        self.assertEqual(self.states()['waiting'], [a])
        del app.POOL.playing[a]
        app.POOL.advance()
        self.allow(a)
        self.ended(a)
        self.assertEqual(len(self.played[a]), 4)

    def test_a_paused_one_leaves_the_list_when_it_is_cancelled(self):
        a = self.add()
        self.until(lambda: self.order == [a])
        self.post('/api/pause', {'id': a})
        self.ended(a, status='paused')
        self.assertEqual(self.states()['paused'], [a])
        self.post('/api/cancel', {'id': a})
        self.assertEqual(self.states()['paused'], [])

    def test_a_stopped_queue_lets_nothing_follow_but_a_new_start_plays(self):
        a, b = self.add(), self.add()
        self.post('/api/queue/stop', {'now': True})
        self.allow(a)
        self.ended(a)
        self.assertEqual(self.states()['waiting'], [b])
        self.until(lambda: self.get('/api/desktop-idle')['idle'])  # its logs are packed first
        c = self.add()
        self.until(lambda: self.order == [a, c])
        self.assertFalse(self.get('/api/desktop-idle')['idle'])
        d = self.add()
        self.assertEqual(self.states()['waiting'], [b, d])
        self.allow(c)
        self.ended(c)
        self.assertEqual(self.states(), {'playing': [], 'waiting': [b, d], 'paused': []})
        self.free = True
        self.post('/api/queue/start', {'now': True})
        self.ended(b, d)
        self.assertEqual(self.order, [a, c, b, d])
        self.assertFalse(self.get('/api/queue')['held'])


class SeveralTests(QueueCase):
    def test_two_at_once_share_the_workers_and_the_rest_waits(self):
        self.at_once(2)
        a, b, c = self.add(workers=5), self.add(workers=5), self.add(workers=5)
        self.until(lambda: sorted(self.order) == sorted([a, b]))
        self.assertEqual((sorted(self.states()['playing']), self.states()['waiting']), (sorted([a, b]), [c]))
        slots = [app.JOBS[key]['_slots'] for key in (a, b)]
        # Each match still to be played is a use for a worker; with four left each both could use four.
        self.until(lambda: sorted(part.target() for part in slots) == [2, 3])
        self.allow(a)
        self.ended(a)
        self.until(lambda: c in self.order)
        self.free = True
        self.ended(a, b, c)
        self.assertEqual(app.POOL.share.members, [])

    def test_never_more_experiments_than_workers(self):
        self.at_once(5)
        a, b, c = (self.add(workers=2) for _ in range(3))
        self.until(lambda: len(self.order) == 2)
        self.assertEqual(self.states()['waiting'], [c])
        self.free = True
        self.ended(a, b, c)

    def test_raising_the_number_starts_more_at_once(self):
        a, b = self.add(), self.add()
        self.assertEqual(self.at_once(2)['at_once'], 2)
        self.until(lambda: len(self.order) == 2)
        for wrong in (0, 33, 1.5, '2', None):
            self.post('/api/queue/settings', {'at_once': wrong}, 400)

    def test_a_kind_that_plays_alone_waits_until_nothing_plays_and_nothing_joins_it(self):
        self.at_once(2)
        a, b = self.add(), self.add()
        self.until(lambda: len(self.order) == 2)
        season, d = self.add(), self.add()
        lone = patch.object(desktop_queue, 'alone', lambda job: job['id'] == season)
        lone.start()
        self.addCleanup(lone.stop)
        self.at_once(4)
        self.assertEqual(self.states()['waiting'], [season, d])   # nothing overtakes it either
        self.allow(a)
        self.ended(a)
        self.assertEqual(self.states()['waiting'], [season, d])
        self.allow(b)
        self.until(lambda: season in self.order)
        self.assertEqual(self.states(), {'playing': [season], 'waiting': [d], 'paused': []})
        self.allow(season)
        self.until(lambda: d in self.order)

    def test_the_same_matches_as_alone(self):
        alone = []
        self.free = True
        for count, first in ((5, 1), (6, 50)):
            key = self.add(count=count, first_seed=first)
            self.ended(key)
            alone.append((sorted(self.played[key]), self.inputs[key], app.JOBS[key]['metrics']))
        self.at_once(2)
        together = [self.add(count=5, first_seed=1), self.add(count=6, first_seed=50)]
        self.ended(*together)
        self.assertEqual([(sorted(self.played[key]), self.inputs[key], app.JOBS[key]['metrics']) for key in together], alone)
        for key in together:
            # One log for each match. The logs of a finished experiment are packed behind it, so they are loose or packed.
            folder, runs = app.JOBS[key]['_dir'], app.JOBS[key]['runs']
            names = {path.name for path in folder.glob('*_seed_*.jsonl')} | {name for name in match_files.packed_in(folder).files if name.endswith('.jsonl')}
            self.assertEqual((names, len(names)), ({run['log'] for run in runs}, app.JOBS[key]['completed']))
            self.assertEqual([match_files.read(folder, run['log']).decode() for run in runs], [f"log {run['seed']}" for run in runs])


class PlannedTests(QueueCase):
    """Experiments planned in rounds: each round follows from the results of the ones before."""
    def test_the_same_rounds_and_results_as_alone(self):
        plan = dict(plan='automatic', kind='role', slots=[9], groups=[], target=.32, confidence=.8, direction='improve', interactions='flag')

        def outcome(key):
            self.until(lambda: app.JOBS[key]['status'] not in ('queued', 'running'), 300)
            self.ended(key)
            job = app.JOBS[key]
            return sorted(self.played[key]), json.dumps(job['tactical_report'], sort_keys=True), job['total']
        self.free = True
        alone = outcome(self.start_plan(**plan))
        self.assertGreater(len(alone[0]), 100)
        self.at_once(2)
        other, beside = self.add(count=60), self.start_plan(**plan)
        # One more that waits and is read back from its folder.
        waited = self.start_plan(**plan)
        self.assertIn(waited, self.states()['waiting'])
        self.assertEqual([outcome(beside), outcome(waited)], [alone, alone])
        self.ended(other)


class PackingTests(QueueCase):
    """The logs of experiments that play at once are packed, each in its own folder."""
    def setUp(self):
        super().setUp()
        for patcher in (patch.object(packing, 'GROUP', 2), patch.object(match_packs, 'FILES_PER_PACK', 2)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def logs(self, name):
        """The logs of an experiment as the app reads them, and the names of the loose ones."""
        job = app.JOBS[name]
        loose = [path.name for path in job['_dir'].iterdir() if path.name.endswith('.jsonl')]
        return [match_files.read(job['_dir'], run['log']).decode() for run in job['runs']], loose

    def packs(self, name):
        return len(match_packs.packs(app.JOBS[name]['_dir']))

    def packed(self):
        self.until(lambda: not app.PACKING.busy())

    def test_two_at_once_one_paused_and_continued(self):
        self.at_once(2)
        a, b = self.add(count=7), self.add(count=7, first_seed=20)
        self.until(lambda: len(self.order) == 2)
        self.allow(a, 3)
        self.until(lambda: app.JOBS[a]['completed'] == 3)
        self.post('/api/pause', {'id': a})
        self.ended(a, status='paused')
        self.allow(b)
        self.ended(b)
        self.packed()
        self.assertEqual(self.logs(b), ([f'log {seed}' for seed in range(20, 27)], []))
        self.assertEqual(self.logs(a)[0], [f'log {seed}' for seed in (1, 2, 3)])
        self.post('/api/resume', {'id': a, 'workers': 4}, 202)
        self.allow(a)
        self.ended(a)
        self.packed()
        self.assertEqual(self.logs(a), ([f'log {seed}' for seed in range(1, 8)], []))

    def test_one_is_deleted_while_the_other_packs(self):
        self.at_once(2)
        a, b = self.add(count=4), self.add(count=6, first_seed=20)
        self.until(lambda: len(self.order) == 2)
        folder, other = app.JOBS[a]['_dir'], app.JOBS[b]['_dir']
        entered, go, real = threading.Event(), threading.Event(), match_packs.write

        def slow(directory, *rest, **options):
            if directory == other:
                entered.set()
                go.wait(20)
            return real(directory, *rest, **options)
        with patch.object(match_packs, 'write', slow):
            self.allow(b, 4)
            self.until(lambda: app.JOBS[b]['completed'] == 4)
            app.persist(app.JOBS[b])
            self.assertTrue(entered.wait(20))
            self.allow(a, 1)
            self.until(lambda: app.JOBS[a]['completed'] == 1)
            self.post('/api/cancel', {'id': a})
            self.ended(a, status='cancelled')
            self.post('/api/jobs/delete', {'id': a})
            self.assertEqual((folder.exists(), a in app.JOBS, go.is_set()), (False, False, False))
            go.set()
            self.allow(b)
            self.ended(b)
            self.packed()
        self.assertFalse(folder.exists())
        self.assertEqual(self.logs(b), ([f'log {seed}' for seed in range(20, 26)], []))

    def test_a_stopped_queue_does_not_keep_a_finished_experiment_loose(self):
        a, b = self.add(), self.add()
        self.post('/api/queue/stop', {'now': True})
        self.allow(a)
        self.ended(a)
        self.packed()
        self.assertEqual((self.logs(a)[1], self.states()['waiting']), ([], [b]))


class RefusalTests(QueueCase):
    def test_what_clashes_is_refused_and_says_what_has_to_end(self):
        a = self.add(name='Press')
        self.until(lambda: self.order == [a])
        name = app.JOBS[a]['name']
        self.assertEqual(self.post('/api/engine/select', {'path': 'x'}, 409)['error'], f'请等待或取消实验“{name}”，然后再更换游戏目录')
        self.add()
        self.assertEqual(self.post('/api/engine/select', {'path': 'x'}, 409)['error'], '请等待或取消进行中和等待中的 2 项实验，然后再更换游戏目录')
        with self.assertRaisesRegex(ValueError, '然后再生成真实AI战术'):
            app.require_league_idle('生成真实AI战术')
        app.require_league_idle()

    def test_reading_a_save_goes_on_beside_matches(self):
        a = self.add()
        self.until(lambda: self.order == [a])
        with patch.object(app.SAVE_LIBRARY, 'begin_opponents', return_value={'status': 'reading'}), \
                patch.object(app.SAVE_LIBRARY, 'load_team', return_value={'loaded': True}):
            self.assertEqual(self.post('/api/save/opponents', {'id': 'x', 'club_uid': 1}), {'status': 'reading'})
            self.assertEqual(self.post('/api/save/load', {'id': 'x', 'club_uid': 1, 'tactic_index': 0, 'scenario': {}}), {'loaded': True})

    def test_nothing_starts_while_tactics_are_generated(self):
        a, b = self.add(), self.add()
        with patch.object(app.SAVE_LIBRARY, 'real_active', {'key': 'x'}):
            self.allow(a)
            self.ended(a)
            time.sleep(.1)
            self.assertEqual(self.states()['waiting'], [b])
        self.until(lambda: self.order == [a, b])   # looked again by itself


class PreparationTests(QueueCase):
    def prepare(self, go, fail=None):
        """An experiment from a save, as create_save_job adds one: it is prepared first, then submits what plays it."""
        made = self.add(name='Save')
        job = app.JOBS[made]
        entry = app.POOL.entry(job)
        self.assertIsNotNone(entry)
        app.POOL.waiting.remove(entry)
        job.update(preparing=True)
        play = app.POOL._read_back(job)

        def prepare(job):
            if not app.picked_up(job):
                return
            go.wait(10)
            if fail:
                job.update(status='error', preparing=False, error=fail)
                return app.released(job)
            job.update(preparing=False)
            app.POOL.submit(*play)
        app.POOL.submit(prepare, job)
        return made

    def test_it_is_prepared_while_others_play_and_keeps_its_place(self):
        go = threading.Event()
        a = self.add()
        save = self.prepare(go)
        b = self.add()
        self.assertEqual(self.states()['waiting'], [save, b])
        self.assertEqual(self.post('/api/save/opponents', {'id': 'x', 'club_uid': 1}, 400)['error'], '正在为新实验读取存档中的对手，请稍候')
        go.set()
        self.until(lambda: not app.JOBS[save].get('preparing'))
        self.assertEqual(self.states()['waiting'], [save, b])
        self.free = True
        self.ended(a, save, b)
        self.assertEqual(self.order, [a, save, b])

    def test_one_still_being_prepared_does_not_hold_up_the_next(self):
        go = threading.Event()
        a = self.add()
        save = self.prepare(go)
        b = self.add()
        self.allow(a)
        self.until(lambda: self.order == [a, b])
        go.set()
        self.free = True
        self.ended(a, b, save)

    def test_a_failed_preparation_and_a_cancelled_one_leave_the_queue(self):
        go = threading.Event()
        a = self.add()
        failed, cancelled = self.prepare(go, fail='no roster'), self.prepare(go)
        self.until(lambda: app.JOBS[failed].get('_picked'))
        self.post('/api/cancel', {'id': cancelled})
        go.set()
        self.until(lambda: self.states()['waiting'] == [])
        self.assertEqual([self.job(key)['status'] for key in (a, failed, cancelled)], ['running', 'error', 'cancelled'])

    def test_cancelling_during_the_preparation(self):
        go = threading.Event()
        a = self.add()
        save = self.prepare(go)
        self.until(lambda: app.JOBS[save].get('_picked'))
        self.post('/api/cancel', {'id': save})
        go.set()
        self.until(lambda: self.job(save)['status'] == 'cancelled')
        self.assertEqual(self.states(), {'playing': [a], 'waiting': [], 'paused': []})


class RestartTests(QueueCase):
    def reopen(self):
        """What is on disk now, opened by a new program. The old one's threads end on folders of their own objects."""
        before = dict(app.JOBS)
        saved = {path: path.read_bytes() for path in self.runs.rglob('*') if path.is_file()}
        self.free = True
        app.POOL.closing = True
        self.until(lambda: not app.POOL.playing)
        stop_packing()
        match_files.INDEXES.clear()
        app.POOL.closing = False
        self.free = False
        for path in [path for path in self.runs.rglob('*') if path.is_file() and path not in saved]:
            path.unlink()
        for path, content in saved.items():
            path.write_bytes(content)
        self.order.clear()
        self.played.clear()
        self.start()
        return before

    def test_waiting_ones_keep_their_order_and_nothing_starts_by_itself(self):
        self.at_once(2)
        a, b, c, d = (self.add(count=4+index, workers=2) for index in range(4))
        self.until(lambda: len(self.order) == 2)
        self.allow(a, 2)
        self.until(lambda: app.JOBS[a]['completed'] == 2)
        app.persist(app.JOBS[a])
        self.post('/api/queue/move', {'id': d, 'place': 0})
        self.reopen()
        state = self.get('/api/queue')
        self.assertEqual((state['at_once'], state['held']), (2, True))
        self.assertEqual(self.states(), {'playing': [], 'waiting': [d, c], 'paused': self.states()['paused']})
        self.assertEqual(sorted(self.states()['paused']), sorted([a, b]))
        self.assertEqual([app.JOBS[key]['status'] for key in (a, b, c, d)], ['paused', 'paused', 'queued', 'queued'])
        self.assertEqual(app.JOBS[a]['completed'], 2)
        time.sleep(.1)
        self.assertEqual(self.order, [])
        self.free = True
        self.post('/api/queue/start', {'now': True})
        self.ended(c, d)
        self.assertEqual((len(self.played[c]), len(self.played[d])), (6, 7))
        self.post('/api/resume', {'id': a, 'workers': 2}, 202)
        self.ended(a)
        self.assertEqual(sorted(self.played[a]), [('B', 3), ('B', 4)])

    def test_an_old_waiting_experiment_is_not_forgotten(self):
        a, b = self.add(), self.add()
        for index in range(45):
            folder = self.runs/f'29990101_{index:06d}_x{index}'
            folder.mkdir()
            (folder/'summary.json').write_text(json.dumps({'id': f'x{index}', 'status': 'complete', 'completed': 0, 'total': 0, 'runs': [],
                                                           'created': 1, 'name': 'x'}), encoding='utf8')
        self.reopen()
        self.assertEqual(self.states()['waiting'], [b])

    def test_a_damaged_queue_file_loses_no_experiment(self):
        a, b = self.add(), self.add()
        self.until(lambda: self.order == [a])
        (self.runs/'queue.json').write_text('{"wait')
        self.reopen()
        self.assertEqual((app.JOBS[a]['status'], app.JOBS[b]['status']), ('paused', 'paused'))
        self.assertEqual((self.states()['waiting'], sorted(self.states()['paused'])), ([], sorted([a, b])))

    def test_one_that_was_still_being_prepared_is_marked_interrupted(self):
        self.save(status='running')
        folder, _ = self.save('two', status='queued', preparing=True)
        (self.runs/'queue.json').write_text(json.dumps({'version': 1, 'at_once': 1, 'waiting': ['two'], 'paused': []}))
        self.start()
        self.assertEqual([app.JOBS[key]['status'] for key in ('one', 'two')], ['interrupted', 'interrupted'])
        self.assertEqual(self.states(), {'playing': [], 'waiting': [], 'paused': []})

    def test_the_file_is_written_only_when_there_is_something_to_keep(self):
        a = self.add()
        self.allow(a)
        self.ended(a)
        self.assertFalse((self.runs/'queue.json').exists())


del HistoryCase

if __name__ == '__main__':
    unittest.main()
