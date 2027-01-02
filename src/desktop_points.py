"""The measure every verdict rests on: estimated points per match, from the matches a tactic played.

Points are what counts, but the points of one match are mostly luck. Three figures are taken from each match, all
on the same scale, points:

1. The points themselves: 3, 1 or 0.
2. The goal score: the points a match with so many goals would bring on average if it were played again and again.
   A win by five counts a little more than a win by one, a lucky 1-0 a little less than a clear one.
3. The calm score: the same from the chances instead of the goals. Chances are the xG, corrected by what the game
   shows in every kind of tactic: many weak shots bring fewer goals than their xG says, shots on target more.
   It has the least luck, but some tactics earn a little more or less than it says (misfit). One team instruction
   does so in every kind of tactic, and by a known amount: more long shots bring more shots for a little less xG.
   The goals follow the xG, but the calm score also takes off the extra shots and so counts them twice. What it takes
   off too much is given back (leans, lean()).

The estimate is the weighted average of the three gaps with the least error. With few matches it is the calm score
alone, with more the goal score joins in, with very many the points. The weights depend on the number of matches
only, never on the results.

It describes matches that were played. It says nothing about a change that was not.

To change the measure, edit FIGURES below; nothing else in the app holds a copy of it. Plans, verdicts, ranges and the
numbers on the page follow. An experiment that is planned by the measure saves the figures it was planned with and goes
on with them (``stored``).

- Another constant, such as a smaller misfit: change it in FIGURES and give ``version`` a new number.
- Another team instruction with a lean: add it to ``leans``. Everything that judges whole tactics follows (match(), lean()).
- Another formula: write a function beside ``_three_figures``, add it to FORMULAS under a new name and name it in
  FIGURES. The old function stays, for the experiments saved with it. It can return any number of figures, the one
  with the most luck and the least misfit first; ``luck`` and ``misfit`` have one entry for each.
"""
from functools import lru_cache
import json
from operator import mul
import math

# Fixed on 1 January 2027 from all matches played until then; nothing is fitted while the app runs.
FIGURES = dict(
    version=4,
    formula='points, goal score, calm score',
    chances=(1., -.09, .17),           # goals a team's chances are worth: xG, shots, shots on target
    calm=(.4, .1),                     # expected goals of the calm score: share of the chances, share of the goals
    goals=.8,                          # expected goals of the goal score: share of the goals
    worth=(1.454, 1.327),              # points per point of the calm score and of the goal score, even teams
    quality=dict(even=1., underdog=.75, favourite=.85),    # between unequal teams the same gap in play brings fewer points
    worth_error=(.03, .1),             # standard error of these as a share of a gap: even teams, unequal teams
    misfit=(0., .0001, .00065),        # variance of what points, goal score and calm score miss for one tactic
    leans={'27': {'2021157752': -.034, '1799907952': .034}},    # added to the calm score of a tactic that plays this team
                                       # instruction: fewer and more long shots, against the standard, even teams
    kinds=dict(role=1., position=1., player=1., team=1., attribute=1.),    # share of misfit for a single change of a lab
    freedom=12,                        # degrees of freedom behind misfit and worth_error
    luck=((1.552, 1.170, .607),        # covariance of points, goal score and calm score in one match, in points
          (1.170, 1.073, .579),
          (.607, .579, .496)),
    least=100,                         # matches per tactic; with fewer the method was not checked
    xg_worth=.624)                     # calm score of one xG, for the sizes the search of Find best tactic expects

# Version 3 knew of no leans. Experiments that saved no figures go on with it.
WITHOUT_LEANS = {**FIGURES, 'version': 3, 'leans': {}}
# What labs judged by before they used all figures. Saved experiments of these kinds go on with it.
CALM_ALONE = {**WITHOUT_LEANS, 'version': 2, 'formula': 'calm score', 'misfit': (0.,), 'worth_error': (0., 0.), 'luck': ((.49,),)}
XG_ALONE = dict(version=1, formula='xG difference', misfit=(0.,), worth_error=(0., 0.), freedom=12, luck=((1.69,),),
                quality=dict(even=1., underdog=1., favourite=1.), least=0)
MOST = 1e7                             # matches beyond which no plan looks
WHOLE_XG = 1.35                        # spread of net xG in one match of whole tactics, for gaps too short of matches for the measure


def _replayed(ours, theirs):
    """3 x chance of a win + chance of a draw when both sides' goals are independent Poisson counts."""
    one, other = math.exp(-ours), math.exp(-theirs)   # chance of exactly k goals, k = 0
    below, value, left = 0., 0., 1.
    k = 0
    while left > 1e-6 and k < 60:
        value += one * (3 * below + other)
        left -= one
        below += other
        k += 1
        one *= ours / k
        other *= theirs / k
    return value


# Formulas --------------------------------------------------------------------------
# Each takes the figures of the measure and returns (function of the eight inputs of a match, whether each of its
# results is scaled down between unequal teams). Inputs: goals, xG, shots and shots on target, always the tested
# side's first and then the opponent's.

def _three_figures(figures):
    (a, b, c), (chance, scored) = figures['chances'], figures['calm']
    worth, share = figures['worth'], figures['goals']

    @lru_cache(4096)
    def goal_score(goals, conceded):
        return worth[1] * _replayed(share * goals, share * conceded)

    def work_out(goals, conceded, xg, conceded_xg, shots, conceded_shots, on_target, conceded_on_target):
        ours = chance * max(.05, a * xg + b * shots + c * on_target) + scored * goals
        theirs = chance * max(.05, a * conceded_xg + b * conceded_shots + c * conceded_on_target) + scored * conceded
        return 3. if goals > conceded else float(goals == conceded), goal_score(goals, conceded), worth[0] * _replayed(ours, theirs)
    return work_out, (False, True, True)


def _calm_alone(figures):
    work_out, _ = _three_figures(figures)
    return lambda *inputs: work_out(*inputs)[2:], (True,)


def _xg_alone(figures):
    return lambda goals, conceded, xg, conceded_xg, *_: (xg - conceded_xg,), (False,)


FORMULAS = {'points, goal score, calm score': _three_figures, 'calm score': _calm_alone, 'xG difference': _xg_alone}


def seed_played(run):
    """The seed a match was really played with, which is another than its place in the plan has where a replacement
    was needed. Only matches with the same one are a pair."""
    return run.get('played_seed', run['seed'])


def inputs(run, side):
    """What a formula takes from a recorded match, seen from one side. None for a figure the match does not have."""
    score, (own, other) = run.get('result', {}).get('score', (None, None)), (run['statistics']['teams'][at] for at in (side, 1 - side))
    return (score[side], score[1 - side], *(team.get(name) for name in ('xg', 'shots', 'shots_on_target') for team in (own, other)))


# Student's t -----------------------------------------------------------------------

def t_test_p(t, df):
    """Two-sided p-value of Student's t, by the incomplete beta fraction."""
    if not t:
        return 1.0
    x = df / (df + t * t)
    a, b = df / 2, .5
    swap = x > (a + 1) / (a + b + 2)
    if swap:
        a, b, x = b, a, t * t / (df + t * t)
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
                     + a * math.log(x) + b * math.log1p(-x)) / a
    tiny = 1e-300
    c, d = 1.0, 1 / ((1 - (a + b) * x / (a + 1)) or tiny)
    result = d
    for m in range(1, 500):
        for numerator in (m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m)),
                          -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1))):
            d = 1 / ((1 + numerator * d) or tiny)
            c = (1 + numerator / c) or tiny
            result *= c * d
        if abs(c * d - 1) < 1e-12:
            break
    p = front * result
    return min(1.0, max(0.0, 1 - p if swap else p))


@lru_cache(4096)
def critical(chance, freedom):
    """The value Student's t exceeds with the given one-sided chance."""
    low, high = 0., 2.
    while t_test_p(high, freedom) / 2 > chance:
        low, high = high, high * 2
    while high - low > 1e-4:
        middle = (low + high) / 2
        low, high = (middle, high) if t_test_p(middle, freedom) / 2 > chance else (low, middle)
    return high


def normal_score(t, freedom):
    """The value of a normal distribution that is as rare as ``t`` is for Student's t."""
    if freedom == math.inf:
        return t
    return math.copysign((8 * freedom + 1) / (8 * freedom + 3) * math.sqrt(freedom * math.log1p(t * t / freedom)), t)


def _solve(rows):
    """x with rows * x = (1, 1, ...)."""
    rows = [list(row) + [1.] for row in rows]
    count = len(rows)
    for i in range(count):
        pivot = rows[i][i]
        rows[i] = [value / pivot for value in rows[i]]
        for j in range(count):
            if j != i:
                factor = rows[j][i]
                rows[j] = [x - factor * y for x, y in zip(rows[j], rows[i])]
    return [row[count] for row in rows]


# The measure -------------------------------------------------------------------------

class Measure:
    """One set of figures with everything that follows from it.

    The gap between two tactics is the usual case. ``tactics`` is the number of tactics whose own errors a figure holds:
    2 for a gap, 4 for the joint effect of two changes. ``kind`` is the kind of a lab's change, see ``kinds``; None is
    for whole tactics. ``size`` is the sum of 1 / matches over those tactics, ``matches`` is 1 / size.
    """

    def __init__(self, figures):
        self.figures, self.key = figures, json.dumps(figures, sort_keys=True)
        self.version, self.quality, self.freedom, self.least = (figures[name] for name in ('version', 'quality', 'freedom', 'least'))
        self.luck, self.misfit, self.worth_error = figures['luck'], figures['misfit'], figures['worth_error']
        self.work_out, self.scaled = FORMULAS[figures['formula']](figures)
        self.count = len(self.misfit)
        self.errs = any(self.misfit)               # whether matches alone cannot remove its error
        self.spread = math.sqrt(self.luck[-1][-1])  # luck of one match in the figure with the least of it
        self.measures = lru_cache(1 << 18)(self.work_out)   # a run's table is worked out again and again from the same matches
        self._reach = lru_cache(None)(self._reach)
        self.halves = lru_cache(4096)(self._halves)
        self.looks = lru_cache(256)(self._looks)

    # Matches

    def factors(self, quality='even'):
        """What each figure is multiplied by against such a team."""
        factor = self.quality.get(quality or 'even', 1.)
        return [factor if scaled else 1. for scaled in self.scaled]

    def lean(self, instructions):
        """What the calm score of a tactic with these team instructions, {group: value}, falls short by, in points."""
        return math.fsum(values.get(str(instructions.get(group, instructions.get(int(group)))), 0.)
                         for group, values in self.figures.get('leans', {}).items())

    def leant(self, row, lean):
        """The figures of a match with the lean of the tactic that played it."""
        return (*row[:-1], row[-1] + lean) if lean else row

    def match(self, run, side, quality='even', lean=0.):
        """The figures of one recorded match, scaled for the teams' quality; a plain number where there is one figure only."""
        row = [factor * value for factor, value in zip(self.factors(quality), self.leant(self.measures(*inputs(run, side)), lean))]
        return tuple(row) if len(row) > 1 else row[0]

    # Weights and errors

    def share(self, kind):
        return 1. if kind is None else self.figures.get('kinds', {}).get(kind, 1.)

    def weights(self, size, tactics=2, kind=None):
        """What each figure counts for: the weights with the least error among those that add up to 1.

        A figure whose weight would be negative counts for nothing: more points or goals must never lower the estimate.
        """
        errs = tactics * self.share(kind)
        error = [[self.luck[a][b] * size + (errs * self.misfit[a] if a == b else 0.) for b in range(self.count)] for a in range(self.count)]
        for first in range(self.count - 1):
            used = range(first, self.count)
            solved = _solve([[error[a][b] for b in used] for a in used])
            if min(solved) >= 0:
                whole = math.fsum(solved)
                return [0.] * first + [value / whole for value in solved]
        return [0.] * (self.count - 1) + [1.]

    def luck_of(self, weight):
        """Variance of one match's weighted figure."""
        return math.fsum(x * y * self.luck[a][b] for a, x in enumerate(weight) for b, y in enumerate(weight))

    def misfit_of(self, weight, tactics=2, kind=None):
        """Variance of a weighted gap that more matches do not lower."""
        return tactics * self.share(kind) * math.fsum(w * w * miss for w, miss in zip(weight, self.misfit))

    def error(self, variance, below, gap, weight, uneven, tactics=2, kind=None, usual=None):
        """(variance, degrees of freedom) of a gap with what the figures themselves miss.

        ``variance``: from the spread of the matches; ``below``: the sum of its squared parts, each divided by its
        matches + 1; ``gap``: 0 for a test of no gap; ``uneven``: the share of conditions between unequal teams;
        ``usual``: the variance to expect of so many matches. The freedom then follows from that: a few matches that
        happen to be alike are no reason to trust their spread more.
        """
        leaning = math.fsum(w for w, scaled in zip(weight, self.scaled) if scaled)
        other = (self.misfit_of(weight, tactics, kind)
                 + (gap * leaning) ** 2 * (self.worth_error[0] ** 2 + (uneven * self.worth_error[1]) ** 2))
        parts = (variance, max(1., variance * variance / below - 2) if below else 1e6), (other, self.freedom)
        total = variance + other
        if usual and total:
            parts = (usual, parts[0][1]), parts[1]
        return total, math.fsum(part for part, _ in parts) ** 2 / math.fsum(part * part / free for part, free in parts) if total else 1e6

    # One tactic
    #
    # The same estimate as the level of one tactic: the points of both teams divided by two, plus half the gap to its
    # opponents, by the three figures and the weights for a gap between two tactics with as many matches each.
    # For even teams only: in a favourite's or an underdog's matches it misses the points a tactic really wins by .1 to .3.

    def calm_half(self, goals, conceded, xg, conceded_xg, shots, conceded_shots, on_target, conceded_on_target):
        """Half the gap in the calm score of one match. Seen from the other team it is the same with the other sign."""
        return (self.work_out(goals, conceded, xg, conceded_xg, shots, conceded_shots, on_target, conceded_on_target)[-1]
                - self.work_out(conceded, goals, conceded_xg, xg, conceded_shots, shots, conceded_on_target, on_target)[-1]) / 2

    def _halves(self, goals, conceded):
        """(points of both teams divided by two, half the gap in points, half the gap in the goal score) of one match."""
        # The chances, here 0, change the calm score only.
        (own, scored), (other, against) = (self.work_out(*score, *[0.] * 6)[:2] for score in ((goals, conceded), (conceded, goals)))
        return (own + other) / 2, (own - other) / 2, (scored - against) / 2

    def of_one(self, matches, middle, gaps):
        """Estimated points per match of one tactic between even teams, or None with too few matches.

        Averages over its matches: ``middle`` and ``gaps`` as from halves(), with calm_half() as the last gap.
        """
        if matches < self.least:
            return None
        return min(3., max(0., middle + math.fsum(map(mul, self.weights(2 / matches), gaps))))

    def error_of_one(self, variance, freedom, half, weight):
        """(variance, degrees of freedom) of of_one() with what the scores themselves miss, as in error().

        ``half``: the estimated level over the middle; ``variance`` and ``freedom``: from the spread of the matches.
        """
        leaning = math.fsum(w for w, scaled in zip(weight, self.scaled) if scaled)
        other = self.misfit_of(weight, 1) + (half * leaning * self.worth_error[0]) ** 2
        total = variance + other
        return total, total * total / (variance * variance / freedom + other * other / self.freedom)

    # Gaps between whole tactics

    def summary(self, rows, quality='even'):
        """(matches, means, covariances) of the measures() of one tactic's matches in one condition, ready for of_pair."""
        scale = self.factors(quality)
        count, means, spread = moments(rows)
        return (count, [x * mean for x, mean in zip(scale, means)],
                [[x * y * value / max(1, count - 1) for y, value in zip(scale, row)] for x, row in zip(scale, spread)])

    def _estimate(self, parts, size, uneven, chance):
        """[gap, low, high] from independent parts (share, matches, means, covariances), or None with too few matches."""
        if 2 / size < self.least - 1e-6:    # exactly that many matches can come out a rounding error lower
            return None
        weight = self.weights(size)
        used = [a for a in range(self.count) if weight[a]]
        gap = variance = below = 0.
        for share, count, means, spread in parts:
            gap += share * math.fsum(weight[a] * means[a] for a in used)
            part = share * share * math.fsum(weight[a] * weight[b] * spread[a][b] for a in used for b in used) / count
            variance += part
            below += part * part / (count + 1)
        total, freedom = self.error(variance, below, gap, weight, uneven)
        reach = critical(chance, round(freedom, 1)) * math.sqrt(total)
        return [round(value, 4) for value in (gap, gap - reach, gap + reach)]

    def of_pair(self, first, second, chance=.025):
        """[gap, low, high] per match, the second tactic minus the first, or None with too few matches or other conditions.

        ``first``, ``second``: {(opponent, venue, quality): summary}. Conditions count equally, however many matches each has.
        """
        if not first or set(first) != set(second) or any(one[key][0] < 2 for one in (first, second) for key in one):
            return None
        share = 1 / len(first)
        return self._estimate([(sign * share, *one[key]) for key in first for sign, one in ((-1, first), (1, second))],
                              math.fsum(share * share / one[key][0] for one in (first, second) for key in first),
                              share * sum(key[2] != 'even' for key in first), chance)

    def of_pairs(self, pairs, chance=.025):
        """The same for matches played in pairs, each with the same opponent and seed: what they share drops out.

        ``pairs``: {(venue, quality): [(measures of the first tactic, measures of the second)]}. Qualities count equally,
        and so does every pair of one quality. Any part of the matches can be given. A quality that is not known counts
        as even teams, with the larger error of unequal ones.
        """
        if not pairs or any(len(rows) < 2 for rows in pairs.values()):
            return None
        of_quality = {quality: sum(len(rows) for (_, other), rows in pairs.items() if other == quality) for _, quality in pairs}
        parts = [(len(rows) / of_quality[quality] / len(of_quality), *self.summary([tuple(b - a for a, b in zip(*pair)) for pair in rows], quality))
                 for (_, quality), rows in pairs.items()]
        return self._estimate(parts, math.fsum(2 * share * share / count for share, count, *_ in parts),
                              sum(quality != 'even' for quality in of_quality) / len(of_quality), chance)

    def contradicted(self, first, second, chance=.025):
        """Whether the points really won speak against the estimate by more than luck explains; None where there is no estimate.

        The gap in points won is compared with the estimate from the same matches. They share most of their luck, so it is
        the luck and the misfit of their difference that count. Against the estimate: towards 0 and beyond it. If the
        estimate is right, this is said with the given chance, also of a proof that ended because of its estimate.
        """
        estimate = self.of_pair(first, second)
        if estimate is None:
            return None
        share = 1 / len(first)
        weight = self.weights(math.fsum(share * share / one[key][0] for one in (first, second) for key in first))
        short = [weight[0] - 1, *weight[1:]]     # the estimate minus the points won
        gap = variance = below = 0.
        for sign, one in ((-1, first), (1, second)):
            for count, means, spread in one.values():
                gap += sign * share * math.fsum(map(mul, short, means))
                part = share * share * math.fsum(x * y * spread[a][b] for a, x in enumerate(short) for b, y in enumerate(short)) / count
                variance += part
                below += part * part / (count + 1)
        uneven = share * sum(quality != 'even' for _, _, quality in first)
        other = (self.misfit_of(short)
                 + (estimate[0] * (1 - weight[0])) ** 2 * (self.worth_error[0] ** 2 + (uneven * self.worth_error[1]) ** 2))
        total, free = variance + other, max(1., variance * variance / below - 2) if below else 1e6
        freedom = total * total / (variance * variance / free + other * other / self.freedom)
        return math.copysign(gap, gap * estimate[0]) > critical(chance, round(freedom, 1)) * math.sqrt(total)

    # Changes tested in a lab

    def of_cells(self, cells, kind=None, uneven=0., freedom=None):
        """The effect in a contrast of tactics played on matches of their own.

        ``cells``: (sign, matches, means, covariances, degrees of freedom) of each tactic; ``freedom``: that of the
        spread if all tactics share one.
        """
        size = math.fsum(1 / count for _, count, *_ in cells)
        weight = self.weights(size, len(cells), kind)
        gap = math.fsum(sign * w * mean for sign, _, means, *_ in cells for w, mean in zip(weight, means))
        parts = [(math.fsum(x * y * spread[a][b] for a, x in enumerate(weight) for b, y in enumerate(weight)) / count, free)
                 for _, count, _, spread, free in cells]
        variance = sum(part for part, _ in parts)
        below = variance ** 2 / freedom if freedom else sum(part ** 2 / free for part, free in parts if part)
        return Effect(self, gap, variance, below, weight, size, len(cells), kind, uneven)

    def of_changes(self, changes, matches, kind=None, uneven=0.):
        """The effect from matched matches. ``changes``: one row of figures for each independent group of matches, see
        average_change(); ``matches``: how many each of the two tactics played in all of them.

        Fewer than two groups, or groups that are all the same, have no spread: then there is no chance ``p`` and no range,
        unless nothing changed at all.
        """
        count, means, spread = moments(changes)
        weight = self.weights(2 / matches, 2, kind)
        gap = math.fsum(w * mean for w, mean in zip(weight, means))
        variance = math.fsum(x * y * spread[a][b] for a, x in enumerate(weight) for b, y in enumerate(weight)) / max(1, count - 1) / count
        variance = variance if variance > 1e-18 / count else 0.
        effect = Effect(self, gap, variance, variance ** 2 / max(1, count - 1), weight, 2 / matches, 2, kind, uneven, few=True)
        if count > 1 and not any(means) and not variance:
            effect.p = 1.
        return effect

    # Plans. ``scale``: the luck of a match as a multiple of what the figures expect.

    def usual(self, size, qualities=('even',)):
        """(variance, the part of it that more matches do not lower) of an estimated gap near 0."""
        weight, luck = self.weights(size), 0.
        for quality in qualities:
            luck += self.luck_of([value * factor for value, factor in zip(weight, self.factors(quality))]) / len(qualities)
        misfit = self.misfit_of(weight)
        return size * luck + misfit, misfit

    def _reach(self, tactics, kind):
        """[(log of matches, luck of one match, misfit)] with the weights for so many matches, in steps of 2%."""
        rows = []
        for step in range(-1, math.ceil(math.log(MOST) / .02) + 1):
            weight = self.weights(math.exp(-.02 * step), tactics, kind)
            rows.append((.02 * step, self.luck_of(weight), self.misfit_of(weight, tactics, kind)))
        return rows

    def precision(self, matches, tactics=2, kind=None, scale=1.):
        """1 / variance of an effect after so many matches."""
        if not self.errs or matches < 1:
            return matches / (self.luck[-1][-1] * scale)
        rows = self._reach(tactics, kind)
        at = min(math.log(matches) / .02 + 1, len(rows) - 1.000001)
        (_, luck, misfit), (_, more, missed) = rows[int(at)], rows[int(at) + 1]
        part = at % 1
        return 1 / (scale * (luck + part * (more - luck)) / matches + misfit + part * (missed - misfit))

    def matches(self, precision, tactics=2, kind=None, scale=1.):
        """Matches with which an effect is known that well; MOST where no number of matches is enough."""
        if not self.errs or precision <= 1 / (self.luck[-1][-1] * scale):
            return precision * (self.luck[-1][-1] * scale)
        return math.exp(_rising(lambda at: self.precision(math.exp(at), tactics, kind, scale) >= precision, 0., math.log(MOST), 1e-7))

    def needed(self, effect, score, tactics=2, kind=None, scale=1.):
        """The precision at which a true effect of this size has this normal score on average, at most that of MOST matches.

        The error of the figures is itself known from few tactics only, so a score counts for less where it has a part.
        """
        if not self.errs:
            return (score / effect) ** 2

        def enough(at):
            rows = self._reach(tactics, kind)
            precision = self.precision(math.exp(at), tactics, kind, scale)
            misfit = rows[min(int(at / .02 + 1), len(rows) - 1)][2]
            return normal_score(effect * math.sqrt(precision), self.freedom / (misfit * precision) ** 2 if misfit else math.inf) >= score
        return self.precision(math.exp(_rising(enough, 0., math.log(MOST), 1e-7)), tactics, kind, scale)

    def usual_range(self, matches, quality='even'):
        """Half the 95% range to expect of a small gap with so many matches per tactic, before any is played."""
        weight = self.weights(2 / matches)
        variance = self.luck_of([value * factor for value, factor in zip(weight, self.factors(quality))]) * 2 / matches
        total, freedom = self.error(variance, variance * variance / (2 * matches), 0., weight, 0.)
        return critical(.025, round(freedom, 1)) * math.sqrt(total)

    def usual_ranges(self):
        """{quality: [(matches, usual range)]} for the page, which reads off what lies between two sizes."""
        sizes = [round(self.least * 2 ** (step / 2)) for step in range(23)]
        return {quality: [(size, round(self.usual_range(size, quality), 4)) for size in sizes] for quality in self.quality}

    def usual_reach(self, size, qualities=('even',), chance=.025):
        """How far a range usually reaches to each side of the estimate."""
        variance, misfit = self.usual(size, qualities)
        return critical(chance, round(self.freedom * (variance / misfit) ** 2, 1) if misfit else 1e6) * math.sqrt(variance)

    def _looks(self, matches, qualities=('even',), chance=.025):
        """One-sided chance for each look at the same two tactics, after so many matches of each, so that all looks
        together are wrong with ``chance``.

        What a look adds to the one before is independent of it, because every estimate has the least error of its
        matches. A share t of what is known at the end is given t x t of the chance. The chance of leaving the limits
        follows by adding up over a grid, from look to look.
        """
        known = [1 / self.usual(2 / count, qualities)[0] for count in matches]
        steps, found, spent, before = 120, [], 0., None
        for number, value in enumerate(known):
            add, spent = chance * (value / known[-1]) ** 2 - spent, chance * (value / known[-1]) ** 2
            width = math.sqrt(value - (known[number - 1] if number else 0.))

            def beyond(limit):
                edge = limit * math.sqrt(value)
                return math.fsum(weight * math.erfc((edge - at) / width / math.sqrt(2)) / 2 for at, weight in before or [(0., 1.)])
            low, high = 0., 10.
            while high - low > 1e-7:
                middle = (low + high) / 2
                low, high = (middle, high) if beyond(middle) > add else (low, middle)
            found.append(math.erfc(high / math.sqrt(2)) / 2)
            bottom, top = -7 * math.sqrt(value), high * math.sqrt(value)
            step, after = (top - bottom) / steps, []
            for place in range(steps + 1):
                at = bottom + place * step
                density = math.fsum(weight * math.exp(-((at - one) / width) ** 2 / 2) for one, weight in before or [(0., 1.)])
                after.append((at, density / width / math.sqrt(2 * math.pi) * step * (.5 if place in (0, steps) else 1.)))
            before = after
        return tuple(found)


class Effect:
    """What the matches say about one change.

    ``gap``: points per match. ``error`` and ``freedom``: standard error of a test of no effect, with the luck of the
    matches and what the figures miss. ``score``: the gap over that error, as a normal score. ``low``, ``high``: the 95%
    range. ``unit``: what one normal score is worth in that range, which is gap +/- 1.96 x unit; ``step``: the same in the
    test. ``luck``: the luck of these matches as a multiple of what the measure expects; ``luck_freedom``: the degrees of freedom it is known with.
    """

    def __init__(self, measure, gap, variance, below, weight, size, tactics, kind, uneven, few=False):
        self.luck_freedom = variance * variance / below if below else 0.
        below = variance * variance / (self.luck_freedom + 2) if below else 0.    # the freedom itself is known here
        self.expected = measure.luck_of(weight)
        usual = self.expected * size if few else None
        total, self.freedom = measure.error(variance, below, 0., weight, uneven, tactics, kind, usual) if variance else (0., 0.)
        self.gap, self.error, self.size, self.weight, self.variance = gap, math.sqrt(total), size, weight, variance
        self.misfit = measure.misfit_of(weight, tactics, kind)
        self.score = normal_score(gap / self.error, self.freedom) if self.error else 0.
        self.p = t_test_p(gap / self.error, self.freedom) if self.error else None
        if measure.errs and self.error:
            # The range also holds the error of a large gap itself: how much a point of each score is worth.
            total, self.range_freedom = measure.error(variance, below, gap, weight, uneven, tactics, kind, usual)
            self.range_error = math.sqrt(total)
            self.unit, self.step = self.range_error * critical(.025, round(self.range_freedom, 1)) / NORMAL_RANGE, self.error
        else:
            self.range_error, self.range_freedom = self.error, self.freedom
            self.unit = self.step = abs(gap / self.score) if self.score else self.error
        self.low, self.high = gap - NORMAL_RANGE * self.unit, gap + NORMAL_RANGE * self.unit

    @property
    def luck(self):
        return self.variance / self.size / self.expected


NORMAL_RANGE = 1.959964    # a 95% range in standard errors, for a normal distribution


def average_change(pairs):
    """What the second of two matches has more of each figure, on average over ``pairs`` of them."""
    if isinstance(pairs[0][0], tuple):
        return tuple(math.fsum(b[at] - a[at] for a, b in pairs) / len(pairs) for at in range(len(pairs[0][0])))
    return math.fsum(b - a for a, b in pairs) / len(pairs)


def moments(rows):
    """(count, means, sums of squares and products around them) of rows of figures; a row can be a plain number."""
    count, means, offs = len(rows), [], []
    for column in zip(*rows) if isinstance(rows[0], tuple) else (rows,):
        mean = math.fsum(column) / count
        means.append(mean)
        offs.append([value - mean for value in column])
    spread = [[0.] * len(offs) for _ in offs]
    for a, x in enumerate(offs):
        for b in range(a + 1):
            spread[a][b] = spread[b][a] = math.fsum(map(mul, x, offs[b]))
    return count, means, spread


def _rising(enough, low, high, close):
    """Where ``enough`` becomes true between low and high; high where it never does."""
    while high - low > close:
        middle = (low + high) / 2
        low, high = (low, middle) if enough(middle) else (middle, high)
    return high


# The measure in use, and those of saved experiments ------------------------------------

@lru_cache(64)
def _made(text):
    return Measure(json.loads(text))


def made(figures):
    """The measure of such figures, the same object each time."""
    return _made(json.dumps(figures, sort_keys=True))


def now():
    """The measure new experiments are planned with."""
    return made(FIGURES)


def stored(settings):
    """The measure an experiment was planned with: the figures it saved, or what it was judged by before it saved any."""
    if settings.get('figures'):
        return made(settings['figures'])
    if 'target' in settings or 'cases' in settings:    # a lab: the others have stood on all figures from the start
        return made(CALM_ALONE if settings.get('measure') == 'points' else XG_ALONE)
    return made(WITHOUT_LEANS)


def for_page():
    """What the page needs of the measure in use: the matches per tactic it needs at least, half the 95% range it usually has
    between two tactics, and half that of net xG for every smaller number of matches. For the text on the weights: from how
    many matches the calm score counts less than half, and from how many the points join in, to the hundred."""
    measure = now()
    sizes = range(100, 100000, 10)
    return dict(least=measure.least, ranges=measure.usual_ranges(),
                half=round(next((size for size in sizes if measure.weights(2 / size)[-1] < .5), 0), -2),
                joined=round(next((size for size in sizes if measure.weights(2 / size)[0] > 0), 0), -2),
                xg=[round(NORMAL_RANGE * WHOLE_XG * math.sqrt(2 / max(1, count)), 4) for count in range(measure.least)])


def saved():
    """What a new experiment keeps of the measure, as it is read back from its file."""
    return json.loads(json.dumps(FIGURES))
