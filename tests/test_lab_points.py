"""The labs judge by estimated points; experiments made before that keep the xG difference."""
import math
import random
import unittest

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
                 automatic=plan.VERSION, **({'measure': measure} if measure else {}), **more)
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
    def test_a_match_counts_by_its_calm_score_from_the_tested_side(self):
        run = match(random.Random(1), 'x', 1)
        (a, b), score = run['statistics']['teams'], run['result']['score']
        wanted = points.measures(score[1], score[0], b['xg'], a['xg'], b['shots'], a['shots'],
                                 b['shots_on_target'], a['shots_on_target'])[2]
        new, old = {'measure': 'points'}, {}
        self.assertAlmostEqual(plan.outcome(new, run, 1), wanted)
        self.assertAlmostEqual(plan.outcome(new, run, 1, 'underdog'), .75 * wanted)
        self.assertAlmostEqual(plan.outcome(old, run, 1, 'underdog'), b['xg'] - a['xg'])

    def test_the_usual_spread_is_that_of_the_calm_score(self):
        self.assertAlmostEqual(plan.SD, math.sqrt(points.LUCK[2][2]), delta=.01)

    def test_the_offered_gaps_need_about_as_many_matches_as_the_xg_ones(self):
        for xg, gap in ((.1, .05), (.2, .11), (.3, .16), (.6, .32)):
            for sizes in ([1], [3], [2] * 6, [3] * 15):
                old = settings(sizes, xg, measure=None, sd=plan.SD_XG)['plan']['typical']
                new = settings(sizes, gap)['plan']['typical']
                self.assertAlmostEqual(new / old, 1, delta=.2, msg=(xg, sizes, old, new))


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

    def test_an_older_experiment_chooses_as_before(self):
        rows = self.rows({})
        self.assertNotIn('estimated_delta', rows[1]['exploration'])
        self.assertIn('xg_q', rows[1]['exploration'])
        self.assertEqual(tactical.shortlist(rows), {0, 1})


class Attributes(unittest.TestCase):
    def test_gains_are_in_estimated_points_with_the_xg_difference_beside_them(self):
        case = dict(slot=0, attribute=1, before=50, after=65, baseline='B', variant='V', opponent_name='x', matchup='underdog')
        value = dict(side=0, cases=[case], tested_slots=[0], exploration_seeds=[1, 2], validation_seeds=[3, 4],
                     measure='points', candidate_threshold=.01, strong_threshold=.03, selection_policy='dual_v1')
        rng = random.Random(5)
        runs = [match(rng, label, seed, gain) for label, gain in (('B', 0), ('V', 2.)) for seed in range(1, 5)]
        row, = attributes.research_report(runs, value)
        by = {(run['variant'], run['seed']): run for run in runs}
        wanted = sum(plan.calm_score(by['V', s], 0, 'underdog') - plan.calm_score(by['B', s], 0, 'underdog') for s in (3, 4)) / 2
        self.assertAlmostEqual(row['xg_difference_per_three'], wanted)
        self.assertNotAlmostEqual(row['metrics']['xg_difference']['delta'], wanted)
        old, = attributes.research_report(runs, {k: v for k, v in value.items() if k != 'measure'})
        self.assertAlmostEqual(old['xg_difference_per_three'], row['metrics']['xg_difference']['delta'])


if __name__ == '__main__':
    unittest.main()
