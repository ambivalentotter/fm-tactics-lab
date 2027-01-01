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

With ``drop``, tactics clearly behind the best one leave after a quarter and after half of the matches. What
they would have played goes to the others, so the number of matches stays the same. This can also be switched
on or off while matches are played (``switch``). The looks, the matches they judge and their limits are those of
a comparison with ``drop`` from its start; looks that were passed meanwhile are left out, except the last one.
"""
import hashlib
import json
import math
import threading

import desktop_tactical_analysis as tactical_analysis

VERSION = 1
SWITCHED = 2        # ``drop`` was switched during play; earlier versions of the app must not continue it
MOST = 48           # tactics in one comparison
LEAST = 2           # matches per cell, so that each has a spread
DROP_LEAST = 8      # matches per cell from which tactics can be dropped early
SD = 1.35           # net xG of one match, for the forecast before anything is played
SURE = .05         # the best tactic is called behind at most this often, all looks together
FIRST = .8          # the part of it for the matches first planned; more matches share the rest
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
    """(net xG, xG, opponent's xG, goals, opponent's goals) of one match."""
    teams, score = run['statistics']['teams'], run['result']['score']
    own, other = float(teams[side]['xg']), float(teams[1 - side]['xg'])
    if not math.isfinite(own - other):
        raise ValueError(f'match {run["variant"]} with seed {run["seed"]} has no valid xG')
    return own - other, own, other, score[side], score[1 - side]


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
        self.layout = layout(settings)
        self.rows = {}
        for cell, matches in found.items():
            rows = [row for number, row in matches.items() if limit is None or number < limit[cell]]
            if rows:
                count = len(rows)
                means = [math.fsum(row[part] for row in rows) / count for part in range(5)]
                wins = [sum(3 if row[3] > row[4] else row[3] == row[4] for row in rows) / count,
                        sum(3 if row[4] > row[3] else row[3] == row[4] for row in rows) / count]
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

    def complete(self, tactic, contexts):
        return all(self.net[tactic][context] for context in contexts)

    def value(self, tactic, contexts):
        return math.fsum((-1 if turned else 1) * self.rows[cell][1][0]
                         for cell, turned in (self.net[tactic][context] for context in contexts)) / len(contexts)

    def figures(self, tactic, contexts):
        """One row of the results, in the order of COLUMNS, or None until every context has a match."""
        if not self.complete(tactic, contexts):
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


def _chance(tactics, rounds, look):
    """One-sided chance for one tactic against the leader at the given look.

    Every look adds its chance, and a user can ask for more matches as often as he likes. So the planned
    rounds share one part, and each later look takes half of what is then left. The leader is picked for
    being highest, so its difference to one other tactic needs no more than a two-sided 95% range.
    """
    part = FIRST / rounds if look <= rounds else (1 - FIRST) / 2 ** (look - rounds)
    return min(SURE * part / (tactics - 1), .025)


def critical(chance, freedom):
    """The value Student's t exceeds with the given one-sided chance."""
    low, high = 0., 2.
    while tactical_analysis.t_test_p(high, freedom) / 2 > chance:
        low, high = high, high * 2
    while high - low > 1e-4:
        middle = (low + high) / 2
        low, high = (middle, high) if tactical_analysis.t_test_p(middle, freedom) / 2 > chance else (low, middle)
    return high


def _behind(cells, tactics, chance):
    """(leader, tactics clearly behind it): with the others, the best tactic is missed at most this often."""
    everywhere = range(cells.layout.contexts)
    values = {tactic: cells.value(tactic, everywhere) for tactic in tactics}
    leader = max(tactics, key=values.get)
    behind = set()
    for tactic in tactics:
        if tactic != leader:
            variance, freedom = cells.spread(cells.weights(tactic, everywhere, -1., cells.weights(leader, everywhere)))
            ahead = values[leader] - values[tactic]
            if variance and tactical_analysis.t_test_p(ahead / math.sqrt(variance), freedom) / 2 < chance:
                behind.add(tactic)
    return leader, behind


# Plan --------------------------------------------------------------------------

def _matches(settings, each):
    return sum(layout(settings).targets(each).values())


def size(settings, matches):
    """Sets the plan: matches per tactic, rounded to whole cells. Returns what the form shows."""
    plan = layout(settings)
    each = max(LEAST, round(matches / plan.contexts))
    settings['plan'] = dict(each=each, rounds=3 if settings['drop'] else 1)
    total = _matches(settings, [each] * plan.tactics)
    # Two tactics that play the same opponents. Shared matches between the two count double in their difference, but
    # a tactic's matches against itself add nothing to it, which comes to the same.
    variance = 2 * SD * SD / (each * plan.contexts)
    settings['plan']['total'] = total
    return dict(each=each, matches=each * plan.contexts, total=total, range=1.96 * math.sqrt(variance),
                can_drop=each >= DROP_LEAST, least=LEAST * plan.contexts, drop_least=DROP_LEAST * plan.contexts)


LOOKS = ((1, 4), (2, 2))  # the looks at which tactics can leave, and the part of the matches each one judges


def _looks(settings):
    """The looks that are judged; listed in the settings once ``drop`` was switched during play."""
    return settings.get('looks', [1, 2] if settings['drop'] else [])


def _count(settings):
    """Looks in all, which set the limits. Once there were three they stay, also when early leaving is switched off."""
    return 3 if settings['drop'] or 'looks' in settings else 1


def _full(settings, found, need):
    return all(len(found.get(cell, ())) >= target and all(n in found[cell] for n in range(target))
               for cell, target in layout(settings).targets(need).items() if target)


def _rounds(settings, found):
    """Replays the finished rounds. Returns (matches each tactic needs per cell, state, looks judged)."""
    plan, count = settings['plan'], len(settings['tactics'])
    each, out, number, waiting, judged = [plan['each']] * count, {}, 1, False, []

    def needed(left):
        """Matches per cell of every tactic, when those still in need ``left``."""
        return [out[tactic][1] if tactic in out else left for tactic in range(count)]
    def total(need):
        if 'looks' not in settings:
            return _matches(settings, need)
        # Switched on during play, a tactic that left may have played more than was judged.
        return sum(max(target, len(found.get(cell, ()))) for cell, target in layout(settings).targets(need).items())

    if _count(settings) > 1:
        for number, share in LOOKS:
            if number not in _looks(settings):
                continue
            each = needed(plan['each'] // share)
            if not _full(settings, found, each):
                waiting = True
                break
            _, behind = _behind(Cells(settings, found, layout(settings).targets(each)),
                                [tactic for tactic in range(count) if tactic not in out], _chance(count, _count(settings), number))
            judged.append(number)
            out.update({tactic: (number, each[tactic]) for tactic in behind})
            if len(out) == count - 1:
                break
        else:
            # The most each remaining tactic can play within the same total.
            number, low, high = 3, plan['each'] // 2, plan['total']
            while low < high:
                middle = (low + high + 1) // 2
                low, high = (middle, high) if total(needed(middle)) <= plan['total'] else (low, middle - 1)
            each = needed(low)
    # Matches added since then count for no tactic's part of the plan.
    each = settings.get('played', each)
    for part, more in enumerate(settings.get('more', []) if not waiting else [], 1):
        if not _full(settings, found, each):
            break
        each = [value + more['each'] if tactic in more['tactics'] else value for tactic, value in enumerate(each)]
        number = _count(settings) + part
    return each, dict(round=number, rounds=_count(settings) + len(settings.get('more', [])),
                      dropped=[out[tactic][0] if tactic in out else None for tactic in range(count)]), judged


def switch(settings, runs, on):
    """Switch early leaving on or off while the comparison is played.

    What was judged stays. Switched on, the last look whose matches are complete is judged now and the later ones
    when their matches are; the looks before it are left out. Each keeps the limit it has with early leaving from
    the start, so all of them together miss the best tactic no more often, whenever and for whatever reason it is
    switched.
    """
    found = split_runs(settings, runs)
    _, state, judged = _rounds(settings, found)
    passed = [number for number, share in LOOKS
              if _full(settings, found, [0 if left else settings['plan']['each'] // share for left in state['dropped']])]
    later = [number for number, _ in LOOKS if number >= max(passed, default=1) and number not in judged] if on else []
    changes = list(settings.get('drop_changes', []))
    if changes and changes[-1]['matches'] == len(runs):
        changes.pop()  # switched and switched back with no match between
    else:
        changes.append(dict(on=on, matches=len(runs)))
    settings.update(drop=on, looks=judged + later, compare=SWITCHED, drop_changes=changes)


def evaluate(settings, runs):
    """The results so far and the matches still to play, as [(label, seed)]."""
    found = split_runs(settings, runs)
    each, state, _ = _rounds(settings, found)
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
    everywhere, tactics = range(plan.contexts), range(plan.tactics)
    if 'looks' in settings and not settings.get('more'):
        # What a tactic has played when it leaves can be more than the look judged.
        each = [_played(plan, found, tactic) if state['dropped'][tactic] else value for tactic, value in enumerate(each)]
    table['tactics'] = [dict(figures=cells.figures(tactic, everywhere), each=each[tactic]) for tactic in tactics]
    ready = [tactic for tactic in tactics if table['tactics'][tactic]['figures']]
    if len(ready) == plan.tactics:
        # A tactic that left early was behind then, and stays so unless it was given more matches.
        again = {tactic for part in settings.get('more', []) for tactic in part['tactics']}
        left = {tactic for tactic in tactics if state['dropped'][tactic] and tactic not in again}
        chance = _chance(plan.tactics, _count(settings), state['round'])
        leader, behind = _behind(cells, [tactic for tactic in tactics if tactic not in left], chance)
        table.update(leader=leader, behind=sorted(behind | left))
        # Variance and freedom of each difference; shared matches make them differ from the plain sum.
        table['pairs'] = [[[_short(part, digits) for part, digits in zip(
            cells.spread(cells.weights(b, everywhere, -1., cells.weights(a, everywhere))), (8, 1))]
            for b in range(a)] for a in tactics]
        # The ranges of the differences to the leader use the same limit as the verdict, so the two agree.
        freedom = [None if tactic == leader else table['pairs'][max(tactic, leader)][min(tactic, leader)][1] for tactic in tactics]
        table['critical'] = [_short(critical(chance, value)) if value else None for value in freedom]
    table['groups'] = {name: [[cells.figures(tactic, members) for members in rows] for tactic in tactics]
                       for name, rows in groups(settings).items()}
    return table


def _played(plan, found, tactic):
    """Matches a tactic has in all of its cells, counted without a gap."""
    def without_gap(matches):
        return next(number for number in range(len(matches) + 1) if number not in matches)
    return min(without_gap(found.get(plan.cell[tactic, context], ())) for context in range(plan.contexts))


def groups(settings):
    """Contexts by opponent, team quality and venue, in the order of the settings' names."""
    contexts = settings['contexts']
    found = {'opponents': [[] for _ in settings['opponent_names']]}
    for index, row in enumerate(contexts):
        found['opponents'][row['entry']].append(index)
    for name, key in (('matchups', 'matchup'), ('venues', 'reverse')):
        values = list(dict.fromkeys(row.get(key) for row in contexts))
        if len(values) > 1:
            found[name] = [[index for index, row in enumerate(contexts) if row.get(key) == value] for value in values]
    return found


def add(settings, table, tactics, matches):
    """More matches for some tactics of a finished comparison. Returns how many will be played."""
    if table['stage'] != 'done':
        raise ValueError('此实验不能追加比赛')
    if (not isinstance(tactics, list) or not tactics or len(set(tactics)) != len(tactics)
            or any(type(tactic) is not int or not 0 <= tactic < len(settings['tactics']) for tactic in tactics)
            or type(matches) is not int or matches < 1):
        raise ValueError('请选择要继续比赛的战术和场数')
    before = [row['each'] for row in table['tactics']]
    each = max(1, round(matches / len(settings['contexts'])))
    if 'looks' in settings:
        settings.setdefault('played', before)
    after = [value + each if tactic in tactics else value for tactic, value in enumerate(before)]
    settings.setdefault('more', []).append(dict(tactics=sorted(tactics), each=each))
    return _matches(settings, after) - _matches(settings, before)


def design_digest(settings):
    """What a resume must reproduce: the cells, the twins and the first matches."""
    plan = layout(settings)
    text = json.dumps([VERSION, sorted((cell, credits) for cell, credits in plan.played.items()),
                       [seed(settings, cell, 0) for cell in sorted(plan.played)], settings['plan']])
    return hashlib.sha256(text.encode('utf8')).hexdigest()
