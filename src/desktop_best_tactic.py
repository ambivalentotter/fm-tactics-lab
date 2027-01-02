"""Find best tactic: search for a better tactic, then prove it on fresh matches.

Stage 1 (search) makes no claims. How it searches is up to desktop_best_search.

The search learns from one figure per match, settings['measure']: 'points' is the calm score of
desktop_points, 'xg' (also when nothing is set) the xG difference. A match without goals, shots or
shots on target has no calm score: it is left out of the learning, counted, and not played again.

With settings['rating'] stage 1 is a rating of several whole tactics instead
(desktop_best_rating), and everything after it is the same.

Stage 2 (proof) plays the tactic found against the user's own, in equal numbers
in every block (opponent and venue), on matches the search never used. It is judged by the
estimated points gap of desktop_points; the xG difference and the points really won stand beside it.
Its size and its looks are fixed in advance. Each look has a chance of its own to be wrong, and with
95% confidence the ranges of all looks contain the true gap, so the proof may stop after any look, for
any reason, and the last range still holds. No look comes before the matches the estimate needs.

The proof ends by itself at a look whose range leaves 0, on either side, and at a look that does not
show the new tactic ahead. Only looks decide, each from exactly the matches planned for it. Ending
early saves matches but leaves a wider range, and a gain proven early looks larger than it is, so the
user may play the rest; the last look then counts.

Afterwards the user may, once each, search further when nothing was found, or prove the
tactic again when the whole proof was unclear but in its favour. The second proof is judged
on its own fresh matches alone, never pooled with the first, and by the same rule: each proof
has its own 95% range. It is a second chance to be lucky: a tactic that gains nothing is
called better more often with two proofs than with one.

Fresh matches remove the luck of the search, but not what the calm score misses about a tactic. The search
chooses by that score, so it favours tactics the score flatters.

While the search goes on, table['best'] also holds what its matches say about the tactic found so far: 'gain', 'low'
and 'high' over the user's own, per match, in the measure of the search. It is an estimate and proves nothing.

Every decision is a pure function of the settings and the recorded matches. Rounds
and looks only use matches assigned to them in advance, so an interrupted
experiment resumes to exactly the same decisions.
"""
import copy
import hashlib
import json
import math
import threading

import desktop_best_rating as rating_strategy
import desktop_best_search as search_strategy
import desktop_points as points

VERSION = 1000 * search_strategy.VERSION + 6  # a new search must not continue an old experiment
BUDGETS = (2500, 5000, 10000)  # on offer; experiments already saved keep their own
BUDGET_DEFAULT = 5000
BUDGET_MINIMUM = 1000
SD = search_strategy.SD
MAX_OPTIONS = search_strategy.MAX_OPTIONS
PROOF_SHARE = .2
PROOF_MINIMUM = 800     # looks of a fourth each then have the matches the estimate needs
PROOF_LEAST = 400       # where the search needs the rest
LOOKS = 4               # at most; a look with too few matches is left out
RATING_PROOF = 960      # proof matches after a rating
SMALL = .05             # a proven gain whose range begins below this may be small, in points
AGAIN_MATCHES = 2400    # the second proof's size, or the first proof's if that is larger
SEEDS = 1 << 32
USABLE = .5             # least share of the search matches that must have the measure; with fewer the search ends
ADDITIONS = ('search', 'proof', 'rest', 'again_rest')  # what may be in settings['more'], see offer()


# Plan ----------------------------------------------------------------------

def _strategy(settings):
    return rating_strategy if settings.get('rating') else search_strategy


def _qualities(settings):
    """The team quality of every block. Players as the user edited them count as even."""
    return tuple((context or {}).get('matchup') or 'even' for context in settings['contexts'])


def _proof_plan(settings, matches, most=math.inf):
    """A proof of at least so many matches, if they are not more than ``most``: what each tactic plays in a block
    in all and until each look, and each look's chance to be wrong."""
    contexts, measure = len(settings['contexts']), points.stored(settings)
    least = max(2, math.ceil(measure.least / contexts))
    block = math.ceil(matches / (2 * contexts))
    if 2 * contexts * block > most:
        block = int(most / (2 * contexts))
    block = max(least, block)
    checks = sorted({at for look in range(1, LOOKS + 1) if (at := math.ceil(block * look / LOOKS)) >= least})
    return dict(per_block=block, checks=checks,
                chances=list(measure.looks(tuple(check * contexts for check in checks), _qualities(settings))))


def _first_proof(settings, budget):
    """Its share of the matches, and what its looks need as far as the search can spare it."""
    return _proof_plan(settings, max(PROOF_MINIMUM, PROOF_SHARE * budget), max(PROOF_LEAST, budget - search_strategy.minimum(settings)))


def _proof_matches(settings, proof):
    return 2 * len(settings['contexts']) * proof['per_block']


def minimum_budget(settings):
    budget = BUDGET_MINIMUM
    while budget - _proof_matches(settings, _first_proof(settings, budget)) < search_strategy.minimum(settings):
        budget += 100
    return budget


def make_plan(settings, valid=None):
    """Divide the budget between the stages. Adds the plan to settings.

    A rating has no budget to divide: its size follows from the number of tactics, and settings['budget'] is set to it.
    """
    allowed, rating = _rules(settings, valid), None
    if settings.get('rating'):
        rating = rating_strategy.rounds(settings)
        if not all(allowed((index,)) for index in range(len(settings['options']))):
            raise ValueError('a tactic to be rated is not valid')
        first = _proof_plan(settings, RATING_PROOF)
        settings['budget'] = sum(rating) + _proof_matches(settings, first)
    budget = settings['budget']
    if type(budget) is not int or not settings['options'] or not settings['contexts']:
        raise ValueError('budget, options and contexts are required')
    if not allowed(()):
        raise ValueError("the user's own tactic is not valid")
    if not rating:
        if budget < minimum_budget(settings):
            raise ValueError(f'at least {minimum_budget(settings)} matches are needed')
        first = _first_proof(settings, budget)
    proof = _proof_matches(settings, first)
    settings['plan'] = dict(search=budget - proof, proof=proof, total=budget, **first,
                            rounds=rating or search_strategy.rounds(settings, budget - proof),
                            looks=[2 * len(settings['contexts']) * check for check in first['checks']],
                            again=_proof_plan(settings, max(AGAIN_MATCHES, proof)))
    return settings['plan']


def _layout(settings):
    """The plan together with what the user added: round sizes, and where each part's seeds begin.

    Order of the seeds: search, first proof, further search, second proof. Each part keeps its place
    whether or not the others are played, so nothing already recorded moves.
    """
    plan, more = settings['plan'], settings.get('more') or []
    if len(set(more)) != len(more) or set(more) - set(ADDITIONS) or 'again_rest' in more and 'proof' not in more:
        raise ValueError('unknown addition to the experiment')
    count = max(1, round(plan['proof'] / plan['rounds'][-1]))
    size = plan['proof'] // count
    extra = [plan['proof'] - size * (count - 1)] + [size] * (count - 1)
    further = plan['search'] + len(settings['contexts']) * plan['per_block']
    return dict(rounds=plan['rounds'] + (extra if 'search' in more else []), proof=plan['search'],
                further=further, again=further + plan['proof'], again_block=plan['again']['per_block'] if 'proof' in more else 0)


def offer(settings, table):
    """What the user may add to a finished experiment, or None.

    search: nothing was found. ``search`` more matches, those the proof did not need; then a proof of
            ``proof`` matches if a tactic is found.
    proof:  the proof was unclear and in favour of the new tactic. ``proof`` fresh matches, judged alone.
    rest:   the proof ended early. ``proof`` matches that were left of it; its last look then counts.
    again_rest: the same for the second proof.
    """
    more, plan = settings.get('more') or [], settings['plan']
    if table['stage'] != 'done':
        return None
    if not table['proof']:
        if 'search' in more or settings.get('rating'):
            return None
        kind, search, proof, judged = 'search', plan['proof'], plan['proof'], plan
    elif (table['again'] or table['proof'])['early']:
        kind, last, judged = ('again_rest', table['again'], plan['again']) if table['again'] else ('rest', table['proof'], plan)
        search, proof = 0, 2 * len(settings['contexts']) * (judged['per_block'] - judged['checks'][last['look'] - 1])
    elif 'proof' not in more and table['proof']['verdict'] == 'unclear' and table['proof']['gain'] > 0:
        kind, search, proof, judged = 'proof', 0, _proof_matches(settings, plan['again']), plan['again']
    else:
        return None
    return dict(kind=kind, search=search, proof=proof, matches=search + proof, smallest=_reach(settings, judged))


def _reach(settings, proof):
    """How far the range of a whole proof usually reaches to each side, in points; a smaller estimated gain stays unclear."""
    return points.stored(settings).usual_reach(2 / (proof['per_block'] * len(settings['contexts'])), _qualities(settings), proof['chances'][-1])


def add(settings, table, kind):
    """Add what offer() offers. Changes settings['more'] only; save the settings, then evaluate again."""
    offered = offer(settings, table)
    if not offered or offered['kind'] != kind:
        raise ValueError('this cannot be added to the experiment')
    settings['more'] = [*(settings.get('more') or []), kind]
    return offered


def depth(settings):
    """What a plan covers, for the set-up screen: figures only, no forecast of the gain."""
    plan, options = settings['plan'], settings['options']
    factors = len({option['factor'] for option in options})
    result = dict(settings=factors, options=len(options), search=plan['search'], proof=plan['proof'],
                  rounds=len(plan['rounds']), blocks=len(settings['contexts']),
                  smallest=_reach(settings, plan))
    describe = getattr(_strategy(settings), 'describe', None)
    if describe:
        result.update({key: value for key, value in describe(settings, plan['search']).items() if key not in result})
    return result


def _rated(settings):
    return (rating_strategy.VERSION, settings['rating']) if settings.get('rating') else None


def _rules(settings, valid):
    """The app's validity check, remembered per tactic, together with the forbidden pairs."""
    banned = {}
    for a, b in settings.get('forbidden') or ():
        banned.setdefault(a, set()).add(b)
        banned.setdefault(b, set()).add(a)
    known = {}

    def allowed(options):
        if options not in known:
            chosen = set(options)
            known[options] = all(o not in banned or banned[o].isdisjoint(chosen) for o in options) and (valid is None or bool(valid(options)))
        return known[options]
    return allowed


# Labels and seeds ------------------------------------------------------------

def _alternatives(settings):
    """The options of each setting; one tactic takes at most one of each."""
    groups = {}
    for index, option in enumerate(settings['options']):
        groups.setdefault(option['factor'], []).append(index)
    return list(groups.values())


def _label(settings, stage, options, context, groups=None):
    """Stage, context and the tactic as one base-32 number with a digit per setting (0 = the user's own).

    Labels end up in file names. Their length is limited by the choices on offer, not by how many are taken:
    76 role options need about 10 characters, every position, role and instruction of the game about 80.
    """
    chosen, number, digits = set(options), 0, ''
    for group in reversed(groups or _alternatives(settings)):
        number = number * (len(group) + 1) + next((place for place, o in enumerate(group, 1) if o in chosen), 0)
    while number:
        digits = '0123456789abcdefghijklmnopqrstuv'[number % 32] + digits
        number //= 32
    return f'{stage}{context}-{digits or 0}'


def parse_label(settings, label, groups=None):
    """(options, context) of any match in this plan; () is the user's own tactic."""
    context, number = label[1:].split('-')
    number, options = int(number, 32), []
    for group in groups or _alternatives(settings):
        number, place = divmod(number, len(group) + 1)
        if place:
            options.append(group[place - 1])
    if number:
        raise ValueError(f'label {label} does not belong to these settings')
    return tuple(sorted(options)), int(context)


def seed_at(settings, index):
    return (settings['seed_start'] + index * settings['seed_step']) % SEEDS


def _value(run, side):
    """xG difference of one match for the user's side; refuses anything that is not a real result."""
    try:
        teams = run['statistics']['teams']
        value = float(teams[side]['xg']) - float(teams[1 - side]['xg'])
    except (KeyError, IndexError, TypeError, ValueError):
        value = math.nan
    if not math.isfinite(value):
        raise ValueError(f'match {run["variant"]} with seed {run["seed"]} has no valid xG')
    return value


def _lean(settings, options, measure):
    """What the calm score misses of a tactic for its team instructions, see desktop_points."""
    team = dict((settings.get('own') or {}).get('team') or {})
    team.update({str(option['group_id']): option['value'] for option in (settings['options'][index] for index in options)
                 if option.get('kind') == 'team'})
    return measure.lean(team)


def _judged(run, side, measure, lean=0.):
    """(xG difference, the figures of ``measure``) of one match for the user's side. None without goals or shots."""
    net = _value(run, side)
    try:
        ours, theirs = run['statistics']['teams'][side], run['statistics']['teams'][1 - side]
        score = run['result']['score']
        figures = [float(value) for value in (score[side], score[1 - side], ours['xg'], theirs['xg'], ours['shots'], theirs['shots'],
                                              ours['shots_on_target'], theirs['shots_on_target'])]
    except (KeyError, IndexError, TypeError, ValueError):
        figures = [math.nan]
    if not all(math.isfinite(value) and value >= 0 for value in figures):
        return None
    return net, *measure.leant(measure.measures(*figures), lean)


def _calm_score(run, context, measure, lean=0.):
    """The figure of one match with the least luck in it, for the user's side. Less between unequal teams."""
    found = _judged(run, context['side'], measure, lean)
    return None if found is None else measure.factors(context.get('matchup'))[-1] * found[-1]


def split_runs(settings, runs):
    """Recorded matches as search {index: (options, context, value)} and
    proof {(options, context, number): what _judged() says}, for the user's side.
    In the search the value is the measure chosen for it. A match without the figures this needs
    has the value None: it is played, but nothing can be learned from it. So has a proof match that was not
    played with the same seed as the one of the user's own tactic.

    Raises ValueError for a verified match that is not part of this plan, has no valid xG,
    or appears twice with different results.
    """
    inverse = pow(settings['seed_step'], -1, SEEDS)
    plan, layout, search, proof, played = settings['plan'], _layout(settings), {}, {}, {}
    contexts, groups, tactics, leans = len(settings['contexts']), _alternatives(settings), {}, {}
    measure, calm = points.stored(settings), {'xg': False, 'points': True}[settings.get('measure', 'xg')]
    for run in runs:
        if not run.get('verified'):
            continue
        label, seed = run['variant'], run['seed']
        if label not in tactics:
            tactics[label] = parse_label(settings, label, groups)
            leans[label] = _lean(settings, tactics[label][0], measure)
        options, context = tactics[label]
        index = (seed - settings['seed_start']) * inverse % SEEDS
        if label[0] == 'S':
            later = index >= plan['search']
            number = index - (layout['further'] - plan['search'] if later else 0)
            place, key = search, number
            fits = not later or plan['search'] <= number < sum(layout['rounds'])
        else:
            later = index >= layout['again']
            number, at = divmod(index - (layout['again'] if later else layout['proof']), contexts)
            place, key = proof, (options, context, number + (plan['per_block'] if later else 0))
            fits = label[0] == 'T' and at == context and 0 <= number < (layout['again_block'] if later else plan['per_block'])
        if not fits or context >= contexts:
            raise ValueError(f'match {label} with seed {seed} does not belong to this plan')
        where = settings['contexts'][context]
        if place is search:
            value = options, context, _calm_score(run, where, measure, leans[label]) if calm else _value(run, where['side'])
        else:
            value = _judged(run, where['side'], measure, leans[label])
            played[key] = points.seed_played(run)
        if place.setdefault(key, value) != value:
            raise ValueError(f'match {label} with seed {seed} is recorded twice with different results')
    for key, seed in played.items():
        if played.get(((), *key[1:]), seed) != seed:
            proof[key] = None
    return search, proof


# Search ----------------------------------------------------------------------

_KEPT, _MAKING, _KEPT_LOCK = {}, {}, threading.Lock()


def _kept(key, make):
    """Result of a slow step; kept, because every live update of the page asks for it again.

    Who asks while another thread works it out waits for that result.
    """
    with _KEPT_LOCK:
        if key in _KEPT:
            return _KEPT[key]
        making = _MAKING.setdefault(key, threading.Lock())
    with making:
        with _KEPT_LOCK:
            if key in _KEPT:
                return _KEPT[key]
        try:
            value = make()
            with _KEPT_LOCK:
                while len(_KEPT) >= 64:
                    _KEPT.pop(next(iter(_KEPT)))
                _KEPT[key] = value
            return value
        finally:
            with _KEPT_LOCK:
                _MAKING.pop(key, None)


def _rows(source, valid):
    rows = source()
    if not all(valid(options) for options, _ in rows):
        raise RuntimeError('the search proposed a tactic that is not allowed')
    return rows


def _finished_round(settings, matches, sizes, number, valid):
    """What a finished round leaves behind: small results only, the model itself is not kept."""
    state = _strategy(settings).learn(settings, matches, sizes[:number], valid)
    if not valid(tuple(state.best['options'])):
        raise RuntimeError('the search proposed a tactic that is not allowed')
    following = _rows(lambda: state.rows(number + 1, sizes[number]), valid) if number < len(sizes) else []
    return dict(best={**state.best, **_estimated(settings, state.estimate)}, noise=state.noise, rows=following,
                rating=state.rating() if settings.get('rating') else None)


def _estimated(settings, found):
    """The search's estimate with its 95% range, or nothing where no tactic looks better than the user's own."""
    if found is None:
        return {}
    gain, error = found
    variance, freedom = error * error, 1e6
    if settings.get('measure') == 'points':
        uneven = sum(quality != 'even' for quality in _qualities(settings)) / len(settings['contexts'])
        measure = points.stored(settings)
        variance, freedom = measure.error(variance, 0., gain, [0.] * (measure.count - 1) + [1.], uneven)
    reach = points.critical(.025, round(freedom, 1)) * math.sqrt(variance)
    return dict(gain=gain, low=gain - reach, high=gain + reach)


def _unusable(search):
    return sum(value is None for _, _, value in search.values())


def replay_search(settings, search, rule=None):
    """Replay every round: the finished rounds, and what the current one still needs."""
    layout, planned_search = _layout(settings), settings['plan']['search']
    sizes = layout['rounds']
    valid = _rules(settings, rule)
    # Everything a decision depends on. The rule itself is part of every key: two experiments can have
    # equal settings and still start from different tactics.
    base = repr((VERSION, _rated(settings), settings['design_key'], settings['options'], settings.get('forbidden'), settings.get('own'), settings.get('start'),
                 settings.get('measure'), len(settings['contexts'])))
    rows = _kept(('first', base, sizes[0], rule), lambda: _rows(lambda: _strategy(settings).first_rows(settings, sizes[0], valid), valid))
    history, offset, last = [], 0, None
    for number, size in enumerate(sizes, 1):
        planned = range(offset, offset + size)
        for i in planned:
            if i in search and search[i][:2] != tuple(rows[(i - offset) % len(rows)]):
                raise ValueError(f'search match {i} was played with another tactic than planned')
        lacking = sum(i in search and search[i][2] is None for i in range(offset + size))
        if offset + size - lacking < USABLE * (offset + size):
            # The best that is still possible, so this can be said before the round is complete.
            raise ValueError(f'最多只有 {offset + size - lacking} 场搜索比赛可用（共 {offset + size} 场），无法继续搜索：{lacking} 场没有进球、射门或射正数据。')
        missing = [i for i in planned if i not in search]
        if missing:
            if any(i >= offset + size for i in search):
                raise ValueError('matches of an earlier round are missing')
            groups = _alternatives(settings)
            labels = [_label(settings, 'S', *row, groups) for row in rows]
            needs = [(labels[(i - offset) % len(rows)],
                      seed_at(settings, i if i < planned_search else i - planned_search + layout['further'])) for i in missing]
            return dict(needs=needs, history=history, last=last, round=number)
        offset += size
        matches = [search[i] for i in range(offset)]
        key = hashlib.sha256(repr((base, sizes[:number + 1], matches)).encode()).digest()
        last = _kept((key, rule), lambda: _finished_round(settings, matches, sizes, number, valid))
        rows = last['rows']
        history.append(dict(round=number, matches=offset, **last['best']))
        if offset == planned_search and number < len(sizes) and last['best']['options']:
            raise ValueError('the search was continued although it now finds a tactic')
    return dict(needs=[], history=history, last=last, round=len(history))


# Proof -------------------------------------------------------------------------

def proof_look(settings, options, proof, look, again=False):
    """Result after this look, from exactly the matches planned for it, or None where too few of them can be used.

    A match without goals or shots, or with another seed than the other tactic's, is left out together with that
    one, so both sides keep the same matches. ``unusable`` counts them; they are not in ``matches`` and not played again.

    ``again``: a look of the second proof, which uses none of the first one's matches.
    gain, low and high are the estimated points gap; own, new and those of the blocks are xG differences. A block's
    ``estimate`` is [gap, low, high] in points of all matches against its opponent at its team quality, at home and
    away, with a plain 95% range, or None below 100 matches per tactic.
    """
    plan = settings['plan']['again'] if again else settings['plan']
    begin, count, contexts = settings['plan']['per_block'] if again else 0, plan['checks'][look - 1], len(settings['contexts'])
    usable = [[number for number in range(begin, begin + count) if None not in (proof[(), context, number], proof[options, context, number])]
              for context in range(contexts)]
    rows = [[[proof[tactic, context, number] for number in usable[context]] for context in range(contexts)] for tactic in ((), options)]
    measure = points.stored(settings)
    first, second = ({(context, None, quality): measure.summary([row[1:] for row in block], quality)
                      for context, (block, quality) in enumerate(zip(blocks, _qualities(settings)))} for blocks in rows)
    estimate = measure.of_pair(first, second, plan['chances'][look - 1]) if all(usable) else None
    if estimate is None:
        return None
    (gain, low, high), each = estimate, sum(map(len, usable))

    def average(blocks, figure):
        return math.fsum(row[figure] for block in blocks for row in block) / sum(map(len, blocks))
    blocks = []
    for context in range(contexts):
        own, new = (average([side[context]], 0) for side in rows)
        blocks.append(dict(context=context, own=own, new=new, gain=new - own, matches=2 * len(usable[context])))
    against = {}
    for context, row in enumerate(settings['contexts']):
        row = row or {}
        key = row.get('opponent') if row.get('base') is None else row['base'], row.get('matchup')
        against.setdefault(key, set()).add(context)
    for members in against.values():
        found = measure.of_pair(*({key: row for key, row in side.items() if key[0] in members} for side in (first, second)))
        for context in members:
            blocks[context]['estimate'] = found
    verdict = 'better' if low > 0 else 'worse' if high < 0 else 'unclear'
    return dict(look=look, looks=len(plan['checks']), total=_proof_matches(settings, plan),
                matches=dict(own=each, new=each), unusable=2 * (count * contexts - each), gain=gain,
                low=low, high=high, own=average(rows[0], 0), new=average(rows[1], 0),
                won=dict(own=average(rows[0], 1), new=average(rows[1], 1),
                         against=verdict != 'unclear' and measure.contradicted(first, second)),
                blocks=blocks, verdict=verdict)


def _whole(settings, second):
    """Whether the proof is played to its last look whatever the looks before it say."""
    return ('again_rest' if second else 'rest') in (settings.get('more') or [])


def _ends(result):
    """Why the rule ends a proof at this look with matches left ('clear' or 'behind'), or None."""
    if result['look'] == result['looks']:
        return None
    return 'clear' if result['verdict'] != 'unclear' else 'behind' if result['gain'] <= 0 else None


def _may_end(settings, result, second=False):
    """Whether a look after this one could still end the proof early."""
    return not _whole(settings, second) and result['look'] + 1 < result['looks']


def _proof(settings, options, proof, again=False):
    """(result of the last complete look, matches the next look still needs)

    Nothing is needed any more once a look ends the proof; ``early`` then says why. Matches are asked for
    one look at a time, so none is being played when a look is judged. Should there be records beyond it
    all the same, they count for nothing until the rest is played.

    ``earlier``: where the rest was played, the verdict of the look at which the proof had ended.
    """
    plan, contexts = settings['plan'], len(settings['contexts'])
    start, begin, checks = ((_layout(settings)['again'], plan['per_block'], plan['again']['checks']) if again else
                            (plan['search'], 0, plan['checks']))
    result = dict(look=0, looks=len(checks), total=2 * contexts * checks[-1], matches=dict(own=0, new=0), unusable=0, gain=None, low=None, high=None,
                  own=None, new=None, won=None, blocks=[], verdict='unclear', early=None, earlier=None)
    earlier = None
    labels = {(tactic, context): _label(settings, 'T', tactic, context)
              for tactic in ((), options) for context in range(contexts)}
    for look, size in enumerate(checks, 1):
        needs = [(labels[tactic, context], seed_at(settings, start + number * contexts + context))
                 for number in range(size) for context in range(contexts)
                 for tactic in ((), options) if (tactic, context, begin + number) not in proof]
        if needs:
            return result, needs
        found = proof_look(settings, options, proof, look, again)
        if found is None:
            if look < len(checks):
                continue        # nothing is decided at this look
            raise ValueError(f'验证无法得出结果：每套战术至少需要 {points.stored(settings).least} 场有进球、射门和射正数据的比赛。')
        result = found
        reason = _ends(result)
        if reason and _whole(settings, again):
            earlier, reason = earlier or result['verdict'], None
        result.update(early=reason, earlier=earlier)
        if reason:
            break
    return result, []


# Interface ---------------------------------------------------------------------

def evaluate(settings, search, proof, valid=None):
    """Everything the experiment currently knows, and the matches it needs next.

    ``valid(options)`` tells whether the app allows the tactic with these options; it must depend on
    the experiment only. No match is ever requested for a tactic it refuses. Pass the same function object
    throughout a run: slow steps are remembered per function.

    ``unusable`` counts the search matches that were left out, which are part of ``matches``; a proof has its own count.
    ``total`` counts every match of the plan; with ``open_total`` the proof may still end before that.
    """
    plan, layout = settings['plan'], _layout(settings)
    again = layout['again_block']
    progress = replay_search(settings, search, valid)
    last = progress['last']
    table = dict(stage='search', needs=progress['needs'], round=progress['round'], rounds=len(layout['rounds']),
                 matches=len(search), unusable=_unusable(search), total=sum(layout['rounds']) + plan['proof'] + 2 * len(settings['contexts']) * again, best=None, history=copy.deepcopy(progress['history']),
                 noise=None, proof=None, again=None, rating=None, open_total=True)
    if last:
        table.update(best=copy.deepcopy(last['best']), noise=last['noise'],
                     rating=copy.deepcopy(last['rating']))
    options = tuple(last['best']['options']) if last and not progress['needs'] else None
    # The proof belongs to one tactic. If the search records no longer lead to it, they were changed.
    if any(options is None or tactic not in ((), options) for tactic, _, _ in proof):
        raise ValueError('the proof matches belong to another tactic than the search now finds')
    if progress['needs']:
        return table
    if not options:
        # Nothing looks better than the user's own tactic: there is nothing to prove.
        if again:
            raise ValueError('a second proof was added, but the search now finds no tactic')
        table.update(stage='done', total=table['matches'], open_total=False)
        return table
    table['proof'], table['needs'] = _proof(settings, options, proof)
    table['stage'] = 'proof' if table['needs'] else 'done'
    if again:
        if table['needs'] or table['proof']['verdict'] != 'unclear' or table['proof']['gain'] <= 0:
            raise ValueError('a second proof was added, but the first is now not complete, unclear and in favour of the new tactic')
        table['again'], table['needs'] = _proof(settings, options, proof, True)
        table['stage'] = 'again' if table['needs'] else 'done'
    table['matches'] += len(proof)
    if table['needs']:
        table['open_total'] = _may_end(settings, table['again'] or table['proof'], bool(again))
    else:
        table.update(total=table['matches'], open_total=False)
    return table


def report(settings, table, stopped=False):
    """Final result; the verdict is 'none' when the search found nothing to try.

    ``stopped``: finish during a proof with the last completed look, because the user stopped or a
    match cannot be played. The range of that look holds; matches after it are not used.

    With a second proof every figure is the second one's and ``first`` holds the first proof's. Before its
    first look is complete there is nothing to judge, and the result is still the first proof's.
    ``small``: proven, but the range begins so low that the gain may be small.
    """
    best, first, proof = table['best'], None, table['proof']
    if table['again'] and table['again']['look']:
        first, proof = proof, table['again']
    if table['stage'] != 'done' and not (stopped and proof and proof['look']):
        raise ValueError('the experiment has no result yet')
    result = dict(options=list(best['options']), label=_label(settings, 'T', best['options'], 0), verdict='none', gain=None,
                  low=None, high=None, own=None, new=None, won=None, matches=None, look=0, looks=0)
    def figures(proof):
        return dict({key: proof[key] for key in ('verdict', 'gain', 'low', 'high', 'own', 'new', 'look', 'looks')},
                    won=dict(proof['won']), matches=dict(proof['matches']))
    if proof:
        result.update(figures(proof))
    result.update(first=figures(first) if first else None, offer=offer(settings, table), rating=copy.deepcopy(table['rating']),
                  small=result['verdict'] == 'better' and result['low'] < SMALL)
    return result


def design_digest(settings, valid=None):
    """Fingerprint of the plan and the first round, to check that a resume reproduces them.

    settings['more'] is left out, so it stays the same when the user adds to the experiment.
    """
    first = _strategy(settings).first_rows(settings, settings['plan']['rounds'][0], _rules(settings, valid))
    design = [VERSION, _rated(settings), settings.get('own'), settings.get('start'), settings.get('measure'), settings['plan'], first]
    # Sorted keys: settings read back from disk may list them in another order.
    return hashlib.sha256(json.dumps(design, sort_keys=True).encode()).hexdigest()
