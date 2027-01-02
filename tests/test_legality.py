"""The game's rules for tactics: one answer for every tactic, and no way to a match around it."""
import copy
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from server_inputs import ENGINE, ROOT, app, scenario
import desktop_best_mode as mode
import desktop_legality as legality
import desktop_role_duty as role_duty
import desktop_save_mode as saves
import fm27_tactic_pool as pools
import match_packs
from test_history import HistoryCase

FOUR = ['GK', 'DR', 'DCR', 'DCL', 'DL', 'DMC', 'MCR', 'MCL', 'AMR', 'AML', 'ST']
THREE = ['GK', 'DCR', 'DC', 'DCL', 'WBR', 'WBL', 'MCR', 'MCL', 'AMR', 'AML', 'ST']
STAMP = {'value': {'phases': [], 'instructions': {}}, 'signature': 'a' * 64}


def shaped(places=FOUR, out=None):
    """A legal tactic with these places: the first role the game offers at each, and no instruction."""
    team = copy.deepcopy(app.DEFAULT['teams'][0])
    team['tactic_name'] = 'Plan'
    for phase, cells in enumerate(team['phases']):
        for cell, place in zip(cells, (out or places) if phase else places):
            cell.update(position=place, instructions=dict.fromkeys(cell['instructions'], 0), target_player=255, target_position=0)
        for cell in cells:
            role_duty.give(cell, app.role_options(cells, phase, cell['position'])[0])
    return team


def put(team, phase, place, role, **instructions):
    cell = next(cell for cell in team['phases'][phase] if cell['position'] == place)
    role_duty.give(cell, role)
    cell['instructions'].update({key[1:]: value for key, value in instructions.items()})
    return cell


def lost():
    """A wide centre-back who was one of three until the man beside him moved into midfield."""
    team = shaped(THREE)
    put(team, 0, 'DCR', 'WideCentreBack')
    cells = team['phases'][0]
    moved = next(cell for cell in cells if cell['position'] == 'DC')
    moved['position'] = 'DMC'
    role_duty.give(moved, app.role_options(cells, 0, 'DMC')[0])
    return team


def find(wanted, place=None):
    """(phase, place, role, group, value): an instruction with this status, for a role the game offers there."""
    for phase, places in enumerate((FOUR, FOUR)):
        cells = shaped()['phases'][phase]
        for at in [place] if place else places[1:]:
            for role in app.role_options(cells, phase, at):
                for group in app.PIS.values():
                    for option in group['options']:
                        if option['id'] and group['phase'] == phase and group['id'] != 14 and wanted(
                                legality.status(app, phase, at, role, role_duty.DUTIES[role], option['id']),
                                legality.elsewhere(app, phase, role, role_duty.DUTIES[role], option['id'])):
                            return phase, at, role, group, option['id']
    raise AssertionError('no such instruction')


def texts(team, level='illegal'):
    return [row['text'] for row in legality.check(app, team) if row['level'] == level]


def board(team, **changes):
    value = copy.deepcopy(app.DEFAULT)
    value['teams'][0] = team
    return {**value, **changes}


def conflict():
    """One side of the overlap and underlap pairs as team instructions."""
    first, second = app.CATALOG['team_conflicting_bits'][0]
    return {str(group['id']): option['id'] for bit in (first, second) for group in app.GROUPS.values()
            for option in group['options'] if option['native_bit'] == bit}


class Rules(unittest.TestCase):
    def test_the_sample_and_plain_shapes_are_legal(self):
        for team in (*app.DEFAULT['teams'], shaped(), shaped(THREE), shaped(FOUR, THREE)):
            self.assertEqual(legality.check(app, team), [])
            self.assertTrue(legality.settable(app, team))

    def test_places_have_the_names_of_the_page(self):
        page = (ROOT/'src/tactics_ui/desktop.js').read_text(encoding='utf8')
        names = dict(re.findall(r"(\w+):'([^']+)'", re.search(r'desktopPositionNames=\{(.+?)\}', page)[1]))
        self.assertEqual(legality.PLACES, names)
        self.assertEqual(set(legality.PLACES), set(app.POSITIONS))

    def test_a_role_at_a_place_without_it(self):
        team = shaped()
        put(team, 0, 'DCR', 'Poacher')
        self.assertEqual(texts(team), [f'有球阶段，右中卫（{team["players"][team["lineup"][2]]["name"]}）：'
                                       f'游戏在此不提供角色“{app.ROLES["Poacher"]["label"]}”'])

    def test_goalkeepers_places_and_unknown_values(self):
        for change, expected in (
                (lambda t: t['phases'][0][5].update(position='GK'), '必须有且只有一名门将，现在有 2 名'),
                (lambda t: t['phases'][1][0].update(position='DC'), '必须有且只有一名门将，现在有 0 名'),
                (lambda t: t['phases'][0].reverse(), '门将必须是第一名球员'),
                (lambda t: t['phases'][0][6].update(position='MCL'), '该位置已有另一名球员'),
                (lambda t: t['phases'][0][6].update(position='ZZ'), '未知位置“ZZ”'),
                (lambda t: t['phases'][0][6].update(position=['x']), "未知位置“['x']”"),
                (lambda t: t['phases'][0][6].update(role='Nobody'), '未知角色“Nobody”'),
                (lambda t: t['phases'][0][6].update(role=None), '未知角色“None”'),
                (lambda t: t['phases'][0][6].update(role=t['phases'][1][6]['role']), '属于另一阶段'),
                (lambda t: t['phases'][0][6].update(duty='3'), '未知角色职责“3”'),
                (lambda t: t['phases'][0][6]['instructions'].update({'7': 99}), '选项未知'),
                (lambda t: t['phases'][0][6]['instructions'].update({'7': True}), '选项未知'),
                (lambda t: t['phases'][0][6]['instructions'].pop('7'), '选项未知'),
                (lambda t: t['phases'][0][6].update(instructions=None), '选项未知'),
                (lambda t: t['phases'][0][6].update(target_player=256), '要盯防的球员不存在'),
                (lambda t: t['phases'][0][6].update(target_position=3), '要盯防的位置不存在'),
                (lambda t: t['phases'][0].pop(), '每个阶段必须有11个位置'),
                (lambda t: t.update(phases=[]), '必须配置有球和无球阶段'),
                (lambda t: t.update(mentality=8), '未知比赛心态“8”'),
                (lambda t: t.update(mentality=True), '未知比赛心态“True”'),
                (lambda t: t.update(instructions=None), '缺少球队指令'),
                (lambda t: t['instructions'].update({'1': 77}), '选项未知')):
            team = shaped()
            change(team)
            with self.subTest(expected=expected):
                self.assertTrue(any(expected in text for text in texts(team)), texts(team))
                for rules in ('game', 'lab'):
                    with self.assertRaises(ValueError):
                        app.encode_scenario(board(team, rules=rules))

    def test_overlap_with_underlap(self):
        for first, second in app.CATALOG['team_conflicting_bits']:
            team = shaped()
            for group in app.GROUPS.values():
                for option in group['options']:
                    if option['native_bit'] in (first, second):
                        team['instructions'][str(group['id'])] = option['id']
            self.assertEqual(len([text for text in texts(team) if '不能同时使用' in text]), 1)
            self.assertFalse(legality.settable(app, team))

    def test_an_instruction_the_role_fixes_is_legal(self):
        phase, place, role, group, value = find(lambda status, _: status == '3')
        team = shaped()
        put(team, phase, place, role, **{f'_{group["id"]}': value})
        self.assertEqual(legality.check(app, team), [])
        self.assertFalse(legality.settable(app, team))
        self.assertEqual(app.validate_scenario(board(team))['teams'][0]['phases'], team['phases'])

    def test_an_instruction_offered_only_elsewhere_is_a_note(self):
        phase, place, role, group, value = find(lambda status, elsewhere: status == '1' and elsewhere)
        team = shaped()
        put(team, phase, place, role, **{f'_{group["id"]}': value})
        self.assertEqual(texts(team), [])
        self.assertEqual(len(texts(team, 'note')), 1)
        self.assertIn('游戏只在其他位置提供个人指令', texts(team, 'note')[0])
        self.assertEqual(legality.notes(app, team), texts(team, 'note'))
        kept = app.repair_saved_scenario(board(team))
        self.assertEqual((kept['changes'], kept['scenario']['teams'][0]['phases']), ([], team['phases']))

    def test_an_instruction_the_role_fixes_off_here_is_illegal(self):
        """Also where the game offers it to the role at another place."""
        phase, place, role, group, value = find(lambda status, elsewhere: status == '2' and elsewhere)
        team = shaped()
        put(team, phase, place, role, **{f'_{group["id"]}': value})
        self.assertEqual((len(texts(team)), texts(team, 'note')), (1, []))
        self.assertIn('不能用于角色', texts(team)[0])
        fixed = app.repair_saved_scenario(board(team))
        self.assertEqual(legality.check(app, fixed['scenario']['teams'][0]), [])
        self.assertEqual(len(fixed['changes']), 2)

    def test_with_the_ball_only_the_role_s_own_duty(self):
        team = shaped(['GK', 'DR', 'DCR', 'DCL', 'DL', 'DMC', 'MCR', 'MCL', 'MR', 'ML', 'ST'])
        cell = put(team, 0, 'MR', 'PlaymakingWinger')
        for duty in legality.DUTIES:
            cell['duty'] = duty
            self.assertEqual(texts(team) == [], duty in ('0', role_duty.DUTIES['PlaymakingWinger']), duty)
        # A foreign duty opens an instruction that the role does not have.
        cell['instructions']['3'] = 22
        cell['duty'] = '8388608'
        self.assertEqual(legality.status(app, 0, 'MR', 'PlaymakingWinger', '8388608', 22), '0')
        found = texts(team)
        self.assertIn('职责值“8388608”不属于角色', found[0])
        self.assertIn('不能用于角色', found[1])
        self.assertGreaterEqual(app.TacticsApi('/api/run').post({'scenario': board(team), 'workers': 1, 'count': 2})[1], 400)
        fixed = app.repair_saved_scenario(board(team))
        self.assertEqual(legality.check(app, fixed['scenario']['teams'][0]), [])
        self.assertEqual(len(fixed['changes']), 3)
        self.assertIn('职责值改为', fixed['changes'][1])

    def test_a_duty_without_the_ball_changes_nothing(self):
        team = shaped()
        for duty in legality.DUTIES:
            team['phases'][1][5]['duty'] = duty
            self.assertEqual(legality.check(app, team), [])
        version, rows = app.CATALOG['pi_policy_version'], {}
        for key, row in app.CATALOG['pi_policies'].items():
            phase, place, role, _ = key.split(':')
            if phase == '1':
                rows.setdefault((place, role), set()).add(row[version])
        self.assertEqual({len(found) for found in rows.values()}, {1})

    def test_a_correction_names_every_change(self):
        team = shaped()
        put(team, 0, 'DCR', 'Poacher')
        team['instructions'].update(conflict())
        name = team['players'][team['lineup'][2]]['name']
        fixed = app.repair_saved_scenario(board(team))
        now = fixed['scenario']['teams'][0]['phases'][0][2]['role']
        self.assertEqual(fixed['changes'][0], '主队的战术“Plan”')
        self.assertRegex(fixed['changes'][1], '^球队指令“.+”由“.+”改为“.+”$')
        self.assertEqual(fixed['changes'][2:], [f'有球阶段，右中卫（{name}）：角色“{app.ROLES["Poacher"]["label"]}”改为“{app.ROLES[now]["label"]}”'])
        self.assertEqual(legality.check(app, fixed['scenario']['teams'][0]), [])
        value = board(shaped())
        value['teams'][1]['phases'] = copy.deepcopy(team['phases'])
        self.assertIn('客队的战术', app.repair_saved_scenario(value)['changes'][0])

    def test_an_instruction_the_role_never_has(self):
        phase, place, role, group, value = find(lambda status, elsewhere: status in '12' and not elsewhere)
        team = shaped()
        cell = put(team, phase, place, role, **{f'_{group["id"]}': value})
        self.assertEqual(len(texts(team)), 1)
        self.assertIn('不能用于角色', texts(team)[0])
        fixed = app.repair_saved_scenario(board(team, rules='lab'))['scenario']['teams'][0]
        self.assertEqual(legality.check(app, fixed), [])
        cell['instructions'] = dict.fromkeys(cell['instructions'], 0)
        other = next(g for g in app.PIS.values() if g['phase'] != phase and len(g['options']) > 1)
        cell['instructions'][str(other['id'])] = other['options'][1]['id']
        self.assertIn('属于另一阶段', texts(team)[0])

    def test_marking(self):
        team = shaped()
        cell = next(cell for cell in team['phases'][1] if legality.status(
            app, 1, cell['position'], cell['role'], cell['duty'], 34) == '0')
        cell['instructions']['14'] = 34
        self.assertEqual(legality.check(app, team), [])  # a player to mark need not be named
        app.encode_scenario(board(team))
        cell['target_player'] = 3
        self.assertEqual(legality.check(app, team), [])
        cell['instructions']['14'] = 35
        self.assertIn('盯防指定位置时必须选择位置', texts(team)[0])
        cell['target_position'] = app.POSITIONS['ST']['mask']
        self.assertEqual(legality.check(app, team), [])

    def test_a_role_lost_to_another_player_s_move(self):
        team = shaped(THREE)
        put(team, 0, 'DCR', 'WideCentreBack')
        self.assertEqual(legality.check(app, team), [])
        team = lost()
        row, = [row for row in legality.check(app, team) if row['kind'] == 'lost']
        self.assertEqual(row['level'], 'illegal')
        self.assertIn('以现在的中后卫和后腰人数', row['text'])
        with self.assertRaises(ValueError):
            app.validate_scenario(board(team))
        # The one change that makes it a note: it then plays, and the role stays.
        with patch.object(legality, 'LOST_ROLE', 'note'):
            self.assertEqual(texts(team), [])
            self.assertEqual(len(texts(team, 'note')), 1)
            self.assertEqual(app.repair_saved_scenario(board(team))['scenario']['teams'][0]['phases'], team['phases'])
            app.encode_scenario(board(team))

    def test_every_problem_at_once_and_in_both_languages(self):
        team = shaped()
        put(team, 0, 'DCR', 'Poacher')
        team['phases'][0][5]['position'] = 'GK'
        team['phases'][1][6]['duty'] = '3'
        team['instructions'].update(conflict())
        with self.assertRaises(legality.IllegalTactic) as caught:
            app.validate_scenario(board(team))
        lines = str(caught.exception).splitlines()
        self.assertEqual(lines[0], '战术“Plan”不符合游戏规则')
        self.assertEqual(lines[1:], texts(team))
        self.assertGreaterEqual(len(lines), 5)


class SameAnswer(unittest.TestCase):
    def test_two_data_folders_give_the_same_answer_and_no_key(self):
        team = shaped()
        put(team, 0, 'DCR', 'Poacher')
        phase, place, role, group, value = find(lambda status, elsewhere: status == '1' and elsewhere, 'AMR')
        put(team, phase, place, role, **{f'_{group["id"]}': value})
        code = ('import json,sys,os;sys.path.insert(0,sys.argv[1]);import fm27_tactics_server as app;'
                'print(json.dumps(app.legality.check(app,json.load(sys.stdin))))')
        answers = [json.dumps(legality.check(app, team))]
        with tempfile.TemporaryDirectory() as folder:
            for name in ('one', 'two'):
                data = Path(folder)/name
                data.mkdir()
                (data/'native-source-plan.key').write_bytes(name.encode() * 8)
                environment = {**os.environ, 'FM27_DESKTOP_DATA': str(data), 'FM27_ENGINE_ROOT': str(ENGINE)}
                result = subprocess.run([sys.executable, '-c', code, str(ROOT/'src')], input=json.dumps(team), text=True,
                                        encoding='utf8', capture_output=True, env=environment)
                self.assertEqual(result.returncode, 0, result.stderr)
                answers.append(json.dumps(json.loads(result.stdout.splitlines()[-1])))
                self.assertEqual((data/'native-source-plan.key').read_bytes(), name.encode() * 8)
        self.assertEqual(len(set(answers)), 1)

    def test_nothing_in_the_program_knows_the_key(self):
        program = [*(ROOT/'src').glob('*.py'), *(ROOT/'src/tactics_ui').glob('*.js'), *(ROOT/'tauri/src').rglob('*.rs')]
        self.assertIn('data_directory.rs', [path.name for path in program])
        for path in program:
            self.assertNotIn('native-source-plan', path.read_text(encoding='utf8'), path.name)

    def test_an_old_stamp_changes_nothing(self):
        team = shaped()
        plain = app.validate_scenario(board(team))
        for stamp in (STAMP, 'junk', None):
            team['native_source_plan'] = stamp
            self.assertEqual(app.validate_scenario(board(team)), plain)
        put(team, 0, 'DCR', 'Poacher')
        with self.assertRaises(ValueError):
            app.validate_scenario(board(team))


class Routes(HistoryCase):
    """Every way to a match, with a tactic the game does not allow."""

    def setUp(self):
        super().setUp()
        self.bad = shaped()
        put(self.bad, 0, 'DCR', 'Poacher')

    def run_job(self, value=None, **data):
        app.JOBS.clear()
        reply, status, _ = app.TacticsApi('/api/run').post({'scenario': value or scenario(), 'workers': 1, 'seed_mode': 'fixed',
                                                            'first_seed': 3, 'count': 2, **copy.deepcopy(data)})
        if status != 202:
            raise ValueError(reply['error'])
        return app.JOBS[reply['id']]

    def pooled(self):
        value = scenario()
        entries = [pools.entry_from_team(value['teams'][1], f'Pool {number}') for number in range(2)]
        entries[1]['tactic']['mentality'] = 6
        value['away_tactic_pool'] = pools.normalize({'enabled': True, 'entries': entries})
        return value

    def refused(self, text='不符合游戏规则', **data):
        before = set(app.RUNS.iterdir())
        with self.assertRaisesRegex(ValueError, text):
            self.run_job(**data)
        self.assertEqual((app.JOBS, set(app.RUNS.iterdir())), ({}, before))

    def test_runs(self):
        for rules in ('game', 'lab'):
            self.refused(value=board(self.bad, rules=rules))
            self.refused(reference=board(self.bad, rules=rules))
            self.refused(value=board(self.bad, rules=rules), home_away=True, matchup='even')
            self.refused(value=board(self.bad, rules=rules), start_minute=0, event_details=False)

    def test_an_opponent_mix(self):
        for where in ('scenario', 'reference'):
            value = self.pooled()
            value['away_tactic_pool']['entries'][1]['tactic'].update(copy.deepcopy(
                {key: self.bad[key] for key in ('phases', 'instructions')}))
            self.refused('Pool 1', **({'value': value} if where == 'scenario' else {'reference': value, 'value': self.pooled()}))
        # Switched off, it takes no part.
        value['away_tactic_pool']['enabled'] = False
        self.run_job(value)

    def test_a_mix_is_marked_when_it_is_opened(self):
        for enabled in (True, False):
            value = self.pooled()
            value['away_tactic_pool']['enabled'] = enabled
            self.assertEqual(self.post('/api/validate', value)['mix_findings'], [])
            value['away_tactic_pool']['entries'][1]['tactic']['phases'] = copy.deepcopy(self.bad['phases'])
            for path in ('/api/validate', '/api/repair'):
                reply = self.post(path, value)
                self.assertEqual([row['entry'] for row in reply['mix_findings']], [1])
                self.assertIn(app.ROLES['Poacher']['label'], reply['mix_findings'][0]['findings'][0])
                self.assertEqual(reply['scenario']['away_tactic_pool'], value['away_tactic_pool'])

    def plan(self, team):
        """A tactic as the game's reader takes it apart."""
        bits = sum(1 << option['native_bit'] for group in app.GROUPS.values() for option in group['options']
                   if option['native_bit'] and team['instructions'][str(group['id'])] == option['id'])
        return {'team_bits': bits.to_bytes(16, 'little').hex(), 'mentality': team['mentality'], 'mapping': list(range(11)), 'phases': [[
            {'position': app.POSITIONS[cell['position']]['mask'], 'role_flags': str(int(app.ROLES[cell['role']]['flags']) | int(cell['duty'])),
             'pi_flags': str(sum(1 << value for value in cell['instructions'].values() if value)), 'target_player': 255, 'target_position': 0}
            for cell in cells] for cells in team['phases']]}

    def read(self, team, **how):
        result = copy.deepcopy(app.DEFAULT['teams'][1])
        result['name'] = 'Rovers'
        saves.SaveLibrary.apply_plan(type('Library', (), {'app': app})(), result, self.plan(team), **how)
        return result

    def test_an_opponent_s_own_tactic_plays_and_is_named(self):
        with self.assertRaisesRegex(ValueError, '不符合游戏规则'):
            self.read(self.bad)  # the user's own, from the same save
        value = scenario()
        value['teams'][1] = self.read(self.bad, theirs=True)
        job = self.run_job(value)
        row, = job['rule_notes']
        self.assertEqual((row['name'], len(row['notes'])), ('Rovers', 1))
        self.assertIn(app.ROLES['Poacher']['label'], row['notes'][0])
        job['status'] = 'cancelled'
        app.resume_job(job, 1)  # the list is kept with the data
        # One value changed in the lab: judged like any other tactic.
        edited = copy.deepcopy(value)
        edited['teams'][1]['mentality'] = edited['teams'][1]['mentality'] % 7 + 1
        self.refused('不符合游戏规则', value=edited)
        # Nor may the user's own team have it.
        edited = copy.deepcopy(value)
        for key in ('mentality', 'instructions', 'phases', 'native_extra_team_bits'):
            edited['teams'][0][key] = copy.deepcopy(value['teams'][1][key])
        self.refused('不符合游戏规则', value=edited)
        # Opening it says so, for that team only.
        self.assertEqual(self.post('/api/validate', edited)['own_findings'], texts(edited['teams'][0]))
        self.assertEqual(self.post('/api/validate', value)['own_findings'], [])
        # Nothing of the game's own is corrected, also when the other team has to be.
        mixed = copy.deepcopy(value)
        mixed['teams'][0]['phases'] = copy.deepcopy(self.bad['phases'])
        mixed['teams'][0]['mentality'] = 7
        reply = self.post('/api/repair', mixed)
        self.assertEqual(reply['scenario']['teams'][1]['phases'], value['teams'][1]['phases'])
        self.assertEqual([line for line in reply['changes'] if '的战术“' in line], ['主队的战术“Mine”'])
        # A legal one is not kept, and a mark in a request counts for nothing.
        kept = json.loads((self.runs.parent/'game_rules'/legality.GAME_TACTICS).read_text(encoding='utf8'))
        self.read(shaped(), theirs=True)
        self.assertEqual(json.loads((self.runs.parent/'game_rules'/legality.GAME_TACTICS).read_text(encoding='utf8')), kept)
        edited = scenario()
        edited['teams'][1].update(copy.deepcopy(self.bad), theirs=True, players=edited['teams'][1]['players'], lineup=edited['teams'][1]['lineup'])
        edited['teams'][1]['mentality'] = 7
        self.refused('不符合游戏规则', value=edited)

    def test_a_damaged_list_of_the_game_s_tactics(self):
        path = self.runs.parent/'game_rules'/legality.GAME_TACTICS
        path.parent.mkdir()
        for content in ('[1, null, ["x"], {"a": 1}, "kept"]', '5', 'null', '{', '[[]]'):
            path.write_text(content, encoding='utf8')
            team = self.read(self.bad, theirs=True)
            self.assertFalse(any(row['level'] == 'illegal' for row in legality.judge(app, team)))
            known = json.loads(path.read_text(encoding='utf8'))
            self.assertEqual(set(known), {legality.fingerprint(team), *(['kept'] if 'kept' in content else [])})

    def test_what_is_no_tactic_is_refused_from_the_game_too(self):
        team = shaped()
        plan = self.plan(team)
        plan['phases'][0][6]['position'] = 3
        with self.assertRaisesRegex(ValueError, '未知位置'):
            saves.SaveLibrary.apply_plan(type('Library', (), {'app': app})(), copy.deepcopy(app.DEFAULT['teams'][1]), plan, theirs=True)

    def test_a_save_run_with_such_an_opponent(self):
        from unittest.mock import MagicMock
        team, library, source = self.read(self.bad, theirs=True), MagicMock(active=False, real_active=False), {'id': 'a' * 16, 'club_uid': 5}
        row = dict(key='k', club_uid=6, name='Rovers', side=1, available=True, source='s', member='m', excluded_substitute_uids=[])
        library.inspect_opponents.return_value = {'opponents': [row]}
        library.opponent_team.side_effect = lambda *_: copy.deepcopy(team)
        library.status.return_value = dict(id='a' * 16, source='made up', source_sha256='0' * 64, date='2027-01-01', build=1)
        value = scenario()
        value['teams'][0].update(roster_source=source, roster_size=20)
        team['roster_size'] = 20
        with patch.object(app, 'SAVE_LIBRARY', library), patch.object(app, 'execute') as execute:
            reply = self.post('/api/save/run', dict(scenario=value, save_id='a' * 16, club_uid=5, opponents=[{'key': 'k'}], count=2, first_seed=3, workers=1), 202)
            self.submitted[-1][0](*self.submitted[-1][1:])
            job = app.JOBS[reply['id']]
            self.assertEqual((job.get('error'), self.submitted[-1][:2]), (None, (execute, job)))
            self.assertEqual([(note['name'], len(note['notes'])) for note in job['rule_notes']], [('Rovers', 1)])
            # Another match of this fixture, with the opponent at home.
            job['status'] = 'complete'
            for label in job['schedule']:
                reply = self.post('/api/jobs/retest', dict(id=job['id'], variant=label, count=2), 202)
                self.assertEqual(app.JOBS[reply['id']]['rule_notes'], job['rule_notes'])
                app.JOBS.pop(reply['id'])
            # An opponent's tactic that was changed stops it as before.
            team['phases'][0][3]['role'] = 'Poacher'
            reply = self.post('/api/save/run', dict(scenario=value, save_id='a' * 16, club_uid=5, opponents=[{'key': 'k'}], count=2, first_seed=3, workers=1), 202)
            job = app.JOBS[reply['id']]  # without a match it does not stay in the list
            self.submitted[-1][0](*self.submitted[-1][1:])
            self.assertIn('不符合游戏规则', job['error'])

    def test_other_routes(self):
        for path, data in (('/api/run-episodes', dict(workers=1, count=1)), ('/api/run-tactical-screen', {}), ('/api/run-tactical-screen', dict(
                               plan='automatic', kind='position', slots=[8], positions=['DMC'], place_roles={})), ('/api/run-attribute-screen', {}), ('/api/tactical-screen/estimate', {}),
                           ('/api/save/run', dict(save_id='x', club_uid=1, opponents=[])), ('/api/season/run', dict(save_id='x', club_uid=1))):
            for rules in ('game', 'lab'):
                with self.subTest(path=path, rules=rules):
                    request = dict(plan='best', side=0, home_away=True, opponents='current', kinds=['role'], phases=[0], slots=[8],
                                   budget=2500, experimental=True, scenario=board(self.bad, rules=rules))
                    reply, status, _ = app.TacticsApi(path).post({**request, **data})
                    self.assertEqual(app.JOBS, {})
                    if rules == 'game':
                        self.assertIn('breaks the game', app.desktop_locale.localize(reply['error']))
                    elif 'estimate' not in path:  # an estimate plays nothing
                        self.assertGreaterEqual(status, 400)
                    self.assertEqual(app.JOBS, {})
        for path in ('/api/validate', '/api/phase-plan'):
            self.assertGreaterEqual(app.TacticsApi(path).post(board(self.bad))[1], 400)

    def old(self, job, **changed):
        """The experiment as versions 15 and 16 left it: stamped, without the switch, and no word of the rules."""
        provenance = json.loads((job['_dir']/'provenance.json').read_text(encoding='utf8'))
        self.assertEqual(provenance.pop('legality'), legality.RULES)
        for label in provenance['config_hashes']:
            path = job['_dir']/f'{label}.json'
            value = json.loads(path.read_text(encoding='utf8'))
            for team in value['teams']:
                team['native_source_plan'] = STAMP
            path.write_text(json.dumps(value), encoding='utf8')
            data = bytearray((job['_dir']/f'{label}.bin').read_bytes())
            for at in range(12, 12 + 20 * int.from_bytes(data[8:12], 'little'), 20):
                if data[at] == legality.HOST_CHECK and not any(data[at + 1:at + 4]):
                    data[at + 16] = 0
            for at, byte in changed.items():
                data[int(at[1:])] = byte
            (job['_dir']/f'{label}.bin').write_bytes(data)
            provenance['config_hashes'][label] = app.hashlib.sha256(data).hexdigest()
        (job['_dir']/'provenance.json').write_text(json.dumps(provenance), encoding='utf8')
        job['status'] = 'cancelled'
        return {path.name: path.read_bytes() for path in job['_dir'].iterdir() if path.stem in (*provenance['config_hashes'], 'provenance')}

    def test_an_old_experiment_goes_on_with_its_own_files(self):
        job = self.run_job(reference=scenario('Other', 2))
        before = self.old(job)
        self.assertNotEqual(before['B.bin'], app.encode_scenario(scenario()))
        with patch.object(app.POOL, 'submit') as submit:
            app.resume_job(job, 1)
        self.assertEqual(submit.call_count, 1)
        self.assertEqual({name: (job['_dir']/name).read_bytes() for name in before}, before)

    def test_an_old_experiment_that_was_packed_resumes_and_is_retested(self):
        value = self.pooled()
        for packed in (False, True):
            for data in ({}, {'value': value}):
                job = self.run_job(**data)
                before = self.old(job)
                self.assertNotEqual(before['B.bin'], app.encode_scenario(json.loads(before['B.json'])))
                if packed:
                    match_packs.pack_experiment(job['_dir'])
                    self.assertFalse((job['_dir']/'B.bin').exists())
                job.update(experiment_type='save_opponents', schedule={'B': {
                    'group': 'B', 'opponent': 'X', 'opponent_key': 'x', 'venue': 'H', 'tested_side': 0}})
                with self.subTest(packed=packed, pool=bool(data)):
                    again = app.JOBS[self.post('/api/jobs/retest', dict(id=job['id'], variant='B', count=2), 202)['id']]
                    self.assertEqual((again['_dir']/'B.bin').read_bytes(), app.encode_scenario(json.loads(before['B.json'])))
                    self.assertEqual((job['_dir']/'B.bin').exists(), not packed)
                    app.resume_job(job, 1)
                    self.assertEqual((job['_dir']/'B.bin').read_bytes(), before['B.bin'])  # the engine reads the saved one

    def test_any_other_change_of_a_saved_input_is_noticed(self):
        job = self.run_job()
        size = len((job['_dir']/'B.bin').read_bytes())
        self.old(job, **{f'_{size - 1}': 9})
        with self.assertRaises(ValueError):
            app.resume_job(job, 1)

    def test_an_illegal_tactic_put_into_a_saved_experiment(self):
        for began in (True, False):
            job = self.run_job()
            if began:
                self.old(job)
            job['status'] = 'cancelled'
            path = job['_dir']/'B.json'
            value = json.loads(path.read_text(encoding='utf8'))
            value['teams'][0]['phases'] = self.bad['phases']
            path.write_text(json.dumps(value), encoding='utf8')
            with self.assertRaisesRegex(ValueError, '不符合游戏规则'):
                app.resume_job(job, 1)

    def test_only_an_old_experiment_may_go_on_with_a_lost_role(self):
        value = board(lost())
        with self.assertRaises(ValueError):
            app.encode_scenario(value)
        self.assertTrue(app.encode_scenario(value, began=True))
        put(value['teams'][0], 0, 'DMC', 'Poacher')
        with self.assertRaises(ValueError):
            app.encode_scenario(value, began=True)


class BestTactic(unittest.TestCase):
    def fixed(self):
        """A tactic with a player whose role fixes an instruction that the tactic also holds."""
        phase, place, role, group, value = find(lambda status, _: status == '3')
        team = shaped()
        cell = put(team, phase, place, role, **{f'_{group["id"]}': value})
        scenario = app.validate_scenario(board(team))
        slot = team['phases'][phase].index(cell)
        return scenario, phase, slot, str(group['id'])

    def test_a_player_with_a_fixed_instruction_can_be_changed(self):
        scenario, phase, slot, group = self.fixed()
        options = mode.options(app, scenario, 0, ('player',), (phase,), [slot], {0: {}, 1: {}})
        self.assertGreater(len(options), 5)
        self.assertNotIn((group, 0), {(str(option['group_id']), option['value']) for option in options})
        own = mode.own_tactic(app, scenario['teams'][0])
        self.assertNotIn('covered', own)
        valid = mode.rules(app, {'side': 0, 'options': options, 'tactic': own, 'legality': legality.RULES})
        self.assertTrue(all(valid((index,)) for index in range(len(options))))
        # A search that began before keeps the rules it began with.
        old = mode.rules(app, {'side': 0, 'options': options, 'tactic': {**own, 'covered': [[True] * 11] * 2}})
        self.assertFalse(any(old((index,)) for index in range(len(options))))

    def test_it_proposes_only_what_the_game_offers(self):
        scenario, *_ = self.fixed()
        team = scenario['teams'][0]
        options = mode.options(app, scenario, 0, mode.KINDS, [0, 1], list(range(1, 11)),
                               {0: {5: ['DMR', 'MC']}, 1: {5: ['DMR', 'MC']}})
        valid = mode.rules(app, {'side': 0, 'options': options, 'tactic': mode.own_tactic(app, team), 'legality': legality.RULES})
        settings, built = {'side': 0, 'options': options}, 0
        for index in range(len(options)):
            if valid((index,)):
                changed = copy.deepcopy(team)
                mode.build(app, settings, changed, (index,))
                self.assertEqual(legality.check(app, changed), [], options[index])
                built += 1
        self.assertGreater(built, 100)


class UnknownBuild(unittest.TestCase):
    """The tables of a build the app does not know come from the game, once."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        kept = {key: app.CATALOG[key] for key in app.SHIPPED_RULES}
        self.addCleanup(app.CATALOG.update, kept)
        self.build = {'can_simulate': True, 'original_build_verified': False, 'actual_dll_sha256': 'f' * 64}
        self.asked = 0

    def answer(self, app, folder):
        """What the host prints for the shipped tables, with one status changed."""
        self.asked += 1
        folder.mkdir(parents=True, exist_ok=True)
        version = app.CATALOG['pi_policy_version']
        rows = [dict(event='native_image_fingerprint', sha256='f' * 64)]
        for number, (key, row) in enumerate(app.SHIPPED_RULES['pi_policies'].items()):
            phase, place, role, duty = key.split(':')
            statuses = row[version] if number else row[version][:-1] + '2'
            rows.append(dict(event='pi_policy', version=int(version, 16), phase=int(phase), position=app.POSITIONS[place]['mask'],
                             role=app.ROLES[role]['flags'], duty=duty, statuses=statuses))
        for key, places in app.SHIPPED_RULES['role_eligibility_context'].items():
            backs, single = map(int, key.split(':'))
            for place, phases in places.items():
                for phase, roles in enumerate(phases):
                    rows.append(dict(event='role_policy', cb=backs, dm=1 if single else 2, phase=phase, position=app.POSITIONS[place]['mask'],
                                     mask=sum(int(app.ROLES[role]['flags']) for role in roles)))
        return rows

    def use(self, ask, **changes):
        return legality.use_tables(app, {**self.build, **changes}, app.SHIPPED_RULES, self.folder, ask)

    def test_a_known_build_uses_the_shipped_tables(self):
        self.assertEqual(self.use(self.answer, original_build_verified=True), 'shipped')
        self.assertEqual(self.asked, 0)

    def test_an_unknown_build_is_asked_once(self):
        for _ in range(2):
            self.assertEqual(self.use(self.answer), 'installed')
        self.assertEqual(self.asked, 1)
        first = next(iter(app.SHIPPED_RULES['pi_policies']))
        self.assertTrue(app.CATALOG['pi_policies'][first][app.CATALOG['pi_policy_version']].endswith('2'))
        for key, places in app.SHIPPED_RULES['role_eligibility_context'].items():
            for place, phases in places.items():
                self.assertEqual([set(row) for row in app.CATALOG['role_eligibility_context'][key][place]], [set(row) for row in phases])

    def test_the_message_about_unread_rules_is_a_line_of_its_own(self):
        status = {'message': 'First.', 'tactic_version': app.CATALOG['pi_policy_version']}
        with patch.object(legality, 'use_tables', lambda *_: 'unconfirmed'):
            app.apply_engine_policy(status)
        first, second = status['message'].split('\n')
        self.assertEqual(first, 'First.')
        with patch.object(app.desktop_locale, 'system_language', lambda: {'language': 'en'}):
            self.assertTrue(app.desktop_locale.localize(status['message']).endswith('\n' + app.desktop_locale.localize(second)))
            self.assertNotRegex(app.desktop_locale.localize(second), '[\u3400-\u9fff]')

    def test_an_answer_that_is_not_complete_is_not_used(self):
        def fails(app, folder):
            raise subprocess.TimeoutExpired('host', 90)
        for ask in (fails, lambda *_: [], lambda *a: self.answer(*a)[:-1], lambda *a: self.answer(*a)[1:]):
            self.assertEqual(self.use(ask), 'unconfirmed')
            self.assertIs(app.CATALOG['pi_policies'], app.SHIPPED_RULES['pi_policies'])
            self.assertFalse(list(self.folder.glob('*.json')))


if __name__ == '__main__':
    unittest.main()
