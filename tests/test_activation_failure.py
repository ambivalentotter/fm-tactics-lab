"""The one answer for a host that the game platform did not let start (exit code 82)."""
import base64
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import source_path  # noqa: F401  (src and a place for the engine, which no test starts)
import desktop_engine as engine
import fm27_career_import
from fm27_batch import BatchRunner

STEAM = {'event': 'native_debug_text', 'text': '[S_API] SteamAPI_Init(): did not locate a running instance of Steam.'}
PENDING = {'event': 'activation_still_pending', 'word': 1}


class ActivationFailureTests(unittest.TestCase):
    def test_three_reasons_and_no_other_exit_code(self):
        odd = [{'event': 'native_debug_text', 'text': None}, {'event': 'native_debug_text'}, {}]
        for rows, kind in ((odd+[STEAM], 'no_steam'), ([PENDING, STEAM], 'no_steam'), (odd+[PENDING], 'pending'), (odd, 'other'), ([], 'other')):
            found, text = engine.activation_failure(82, rows)
            self.assertEqual(found, kind)
            # Only the engine itself can say that Steam is missing; FM27 also runs on other platforms.
            self.assertEqual('Steam' in text, kind == 'no_steam')
        for code in (0, 83, 180, None):
            self.assertIsNone(engine.activation_failure(code, [STEAM, PENDING]))

    def test_a_missing_or_cut_log_is_no_obstacle(self):
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder)/'log.jsonl'
            with self.assertRaisesRegex(ValueError, '未能通过游戏平台激活 FM27.*重试'):
                engine.require_activation(82, log)
            log.write_bytes(json.dumps(STEAM).encode()+b'\n[1]\n{"event":"cut \xe4')
            self.assertEqual(engine.readable_rows(log), [STEAM])
            with self.assertRaisesRegex(ValueError, '未连接到 Steam'):
                engine.require_activation(82, log)
            engine.require_activation(0, log)

    def test_reading_and_writing_a_tactic_file_say_it(self):
        from server_inputs import app
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(app, 'RUNS', Path(folder)/'runs'), patch.object(app, 'ENGINE_COMPATIBILITY', {'can_simulate': True}), \
                 patch.object(app, 'native_host', return_value=Path('host')), patch.dict('os.environ', FM27_EXPECTED_DLL_SHA256='x'), \
                 patch.object(app.subprocess, 'run', return_value=SimpleNamespace(returncode=82, stdout=b'')), \
                 patch.object(app, 'validate_scenario', side_effect=lambda scenario: scenario), \
                 patch.object(app, 'encode_scenario', return_value=b''), \
                 patch.object(app.role_duty, 'correct', side_effect=lambda app, scenario: (scenario, [])):
                archive = base64.b64encode(bytes.fromhex('02016166652e')+bytes(40)).decode()
                for call in (lambda: app.import_fmf({'side': 0, 'scenario': {}, 'file_base64': archive}),
                             lambda: app.export_fmf({'side': 0, 'scenario': {'teams': [{'name': 'A'}, {'name': 'B'}]}})):
                    with self.assertRaisesRegex(ValueError, '未能通过游戏平台激活 FM27.*重试'):
                        call()

    def test_the_single_match_runner_and_the_replay_reader_say_it(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)

            class Process:
                returncode = 82
                stdout = None

                def __init__(self, command, **kwargs):
                    (folder/'1.jsonl').write_text(json.dumps(STEAM)+'\n', encoding='utf8')

                def poll(self):
                    return 82

                def communicate(self, timeout=None):
                    return b'', None

            runner = BatchRunner(folder, 1, retries=0, host=folder/'host.exe')
            with patch('fm27_batch.subprocess.Popen', side_effect=Process):
                result = runner.one({'key': 'a', 'seed': 1, 'variant': 'B', 'path': folder/'1.jsonl', 'config': folder/'in.bin'})
            self.assertIn('未连接到 Steam', result['errors'][0])
            app = SimpleNamespace(native_host=lambda: folder/'host.exe', ROOT=folder)
            with patch('fm27_career_import.subprocess.run', return_value=SimpleNamespace(returncode=82)):
                with self.assertRaisesRegex(ValueError, '未能通过游戏平台激活 FM27'):
                    fm27_career_import.inspect(b'', {}, 1, {}, app, folder)


if __name__ == '__main__':
    unittest.main()
