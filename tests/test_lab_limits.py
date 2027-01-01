"""Figures behind the limits and weights of the labs' results table: goals conceded, draws and cards."""
import copy
import json
import math
import random
import unittest
from unittest.mock import patch

from server_inputs import app
import desktop_sampling_plan as plan
import desktop_tactical_analysis as tactical
from test_history import HistoryCase
from test_lab_seeds import SCENARIO


def cards(*shown, **changes):
    """Event details with cards as (side, card)."""
    return {'collected': True, 'cards_verified_against_native_totals': True, 'goals': [],
            'cards': [{'card': card, 'player': {'side': side, 'native_id': number}} for number, (side, card) in enumerate(shown)], **changes}


def run(variant, seed, score=(1, 1), events=None, xg=1.):
    return {'variant': variant, 'seed': seed, 'verified': True, 'result': {'score': list(score)},
            'statistics': {'teams': [{'xg': xg}, {'xg': 1.}]}, **({'events': events} if events else {})}


def without_figures(value):
    if isinstance(value, dict):
        return {key: without_figures(item) for key, item in value.items() if key != 'figures'}
    return [without_figures(item) for item in value] if isinstance(value, list) else value


class MatchFiguresTests(unittest.TestCase):
    def test_a_second_yellow_card_is_one_yellow_and_one_red(self):
        shown = cards((0, 'yellow'), (0, 'second_yellow'), (0, 'red'), (1, 'yellow'))
        self.assertEqual(tactical.match_figures(run('B', 1, (2, 3), shown), 0), (3, 0, 2, 2))
        self.assertEqual(tactical.match_figures(run('B', 1, (2, 3), shown), 1), (2, 0, 1, 0))
        self.assertEqual(tactical.match_figures(run('B', 1, (2, 2), cards()), 0), (2, 1, 0, 0))

    def test_cards_without_a_sound_record_are_unknown_and_not_none_shown(self):
        for events in (None, cards(collected=False), cards((0, 'red'), cards_verified_against_native_totals=False)):
            self.assertEqual(tactical.match_figures(run('B', 1, (0, 1), events), 0), (1, 0, None, None))


class ManualFiguresTests(unittest.TestCase):
    SETTINGS = {'exploration_seeds': [1, 2, 3, 4], 'validation_seeds': [5, 6], 'cases': [
        {'phase': 0, 'slot': None, 'group': 'g', 'option': 'o', 'entries': [
            {'baseline': 'B0', 'variant': 'V0', 'side': 0}, {'baseline': 'B1', 'variant': 'V1', 'side': 1}]}]}

    def runs(self, recorded=(1, 2, 3, 4)):
        """Yellow cards of the option by seed: 1, 2, 3, 6 a match; one a match for the unchanged tactic."""
        runs = []
        for seed, yellows in zip((1, 2, 3, 4), (1, 2, 3, 6)):
            for side in (0, 1):
                for name, count, conceded in (('B', 1, 1), ('V', yellows, seed % 2)):
                    score = [conceded, conceded]
                    score[side] = 1
                    runs.append(run(f'{name}{side}', seed, score, cards(*[(side, 'yellow')] * count) if seed in recorded else None))
        return runs

    def test_every_figure_counts_a_seed_once(self):
        row = tactical.report(self.runs(), self.SETTINGS)[0]
        figures = row['exploration']['figures']
        self.assertEqual({name: (figure['value'], figure['delta'], figure['n'], figure['df']) for name, figure in figures.items()},
                         {'conceded': (.5, -.5, 8, 3), 'draws': (.5, -.5, 8, 3), 'yellow': (3, 2, 8, 3), 'red': (0, 0, 8, 3)})
        # Seeds 1, 2, 3 and 6: a standard deviation of the root of 14/3, over four seeds.
        self.assertAlmostEqual(figures['yellow']['error'], math.sqrt(14 / 3 / 4))
        # No red card in eight matches does not prove that there never is one.
        self.assertIsNone(figures['red']['error'])
        self.assertNotIn('figures', row['validation'])

    def test_half_the_matches_without_events_leave_the_other_half(self):
        figures = tactical.report(self.runs(recorded=(1, 3)), self.SETTINGS)[0]['exploration']['figures']
        self.assertEqual((figures['yellow']['value'], figures['yellow']['delta'], figures['yellow']['n']), (2, 1, 4))
        self.assertEqual(figures['conceded']['n'], 8)

    def test_no_recorded_cards_give_no_figure(self):
        figures = tactical.report(self.runs(recorded=()), self.SETTINGS)[0]['exploration']['figures']
        self.assertEqual((figures['yellow'], figures['red']), (None, None))
        self.assertEqual(figures['draws']['value'], .5)


def settings(sizes, contexts=2, target=.6):
    value = dict(options=[{'factor': factor} for factor, count in enumerate(sizes) for _ in range(count)], direction='improve',
                 interactions='flag', target=target, sd=1.3, confidence=.95, design_key='limits', seed_start=5,
                 seed_step=2654435769, forbidden=[], automatic=plan.VERSION, contexts=[{'side': i % 2} for i in range(contexts)])
    plan.make_plan(value)
    return value


class AutomaticFiguresTests(unittest.TestCase):
    def play(self, value, recorded):
        """A whole experiment with invented matches, and its table at every step."""
        rng, runs, tables = random.Random(4), [], []
        while True:
            tables.append(tactical.automatic_table(runs, value))
            if not tables[-1]['needs']:
                return runs, tables
            for label, seed in tables[-1]['needs']:
                active, context = plan.parse_label(value, label)
                side, score = value['contexts'][context]['side'], [rng.randrange(3), rng.randrange(3)]
                shown = [(side, rng.choice(('yellow', 'yellow', 'second_yellow'))) for _ in range(rng.randrange(4))]
                match = run(label, seed, score, cards(*shown) if recorded(len(runs)) else None)
                match['statistics']['teams'][side] = {'xg': 1 + rng.gauss(.9 * (0 in active), 1.2)}
                match['statistics']['teams'][1 - side] = {'xg': 1.}
                runs.append(match)

    def cell(self, value, runs, cell, count):
        """The first matches of a tactic in the order the plan asks for them."""
        order = {plan.seed_at(value, value['plan']['screen'] + index): index for index in range(count)}
        found = [match for match in runs if match['seed'] in order and match['variant'][0] == 'C'
                 and plan.parse_label(value, match['variant'])[0] == cell]
        self.assertEqual(len(found), count)
        return [(value['contexts'][plan.parse_label(value, match['variant'])[1]]['side'], match) for match in found]

    def test_a_stopped_option_keeps_the_matches_of_its_last_check(self):
        value = settings([1, 1, 1, 1], target=.4)
        runs, tables = self.play(value, lambda number: True)
        screen, cells = plan.split_runs(value, runs)
        claims = plan.retest(value, [0, 1, 2, 3], [], cells)[0]
        self.assertGreater(len({claim['counts'][()] for claim in claims}), 1)  # they stopped at different checks
        for claim in claims:
            figures = tables[-1]['options'][claim['id'][0]]['retest']['figures']
            own, base = (self.cell(value, runs, cell, claim['counts'][cell]) for cell in (claim['id'], ()))
            for place, name in enumerate(tactical.FIGURES):
                mine, theirs = ([tactical.match_figures(match, side)[place] for side, match in part] for part in (own, base))
                self.assertEqual(figures[name]['n'], len(mine))
                self.assertAlmostEqual(figures[name]['value'], sum(mine) / len(mine))
                self.assertAlmostEqual(figures[name]['delta'], sum(mine) / len(mine) - sum(theirs) / len(theirs))
            self.assertAlmostEqual(figures['yellow']['error'], 1.05 / math.sqrt(figures['yellow']['n']), delta=.05)

    def test_only_matches_with_cards_count_for_cards(self):
        value = settings([1, 1])
        half = self.play(value, lambda number: number % 4 < 2)[1][-1]['options'][0]['retest']['figures']
        self.assertTrue(0 < half['yellow']['n'] < half['conceded']['n'])
        self.assertGreater(half['yellow']['value'], 1)
        none = self.play(value, lambda number: False)[1][-1]['options'][0]['retest']['figures']
        self.assertEqual((none['yellow'], none['red']), (None, None))

    def test_the_figures_change_nothing_else(self):
        """Matches needed, verdicts, p-values and ranges are the plan's own at every step, with and without cards."""
        for sizes in ([1, 1, 1], [2] * 7):
            value = settings(sizes)
            runs, tables = self.play(value, lambda number: True)
            _, plain = self.play(value, lambda number: False)
            self.assertEqual(json.dumps(without_figures(tables)), json.dumps(without_figures(plain)))
            screen, cells = plan.split_runs(value, runs)
            own = plan.evaluate(value, screen, cells)
            self.assertEqual((tables[-1]['needs'], tables[-1]['stage']), (own['needs'], own['stage']))
            for option, expected in zip(tables[-1]['options'], own['options']):
                for stage in expected:
                    self.assertEqual({key: option[stage][key] for key in expected[stage]}, expected[stage])


class ServerTests(HistoryCase):
    REQUEST = dict(kind='role', side=0, home_away=True, opponents='current', phases=[0], slots=[9], groups=[], plan='manual',
                   target=.16, confidence=.9, direction='improve', interactions='flag', exploration_count=4, validation_count=2,
                   validate_all=False, seed_mode='fixed', first_seed=42, workers=1)

    def begin(self, status=202, **changes):
        answer = self.post('/api/run-tactical-screen', {'scenario': copy.deepcopy(SCENARIO), **self.REQUEST, **changes}, status)
        if status != 202:
            return answer
        job = app.JOBS[answer['id']]
        job['status'] = 'cancelled'  # makes room for the next one
        return job, json.loads((job['_dir'] / 'provenance.json').read_text(encoding='utf8'))

    def test_cards_are_recorded_only_when_asked_for(self):
        plans = []
        for name in ('manual', 'automatic'):
            for asked, recorded in (({}, False), ({'event_details': False}, False), ({'event_details': True}, True)):
                job, provenance = self.begin(plan=name, **asked)
                self.assertEqual((job['event_details'], provenance['event_details']), (recorded, recorded))
                plans.append(json.dumps(job['tactical_screen']))
            self.assertEqual(len(set(plans[-3:])), 1)  # the same matches either way
        self.begin(400, event_details='yes')

    def test_limits_do_not_reach_the_experiment(self):
        plain, _ = self.begin()
        limited, provenance = self.begin(constraints={'hard': {'max_goals_against': 'x'}, 'soft': {'points': 1}})
        self.assertEqual(limited['tactical_screen'], plain['tactical_screen'])
        self.assertNotIn('constraints', json.dumps(provenance))

    def test_an_experiment_goes_on_only_with_the_same_event_details(self):
        job, _ = self.begin(event_details=True)
        job['event_details'] = False
        with patch.object(app, 'resume_refusal', lambda job: None):
            self.assertIn('事件采集模式', self.post('/api/resume', {'id': job['id'], 'workers': 1}, 400)['error'])


if __name__ == '__main__':
    unittest.main()
