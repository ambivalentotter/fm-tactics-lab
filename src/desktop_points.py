"""Estimated gap in points per match between two tactics, from the matches both played. Method 3.

Points are what counts, but the points of one match are mostly luck. Three figures are taken from each match, all
on the same scale, points:

1. The points themselves: 3, 1 or 0.
2. The goal score: the points a match with so many goals would bring on average if it were played again and again.
   A win by five counts a little more than a win by one, a lucky 1-0 a little less than a clear one.
3. The calm score: the same from the chances instead of the goals. Chances are the xG, corrected by what the game
   shows in every kind of tactic: many weak shots bring fewer goals than their xG says, shots on target more.
   It has the least luck, but some tactics earn a little more or less than it says (MISFIT).

The estimate is the weighted average of the three gaps with the least error. With few matches it is the calm score
alone, with more the goal score joins in, with very many the points. The weights depend on the number of matches
only, never on the results.

It describes matches that were played. It says nothing about a change that was not.
"""
from functools import lru_cache
from operator import mul
import math

# Fixed on 1 January 2027 from all matches played until then; nothing is fitted while the app runs.
METHOD = 3
CHANCES = 1., -.09, .17            # goals a team's chances are worth: xG, shots, shots on target
CALM = .4, .1                      # expected goals of the calm score: share of the chances, share of the goals
GOALS = .8                         # expected goals of the goal score: share of the goals
WORTH = 1.454, 1.327               # points per point of the calm score and of the goal score, even teams
QUALITY = {'even': 1., 'underdog': .75, 'favourite': .85}   # between unequal teams the same gap in play brings fewer points
WORTH_ERROR = .03, .1              # standard error of these as a share of a gap: even teams, unequal teams
MISFIT = 0., .0001, .00065         # variance of what points, goal score and calm score miss for one tactic
FREEDOM = 12                       # degrees of freedom behind MISFIT and WORTH_ERROR
LUCK = ((1.552, 1.170, .607),      # covariance of points, goal score and calm score in one match, in points
        (1.170, 1.073, .579),
        (.607, .579, .496))
LEAST = 100                        # matches per tactic; with fewer the method was not checked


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


@lru_cache(4096)
def _goal_score(goals, conceded):
    return WORTH[1] * _replayed(GOALS * goals, GOALS * conceded)


@lru_cache(1 << 18)    # a run's table is worked out again and again from the same matches
def measures(goals, conceded, xg, conceded_xg, shots, conceded_shots, on_target, conceded_on_target):
    """(points, goal score, calm score) of one match between even teams, seen from the tested side."""
    (a, b, c), (chance, scored) = CHANCES, CALM
    ours = chance * max(.05, a * xg + b * shots + c * on_target) + scored * goals
    theirs = chance * max(.05, a * conceded_xg + b * conceded_shots + c * conceded_on_target) + scored * conceded
    return 3. if goals > conceded else float(goals == conceded), _goal_score(goals, conceded), WORTH[0] * _replayed(ours, theirs)


def weights(size):
    """What points, goal score and calm score count for. ``size``: 1 / matches of one tactic + 1 / matches of the other.

    The weights with the least error among those that add up to 1. A figure whose weight would be negative counts for
    nothing: more points or goals must never lower the estimate.
    """
    error = [[LUCK[a][b] * size + (2 * MISFIT[a] if a == b else 0.) for b in range(3)] for a in range(3)]
    for used in ((0, 1, 2), (1, 2)):
        solved = _solve([[error[a][b] for b in used] for a in used])
        if min(solved) >= 0:
            whole = math.fsum(solved)
            return [solved[used.index(a)] / whole if a in used else 0. for a in range(3)]
    return [0., 0., 1.]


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


def summary(rows, quality='even'):
    """(matches, means, covariances) of the measures() of one tactic's matches in one condition, ready for of_pair."""
    count, factor = len(rows), QUALITY[quality]
    scale, columns = (1., factor, factor), []
    for a, column in enumerate(zip(*rows)):
        mean = math.fsum(column) / count
        columns.append((mean, [scale[a] * (value - mean) for value in column]))
    spread = [[0.] * 3 for _ in range(3)]
    for a in range(3):
        for b in range(a + 1):
            spread[a][b] = spread[b][a] = sum(map(mul, columns[a][1], columns[b][1])) / max(1, count - 1)
    return count, [x * mean for x, (mean, _) in zip(scale, columns)], spread


def error(variance, below, gap, weight, uneven):
    """(variance, degrees of freedom) of a gap with what the scores themselves miss.

    ``variance``: from the spread of the matches; ``below``: the sum of its squared parts, each divided by its matches + 1;
    ``uneven``: the share of conditions between unequal teams.
    """
    leaning = 1 - weight[0]
    other = (2 * math.fsum(w * w * miss for w, miss in zip(weight, MISFIT))
             + (gap * leaning) ** 2 * (WORTH_ERROR[0] ** 2 + (uneven * WORTH_ERROR[1]) ** 2))
    parts = (variance, max(1., variance * variance / below - 2) if below else 1e6), (other, FREEDOM)
    total = variance + other
    return total, total * total / math.fsum(part * part / free for part, free in parts)


def _estimate(parts, size, uneven, chance):
    """[gap, low, high] from independent parts (share, matches, means, covariances), or None with too few matches."""
    if 2 / size < LEAST - 1e-6:    # exactly LEAST matches can come out a rounding error lower
        return None
    weight = weights(size)
    used = [a for a in range(3) if weight[a]]
    gap = variance = below = 0.
    for share, count, means, spread in parts:
        gap += share * math.fsum(weight[a] * means[a] for a in used)
        part = share * share * math.fsum(weight[a] * weight[b] * spread[a][b] for a in used for b in used) / count
        variance += part
        below += part * part / (count + 1)
    total, freedom = error(variance, below, gap, weight, uneven)
    reach = critical(chance, round(freedom, 1)) * math.sqrt(total)
    return [round(value, 4) for value in (gap, gap - reach, gap + reach)]


def of_pair(first, second, chance=.025):
    """[gap, low, high] per match, the second tactic minus the first, or None with too few matches or other conditions.

    ``first``, ``second``: {(opponent, venue, quality): summary}. Conditions count equally, however many matches each has.
    """
    if not first or set(first) != set(second) or any(one[key][0] < 2 for one in (first, second) for key in one):
        return None
    share = 1 / len(first)
    return _estimate([(sign * share, *one[key]) for key in first for sign, one in ((-1, first), (1, second))],
                     math.fsum(share * share / one[key][0] for one in (first, second) for key in first),
                     share * sum(key[2] != 'even' for key in first), chance)


def of_pairs(pairs, chance=.025):
    """The same for matches played in pairs, each with the same opponent and seed: what they share drops out.

    ``pairs``: {(venue, quality): [(measures of the first tactic, measures of the second)]}. Qualities count equally,
    and so does every pair of one quality. Any part of the matches can be given. A quality that is not known counts
    as even teams, with the larger error of unequal ones.
    """
    if not pairs or any(len(rows) < 2 for rows in pairs.values()):
        return None
    of_quality = {quality: sum(len(rows) for (_, other), rows in pairs.items() if other == quality) for _, quality in pairs}
    parts = [(len(rows) / of_quality[quality] / len(of_quality), *summary([tuple(b - a for a, b in zip(*pair)) for pair in rows],
             quality if quality in QUALITY else 'even')) for (_, quality), rows in pairs.items()]
    return _estimate(parts, math.fsum(2 * share * share / count for share, count, *_ in parts),
                     sum(quality != 'even' for quality in of_quality) / len(of_quality), chance)


def usual_range(matches, quality='even'):
    """Half the 95% range to expect of a small gap with so many matches per tactic, before any is played."""
    weight = weights(2 / matches)
    scaled = [w * (QUALITY[quality] if a else 1.) for a, w in enumerate(weight)]
    variance = math.fsum(scaled[a] * scaled[b] * LUCK[a][b] for a in range(3) for b in range(3)) * 2 / matches
    total, freedom = error(variance, variance * variance / (2 * matches), 0., weight, 0.)
    return critical(.025, round(freedom, 1)) * math.sqrt(total)


def usual_ranges():
    """{quality: [(matches, usual range)]} for the page, which reads off what lies between two sizes."""
    sizes = [round(LEAST * 2 ** (step / 2)) for step in range(23)]
    return {quality: [(size, round(usual_range(size, quality), 4)) for size in sizes] for quality in QUALITY}


# One tactic ---------------------------------------------------------------------------
# The same estimate as the level of one tactic: the points of both teams divided by two, plus half the gap to its
# opponents, by the three measures and the weights for a gap between two tactics with as many matches each.
# For even teams only: in a favourite's or an underdog's matches it misses the points a tactic really wins by .1 to .3.

def calm_half(goals, conceded, xg, conceded_xg, shots, conceded_shots, on_target, conceded_on_target):
    """Half the gap in the calm score of one match. Seen from the other team it is the same with the other sign."""
    measured = measures.__wrapped__   # each match is asked for once
    return (measured(goals, conceded, xg, conceded_xg, shots, conceded_shots, on_target, conceded_on_target)[2]
            - measured(conceded, goals, conceded_xg, xg, conceded_shots, shots, conceded_on_target, on_target)[2]) / 2


@lru_cache(4096)
def halves(goals, conceded):
    """(points of both teams divided by two, half the gap in points, half the gap in the goal score) of one match."""
    own, other = (3. if a > b else float(a == b) for a, b in ((goals, conceded), (conceded, goals)))
    return (own + other) / 2, (own - other) / 2, (_goal_score(goals, conceded) - _goal_score(conceded, goals)) / 2


def of_one(matches, middle, gaps):
    """Estimated points per match of one tactic between even teams, or None with too few matches.

    Averages over its matches: ``middle`` and ``gaps`` as from halves(), with calm_half() as the last gap.
    """
    if matches < LEAST:
        return None
    return min(3., max(0., middle + math.fsum(w * gap for w, gap in zip(weights(2 / matches), gaps))))


def error_of_one(variance, freedom, half, weight):
    """(variance, degrees of freedom) of of_one() with what the scores themselves miss, as in error().

    ``half``: the estimated level over the middle; ``variance`` and ``freedom``: from the spread of the matches.
    """
    other = math.fsum(w * w * miss for w, miss in zip(weight, MISFIT)) + (half * (1 - weight[0]) * WORTH_ERROR[0]) ** 2
    total = variance + other
    return total, total * total / (variance * variance / freedom + other * other / FREEDOM)


# Proofs ------------------------------------------------------------------------------

def contradicted(first, second, chance=.025):
    """Whether the points really won speak against the estimate by more than luck explains; None where there is no estimate.

    The gap in points won is compared with the estimate from the same matches. They share most of their luck, so it is
    the luck and the misfit of their difference that count. Against the estimate: towards 0 and beyond it. If the
    estimate is right, this is said with the given chance, also of a proof that ended because of its estimate.
    """
    estimate = of_pair(first, second)
    if estimate is None:
        return None
    share = 1 / len(first)
    weight = weights(math.fsum(share * share / one[key][0] for one in (first, second) for key in first))
    short = [weight[0] - 1, weight[1], weight[2]]     # the estimate minus the points won
    gap = variance = below = 0.
    for sign, one in ((-1, first), (1, second)):
        for count, means, spread in one.values():
            gap += sign * share * math.fsum(map(mul, short, means))
            part = share * share * math.fsum(short[a] * short[b] * spread[a][b] for a in range(3) for b in range(3)) / count
            variance += part
            below += part * part / (count + 1)
    uneven = share * sum(quality != 'even' for _, _, quality in first)
    other = (2 * math.fsum(w * w * miss for w, miss in zip(short, MISFIT))
             + (estimate[0] * (1 - weight[0])) ** 2 * (WORTH_ERROR[0] ** 2 + (uneven * WORTH_ERROR[1]) ** 2))
    total, free = variance + other, max(1., variance * variance / below - 2) if below else 1e6
    freedom = total * total / (variance * variance / free + other * other / FREEDOM)
    return math.copysign(gap, gap * estimate[0]) > critical(chance, round(freedom, 1)) * math.sqrt(total)


def usual(size, qualities=('even',)):
    """(variance, the part of it that more matches do not lower) of an estimated gap near 0. ``size``: as in weights()."""
    weight, luck = weights(size), 0.
    for quality in qualities:
        scaled = [value * scale for value, scale in zip(weight, (1., QUALITY[quality], QUALITY[quality]))]
        luck += math.fsum(scaled[a] * scaled[b] * LUCK[a][b] for a in range(3) for b in range(3)) / len(qualities)
    misfit = 2 * math.fsum(w * w * miss for w, miss in zip(weight, MISFIT))
    return size * luck + misfit, misfit


def usual_reach(size, qualities=('even',), chance=.025):
    """How far a range usually reaches to each side of the estimate."""
    variance, misfit = usual(size, qualities)
    return critical(chance, round(FREEDOM * (variance / misfit) ** 2, 1)) * math.sqrt(variance)


@lru_cache(256)
def looks(matches, qualities=('even',), chance=.025):
    """One-sided chance for each look at the same two tactics, after so many matches of each, so that all looks
    together are wrong with ``chance``.

    What a look adds to the one before is independent of it, because every estimate has the least error of its
    matches. A share t of what is known at the end is given t x t of the chance. The chance of leaving the limits
    follows by adding up over a grid, from look to look.
    """
    known = [1 / usual(2 / count, qualities)[0] for count in matches]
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
