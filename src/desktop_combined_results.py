"""The record of one tactic: every match it played, against whom and how it went.

A tactic is recognised by its content, whatever its name. The engine's input records are split into
the two teams' tactics, each read as if its team played at home, and the setting: squads and line-ups,
set pieces with takers and captain, familiarity, match settings and engine. A match is the input with its seed. Experiments that played the same input
with the same seed played the same match, whichever tactic each of them was testing.

New experiments save these fingerprints for every match input in fingerprint.json, with the
versions of the app. Older ones are worked out from their saved inputs when first asked for. What is needed of a
finished experiment is kept in a cache folder beside the experiments. A match whose inputs cannot be
established is left out and counted.
"""
import hashlib
import json
import math
import queue
import struct
import threading
import time
from array import array
from collections import Counter
from itertools import chain

import desktop_legality as legality
import desktop_match_files as match_files

VERSION = 4
CACHE = 'combined-cache'
SHARE = 100  # tactics of one experiment from which on separate processes work them out
FINGERPRINTS = 'fingerprint.json'
UNNAMED = '当前对手'  # what the app calls an opponent without a name
TURNED = {'underdog': 'favourite', 'favourite': 'underdog'}  # the team quality as the other team sees it
# Input record kinds that make up a team's tactic. Every other record describes the setting.
PARTS = {'mentality': (3,), 'team': (2, 60), 'positions': (4, 5, 7, 14, 18), 'player': (6,),
         'opposition': (20, 21)}
TACTIC_KINDS = frozenset(kind for kinds in PARTS.values() for kind in kinds)
CONDITIONS = (61, 63)  # familiarity and match importance, which the page shows by name
PLAYERS = (1, 11, 15, 17)
SETPIECES = (30, 31, 40, 41, 42, 43, 44, 45, 46, 47, 64)  # with takers and captain
MOST_SETUPS = 20  # different squads, set pieces or engines that a tactic's record tells apart
ENGINE_FIELDS = ('native_dll_sha256', 'engine_resource_fingerprint', 'fixture_sha256', 'host_sha256')

_memory = {}
_catalogue = (None, None)
_queue = []
_progress = {'done': 0, 'total': 0, 'name': ''}
_worker = None
_guard = threading.Lock()


def _digest(*parts):
    return hashlib.sha256(json.dumps(parts, separators=(',', ':'), sort_keys=True).encode('utf8')).hexdigest()[:20]


def _rows(rows):
    """The digest of some input records."""
    return hashlib.sha256(array('I', chain.from_iterable(rows)).tobytes()).hexdigest()[:20]


def _records(app, scenario):
    config = app.encode_scenario(scenario, absolute=True, began=legality.PLAYED)
    count = struct.unpack_from('<I', config, 8)[0]
    # Stable: records with the same place keep their order, which is meaningful for priority lists.
    # The switch of the host's own check changes nothing in a match.
    return sorted((row for row in struct.iter_unpack('<5I', config[12:12 + 20 * count]) if row[0] != legality.HOST_CHECK),
                  key=lambda row: row[:4])


def _swap(app, scenario):
    """Exchange home and away, as the labs do."""
    teams = scenario['teams']
    scenario['teams'] = [app.transplant_team(teams[1], 0), app.transplant_team(teams[0], 1)]
    if 'experimental_execution' in scenario:
        scenario['experimental_execution'] = scenario['experimental_execution'][::-1]


def _generated(generation, side):
    """What the game itself makes a team's tactic from, if it does."""
    if not generation:
        return None
    payload = bytes.fromhex(generation['payload_hex'])[8 + 288 * side:8 + 288 * (side + 1)]
    return None if struct.unpack_from('<I', payload, 272)[0] else payload.hex()


def fingerprint(app, scenario, engine, known=None):
    """Each team's tactic, its parts and the setting, as digests.

    ``setting`` is everything but the two tactics, seen from that team; ``setup`` leaves out
    familiarity and importance as well, and ``about`` says what it consists of. ``known`` is a team's side and its result, if only the other
    team's tactic has changed since.
    """
    scenario = app.tactical_analysis.copied(scenario)
    generation = scenario.pop('native_generation', None)
    for team in scenario['teams']:
        team.setdefault('roster_size', len(team['players']))
    sides, surplus = [], []
    for side in (0, 1):
        if known and known[0] == side:
            sides.append(known[1])
            continue
        if side:
            # The home side holds fewer players than the away side. Who does not fit still counts for the setting.
            team, room = scenario['teams'][1], len(app.DEFAULT['teams'][0]['players'])
            if team['roster_size'] > room:
                surplus, team['roster_size'] = team['players'][room:team['roster_size']], room
            _swap(app, scenario)
        records = _records(app, scenario)
        tactic = [row for row in records if row[1] == 0 and row[0] in TACTIC_KINDS]
        rest = [row for row in records if row[0] not in TACTIC_KINDS]
        made = _generated(generation, side)
        around = [engine, generation, side] if generation else [engine]
        around += [surplus] if surplus else []
        about = {name: _rows(row for row in rest if row[0] in kinds and row[1] == of)
                 for name, kinds, of in (('players', PLAYERS, 0), ('rival_players', PLAYERS, 1),
                                         ('setpieces', SETPIECES, 0), ('rival_setpieces', SETPIECES, 1))}
        if surplus:
            about['rival_players'] = _digest(about['rival_players'], surplus)
        about['engine'] = _digest(_rows(row for row in rest if row[0] not in PLAYERS + SETPIECES + CONDITIONS),
                                  engine, *([generation, side] if generation else []))
        sides.append({'tactic': _digest(_rows(tactic), made) if made else _rows(tactic),
                      'parts': {name: _rows(row for row in tactic if row[0] in kinds) for name, kinds in PARTS.items()},
                      'setting': _digest(_rows(rest), *around),
                      'setup': _digest(about), 'about': about})
    return sides


def _read(directory, name):
    """A file of an experiment, loose or packed."""
    try:
        return match_files.read(directory, name)
    except ValueError as error:  # a damaged pack
        raise OSError(str(error)) from error


class _Experiment:
    """Finds the inputs behind each label of one experiment."""

    def __init__(self, app, job, provenance):
        self.app, self.job, self.provenance = app, job, provenance
        self.directory = job['_dir']
        self.engine = [provenance[key] for key in ENGINE_FIELDS]
        self.hashes = dict(provenance.get('config_hashes') or {})
        for item in provenance.get('configs') or []:
            self.hashes[item['config_file'][:-4]] = item['config_sha256']
        self.settings = job.get('tactical_screen') or None
        self.planned = bool(self.settings) and app.tactical_analysis.planned(self.settings)
        self._bases = None
        self.opponents = {}
        self.sides = {}
        for details in (self.settings, job.get('attribute_screen')):
            for case in (details or {}).get('cases') or []:
                for entry in case.get('entries') or [case]:
                    side = entry.get('side', case.get('side', details.get('side')))
                    for key in ('variant', 'baseline'):
                        if key in entry and side is not None:
                            self.sides[entry[key]] = side
        self.baselines = {entry['baseline'] for case in (self.settings or {}).get('cases') or []
                          for entry in case.get('entries') or [] if 'baseline' in entry}
        self.stored = _stored(app, self.directory)

    def whole(self, variant):
        """Whether the tactic was entered as it is (A, B, own tactic, a rated or picked tactic), not a trial change."""
        if 'compare' in (self.settings or {}):
            return True
        if self.planned:
            options = self.app.tactical_analysis.planner(self.settings).parse_label(self.settings, variant)[0]
            best = 'best' in self.settings
            return not options or best and (variant[0] == 'T' or bool(self.settings.get('rating')))
        return not self.settings or variant in self.baselines

    def bases(self):
        if self._bases is None:
            found = []
            for name, digest in self.provenance['sampling_bases']:
                content = _read(self.directory, name)
                if hashlib.sha256(content).hexdigest() != digest:
                    raise ValueError(name)
                found.append(json.loads(content))
            self._bases = found
        return self._bases

    def rebuilt(self, variant, payload):
        """The input of a plan's label that has no saved document, rebuilt and matched to what was sent.

        Duties and player instructions are taken from the sent records: earlier versions sent no duty
        with a changed role, and kept instructions that this version drops.
        """
        app, settings, analysis = self.app, self.settings, self.app.tactical_analysis
        active, number = analysis.planner(settings).parse_label(settings, variant)
        where = settings['contexts'][number]
        scenario = analysis.copied(self.bases()[where['base']])
        team = scenario['teams'][settings['side']]
        if 'best' in settings:
            analysis.best_mode().build(app, settings, team, active)
        elif 'compare' in settings:
            analysis.compare_mode().build(app, settings, team, active)
        else:
            for index in active:
                analysis.apply_edit(team, settings['options'][index])
        if where['reverse']:
            _swap(app, scenario)
        if payload[:8] == b'FM27CFG1':
            records = list(struct.iter_unpack('<5I', payload[12:]))
            sent = {(row[1], row[2]): row[3] << 32 | row[4] for row in records if row[0] == 14}
            instructions = {}
            for row in records:
                if row[0] == 6:
                    instructions.setdefault((row[1], row[2]), {})[str(row[3])] = row[4]
            for side, team in enumerate(scenario['teams']):
                for phase, cells in enumerate(team['phases']):
                    for index, cell in enumerate(cells):
                        slot = phase * 16 + (app.OOP_MAP[side][index] if phase else index)
                        cell['duty'] = str(sent.get((side, slot), app.DEFAULT['teams'][side]['phases'][phase][index].get('duty')))
                        cell['instructions'].update(instructions.get((side, slot), {}))
        return scenario

    def input_file(self, variant, stem):
        name = f'{stem}.bin'
        if self.settings and 'best' in self.settings and not match_files.exists(self.directory, name):
            name = f'{self.app.tactical_analysis.best_mode().file_stem(variant)}.bin'
        return name

    def scenario(self, variant, stem):
        """(scenario, sent input, None), or (None, None, why it cannot be established)."""
        name = self.input_file(variant, stem)
        try:
            payload = _read(self.directory, name)
            if stem in self.hashes and hashlib.sha256(payload).hexdigest() != self.hashes[stem]:
                return None, None, 'inputs'
            document = name[:-len('.bin')] + '.json'
            if match_files.exists(self.directory, document):
                scenario = json.loads(_read(self.directory, document))
            elif self.planned:
                scenario = self.rebuilt(variant, payload)
            else:
                return None, None, 'inputs'
        except OSError:
            return None, None, 'inputs'
        except (ValueError, KeyError, IndexError, TypeError):
            return None, None, 'version'
        try:
            same = legality.same_input(self.app.encode_scenario(scenario, began=legality.PLAYED), payload)
        except (ValueError, KeyError, IndexError, TypeError, struct.error):
            same = False
        return (scenario, payload, None) if same else (None, None, 'version')

    def side_and_context(self, variant):
        spec = (self.job.get('schedule') or {}).get(variant) or {}
        context = {}
        if self.planned:
            number = self.app.tactical_analysis.planner(self.settings).parse_label(self.settings, variant)[1]
            context = self.settings['contexts'][number]
        side = spec.get('tested_side', context.get('side', self.sides.get(variant)))
        if side is None:
            side = (self.job.get('attribute_screen') or {}).get('side', 0)
        return side, spec, context


def _text(value):
    return value if isinstance(value, str) else ''


def _stem(experiment, variant, entry):
    return variant if entry is None or not experiment.provenance.get('pool') else f'{variant}_pool{entry}'


def _entry(app, experiment, variant, scenario, payload):
    """What is saved of one match input."""
    tested, place = experiment.side_and_context(variant)[0], None
    if experiment.planned:
        # The tactics of a plan meet the same opponents: these are worked out once.
        number = app.tactical_analysis.planner(experiment.settings).parse_label(experiment.settings, variant)[1]
        place = number, *scenario['teams'][tested]['lineup']
    sides = fingerprint(app, scenario, experiment.engine, experiment.opponents.get(place))
    if place:
        experiment.opponents[place] = 1 - tested, sides[1 - tested]
    sides = [{**side, 'name': _text(team.get('tactic_name'))} for side, team in zip(sides, scenario['teams'])]
    return {'bin': hashlib.sha256(payload).hexdigest(), 'sides': sides,
            'match': _digest(sides[0]['tactic'], sides[1]['tactic'], sides[0]['setting']),
            'familiarity': [_familiarity(value) for value in scenario.get('experimental_execution') or (None, None)],
            'importance': scenario.get('match_importance')}


def _familiarity(value):
    """A team's familiarity as the page shows it: one number, or one for each of its parts."""
    if isinstance(value, dict):
        parts = [str(part) for part in value.values()]
        return parts[0] if len(set(parts)) == 1 else '/'.join(parts)
    return None if value is None else str(value)


# Saved fingerprints -------------------------------------------------------------

def _stored(app, directory):
    try:
        saved = json.loads((directory / FINGERPRINTS).read_text(encoding='utf8'))
        if saved['version'] == VERSION and saved['defaults'] == _digest(app.DEFAULT):
            return saved['inputs']
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return {}


class Recorder:
    """Saves the fingerprints of a run's match inputs while its matches are played.

    They are worked out one at a time in a thread of their own, which rests three times as long as it works, so that
    the matches go on. Closing never waits for the rest, and a run never fails by it: what is missing is
    worked out from the saved inputs when the experiment is read.
    """

    def __init__(self, app, job, items=()):
        self.app, self.job = app, job
        self.waiting, self.stop = queue.SimpleQueue(), threading.Event()
        for item in items:
            self.waiting.put(item)
        self.thread = threading.Thread(target=self._work, daemon=True)
        self.thread.start()

    def add(self, variant, stem, scenario):
        self.waiting.put((variant, stem, scenario))

    def close(self):
        self.stop.set()
        self.waiting.put(None)
        self.thread.join()

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.close()

    def _work(self):
        app, directory, experiment, before = self.app, self.job['_dir'], None, 0
        try:
            while not self.stop.is_set() and (item := self.waiting.get()):
                began = time.perf_counter()
                if experiment is None:
                    experiment = _Experiment(app, self.job, json.loads((directory / 'provenance.json').read_text(encoding='utf8')))
                    inputs = experiment.stored
                    before = len(inputs)
                variant, stem, scenario = item
                if stem not in inputs:
                    inputs[stem] = {**_entry(app, experiment, variant, scenario, app.encode_scenario(scenario, began=legality.PLAYED)),
                                    'tested': experiment.side_and_context(variant)[0], 'whole': experiment.whole(variant)}
                    self.stop.wait(3 * (time.perf_counter() - began))
        except Exception:
            pass
        try:
            if experiment and len(inputs) > before:
                from desktop_storage import write_text_atomic
                write_text_atomic(directory / FINGERPRINTS, [json.dumps(
                    {'version': VERSION, 'app_version': app.APP_VERSION, 'fork_version': app.FORK_VERSION, 'defaults': _digest(app.DEFAULT), 'inputs': inputs},
                    ensure_ascii=False, separators=(',', ':'))])
        except OSError:
            pass


def _solve(experiment, variant, stem):
    """What is saved of one tactic's input, or why it cannot be established (a text)."""
    app = experiment.app
    try:
        saved = experiment.stored.get(stem)
        # A saved fingerprint counts as long as the input it was made from is unchanged.
        if (saved and hashlib.sha256(_read(
                experiment.directory, experiment.input_file(variant, stem))).hexdigest() == saved['bin']):
            return saved
        scenario, payload, reason = experiment.scenario(variant, stem)
        return reason or _entry(app, experiment, variant, scenario, payload)
    except OSError:
        return 'inputs'
    except (ValueError, KeyError, IndexError, TypeError, struct.error):
        return 'version'


def prepare(app, job, runs, step=lambda done: None, solved=None):
    """What the record of a tactic needs of one experiment's finished matches.

    ``solved`` holds _solve() results by file stem, where they were worked out beforehand.
    """
    tactics, settings, inputs, matches, excluded = [], [], [], [], Counter()
    data = {'tactics': tactics, 'settings': settings, 'inputs': inputs, 'matches': matches, 'excluded': excluded}
    if job.get('experiment_type') == 'setpiece_episode':
        excluded['setpiece'] += len(runs)
        return data
    try:
        provenance = json.loads((job['_dir'] / 'provenance.json').read_text(encoding='utf8'))
        experiment = _Experiment(app, job, provenance)
    except (OSError, ValueError, KeyError, TypeError):
        excluded['record'] += len(runs)
        return data
    resolved, known = {}, {}
    groups = {((job.get('schedule') or {}).get(run['variant']) or {}).get('group', run['variant']) for run in runs}
    matchup = (job.get('run_conditions') or {}).get('matchup') or {}

    def index(table, *value):
        """The place of a value in its table, where equal ones are kept once."""
        key = id(table), json.dumps(value, sort_keys=True)
        if key not in known:
            known[key] = len(table)
            table.append(value[0])
        return known[key]

    def resolve(variant, pool):
        stem = _stem(experiment, variant, pool.get('index') if pool else None)
        saved = (solved or {}).get(stem)
        if saved is None:
            saved = _solve(experiment, variant, stem)
        if isinstance(saved, str):
            return saved
        try:
            tested, spec, context = experiment.side_and_context(variant)
            whole = experiment.whole(variant)
        except (ValueError, KeyError, IndexError, TypeError):
            return 'version'
        snapshot = (job.get('tactic_snapshots') or {}).get(spec.get('group', variant)) or {}
        names = ['', '']
        names[tested] = saved['sides'][tested]['name'] or _text(snapshot.get('name'))
        names[1 - tested] = (_text((pool or {}).get('name')) or _text(spec.get('opponent'))
                             or _text(context.get('opponent')))
        if names[1 - tested] in ('', UNNAMED):
            names[1 - tested] = saved['sides'][1 - tested]['name']
        quality = spec.get('matchup') or context.get('matchup') or matchup.get('id')
        sides = [None, None]
        for side, own in enumerate(saved['sides']):
            level = quality if side == tested else TURNED.get(quality, quality)
            place = index(settings, {
                'id': own['setting'], 'quality': level, 'importance': saved['importance'], 'setup': own['setup'], 'about': own['about'],
                'familiarity': saved['familiarity'][::-1] if side else saved['familiarity']})
            sides[side] = [index(tactics, {'id': own['tactic'], 'name': names[side], 'parts': own['parts']}), place,
                           int(side != tested or whole)]
        return index(inputs, {'match': saved['match'], 'sides': sides, 'tested': tested,
                              # Which of the two it was, if the experiment compares A and B.
                              'group': spec.get('group', variant) if groups == {'A', 'B'} else ''}, stem)

    for number, run in enumerate(runs):
        if not number % 100:
            step(number)
        if run.get('verified') is False:
            excluded['unverified'] += 1
            continue
        pool = run.get('tactic_pool_entry')
        key = run['variant'], pool.get('index') if pool else None
        if key not in resolved:
            resolved[key] = resolve(run['variant'], pool)
        if isinstance(resolved[key], str):
            excluded[resolved[key]] += 1
            continue
        score, teams = run['result']['score'], (run.get('statistics') or {}).get('teams')
        try:
            xg = [float(team['xg']) for team in teams]
        except (KeyError, TypeError, ValueError):
            xg = []
        if len(xg) != 2 or not all(map(math.isfinite, xg)):
            excluded['noxg'] += 1
            continue
        matches.append([resolved[key], run['seed'], *score, *xg])
    return data


# Reading and caching -------------------------------------------------------------

def _match_rows(app, job):
    """The finished matches, through the app's own readers and without their evidence."""
    with app.HISTORY_LOCK:
        with app.LOCK:
            if 'runs' in job:
                return list(job['runs'])
            if '_page_runs' in job:
                return job['_page_runs']
        if '_log' in job:
            return app.read_log(job, False)
        from desktop_storage import read_page_runs
        return read_page_runs(job['_dir'])


def _key(app, job):
    # The encoding of inputs comes from the app's defaults, so another version reads again.
    return [VERSION, _digest(app.DEFAULT), job.get('completed'), job.get('finished'), job.get('status')]


def _cached(app, job):
    """The prepared experiment, or None if it must be read (again)."""
    key = _key(app, job)
    data = _memory.get(job['id'])
    if data is None:
        try:
            data = json.loads((app.RUNS.parent / CACHE / f'{job["id"]}.json').read_text(encoding='utf8'))
        except (OSError, ValueError):
            return None
    if data.get('key') != key:
        return None
    _memory[job['id']] = data
    return data


def _playing(app):
    with app.LOCK:
        return any(job.get('status') == 'running' for job in app.JOBS.values())


def _solved(app, job, runs, key):
    """The fingerprints of a large experiment's tactics, worked out in separate processes.

    Every finished share is added to a file, from which a later start goes on.
    """
    if job.get('experiment_type') == 'setpiece_episode':
        return None
    try:
        provenance = json.loads((job['_dir'] / 'provenance.json').read_text(encoding='utf8'))
        experiment = _Experiment(app, job, provenance)
        todo = {}
        for run in runs:
            pool = run.get('tactic_pool_entry')
            stem = _stem(experiment, run['variant'], pool.get('index') if pool else None)
            todo[stem] = run['variant']
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if len(todo) < SHARE:
        return None
    folder = app.RUNS.parent / CACHE
    part = folder / f'{job["id"]}.part'
    solved = {}
    try:
        lines = part.read_text(encoding='utf8').split('\n')
        if json.loads(lines[0]) == key:
            for line in lines[1:]:
                solved.update(json.loads(line))
    except (OSError, ValueError, IndexError):
        pass  # No such file, or its last line was cut off; what was read before it stands.
    try:
        folder.mkdir(exist_ok=True)
        part.write_text('\n'.join([json.dumps(key), *([json.dumps(list(solved.items()))] if solved else [])]),
                        encoding='utf8')
    except OSError:
        pass

    def emit(share):
        solved.update(share)
        _progress.update(match=len(solved), matches=len(todo), unit='tactics')
        try:
            with open(part, 'a', encoding='utf8') as stream:
                stream.write('\n' + json.dumps(share))
        except OSError:
            pass

    emit([])
    import desktop_combined_workers
    slim = {name: job.get(name) for name in ('id', 'tactical_screen', 'attribute_screen')}
    slim.update(_dir=str(job['_dir']), engine=app.ENGINE_COMPATIBILITY)
    # Whatever the processes leave undone, prepare() works out itself.
    desktop_combined_workers.solve(slim, provenance, [(variant, stem) for stem, variant in todo.items()
                                                      if stem not in solved], emit, lambda: _playing(app))
    return solved


def forget(app, key):
    """Remove what was prepared from a deleted experiment."""
    _memory.pop(key, None)
    for ending in ('json', 'names', 'part'):
        try:
            (app.RUNS.parent / CACHE / f'{key}.{ending}').unlink(missing_ok=True)
        except OSError:
            pass


def _build(app, job):
    if job['id'] not in app.JOBS:
        return
    key = _key(app, job)
    try:
        runs = _match_rows(app, job)
        try:
            solved = _solved(app, job, runs, key)
        except Exception:
            solved = None
        data = prepare(app, job, runs, lambda done: _progress.update(match=done, matches=len(runs), unit='matches')
                       if solved is None else None, solved)
        keep = True
    except Exception:
        # Reported on the page; tried again in the next session.
        data = {'tactics': [], 'settings': [], 'inputs': [], 'matches': [],
                'excluded': {'unreadable': job.get('completed') or 0}}
        keep = False
    # Reading a damaged log can lower the count of finished matches.
    data['key'] = _key(app, job) if keep else key
    if keep:
        from desktop_storage import write_text_atomic
        try:
            folder = app.RUNS.parent / CACHE
            folder.mkdir(exist_ok=True)
            write_text_atomic(folder / f'{job["id"]}.json', [json.dumps(data, ensure_ascii=False, separators=(',', ':'))])
            _save_names(folder, job['id'], data)
            (folder / f'{job["id"]}.part').unlink(missing_ok=True)
        except OSError:
            pass
    # Last, so that an experiment that reads as prepared is also saved.
    _memory[job['id']] = data
    if job['id'] not in app.JOBS:  # deleted in the meantime
        forget(app, job['id'])


def _work(app):
    global _worker
    while True:
        with _guard:
            if not _queue:
                _worker = None
                return
            job = _queue[0]
            _progress.update(name=job.get('name') or job['id'], match=0, matches=job.get('completed') or 0, unit='matches')
        _build(app, job)
        with _guard:
            _queue.pop(0)
            _progress['done'] += 1


def _start(app, jobs):
    global _worker
    with _guard:
        if _worker is None:
            _progress.update(done=0, total=0)
        waiting = {job['id'] for job in _queue}
        added = [job for job in jobs if job['id'] not in waiting]
        _queue.extend(added)
        _progress['total'] += len(added)
        if _worker is None and _queue:
            _worker = threading.Thread(target=_work, args=(app,), daemon=True)
            _worker.start()
        return dict(_progress)


# The results page's filters ------------------------------------------------------

def _names(data):
    """The tested tactics played as a whole and the opponents of one prepared experiment."""
    tactics, opponents = {}, set()
    for entry in data['inputs']:
        tested = entry['tested']
        place, _, whole = entry['sides'][tested]
        if whole:
            tactics[data['tactics'][place]['id']] = data['tactics'][place]['name']
        opponents.add(data['tactics'][entry['sides'][1 - tested][0]]['name'])
    return {'tactics': tactics, 'opponents': sorted(opponents - {''})}


def _save_names(folder, key, data):
    """A small file beside the cache, so that the filters need not read the cache itself."""
    from desktop_storage import write_text_atomic
    write_text_atomic(folder / f'{key}.names', [json.dumps(_names(data), ensure_ascii=False)])


def index(app):
    """The tactics and opponents of every experiment, from what is already small: {id: {...}}.

    A tactic is [fingerprint, name]; the fingerprint is '' where only the name is known without reading
    the experiment's inputs.
    """
    with app.LOCK:
        jobs = [(key, job.get('_dir'), job.get('tactic_snapshots') or {}, job.get('schedule') or {},
                 (job.get('tactic_pool') or {}).get('entries') or []) for key, job in app.JOBS.items()]
    found = {}
    for key, directory, snapshots, schedule, pool in jobs:
        tactics, opponents = {}, set()
        data = _memory.get(key)
        known = _names(data) if data else None
        if not known:
            try:
                known = json.loads((app.RUNS.parent / CACHE / f'{key}.names').read_text(encoding='utf8'))
            except (OSError, ValueError):
                pass
        if known:
            tactics.update(known['tactics'])
            opponents.update(known['opponents'])
        elif directory:
            for entry in _stored(app, directory).values():
                own, other = (entry['sides'][side] for side in (entry['tested'], 1 - entry['tested']))
                if entry['whole']:
                    tactics[own['tactic']] = own['name']
                opponents.add(other['name'])
        names = {name for name in tactics.values()}
        for item in snapshots.values():
            if item.get('name') and item['name'] not in names:
                tactics.setdefault('name:' + item['name'], item['name'])
            opponents.add(_text((item.get('opponent') or {}).get('name')))
        opponents.update(_text(item.get('opponent')) for item in schedule.values())
        opponents.update(_text(item.get('name')) for item in pool if isinstance(item, dict))
        found[key] = {'tactics': [['' if digest.startswith('name:') else digest, name]
                                  for digest, name in tactics.items() if name],
                      'opponents': sorted(opponents - {''})}
    return {'jobs': found}


def request(app, data):
    """The tactics that can be chosen and the record of one of them.

    ``list`` asks for the tactics, ``tactic`` for a record. ``ids`` narrows that record to some
    experiments (None: every one the tactic was in). Changed versions that a search or screen only
    tried are left out: ``variants`` adds them to the list, ``changed`` to the opponents.
    """
    if data.get('index') is True:
        return index(app)
    ids, where, minimum = data.get('ids'), data.get('where') or {}, data.get('minimum') or 0
    opened, tactic = data.get('open') or [], data.get('tactic')
    if (not all(isinstance(value, list) and all(isinstance(item, str) for item in value) for value in (ids or [], opened))
            or not isinstance(where, dict) or type(minimum) is not int or tactic is not None and not isinstance(tactic, str)):
        raise ValueError('战绩请求无效')
    with app.LOCK:
        jobs = [job for job in app.JOBS.values() if job['status'] not in ('queued', 'running') and job.get('completed')
                and job.get('experiment_type') != 'setpiece_episode']
    found = {job['id']: _cached(app, job) for job in jobs}
    missing = sorted((job for job in jobs if found[job['id']] is None), key=lambda job: job.get('completed') or 0)
    ready = [(key, prepared) for key, prepared in sorted(found.items()) if prepared is not None]
    answer = {'preparing': _start(app, missing)} if missing else {}
    # While waiting, the page says how many experiments it has; worked out again only when there are more.
    if missing and (not ready or data.get('have') == len(ready)):
        return answer
    answer['ready'] = len(ready)
    if data.get('list') is True:
        answer['tactics'] = listed(ready, data.get('variants') is True)
        answer['left'] = dict(sum((Counter(prepared['excluded']) for _, prepared in ready), Counter()))
    if tactic in catalogue(ready):
        answer['record'] = record(ready, tactic, ids=ids, changed=data.get('changed') is True, minimum=minimum,
                                  where=where, opened=opened)
    return answer


# Statistics -----------------------------------------------------------------------

def critical(freedom):
    """The two-sided 95% point of Student's t, as on the results page."""
    count, z = math.floor(freedom), 1.959964
    if count <= 10:
        return (12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228)[count - 1]
    return (z + (z ** 3 + z) / (4 * count) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96 * count ** 2)
            + (3 * z ** 7 + 19 * z ** 5 + 17 * z ** 3 - 15 * z) / (384 * count ** 3))


def spread(groups):
    """Variance and degrees of freedom of the average over ``groups``, each a list of (seed, value).

    A group holds the matches of one opponent in one setting at one venue, so differences between
    groups are not taken for luck. Matches with the same seed can move together across groups: their
    deviations are added before squaring, and the larger of this and the variance of independent
    matches counts. Degrees of freedom are Welch's, at most the number of seeds less one. A group of
    one match takes the spread of the others; if every group has only one, they are taken as one
    group. None for a single match.
    """
    total = sum(map(len, groups))
    if total < 2:
        return None
    if max(map(len, groups)) < 2:
        groups = [[item for group in groups for item in group]]
    seeds, terms, singles, squares, freedom = {}, [], 0, 0., 0
    for values in groups:
        count = len(values)
        if count < 2:
            singles += 1
            seeds.setdefault(values[0][0], 0.)
            continue
        mean = math.fsum(value for _, value in values) / count
        own = math.fsum((value - mean) ** 2 for _, value in values)
        squares, freedom = squares + own, freedom + count - 1
        terms.append((count * own / (count - 1) / total ** 2, count - 1))
        scale = math.sqrt(count / (count - 1)) / total
        for seed, value in values:
            seeds[seed] = seeds.get(seed, 0.) + scale * (value - mean)
    alone = singles * squares / freedom / total ** 2
    if alone:
        terms.append((alone, freedom))
    apart = math.fsum(term for term, _ in terms)
    spent = math.fsum(term * term / own for term, own in terms)
    degrees = apart * apart / spent if spent else freedom
    together = math.fsum(value * value for value in seeds.values()) + alone
    return max(apart, together), max(1., min(degrees, len(seeds) - 1))


def _points(match):
    return 3 if match[1] > match[2] else int(match[1] == match[2])


def figures(groups):
    """What the page shows of some matches: [[(seed, goals for, against, xG, opponent xG)]], grouped as for spread()."""
    matches = [match for group in groups for match in group]
    count = len(matches)
    won, drawn = (sum(_points(match) == points for match in matches) for points in (3, 1))
    points, xg, xga = (3 * won + drawn) / count, *(math.fsum(match[place] for match in matches) / count for place in (3, 4))

    def bounds(value, read, least=0.):
        found = spread([[(match[0], read(match)) for match in group] for group in groups])
        if not found:
            return None
        width = critical(found[1]) * math.sqrt(max(found[0], least))
        return [value - width, value + width]
    # Five wins in five do not prove that every match is won: the points vary at least as much as
    # they would with one more win, one more draw and one more defeat.
    more = count + 3
    least = ((9 * (won + 1) + drawn + 1) / more - ((3 * (won + 1) + drawn + 1) / more) ** 2) / more
    between = bounds(points, _points, least)
    return {'n': count, 'won': won, 'drawn': drawn, 'lost': count - won - drawn, 'points': points,
            'points_range': between and [max(0., between[0]), min(3., between[1])], 'xg': xg, 'xga': xga,
            'net': xg - xga, 'net_range': bounds(xg - xga, lambda match: match[3] - match[4])}


# The record of a tactic -------------------------------------------------------------

def _gather(ready, tactic=None):
    """Every match once: {(input, seed): (experiment's data, input's place, result, experiments)}, and what was left out.

    The same match of several experiments counts once. Copies with different results are all left out.
    """
    matches, clashes, left = {}, {}, Counter()
    for job, data in ready:
        inputs = data['inputs']
        if tactic is not None:
            places = {place for place, item in enumerate(data['tactics']) if item['id'] == tactic}
            wanted = {number for number, entry in enumerate(inputs) if places.intersection(side[0] for side in entry['sides'])}
        for number, seed, *result in data['matches']:
            if tactic is not None and number not in wanted:
                continue
            key = inputs[number]['match'], seed
            if key in clashes:
                clashes[key] += 1
            elif key not in matches:
                matches[key] = data, number, result, job
            elif [round(value, 6) for value in matches[key][2]] == [round(value, 6) for value in result]:
                left['duplicate'] += 1
            else:
                del matches[key]
                clashes[key] = 2
    left['conflict'] = sum(clashes.values())
    return matches, left


def catalogue(ready):
    """Every tactic of the prepared experiments by its content: names, matches and experiments."""
    global _catalogue
    key = [(job, data['key']) for job, data in ready]
    if _catalogue[0] == key:
        return _catalogue[1]
    found = {}
    for job, data in ready:
        played = Counter(row[0] for row in data['matches'])
        for number, count in played.items():
            sides = data['inputs'][number]['sides']
            for place, _, whole in sides if sides[0][0] != sides[1][0] else [max(sides, key=lambda side: side[2])]:
                tactic = data['tactics'][place]
                item = found.setdefault(tactic['id'], {'names': Counter(), 'parts': tactic['parts'], 'whole': False,
                                                       'matches': 0, 'jobs': Counter()})
                item['names'][tactic['name']] += count
                item['whole'] = item['whole'] or bool(whole)
                item['jobs'][job] += count
    for data, number, _, _ in _gather(ready)[0].values():
        for tactic in {data['tactics'][side[0]]['id'] for side in data['inputs'][number]['sides']}:
            found[tactic]['matches'] += 1
    same = {}
    for tactic in sorted(found, key=lambda tactic: (not found[tactic]['whole'], -found[tactic]['matches'], tactic)):
        item = found[tactic]
        names = sorted((name for name in item.pop('names').items() if name[0]), key=lambda name: (-name[1], name[0]))
        item['name'], item['also'] = names[0][0] if names else '', [name for name, _ in names[1:]]
        same.setdefault(item['name'], []).append(item)
    for twins in same.values():
        for number, item in enumerate(twins, 1):
            item['variant'] = number if len(twins) > 1 else 0
            item['differs'] = [part for part, digest in item['parts'].items() if digest != twins[0]['parts'][part]]
    _catalogue = key, found
    return found


def _named(tactic, item):
    return {'id': tactic, **{field: item[field] for field in ('name', 'also', 'variant', 'differs', 'whole')}}


def listed(ready, variants=False):
    """The tactics to choose from. Equal names also say in which experiments each was played."""
    return [{**_named(tactic, item), 'matches': item['matches'], 'experiments': len(item['jobs']),
             **({'jobs': sorted(item['jobs'])} if item['variant'] else {})}
            for tactic, item in sorted(catalogue(ready).items(), key=lambda row: (not row[1]['whole'], -row[1]['matches'], row[0]))
            if (variants or item['whole']) and item['matches']]


TOTAL = 'total'  # the name under which the total's row is opened
QUALITIES = ('underdog', 'even', 'favourite', '')


def _circumstances(matches):
    """The circumstances in which the matches differ: {field: [value]}, in the order shown."""
    values = {field: Counter(match[field] for match in matches) for field in ('quality', 'venue', 'familiarity', 'importance')}
    order = {'quality': QUALITIES.index, 'venue': ('home', 'away').index}
    found = {field: sorted(counts, key=order.get(field, lambda value: (len(value), value)))
             for field, counts in values.items() if len(counts) > 1}
    # Squads change with the team quality, so they count as different only within one.
    if len({(match['quality'], match['setup']) for match in matches}) > len(values['quality']):
        setups = Counter(match['setup'] for match in matches).most_common()
        numbers = {setup: str(min(number, MOST_SETUPS + 1)) for number, (setup, _) in enumerate(setups, 1)}
        for match in matches:
            match['setup'] = numbers[match['setup']]
        found['setup'] = sorted({match['setup'] for match in matches}, key=int)
    return found


def _setups(matches):
    """Each numbered setup: what differs from the first one, and the experiments with their group, A or B."""
    found = {}
    for match in matches:
        item = found.setdefault(match['setup'], {'about': match['about'], 'experiments': {}})
        item['experiments'].setdefault(match['experiment'], set()).add(match['group'])
    return {value: {'differs': [name for name, digest in item['about'].items() if digest != found['1']['about'][name]]
                    if int(value) <= MOST_SETUPS else [],
                    'experiments': [[job, groups.copy().pop() if len(groups) == 1 else '']
                                    for job, groups in sorted(item['experiments'].items())]}
            for value, item in sorted(found.items(), key=lambda row: int(row[0]))}


def record(ready, tactic, ids=None, changed=False, minimum=0, where=None, opened=()):
    """How one tactic fared against every other, from its own side whichever side an experiment tested.

    ``changed`` also counts the matches against versions that a search or screen only tried.
    """
    known = catalogue(ready)
    jobs = known[tactic]['jobs']
    chosen = [(job, data) for job, data in ready if job in jobs and (ids is None or job in ids)]
    found, left = _gather(chosen, tactic)
    matches, tried = [], Counter()
    for (_, seed), (data, number, (home, away, xg, xga), job) in found.items():
        entry = data['inputs'][number]
        teams = [data['tactics'][side[0]]['id'] for side in entry['sides']]
        # Against itself it is the side that was tested.
        side = entry['tested'] if teams[0] == teams[1] else teams.index(tactic)
        setting = data['settings'][entry['sides'][side][1]]
        own, other = setting['familiarity']
        match = {'opponent': teams[1 - side], 'venue': ('home', 'away')[side], 'quality': setting['quality'] or '',
                 'familiarity': '' if own is None and other is None else f'{own or "-"}:{other or "-"}',
                 'importance': '' if setting['importance'] is None else str(setting['importance']),
                 'setup': setting['setup'], 'about': setting['about'],
                 'experiment': job, 'group': entry['group'], 'cell': (teams[1 - side], setting['id'], side),
                 'result': (seed, home, away, xg, xga) if side == 0 else (seed, away, home, xga, xg)}
        entered = known[match['opponent']]['whole'] or match['opponent'] == tactic
        if not entered:
            tried[job] += 1
        if changed or entered:
            matches.append(match)
    circumstances = _circumstances(matches)
    # A filter that no longer leaves a choice is dropped.
    where = {field: value for field, value in (where or {}).items() if value in circumstances.get(field, ())}

    def counted(field, some):
        counts = Counter(match[field] for match in some)
        return [{'value': value, 'n': counts[value]} for value in circumstances[field] if counts[value]]

    def worked_out(some):
        cells = {}
        for match in some:
            cells.setdefault(match['cell'], []).append(match['result'])
        return figures(list(cells.values()))

    def lines(some):
        """The same figures for each of the circumstances, and for each experiment."""
        made = {}
        for field in [*(field for field in circumstances if field not in where), 'experiment']:
            groups = {}
            for match in some:
                groups.setdefault(match[field], []).append(match)
            made[field] = [{'value': value, **worked_out(groups[value])}
                           for value in circumstances.get(field, sorted(groups)) if value in groups]
        return made

    opponents = {}
    for match in matches:
        if all(match[field] == value for field, value in where.items()):
            opponents.setdefault(match['opponent'], []).append(match)
    few = [len(some) for some in opponents.values() if len(some) < minimum]
    shown = {opponent: some for opponent, some in opponents.items() if len(some) >= minimum}
    rows = [{**_named(opponent, known[opponent]), 'itself': opponent == tactic, **worked_out(some),
             **({'lines': lines(some)} if opponent in opened else {})}
            for opponent, some in sorted(shown.items(), key=lambda row: (-len(row[1]), row[0]))]
    everything = [match for some in shown.values() for match in some]
    return {**_named(tactic, known[tactic]),
            'experiments': [{'id': job, 'n': count, 'changed': tried[job]} for job, count in sorted(jobs.items())], 'chosen': [job for job, _ in chosen],
            'circumstances': [{'field': field, 'values': counted(field, matches),
                               **({'setups': _setups(matches)} if field == 'setup' else {})}
                              for field, values in circumstances.items()],
            'where': where, 'rows': rows,
            # The total covers the rows that are shown, whatever filter hides the others.
            'total': {**worked_out(everything), 'mix': [{'field': field, 'values': counted(field, everything)}
                                                        for field in circumstances if field not in where],
                      **({'lines': lines(everything)} if TOTAL in opened else {})} if everything else None,
            'hidden': {'tactics': len(few), 'matches': sum(few)},
            # Against changed versions, counted above only if they were asked for.
            'changed': sum(tried.values()),
            'duplicates': left['duplicate'], 'conflicts': left['conflict']}
