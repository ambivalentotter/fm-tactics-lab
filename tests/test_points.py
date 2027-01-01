"""The estimated points gap of two tactics: known values, home matches alone, too few matches, and ranges that hold."""
from pathlib import Path
import random
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
import desktop_points as points
from desktop_test_rounds import ranking

FIRST = [(3, 1, 2.1, .8, 14, 9, 7, 3), (0, 1, .9, 1.3, 10, 12, 3, 4), (1, 0, 1.4, 1., 13, 8, 5, 2)]
SECOND = [(3, 2, 2.4, 1.5, 15, 11, 8, 5), (1, 0, 1.2, .6, 9, 7, 4, 2), (0, 1, 1., 1.1, 11, 10, 3, 4)]


def tactic(rows, times=50, venues=('home', 'away')):
    return {('one', venue, 'even'): points.summary([points.measures(*row) for row in rows] * times) for venue in venues}


class Points(unittest.TestCase):
    def test_known_gap(self):
        self.assertEqual(points.of_pair(tactic(FIRST), tactic(SECOND)), [-.0945, -.2181, .0291])
        self.assertEqual(points.of_pair(tactic(SECOND), tactic(FIRST)), [.0945, -.0291, .2181])

    def test_home_matches_alone(self):
        gap, low, high = points.of_pair(tactic(FIRST, 100, ['home']), tactic(SECOND, 100, ['home']))
        self.assertAlmostEqual(gap, -.0945, 3)
        self.assertTrue(low < gap < high)

    def test_no_estimate(self):
        self.assertIsNone(points.of_pair(tactic(FIRST, 16), tactic(SECOND, 16)))            # 96 matches
        self.assertIsNone(points.of_pair(tactic(FIRST), tactic(SECOND, venues=['home'])))   # other conditions
        self.assertIsNone(points.of_pair({}, {}))

    def test_more_goals_never_count_less(self):
        for matches in (100, 200, 500, 1000, 3000, 10000):
            weight = points.weights(2 / matches)
            self.assertAlmostEqual(sum(weight), 1)
            self.assertGreaterEqual(min(weight), 0)
        row = (1, 1, 1.5, 1.5, 12, 12, 4, 4)
        self.assertLess(points.measures(*row)[1], points.measures(2, *row[1:])[1])

    def test_matches_in_pairs(self):
        one, two = ([points.measures(*row) for row in rows] * 50 for rows in (FIRST, SECOND))
        gap, low, high = points.of_pairs({(venue, 'even'): list(zip(one, two)) for venue in 'HA'})
        self.assertAlmostEqual(gap, -.0945, 4)
        self.assertTrue(low < gap < high)
        # The same matches twice as a pair with nothing between them: only what the scores miss is left.
        _, low, high = points.of_pairs({('H', 'even'): list(zip(one, one))})
        self.assertAlmostEqual(high, points.critical(.025, points.FREEDOM) * (2 * points.MISFIT[2] * points.weights(2 / 150)[2] ** 2
                                                                            + 2 * points.MISFIT[1] * points.weights(2 / 150)[1] ** 2) ** .5, 3)
        # Qualities count equally, and one that is not known is taken as even teams.
        mixed = points.of_pairs({('H', 'even'): list(zip(one, two)), ('H', 'underdog'): list(zip(one, two))[:60]})
        parts = [{('one', 'H', quality): points.summary(rows[:count], quality) for quality, count in (('even', 150), ('underdog', 60))} for rows in (one, two)]
        self.assertEqual(mixed[0], points.of_pair(*parts)[0])
        self.assertAlmostEqual(points.of_pairs({('H', None): list(zip(one, two))})[0], points.of_pairs({('H', 'even'): list(zip(one, two))})[0], 4)
        self.assertIsNone(points.of_pairs({('H', 'even'): list(zip(one, two))[:99]}))
        self.assertIsNone(points.of_pairs({}))

    def test_a_round_is_ranked_by_the_gap_or_else_by_net_xg(self):
        round_ = {'A': {'xg': 1.5, 'xga': 1}, 'B': {'xg': 1.2, 'xga': 1}}
        self.assertEqual([ranking(round_, gap) for gap in ([.1, -.1, .3], [-.1, -.3, .1], None)], [['B', 'A'], ['A', 'B'], ['A', 'B']])
        self.assertEqual(ranking({'B': round_['B']}, None), ['B'])

    def test_usual_range(self):
        for quality, rows in points.usual_ranges().items():
            self.assertEqual(rows[0][0], points.LEAST)
            self.assertEqual(sorted((reach for _, reach in rows), reverse=True), [reach for _, reach in rows])
        self.assertAlmostEqual(points.usual_range(100), .21, 2)

    def test_ranges_of_equal_tactics(self):
        draw, inside = random.Random(5), 0
        for _ in range(200):
            rows = [[tuple(points.measures(draw.choice((0, 1, 1, 2, 3)), draw.choice((0, 1, 1, 2, 3)), draw.gauss(1.5, .5), draw.gauss(1.5, .5),
                                           12, 12, 4, 4)) for _ in range(100)] for _ in range(2)]
            _, low, high = points.of_pair(*({('one', 'home', 'even'): points.summary(side)} for side in rows))
            inside += low <= 0 <= high
        self.assertGreaterEqual(inside, 184)


if __name__ == '__main__':
    unittest.main()
