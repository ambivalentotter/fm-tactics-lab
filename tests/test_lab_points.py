"""The labs judge by estimated points; experiments made before that keep the xG difference."""
import math
import random
import unittest
import unittest.mock

import source_path
import desktop_attribute_analysis as attributes
import desktop_points as points
import desktop_sampling_plan as plan
import desktop_tactical_analysis as tactical


def poisson(rng, mean):
    limit, count, product = math.exp(-mean), 0, rng.random()
    while product > limit:
        count, product = count + 1, product * rng.random()
    return count


def match(rng, label, seed, gain=0., side=0):
    """An invented match with the goals, shots and xG of two even teams; ``gain``: extra xG of the tested side."""
    teams, score = [], []
    for number in (0, 1):
        shots = 4 + poisson(rng, 9)
        xg = sum(rng.uniform(.02, .2) for _ in range(shots)) * (1 + gain * (number == side))
        score.append(poisson(rng, xg))
        teams.append(dict(xg=xg, shots=shots, shots_on_target=max(score[-1], shots // 3)))
    return dict(variant=label, seed=seed, verified=True, result={'score': score}, statistics={'teams': teams})


def settings(sizes, target=.11, contexts=2, measure='points', sd=plan.SD, **more):
    value = dict(options=[{'factor': f} for f, n in enumerate(sizes) for _ in range(n)], direction='improve',
                 interactions='flag', contexts=[{'side': i % 2} for i in range(contexts)], target=target, sd=sd,
                 design_key='points', seed_start=5, seed_step=2654435769, forbidden=[], confidence=.95,
                 automatic=plan.VERSION, **({'measure': measure, 'figures': points.saved()} if measure else {}))
    value.update(more)
    plan.make_plan(value)
    return value


def play(value, rng, gain=lambda active: 0.):
    runs = []
    while True:
        table = tactical.automatic_table(runs, value)
        if not table['needs']:
            return table, runs
        for label, seed in table['needs']:
            active, context = plan.parse_label(value, label)
            runs.append(match(rng, label, seed, gain(active), value['contexts'][context]['side']))


class Measure(unittest.TestCase):
    def test_a_match_counts_by_all_figures_from_the_tested_side(self):
        run = match(random.Random(1), 'x', 1)
        (a, b), score = run['statistics']['teams'], run['result']['score']
        wanted = points.now().measures(score[1], score[0], b['xg'], a['xg'], b['shots'], a['shots'],
                                 b['shots_on_target'], a['shots_on_target'])
        new, calm, old = {'target': .11, 'figures': points.saved()}, {'target': .11, 'measure': 'points'}, {'target': .2}
        self.assertEqual(plan.outcome(new, run, 1), wanted)
        # Points won count in full between unequal teams, the two scores for less.
        for factor, got, full in zip((1, .75, .75), plan.outcome(new, run, 1, 'underdog'), wanted):
            self.assertAlmostEqual(got, factor * full)
        self.assertAlmostEqual(plan.outcome(calm, run, 1, 'underdog'), .75 * wanted[2])
        self.assertAlmostEqual(plan.outcome(old, run, 1, 'underdog'), b['xg'] - a['xg'])

    def test_the_usual_spread_is_that_of_the_calm_score(self):
        self.assertAlmostEqual(plan.SD, points.now().spread, delta=.01)

    def test_a_plan_counts_with_the_error_of_the_estimate(self):
        for sizes in ([1], [3], [2] * 6):
            more = [settings(sizes, gap)['plan']['typical'] / settings(sizes, gap, figures=None)['plan']['typical'] for gap in (.05, .11, .32)]
            self.assertEqual(more, sorted(more, reverse=True))     # it counts most where the gap is small
            self.assertGreater(more[0], 2)
            self.assertLess(more[-1], 1.6)


class Automatic(unittest.TestCase):
    def test_a_better_option_is_found_and_keeps_its_xg_beside_it(self):
        table, _ = play(settings([1, 1], .32), random.Random(3), lambda active: .9 * (0 in active))
        found, other = (row['retest'] for row in table['options'])
        self.assertEqual(found['state'], 'real')
        self.assertLess(found['low'], found['delta'])
        self.assertGreater(found['xg'], .3)
        self.assertNotEqual(other['state'], 'real')

    def test_an_experiment_of_version_7_still_opens_on_xg(self):
        value = settings([1, 1], .6, measure=None, sd=plan.SD_XG)
        value['automatic'] = 7
        table, runs = play(value, random.Random(4))
        _, cells = plan.split_runs(value, runs)
        teams = next(run for run in runs if run['variant'] == 'Cx000')['statistics']['teams']
        self.assertIn(teams[0]['xg'] - teams[1]['xg'], cells[()].values())
        self.assertEqual(table['stage'], 'done')

    def test_false_verdicts_keep_their_limit_without_any_effect(self):
        rng, false = random.Random(8), 0
        for key in range(120):
            table, _ = play(settings([2, 1], .32) | {'design_key': str(key)}, rng)
            false += any(row['retest']['state'] == 'real' for row in table['options'])
        self.assertLessEqual(false, 13)   # 6 expected at the limit of 5%; more than 13 once in 400 times


class Manual(unittest.TestCase):
    def rows(self, measure):
        entries = lambda n: [{'baseline': 'B', 'variant': f'V{n}', 'side': 0}]
        value = dict(exploration_seeds=list(range(8)), validation_seeds=[], **measure,
                     cases=[dict(phase=0, slot=1, group='g', entries=entries(n)) for n in range(3)])
        rng, runs = random.Random(2), []
        for label, shots in (('B', 10), ('V0', 10), ('V1', 16), ('V2', 13)):
            for seed in range(8):
                run = match(rng, label, seed)
                run['result']['score'] = [int(label == 'V0'), 0]     # the weakest option won by luck
                run['statistics']['teams'] = [dict(xg=.1 * shots + rng.uniform(0, .05), shots=shots, shots_on_target=shots // 3),
                                              dict(xg=1., shots=10, shots_on_target=3)]
                runs.append(run)
        return tactical.report(runs, value)

    def test_the_retest_takes_the_options_with_the_most_estimated_points(self):
        rows = self.rows({'measure': 'points'})
        sample = rows[1]['exploration']
        self.assertGreater(sample['estimated_delta'], 0)
        self.assertIsNotNone(sample['xg_delta'])
        self.assertIn('estimated_q', sample)
        self.assertNotIn('xg_p', sample)
        best = sorted(range(3), key=lambda i: -rows[i]['exploration']['estimated_delta'])[:2]
        self.assertEqual(tactical.shortlist(rows), set(best))

    def test_a_match_with_another_seed_takes_its_whole_seed_out(self):
        rng = random.Random(3)
        runs = [match(rng, label, seed) for label in ('B', 'V0') for seed in range(8)]
        value = dict(measure='points', exploration_seeds=list(range(8)), validation_seeds=[],
                     cases=[dict(phase=0, slot=1, group='g', entries=[{'baseline': 'B', 'variant': 'V0', 'side': 0}])])
        without = tactical.report([run for run in runs if run['seed'] != 3], value)
        runs[3]['played_seed'] = 77
        self.assertEqual(tactical.report(runs, value), without)
        runs[11]['played_seed'] = 77   # the same replacement on both sides is a pair again
        self.assertEqual(tactical.report(runs, value)[0]['exploration']['seeds'], 8)

    def test_an_older_experiment_chooses_as_before(self):
        rows = self.rows({})
        self.assertNotIn('estimated_delta', rows[1]['exploration'])
        self.assertIn('xg_q', rows[1]['exploration'])
        self.assertEqual(tactical.shortlist(rows), {0, 1})


class Attributes(unittest.TestCase):
    def test_gains_are_in_estimated_points_with_the_xg_difference_beside_them(self):
        case = dict(slot=0, attribute=1, before=50, after=65, baseline='B', variant='V', opponent_name='x', matchup='underdog')
        value = dict(side=0, cases=[case], tested_slots=[0], exploration_seeds=[1, 2], validation_seeds=[3, 4],
                     measure='points', figures=points.saved(), candidate_threshold=.01, strong_threshold=.03, selection_policy='dual_v1')
        rng = random.Random(5)
        runs = [match(rng, label, seed, gain) for label, gain in (('B', 0), ('V', 2.)) for seed in range(1, 5)]
        row, = attributes.research_report(runs, value)
        by = {(run['variant'], run['seed']): run for run in runs}
        # Two matches are far too few for anything but the last of the figures.
        wanted = sum(plan.outcome(value, by['V', s], 0, 'underdog')[-1] - plan.outcome(value, by['B', s], 0, 'underdog')[-1] for s in (3, 4)) / 2
        self.assertAlmostEqual(row['xg_difference_per_three'], wanted)
        self.assertNotAlmostEqual(row['metrics']['xg_difference']['delta'], wanted)
        old, = attributes.research_report(runs, {k: v for k, v in value.items() if k not in ('measure', 'figures')})
        self.assertAlmostEqual(old['xg_difference_per_three'], row['metrics']['xg_difference']['delta'])

    def test_a_match_with_another_seed_is_left_out_with_its_partner(self):
        case = dict(slot=0, attribute=1, before=50, after=65, baseline='B', variant='V', opponent_name='x')
        value = dict(side=0, cases=[case], tested_slots=[0], exploration_seeds=[1, 2], validation_seeds=[3, 4, 5],
                     measure='points', figures=points.saved(), selection_policy='dual_v1')
        rng = random.Random(7)
        runs = [match(rng, label, seed) for label in 'BV' for seed in range(1, 6)]
        without = attributes.research_report([run for run in runs if run['seed'] != 4], value)
        next(run for run in runs if run['variant'] == 'V' and run['seed'] == 4)['played_seed'] = 77
        self.assertEqual(attributes.research_report(runs, value), without)

    def test_many_matches_do_not_remove_the_error_of_the_estimate(self):
        case = dict(slot=0, attribute=1, before=50, after=65, baseline='B', variant='V', opponent_name='x')
        value = dict(side=0, cases=[case], tested_slots=[0], exploration_seeds=[1], validation_seeds=list(range(2, 402)),
                     measure='points', figures=points.saved(), selection_policy='dual_v1')
        rng = random.Random(6)
        runs = [match(rng, label, seed) for label in 'BV' for seed in range(1, 402)]
        found, = attributes.research_report(runs, value)
        alone, = attributes.research_report(runs, {**value, 'figures': None})
        self.assertGreater(found['standard_error'], 1.1 * alone['standard_error'])
        self.assertLess(found['freedom'], 399)
        self.assertEqual(alone['freedom'], 399)


def goal_difference(figures):
    return lambda goals, conceded, *_: (float(goals - conceded), max(-2., min(2., goals - conceded))), (False, False)


class AnotherMeasure(unittest.TestCase):
    """The one place to change: plans, verdicts, ranges and the page follow FIGURES."""
    figures = dict(points.FIGURES, version=99, formula='goal difference', misfit=(0., .01), worth_error=(0., 0.),
                   luck=((2.9, 2.2), (2.2, 2.)), least=40)

    def setUp(self):
        for name, value in (('FIGURES', self.figures), ('FORMULAS', {**points.FORMULAS, 'goal difference': goal_difference})):
            patch = unittest.mock.patch.object(points, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def test_plan_verdict_and_range_follow(self):
        value = settings([1, 1], .32, sd=points.now().spread)
        self.assertEqual(value['figures']['version'], 99)
        self.assertGreater(value['plan']['typical'], 1.2 * settings([1, 1], .32, figures=dict(self.figures, misfit=(0., .0001)),
                                                                  sd=points.now().spread)['plan']['typical'])
        value = settings([1, 1], .9, sd=points.now().spread)
        table, runs = play(value, random.Random(3), lambda active: 1.2 * (0 in active))
        found = table['options'][0]['retest']
        self.assertEqual(found['state'], 'real')
        # The gap is one of goals now, by the weights for so many matches.
        goals = []
        for tested in ((0,), ()):
            rows = [run['result']['score'][::-1 if value['contexts'][context]['side'] else 1] for run in runs
                    for active, context in [plan.parse_label(value, run['variant'])] if active == tested]
            goals.append(sum(max(-2, min(2, a - b)) for a, b in rows) / len(rows))
        self.assertAlmostEqual(found['delta'], goals[0] - goals[1], delta=.35)
        self.assertGreater(found['high'] - found['low'], 2 * 1.96 * (2 * .01) ** .5 * .9)    # more than the new misfit alone

    def test_the_page_follows(self):
        page = points.for_page()
        self.assertEqual((page['least'], len(page['xg']), page['ranges']['even'][0][0]), (40, 40, 40))
        self.assertEqual(page['ranges']['even'][0][1], round(points.now().usual_range(40), 4))

    def test_manual_labs_follow(self):
        value = dict(measure='points', figures=points.saved(), exploration_seeds=list(range(8)), validation_seeds=[],
                     cases=[dict(phase=0, slot=1, group='g', entries=[{'baseline': 'B', 'variant': 'V', 'side': 0}])])
        rng = random.Random(4)
        runs = [match(rng, label, seed) for label in 'BV' for seed in range(8)]
        def clipped(label):
            return sum(max(-2, min(2, a - b)) for a, b in (run['result']['score'] for run in runs if run['variant'] == label)) / 8
        row, = tactical.report(runs, value)
        self.assertAlmostEqual(row['exploration']['estimated_delta'], clipped('V') - clipped('B'))


class AttributeLabels(unittest.TestCase):
    def test_stable_is_a_test_for_every_attribute_explored_and_few_pairs_need_more(self):
        def report(pairs, attributes_explored):
            def run(label, seed, xg):
                return dict(variant=label, seed=seed, result={'score': [1, 1]}, statistics={'teams': [
                    dict(xg=own, shots=12, shots_on_target=4) for own in (xg, 1)]})
            seeds, others = list(range(4 + pairs)), range(attributes_explored)
            details = dict(side=0, tested_slots=[0], exploration_seeds=seeds[:4], validation_seeds=seeds[4:], measure='points',
                           figures=points.saved(), selection_policy='dual_v1', stable_min_pairs=2, candidate_threshold=.01,
                           strong_threshold=.03, cases=[dict(slot=0, attribute=at, before=60, after=75, baseline='B', variant=f'V{at}',
                                                             opponent_name='x') for at in others])
            runs = [run('B', seed, 1) for seed in seeds] + [
                run(f'V{at}', seed, 1 + (not at) * (.8 + .2 * (-1) ** seed)) for at in others for seed in seeds]
            return attributes.research_report(runs, details)[0]
        few, many = report(4, 24), report(60, 24)
        for row in (few, many):
            self.assertGreater(row['xg_difference_per_three'], 4 * row['standard_error'])
        self.assertEqual((few['recommendation_tier'], many['recommendation_tier']), ('recommended', 'stable'))
        self.assertEqual(report(4, 1)['recommendation_tier'], 'stable')


class FewSeeds(unittest.TestCase):
    def test_seeds_alike_by_luck_are_trusted_no_more(self):
        measure = points.now()
        for seeds, most in ((2, 1.5), (4, 3.5)):
            for spread in (.001, .1, 2.):
                effect = measure.of_changes([(0., 0., .3 + spread * (-1) ** seed) for seed in range(seeds)], seeds)
                self.assertLess(max(effect.freedom, effect.range_freedom), most)

    def test_useless_changes_are_seldom_called_certain(self):
        measure, rng = points.now(), random.Random(11)
        sure = 0
        for _ in range(2000):
            changes = [tuple(rng.gauss(0, math.sqrt(2 * measure.luck[at][at])) for at in range(3)) for _ in range(3)]
            sure += measure.of_changes(changes, 3).p < .005
        self.assertLess(sure, 20)       # 10 expected


class Stored(unittest.TestCase):
    def test_an_experiment_goes_on_with_the_figures_it_was_planned_with(self):
        value, tables = settings([2, 1], .32), []
        for figures in (points.FIGURES, dict(points.FIGURES, version=100, misfit=(0., .01, .02))):
            with unittest.mock.patch.object(points, 'FIGURES', figures):
                tables.append(play(value, random.Random(9), lambda active: .6 * (0 in active))[0])
        self.assertEqual(*tables)

    def test_labs_from_before_keep_what_they_were_judged_by(self):
        self.assertEqual(points.stored({'target': .11, 'measure': 'points'}).version, 2)
        self.assertEqual(points.stored({'cases': []}).version, 1)
        self.assertEqual(points.stored({}).version, 3)
        self.assertEqual(points.stored({'figures': points.saved()}).version, points.FIGURES['version'])


class LongShots(unittest.TestCase):
    """More long shots bring more shots for the same goals: a lab takes what the calm score misses of it into account."""
    less, standard, more = 2021157752, 1951290700, 1799907952

    def changes(self, own, *values):
        found = [dict(slot=None, edit=dict(cell={}, instructions={'27': value})) for value in values]
        tactical.add_leans({'instructions': {'27': own, '1': 5}}, found)
        return [change.get('lean') for change in found]

    def test_every_change_of_it_carries_its_lean(self):
        self.assertEqual(self.changes(self.standard, self.less, self.more), [-.034, .034])
        self.assertEqual(self.changes(self.less, self.standard, self.more), [.034, .068])
        other = [dict(slot=None, edit=dict(cell={}, instructions={'1': 6})), dict(slot=3, edit=dict(cell={'role': 'x'}, instructions={'27': 1}))]
        tactical.add_leans({'instructions': {'27': self.more, '1': 5}}, other)
        self.assertFalse(any('lean' in change for change in other))

    def test_manual_lab(self):
        def report(**lean):
            value = dict(measure='points', figures=points.saved(), exploration_seeds=list(range(8)), validation_seeds=[],
                         cases=[dict(phase=0, slot=None, group='g', **lean, entries=[{'baseline': 'B', 'variant': 'V', 'side': 0}])])
            rng = random.Random(4)
            return tactical.report([match(rng, label, seed) for label in 'BV' for seed in range(8)], value)[0]['exploration']
        weight = points.now().weights(2 / 8)[-1]
        self.assertAlmostEqual(report(lean=.034)['estimated_delta'] - report()['estimated_delta'], .034 * weight)

    def test_automatic_lab(self):
        found = []
        for lean in (0., .034):
            value = settings([1, 1], .32)
            value['options'][1]['lean'] = lean
            rng = random.Random(3)
            runs = [match(rng, plan.cell_label(cell, 0), (value['seed_start'] + (value['plan']['screen'] + index) * value['seed_step']) % (1 << 32))
                    for cell in ((), (0,), (1,)) for index in range(3)]
            found.append(plan.split_runs(value, runs)[1])
        for cell in ((), (0,)):
            self.assertEqual(found[0][cell], found[1][cell])
        for before, after in zip(found[0][1,].values(), found[1][1,].values()):
            self.assertEqual(before[:2], after[:2])
            self.assertAlmostEqual(after[2] - before[2], .034)


class ErrorOfTheEstimate(unittest.TestCase):
    def test_options_worth_nothing_are_called_real_no_more_often_than_promised(self):
        """Every tactic earns a little more or less than its scores say, and no number of matches shows it."""
        measure, value, rng = points.now(), settings([1], .22), random.Random(7)
        mix = [[0.] * 3 for _ in range(3)]
        for a in range(3):
            for b in range(a + 1):
                rest = measure.luck[a][b] - sum(mix[a][c] * mix[b][c] for c in range(b))
                mix[a][b] = math.sqrt(rest) if a == b else rest / mix[b][b]
        false = 0
        for _ in range(150):
            cells = {cell: {} for cell in ((), (0,))}
            wrong = {cell: [rng.gauss(0, math.sqrt(miss)) for miss in measure.misfit] for cell in cells}
            while True:
                claims, needs, *_ = plan.retest(value, [0], [], cells)
                if not needs:
                    break
                for cell, index in needs:
                    a, b, c = rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1)
                    cells[cell][index] = tuple(off + row[0] * a + row[1] * b + row[2] * c for off, row in zip(wrong[cell], mix))
            false += claims[0]['state'] == 'real'
        self.assertLessEqual(false, 15)     # 7.5 expected at the limit of 5%; more than 15 once in 300 times


if __name__ == '__main__':
    unittest.main()
