"""Comparing several tactics: the plan, its figures, and a whole experiment with made-up matches."""
import copy
import hashlib
import json
import random
import sys
import threading
import time
import unittest
from unittest.mock import patch

from server_inputs import app, scenario
import desktop_compare as compare
import desktop_compare_mode as compare_mode
import desktop_resume
import desktop_tactical_analysis as tactical
import fm27_tactic_pool
from test_best_mode import made_up_tactics
from test_history import HistoryCase, match


def settings(tactics=3, opponents=3, shared=True, each=4, drop=False, qualities=('even',)):
    made = dict(compare=compare.VERSION, side=0, tactics=[{'name': str(n)} for n in range(tactics)], shared=shared, drop=drop,
                opponent_names=[str(n) for n in range(opponents)], seed_start=99, seed_step=2654435769,
                opponent_tactics=[n if shared and n < tactics else None for n in range(opponents)],
                contexts=[dict(entry=n, reverse=side, side=side, matchup=quality)
                          for n in range(opponents) for quality in qualities for side in (0, 1)])
    compare.size(made, each * len(made['contexts']))
    return made


def result(made, label, seed, strength):
    """One match; always the same for the same label and seed."""
    tactic, context = compare.parse_label(made, label)
    side = made['contexts'][context]['side']
    value = strength(tactic, context) + random.Random(f'{label}{seed}').gauss(0, 1.3)
    teams = [{'xg': 3 + value, 'shots': 12, 'shots_on_target': 4}, {'xg': 3, 'shots': 12, 'shots_on_target': 4}]
    score = [2, 1] if value > .5 else [0, 1] if value < -.5 else [1, 1]
    return dict(variant=label, seed=seed, verified=True, result={'score': score[::-1] if side else score},
                statistics={'teams': teams[::-1] if side else teams})


def play(made, strength, runs=(), stop=None):
    runs = list(runs)
    while True:
        table = compare.evaluate(made, runs)
        if not table['needs'] or stop and len(runs) >= stop:
            return runs, table
        needs = table['needs'][:stop - len(runs)] if stop else table['needs']
        runs += [result(made, label, seed, strength) for label, seed in needs]


def estimates(table):
    return [row.get('estimate') for row in table['tactics']]


class Plan(unittest.TestCase):
    def test_a_match_between_two_listed_tactics_is_played_once(self):
        plan = compare.layout(settings())
        # Three tactics, each at home to every one: nine cells instead of eighteen.
        self.assertEqual(len(plan.played), 9)
        for credits in plan.played.values():
            self.assertEqual(sorted(turned for _, _, turned in credits), [False, True])
        self.assertEqual({(tactic, context) for credits in plan.played.values() for tactic, context, _ in credits},
                         {(tactic, context) for tactic in range(3) for context in range(6)})
        # Only among equal teams, and only against opponents that are tested.
        plan = compare.layout(settings(opponents=4, qualities=('underdog', 'even')))
        self.assertEqual(len(plan.played), 3 * 16 - 9)
        self.assertEqual(len(compare.layout(settings(shared=False)).played), 18)

    def test_every_match_has_a_seed_of_its_own(self):
        made = settings(4, 4)
        runs, table = play(made, lambda *_: 0)
        self.assertEqual(len({run['seed'] for run in runs}), len(runs))
        self.assertEqual((len(runs), table['matches'], table['at_most']), (made['plan']['total'],) * 3)
        self.assertEqual([row['figures'][0] for row in table['tactics']], [4 * 8] * 4)

    def test_a_stop_leaves_every_cell_equally_filled_and_changes_nothing(self):
        made = settings()
        whole, table = play(made, lambda *_: 0)
        part, half = play(made, lambda *_: 0, stop=20)
        found = compare.split_runs(made, part)
        self.assertLessEqual(max(map(len, found.values())) - min(map(len, found.values())), 1)
        self.assertTrue(half['tactics'][0]['figures'])
        again, other = play(json.loads(json.dumps(made)), lambda *_: 0, part[::-1])
        self.assertEqual(sorted(run['seed'] for run in again), sorted(run['seed'] for run in whole))
        self.assertEqual(json.dumps(table), json.dumps(other))

    def test_figures_match_a_plain_calculation(self):
        made = settings(3, 4, each=5)
        strength = lambda tactic, context: .4 * tactic - .1 * context
        runs, table = play(made, strength)
        plan = compare.layout(made)
        seen = {}
        for run in runs:
            tactic, context = compare.parse_label(made, run['variant'])
            side = made['contexts'][context]['side']
            teams, score = run['statistics']['teams'], run['result']['score']
            own = teams[side]['xg'], teams[1 - side]['xg'], score[side], score[1 - side]
            for who, where, turned in plan.played[plan.cell[tactic, context]]:
                seen.setdefault((who, where), []).append((own[1], own[0], own[3], own[2]) if turned else own)
        average = lambda values: sum(values) / len(values)
        columns = compare.COLUMNS
        for tactic in range(3):
            row = dict(zip(columns, table['tactics'][tactic]['figures']))
            for name, pick in (('xg', 0), ('xga', 1), ('gf', 2), ('ga', 3)):
                self.assertAlmostEqual(row[name], average([average([m[pick] for m in seen[tactic, c]]) for c in range(8)]), 3)
            self.assertAlmostEqual(row['net'], row['xg'] - row['xga'], 3)
            self.assertAlmostEqual(row['points'], average([average([3 if m[2] > m[3] else m[2] == m[3] for m in seen[tactic, c]])
                                                           for c in range(8)]), 3)
            # Against itself a tactic's net xG is nothing, and certain.
            self.assertEqual(table['groups']['opponents'][tactic][tactic][1:3], [0, 0])
            # Opponents average to the whole.
            self.assertAlmostEqual(average([group[1] for group in table['groups']['opponents'][tactic]]), row['net'], 3)
        self.assertEqual(list(table['groups']), ['opponents'])

    def test_part_of_the_matches_by_team_quality(self):
        """Every figure of a part, worked out plainly from exactly its matches."""
        qualities = 'underdog', 'even', 'favourite'
        made = settings(3, 4, each=5, qualities=qualities)
        runs, table = play(made, lambda tactic, context: .4 * tactic - .03 * context)
        before, plan, seen = json.dumps(table), compare.layout(made), {}
        for run in runs:
            tactic, context = compare.parse_label(made, run['variant'])
            side = made['contexts'][context]['side']
            (own, other), score = [run['statistics']['teams'][at]['xg'] for at in (side, 1 - side)], run['result']['score']
            goals = score[side], score[1 - side]
            for who, where, turned in plan.played[plan.cell[tactic, context]]:
                seen.setdefault((who, where), []).append((other - own, *goals[::-1]) if turned else (own - other, *goals))
        average = lambda values: sum(values) / len(values)
        columns = compare.COLUMNS

        def check(row, tactic, contexts):
            row = dict(zip(columns, row))
            cells = [seen[tactic, context] for context in contexts]
            self.assertEqual(row['matches'], sum(map(len, cells)))
            self.assertAlmostEqual(row['net'], average([average([match[0] for match in cell]) for cell in cells]), 3)
            self.assertAlmostEqual(row['gf'], average([average([match[1] for match in cell]) for cell in cells]), 3)
            self.assertAlmostEqual(row['points'], average([average([3 if match[1] > match[2] else match[1] == match[2] for match in cell])
                                                           for cell in cells]), 3)

        for quality in (None, *qualities):
            part = compare.split(made, lambda: runs, table, quality)
            shown = [index for index, row in enumerate(made['contexts']) if quality in (None, row['matchup'])]
            for tactic in range(3):
                check(part['tactics'][tactic]['figures'], tactic, shown)
                for name, key in (('opponents', 'entry'), ('matchups', 'matchup')):
                    rows, values = part['groups'][name][tactic], list(dict.fromkeys(row[key] for row in made['contexts']))
                    self.assertEqual(len(rows), len(values))
                    for value, row in zip(values, rows):
                        inside = [index for index in shown if made['contexts'][index][key] == value]
                        check(row, tactic, inside) if inside else self.assertIsNone(row)
            # The leader is the one of all matches, whatever the part says.
            self.assertEqual((part['leader'], part['columns'], part['matches']), (table['leader'], table['columns'], table['matches']))
            self.assertFalse({'behind', 'dropped', 'needs'} & set(part))
            if quality is None:
                self.assertEqual({key: part[key] for key in ('pairs', 'groups')},
                                 {key: table[key] for key in ('pairs', 'groups')})
        self.assertEqual(json.dumps(table), before)
        # Among unequal teams no match counts for both tactics: the variances add up.
        part = compare.split(made, lambda: runs, table, 'underdog')
        self.assertAlmostEqual(part['pairs'][1][0][0], sum(part['tactics'][tactic]['figures'][2] for tactic in (0, 1)), 6)
        self.assertRaises(ValueError, compare.split, made, lambda: runs, table, 'strong')

    def test_a_part_has_estimated_points_only_from_enough_matches_of_its_own(self):
        qualities = 'underdog', 'favourite'
        made = settings(3, 4, each=13, qualities=qualities)    # 208 matches per tactic, 104 at each quality
        runs, table = play(made, lambda *_: 0)
        one, other = (compare.split(made, lambda: runs, table, quality) for quality in qualities)
        for part in (one, other):
            self.assertNotIn(None, estimates(part))
            self.assertEqual(estimates(part)[table['leader']], 0)
        self.assertNotEqual(estimates(one), estimates(other))
        made = settings(3, 4, each=12, qualities=qualities)
        runs, table = play(made, lambda *_: 0)
        self.assertNotIn(None, estimates(table))
        self.assertEqual(estimates(compare.split(made, lambda: runs, table, 'underdog')), [None] * 3)

    def test_a_part_of_a_table_judged_by_net_xg_is_judged_by_it_too(self):
        made = settings(3, 4, shared=False, each=25)
        runs, table = play(made, lambda *_: 0)
        for row in table['tactics']:
            del row['estimate']    # as finished before version 19
        part = compare.split(made, lambda: runs, table, None)
        self.assertEqual(estimates(part), [None] * 3)
        # The range of a difference is that of net xG: with separate matches the variances add up.
        self.assertAlmostEqual(part['pairs'][1][0][0], sum(part['tactics'][tactic]['figures'][2] for tactic in (0, 1)), 6)

    def test_a_match_without_shots_is_left_out_of_the_estimated_points(self):
        made = settings(3, 4, each=25)
        runs, table = play(made, lambda *_: 0)
        broken = copy.deepcopy(runs)
        for team in broken[0]['statistics']['teams']:
            del team['shots']
        found = compare.evaluate(made, broken)
        self.assertNotIn(None, estimates(found))
        self.assertNotEqual(estimates(found), estimates(table))
        self.assertEqual([row['figures'] for row in found['tactics']], [row['figures'] for row in table['tactics']])

    def test_a_part_uses_the_matches_of_the_table_it_belongs_to(self):
        """More matches may have ended since the table was made; after a restart they are read again."""
        qualities = 'underdog', 'favourite'
        made = settings(3, 4, qualities=qualities)
        runs, table = play(made, lambda *_: 0, stop=80)
        nothing = lambda: self.fail('the figures of the table are at hand')
        one, other = (compare.split(made, nothing, table, quality) for quality in qualities)
        for tactic in range(3):
            self.assertEqual(sum(part['tactics'][tactic]['figures'][0] for part in (one, other)), table['tactics'][tactic]['figures'][0])
        again = json.loads(json.dumps(made))
        self.assertEqual(compare.split(again, lambda: runs, table, 'underdog'), one)
        self.assertEqual(compare.split(again, nothing, table, 'favourite'), other)
        # Before every situation has a match there are figures only where a part is complete.
        runs, table = play(made, lambda *_: 0, stop=3)
        early = compare.split(made, lambda: runs, table, 'underdog')
        self.assertIsNone(early['leader'])
        self.assertNotIn('pairs', early)

    def test_shared_matches_count_in_the_range_of_a_difference(self):
        """The variance of a difference, against the spread of many repeated comparisons."""
        made = settings(2, 2, each=6)
        found, said = [], []
        for number in range(400):
            made['seed_start'] = number * 7919
            _, table = play(made, lambda *_: 0)
            found.append(table['tactics'][1]['figures'][1] - table['tactics'][0]['figures'][1])
            said.append(table['pairs'][1][0][0])
        spread = sum(value * value for value in found) / len(found)
        self.assertLess(abs(spread / (sum(said) / len(said)) - 1), .2)
        # Without the shared part it would be half as large, and the range far too narrow.
        alone = sum(row['figures'][2] for row in table['tactics'])
        self.assertGreater(table['pairs'][1][0][0] / alone, 1.4)

    def test_the_ranges_to_the_leader_agree_with_the_verdict(self):
        """However often more matches are asked for, all looks together miss the best tactic in 5% at most."""
        for rounds in (1, 3):
            self.assertLessEqual(sum(compare._sure(rounds, look) for look in range(1, 40)), .05)
        made = settings(6, 3, False, 12)
        _, table = play(made, lambda tactic, context: -.25 * tactic)
        leader, net = table['leader'], [row['figures'][1] for row in table['tactics']]
        self.assertTrue(0 < len(table['behind']) < 5)
        for tactic in range(6):
            if tactic == leader:
                self.assertIsNone(table['critical'][tactic])
                continue
            variance, freedom = table['pairs'][max(tactic, leader)][min(tactic, leader)]
            self.assertGreater(table['critical'][tactic], compare.points.critical(.025, freedom) - .001)
            self.assertEqual(net[leader] - net[tactic] > table['critical'][tactic] * variance ** .5, tactic in table['behind'])

    def test_clearly_weaker_tactics_leave_early_and_the_total_stays(self):
        made = settings(5, 3, False, 80, True)
        strength = lambda tactic, context: -2. * (tactic > 2)
        runs, table = play(made, strength)
        self.assertEqual(table['dropped'][3:], [1, 1])
        self.assertEqual(table['dropped'][:3], [None] * 3)
        self.assertEqual(table['behind'], [3, 4])
        self.assertEqual([row['each'] for row in table['tactics']], [120, 120, 120, 20, 20])
        self.assertLessEqual(made['plan']['total'] - len(runs), 3 * 6)
        # The same matches in any order, and after a stop at any time, decide the same.
        for stop in (30, 700, 1300):
            _, again = play(made, strength, play(made, strength, stop=stop)[0])
            self.assertEqual(json.dumps(again), json.dumps(table))
        # One tactic left: nothing more to decide.
        _, table = play(made, lambda tactic, context: -3. * (tactic > 0))
        self.assertEqual((table['stage'], table['matches']), ('done', 5 * 6 * 20))

    def test_the_range_of_a_tactic_that_left_early_agrees_with_it_being_behind(self):
        # All others leave after the first round, some of them only just: nothing is played after that.
        _, table = play(settings(8, 3, False, 80, True), lambda tactic, context: -.75 * (tactic > 0))
        self.assertEqual(table['dropped'], [None] + [1] * 7)
        ahead = [-estimates(table)[tactic] / table['pairs'][tactic][0][0] ** .5 for tactic in range(1, 8)]
        self.assertLess(min(ahead), max(table['critical'][1:]))
        for one, critical in zip(ahead, table['critical'][1:]):
            self.assertGreater(one, critical)

    def test_dropping_waits_for_100_matches_per_tactic(self):
        # Six contexts: 17 matches in each are the first with 100 per tactic.
        for each, looks in ((80, [20, 40]), (40, [17, 20]), (34, [17]), (33, [])):
            made = settings(5, 3, False, each, True)
            self.assertEqual((made['plan']['looks'], made['plan']['rounds']), (looks, len(looks) + 1))
            self.assertEqual(compare.size(made, each * 6)['can_drop'], bool(looks))
        self.assertEqual(compare.size(made, 1)['drop_least'], 204)
        # Asked for 100 matches, a tactic gets at least as many.
        self.assertEqual(compare.size(settings(3, 16, False), 100)['matches'], 128)
        # A plan of an older version, which does not name its looks, is played to its end and takes no more matches.
        del made['plan']['looks']
        made['plan'].update(each=8, rounds=3, total=5 * 48)
        _, table = play(made, lambda *_: 0)
        self.assertEqual((table['stage'], estimates(table)), ('done', [None] * 5))
        self.assertRaises(ValueError, compare.add, made, table, [0], 12)

    def test_a_plan_of_version_17_keeps_what_was_dropped_and_ends_by_its_own_rules(self):
        made = settings(6, 2, False, 40, True)
        made['plan'] = dict(each=40, rounds=3, total=960)    # as version 17 saved it
        strength = lambda tactic, context: -.3 * tactic
        # What version 17 decides from the same matches, after each of its rounds.
        ends = {240: (2, [None, None, None, None, 1, 1]), 400: (3, [None, None, None, 2, 1, 1]), 952: (3, [None, None, None, 2, 1, 1])}
        for pause, (number, dropped) in ends.items():
            runs, table = play(made, strength, stop=pause)
            self.assertEqual((len(runs), table['round'], table['dropped']), (pause, number, dropped))
        # Paused in the middle of a round, it goes on with the same matches and ends within its plan.
        for pause in (100, 300, 700):
            runs, table = play(made, strength, play(made, strength, stop=pause)[0])
            self.assertEqual((table['stage'], len(runs), table['dropped']), ('done', *(952, ends[952][1])))
            self.assertEqual((table['leader'], table['behind'], estimates(table)), (0, [2, 3, 4, 5], [None] * 6))
            self.assertEqual(table['critical'], [None, 2.7979, 2.7978, 2.8342, 2.9337, 2.925])

    def test_long_shots_count_for_what_they_are_worth(self):
        """Also in a match that counts for both of its tactics, and only in a comparison planned with it."""
        lean = compare.points.now().figures['leans']['27']['1799907952']
        for shared in (False, True):
            made, level = settings(3, 3, shared, 20), lambda tactic, context: .1 * tactic
            made['tactics'][1]['tactic'] = {'instructions': {'27': 1799907952}}
            runs, _ = play(made, level)
            values = {}
            for version in ('before', 'now'):
                one = dict(made, **({'figures': compare.points.saved()} if version == 'now' else {}))
                values[version] = compare.Cells(one, compare.split_runs(one, runs)).judged(range(3), range(len(made['contexts'])))[0]
            weight = compare.points.now().weights(2 / (20 * 6))[-1]
            for tactic in range(3):
                self.assertAlmostEqual(values['now'][tactic] - values['before'][tactic], lean * weight * (tactic == 1), 6)

    def test_estimated_points_judge_from_100_matches_on(self):
        for shared in (False, True):
            made = settings(4, 4, shared, 13)
            runs, table = play(made, lambda tactic, context: .2 * tactic)
            leader, plan, found = table['leader'], compare.layout(made), {}
            self.assertEqual(estimates(table)[leader], 0)
            self.assertEqual(max(estimates(table)), 0)
            # The same gap as desktop_points gives for the two tactics alone.
            for run in runs:
                cell, side = compare.parse_label(made, run['variant']), run['statistics']['teams']
                away = made['contexts'][cell[1]]['side']
                row = compare._result(run, away)
                for tactic, context, turned in plan.played[cell[0] * plan.contexts + cell[1]]:
                    found.setdefault(tactic, {}).setdefault((context, 0, 'even'), []).append(compare._measures(compare.points.now(), row, turned))
            ready = [{key: compare.points.now().summary(rows) for key, rows in found[tactic].items()} for tactic in range(4)]
            for tactic in range(4):
                if tactic == leader:
                    continue
                gap, low, high = compare.points.now().of_pair(ready[leader], ready[tactic])
                self.assertAlmostEqual(estimates(table)[tactic], gap, 3)
                variance, freedom = table['pairs'][max(tactic, leader)][min(tactic, leader)]
                if not shared:
                    self.assertAlmostEqual(compare.points.critical(.025, freedom) * variance ** .5, (high - low) / 2, 3)
                self.assertEqual(-estimates(table)[tactic] > table['critical'][tactic] * variance ** .5, tactic in table['behind'])
        # Too few matches, or matches without shots: net xG judges.
        self.assertEqual(estimates(play(settings(4, 4, False, 12), lambda *_: 0)[1]), [None] * 4)
        for run in runs:
            run['statistics'] = {'teams': [{'xg': team['xg']} for team in run['statistics']['teams']]}
        self.assertEqual(estimates(compare.evaluate(made, runs)), [None] * 4)

    def test_home_matches_alone_are_judged_by_points_too(self):
        made = settings(3, 2, False, 1)
        made = {**made, 'contexts': [row for row in made['contexts'] if not row['reverse']]}
        compare.size(made, 120)
        _, table = play(made, lambda tactic, context: .8 * tactic)
        self.assertEqual((table['leader'], table['tactics'][0]['figures'][0]), (2, 120))
        self.assertIn(0, table['behind'])
        self.assertLess(estimates(table)[0], 0)

    def test_equal_tactics_are_seldom_called_behind(self):
        draw, false = random.Random(4), 0
        for _ in range(400):
            values = {tactic: draw.gauss(0, 1) for tactic in range(10)}
            false += bool(compare._behind((values, lambda a, b: (2., 1e6), True), list(range(10)), .05)[1])
        self.assertLessEqual(false, 32)
        # The clearest difference is held to the strictest limit, the next to one for a tactic less.
        values, spread = {0: 0., 1: -2.6, 2: -9.}, lambda a, b: (1., 1e6)
        _, behind, chances = compare._behind((values, spread, True), [0, 1, 2], .05)
        self.assertEqual((behind, chances), ({1, 2}, {2: .05 / 6, 1: .025}))

    def test_more_matches_for_some_tactics(self):
        made = settings()
        runs, table = play(made, lambda *_: 0)
        before = json.dumps(made['plan'])
        for wrong in ([], [0, 0], [3], ['0'], None):
            self.assertRaises(ValueError, compare.add, made, table, wrong, 12)
        extra = compare.add(made, table, [0, 2], 12)
        self.assertEqual((json.dumps(made['plan']), made['more']), (before, [dict(tactics=[0, 2], each=2)]))
        later = compare.evaluate(made, runs)
        self.assertEqual((len(later['needs']), later['at_most'], later['round'], later['rounds']), (extra, len(runs) + extra, 2, 2))
        # Two tactics at home to three and away to each other and the third: eight cells of two matches.
        self.assertEqual(extra, 16)
        _, last = play(made, lambda *_: 0, runs)
        self.assertEqual([row['each'] for row in last['tactics']], [6, 4, 6])
        self.assertRaises(ValueError, compare.add, made, later, [0], 12)

    def test_several_threads_can_ask_for_plans_at_once(self):
        made, problems = [settings(tactics=n) for n in range(2, 12)], []
        bases = [[str(n)] for n in range(12)]

        class Planned:
            def __init__(self, *args): pass
            def build(self, *args): return {}

        class App:
            encode_scenario = staticmethod(lambda scenario: b'')

        def work(first):
            try:
                for number in range(4000):
                    asked = made[(number + first) % 10]
                    if len(asked['tactics']) != compare.layout(asked).tactics:
                        raise AssertionError('the plan of other settings')
                    if not number % 8 and not compare_mode.shared(App, {**made[1], 'home_away': True, 'contexts': contexts}, bases[(number // 8 + first) % 12]):
                        raise AssertionError('not shared')
            except Exception as error:
                problems.append(repr(error))
        contexts = [{**row, 'base': row['entry']} for row in made[1]['contexts']]
        interval = sys.getswitchinterval()
        self.addCleanup(sys.setswitchinterval, interval)
        sys.setswitchinterval(1e-6)
        with patch.object(tactical, 'PlannedScenarios', Planned):
            threads = [threading.Thread(target=work, args=(n * 3,)) for n in range(4)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(problems, [])

    def test_a_foreign_match_is_refused(self):
        made = settings()
        runs, _ = play(made, lambda *_: 0, stop=5)
        for change in (dict(seed=runs[0]['seed'] + 1), dict(variant='M01-001'), dict(variant='M09-000'), dict(variant='T0-1')):
            self.assertRaises(ValueError, compare.split_runs, made, [{**runs[0], **change}])


def entries(count, first=0):
    sample = {key: app.DEFAULT['teams'][0][key] for key in ('native_extra_team_bits',)}
    return [{'name': f'Tactic {number}', 'weight': 1, 'tactic': {'tactic_name': name, **sample, **made}}
            for number, (name, made) in list(enumerate(made_up_tactics(first + count).items()))[first:]]


def request(tactics, opponents, **more):
    data = scenario()
    data['away_tactic_pool'] = {'profile': fm27_tactic_pool.PROFILE, 'enabled': True, 'entries': opponents}
    return {'plan': 'compare', 'scenario': data, 'tactics': tactics, 'opponents': 'pool', 'players': 'automatic',
            'matchups': ['even'], 'home_away': True, 'matches': 24, 'workers': 1, 'seed_mode': 'fixed', 'first_seed': 3, **more}


class Experiment(HistoryCase):
    def setUp(self):
        super().setUp()
        self.stops, self.played, self.prepared = {}, [], []
        test = self

        class Runner:
            counted_sessions = True

            def __init__(self, *args, **kwargs):
                self.stop = threading.Event()

            def cancel(self):
                self.stop.set()

            def run(self, tasks, result_, progress):
                for task in tasks:
                    if self.stop.is_set():
                        return
                    if 'prepare' in task:
                        task['prepare'](task)
                    test.assertTrue(task['config'].is_file())
                    test.played.append((task['variant'], task['seed']))
                    task['path'].write_text(f"log {task['seed']}", encoding='utf8')
                    job = app.JOBS[test.id]
                    made = result(job['tactical_screen'], task['variant'], task['seed'], lambda tactic, _: .3 * tactic)
                    result_({**match(task['seed'], 0), **made, 'log': task['path'].name})
                    progress([])
                    for path in test.stops.pop(len(test.played), ()):
                        test.post(path, {'id': test.id})

        for patcher in (patch.object(app, 'DesktopWarmRunner', Runner), patch.object(desktop_resume, 'validate_saved_run')):
            patcher.start()
            self.addCleanup(patcher.stop)

    def begin(self, **more):
        self.id = self.post('/api/run-tactical-screen', request(**more), 202)['id']
        return app.JOBS[self.id]

    def work(self):
        function, *args = self.submitted.pop(0)
        function(*args)

    def test_a_comparison_with_the_teams_of_the_board_says_how_strong_they_are(self):
        made, board = entries(5), request([], [])['scenario']
        for side, level in enumerate((75, 54)):
            for player in board['teams'][side]['players']:
                player['attributes'] = [20] * 15 + [level] * 54
        board['away_tactic_pool'] = {'profile': fm27_tactic_pool.PROFILE, 'enabled': True, 'entries': made[3:]}
        for more, expected in (({'players': 'edited', 'matchups': []}, {'own': [75], 'other': 54, 'standard': False}), ({}, None)):
            job = self.begin(tactics=made[:3], opponents=made[3:], scenario=board, **more)
            self.assertEqual(self.get('/api/jobs/' + job['id']).get('board_teams'), expected)
            self.work()
            self.assertEqual(self.get('/api/jobs/' + job['id']).get('board_teams'), expected)

    def test_the_form_learns_the_size(self):
        made = entries(4)
        estimate = lambda **more: self.post('/api/tactical-screen/estimate', request(**more))
        both = estimate(tactics=made[:3], opponents=made[:3])
        self.assertTrue(both['shared'])
        self.assertEqual((both['total'], both['matches'], both['contexts']), (36, 24, 6))
        apart = estimate(tactics=made[:2], opponents=made[2:])
        self.assertEqual((apart['shared'], apart['total'], apart['each']), (False, 2 * 24, 6))
        # Players as edited differ between the two sides, so nothing can be shared.
        self.assertFalse(estimate(tactics=made[:3], opponents=made[:3], players='edited')['shared'])
        self.assertFalse(estimate(tactics=made[:3], opponents=made[:3], home_away=False)['shared'])
        self.assertIn('提前淘汰', estimate(tactics=made[:2], opponents=made[2:], drop=True)['problem'])
        for more, words in ((dict(tactics=made[:1], opponents=made), '2–48'), (dict(tactics=[made[0]] * 2, opponents=made), '战术相同'),
                            (dict(tactics=made[:2], opponents=[]), '对手'), (dict(tactics=made[:2], opponents=made, matches=0), '场数')):
            self.assertIn(words, self.post('/api/tactical-screen/estimate', request(**more), 400)['error'])

    def test_shared_matches_are_the_same_input_from_both_sides(self):
        made = entries(3)
        _, details, *_ = app.prepare_tactical_screen(request(made, made), app.validate_scenario(request(made, made)['scenario']))
        planned, plan = details.pop('_planned'), compare.layout(details)
        turned = [(credits[0][:2], credits[1][:2]) for credits in plan.played.values()]
        self.assertEqual(len(turned), 9)
        for home, away in turned:
            self.assertEqual(app.encode_scenario(planned.build(*home)), app.encode_scenario(planned.build(*away)))

    def test_importance_and_execution_count_as_in_an_ordinary_run(self):
        made, sent = entries(2), [{'understanding': 100, 'buy_in': 70, 'opposition': 70}, {'understanding': 30, 'buy_in': 60, 'opposition': 50}]

        def plan(**more):
            data = request(made, made)
            data['scenario'].update(more)
            _, details, *_ = app.prepare_tactical_screen(data, app.validate_scenario(data['scenario']))
            return details.pop('_planned'), details

        planned, details = plan(match_importance=8, experimental_execution=sent)
        home, away = (planned.build(0, next(n for n, row in enumerate(details['contexts']) if row['reverse'] == turned)) for turned in (False, True))
        self.assertEqual([home['match_importance'], away['match_importance']], [8, 8])
        # The values stay with their team at both venues; unequal ones cannot be counted for both tactics.
        self.assertEqual([home['experimental_execution'], away['experimental_execution']], [sent, sent[::-1]])
        self.assertFalse(details['shared'])
        self.assertTrue(plan(match_importance=8, experimental_execution=sent[:1] * 2)[1]['shared'])

    def test_a_comparison_from_start_to_more_matches_with_stops_and_restarts(self):
        made = entries(4)
        job = self.begin(tactics=made[:3], opponents=made[1:])
        total = job['total']
        self.stops = {5: ['/api/pause'], 30: ['/api/pause']}
        self.work()
        self.assertEqual((job['status'], job['completed']), ('paused', 5))
        self.start()
        job = app.JOBS[self.id]
        self.post('/api/resume', {'id': self.id, 'workers': 1}, 202)
        self.work()
        self.assertEqual((job['status'], job['completed']), ('paused', 30))
        self.assertTrue(self.get(f'/api/jobs/{self.id}')['tactical_report']['tactics'][0]['figures'])
        self.start()
        job = app.JOBS[self.id]
        self.post('/api/resume', {'id': self.id, 'workers': 1}, 202)
        self.work()
        self.assertEqual((job['status'], job['completed'], job['total'], len(set(self.played))), ('complete', total, total, total))
        table = self.get(f'/api/jobs/{self.id}')['tactical_report']
        self.assertEqual((table['stage'], table['matches']), ('done', total))
        self.assertIn('已经完成', self.post('/api/resume', {'id': self.id, 'workers': 1}, 400)['error'])
        # Opened again after a restart, the saved table is shown as it is.
        self.start()
        with patch.object(compare, 'evaluate', side_effect=AssertionError('the saved table is complete')):
            self.assertEqual(self.get(f'/api/jobs/{self.id}')['tactical_report'], table)
        job = app.JOBS[self.id]
        # The matches at one team quality, here all of them; the experiment itself stays as it is.
        part = self.get(f'/api/jobs/{self.id}/split?quality=even')
        self.assertEqual(part, compare.split(job['tactical_screen'], lambda: app.held_runs(job), table, 'even'))
        self.assertEqual([row['figures'][0] for row in part['tactics']], [row['figures'][0] for row in table['tactics']])
        self.assertEqual(job['tactical_report'], table)
        for path, status in ((f'/api/jobs/{self.id}/split?quality=favourite', 400), ('/api/jobs/none/split?quality=even', 404)):
            self.assertEqual(app.TacticsApi(path).get()[1], status, path)
        ask = {'id': self.id, 'kind': 'compare', 'tactics': [0, 2], 'matches': 12, 'workers': 1}
        digest = job['tactical_screen']['design_sha256']
        more = self.post('/api/jobs/best-more', {**ask, 'estimate': True})['total']
        self.assertNotIn('more', job['tactical_screen'])
        self.assertIn('请选择', self.post('/api/jobs/best-more', {**ask, 'tactics': []}, 400)['error'])
        self.assertEqual(job['status'], 'complete')
        self.post('/api/jobs/best-more', ask, 202)
        self.stops = {total + 2: ['/api/pause']}
        self.work()
        self.start()
        self.post('/api/resume', {'id': self.id, 'workers': 1}, 202)
        self.work()
        job = app.JOBS[self.id]
        self.assertEqual((job['status'], job['completed'], len(set(self.played))), ('complete', total + more, total + more))
        self.assertEqual(job['tactical_screen']['design_sha256'], digest)
        self.assertEqual([row['each'] for row in job['tactical_report']['tactics']], [6, 4, 6])

    def test_a_cancelled_comparison_keeps_its_figures(self):
        made = entries(4)
        job = self.begin(tactics=made[:2], opponents=made[2:])
        self.stops = {20: ['/api/cancel']}
        self.work()
        self.start()
        table = self.get(f'/api/jobs/{self.id}')['tactical_report']
        self.assertEqual((app.JOBS[self.id]['status'], table['matches'], table['stage']), ('cancelled', 20, 'play'))
        self.assertTrue(all(row['figures'] for row in table['tactics']))


if __name__ == '__main__':
    unittest.main()
