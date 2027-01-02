"""An engine check that is only slow does not count as a missing engine."""
import os
import subprocess
import threading
import unittest
from unittest.mock import patch

from server_inputs import app
import desktop_engine as engine
import test_store_installations as stores


class SlowEngine(stores.StoreInstallations):
    """Made-up game files, and a stand-in for the native check that answers when it is told to."""
    def setUp(self):
        super().setUp()
        self.answer, self.asked = threading.Event(), []
        self.addCleanup(engine.settled)
        self.addCleanup(self.answer.set)
        start = patch.object(engine, 'PATIENCE', .2)
        start.start()
        self.addCleanup(start.stop)
        self.game = self.install('game', 'steam', stores.reference('steam_27_2_1_')['reference_sha256'])

    def check(self, command, env, timeout=None, **more):
        self.asked.append(timeout)
        if not self.answer.wait(min(timeout, 20)):
            raise subprocess.TimeoutExpired(command, timeout)
        return super().check(command, env, **more)

    def test_the_start_goes_on_while_the_check_runs(self):
        status = engine.initialize(self.root, self.game)
        self.assertEqual((status['reason'], status['can_simulate']), ('checking', False))
        # The rules of this build are known already.
        self.assertEqual(status['tactic_version'], '1b020001')
        with self.assertRaisesRegex(ValueError, '正在检查比赛引擎'):
            engine.require_available(status)
        # Asked again meanwhile, the same check goes on.
        self.assertEqual(engine.initialize(self.root, self.game)['reason'], 'checking')
        self.assertEqual(len(self.asked), 1)
        self.assertGreaterEqual(self.asked[0], 300)  # much longer than any engine that works has needed
        self.answer.set()
        self.assertTrue(engine.settled()['can_simulate'])
        self.assertTrue(engine.initialize(self.root, self.game)['can_simulate'])
        self.assertEqual(len(self.asked), 2)

    def test_another_folder_waits_until_the_check_has_ended(self):
        engine.initialize(self.root, self.game)
        other = self.install('other', 'steam', stores.reference('steam_27_2_1_')['reference_sha256'])
        with self.assertRaisesRegex(ValueError, '正在检查比赛引擎'):
            engine.initialize(self.root, other)
        self.answer.set()
        engine.settled()
        with patch.object(engine, 'PATIENCE', 20):
            self.assertEqual(engine.initialize(self.root, other)['selected_game_root'], str(other.resolve()))

    def test_a_check_that_never_ends_is_named_and_can_be_repeated(self):
        with patch.object(engine, 'CHECK_LIMIT', .1), patch.object(engine, 'CHECK_WAIT', 0), patch.object(engine, 'PATIENCE', 20):
            status = engine.initialize(self.root, self.game)
        self.assertEqual((status['reason'], status['can_simulate']), ('check_timed_out', False))
        self.assertIn('仍未完成', status['message'])
        self.assertNotIn('--check-image', status['message'])
        # Nothing says that the files changed: they are not read again.
        self.assertTrue((self.data/'engine_file_hashes.json').is_file())
        self.answer.set()
        with patch.object(engine, 'PATIENCE', 20):
            self.assertTrue(engine.initialize(self.root, self.game)['can_simulate'])

    def test_a_check_that_crashed_is_repeated_and_a_refusal_is_not(self):
        row = b'{"event": "native_engine_compatibility", "compatible": %s}'
        good, refused, crashed = (0, row % b'true'), (99, row % b'false'), (0xC0000005, b'')
        for answers, tries, code in (([crashed, good], 2, 0), ([refused, good], 1, 99), ([crashed] * 9, 3, 0xC0000005),
                                     ([None, good], 2, 0), ([OSError('busy'), good], 2, 0)):
            asked = []

            def run(command, **options):
                asked.append(command)
                answer = answers[len(asked) - 1]
                if answer is None:
                    raise subprocess.TimeoutExpired(command, options['timeout'])
                if isinstance(answer, OSError):
                    raise answer
                return subprocess.CompletedProcess(command, *answer, b'')
            with patch.object(engine.subprocess, 'run', run), patch.object(engine, 'CHECK_WAIT', 0):
                self.assertEqual((engine.ask_image(['x'], {})[0], len(asked)), (code, tries))

    def test_what_a_run_repaired_is_added_to_the_experiment(self):
        class Runner:
            start_retries, engine_restarts, set_aside, replays, troubles = 0, 2, 1, {'a': 3}, [{'seed': 1}]
        job = {'engine_restarts': 1}
        repairs = app.Repairs(job, Runner)
        repairs.note()
        Runner.troubles = Runner.troubles + [{'seed': 2}]
        repairs.note()
        self.assertEqual(job, {'engine_restarts': 3, 'replayed_matches': 1, 'set_aside_matches': 1,
                               'failure_history': [{'seed': 1}, {'seed': 2}]})

    def test_the_server_takes_the_result_over_when_it_comes(self):
        before = app.ENGINE_COMPATIBILITY, app.ENGINE_DLL_SHA256, dict(app.CATALOG)
        self.addCleanup(lambda: (app.__dict__.update(ENGINE_COMPATIBILITY=before[0], ENGINE_DLL_SHA256=before[1]),
                                 app.CATALOG.clear(), app.CATALOG.update(before[2])))
        with patch.object(app, 'ROOT', self.root):
            app.use_engine(engine.initialize(self.root, self.game))
            self.assertEqual(app.ENGINE_COMPATIBILITY['reason'], 'checking')
            self.answer.set()
            app.follow_engine_check().join(20)
        self.assertTrue(app.ENGINE_COMPATIBILITY['can_simulate'])
        self.assertEqual(app.ENGINE_DLL_SHA256, app.ENGINE_COMPATIBILITY['actual_dll_sha256'])

    def test_reading_and_writing_a_tactic_wait_as_long(self):
        asked = []

        def run(command, **options):
            asked.append(options['timeout'])
            raise subprocess.TimeoutExpired(command, options['timeout'])
        folder = self.data/'fmf'
        folder.mkdir()
        with patch.object(app.subprocess, 'run', run), patch.object(app, 'ENGINE_COMPATIBILITY', {'can_simulate': True}), \
                patch.object(app, 'native_host', return_value=self.root/'host.exe'), patch.dict(os.environ, FM27_EXPECTED_DLL_SHA256='a'):
            self.assertRaises(ValueError, app.read_native_fmf, folder)
            self.assertRaises(ValueError, app.write_native_fmf, folder, app.validate_scenario(app.DEFAULT), 0, 'T')
        self.assertEqual([timeout >= 300 for timeout in asked], [True, True])


for name in [name for name in dir(stores.StoreInstallations) if name.startswith('test_')]:
    setattr(SlowEngine, name, None)
# Only the stand-in of this file is run here.
stores = type('stores', (), {'reference': staticmethod(stores.reference)})


if __name__ == '__main__':
    unittest.main()
