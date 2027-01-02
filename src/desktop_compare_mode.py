"""Comparing several tactics: what the app supplies to desktop_compare and reads back from it."""
import copy
import hashlib
import json
import threading

import desktop_compare as compare
import desktop_legality as legality
import desktop_points as points
import desktop_role_duty as role_duty
import desktop_tactical_analysis as tactical_analysis
import fm27_tactic_pool

NEARLY = .9  # the part of its matches after which early leaving is no longer switched
PARTS = ('mentality', 'instructions', 'native_extra_team_bits', 'phases')


def signature(tactic):
    return json.dumps({part: tactic[part] for part in PARTS}, sort_keys=True)


def chosen(app, data, scenario):
    """The tested tactics of a request as entries, with the duties an older version left out."""
    wanted = {'profile': fm27_tactic_pool.PROFILE, 'enabled': False, 'entries': data.get('tactics')}
    pool = fm27_tactic_pool.normalize(wanted)
    if not 2 <= len(pool['entries']) <= compare.MOST:
        raise ValueError(f'请选择 2–{compare.MOST} 套测试战术')
    corrected, _ = role_duty.correct(app, {**scenario, 'away_tactic_pool': pool})
    found, names, named = [], {}, []
    for entry in corrected['away_tactic_pool']['entries']:
        team = copy.deepcopy(scenario['teams'][0])
        try:
            # As the app itself reads it: unknown values are refused, missing ones filled in.
            team = app.validate_scenario({**scenario, 'teams': [fm27_tactic_pool.apply(team, entry), scenario['teams'][1]]})['teams'][0]
        except ValueError as error:
            raise ValueError(f'“{entry["name"]}”：{error}')
        named.append((entry['name'], legality.check(app, team)))
        mark = signature(team)
        if mark in names:
            raise ValueError(f'“{names[mark]}”与“{entry["name"]}”战术相同，请只选其中一套')
        names[mark] = entry['name']
        found.append({key: value for key, value in fm27_tactic_pool.entry_from_team(team, entry['name']).items() if key != 'weight'})
    legality.refuse(named)
    return found


_SHARED, _LOCK = {}, threading.Lock()


def shared(app, settings, bases):
    """Whether matches between two listed tactics can count for both: equal teams, both venues, and the
    same match input to the last byte from either side."""
    contexts = settings['contexts']
    homes = {settings['opponent_tactics'][row['entry']]: index for index, row in enumerate(contexts)
             if row.get('matchup') == 'even' and not row['reverse']}
    homes.pop(None, None)
    if not homes or not settings['home_away']:
        return False
    key = hashlib.sha256(json.dumps([settings['tactics'], settings['opponent_tactics'], contexts, bases],
                                    sort_keys=True).encode('utf8')).hexdigest()
    with _LOCK:
        found = _SHARED.get(key)
    if found is None:
        planned = tactical_analysis.PlannedScenarios(app, {**settings, 'shared': False}, bases)
        order = list(homes)

        def same(a, b):
            there = app.encode_scenario(planned.build(b, homes[a]))
            away = next(index for index, row in enumerate(contexts) if row['reverse'] and row['base'] == contexts[homes[b]]['base'])
            return app.encode_scenario(planned.build(a, away)) == there
        # Each tactic once as the tested one and once as the opponent.
        found = all(same(a, b) for a, b in zip(order, order[1:] + order[:1]))
        with _LOCK:
            while len(_SHARED) >= 8:
                del _SHARED[next(iter(_SHARED))]
            _SHARED[key] = found
    return found


def plan(app, data, scenario, opponents, home_away):
    """The checked settings of a comparison, before its size is known. ``opponents`` as from experiment_opponents."""
    tactics = chosen(app, data, scenario)
    marks = {signature(entry['tactic']): index for index, entry in enumerate(tactics)}
    names, entries = [], {}
    contexts, opponent_tactics = [], []
    for base, (name, matchup, fixed) in enumerate(opponents):
        mark = signature(fixed['teams'][1]), name
        if mark not in entries:
            entries[mark] = len(names)
            names.append(name)
            opponent_tactics.append(marks.get(mark[0]))
        contexts += [dict(base=base, entry=entries[mark], reverse=reverse, side=reverse, opponent=name,
                          **({'matchup': matchup} if matchup else {})) for reverse in range(1 + home_away)]
    settings = dict(kind='compare', compare=compare.VERSION, figures=points.saved(), side=0, home_away=home_away, tactics=tactics,
                    opponent_names=names, opponent_tactics=opponent_tactics, contexts=contexts, seed_start=0, seed_step=1)
    app.require_prepared_inputs(len(tactics) * len(contexts))
    settings['shared'] = shared(app, settings, [base for _, _, base in opponents])
    return settings


def size(app, settings, data):
    """Set how many matches each tactic plays. Returns the estimate for the form."""
    matches, drop = data.get('matches'), data.get('drop', False)
    if type(matches) is not int or not 1 <= matches <= app.MAX_ATTRIBUTE_MATCHES or type(drop) is not bool:
        raise ValueError('请输入每套战术的有效场数')
    settings['drop'] = drop
    estimate = compare.size(settings, matches)
    estimate.update(tactics=len(settings['tactics']), opponents=len(settings['opponent_names']), contexts=len(settings['contexts']),
                    shared=settings['shared'])
    if estimate['total'] > app.MAX_ATTRIBUTE_MATCHES:
        estimate['problem'] = f'共 {estimate["total"]:,} 场，超过十万场；请减少战术、对手或场数'
    elif drop and not estimate['can_drop']:
        estimate['problem'] = f'提前淘汰需要每套战术至少 {estimate["drop_least"]:,} 场'
    return estimate


def build(app, settings, team, tactic):
    fm27_tactic_pool.apply(team, {**settings['tactics'][tactic], 'weight': 1})


def label_for(settings, context):
    """The match input that stands for a context when an experiment is saved: the first tactic's."""
    return compare.label(settings, compare.layout(settings).cell[0, context])


def table(runs, settings):
    return compare.evaluate(settings, runs)


split = compare.split


def stage_text(table):
    return f'比较战术 · 第 {table["round"]}/{table["rounds"]} 轮' if table['rounds'] > 1 else '比较战术'


def drop_state(job):
    """What the page shows of early leaving in a comparison of three or more tactics; None for other experiments."""
    settings = job.get('tactical_screen') or {}
    if 'compare' not in settings or len(settings['tactics']) < 3 or 'series' in job:
        return None
    return dict(on=settings['drop'], refusal=drop_refusal(job), planned=settings['plan']['rounds'] > 1)


def drop_refusal(job):
    """Why early leaving cannot be switched on or off in this experiment now, or None."""
    settings, runner = job.get('tactical_screen') or {}, job.get('_runner')
    if 'compare' not in settings or len(settings['tactics']) < 3 or 'series' in job:
        return '提前淘汰只用于三套或更多战术的比较'
    if not tactical_analysis.supported(settings) or runner and not getattr(runner, 'feeds', True):
        return '此实验进行中不能更改'
    if settings.get('more'):
        return '追加的比赛不提前淘汰'
    if settings['plan']['rounds'] > 1:
        return '从一开始就提前淘汰，不能更改'
    if not compare.looks(settings):
        return '每套战术的场数太少，不能提前淘汰'
    if job['completed'] >= NEARLY * settings['plan']['total']:
        return '比较即将结束'
    return None


def more(job, tactics, matches, dry=False):
    """Add matches for some tactics. Returns how many will be played; ``dry`` leaves the experiment as it is."""
    settings, saved = job['tactical_screen'], job['tactical_report']
    settings = copy.deepcopy(settings) if dry else settings
    return compare.add(settings, saved, tactics, matches)
