"""Starting the game while experiments play, with a made-up Steam and a made-up list of processes.

Nothing here looks at the real ones, and nothing is started."""
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from server_inputs import app
import desktop_game_start as game_start
import fm27_batch
from test_queue import QueueCase

GAME = r'D:\Games\Football Manager 27'
OTHERS = 900  # a program that is not this one


class MadeUp:
    """A computer on which Steam counts the engines and the game, as the real one does."""

    def __init__(self):
        self.engines, self.games, self.opened = {}, [], []
        self.starts, self.late, self.steam = True, False, True

    def processes(self):
        found = {1: (0, 'explorer.exe'), OTHERS: (1, 'python.exe'), os.getpid(): (1, 'python.exe')}
        if self.steam:
            found[2] = (1, 'steam.exe')
        # Like the real one: a process that makes the desktop, and the engine itself.
        number = 1000
        for parent, count in self.engines.items():
            for _ in range(count):
                found[number], found[number+1] = (parent, 'fm27simulator.exe'), (number, 'fm27simulator.exe')
                number += 2
        found.update({5000+place: (2, 'fm.exe') for place in range(len(self.games))})
        return found

    def path(self, pid):
        return self.games[pid-5000]

    def steam_counts(self):
        return self.late or bool(self.games or any(self.engines.values()))

    def open(self, address):
        self.opened.append((address, [job['status'] for job in app.POOL.playing.values()], dict(self.engines)))
        if self.starts:
            self.games.append(GAME+r'\fm.exe')


class GameCase(QueueCase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.signal = Path(folder.name)/'hold-matches'
        self.computer = MadeUp()
        for patcher in (patch.object(app, 'GAME', game_start.GameStart(app, self.computer)),
                        patch.dict(app.ENGINE_COMPATIBILITY, adapter='steam'),
                        patch.dict(os.environ, FM27_GAME_ROOT=GAME, FM27_HOLD_FOLDER=folder.name),
                        patch.object(game_start, 'LOOK', .01), patch.object(game_start, 'PAUSE_LIMIT', .5),
                        patch.object(game_start, 'START_LIMIT', .5), patch.object(game_start, 'HOLD_AGAIN', .05),
                        patch.object(game_start.Computer, 'open', side_effect=AssertionError('the real one'))):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(self.settle)

    def settle(self):
        """Before the patches go: nothing of this may still be at work."""
        self.computer.engines.clear()
        thread = app.GAME.thread
        while thread and thread.is_alive():
            app.GAME.resume()
            thread.join(.05)

    def state(self):
        return self.get('/api/game')

    def press(self, status=200):
        return self.post('/api/game/start', {'now': True}, status)

    def over(self, message):
        self.until(lambda: self.state()['step'] is None)
        self.assertEqual(self.state()['message'], message)
        self.assertFalse(app.POOL.blocked)
        self.until(lambda: not self.signal.exists())


class StartTests(GameCase):
    def test_what_plays_is_paused_then_the_game_is_opened_and_the_matches_go_on(self):
        self.at_once(2)
        a, b, c = self.add(), self.add(), self.add()
        self.until(lambda: len(self.order) == 2)
        self.allow(a, 2)
        self.until(lambda: app.JOBS[a]['completed'] == 2)
        self.computer.engines = {os.getpid(): 3}
        self.assertEqual(self.press(), {'available': True, 'step': 'pausing', 'message': '正在暂停比赛', 'busy': True, 'offer': False})
        self.until(lambda: not app.POOL.playing)
        self.assertEqual((self.states()['waiting'], self.computer.opened), ([c], []))  # an engine of ours is left
        self.assertTrue(self.signal.exists())
        self.computer.engines = {}
        self.over('Football Manager 已启动')
        self.assertEqual(self.computer.opened, [('steam://rungameid/4530370', [], {})])
        self.until(lambda: len(app.POOL.playing) == 2)
        self.assertEqual((sorted(self.states()['playing']), self.states()['waiting']), (sorted([a, b]), [c]))
        self.free = True
        self.ended(a, b, c)
        for key in (a, b, c):
            self.assertEqual(sorted(seed for _, seed in self.played[key]), [1, 2, 3, 4])  # none twice, none left out

    def test_an_experiment_the_user_had_paused_stays_paused(self):
        a = self.add()
        self.until(lambda: self.order == [a])
        self.post('/api/pause', {'id': a})
        self.ended(a, status='paused')
        b = self.add()
        self.until(lambda: self.order == [a, b])
        self.press()
        self.over('Football Manager 已启动')
        self.until(lambda: self.states() == {'playing': [b], 'waiting': [], 'paused': [a]})

    def test_one_that_waits_for_its_pause_is_still_the_users(self):
        a = self.add()
        self.until(lambda: self.order == [a])
        app.JOBS[a]['_cancel'] = 'pause'  # asked for, and not yet carried out
        self.press()
        self.until(lambda: self.state()['step'] == 'pausing')
        app.JOBS[a]['_runner'].cancel()
        self.over('Football Manager 已启动')
        self.assertEqual(self.states()['paused'], [a])

    def test_a_stopped_queue_stays_stopped(self):
        a, b = self.add(), self.add()
        self.until(lambda: self.order == [a])
        self.post('/api/queue/stop', {'now': True})
        self.press()
        self.over('Football Manager 已启动')
        self.until(lambda: self.states() == {'playing': [a], 'waiting': [b], 'paused': []})
        self.allow(a)
        self.ended(a)
        self.assertEqual(self.states()['waiting'], [b])

    def test_one_cancelled_meanwhile_is_not_taken_up_again(self):
        a = self.add()
        self.until(lambda: self.order == [a])
        self.computer.engines = {OTHERS: 1}
        self.press()
        self.ended(a, status='paused')
        self.post('/api/cancel', {'id': a})
        self.computer.engines = {}
        self.over('Football Manager 已启动')
        self.assertEqual((app.JOBS[a]['status'], app.POOL.playing), ('cancelled', {}))

    def test_a_game_that_runs_already_changes_nothing(self):
        a = self.add()
        self.until(lambda: self.order == [a])
        self.computer.games = [GAME.upper()+r'\FM.EXE']
        self.assertEqual(self.press()['message'], 'Football Manager 已在运行')
        self.assertEqual((self.states()['playing'], self.computer.opened, self.signal.exists()), ([a], [], False))
        self.assertIsNone(app.JOBS[a].get('_cancel') or None)

    def test_another_years_game_is_not_this_one(self):
        self.computer.games = [r'D:\Games\Football Manager 26\fm.exe']
        self.assertFalse(game_start.Seen(self.computer).game)
        self.computer.games.append(None)  # Windows does not say which: better to leave it alone
        self.assertTrue(game_start.Seen(self.computer).game)

    def test_only_the_steam_edition_offers_it(self):
        with patch.dict(app.ENGINE_COMPATIBILITY, adapter='epic'):
            self.assertFalse(self.state()['available'])
            self.assertEqual(self.press(400)['error'], '只有 Steam 版游戏可以从这里启动')

    def test_one_that_cannot_be_paused_is_named_and_nothing_is_touched(self):
        a = self.add()
        self.until(lambda: self.order == [a])
        with patch.object(app, 'resume_refusal', lambda job: 'old'):
            self.assertIn('无法暂停，请等它结束后再启动游戏', self.press(400)['error'])
        self.assertEqual((self.states()['playing'], app.POOL.blocked, self.signal.exists()), ([a], False, False))


class InTheWayTests(GameCase):
    def blocked(self, message):
        self.until(lambda: self.state()['step'] == 'blocked')
        self.assertEqual((self.state()['message'], self.state()['offer'], self.state()['busy']), (message, True, False))
        self.assertEqual(self.computer.opened, [])

    def test_engines_of_others_are_counted_left_alone_and_said(self):
        a = self.add()
        self.until(lambda: self.order == [a])
        self.computer.engines = {OTHERS: 2}
        self.press()
        self.blocked('Steam 仍计入其他程序的 2 个比赛引擎')
        self.assertEqual(self.states()['paused'], [a])
        before = self.signal.stat().st_mtime_ns
        self.until(lambda: self.signal.stat().st_mtime_ns > before)  # the signal is renewed while it holds
        self.post('/api/game/resume', {'now': True})
        self.over('比赛继续进行')
        self.until(lambda: self.states()['playing'] == [a])
        self.assertEqual(self.computer.engines, {OTHERS: 2})

    def test_it_can_be_tried_again(self):
        a = self.add()
        self.until(lambda: self.order == [a])
        self.computer.late = True
        self.press()
        self.blocked('Steam 仍显示 Football Manager 正在运行')
        self.computer.late = False
        self.assertTrue(self.press()['busy'])
        self.over('Football Manager 已启动')
        self.until(lambda: self.states()['playing'] == [a])

    def test_an_engine_of_ours_that_does_not_end_is_said(self):
        self.computer.engines = {os.getpid(): 1}
        self.press()
        self.blocked('本程序还有 1 个比赛引擎没有结束')

    def test_an_experiment_continued_by_hand_is_an_answer(self):
        a = self.add()
        self.until(lambda: self.order == [a])
        self.computer.engines = {OTHERS: 1}
        self.press()
        self.until(lambda: self.state()['step'] == 'blocked')
        self.post('/api/resume', {'id': a, 'workers': 4}, 202)
        self.until(lambda: self.states()['playing'] == [a])
        self.over('')

    def test_the_game_started_by_hand_is_an_answer(self):
        a = self.add()
        self.until(lambda: self.order == [a])
        self.computer.engines = {OTHERS: 1}
        self.press()
        self.until(lambda: self.state()['step'] == 'blocked')
        self.computer.games = [GAME+r'\fm.exe']
        self.over('Football Manager 已启动')
        self.until(lambda: self.states()['playing'] == [a])
        self.assertEqual(self.computer.opened, [])

    def test_a_game_that_does_not_come_up(self):
        a = self.add()
        self.until(lambda: self.order == [a])
        self.computer.starts = False
        self.press()
        self.over('Football Manager 没有启动')
        self.assertEqual(len(self.computer.opened), 1)
        self.until(lambda: self.states()['playing'] == [a])

    def test_windows_cannot_open_the_address(self):
        a = self.add()
        self.until(lambda: self.order == [a])
        with patch.object(self.computer, 'open', side_effect=OSError('no program for it')):
            self.press()
            self.over('未能启动 Football Manager：no program for it')
        self.until(lambda: self.states()['playing'] == [a])


class ClosingTests(GameCase):
    def test_closed_in_between_the_experiment_is_paused_and_can_be_continued(self):
        a = self.add()
        self.until(lambda: self.order == [a])
        self.allow(a, 1)
        self.until(lambda: app.JOBS[a]['completed'] == 1)
        self.computer.engines = {OTHERS: 1}
        self.press()
        self.ended(a, status='paused')
        app.POOL.closing = True
        self.addCleanup(setattr, app.POOL, 'closing', False)
        app.GAME.thread.join(20)
        self.assertEqual((app.GAME.thread.is_alive(), self.computer.opened, self.signal.exists()), (False, [], False))
        app.POOL.closing = False
        app.GAME = game_start.GameStart(app, self.computer)
        self.start()  # the program is opened again
        self.assertEqual((self.states()['paused'], self.state()['step']), ([a], None))
        self.free = True
        self.post('/api/resume', {'id': a, 'workers': 4}, 202)
        self.ended(a)
        self.assertEqual(sorted(seed for _, seed in self.played[a]), [1, 2, 3, 4])

    def test_no_engine_is_ended_by_force_because_of_the_game(self):
        a = self.add()
        self.until(lambda: self.order == [a])
        runner = app.JOBS[a]['_runner']
        runner.cleanup_timeout = fm27_batch.BatchRunner('.').cleanup_timeout
        self.press()
        self.over('Football Manager 已启动')
        self.assertEqual(runner.cleanup_timeout, game_start.ENGINE_PATIENCE)
        text = Path(game_start.__file__).read_text(encoding='utf8')
        for word in ('.kill', 'terminate', 'taskkill', 'SteamAppId', 'steam_appid'):
            self.assertNotIn(word.lower(), text.lower())


class SignalTests(unittest.TestCase):
    def test_without_the_folder_nothing_is_written(self):
        with patch.dict(os.environ), patch.object(Path, 'write_text', side_effect=AssertionError('written')):
            os.environ.pop('FM27_HOLD_FOLDER', None)
            game_start.GameStart(app, MadeUp()).hold(True)

    def test_an_unanswered_question_does_not_hold_scripts_for_ever(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, FM27_HOLD_FOLDER=folder):
            start, signal = game_start.GameStart(app, MadeUp()), Path(folder)/'hold-matches'
            start.hold(True)
            self.assertTrue(signal.exists())
            start.hold(False)
            self.assertFalse(signal.exists())
            start.hold(False)


if __name__ == '__main__':
    unittest.main()
