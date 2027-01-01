"""All set pieces of a team in one file: read as the game writes it, or refused whole with the reason."""
import base64
import copy
import json
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import server_inputs
import fm27_fmf
import fm27_setpiece_set as setpiece_set
import fm27_tactics_server as app

PRESET = b'IHSC'


def routine_content(kind, name, routine, tag=b'LLUN'):
    """One routine byte by byte in the order the game saves it."""
    raw = bytes(routine.get('throw_in_variant_bytes', (0, 0, 0))) if kind == 9 else b''
    raw += bytes(value for value in (routine['swing'], routine['strategy']) if value != 255)
    for group, tasks in enumerate(routine['groups']):
        raw += bytes([group, len(tasks), *tasks])
    raw += bytes([len(routine['priority']), *routine['priority']])
    backups = [(group, place, task) for group, tasks in enumerate(routine['backups']) for place, task in enumerate(tasks) if task]
    raw += bytes([len(backups)])+b''.join(map(bytes, backups))
    return raw+struct.pack('<I', len(name.encode()))+name.encode()+bytes([routine['frequency']])+tag+bytes([routine.get('opaque_flags', 0)])


class SetTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.data = Path(temporary.name)
        (self.data/'runs').mkdir()
        self.change(RUNS=self.data/'runs', ENGINE_COMPATIBILITY={'can_simulate': True})
        self.scenario = app.validate_scenario(copy.deepcopy(app.DEFAULT))
        self.samples = self.scenario['teams'][0]['setpieces']['routines']

    def change(self, **values):
        for name, value in values.items():
            change = patch.object(app, name, value)
            change.start()
            self.addCleanup(change.stop)

    def routine(self, kind, **changes):
        return {**copy.deepcopy(self.samples[str(kind)][0]), **changes}

    def content(self, rows=None, counts=None):
        """A set with one routine of each type, or those of ``rows`` {type: [(name, routine, preset)]}."""
        rows = {kind: [(f'Game {kind}', self.routine(kind, opaque_flags=92), b'LLUN')] for kind in range(10)} | (rows or {})
        raw = b'\x03\x01rps.\x3d\x00'
        for kind in range(10):
            raw += struct.pack('<I', (counts or {}).get(kind, len(rows[kind])))
            raw += b''.join(routine_content(kind, *row) for row in rows[kind])
        return raw

    def load(self, content, handler=setpiece_set.HANDLER, side=0):
        before = json.dumps(self.scenario)
        with patch.object(app, 'read_fmf_content', return_value=(handler, content)):
            try:
                return setpiece_set.load(app, {'side': side, 'scenario': self.scenario, 'file_base64': self.encoded(bytes.fromhex('02016166652e')+bytes(40))})
            finally:
                self.assertEqual(json.dumps(self.scenario), before)

    @staticmethod
    def encoded(payload):
        return base64.b64encode(payload).decode()

    def applied(self, result, side=0):
        scenario = copy.deepcopy(self.scenario)
        scenario['teams'][side]['setpieces']['routines'].update(result['routines'])
        return app.validate_scenario(scenario)['teams'][side]

    def test_every_type_goes_to_its_own_place(self):
        corner = self.routine(5, swing=1, strategy=3, frequency=2)
        throw = self.routine(9, throw_in_variant_bytes=[1, 0, 2])
        for tasks in throw['backups']:
            if tasks:
                tasks[-1] = 5
        rows = {5: [('Near post', corner, PRESET), ('短角球', self.routine(5), b'LLUN'), ('Third', self.routine(5, frequency=0), b'LLUN')],
                9: [('Long throw', throw, b'LLUN')]}
        result = self.load(self.content(rows), side=1)
        self.assertEqual(result['missing'], [])
        self.assertEqual([item['type'] for item in result['types']], list(range(10)))
        self.assertEqual(result['types'][5]['after'], ['Near post', '短角球', 'Third'])
        team = self.applied(result, side=1)
        routines = team['setpieces']['routines']
        self.assertEqual(routines['5'][0], {**corner, 'name': 'Near post'})
        self.assertEqual([row['frequency'] for row in routines['5']], [2, self.samples['5'][0]['frequency'], 0])
        self.assertEqual(routines['9'], [{**throw, 'name': 'Long throw'}])
        for kind in range(10):
            self.assertEqual(routines[str(kind)][0]['opaque_flags'], 0 if kind in rows else 92)
        # Every routine reaches the match.
        app.encode_scenario({**self.scenario, 'teams': [self.scenario['teams'][0], team]})

    def test_takers_throw_styles_and_player_order_stay(self):
        team = self.scenario['teams'][0]
        team['setpieces'].update(throw_styles=[1, 1, 1], role_priorities={**team['setpieces']['role_priorities'], '4': [3, 2]})
        result = self.load(self.content())
        self.assertEqual(set(result), {'routines', 'types', 'missing'})
        after = self.applied(result)
        for key in ('takers', 'captains', 'players', 'lineup', 'tactic_name'):
            self.assertEqual(after.get(key), team.get(key))
        for key in ('throw_styles', 'role_priorities'):
            self.assertEqual(after['setpieces'][key], team['setpieces'][key])

    def test_a_type_the_file_does_not_have_is_named_and_stays(self):
        result = self.load(self.content({2: [], 6: []}))
        self.assertEqual(result['missing'], [2, 6])
        self.assertNotIn('2', result['routines'])
        self.assertEqual(self.applied(result)['setpieces']['routines']['6'], self.samples['6'])
        with self.assertRaisesRegex(ValueError, '不含任何定位球套路'):
            self.load(self.content({kind: [] for kind in range(10)}))

    def test_what_stays_the_same_is_marked(self):
        rows = {3: [(row['name'], row, b'LLUN') for row in self.samples['3']]}
        result = self.load(self.content(rows))
        self.assertEqual([item['type'] for item in result['types'] if item['same']], [3])

    def test_a_routine_without_a_name_gets_one(self):
        self.assertEqual(self.load(self.content({0: [('', self.routine(0), b'LLUN')]}))['types'][0]['after'], ['防守角球 1'])

    def test_a_damaged_file_is_refused_at_every_length(self):
        content = self.content()
        for size in range(len(content)):
            with self.assertRaises(ValueError):
                setpiece_set.decode(content[:size])
        for wrong in (content+b'\0', self.content(counts={0: 2}), self.content(counts={0: 4}), self.content(counts={0: 0xffffffff})):
            with self.assertRaisesRegex(ValueError, '不完整或已损坏'):
                setpiece_set.decode(wrong)
        with self.assertRaisesRegex(ValueError, '版本尚不支持'):
            setpiece_set.decode(content[:6]+b'\x3e'+content[7:])

    def test_a_routine_the_lab_cannot_hold_refuses_the_whole_file(self):
        row = self.routine(8)
        group = next(g for g, tasks in enumerate(row['groups']) if tasks)
        row['groups'][group].append(row['groups'][group][0])
        row['backups'][group].append(0)
        with self.assertRaisesRegex(ValueError, '^文件中的进攻远距离任意球无法导入：进攻远距离任意球需要分配9项任务'):
            self.load(self.content({8: [('Ten tasks', row, b'LLUN')]}))

    def test_other_files_say_where_they_belong(self):
        for handler, text in (('TACTICS_TYPE_HANDLER', '这是比赛战术'), ('ATTACK_CORNER_ROUTINE_TYPE_HANDLER', '只有一套定位球套路'),
                              ('SHORTLIST_TYPE_HANDLER', '不是整套定位球')):
            with self.assertRaisesRegex(ValueError, text):
                self.load(b'', handler)
        self.change(ENGINE_COMPATIBILITY={'can_simulate': False})
        with self.assertRaisesRegex(ValueError, '只能由比赛引擎读取'):
            self.load(self.content())

    def engine(self, handler, content, code=171):
        """Stands in for the game's reader: it leaves the files a real one leaves."""
        def run(command, env, **_):
            output = Path(command[-1])
            output.write_text(json.dumps({'event': 'native_fmf_decoded', 'accepted': False, 'name_utf8_hex': ''}), encoding='utf8')
            self.seen = Path(env['FM27_IMPORT_FMF']).read_bytes()
            if handler:
                Path(env['FM27_FMF_DETAILS']).write_bytes(b'\x03\x01moa.\x04\x00'+struct.pack('<I', len(handler))+handler.encode()+bytes(20))
            if content and 'FM27_FMF_RAW_ENTRY' in env:
                Path(env['FM27_FMF_RAW_ENTRY']).write_bytes(content)
            return SimpleNamespace(returncode=code)
        self.change(native_host=lambda: 'host')
        for target in (patch.object(app.subprocess, 'run', run), patch.object(app.desktop_engine, 'require_available'),
                       patch.dict(app.os.environ, FM27_EXPECTED_DLL_SHA256='0'*64)):
            target.start()
            self.addCleanup(target.stop)

    def test_the_game_opens_the_file(self):
        payload = bytes.fromhex('02016166652e')+bytes(40)
        self.engine(setpiece_set.HANDLER, self.content())
        result = setpiece_set.load(app, {'side': 0, 'scenario': self.scenario, 'file_base64': self.encoded(payload)})
        self.assertEqual(len(result['routines']), 10)
        self.assertEqual(self.seen, payload)
        # As a tactic or a single routine the same file is refused with the way to load it.
        for target in ({}, {'setpiece_target': {'type': 5, 'variant': 0}}):
            with self.assertRaisesRegex(ValueError, '导入全部定位球'):
                app.import_fmf({'side': 0, 'scenario': self.scenario, 'file_base64': self.encoded(payload), **target})

    def test_a_file_the_game_cannot_open_changes_nothing(self):
        self.engine('', b'')
        with self.assertRaisesRegex(ValueError, '无法打开此文件'):
            setpiece_set.load(app, {'side': 0, 'scenario': self.scenario, 'file_base64': self.encoded(bytes.fromhex('02016166652e')+bytes(40))})
        with self.assertRaisesRegex(ValueError, '不是受支持的 FMF'):
            setpiece_set.load(app, {'side': 0, 'scenario': self.scenario, 'file_base64': self.encoded(bytes(40))})

    def test_a_set_is_written_as_the_game_writes_it(self):
        rows = {kind: [(f'Game {kind}', self.routine(kind, opaque_flags=92), b'LLUN')] for kind in range(10)}
        rows[9][0][1]['throw_in_variant_bytes'] = [0, 1, 0]
        content = self.content(rows)
        self.assertEqual(setpiece_set.encode(setpiece_set.decode(content)), content)

    def test_an_export_is_returned_only_when_it_reads_back(self):
        written = []

        def opened(payload, change=lambda content: content):
            content, second = fm27_fmf._zstd_frame(payload, 26)
            details, _ = fm27_fmf._zstd_frame(payload, second)
            written[:] = [details]
            return details[12:12+details[8]].decode(), change(content)
        team = self.scenario['teams'][1]
        team['setpieces']['routines']['5'].append(self.routine(5, name='Second', swing=1))
        team['tactic_name'] = 'A/B: set'
        data = {'side': 1, 'scenario': self.scenario}
        self.change(read_fmf_content=opened)
        result = setpiece_set.save(app, data)
        self.assertEqual(result['filename'], 'AB set.fmf')
        self.assertIn(b'AB set', written[0])
        self.assertEqual(setpiece_set.save(app, {**data, 'name': 'Chosen'})['filename'], 'Chosen.fmf')
        payload = base64.b64decode(result['file_base64'])
        self.assertEqual(setpiece_set.read(app, payload), app.validate_scenario(self.scenario)['teams'][1]['setpieces']['routines'])
        self.change(read_fmf_content=lambda payload: opened(payload, lambda content: content.replace(b'Second', b'Sekond')))
        with self.assertRaisesRegex(ValueError, '回读不一致'):
            setpiece_set.save(app, data)


if __name__ == '__main__':
    unittest.main()
