"""A simulated season as an experiment: line-ups, bans and condition from match to match, stopping and resuming.

The save, its clubs and players are made up, and a stand-in plays the matches: what it reports
follows only from a match's input and seed, as with the engine.
"""
import copy
import hashlib
import json
import random
import threading
import time
import unittest
from unittest.mock import patch

from server_inputs import app, scenario, stop_packing
import desktop_match_files as match_files
import desktop_queue
import desktop_resume
import desktop_save_mode
import desktop_season_suite as suite
import desktop_static_plans
import fm27_season as rules
from test_history import HistoryCase

CLUB, SAVE = 500, 'a' * 16
RIVALS = [601, 602, 603, 604]
FIELDS = [desktop_static_plans.POSITION_FIELDS[cell['position']] for cell in app.DEFAULT['teams'][0]['phases'][0]]


def person(uid, field, ability, club=CLUB, name=None, slot=0):
    return dict(unique_id=uid, club_uid=club, team_slot=slot, name=name or f'Player {uid}', ability=dict(current=ability),
                positions={key: 20 if key == field else 1 for key in suite.POSITIONS})


def squad_of(size, club=CLUB):
    """The eleven, then a second player for every position in turn."""
    return [person(club * 100 + n, FIELDS[n % 11], 150 - n, club) for n in range(size)]


class Library(desktop_save_mode.SaveLibrary):
    """A save that exists only here. Choosing a match squad is the app's own code."""

    def __init__(self, folder, squad, fixtures=(), without_coach=(603,)):
        self.app, self.root, self.active, self.real_active, self.failed = app, folder, None, None, {}
        self.squad, self.without_coach, self.asked = squad, without_coach, []
        (folder/'rosters').mkdir()
        for club in RIVALS:
            self.keep(club, squad_of(18, club))
        self.keep(CLUB, squad)
        clubs = [CLUB, *RIVALS]
        self.data = dict(date='2027-07-01', fixtures=list(fixtures), competitions={'7': 11}, tactics=[],
                         clubs=[dict(uid=uid, name=f'Club {uid}') for uid in clubs],
                         leagues=[dict(competition_id=7, stage_id=1, season=2027, club_uids=clubs, complete=True,
                                       fixture_count=20, first_date='2027-08-14', last_date='2028-05-20')])

    def keep(self, club, people):
        (self.root/'rosters'/f'{club}.json').write_text(json.dumps(people), encoding='utf8')

    def folder(self, key):
        return self.root

    def index_data(self, folder):
        return self.data

    def check_binding(self, folder):
        pass

    def ensure_rosters(self, folder, clubs, cancelled=None, **more):
        pass

    def status(self, key=None):
        return dict(id=SAVE, source='made up', source_sha256='0' * 64, date=self.data['date'], build=1)

    def player_values(self, p):
        strength = p['ability']['current'] // 3
        return ([p['positions'][key] for key in suite.POSITIONS] + [strength] * 54,
                {**app.profiles.CONTROLLED_START, 'current_ability': p['ability']['current']})

    def inspect_opponents(self, key, club):
        rows = [dict(key=f'league-coach:x:{uid}', fixture_key=f'league-coach:x:{uid}', club_uid=uid, name=f'Club {uid}',
                     side=1, available=True, same_league=True) for uid in RIVALS if uid not in self.without_coach]
        return dict(opponents=rows, requested_teams=[dict(club_uid=uid, name=f'Club {uid}', same_league=True) for uid in RIVALS])

    def opponent_team(self, key, candidate, side, own_team):
        self.asked.append([p['source_uid'] for p in own_team['players'][:own_team['roster_size']]])
        team = copy.deepcopy(app.DEFAULT['teams'][1])
        team['name'] = 'Club ' + candidate[-3:]
        return desktop_static_plans.roster(self, key, int(candidate[-3:]), team)

    def board(self):
        """The club on the tactics board, as after loading it."""
        value = scenario('Tactic A')
        team = value['teams'][0]
        team['squad'] = []
        for p in self.squad:
            values, profile = self.player_values(p)
            team['squad'].append(dict(name=p['name'], source_uid=p['unique_id'], attributes=values,
                                      initial_attributes=values, native_profile=profile))
        desktop_static_plans.bind_source(team, SAVE, CLUB)
        team['name'] = 'Our club'
        uids = [p['unique_id'] for p in self.squad]
        return self.select_squad(value, 0, uids[:11], uids[11:23][:9], initial=True)


def full_fixtures():
    rows = []
    for number, (club, home) in enumerate([(uid, home) for home in (True, False) for uid in RIVALS]):
        rows.append(dict(competition_id=7, stage_id=1, season_start_year=2027, home_team_slot=0, away_team_slot=0, played=False,
                         home_club_uid=CLUB if home else club, away_club_uid=club if home else CLUB,
                         date=f'2027-08-{14 + number:02}', kick_off_time='16:30', round=None))
    return rows


class SeasonCase(HistoryCase):
    squad = 24

    def setUp(self):
        super().setUp()
        folder = self.runs.parent/f'{self.runs.name}_save'
        folder.mkdir()
        self.addCleanup(__import__('shutil').rmtree, folder)
        self.library = Library(folder, squad_of(self.squad))
        self.inputs, self.batches, self.events, self.stops, self.crashes, self.ends = {}, [], {}, {}, {}, {}
        test = self

        class Runner:
            counted_sessions = True

            def __init__(self, root, workers, **kwargs):
                self.stop = threading.Event()

            def cancel(self):
                self.stop.set()

            def run(self, tasks, result, progress):
                test.batches.append([task['variant'] for task in tasks])
                for task in tasks:
                    label = task['variant']
                    for path in test.stops.pop(label, ()):
                        test.post(path, {'id': test.id})
                    if self.stop.is_set():
                        return
                    if label in test.ends:
                        raise test.ends.pop(label)
                    test.inputs[label] = task
                    failures = test.crashes.get(label)
                    if failures:
                        result(dict(variant=label, seed=task['seed'], failed=True, failure_phase='native_session', errors=[failures.pop()]))
                        return
                    task['path'].write_text('log ' + label, encoding='utf8')
                    result(test.outcome(task))
                    progress([])

        for patcher in (patch.object(app, 'SAVE_LIBRARY', self.library), patch.object(app, 'DesktopWarmRunner', Runner),
                        patch.object(desktop_resume, 'validate_saved_run', self.validated)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.checked = []

    def validated(self, job, known, planned, run):
        self.checked.append(run['variant'])
        self.assertEqual(app.encode_scenario(planned.scenario(run['variant'])), match_files.read(job['_dir'], f"{run['variant']}.bin"))

    def outcome(self, task):
        """What the engine would report. test.events[label] replaces parts of it."""
        content, label = task['config'].read_bytes(), task['variant']
        chance = random.Random(hashlib.sha256(content + str(task['seed']).encode()).hexdigest())
        states = task['scenario'].get('save_player_state')
        totals, minutes, live, injuries = [], [], [], []
        for side, team in enumerate(task['scenario']['teams']):
            for slot, p in enumerate(team['players'][:team.get('roster_size')]):
                who = dict(side=side, native_id=p['native_id'])
                minutes.append(dict(who, minutes=90 if slot < 11 else 0))
                live.append(dict(who, percent=[states[str(p['source_uid'])]['condition'] / 100 if states else 100., 70.]))
                if slot < 11 and chance.random() < .25:
                    totals.append(dict(who, goals=0, yellow_cards=1, red_cards=0))
                if slot < 11 and chance.random() < .02:
                    injuries.append(dict(who, name=p['name'], nominal_minute=30))
        events = dict(collected=True, native_player_totals=totals, playing_time=dict(match_minutes=90, players=minutes),
                      live_condition=dict(players=live), registered_match_injuries=injuries, goals=[], cards=[])
        change = self.events.get(label, {})
        events.update(change(task) if callable(change) else change)
        teams = [dict(xg=round(chance.random() * 3, 2), possession=.5, shots=9, completed_passes=5, passes=10) for _ in range(2)]
        return dict(variant=label, seed=task['seed'], log=task['path'].name, result=dict(score=[chance.randrange(4), chance.randrange(4)]),
                    score_changes=[], elapsed_seconds=1., attempts=1, statistics=dict(teams=teams), events=events)

    def cards(self, uid, yellow=0, red=0):
        """A match in which only this player is booked."""
        def events(task):
            for side, team in enumerate(task['scenario']['teams']):
                for p in team['players'][:team['roster_size']]:
                    if p['source_uid'] == uid:
                        return dict(native_player_totals=[dict(side=side, native_id=p['native_id'], goals=0, yellow_cards=yellow, red_cards=red)],
                                    registered_match_injuries=[])
            return dict(native_player_totals=[], registered_match_injuries=[])
        return events

    def quiet(self, seasons=1):
        """No cards and injuries unless a test asks for them."""
        for season in range(1, seasons + 1):
            for number in range(1, 9):
                self.events[f'S{season}_{number:02}'] = self.events[f'P{season}_{number:02}'] = self.cards(None)

    def request(self, **changes):
        return {**dict(scenario=self.library.board(), save_id=SAVE, club_uid=CLUB, workers=2, seed_mode='fixed', first_seed=7,
                       seasons=1, schedule='made_up'), **changes}

    def begin(self, status=202, **changes):
        answer = self.post('/api/season/run', self.request(**changes), status)
        if status != 202:
            return answer['error']
        self.id = answer['id']
        return app.JOBS[self.id]

    def work(self):
        """What was added is prepared, and then played."""
        while self.submitted:
            function, *args = self.submitted.pop(0)
            function(*args)

    def play(self, **changes):
        job = self.begin(**changes)
        self.work()
        self.assertEqual((job['status'], job.get('error')), ('complete', None))
        return job

    def bins(self, job):
        """Every match input of an experiment, loose or packed."""
        folder = job['_dir']
        names = {path.name for path in folder.glob('*.bin')} | set(match_files.packed_in(folder).files)
        return {name: match_files.read(folder, name) for name in names if name.endswith('.bin')}

    def resume(self, status=202):
        return self.post('/api/resume', {'id': self.id, 'workers': 2}, status)

    def own(self, label, nominated=False):
        """The UIDs of our starters, or of everybody nominated."""
        value = self.inputs[label]['scenario']
        notes = next(run['season'] for run in app.JOBS[self.id]['runs'] if run['variant'] == label)
        team = value['teams'][0 if notes['home'] else 1]
        order = range(team['roster_size']) if nominated else team['lineup']
        return [team['players'][index]['source_uid'] for index in order]


class Seasons(SeasonCase):
    def test_a_season_is_an_ordinary_experiment(self):
        job = self.begin()
        self.assertEqual((job['experiment_type'], job['status'], job['total']), ('season', 'queued', 8))
        self.assertFalse(self.get('/api/desktop-idle')['idle'])
        self.work()
        self.assertEqual((job['status'], job['completed'], len(job['runs'])), ('complete', 8, 8))
        stop_packing()
        self.assertTrue(self.get('/api/desktop-idle')['idle'])
        self.assertTrue((job['_dir']/'matches.log').is_file())
        self.start()
        saved = self.get('/api/jobs/' + self.id)
        self.assertEqual([run['season']['round'] for run in sorted(saved['runs'], key=lambda run: run['variant'])], list(range(8)))
        self.assertEqual(saved['season_report'], job['season_report'])
        self.assertEqual(self.get('/api/jobs?brief=1')[0]['experiment_type'], 'season')
        self.post('/api/jobs/delete', {'id': self.id})
        self.assertFalse(job['_dir'].exists())

    def test_it_is_named_after_the_club(self):
        self.assertIn(self.begin()['name'], ('Season · Our club #01', '赛季 · Our club #01'))

    def test_every_opponent_twice_once_at_home(self):
        job = self.play()
        notes = [run['season'] for run in job['runs']]
        self.assertEqual(sorted((n['opponent'], n['home']) for n in notes), sorted((o, h) for o in range(4) for h in (False, True)))
        clubs = {row['club_uid']: row for row in job['season']['opponents']}
        self.assertEqual(set(clubs), set(RIVALS))
        self.assertEqual(sorted(row['rank'] for row in clubs.values()), [1, 2, 3, 4])
        self.assertIsNone(clubs[603]['key'])  # no coach's tactic: default formation, own players

    def test_the_opponent_faces_the_line_up_of_the_day(self):
        self.library.opponent_team = lambda key, candidate, side, own: Library.opponent_team(self.library, key, candidate, side, own)
        with patch.object(suite, 'INDEPENDENT', ('nothing',)):
            self.play()
        known = [self.own(label, True) for label in sorted(self.inputs)]
        self.assertTrue(all(asked in known for asked in self.library.asked[-3:]))

    def test_what_a_season_does_not_allow_beside_it(self):
        self.begin()
        self.assertIn('赛季模拟正在进行或等待中', self.post('/api/save/import', dict(path='x.fm'), 400)['error'])
        self.assertIn('请等待或取消实验', self.post('/api/save/real-generation', dict(id=SAVE, league='x'), 400)['error'])
        app.JOBS.clear()
        self.library.active = 'x'
        self.assertIn('解析完成', self.begin(400))
        self.library.active, self.library.real_active = None, 'x'
        self.assertIn('真实AI', self.begin(400))
        self.assertEqual(app.JOBS, {})

    def test_a_board_without_the_club_s_squad_is_refused(self):
        self.assertIn('重新载入', self.post('/api/season/run', {**self.request(), 'scenario': scenario()}, 400)['error'])
        self.assertIn('战术 B', self.begin(400, switch=dict(mode='away_only')))
        self.assertIn('战术 A', self.begin(400, plain=True))
        for change in (dict(seasons=0), dict(seasons=51), dict(rest_days=2), dict(rotation_limit=59), dict(fatigue=1),
                       dict(rule='x'), dict(morale='x'), dict(schedule='x'), dict(switch=dict(mode='x'))):
            with self.subTest(change):
                self.begin(400, **change)

    def test_a_tactic_the_game_does_not_allow_stops_the_season_before_its_first_match(self):
        def bad(value):
            value['teams'][0]['phases'][0][2]['role'] = 'Poacher'
            return value
        for rules in ('game', 'lab'):
            self.assertIn('不符合游戏规则', self.begin(400, scenario={**bad(self.library.board()), 'rules': rules}))
            self.assertIn('不符合游戏规则', self.begin(400, switch=dict(mode='away_only'), tactic_b=bad(self.library.board())['teams'][0],
                                                       scenario={**self.library.board(), 'rules': rules}))
        # A later opponent counts as well: his tactic is checked when the season starts. The game gave him this one.
        plain = self.library.opponent_team
        def opponent(key, candidate, side, own_team):
            team = plain(key, candidate, side, own_team)
            if candidate.endswith(str(RIVALS[-1])):
                team['tactic_name'] = 'Theirs'
                team['phases'][0][2].update(role='Poacher', duty=app.role_duty.DUTIES['Poacher'])
                if given:
                    app.legality.remember(app, team)
            return team
        given = True
        with patch.object(self.library, 'opponent_team', opponent):
            job = self.begin()
            self.work()
        self.assertEqual((job['status'], job['completed']), ('complete', job['total']))
        row, = job['rule_notes']
        self.assertEqual(row['name'], f'Club {RIVALS[-1]}')
        self.assertIn(app.ROLES['Poacher']['label'], row['notes'][0])
        # Without that it stops the season before its first match.
        (self.runs.parent/'game_rules'/app.legality.GAME_TACTICS).unlink()
        given, self.inputs = False, {}
        with patch.object(self.library, 'opponent_team', opponent):
            job = self.begin()
            self.work()
        self.assertEqual((job['status'], job['completed'], self.inputs), ('error', 0, {}))
        self.assertIn('不符合游戏规则', job['error'])
        self.assertIn(app.ROLES['Poacher']['label'], job['error'])

    def test_options_name_the_rule_and_whether_there_is_a_calendar(self):
        found = self.post('/api/season/options', dict(save_id=SAVE, club_uid=CLUB))
        self.assertEqual((found['rounds'], found['schedule']), (8, False))
        self.assertIn('英超', found['rule'])
        self.library.data['fixtures'] = full_fixtures()
        self.assertTrue(self.post('/api/season/options', dict(save_id=SAVE, club_uid=CLUB))['schedule'])
        self.library.data['competitions'] = {}
        self.assertIn('通用规则', self.post('/api/season/options', dict(save_id=SAVE, club_uid=CLUB))['rule'])
        self.assertEqual(self.play()['season']['rule']['id'], 'general')


class LineUps(SeasonCase):
    squad = 20

    def test_a_ban_in_a_small_squad_never_brings_in_a_nameless_player(self):
        self.quiet()
        banned = CLUB * 100 + 4
        self.events['S1_02'] = self.cards(banned, red=1)
        job = self.play()
        self.assertEqual([banned in self.own(f'S1_{n:02}', True) for n in range(1, 9)], [True, True, False, False, False, True, True, True])
        self.assertEqual([len(run['season']['suspended']) for run in job['runs']].count(1), 3)
        for task in self.inputs.values():
            nominated = [p for team in task['scenario']['teams'] for p in team['players'][:team['roster_size']]]
            self.assertTrue(all(p.get('source_uid') and p['name'] != '未入比赛名单' for p in nominated))
            self.assertEqual(set(task['scenario']['save_player_state']), {str(p['source_uid']) for p in nominated})

    def test_a_second_yellow_card_bans_once_and_leaves_the_total(self):
        self.quiet()
        player = CLUB * 100 + 3
        for number in (1, 2, 3, 4):
            self.events[f'S1_{number:02}'] = self.cards(player, yellow=1)
        self.events['S1_05'] = self.cards(player, yellow=2, red=1)
        self.events['S1_07'] = self.cards(player, yellow=1)
        job = self.play(rule='la_liga')
        booked = [run['season']['cards'][0] for run in sorted(job['runs'], key=lambda run: run['variant']) if run['season']['cards']]
        self.assertEqual([(card['cumulative'], card['new_ban']) for card in booked], [(1, 0), (2, 0), (3, 0), (4, 0), (4, 1), (5, 1)])
        self.assertEqual([player in self.own(f'S1_{n:02}', True) for n in (5, 6, 7, 8)], [True, False, True, False])

    def test_bans_can_be_switched_off(self):
        self.quiet()
        banned = CLUB * 100 + 4
        self.events['S1_02'] = self.cards(banned, red=1)
        job = self.play(suspensions=False, rotation=False)
        self.assertEqual([(card['red'], card['new_ban']) for run in job['runs'] for card in run['season']['cards']], [(1, 0)])
        self.assertTrue(all(banned in self.own(f'S1_{n:02}') for n in range(1, 9)))

    def test_captains_and_takers_name_the_same_players_after_a_change(self):
        self.quiet()
        first = CLUB * 100
        board = self.library.board()
        team = board['teams'][0]
        team['captains'] = [4, 5, 6]
        team['takers'] = {key: [9, 5] for key in team['takers']}
        team['setpieces']['role_priorities'] = {key: [6, 4] for key in team['setpieces']['role_priorities']}
        self.events['S1_01'] = self.cards(first + 5, red=1)
        with patch.object(self.library, 'board', lambda: board):
            self.play(rotation_limit=95, rest_days=3)
        changed = 0
        for label, task in self.inputs.items():
            side = 0 if any(p.get('source_uid') == first for p in task['scenario']['teams'][0]['players']) else 1
            team = task['scenario']['teams'][side]
            uids = [p.get('source_uid') for p in team['players'][:team['roster_size']]]
            changed += uids[:11] != [first + n for n in range(11)]
            here = lambda wanted: [first + n for n in wanted if first + n in uids]
            name = lambda values: [uids[index] for index in values]
            self.assertEqual(name(team['captains']), here([4, 5, 6]))
            self.assertTrue(all(name(values) == here([9, 5]) for values in team['takers'].values()))
            self.assertTrue(all(name(values) == here([6, 4]) for values in team['setpieces']['role_priorities'].values()))
        self.assertGreater(changed, 0)

    def test_tired_players_are_rested_and_counted(self):
        self.quiet()
        tired = self.play(rotation_limit=95, rest_days=3)
        self.assertGreater(tired['season_report']['kinds']['S']['seasons'][0]['rotated'], 0)
        self.inputs.clear()
        self.play(rotation=False, rest_days=3)
        self.assertEqual({tuple(self.own(f'S1_{n:02}')) for n in range(1, 9)}, {tuple(CLUB * 100 + n for n in range(11))})

    def test_a_season_without_fatigue_and_morale_needs_no_player_state(self):
        job = self.play(fatigue=False, morale='fixed')
        self.assertFalse(any('save_player_state' in task['scenario'] for task in self.inputs.values()))
        self.assertEqual(job['season']['rotation'], None)

    def test_a_player_without_a_uid_stops_the_season_with_a_reason(self):
        job = self.begin()
        def nameless(*args):
            team = Library.opponent_team(self.library, *args)
            del team['players'][15]['source_uid']
            return team
        self.library.opponent_team = nameless
        self.work()
        self.assertEqual((job['status'], job['completed']), ('error', 0))
        self.assertIn('没有存档编号', job['error'])

    def test_a_match_that_did_not_take_the_condition_stops_the_season_with_a_reason(self):
        self.quiet()
        self.events['S1_03'] = dict(live_condition=None)
        job = self.begin()
        self.work()
        self.assertEqual((job['status'], job['completed']), ('error', 2))
        self.assertIn('开赛体能', job['error'])
        # The same match would end it again, so the page offers no way to go on.
        self.assertEqual(app.resume_refusal(job), job['error'])
        self.assertEqual(self.resume(400)['error'], job['error'])


class BigSquad(SeasonCase):
    squad = 30

    def test_a_player_outside_the_match_squad_can_come_in(self):
        self.quiet()
        board = self.library.board()['teams'][0]
        named = {p['source_uid'] for p in board['players'][:board['roster_size']]}
        # Both players for one position are sent off; the third was not nominated before.
        slot = next(n for n in range(1, 8) if FIELDS.count(FIELDS[n]) == 1)
        first, second, third = (CLUB * 100 + slot + n for n in (0, 11, 22))
        self.events['S1_01'] = self.cards(first, red=1)
        self.events['S1_02'] = self.cards(second, red=1)
        self.play(rotation=False)
        self.assertNotIn(third, named)
        self.assertEqual([self.own(f'S1_{n:02}')[slot] for n in (1, 2, 3)], [first, second, third])


class TacticB(SeasonCase):
    def tactic(self):
        value = scenario('Tactic B', mentality=7)['teams'][0]
        return {key: value[key] for key in ('tactic_name', 'mentality', 'instructions', 'native_extra_team_bits', 'phases')}

    def test_each_season_is_played_again_without_b_on_the_same_calendar_and_seeds(self):
        job = self.play(seasons=2, plain=True, switch=dict(mode='away_only'), tactic_b=self.tactic())
        self.assertEqual((job['total'], job['completed']), (32, 32))
        self.assertEqual([len(batch) for batch in self.batches], [4] * 8)
        runs = {run['variant']: run for run in job['runs']}
        for season in (1, 2):
            for number in range(1, 9):
                main, plain = (runs[f'{kind}{season}_{number:02}'] for kind in 'SP')
                self.assertEqual(main['seed'], plain['seed'])
                for key in ('opponent', 'home', 'day'):
                    self.assertEqual(main['season'][key], plain['season'][key])
                self.assertEqual((main['season']['tactic'], plain['season']['tactic']), ('A' if main['season']['home'] else 'B', 'A'))
                team = self.inputs[main['variant']]['scenario']['teams'][0 if main['season']['home'] else 1]
                self.assertEqual(team['mentality'] == 7, not main['season']['home'])
        self.assertEqual(len({run['seed'] for run in job['runs']}), 16)
        points = {kind: [season['points'] for season in job['season_report']['kinds'][kind]['seasons']] for kind in 'SP'}
        difference = job['season_report']['difference']
        self.assertEqual(difference['mean'], sum(a - b for a, b in zip(points['S'], points['P'])) / 2)
        self.assertEqual(difference['n'], 2)

    def test_the_club_s_saved_tactic_can_be_b(self):
        self.library.data['tactics'] = [dict(club_uid=CLUB, team_slot=0, name='Saved'), dict(club_uid=1, team_slot=0, name='Theirs')]
        self.library.parsed_plan = lambda key, index: index
        self.library.apply_plan = lambda team, plan: team.update(mentality=1)
        job = self.play(switch=dict(mode='away_only'), tactic_b_index=0)
        self.assertEqual(job['season']['tactics'], dict(A='Tactic A', B='Saved'))
        self.assertIn('不属于', self.begin(400, switch=dict(mode='away_only'), tactic_b_index=1))

    def test_switching_conditions(self):
        def used(mode, home=True, rank=1, strength=70, **more):
            return suite.select_tactic_for_match(dict(mode=mode, top_n=6, strength_delta=2, **more), is_home=home, opponent_rank=rank,
                                                 opponent_strength=strength, own_strength=70)
        self.assertEqual([used('off', False), used('away_only'), used('away_only', False)], ['A', 'A', 'B'])
        self.assertEqual([used('top_n', rank=6), used('top_n', rank=7)], ['B', 'A'])
        self.assertEqual([used('away_top_n'), used('away_top_n', False), used('away_top_n', False, 7)], ['A', 'B', 'A'])
        self.assertEqual([used('strength_delta', strength=72), used('strength_delta', strength=71.9)], ['B', 'A'])


class StopAndResume(SeasonCase):
    def test_a_season_goes_on_exactly_where_it_stopped(self):
        whole = self.play(seasons=2)
        expected, table = self.bins(whole), whole['season_report']
        for path, status in (('/api/pause', 'paused'), ('/api/cancel', 'cancelled')):
            with self.subTest(path):
                self.batches.clear()
                job = self.begin(seasons=2)
                self.stops['S2_08'] = [path]  # round 8 of the first season is over, that of the second is not
                self.work()
                self.assertEqual((job['status'], job['completed']), (status, 15))
                self.start()
                job = app.JOBS[self.id]
                self.checked.clear()
                self.resume()
                self.work()
                self.assertEqual((job['status'], job['completed'], job.get('error')), ('complete', 16, None))
                self.assertEqual(self.batches[-1], ['S2_08'])
                self.assertEqual(sorted(self.checked), sorted(name[:-4] for name in expected if name != 'S2_08.bin'))
                self.assertEqual(self.bins(job), expected)
                self.assertEqual(job['season_report'], table)

    def test_every_later_input_is_the_same_wherever_it_stopped(self):
        expected = self.bins(self.play())
        for stopped in (2, 5, 8):
            job = self.begin()
            self.stops[f'S1_{stopped:02}'] = ['/api/pause']
            self.work()
            self.assertEqual(job['completed'], stopped - 1)
            self.start()
            self.resume()
            self.work()
            self.assertEqual(self.bins(app.JOBS[self.id]), expected)

    def test_a_cancel_in_the_middle_of_a_match_keeps_the_rounds_before(self):
        job = self.begin()
        self.stops['S1_04'] = ['/api/cancel']
        self.work()
        self.assertEqual((job['status'], job['completed']), ('cancelled', 3))
        self.start()
        saved = self.get('/api/jobs/' + self.id)
        self.assertEqual(sorted(run['variant'] for run in saved['runs']), ['S1_01', 'S1_02', 'S1_03'])
        self.assertEqual(saved['season_report']['kinds']['S']['seasons'][0]['played'], 3)
        self.assertIsNone(saved['season_report']['kinds']['S']['points'])

    def test_a_changed_input_or_save_is_not_continued(self):
        job = self.begin()
        self.stops['S1_04'] = ['/api/pause']
        self.work()
        config = job['_dir']/'S1_02.bin'
        original = config.read_bytes()
        config.write_bytes(original + b'x')
        self.resume()
        self.work()
        self.assertEqual(job['status'], 'error')
        self.assertIn('重新计算的比赛输入与保存的不同', job['error'])
        config.write_bytes(original)
        with patch.object(self.library, 'status', lambda key=None: dict(source_sha256='1' * 64)):
            self.assertIn('存档已改变', self.resume(400)['error'])
        self.library.active = 'x'
        self.assertIn('解析完成', self.resume(400)['error'])
        self.library.active = None
        self.resume()
        self.work()
        self.assertEqual(job['status'], 'complete')
        self.assertIn('已经完成', self.resume(400)['error'])

    def test_stopping_while_the_seasons_are_worked_out_again(self):
        job = self.begin()
        self.stops['S1_04'] = ['/api/pause']
        self.work()
        self.resume()
        job['pausable'] = True
        self.post('/api/pause', {'id': self.id})
        job['_cancel'] = 'pause'
        self.work()
        self.assertEqual((job['status'], job['completed']), ('paused', 3))
        self.resume()
        self.work()
        self.assertEqual(job['status'], 'complete')

    def test_an_engine_crash_plays_only_that_match_again(self):
        self.crashes['S1_03'] = ['原生会话退出 3']
        job = self.play()
        self.assertEqual((job['completed'], len(job['failure_history'])), (8, 1))
        self.crashes['S1_03'] = ['原生会话退出 3', '原生会话退出 3']
        job = self.begin()
        self.work()
        self.assertEqual((job['status'], job['completed']), ('error', 2))

    def test_a_run_ended_by_the_engine_leaves_a_table_of_every_kept_match(self):
        # The last of three seasons is played when the engine gives up; the two before it are whole.
        self.ends['S3_08'] = RuntimeError('未连接到 Steam')
        job = self.begin(seasons=3)
        self.work()
        table = lambda: job['season_report']['kinds']['S']
        self.assertEqual((job['status'], job['completed']), ('error', 23))
        self.assertEqual([season['played'] for season in table()['seasons']], [8, 8, 7])
        self.assertEqual((table()['complete'], table()['points']['n']), (2, 2))
        self.assertNotIn('season_now', job)
        self.resume()
        self.work()
        self.assertEqual((job['status'], table()['complete']), ('complete', 3))

    def test_a_shortened_log_shortens_the_table(self):
        import desktop_match_log
        for packed in (False, True):
            with self.subTest(packed=packed):
                job = self.play()
                whole = job['season_report']['kinds']['S']['seasons'][0]
                log = job['_dir']/desktop_match_log.LOG
                with open(log, 'r+b') as stream:
                    stream.truncate(log.stat().st_size - 5)
                self.start()
                job = app.JOBS[job['id']]
                (app.packed_runs if packed else app.load_page_runs)(job)
                self.assertEqual(job['completed'], 7)
                season = job['season_report']['kinds']['S']['seasons'][0]
                self.assertEqual((whole['played'], season['played']), (8, 7))
                self.assertIsNone(job['season_report']['kinds']['S']['points'])

    def test_a_ban_for_a_straight_red_card_of_one_s_own(self):
        league = suite.chosen_rule(app, {'rule': 'serie_a'}, 32)
        own = suite.chosen_rule(app, {'rule': 'serie_a', 'rule_red': 3}, 32)
        self.assertEqual((league['straight_red_games'], own['straight_red_games'], own['own_red']), (1, 3, True))
        self.assertEqual((own['thresholds'], own['label']), (league['thresholds'], league['label']))
        self.assertNotIn('own_red', league)
        self.assertEqual(suite.chosen_rule(app, {'rule_red': 2}, 999)['straight_red_games'], 2)
        with self.assertRaises(ValueError):
            suite.chosen_rule(app, {'rule': 'auto', 'rule_red': 7}, 11)

    def test_cancelled_before_it_started(self):
        job = self.begin()
        self.post('/api/cancel', {'id': self.id})
        self.work()
        self.assertEqual((job['status'], job['completed']), ('cancelled', 0))


class Queue(SeasonCase):
    """Seasons beside other experiments, with the app's own queue."""

    def setUp(self):
        super().setUp()
        patcher = patch.object(app.POOL, 'submit', lambda *call: desktop_queue.ExperimentQueue.submit(app.POOL, *call))
        patcher.start()
        self.addCleanup(patcher.stop)
        app.POOL.reset()
        app.POOL.playing.clear()
        self.gate = threading.Event()  # matches are played only while it is set
        self.addCleanup(self.finish)
        played = app.DesktopWarmRunner.run

        def run(runner, tasks, *rest):
            while not self.gate.wait(.01) and not runner.stop.is_set():
                pass
            return played(runner, tasks, *rest)
        patcher = patch.object(app.DesktopWarmRunner, 'run', run)
        patcher.start()
        self.addCleanup(patcher.stop)

    def finish(self):
        self.gate.set()
        app.POOL.change(held=False)
        self.until(lambda: not app.POOL.playing and not app.POOL.waiting)
        app.POOL.reset()
        stop_packing()

    def until(self, test, seconds=60):
        end = time.time() + seconds
        while time.time() < end and not test():
            time.sleep(.01)
        self.assertTrue(test())

    def plain(self):
        return app.JOBS[self.post('/api/run', dict(scenario=scenario(), workers=1, seed_mode='fixed', first_seed=1, count=2), 202)['id']]

    def states(self):
        return {row['id']: row['state'] for row in self.get('/api/queue')['experiments']}

    def prepared(self, job):
        self.until(lambda: not job['preparing'])

    def test_a_season_waits_its_turn_and_plays_alone(self):
        self.post('/api/queue/settings', {'at_once': 3})
        first = self.plain()
        season = self.begin()
        later = self.plain()
        self.prepared(season)
        self.assertEqual(self.states(), {first['id']: 'playing', season['id']: 'waiting', later['id']: 'waiting'})
        self.gate.set()
        self.until(lambda: all(job['status'] not in ('queued', 'running') for job in (first, season, later)))
        self.assertEqual([(job['status'], job.get('error')) for job in (first, season, later)], [('complete', None)] * 3)
        self.assertGreaterEqual(season['started'], first['finished'])
        self.assertGreaterEqual(later['started'], season['finished'])
        self.assertEqual(season['completed'], 8)

    def test_a_second_season_can_be_added_while_one_plays(self):
        first, second = self.begin(), self.begin(first_seed=99)
        self.prepared(second)
        self.assertEqual(self.states(), {first['id']: 'playing', second['id']: 'waiting'})
        self.gate.set()
        self.until(lambda: first['status'] == second['status'] == 'complete')

    def test_a_waiting_season_plays_the_same_after_a_restart(self):
        self.gate.set()
        whole = self.begin()
        self.until(lambda: whole['status'] == 'complete' and not app.POOL.playing)
        expected = self.bins(whole)
        self.gate.clear()
        first, season = self.plain(), self.begin()
        self.prepared(season)
        self.post('/api/pause', {'id': first['id']})
        # The program ends before the season's turn.
        app.POOL.change(held=True)
        self.until(lambda: not app.POOL.playing)
        self.start()
        season = app.JOBS[season['id']]
        self.assertEqual((season['status'], self.states()[season['id']]), ('queued', 'waiting'))
        self.gate.set()
        self.post('/api/queue/start', {'now': True})
        self.until(lambda: season['status'] not in ('queued', 'running'))
        self.assertEqual((season['status'], season.get('error')), ('complete', None))
        self.until(lambda: not app.PACKING.busy())
        self.assertEqual(self.bins(season), expected)

    def test_the_tactic_of_a_waiting_season_is_checked_when_its_turn_comes(self):
        first, season = self.plain(), self.begin()
        self.prepared(season)
        self.inputs = {}
        finding = dict(level='illegal', kind='rule', phase=0, slot=1, text='changed rule')
        real = app.legality.check
        with patch.object(app.legality, 'check', lambda server, tactic, *rest: real(server, tactic, *rest) + [finding] * (
                tactic.get('name') == 'Our club')):
            self.gate.set()
            self.until(lambda: season['status'] not in ('queued', 'running'))
        self.assertEqual((first['status'], season['status'], season['completed']), ('complete', 'error', 0))
        self.assertIn('changed rule', season['error'])

    def test_a_packed_season_goes_on_like_a_loose_one(self):
        self.gate.set()
        whole = self.begin()
        self.until(lambda: whole['status'] == 'complete' and not app.PACKING.busy())
        self.assertEqual([path.name for path in whole['_dir'].glob('*.bin')] + [path.name for path in whole['_dir'].glob('S1*.jsonl')], [])
        self.stops['S1_05'] = ['/api/cancel']
        season = self.begin()
        self.until(lambda: season['status'] == 'cancelled' and not app.POOL.playing and not app.PACKING.busy())
        self.assertEqual((season['completed'], list(season['_dir'].glob('*.bin'))), (4, []))
        self.checked.clear()
        self.resume(202)
        self.until(lambda: season['status'] not in ('queued', 'running') and not app.PACKING.busy())
        self.assertEqual((season['status'], season.get('error')), ('complete', None))
        self.assertEqual(len(self.checked), 4)
        self.assertEqual(self.bins(season), self.bins(whole))
        self.assertEqual(season['season_report'], whole['season_report'])


class Calendar(SeasonCase):
    def test_a_made_up_calendar_is_a_double_round_robin(self):
        for count in (4, 17, 19):
            for season in range(30):
                rows = suite.made_up_schedule(count, 7, season, '2027-08-01', 5)
                self.assertEqual(sorted((row['opponent'], row['home']) for row in rows), [(o, h) for o in range(count) for h in (False, True)])
                venues = ''.join('H' if row['home'] else 'A' for row in rows)
                self.assertNotIn('HHH', venues)
                self.assertNotIn('AAA', venues)
                half = [(row['opponent'], row['home']) for row in rows]
                self.assertEqual(half[count:], [(o, not h) for o, h in half[:count]])
                self.assertEqual([row['when'] for row in rows[:2]], ['2027-08-01T15:00', '2027-08-06T15:00'])

    def test_its_order_does_not_follow_strength(self):
        orders = [[row['opponent'] for row in suite.made_up_schedule(19, 7, season, '2027-08-01', 5)[:19]] for season in range(40)]
        self.assertEqual(len({tuple(order) for order in orders}), 40)
        self.assertEqual(orders[3], [row['opponent'] for row in suite.made_up_schedule(19, 7, 3, '2027-08-01', 5)[:19]])
        place = [sum(order.index(club) for order in orders) / 40 for club in range(19)]
        self.assertTrue(all(5 < value < 13 for value in place), place)

    def test_the_save_s_own_calendar_with_its_days(self):
        self.library.data['fixtures'] = full_fixtures()
        job = self.play(schedule='save')
        self.assertEqual(job['season']['schedule']['kind'], 'save')
        notes = sorted((run['season'] for run in job['runs']), key=lambda n: n['round'])
        self.assertEqual([n['day'] for n in notes], [f'2027-08-{14 + n:02}' for n in range(8)])
        self.assertEqual([n['home'] for n in notes], [True] * 4 + [False] * 4)
        clubs = [job['season']['opponents'][n['opponent']]['club_uid'] for n in notes]
        self.assertEqual(clubs, RIVALS * 2)

    def test_an_incomplete_calendar_is_not_used(self):
        for broken in (full_fixtures()[1:], full_fixtures() + full_fixtures()[:1], [dict(row, date=None) for row in full_fixtures()]):
            self.library.data['fixtures'] = broken
            self.assertEqual(self.begin(schedule='save')['season']['schedule']['kind'], 'made_up')
            app.JOBS.clear()


class SecondLineUp(unittest.TestCase):
    """A 4-3-3 changes to a 5-3-2 with exactly one natural player for every position of either."""
    A = ['gk', 'dr', 'dc', 'dc', 'dl', 'mc', 'mc', 'mc', 'amr', 'aml', 'stc']
    B = ['gk', 'wbr', 'dc', 'dc', 'dc', 'wbl', 'mc', 'mc', 'mc', 'stc', 'stc']

    def test_nobody_plays_out_of_position(self):
        natural = [*self.A, 'wbr', 'wbl', 'dc', 'stc']
        people = {uid: dict(positions={key: 20 if key == field else 1 for key in suite.POSITIONS}, ability=dict(current=100 + uid))
                  for uid, field in enumerate(natural, 1)}
        kept = suite.eleven_for(self.B, people, list(range(1, 12)))
        self.assertEqual(sum(uid is not None for uid in kept), 7)  # all of A who have a place in B
        names = {field: name for name, field in desktop_static_plans.POSITION_FIELDS.items()}
        chosen = suite.select(people, [names[field] for field in self.B], {uid: (False, False) for uid in people},
                              saved_starters=kept, bench_limit=4)
        self.assertEqual([natural[uid - 1] for uid in chosen['starters']], self.B)
        self.assertFalse([c for c in chosen['changes'] if c['reason'] == 'rotation'])

    def test_the_most_familiar_places_win(self):
        people = {uid: dict(positions={**dict.fromkeys(suite.POSITIONS, 1), **skills}) for uid, skills in
                  {1: dict(dc=20, dl=16), 2: dict(dc=18), 3: dict(mc=14)}.items()}
        self.assertEqual(suite.eleven_for(['dc', 'dl', 'mc'], people, [1, 2, 3]), [2, 1, None])


class Report(unittest.TestCase):
    def run_of(self, kind, season, number, score, home=True, tactic='A'):
        notes = dict(kind=kind, season=season, round=number, opponent=0, home=home, tactic=tactic, cards=[], injuries=[],
                     suspended=[1], injured=[], rotated=[])
        return dict(variant=f'{kind}{season}_{number}', season=notes, result=dict(score=score), statistics=dict(teams=[dict(xg=1), dict(xg=2)]))

    def report(self, runs, plain=False):
        return suite.report(dict(opponents=[{}], plain=plain), runs)

    def test_points_count_whole_seasons_only(self):
        runs = [self.run_of('S', 0, 0, [2, 0]), self.run_of('S', 0, 1, [2, 1], False), self.run_of('S', 1, 0, [1, 1])]
        found = self.report(runs)['kinds']['S']
        self.assertEqual([season['points'] for season in found['seasons']], [3, 1])
        self.assertEqual((found['complete'], found['points']), (1, dict(mean=3, n=1, low=None, high=None)))
        self.assertEqual((found['seasons'][0]['scored'], found['seasons'][0]['conceded'], found['seasons'][0]['suspended']), (3, 2, 2))

    def test_a_difference_is_named_only_outside_its_range(self):
        def verdict(pairs):
            runs = []
            for season, (main, plain) in enumerate(pairs):
                for kind, wins in (('S', main), ('P', plain)):
                    runs += [self.run_of(kind, season, number, [1, 0] if number < wins else [0, 1]) for number in range(2)]
            return self.report(runs, True)['difference']
        self.assertEqual(verdict([(2, 1)] * 5)['verdict'], 'better')
        self.assertEqual(verdict([(1, 2)] * 5)['verdict'], 'worse')
        self.assertEqual(verdict([(2, 1), (1, 2), (2, 1)])['verdict'], 'none')
        self.assertIsNone(verdict([(2, 1)])['verdict'])
        self.assertIsNone(self.report([self.run_of('S', 0, 0, [1, 0])], True)['difference'])

    def test_the_league_table_has_no_place_in_it(self):
        self.assertNotIn('position', json.dumps(self.report([self.run_of('S', 0, 0, [1, 0])])))


if __name__ == '__main__':
    unittest.main()
