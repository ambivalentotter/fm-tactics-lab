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
    teams = [{'xg': 3 + value}, {'xg': 3}]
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
            # Opponents and venues average to the whole.
            for name in ('opponents', 'venues'):
                self.assertAlmostEqual(average([group[1] for group in table['groups'][name][tactic]]), row['net'], 3)
        self.assertNotIn('matchups', table['groups'])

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
        for tactics in (2, 3, 24):
            for rounds in (1, 3):
                chances = [compare._chance(tactics, rounds, look) for look in range(1, 40)]
                self.assertLessEqual(sum(chances) * (tactics - 1), .05)
                self.assertLessEqual(max(chances), .025)
        self.assertAlmostEqual(compare.critical(.025, 10), 2.228, 3)
        made = settings(6, 3, False, 12)
        _, table = play(made, lambda tactic, context: -.25 * tactic)
        leader, net = table['leader'], [row['figures'][1] for row in table['tactics']]
        self.assertTrue(0 < len(table['behind']) < 5)
        for tactic in range(6):
            if tactic == leader:
                self.assertIsNone(table['critical'][tactic])
                continue
            variance, freedom = table['pairs'][max(tactic, leader)][min(tactic, leader)]
            self.assertGreater(table['critical'][tactic], compare.critical(.025, freedom) - .001)
            self.assertEqual(net[leader] - net[tactic] > table['critical'][tactic] * variance ** .5, tactic in table['behind'])

    def test_clearly_weaker_tactics_leave_early_and_the_total_stays(self):
        made = settings(5, 3, False, 16, True)
        strength = lambda tactic, context: -2. * (tactic > 2)
        runs, table = play(made, strength)
        self.assertEqual(table['dropped'][3:], [1, 1])
        self.assertEqual(table['dropped'][:3], [None] * 3)
        self.assertEqual(table['behind'], [3, 4])
        self.assertEqual([row['each'] for row in table['tactics']], [24, 24, 24, 4, 4])
        self.assertLessEqual(made['plan']['total'] - len(runs), 3 * 6)
        # The same matches in any order, and after a stop at any time, decide the same.
        for stop in (30, 120, 300):
            _, again = play(made, strength, play(made, strength, stop=stop)[0])
            self.assertEqual(json.dumps(again), json.dumps(table))
        # Matches added afterwards leave the plan as it was.
        more = copy.deepcopy(made)
        added = compare.add(more, table, [0, 4], 12)
        self.assertEqual(added, 2 * 6 * 2)
        self.assertEqual([row['each'] for row in play(more, strength, runs)[1]['tactics']], [26, 24, 24, 4, 6])
        # One tactic left: nothing more to decide.
        _, table = play(made, lambda tactic, context: -3. * (tactic > 0))
        self.assertEqual((table['stage'], table['matches']), ('done', 5 * 6 * 4))

    def test_early_leaving_switched_on_during_play_uses_the_looks_and_limits_of_the_plan(self):
        strength = lambda tactic, context: -2. * (tactic > 2)
        whole = settings(5, 3, False, 16, True)
        runs, table = play(whole, strength)
        each, total = [row['each'] for row in table['tactics']], whole['plan']['total']
        for share, judged, left in ((0, [1, 2], 1), (.1, [1, 2], 1), (.4, [1, 2], 1), (.8, [2], 2)):
            made = settings(5, 3, False, 16)
            first = compare.evaluate(made, [])['needs']
            runs = play(made, strength, stop=round(share * total))[0] if share else []
            design = compare.design_digest(made)
            compare.switch(made, runs, True)
            self.assertEqual((made['drop'], made['looks'], made['drop_changes'], made['compare']),
                             (True, judged, [dict(on=True, matches=len(runs))], compare.SWITCHED))
            self.assertEqual(compare.design_digest(made), design)
            before = list(runs)
            runs, last = play(made, strength, runs)
            self.assertEqual(runs[:len(before)], before)          # what was played counts
            self.assertEqual(len({run['seed'] for run in runs}), len(runs))
            self.assertEqual((last['dropped'], last['rounds'], last['behind']), ([None] * 3 + [left] * 2, 3, [3, 4]))
            played = [row['each'] for row in last['tactics']]
            least = max(16 // 4, int(16 * share))
            self.assertTrue(all(least <= number <= least + (share > .25) for number in played[3:]))
            # The others keep every match planned for them, and get what the two no longer play.
            self.assertGreater(min(played[:3]), 16)
            self.assertLessEqual({item for item in first if int(item[0][1:3]) < 3}, {(run['variant'], run['seed']) for run in runs})
            self.assertTrue(total - 3 * 6 <= len(runs) <= total)
            if share <= .1:
                self.assertEqual(played, each)
            # A stop at any time, and the matches in any order, decide the same.
            for stop in (len(before) + 7, total - 20):
                part = play(made, strength, before, stop=stop)[0]
                self.assertEqual(json.dumps(play(json.loads(json.dumps(made)), strength, part[::-1])[1]), json.dumps(last))
            # More matches afterwards, also for one that left.
            added = compare.add(made, last, [0, 4], 12)
            again, later = play(made, strength, runs)
            self.assertEqual(len(again) - len(runs), added)
            self.assertEqual([row['each'] for row in later['tactics']], [n + 2 * (tactic in (0, 4)) for tactic, n in enumerate(played)])

    def test_a_look_that_was_passed_is_judged_by_its_own_matches_only(self):
        """Switched on at 40%, the first look counts a quarter of the matches, whatever came after them."""
        made = settings(4, 3, False, 16)
        runs, _ = play(made, lambda *_: 0, stop=round(.4 * made['plan']['total']))
        plan, inverse = compare.layout(made), pow(made['seed_step'], -1, compare.SEEDS)
        for run in runs:
            number = (run['seed'] - made['seed_start']) * inverse % compare.SEEDS // plan.cells
            if compare.parse_label(made, run['variant'])[0] == 2 and number >= 4:
                run['statistics']['teams'] = [{'xg': 0}, {'xg': 9}][::-1 if made['contexts'][compare.parse_label(made, run['variant'])[1]]['side'] else 1]
        compare.switch(made, runs, True)
        self.assertEqual(compare.evaluate(made, runs)['dropped'], [None] * 4)

    def test_switched_off_again_those_that_left_stay_out_and_no_other_leaves(self):
        strength = lambda tactic, context: -2. * (tactic == 4) - .9 * (tactic == 3)
        made = settings(5, 3, False, 16, True)
        runs, table = play(made, strength, stop=200)
        self.assertEqual(table['dropped'], [None] * 4 + [1])
        self.assertEqual(play(made, strength, runs)[1]['dropped'], [None] * 3 + [2, 1])
        compare.switch(made, runs, False)
        self.assertEqual((made['drop'], made['looks']), (False, [1]))
        runs, last = play(made, strength, runs)
        self.assertEqual((last['dropped'], last['rounds']), ([None] * 4 + [1], 3))
        self.assertLessEqual(len(runs), made['plan']['total'])
        # Switched off before anything was judged, all of them play the whole plan.
        made = settings(5, 3, False, 16, True)
        compare.switch(made, [], False)
        self.assertEqual([row['each'] for row in play(made, strength)[1]['tactics']], [16] * 5)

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
                    test.play_one(task, result_, progress)

        for patcher in (patch.object(app, 'DesktopWarmRunner', Runner), patch.object(desktop_resume, 'validate_saved_run')):
            patcher.start()
            self.addCleanup(patcher.stop)

    def begin(self, **more):
        self.id = self.post('/api/run-tactical-screen', request(**more), 202)['id']
        return app.JOBS[self.id]

    def play_one(self, task, result_, progress):
        if 'prepare' in task:
            task['prepare'](task)
        self.assertTrue(task['config'].is_file())
        self.played.append((task['variant'], task['seed']))
        task['path'].write_text(f"log {task['seed']}", encoding='utf8')
        job = app.JOBS[self.id]
        made = result(job['tactical_screen'], task['variant'], task['seed'], lambda tactic, _: self.strength(tactic))
        result_({**match(task['seed'], 0), **made, 'log': task['path'].name})
        progress([])
        for stop in self.stops.pop(len(self.played), ()):
            path, on = (stop, None) if isinstance(stop, str) else stop
            self.post(path, {'id': self.id, 'on': on})

    def strength(self, tactic):
        return .3 * tactic

    def work(self):
        function, *args = self.submitted.pop(0)
        function(*args)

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

    def test_early_leaving_is_switched_while_it_waits_plays_and_is_paused(self):
        made, self.strength = entries(8), lambda tactic: -3. * (tactic == 0)
        ask = dict(tactics=made[:4], opponents=made[4:], matches=8 * 16)
        job = self.begin(**ask)
        total = job['total']
        self.assertEqual(total, 4 * 8 * 16)
        self.assertIsNone(app.compare_mode.drop_refusal(job))
        taken, test = [], self

        # The engines hold a few matches; those nobody holds yet are taken back once, in the middle of a run.
        def run(runner, tasks, result_, progress):
            tasks = list(tasks)

            def take_back():
                taken.append(len(test.played))
                del tasks[3:]
                return True
            runner.take_back = take_back
            while tasks and not runner.stop.is_set():
                test.play_one(tasks.pop(0), result_, progress)
        with patch.object(app.DesktopWarmRunner, 'run', run):
            self.stops = {200: [('/api/queue/drop', True)], 220: ['/api/pause']}
            self.work()
            job = app.JOBS[self.id]
            # 32 cells: the first look takes four matches of each, and was complete at 128.
            self.assertEqual((job['status'], taken, job['tactical_screen']['drop_changes']), ('paused', [201], [dict(on=True, matches=200)]))
            self.assertEqual((job['tactical_report']['round'], job['tactical_report']['dropped'][0]), (2, 1))
            self.start()
            self.post('/api/resume', {'id': self.id, 'workers': 1}, 202)
            self.work()
        job = app.JOBS[self.id]
        table = job['tactical_report']
        self.assertEqual((job['status'], len(self.played), len(set(self.played))), ('complete', job['completed'], job['completed']))
        self.assertTrue(total - 32 < job['completed'] <= total)
        self.assertGreater(table['tactics'][3]['each'], 16)
        self.post('/api/queue/drop', {'id': self.id, 'on': False}, 400)
        # Before the start and while it is paused it only changes the plan, which the saved record follows.
        job = self.begin(**ask)
        for on in (True, False, True):
            self.post('/api/queue/drop', {'id': self.id, 'on': on})
            self.assertEqual(json.loads((job['_dir']/'provenance.json').read_text(encoding='utf8'))['tactical_screen'], json.loads(json.dumps(job['tactical_screen'])))
            self.assertEqual(job['tactical_screen']['drop'], on)
        self.post('/api/queue/drop', {'id': self.id, 'on': 1}, 400)

    def test_where_early_leaving_cannot_be_switched_the_reason_is_given(self):
        made = entries(5)
        for more, words in ((dict(tactics=made[:2], opponents=made[3:], matches=64), '三套或更多'), (dict(tactics=made[:3], opponents=made[3:]), '场数太少')):
            self.begin(**more)
            self.assertIn(words, self.post('/api/queue/drop', {'id': self.id, 'on': True}, 400)['error'])
        job = self.begin(tactics=made[:3], opponents=made[3:], matches=4 * 16)
        job['completed'] = round(.9 * job['total']) + 1
        self.assertIn('即将结束', self.post('/api/queue/drop', {'id': self.id, 'on': True}, 400)['error'])
        job['completed'] = 0
        job['_runner'] = type('Older', (), {'feeds': False})()
        self.assertIn('不能更改', self.post('/api/queue/drop', {'id': self.id, 'on': True}, 400)['error'])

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
