"""Presentation data for saved experiments and independently run comparisons."""
import hashlib
import json
import re

import desktop_locale
from desktop_lab_conditions import strength


def numbered_name(base, jobs):
    manual = desktop_locale.localize('手动战术')
    base = (base or manual).strip()[:84].rstrip() or manual
    numbers = [job['auto_name_number'] for job in jobs
               if job.get('auto_name_base') == base and type(job.get('auto_name_number')) is int]
    number = max(numbers, default=0) + 1
    occupied = {job.get('name') for job in jobs}
    while f'{base} #{number:02d}' in occupied:
        number += 1
    return {'name': f'{base} #{number:02d}', 'auto_name_base': base, 'auto_name_number': number}


def run_name(reference, scenario, setups, side=0):
    """What a run without a name of its own is called: its tactic, both tactics, or the A/B comparison."""
    name = scenario['teams'][side].get('tactic_name')
    if reference is None:
        return name
    if setups:
        return f"A/B: {name or desktop_locale.localize('主队')}"
    return ' v '.join((given or desktop_locale.localize('手动战术')).strip()[:40].rstrip()
                      for given in (reference['teams'][side].get('tactic_name'), name))


def tactic_description(scenario, tested_side=0, include_opponent=False):
    team = scenario['teams'][tested_side]
    strategy = ('mentality', 'instructions', 'native_extra_team_bits', 'phases', 'setpieces')
    description = {'name': team.get('tactic_name'), 'team': team.get('name'),
                   'strategy': _digest({key: team.get(key) for key in strategy})}
    if include_opponent:
        opponent = scenario['teams'][1 - tested_side]
        description['opponent'] = {'name': opponent.get('tactic_name'), 'team': opponent.get('name')}
    return description


def _who(team, index):
    player = team['players'][index]
    return player.get('source_uid') or player['name'] or player.get('native_id')


def setup_differences(reference, scenario):
    """What the home team of one scenario has different from that of another, as {key, count, names}.

    count is the number of places, instructions or players, and None where counting says nothing.
    Players are told apart by their own id, not by their place in the squad list."""
    before, after = reference['teams'][0], scenario['teams'][0]
    found = []

    def add(key, count=None, names=()):
        found.append({'key': key, 'count': count, 'names': list(names)[:3]})

    def places(read):
        pairs = [[(read(old), read(new)) for old, new in zip(*cells)] for cells in zip(before['phases'], after['phases'])]
        return sum(any(old != new for old, new in slot) for slot in zip(*pairs))

    def listed(team, values):
        return [_who(team, index) for index in values if index < len(team['players'])]

    if before['mentality'] != after['mentality']:
        add('mentality')
    for key, read in (('positions', lambda cell: cell['position']), ('roles', lambda cell: (cell['role'], cell['duty'])),
                      ('player_instructions', lambda cell: (cell['instructions'], cell.get('target_player'), cell.get('target_position')))):
        if count := places(read):
            add(key, count)
    count = sum(before['instructions'].get(key) != after['instructions'].get(key) for key in before['instructions'] | after['instructions'])
    count += before.get('native_extra_team_bits') != after.get('native_extra_team_bits')
    if count:
        add('instructions', count)
    # Starting places, the squad around them, and the players who are in both.
    lineups = [listed(team, team['lineup']) for team in (before, after)]
    if count := sum(old != new for old, new in zip(*lineups)):
        add('lineup', count)
    squads = [{_who(team, index): player for index, player in enumerate(team['players'][:team.get('roster_size', len(team['players']))])}
              for team in (before, after)]
    joined = [player['name'] for who, player in squads[1].items() if who not in squads[0]]
    left = [who for who in squads[0] if who not in squads[1]]
    if joined or left:
        add('squad', max(len(joined), len(left)), joined)
    changed = [player['name'] for who, player in squads[1].items() if who in squads[0] and any(
        player.get(key) != squads[0][who].get(key) for key in ('attributes', 'native_profile'))]
    if changed:
        add('attributes', len(changed), changed)
    routines = [{key: value for key, value in team['setpieces'].items() if key != 'role_priorities'} for team in (before, after)]
    priorities = [{key: listed(team, values) for key, values in team['setpieces'].get('role_priorities', {}).items()} for team in (before, after)]
    if routines[0] != routines[1] or priorities[0] != priorities[1]:
        add('setpieces')
    for key, read in (('takers', lambda team: {name: listed(team, values) for name, values in team['takers'].items()}),
                      ('captains', lambda team: listed(team, team['captains'])), ('opposition', lambda team: team['opposition'])):
        if read(before) != read(after):
            add(key)
    return found


def compared_setups(asked, reference, scenario):
    """How an A/B experiment names its two sides when A is a kept setup; None for two tactics of the list."""
    if not isinstance(asked, dict) or asked.get('kind') not in ('saved', 'imported') or not reference:
        return None
    saved_at = asked.get('saved_at')
    return {'kind': asked['kind'], 'saved_at': saved_at if type(saved_at) in (int, float) else None,
            'differences': setup_differences(reference, scenario)}


def old_tactics(job):
    """Recover labels for an older experiment from its own stored scenarios."""
    found = {}
    schedule = job.get('schedule', {})
    variants = ((label, row.get('group'), row.get('tested_side')) for label, row in schedule.items()
                if isinstance(row, dict)) if schedule else (
        (group, group, job.get('episode_settings', {}).get('tested_side', 0)) for group in ('A', 'B')
    )
    for label, group, side in variants:
        if group not in ('A','B') or side not in (0,1) or group in found or not re.fullmatch(r'[AB](?:_\d+_[HA])?', label):
            continue
        try:
            path = job['_dir'] / f'{label}.json'
            if path.stat().st_size > 2_000_000:
                continue
            scenario = json.loads(path.read_text(encoding='utf8'))
            found[group] = tactic_description(scenario, side, include_opponent=not schedule)
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            continue
    return found


def _played(job):
    """{A or B: (a scenario as it is played, the tested side)} from the stored inputs of a run. The matches are made
    from these, also after a pause or when more are added."""
    settings = job.get('tactical_screen') or job.get('attribute_screen')
    read = lambda name: json.loads((job['_dir'] / name).read_text(encoding='utf8'))
    provenance = read('provenance.json')
    if provenance.get('sampling_bases'):
        context = settings['contexts'][0]
        files = {'B': (provenance['sampling_bases'][context['base']][0], settings['side'])}
    elif settings:
        case = settings['cases'][0]
        entry = (case.get('entries') or [case])[0]
        files = {'B': (entry['variant'] + '.json', entry.get('side', case.get('side', settings['side'])))}
    else:
        files, schedule = {}, job.get('schedule') or {}
        for label in schedule or job['team_names']:
            spec = schedule.get(label) or {}
            side = spec.get('tested_side', (job.get('episode_settings') or {}).get('tested_side', 0))
            files.setdefault(spec.get('group', label), (label + ('_pool0' if provenance.get('pool') else '') + '.json', side))
    return provenance, {group: (read(name), side) for group, (name, side) in sorted(files.items())}


UNREADABLE = (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError)


def board_teams(job, groups):
    """How strong the two teams of a run with the players of the board are, from its own stored inputs:
    {own: [average attribute, one for A and B each if they differ], other, standard: whether only the opponents
    were given standard players}. None where both teams are standard ones or come from a save."""
    conditions, settings = job.get('run_conditions') or {}, job.get('tactical_screen') or job.get('attribute_screen')
    if (job.get('season') or job.get('experiment_type') == 'save_opponents' or conditions.get('matchup') or conditions.get('matchups')
            or settings and settings.get('players') != 'edited'):
        return None
    try:
        provenance, played = _played(job)
        if provenance.get('save_source'):
            return None
        found = {group: tuple(strength(scenario['teams'][index], groups) for index in (side, 1 - side))
                 for group, (scenario, side) in played.items()}
    except UNREADABLE:
        return None
    own = [pair[0] for pair in found.values()]
    return dict(own=own if len(set(own)) > 1 else own[:1], other=found['B'][1], standard=bool(conditions.get('opponent_ca')))


def played_familiarity(job):
    """[tested team, opponent]: the tactical familiarity a lab, search or comparison is played with, from its stored
    inputs. None where the engine works it out."""
    if not (job.get('tactical_screen') or job.get('attribute_screen')):
        return None
    try:
        scenario, side = _played(job)[1]['B']
        return [scenario['experimental_execution'][index]['understanding'] for index in (side, 1 - side)]
    except UNREADABLE:
        return None


def _digest(value):
    document = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(document.encode('utf8')).hexdigest()


def comparison_context(scenario, engine, seeds, *, save=None, opponents=None,
                       rounds=None, pool_draws=None, fixture=None, conditions=None):
    """Compare the B result while allowing changes to the tested team and its tactic."""
    own = scenario['teams'][0]
    compatibility = {
        'engine': engine.get('actual_dll_sha256'),
        'resources': engine.get('resource_fingerprint'),
        'fixture': fixture,
        'team': own.get('roster_source') or own['name'],
        'rules': scenario.get('rules'),
        'importance': scenario.get('match_importance'),
        'execution': scenario.get('experimental_execution'),
        'controlled_start': 'controlled-start-v3',
    }
    if save is None:
        pool = scenario.get('away_tactic_pool')
        compatibility['opponents'] = pool if pool and pool.get('enabled') else scenario['teams'][1]
    else:
        compatibility.update(save=save, opponents=sorted(opponents),
                             team=own.get('roster_source', {}).get('club_uid'), two_rounds=bool(rounds))
    if conditions:
        compatibility['conditions'] = conditions
    report_seeds = sorted(rounds[-1]['seeds'] if rounds else seeds)
    sample = {'seeds': report_seeds}
    if pool_draws is not None:
        sample['draws'] = [pool_draws[seed] for seed in report_seeds]
    return {'settings': _digest(compatibility), 'sample': _digest(sample)}
