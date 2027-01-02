"""The estimated points gap of two tactics: known values, home matches alone, too few matches, and ranges that hold."""
from pathlib import Path
import random
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
import desktop_points as points
from desktop_test_rounds import ranking

MEASURE = points.now()

FIRST = [(3, 1, 2.1, .8, 14, 9, 7, 3), (0, 1, .9, 1.3, 10, 12, 3, 4), (1, 0, 1.4, 1., 13, 8, 5, 2)]
SECOND = [(3, 2, 2.4, 1.5, 15, 11, 8, 5), (1, 0, 1.2, .6, 9, 7, 4, 2), (0, 1, 1., 1.1, 11, 10, 3, 4)]


def tactic(rows, times=50, venues=('home', 'away')):
    return {('one', venue, 'even'): MEASURE.summary([MEASURE.measures(*row) for row in rows] * times) for venue in venues}


class Points(unittest.TestCase):
    def test_known_gap(self):
        self.assertEqual(MEASURE.of_pair(tactic(FIRST), tactic(SECOND)), [-.0945, -.2181, .0291])
        self.assertEqual(MEASURE.of_pair(tactic(SECOND), tactic(FIRST)), [.0945, -.0291, .2181])

    def test_home_matches_alone(self):
        gap, low, high = MEASURE.of_pair(tactic(FIRST, 100, ['home']), tactic(SECOND, 100, ['home']))
        self.assertAlmostEqual(gap, -.0945, 3)
        self.assertTrue(low < gap < high)

    def test_no_estimate(self):
        self.assertIsNone(MEASURE.of_pair(tactic(FIRST, 16), tactic(SECOND, 16)))            # 96 matches
        self.assertIsNone(MEASURE.of_pair(tactic(FIRST), tactic(SECOND, venues=['home'])))   # other conditions
        self.assertIsNone(MEASURE.of_pair({}, {}))

    def test_more_goals_never_count_less(self):
        for matches in (100, 200, 500, 1000, 3000, 10000):
            weight = MEASURE.weights(2 / matches)
            self.assertAlmostEqual(sum(weight), 1)
            self.assertGreaterEqual(min(weight), 0)
        row = (1, 1, 1.5, 1.5, 12, 12, 4, 4)
        self.assertLess(MEASURE.measures(*row)[1], MEASURE.measures(2, *row[1:])[1])

    def test_the_level_of_one_tactic_is_the_same_estimate(self):
        """Its gap to its opponents is the gap of_pair gives for the two sides of its matches."""
        for times in (34, 400, 4000):
            own = [row for row in FIRST + SECOND for _ in range(times)]
            turned = [tuple(row[place ^ 1] for place in range(8)) for row in own]
            gap, *_ = MEASURE.of_pair(*({('one', 'home', 'even'): MEASURE.summary([MEASURE.measures(*row) for row in rows])} for rows in (turned, own)))
            middle, *gaps = (sum(column) / len(own) for column in zip(*((*MEASURE.halves(*row[:2]), MEASURE.calm_half(*row)) for row in own)))
            self.assertAlmostEqual(MEASURE.of_one(len(own), middle, gaps), middle + gap / 2, 4)
        self.assertIsNone(MEASURE.of_one(99, 1.4, (0., 0., 0.)))

    def test_looks_share_the_chance_of_one(self):
        self.assertEqual(MEASURE.looks((400,)), (MEASURE.looks((1000,))[0],))
        self.assertAlmostEqual(MEASURE.looks((400,))[0], .025, 6)
        chances = MEASURE.looks((100, 200, 300, 400))
        self.assertEqual(sorted(chances), list(chances))
        self.assertTrue(.025 > chances[-1] and sum(chances) > .025)
        for found, known in zip(chances, (.00252, .00669, .01161, .01747)):  # worked out on a finer grid
            self.assertAlmostEqual(found, known, 4)

    def test_usual_reach(self):
        gap, low, high = MEASURE.of_pair(*({('one', 'home', 'even'): (500, [0.] * 3, MEASURE.luck)} for _ in range(2)))
        self.assertAlmostEqual(MEASURE.usual_reach(2 / 500), high, 3)
        self.assertLess(MEASURE.usual_reach(2 / 500, ('underdog',)), MEASURE.usual_reach(2 / 500))
        self.assertGreater(MEASURE.usual(2 / 500)[0], MEASURE.usual(2 / 500)[1])

    def test_points_won_against_the_estimate(self):
        def side(won, score):
            return {('one', 'home', 'even'): (500, [won, score, score], MEASURE.luck)}
        for won, against in ((.2, False), (0., True), (-.1, True), (.5, False)):
            self.assertEqual(MEASURE.contradicted(side(1.3, 1.3), side(1.3 + won, 1.5)), against, won)
            self.assertEqual(MEASURE.contradicted(side(1.3 + won, 1.5), side(1.3, 1.3)), against, won)
        self.assertIsNone(MEASURE.contradicted({}, {}))

    def test_matches_in_pairs(self):
        one, two = ([MEASURE.measures(*row) for row in rows] * 50 for rows in (FIRST, SECOND))
        gap, low, high = MEASURE.of_pairs({(venue, 'even'): list(zip(one, two)) for venue in 'HA'})
        self.assertAlmostEqual(gap, -.0945, 4)
        self.assertTrue(low < gap < high)
        # The same matches twice as a pair with nothing between them: only what the scores miss is left.
        _, low, high = MEASURE.of_pairs({('H', 'even'): list(zip(one, one))})
        self.assertAlmostEqual(high, points.critical(.025, MEASURE.freedom) * (2 * MEASURE.misfit[2] * MEASURE.weights(2 / 150)[2] ** 2
                                                                            + 2 * MEASURE.misfit[1] * MEASURE.weights(2 / 150)[1] ** 2) ** .5, 3)
        # Qualities count equally, and one that is not known is taken as even teams.
        mixed = MEASURE.of_pairs({('H', 'even'): list(zip(one, two)), ('H', 'underdog'): list(zip(one, two))[:60]})
        parts = [{('one', 'H', quality): MEASURE.summary(rows[:count], quality) for quality, count in (('even', 150), ('underdog', 60))} for rows in (one, two)]
        self.assertEqual(mixed[0], MEASURE.of_pair(*parts)[0])
        self.assertAlmostEqual(MEASURE.of_pairs({('H', None): list(zip(one, two))})[0], MEASURE.of_pairs({('H', 'even'): list(zip(one, two))})[0], 4)
        self.assertIsNone(MEASURE.of_pairs({('H', 'even'): list(zip(one, two))[:99]}))
        self.assertIsNone(MEASURE.of_pairs({}))

    def test_long_shots(self):
        """One step more long shots is worth as much more as the calm score misses of it, and only there."""
        less, standard, more = (MEASURE.lean({'27': value, '5': 1}) for value in (2021157752, 1951290700, 1799907952))
        self.assertEqual((less, standard, more), (-.034, 0, .034))
        self.assertEqual(MEASURE.lean({27: 1799907952}), more)
        self.assertEqual(MEASURE.lean({}), 0)
        row = MEASURE.measures(*FIRST[0])
        self.assertEqual(MEASURE.leant(row, 0.), row)
        plain, leant = ({('one', 'home', 'even'): MEASURE.summary([MEASURE.leant(MEASURE.measures(*row), lean) for row in SECOND] * 100)}
                        for lean in (0., more))
        base = tactic(FIRST, 100, ['home'])
        gaps = [MEASURE.of_pair(base, side) for side in (plain, leant)]
        self.assertAlmostEqual(gaps[1][0] - gaps[0][0], more * MEASURE.weights(2 / 300)[-1], 3)
        self.assertAlmostEqual(gaps[1][2] - gaps[1][1], gaps[0][2] - gaps[0][1], 3)     # as wide as before
        # What extra shots take off the calm score for the same goals: as in the matches this rests on.
        usual, extra = (1.2, 1.3, 1.45, 1.3, 13., 12., 5., 4.6), (1.2, 1.3, 1.45 - .069, 1.3, 13 + 2.42, 12., 5.92, 4.6)
        self.assertLess(MEASURE.measures(*extra)[2], MEASURE.measures(*usual)[2] - .04)

    def test_measures_from_before_have_no_lean(self):
        old = points.stored({})
        self.assertEqual((old.version, old.lean({'27': 1799907952})), (3, 0))
        self.assertEqual({**old.figures, 'version': 4, 'leans': MEASURE.figures['leans']}, MEASURE.figures)
        run = {'result': {'score': [2, 1]}, 'statistics': {'teams': [{'xg': 1.5, 'shots': 12, 'shots_on_target': 4}] * 2}}
        self.assertEqual(old.match(run, 0), MEASURE.match(run, 0))
        self.assertAlmostEqual(MEASURE.match(run, 0, 'underdog', .034)[2] - MEASURE.match(run, 0, 'underdog')[2], .034 * .75)

    def test_a_round_is_ranked_by_the_gap_or_else_by_net_xg(self):
        round_ = {'A': {'xg': 1.5, 'xga': 1}, 'B': {'xg': 1.2, 'xga': 1}}
        self.assertEqual([ranking(round_, gap) for gap in ([.1, -.1, .3], [-.1, -.3, .1], None)], [['B', 'A'], ['A', 'B'], ['A', 'B']])
        self.assertEqual(ranking({'B': round_['B']}, None), ['B'])

    def test_usual_range(self):
        for quality, rows in MEASURE.usual_ranges().items():
            self.assertEqual(rows[0][0], MEASURE.least)
            self.assertEqual(sorted((reach for _, reach in rows), reverse=True), [reach for _, reach in rows])
        self.assertAlmostEqual(MEASURE.usual_range(100), .21, 2)

    def test_ranges_of_equal_tactics(self):
        draw, inside = random.Random(5), 0
        for _ in range(200):
            rows = [[tuple(MEASURE.measures(draw.choice((0, 1, 1, 2, 3)), draw.choice((0, 1, 1, 2, 3)), draw.gauss(1.5, .5), draw.gauss(1.5, .5),
                                           12, 12, 4, 4)) for _ in range(100)] for _ in range(2)]
            _, low, high = MEASURE.of_pair(*({('one', 'home', 'even'): MEASURE.summary(side)} for side in rows))
            inside += low <= 0 <= high
        self.assertGreaterEqual(inside, 184)


if __name__ == '__main__':
    unittest.main()
