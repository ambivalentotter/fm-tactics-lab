"""Comparing several tactics against the same opponents.

Every tactic plays every opponent at every team quality and venue equally often. Such a combination is a
context; a tactic in a context is a cell. A tactic's figure is the average of its cells, so every opponent,
quality and venue counts alike, and its variance follows from the spread inside its cells.

When the tested tactics are also the opponents, both teams are equal and both venues are played, then
"i at home to j" is, to the last byte, also "j away to i". Such a match is played once and counts for both
tactics, the second time seen from the other side. So two figures can share matches; ``_spread`` allows for
that. A tactic's net xG against itself is 0 by this symmetry.

Matches are the function of the settings: the numbered matches of each cell, as many as the tactic that
needs most of them. A pause, a crash and a restart continue the same list. Matches of different tactics have
different seeds, because equal seeds do not make them alike (correlation .02 to .03).

Tactics are judged by the estimated points gap (desktop_points.py) once each has the matches that needs, before
that by their net xG.

With ``drop``, tactics clearly behind the best one leave after a quarter and after half of the matches. What
they would have played goes to the others, so the number of matches stays the same.

Without ``drop`` from the start, this can be switched on and off again while matches are played (``switch``). The
looks and the matches they judge are the same; looks that were passed meanwhile are left out, except the last one.
What a tactic no longer plays is then not played at all: if it went to the others, the moment of switching would
decide how long they are tested, and a moment chosen by the results so far makes wrong verdicts more frequent. So
the final verdict is that of a comparison without early leaving and keeps its limit. Each look gets EARLY, and no
matches can be added afterwards, because nothing is left of the allowed error.
"""
import hashlib
import json
from operator import mul
import math
import threading

import desktop_points as points

VERSION = 1
SWITCHED = 2        # ``drop`` was switched on during play; earlier versions of the app must not continue it
MOST = 48           # tactics in one comparison
LEAST = 2           # matches per cell, so that each has a spread
SURE = .05          # chance that any tactic is called behind one that is no better, all tactics and looks together
FIRST = .8          # the part of it for the matches first planned; more matches share the rest
EARLY = .1          # the part of it for each look (at most two) when early leaving was switched on during play
SEEDS = 1 << 32
COLUMNS = ('matches', 'net', 'variance', 'freedom', 'xg', 'xga', 'gf', 'ga', 'points')


# Matches ---------------------------------------------------------------------

class Layout:
    """Which cells there are and which tactics each one's matches count for."""

    def __init__(self, settings):
        self.tactics, self.contexts = len(settings['tactics']), len(settings['contexts'])
        twins = {}
        if settings.get('shared'):
            contexts = settings['contexts']
            # Contexts of equal teams against a tested tactic, by that tactic and the venue.
            even = {(settings['opponent_tactics'][row['entry']], row['reverse']): index for index, row in enumerate(contexts)
                    if row.get('matchup') == 'even' and settings['opponent_tactics'][row['entry']] is not None}
            for (other, reverse), context in even.items():
                # Away at the other tactic is played as the other tactic at home to this one.
                for tactic in range(self.tactics) if reverse else ():
                    if (tactic, 0) in even:
                        twins[tactic, context] = other, even[tactic, 0]
        # A cell is named by its number tactic * contexts + context; that also numbers its seeds.
        self.played = {}
        for tactic in range(self.tactics):
            for context in range(self.contexts):
                home = twins.get((tactic, context), (tactic, context))
                self.played.setdefault(home[0] * self.contexts + home[1], []).append((tactic, context, home != (tactic, context)))
        self.cells = self.tactics * self.contexts
        self.latest = None, None    # number of matches in the last table and its Cells, for ``split``
        self.cell = {(tactic, context): cell for cell, credits in self.played.items() for tactic, context, _ in credits}

    def targets(self, each):
        """Matches of each cell when tactic i needs each[i] in all of its cells."""
        return {cell: max(each[tactic] for tactic, _, _ in credits) for cell, credits in self.played.items()}


_LAYOUTS, _LOCK = {}, threading.Lock()


def layout(settings):
    with _LOCK:
        kept = _LAYOUTS.get(id(settings))
        if not kept or kept[0] is not settings:
            while len(_LAYOUTS) >= 4:
                del _LAYOUTS[next(iter(_LAYOUTS))]
            kept = _LAYOUTS[id(settings)] = settings, Layout(settings)
        return kept[1]


def label(settings, cell):
    tactic, context = divmod(cell, len(settings['contexts']))
    return f'M{tactic:02d}-{context:03d}'


def parse_label(settings, text):
    tactic, _, context = text[1:].partition('-')
    if text[:1] != 'M' or not (tactic.isdigit() and context.isdigit()):
        raise ValueError(f'{text} is not a match of this comparison')
    tactic, context = int(tactic), int(context)
    if tactic >= len(settings['tactics']) or context >= len(settings['contexts']):
        raise ValueError(f'{text} is not a match of this comparison')
    return tactic, context


def seed(settings, cell, number):
    return (settings['seed_start'] + (number * layout(settings).cells + cell) * settings['seed_step']) % SEEDS


def _result(run, side):
    """(net xG, xG, opponent's xG, goals, opponent's goals, the shots and shots on target of both) of one match."""
    teams, score = run['statistics']['teams'], run['result']['score']
    own, other = teams[side], teams[1 - side]
    xg, xga = float(own['xg']), float(other['xg'])
    if not math.isfinite(xg - xga):
        raise ValueError(f'match {run["variant"]} with seed {run["seed"]} has no valid xG')
    return (xg - xga, xg, xga, score[side], score[1 - side],
            tuple(team.get(name) for name in ('shots', 'shots_on_target') for team in (own, other)))


def _measures(measure, row, turned):
    """The figures of one match by ``measure``, for the other side if ``turned``."""
    _, xg, xga, goals, conceded, (shots, against, on_target, against_on_target) = row
    if turned:
        return measure.measures(conceded, goals, xga, xg, against, shots, against_on_target, on_target)
    return measure.measures(goals, conceded, xg, xga, shots, against, on_target, against_on_target)


def split_runs(settings, runs):
    """{cell: {number: result}}. Refuses a match that is not part of this comparison."""
    plan, inverse, found, known = layout(settings), pow(settings['seed_step'], -1, SEEDS), {}, {}
    for run in runs:
        if not run.get('verified'):
            continue
        name = run['variant']
        if name not in known:
            tactic, context = parse_label(settings, name)
            known[name] = tactic * plan.contexts + context, settings['contexts'][context]['side']
        cell, side = known[name]
        number, at = divmod((run['seed'] - settings['seed_start']) * inverse % SEEDS, plan.cells)
        if cell not in plan.played or at != cell:
            raise ValueError(f'match {name} with seed {run["seed"]} does not belong to this comparison')
        found.setdefault(cell, {})[number] = _result(run, side)
    return found


# Figures ---------------------------------------------------------------------

class Cells:
    """Averages and spread of each cell, from all of its matches or from the first ``limit[cell]``."""

    def __init__(self, settings, found, limit=None):
        self.layout, self.measure, self.scores = layout(settings), points.stored(settings), {}
        self.qualities = [row.get('matchup') for row in settings['contexts']]
        # What the calm score misses of each tactic for its team instructions, see desktop_points.
        self.leans = [self.measure.lean(entry.get('tactic', {}).get('instructions', {})) for entry in settings['tactics']]
        self.rows, self.matches = {}, {}
        for cell, matches in found.items():
            rows = [row for number, row in matches.items() if limit is None or number < limit[cell]]
            if rows:
                count = len(rows)
                means = [math.fsum(row[part] for row in rows) / count for part in range(5)]
                wins = [sum(3 if row[3] > row[4] else row[3] == row[4] for row in rows) / count,
                        sum(3 if row[4] > row[3] else row[3] == row[4] for row in rows) / count]
                self.matches[cell] = [row for row in rows if None not in row[5]]    # those without shots have no estimated points
                self.rows[cell] = (count, means, math.fsum((row[0] - means[0]) ** 2 for row in rows), wins)
        self.net = [[None] * self.layout.contexts for _ in range(self.layout.tactics)]
        for cell, credits in self.layout.played.items():
            if cell in self.rows:
                for tactic, context, turned in credits:
                    self.net[tactic][context] = cell, turned

    def spread(self, weights):
        """(variance, degrees of freedom) of a sum of cell averages, weights = {cell: weight}.

        A cell with one match has no spread of its own and takes the average of the others.
        """
        spreads = [(weight, *self.rows[cell][:1], self.rows[cell][2]) for cell, weight in weights.items() if weight]
        if not spreads:
            return 0., 1e6
        known = [(count - 1, squares) for _, count, squares in spreads if count > 1]
        if not known:
            return None, None
        usual = sum(squares for _, squares in known) / sum(df for df, _ in known)
        variance = below = 0.
        for weight, count, squares in spreads:
            part = weight * weight / count * (squares / (count - 1) if count > 1 else usual)
            variance += part
            if count > 1:
                # Satterthwaite's rule; part^2 is on average (df + 2) / df too large, which matters for small cells.
                below += part * part / (count + 1)
        # As the rule's ratio is itself an estimate, the 2 taken off keeps small experiments from claiming too much.
        return variance, max(1., variance * variance / below - 2) if below else 1e6

    def weights(self, tactic, contexts, scale=1., into=None):
        """What each cell's net xG adds to the tactic's average over the contexts."""
        into = {} if into is None else into
        for context in contexts:
            cell, turned = self.net[tactic][context]
            into[cell] = into.get(cell, 0.) + (-scale if turned else scale) / len(contexts)
        return into

    def judged(self, tactics, contexts, by_points=True):
        """What these tactics are judged by: ({tactic: value}, spread(a, b) of the difference, whether it is points).

        Estimated points when every tactic has enough matches in these contexts, otherwise net xG, as always without
        ``by_points``. All tactics get the weights of the two with the most matches, so that the differences add up
        whichever two are compared.
        """
        counts = [[len(self.matches[self.net[tactic][context][0]]) for context in contexts] for tactic in tactics]
        enough = min(map(min, counts)) > 1
        sizes = [math.fsum(1 / count for count in row) / len(contexts) ** 2 for row in counts] if enough else []
        if not by_points or not enough or max(sizes) * self.measure.least > 1 + 1e-9:
            return ({tactic: self.value(tactic, contexts) for tactic in tactics},
                    lambda a, b: self.spread(self.weights(b, contexts, -1., self.weights(a, contexts))), False)
        weight = tuple(self.measure.weights(sum(sorted(sizes)[:2])))
        scored = self._scored(weight)
        values = {tactic: math.fsum(scored[cell][1][turned] for cell, turned in (self.net[tactic][context] for context in contexts))
                  / len(contexts) for tactic in tactics}
        uneven = sum(self.qualities[context] != 'even' for context in contexts) / len(contexts)

        def spread(a, b):
            shares = {}
            for tactic, share in ((a, 1 / len(contexts)), (b, -1 / len(contexts))):
                for context in contexts:
                    cell, turned = self.net[tactic][context]
                    shares.setdefault(cell, [0., 0.])[turned] += share
            variance = below = 0.
            for cell, (own, other) in shares.items():
                count, _, (x, y, both) = scored[cell]
                part = (own * own * x + other * other * y + 2 * own * other * both) / count
                variance += part
                below += part * part / (count + 1)
            return self.measure.error(variance, below, values[a] - values[b], weight, uneven)
        return values, spread, True

    def _scored(self, weight):
        """{cell: (matches, averages, (variances, covariance))} of the points estimate of a match from its two sides."""
        if weight not in self.scores:
            found = {}
            for cell, rows in self.matches.items():
                if len(rows) < 2:
                    continue
                each = [w * factor for w, factor in zip(weight, self.measure.factors(self.qualities[cell % self.layout.contexts]))]
                count, sides = len(rows), {turned: self.leans[tactic] for tactic, _, turned in self.layout.played[cell]}
                means, offs = [0., 0.], [(), ()]    # the other side only where the match counts for both
                for turned, lean in sides.items():
                    values = [sum(map(mul, each, self.measure.leant(_measures(self.measure, row, turned), lean))) for row in rows]
                    means[turned] = math.fsum(values) / count
                    offs[turned] = [value - means[turned] for value in values]
                found[cell] = count, means, [sum(map(mul, offs[one], offs[two])) / (count - 1) for one, two in ((0, 0), (1, 1), (0, 1))]
            self.scores[weight] = found     # only when complete: several requests can ask for the same figures at once
        return self.scores[weight]

    def complete(self, tactic, contexts):
        return all(self.net[tactic][context] for context in contexts)

    def value(self, tactic, contexts):
        return math.fsum((-1 if turned else 1) * self.rows[cell][1][0]
                         for cell, turned in (self.net[tactic][context] for context in contexts)) / len(contexts)

    def figures(self, tactic, contexts):
        """One row of the results, in the order of COLUMNS, or None until every context has a match."""
        if not contexts or not self.complete(tactic, contexts):
            return None
        total, sums = 0, [0.] * 5
        for context in contexts:
            cell, turned = self.net[tactic][context]
            count, means, _, points = self.rows[cell]
            total += count
            own, other = (2, 1) if turned else (1, 2)
            for place, value in enumerate((means[own], means[other], means[own + 2], means[other + 2], points[turned])):
                sums[place] += value
        variance, freedom = self.spread(self.weights(tactic, contexts))
        return [total, _short(self.value(tactic, contexts)), _short(variance, 8), _short(freedom, 1),
                *(_short(value / len(contexts)) for value in sums)]


def _short(value, digits=4):
    return None if value is None else round(value, digits)


def _sure(rounds, look):
    """The part of SURE for one look.

    Every look adds its chance, and a user can ask for more matches as often as he likes. So the planned
    rounds share one part, and each later look takes half of what is then left.
    """
    return SURE * (FIRST / rounds if look <= rounds else (1 - FIRST) / 2 ** (look - rounds))


def _late(settings):
    """Whether early leaving was switched on during play, so that the plan has no looks of its own."""
    return 'looks' in settings and 'looks' not in settings['plan']


def _limit(settings, look):
    """The part of SURE for one look of this comparison."""
    if _late(settings):
        return SURE * (EARLY if look < _count(settings) else FIRST)
    return _sure(settings['plan']['rounds'], look)


def _shown(settings, look):
    """The same for the verdict on the page. Switching early leaving on does not change it."""
    return SURE * FIRST if _late(settings) else _limit(settings, look)


def _earlier(settings):
    """Whether this is a plan of version 17 that drops tactics. It is played to its end by the rules it began with:
    net xG, and the same limit for every tactic. They name the same tactics for the finished rounds as version 17 did."""
    return settings['drop'] and 'looks' not in settings['plan'] and not _late(settings)


def _behind(judged, tactics, sure, limit=None):
    """(leader, tactics clearly behind it, {tactic: one-sided chance its difference to the leader was tested with}).

    The clearest difference comes first. It is held to what the largest difference among so many equal tactics
    exceeds with the chance ``sure``; once it passes, the next is held to the same with one tactic less, and the
    first that fails ends it. So no tactic is called behind one that is no better more often than that.
    With ``limit`` every tactic is held to that alone.
    """
    values, spread, _ = judged
    leader, behind, chances = max(tactics, key=values.get), set(), {}
    found = []
    for tactic in tactics:
        if tactic != leader:
            variance, freedom = spread(leader, tactic)
            ahead = values[leader] - values[tactic]
            found.append((points.t_test_p(ahead / math.sqrt(variance), freedom) / 2 if variance else 1., tactic))
    if limit is not None:
        return leader, {tactic for chance, tactic in found if chance < limit}, {tactic: limit for _, tactic in found}
    passed = True
    for place, (chance, tactic) in enumerate(sorted(found)):
        if passed:
            left = len(tactics) - place
            limit = _strictest(sure, left)
            passed = chance < limit
        if passed:
            behind.add(tactic)
        chances[tactic] = limit
    return leader, behind, chances


def _alone(settings, sure):
    """The limit every tactic is held to by the rules of version 17; None for the later ones."""
    return min(sure / (len(settings['tactics']) - 1), .025) if _earlier(settings) else None


def _strictest(sure, tactics):
    """The one-sided chance the clearest difference among ``tactics`` is tested with."""
    return sure / (tactics * (tactics - 1))


def _estimates(table, judged, leader):
    """Adds the estimated points per match of every tactic, against the leader, if they are judged by points."""
    values, _, by_points = judged
    for tactic, row in enumerate(table['tactics']) if by_points else ():
        row['estimate'] = _short(values[tactic] - values[leader])


def _differences(judged, leader, chances):
    """What the page shows a difference from: variance and freedom of each, and how many standard errors wide the
    range to the leader is."""
    values, spread, _ = judged
    tactics = range(len(values))
    pairs = [[[_short(part, digits) for part, digits in zip(spread(a, b), (8, 1))] for b in range(a)] for a in tactics]
    freedom = [None if tactic == leader else pairs[max(tactic, leader)][min(tactic, leader)][1] for tactic in tactics]
    return dict(pairs=pairs, critical=[_short(points.critical(chances[tactic], value)) if value else None for tactic, value in enumerate(freedom)])


# Plan --------------------------------------------------------------------------

def _matches(settings, each):
    return sum(layout(settings).targets(each).values())


def _first(settings):
    """Matches per cell from which on estimated points judge, and dropping starts."""
    return max(LEAST, math.ceil(points.stored(settings).least / len(settings['contexts'])))


def looks(settings):
    """Matches per cell of a tactic at each look: a quarter and half of the plan, but not before ``_first``."""
    plan, first = settings['plan'], _first(settings)
    if 'looks' in plan:
        return plan['looks']
    if settings['drop'] and not _late(settings):    # plans of older versions do not name their looks
        return [plan['each'] // 4, plan['each'] // 2]
    return sorted({look for look in (max(first, plan['each'] // 4), plan['each'] // 2) if first <= look <= plan['each'] // 2})


def size(settings, matches):
    """Sets the plan: matches per tactic, rounded to whole cells. Returns what the form shows."""
    plan, enough, first = layout(settings), points.stored(settings).least, _first(settings)
    each = max(LEAST, round(matches / plan.contexts), first if matches >= enough else 0)
    settings['plan'] = dict(each=each, rounds=1)
    if settings['drop']:
        found = looks({**settings, 'drop': False})
        settings['plan'].update(rounds=len(found) + 1, looks=found)
    total = _matches(settings, [each] * plan.tactics)
    settings['plan']['total'] = total
    return dict(each=each, matches=each * plan.contexts, total=total, can_drop=each >= 2 * first, least=LEAST * plan.contexts, drop_least=2 * first * plan.contexts)


def _judged(settings):
    """The numbers of the looks that are judged; listed in the settings once ``drop`` was switched on during play."""
    return settings.get('looks', range(1, len(looks(settings)) + 1) if settings['drop'] else [])


def _count(settings):
    """Looks in all, the final verdict included."""
    return len(looks(settings)) + 1 if _late(settings) else settings['plan']['rounds']


def _full(settings, found, need):
    return all(len(found.get(cell, ())) >= target and all(n in found[cell] for n in range(target))
               for cell, target in layout(settings).targets(need).items() if target)


def _rounds(settings, found):
    """Replays the finished rounds. Returns (matches each tactic needs per cell, state, {tactic that left early: the
    one-sided chance it was tested with}, looks judged)."""
    plan, count, limits = settings['plan'], len(settings['tactics']), {}
    each, out, number, waiting, judged = [plan['each']] * count, {}, 1, False, []

    def needed(left):
        """Matches per cell of every tactic, when those still in need ``left``."""
        return [out[tactic][1] if tactic in out else left for tactic in range(count)]

    if settings['drop'] or 'looks' in settings:
        for number, look in enumerate(looks(settings), 1):
            if number not in _judged(settings):
                continue
            each = needed(look)
            if not _full(settings, found, each):
                waiting = True
                break
            cells, still = Cells(settings, found, layout(settings).targets(each)), [tactic for tactic in range(count) if tactic not in out]
            sure, scored = _limit(settings, number), cells.judged(still, range(len(settings['contexts'])), not _earlier(settings))
            _, behind, chances = _behind(scored, still, sure, _alone(settings, sure))
            judged.append(number)
            out.update({tactic: (number, each[tactic]) for tactic in behind})
            limits.update({tactic: chances[tactic] for tactic in behind})
            if len(out) == count - 1:
                break
        else:
            number, low, high = _count(settings), plan['each'] // 2, plan['total']
            if _late(settings):
                low = high = plan['each']
            # Otherwise the most each remaining tactic can play within the same total.
            while low < high:
                middle = (low + high + 1) // 2
                low, high = (middle, high) if _matches(settings, needed(middle)) <= plan['total'] else (low, middle - 1)
            each = needed(low)
    for part, more in enumerate(settings.get('more', []) if not waiting else [], 1):
        if not _full(settings, found, each):
            break
        each = [value + more['each'] if tactic in more['tactics'] else value for tactic, value in enumerate(each)]
        number = _count(settings) + part
    return each, dict(round=number, rounds=_count(settings) + len(settings.get('more', [])),
                      dropped=[out[tactic][0] if tactic in out else None for tactic in range(count)]), limits, judged


def switch(settings, runs, on):
    """Switch early leaving on, or off again, while a comparison planned without it is played.

    What was judged stays. Switched on, the last look whose matches are complete is judged now and the later ones
    when their matches are; the looks before it are left out. Each look judges the matches planned for it, whatever
    was played since, and has its own limit. So all of them together are wrong no more often than SURE, whenever and
    for whatever reason early leaving is switched.
    """
    if 'looks' in settings['plan']:
        raise ValueError('从一开始就提前淘汰，不能更改')
    found = split_runs(settings, runs)
    _, state, _, judged = _rounds(settings, found)
    sizes = list(enumerate(looks(settings), 1))
    passed = [number for number, look in sizes if _full(settings, found, [0 if left else look for left in state['dropped']])]
    later = [number for number, _ in sizes if number >= max(passed, default=1) and number not in judged] if on else []
    changes = list(settings.get('drop_changes', []))
    if changes and changes[-1]['matches'] == len(runs):
        changes.pop()  # switched and switched back with no match between
    else:
        changes.append(dict(on=on, matches=len(runs)))
    settings.update(drop=on, looks=judged + later, compare=SWITCHED, drop_changes=changes)
    if not settings['looks']:    # nothing was judged: as if it had never been switched on
        del settings['looks']
        settings['compare'] = VERSION


def evaluate(settings, runs):
    """The results so far and the matches still to play, as [(label, seed)]."""
    found = split_runs(settings, runs)
    each, state, limits, _ = _rounds(settings, found)
    targets, plan = layout(settings).targets(each), layout(settings)
    # Match by match through all cells, so that a stop at any time leaves them equally filled.
    needs = [(label(settings, cell), seed(settings, cell, number))
             for number in range(max(targets.values())) for cell, target in targets.items()
             if number < target and number not in found.get(cell, ())]
    cells = Cells(settings, found)
    played = sum(row[0] for row in cells.rows.values())
    last = not needs
    table = dict(stage='done' if last else 'play', matches=played, needs=needs, **state, columns=list(COLUMNS))
    later = 0 if last else max(0, settings['plan']['total'] - played - len(needs)) if state['round'] < _count(settings) else 0
    table['at_most'] = table['projected'] = played + len(needs) + later
    plan.latest = played, cells
    everywhere, tactics = range(plan.contexts), range(plan.tactics)
    if _late(settings):
        # What a tactic has played when it leaves can be more than the look judged.
        each = [_played(plan, found, tactic) if state['dropped'][tactic] else value for tactic, value in enumerate(each)]
    table['tactics'] = [dict(figures=cells.figures(tactic, everywhere), each=each[tactic]) for tactic in tactics]
    ready = [tactic for tactic in tactics if table['tactics'][tactic]['figures']]
    if len(ready) == plan.tactics:
        # A tactic that left early was behind then, and stays so unless it was given more matches.
        again = {tactic for part in settings.get('more', []) for tactic in part['tactics']}
        left = {tactic for tactic in tactics if state['dropped'][tactic] and tactic not in again}
        sure, judged = _shown(settings, state['round']), cells.judged(tactics, everywhere, not _earlier(settings))
        leader, behind, chances = _behind(judged, [tactic for tactic in tactics if tactic not in left], sure, _alone(settings, sure))
        # The ranges of the differences to the leader use the limits of the verdict, so the two agree. A tactic
        # that left early is not tested again; its range keeps the limit it was tested with.
        _estimates(table, judged, leader)
        table.update(leader=leader, behind=sorted(behind | left),
                     **_differences(judged, leader, {**limits, **chances}))
    table['groups'] = _groups(settings, cells, everywhere)
    return table


def _played(plan, found, tactic):
    """Matches a tactic has in all of its cells, counted without a gap."""
    def without_gap(matches):
        return next(number for number in range(len(matches) + 1) if number not in matches)
    return min(without_gap(found.get(plan.cell[tactic, context], ())) for context in range(plan.contexts))


def _groups(settings, cells, contexts):
    return {name: [[cells.figures(tactic, [context for context in members if context in contexts]) for members in rows]
                   for tactic in range(cells.layout.tactics)] for name, rows in groups(settings).items()}


def split(settings, runs, table, quality=None):
    """What ``table`` shows, from its matches at one team quality only; None is all of them.

    The leader stays that of all matches; the ranges to it have the strictest limit of its verdict. Points are
    estimated from these matches alone, and only if there are enough of them and ``table`` is judged by points: tables
    from before version 19 are not. ``runs`` gives the matches; it is only called when the figures of the table are not
    at hand, as after a restart.
    """
    shown = [index for index, row in enumerate(settings['contexts']) if quality in (None, row.get('matchup'))]
    if not shown:
        raise ValueError('请选择有效的球队实力')
    plan = layout(settings)
    played, cells = plan.latest
    if played != table['matches']:
        cells = Cells(settings, split_runs(settings, runs()))
        plan.latest = table['matches'], cells
    leader, tactics = table.get('leader'), range(plan.tactics)
    part = dict(matches=table['matches'], columns=list(COLUMNS), leader=leader,
                tactics=[dict(figures=cells.figures(tactic, shown)) for tactic in tactics])
    if leader is not None:
        judged = cells.judged(tactics, shown, by_points=all('estimate' in row for row in table['tactics']))
        _estimates(part, judged, leader)
        part.update(_differences(judged, leader, [_strictest(_shown(settings, table['round']), plan.tactics)] * plan.tactics))
    part['groups'] = _groups(settings, cells, set(shown))
    return part


def groups(settings):
    """Contexts by opponent and by team quality, in the order of the settings' names."""
    contexts = settings['contexts']
    found = {'opponents': [[] for _ in settings['opponent_names']]}
    for index, row in enumerate(contexts):
        found['opponents'][row['entry']].append(index)
    qualities = list(dict.fromkeys(row.get('matchup') for row in contexts))
    if len(qualities) > 1:
        found['matchups'] = [[index for index, row in enumerate(contexts) if row.get('matchup') == quality] for quality in qualities]
    return found


def add(settings, table, tactics, matches):
    """More matches for some tactics of a finished comparison. Returns how many will be played."""
    # Version 17 dropped by other rules; switched on during play, early leaving has used up the allowed error.
    if table['stage'] != 'done' or _earlier(settings) or _late(settings):
        raise ValueError('此实验不能追加比赛')
    if (not isinstance(tactics, list) or not tactics or len(set(tactics)) != len(tactics)
            or any(type(tactic) is not int or not 0 <= tactic < len(settings['tactics']) for tactic in tactics)
            or type(matches) is not int or matches < 1):
        raise ValueError('请选择要继续比赛的战术和场数')
    before = [row['each'] for row in table['tactics']]
    each = max(1, round(matches / len(settings['contexts'])))
    after = [value + each if tactic in tactics else value for tactic, value in enumerate(before)]
    settings.setdefault('more', []).append(dict(tactics=sorted(tactics), each=each))
    return _matches(settings, after) - _matches(settings, before)


def design_digest(settings):
    """What a resume must reproduce: the cells, the twins and the first matches."""
    plan = layout(settings)
    text = json.dumps([VERSION, sorted((cell, credits) for cell, credits in plan.played.items()),
                       [seed(settings, cell, 0) for cell in sorted(plan.played)], settings['plan']])
    return hashlib.sha256(text.encode('utf8')).hexdigest()
