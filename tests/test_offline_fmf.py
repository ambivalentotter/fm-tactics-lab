"""Match tactics in FMF files without the engine: the same tactic as the engine reads, or a refusal with the reason."""
import base64
import copy
import json
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
import fm27_fmf
import fm27_fmf_offline as offline

try:
    import server_inputs
    import fm27_tactics_server as app
except unittest.SkipTest:
    app = None

KEYS = ('mentality', 'instructions', 'native_extra_team_bits', 'phases')


class ArchiveTests(unittest.TestCase):
    def test_a_frame_that_unpacks_to_very_much_is_refused(self):
        block = ((40 << 20 >> 9) << 3 | 1 << 1).to_bytes(3, 'little')+b'x'
        frame = fm27_fmf.ZSTD_MAGIC+b'\0\0'+block*512
        with patch.object(fm27_fmf, 'FRAME_LIMIT', 1000), self.assertRaisesRegex(ValueError, '过大'):
            fm27_fmf._zstd_frame(frame, 0)
        with self.assertRaisesRegex(ValueError, '过大'):
            fm27_fmf._zstd_frame(frame, 0)
        plain = fm27_fmf.zstd_raw(bytes(fm27_fmf.FRAME_LIMIT))
        self.assertEqual(len(fm27_fmf._zstd_frame(plain, 0)[0]), fm27_fmf.FRAME_LIMIT)

    def test_a_file_the_game_saved_says_what_opens_it(self):
        with self.assertRaisesRegex(ValueError, '由游戏保存'):
            offline.read_tactic(offline.GAME_ARCHIVE+bytes(100), 0)


@unittest.skipUnless(app, 'needs the private inputs, see docs/DEVELOPMENT.md')
class OfflineTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.data = Path(temporary.name)
        (self.data/'runs').mkdir()
        for name, value in dict(RUNS=self.data/'runs', ENGINE_COMPATIBILITY={'can_simulate': False}).items():
            change = patch.object(app, name, value)
            change.start()
            self.addCleanup(change.stop)
        self.scenario = app.validate_scenario(copy.deepcopy(app.DEFAULT))
        self.team = self.scenario['teams'][0]

    def read(self, payload, **options):
        return app.import_fmf({'side': 1, 'scenario': self.scenario, 'file_base64': base64.b64encode(payload).decode()}, **options)

    def plan(self, mapping=range(11), entries=(), tail=offline.TAIL, team_bits=None):
        """A plan put together by hand, in the order of the file."""
        if team_bits is None:
            team_bits = self.bits()
        raw = offline.PLAN_HEAD+struct.pack('<I', 4)+b'Plan'+bytes(12)+b'\4\2\5\7\2\3'+team_bits.to_bytes(12, 'little')+b'\xff'+bytes(4)+b'LLUN'
        for slot, place in enumerate(mapping):
            for phase in range(2):
                cell = self.team['phases'][phase][slot]
                role = int(app.ROLES[cell['role']]['flags'])
                own = [(role, bits) for at, bits in entries if at == (phase, slot)]
                raw += b'D\0\2'+struct.pack('<I', app.POSITIONS[cell['position']]['mask'])+b'\0\1\1'+struct.pack('<I', len(own))
                for key, bits in own:
                    raw += struct.pack('<Q', key)+b'\2\2\2'+struct.pack('<QBI', bits, 255, 0)
                raw += bytes(4)+struct.pack('<Q', role | int(cell['duty']))+(bytes([place]) if phase else b'')
        return fm27_fmf.tactics_archive(raw+tail, 'Plan')

    def bits(self, without=None):
        return sum(1 << option['native_bit'] for key, group in app.GROUPS.items() for option in group['options']
                   if key != without and option['native_bit'] and option['id'] == self.team['instructions'][str(key)])

    def test_the_block_of_each_player_out_of_possession(self):
        order = [0, 1, 2, 3, 4, 9, 5, 6, 7, 8, 10]
        team = self.read(self.plan(order))['scenario']['teams'][1]
        for slot, block in enumerate(order):
            for key in ('position', 'role', 'duty'):
                self.assertEqual(team['phases'][1][slot][key], self.team['phases'][1][block][key])
                self.assertEqual(team['phases'][0][slot][key], self.team['phases'][0][slot][key])
        self.assertEqual((team['mentality'], team['tactic_name']), (5, 'Plan'))

    def test_what_the_format_or_the_catalogue_does_not_know_is_refused(self):
        known = {option['id'] for group in app.PIS.values() for option in group['options'] if option['id']}
        unknown = next(bit for bit in range(1, 64) if bit not in known)
        double = next([o['id'] for o in group['options'] if o['id']] for group in app.PIS.values() if len(group['options']) > 2)
        group, teams = next((key, [o['native_bit'] for o in group['options'] if o['native_bit']]) for key, group in app.GROUPS.items()
                            if sum(bool(o['native_bit']) for o in group['options']) > 1)
        always = next(key for key, group in app.GROUPS.items() if all(o['native_bit'] for o in group['options']))
        for made, text in ((dict(entries=[((0, 3), 1 << unknown)]), '不认识的个人指令'), (dict(entries=[((0, 3), 1 << double[0] | 1 << double[1])]), '个人指令“.+”同时有多个选项'),
                           (dict(team_bits=self.bits(group) | 1 << teams[0] | 1 << teams[1]), '球队指令“.+”同时有多个选项'),
                           (dict(team_bits=self.bits(always)), '缺少球队指令'), (dict(mapping=[0]*11), '对应关系'),
                           (dict(tail=offline.TAIL[1:]), '离线无法读取'), (dict(tail=offline.TAIL+b'\0'), '离线无法读取')):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, text):
                self.read(self.plan(**made))
        plan = fm27_fmf.tactics_plan(self.plan())
        for at in range(len(plan)):
            # No cut file is accepted, wherever it ends.
            if at % 7 == 0:
                with self.assertRaises(ValueError):
                    offline.decode_plan(plan[:at], app.ROLE_MASK)

    def test_every_field_survives_writing_and_reading(self):
        self.scenario['rules'] = 'lab'
        for phase, cells in enumerate(self.team['phases']):
            for slot, cell in enumerate(cells):
                for group in app.PIS.values():
                    options = [o['id'] for o in group['options'] if o['id']]
                    if group['phase'] == phase and slot % 3 == 1:
                        cell['instructions'][str(group['id'])] = options[slot % len(options)]
                # Marking names the player or the position that is marked.
                cell['target_player'] = 7 if cell['instructions']['14'] == 34 else 255
                cell['target_position'] = app.POSITIONS['ST']['mask'] if cell['instructions']['14'] == 35 else 0
        self.team['phases'][1][4].update(target_player=7)
        free = next(bit for bit in range(1, 96) if not app.TEAM_KNOWN_MASK >> bit & 1)
        self.team['native_extra_team_bits'] = str(1 << free)
        for group in app.GROUPS.values():
            self.team['instructions'][str(group['id'])] = group['options'][-1]['id']
        payload = offline.write_tactic(app, self.team, 'Ünïcode 战术')
        # The values are chosen for the format, not by the game's rules.
        with patch.object(app.legality, 'check', return_value=[]):
            result = self.read(payload)
        written = result['scenario']['teams'][1]
        self.assertEqual({key: written[key] for key in KEYS}, {key: self.team[key] for key in KEYS})
        self.assertEqual(written['tactic_name'], 'Ünïcode 战术')
        self.assertFalse(result['report']['native_roundtrip_verified'])
        self.assertIn('未使用比赛引擎', result['report']['notice'])
        folder, = (self.data/'imports').iterdir()
        self.assertEqual((folder/'input.fmf').read_bytes(), payload)
        self.assertEqual(json.loads((folder/'import_report.json').read_text('utf8')), result['report'])
        with self.assertRaisesRegex(ValueError, '不符合游戏规则'):
            self.read(payload)

    def test_what_cannot_be_written_is_refused(self):
        self.team['native_extra_team_bits'] = str(1 << 96)
        with self.assertRaisesRegex(ValueError, '无法离线写入'):
            offline.write_tactic(app, self.team, 'x')
        self.team['native_extra_team_bits'] = '0'
        self.team['phases'][0][3]['duty'] = '0'
        with self.assertRaisesRegex(ValueError, '职责'):
            offline.write_tactic(app, self.team, 'x')

    def test_export_waits_for_the_games_own_check(self):
        request = {'side': 0, 'scenario': self.scenario, 'name': 'A/B'}
        with self.assertRaisesRegex(ValueError, '需要比赛引擎'):
            app.export_fmf(request)
        self.assertFalse((self.data/'exports').exists())
        with patch.object(offline, 'WRITTEN_FILES_CHECKED_BY_GAME', True):
            result = app.export_fmf(request)
        self.assertEqual((result['filename'], result['report']['native_roundtrip_verified']), ('AB.fmf', False))
        self.assertIn('尚未经游戏验证', result['report']['notice'])

    def test_without_the_game_platform_an_open_file_is_still_read(self):
        host = SimpleNamespace(returncode=82, stdout=b'')
        with patch.object(app, 'ENGINE_COMPATIBILITY', {'can_simulate': True}), patch.object(app, 'native_host', return_value=Path('host')), \
             patch.dict('os.environ', FM27_EXPECTED_DLL_SHA256='x'), patch.object(app.subprocess, 'run', return_value=host) as run:
            self.assertFalse(self.read(self.plan())['report']['native_roundtrip_verified'])
            self.assertEqual(run.call_count, 1)
            for payload, options in ((offline.GAME_ARCHIVE+bytes(100), {}), (self.plan(tail=b''), {}), (self.plan(), dict(offline=False))):
                # What needs the engine says what is missing, and so does the check of an exported file.
                with self.assertRaisesRegex(ValueError, '未能通过游戏平台激活'):
                    self.read(payload, **options)

    def test_set_pieces_need_the_engine(self):
        with self.assertRaisesRegex(ValueError, '定位球'):
            app.import_fmf({'side': 0, 'scenario': self.scenario, 'setpiece_target': {'type': 0, 'variant': 0},
                            'file_base64': base64.b64encode(self.plan()).decode()})


if __name__ == '__main__':
    unittest.main()
