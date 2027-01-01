"""Results of the same tactic in the same circumstances, pooled across experiments.

A match is identified by what the engine was given for it: its input records with the tested team
placed at home (so that both venues read alike), the engine, the venue and the seed. Names, ids,
notes and run settings are not part of it. The records are split into the tested tactic and
everything else, the circumstances.

New experiments save these fingerprints for every match input in fingerprint.json, with the app
version. Older ones are worked out from their saved inputs when first asked for. What pooling needs
of a finished experiment is kept in a cache folder beside the experiments. A match whose inputs
cannot be established is left out and counted.
"""
import hashlib
import json
import math
import struct
import threading
from collections import Counter

VERSION = 1
CACHE = 'combined-cache'
SHARE = 100  # tactics of one experiment from which on separate processes work them out
FINGERPRINTS = 'fingerprint.json'
# Input record kinds that make up a team's tactic. Every other record describes the circumstances.
PARTS = {'mentality': (3,), 'team': (2, 13, 60), 'positions': (4, 5, 7, 14, 18), 'player': (6,),
         'lineup': (11,), 'opposition': (20, 21), 'setpieces': (30, 31, 40, 41, 42, 43, 44, 45, 46, 47, 64)}
TACTIC_KINDS = frozenset(kind for kinds in PARTS.values() for kind in kinds)
MOST_ROWS = 300
ENGINE_FIELDS = ('native_dll_sha256', 'engine_resource_fingerprint', 'fixture_sha256', 'host_sha256')

_memory = {}
_queue = []
_progress = {'done': 0, 'total': 0, 'name': ''}
_worker = None
_guard = threading.Lock()


def _digest(*parts):
    return hashlib.sha256(json.dumps(parts, separators=(',', ':'), sort_keys=True).encode('utf8')).hexdigest()[:20]


def _records(app, scenario):
    config = app.encode_scenario(scenario, absolute=True)
    count = struct.unpack_from('<I', config, 8)[0]
    # Stable: records with the same place keep their order, which is meaningful for priority lists.
    return sorted(struct.iter_unpack('<5I', config[12:12 + 20 * count]), key=lambda row: row[:4])


def _swap(app, scenario):
    """Exchange home and away, as the labs do."""
    teams = scenario['teams']
    scenario['teams'] = [app.transplant_team(teams[1], 0), app.transplant_team(teams[0], 1)]
    if 'experimental_execution' in scenario:
        scenario['experimental_execution'] = scenario['experimental_execution'][::-1]


def fingerprint(app, scenario, side, engine):
    """The tested tactic, its parts, the circumstances and the opponent's tactic, as digests."""
    scenario = app.tactical_analysis.copied(scenario)
    generation = scenario.pop('native_generation', None)
    for team in scenario['teams']:
        team.setdefault('roster_size', len(team['players']))
    if side:
        _swap(app, scenario)
    records = _records(app, scenario)
    tactic = [row for row in records if row[1] == 0 and row[0] in TACTIC_KINDS]
    rest = [row for row in records if not (row[1] == 0 and row[0] in TACTIC_KINDS)]
    opponent = [row for row in records if row[1] == 1 and row[0] in TACTIC_KINDS]
    parts = {name: _digest([row for row in tactic if row[0] in kinds]) for name, kinds in PARTS.items()}
    return _digest(tactic), parts, _digest(rest, engine, generation), _digest(opponent, generation)


try:
    import desktop_match_files  # Reads a file of an experiment whether it is loose or packed.
except ImportError:
    desktop_match_files = None


def _exists(directory, name):
    if desktop_match_files:
        return desktop_match_files.exists(directory, name)
    return (directory / name).is_file()


def _read(directory, name):
    try:
        if desktop_match_files:
            return desktop_match_files.read(directory, name)
        return (directory / name).read_bytes()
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
        if self.settings and 'best' in self.settings and not _exists(self.directory, name):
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
            if _exists(self.directory, document):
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
            same = self.app.encode_scenario(scenario) == payload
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


def _entry(app, experiment, scenario, side, payload):
    """What is saved of one match input."""
    tactic, parts, circumstances, opponent = fingerprint(app, scenario, side, experiment.engine)
    own, other = scenario['teams'][side], scenario['teams'][1 - side]
    return {'side': side, 'bin': hashlib.sha256(payload).hexdigest(), 'tactic': tactic, 'parts': parts,
            'circumstances': circumstances, 'opponent': opponent, 'name': _text(own.get('tactic_name')),
            'other': _text(other.get('tactic_name')) or _text(other.get('name'))}


# Saved fingerprints -------------------------------------------------------------

def _stored(app, directory):
    try:
        saved = json.loads((directory / FINGERPRINTS).read_text(encoding='utf8'))
        if saved['version'] == VERSION and saved['defaults'] == _digest(app.DEFAULT):
            return saved['inputs']
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return {}


def record(app, experiment, items):
    """Save the fingerprints of new match inputs: (variant, file stem, scenario)."""
    from desktop_storage import write_text_atomic
    inputs = _stored(app, experiment.directory)
    for variant, stem, scenario in items:
        side = experiment.side_and_context(variant)[0]
        inputs[stem] = _entry(app, experiment, scenario, side, app.encode_scenario(scenario))
        inputs[stem]['whole'] = experiment.whole(variant)
    write_text_atomic(experiment.directory / FINGERPRINTS, [json.dumps(
        {'version': VERSION, 'app_version': app.APP_VERSION, 'defaults': _digest(app.DEFAULT), 'inputs': inputs},
        ensure_ascii=False, separators=(',', ':'))])


def record_safe(app, job, items):
    """record() for a run: it never fails by it."""
    try:
        provenance = json.loads((job['_dir'] / 'provenance.json').read_text(encoding='utf8'))
        record(app, _Experiment(app, job, provenance), items)
    except Exception:
        pass  # Then the fingerprints are worked out from the saved inputs when the experiment is read.


def _solve(experiment, variant, stem):
    """What is saved of one tactic's input, or why it cannot be established (a text)."""
    app = experiment.app
    try:
        side = experiment.side_and_context(variant)[0]
        saved = experiment.stored.get(stem)
        # A saved fingerprint counts as long as the input it was made from is unchanged.
        if (saved and saved['side'] == side and hashlib.sha256(
                _read(experiment.directory, experiment.input_file(variant, stem))).hexdigest() == saved['bin']):
            return saved
        scenario, payload, reason = experiment.scenario(variant, stem)
        return reason or _entry(app, experiment, scenario, side, payload)
    except OSError:
        return 'inputs'
    except (ValueError, KeyError, IndexError, TypeError, struct.error):
        return 'version'


def prepare(app, job, runs, step=lambda done: None, solved=None):
    """What pooling needs of one experiment's finished matches.

    ``solved`` holds _solve() results by file stem, where they were worked out beforehand.
    """
    tactics, contexts, matches, excluded = [], [], [], Counter()
    data = {'tactics': tactics, 'contexts': contexts, 'matches': matches, 'excluded': excluded}
    if job.get('experiment_type') == 'setpiece_episode':
        excluded['setpiece'] += len(runs)
        return data
    try:
        provenance = json.loads((job['_dir'] / 'provenance.json').read_text(encoding='utf8'))
        experiment = _Experiment(app, job, provenance)
    except (OSError, ValueError, KeyError, TypeError):
        excluded['record'] += len(runs)
        return data
    resolved, tactic_at, context_at = {}, {}, {}
    matchup = (job.get('run_conditions') or {}).get('matchup') or {}

    def index(table, known, key, value):
        if key not in known:
            known[key] = len(table)
            table.append(value)
        return known[key]

    def resolve(variant, pool):
        stem = _stem(experiment, variant, pool.get('index') if pool else None)
        saved = (solved or {}).get(stem)
        if saved is None:
            saved = _solve(experiment, variant, stem)
        if isinstance(saved, str):
            return saved
        try:
            side, spec, context = experiment.side_and_context(variant)
            whole = experiment.whole(variant)
        except (ValueError, KeyError, IndexError, TypeError):
            return 'version'
        snapshot = (job.get('tactic_snapshots') or {}).get(spec.get('group', variant)) or {}
        name = saved['name'] or _text(snapshot.get('name')) or _text(job.get('name'))
        opponent = _text((pool or {}).get('name')) or _text(spec.get('opponent')) or _text(context.get('opponent'))\
            or saved['other']
        quality = spec.get('matchup') or context.get('matchup') or matchup.get('id')
        return (index(tactics, tactic_at, saved['tactic'],
                      {'id': saved['tactic'], 'name': name, 'parts': saved['parts']}),
                index(contexts, context_at, (saved['circumstances'], quality, opponent),
                      {'id': saved['circumstances'], 'quality': quality, 'opponent': opponent,
                       'block': saved['opponent']}),
                side, int(whole))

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
        tactic, context, side, whole = resolved[key]
        score, teams = run['result']['score'], (run.get('statistics') or {}).get('teams')
        try:
            xg, xga = float(teams[side]['xg']), float(teams[1 - side]['xg'])
        except (KeyError, IndexError, TypeError, ValueError):
            xg = xga = math.nan
        if not (math.isfinite(xg) and math.isfinite(xga)):
            excluded['noxg'] += 1
            continue
        matches.append([tactic, context, side, run['seed'], score[side], score[1 - side], xg, xga, whole])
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
    slim['_dir'] = str(job['_dir'])
    # Whatever the processes leave undone, prepare() works out itself.
    desktop_combined_workers.solve(slim, provenance, [(variant, stem) for stem, variant in todo.items()
                                                      if stem not in solved], emit, lambda: _playing(app))
    return solved


def _build(app, job):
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
        data = {'tactics': [], 'contexts': [], 'matches': [], 'excluded': {'unreadable': job.get('completed') or 0}}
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
    """The tactics played as a whole and the opponents of one prepared experiment."""
    return {'tactics': {data['tactics'][place]['id']: data['tactics'][place]['name']
                        for place in {row[0] for row in data['matches'] if row[-1]}},
            'opponents': sorted({context['opponent'] for context in data['contexts']} - {''})}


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
                if entry.get('whole'):
                    tactics[entry['tactic']] = entry['name']
                opponents.add(entry['other'])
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
    if data.get('index') is True:
        return index(app)
    ids, opened = data.get('ids'), data.get('open') or []
    if not isinstance(ids, list) or not isinstance(opened, list) or not all(isinstance(key, str) for key in ids + opened):
        raise ValueError('请选择要合并的实验')
    with app.LOCK:
        jobs = [app.JOBS[key] for key in dict.fromkeys(ids)
                if key in app.JOBS and app.JOBS[key]['status'] not in ('queued', 'running')]
    found = {job['id']: _cached(app, job) for job in jobs}
    missing = sorted((job for job in jobs if found[job['id']] is None), key=lambda job: job.get('completed') or 0)
    ready = [(job['id'], found[job['id']]) for job in jobs if found[job['id']] is not None]
    preparing = {'preparing': _start(app, missing)} if missing else {}
    # While waiting, the page says how many experiments its table holds; pooled again only when there are more.
    if missing and (not ready or data.get('have') == len(ready)):
        return preparing
    return {**preparing, **combine(ready, variants=data.get('variants') is True, reference=data.get('reference'),
                                   opened=opened, only=data.get('tactics') or (),
                                   opponents=data.get('opponents') or ())}


# Pooling -----------------------------------------------------------------------

def spread(groups):
    """Variance and degrees of freedom of a weighted sum of group means: the A/B report's method.

    ``groups``: (weight, [(block, value)]). Matches of one block (same opponent, venue and seed) can
    move together, so their deviations are added before squaring; this also pairs two tactics on the
    seeds both played. Degrees of freedom are Welch's, at most the number of blocks less one. A group
    of one match takes the spread of the others. None if no group has two matches.
    """
    blocks, terms, singles, squares, freedom = {}, [], [], 0., 0
    for weight, values in groups:
        count = len(values)
        if count < 2:
            singles.append(weight)
            blocks.setdefault(values[0][0], 0.)
            continue
        mean = math.fsum(value for _, value in values) / count
        own = math.fsum((value - mean) ** 2 for _, value in values)
        squares, freedom = squares + own, freedom + count - 1
        terms.append((weight * weight * own / (count - 1) / count, count - 1))
        scale = weight / count * math.sqrt(count / (count - 1))
        for block, value in values:
            blocks[block] = blocks.get(block, 0.) + scale * (value - mean)
    if not freedom:
        return None
    alone = math.fsum(weight * weight for weight in singles) * squares / freedom
    if alone:
        terms.append((alone, freedom))
    total = math.fsum(term for term, _ in terms)
    spent = math.fsum(term * term / own for term, own in terms)
    degrees = total * total / spent if spent else freedom
    return (math.fsum(value * value for value in blocks.values()) + alone,
            max(1., min(degrees, len(blocks) - 1)))


# A cell is one circumstance and venue of one tactic: [(block, xg, xga, goals for, against)].
_NET = 0


def _figures(cells, keys):
    """Averages with every circumstance weighted alike, however many matches each has."""
    weight = 1 / len(keys)

    def level(read):
        return math.fsum(math.fsum(map(read, cells[key])) / len(cells[key]) for key in keys) * weight
    found = spread([(weight, [(row[0], row[1] - row[2]) for row in cells[key]]) for key in keys])
    return {'n': sum(len(cells[key]) for key in keys),
            'xg': level(lambda row: row[1]), 'xga': level(lambda row: row[2]), 'net': level(lambda row: row[1] - row[2]),
            'variance': found and found[0], 'freedom': found and found[1],
            'gf': level(lambda row: row[3]), 'ga': level(lambda row: row[4]),
            'points': level(lambda row: 3 if row[3] > row[4] else int(row[3] == row[4]))}


def _difference(cells, base, keys):
    """A tactic minus the reference over the circumstances both played."""
    weight = 1 / len(keys)
    groups, delta = [], 0.
    for key in keys:
        for sign, source in ((weight, cells), (-weight, base)):
            values = [(row[0], row[1] - row[2]) for row in source[key]]
            delta += sign * math.fsum(value for _, value in values) / len(values)
            groups.append((sign, values))
    found = spread(groups)
    paired = sum(len({row[0] for row in cells[key]} & {row[0] for row in base[key]}) for key in keys)
    return {'value': delta, 'variance': found and found[0], 'freedom': found and found[1], 'pairs': paired,
            'shared': len(keys)}


def combine(experiments, variants=False, reference=None, opened=(), only=(), opponents=()):
    """Pool prepared experiments: [(experiment id, data)].

    Every match of a tactic counts in its row, whatever kind of experiment it is from. Tactics that
    were only ever a search's or screen's changed version are listed when ``variants`` asks for them.
    ``only`` narrows the rows to tactics ({'id', 'name'}), ``opponents`` the matches to those opponents.
    """
    tactics, contexts, excluded = {}, {}, Counter()
    matches, clashes, read = {}, {}, 0
    for job, data in experiments:
        excluded.update(data['excluded'])
        read += sum(data['excluded'].values()) + len(data['matches'])
        for tactic, context, side, seed, gf, ga, xg, xga, whole in data['matches']:
            own, where = data['tactics'][tactic], data['contexts'][context]
            if opponents and where['opponent'] not in opponents:
                continue
            found = tactics.setdefault(own['id'], {'names': {}, 'parts': own['parts'], 'whole': False})
            found['whole'] = found['whole'] or bool(whole)
            found['names'][own['name']] = found['names'].get(own['name'], 0) + 1
            contexts.setdefault(where['id'], where)
            key = own['id'], where['id'], side, seed
            result = gf, ga, round(xg, 6), round(xga, 6)
            if key in clashes:
                clashes[key] += 1
            elif key not in matches:
                matches[key] = result, (xg, xga, gf, ga), job
            elif matches[key][0] == result:
                excluded['duplicate'] += 1
            else:
                del matches[key]
                clashes[key] = 2
    excluded['conflict'] += sum(clashes.values())
    cells, sources = {}, {}
    for (tactic, context, side, seed), (_, values, job) in matches.items():
        block = f'{contexts[context]["block"]} {side} {seed}'
        cells.setdefault(tactic, {}).setdefault((context, side), []).append((block, *values))
        sources.setdefault(tactic, Counter())[job] += 1
    size = {tactic: sum(map(len, own.values())) for tactic, own in cells.items()}
    order = sorted(cells, key=lambda tactic: (not tactics[tactic]['whole'], -size[tactic], tactic))
    reference = reference if reference in cells else None
    listed = [tactic for tactic in order if variants or tactics[tactic]['whole'] or tactic == reference]

    names = {tactic: max(tactics[tactic]['names'], key=tactics[tactic]['names'].get) for tactic in cells}
    if only:
        listed = [tactic for tactic in (order if variants else listed) if any(
            tactic == item.get('id') if item.get('id') else item.get('name') in tactics[tactic]['names']
            for item in only) and (variants or tactics[tactic]['whole'])]
    same = {}
    for tactic in order:
        same.setdefault(names[tactic], []).append(tactic)

    def compared(tactic, keys):
        """The difference to the reference over those circumstances that both played."""
        keys = sorted(key for key in keys if reference and key in cells[reference])
        return _difference(cells[tactic], cells[reference], keys) if keys and tactic != reference else None

    def lines(tactic, field):
        """One line per team quality or opponent within a row, if there is more than one."""
        groups = {}
        for key in sorted(cells[tactic]):
            groups.setdefault(contexts[key[0]][field], []).append(key)
        if len(groups) < 2:
            return []
        return [{'label': label, **_figures(cells[tactic], part), 'difference': compared(tactic, part)}
                for label, part in groups.items()]

    rows = []
    for tactic in listed[:MOST_ROWS]:
        own = cells[tactic]
        twins = same[names[tactic]]
        first = tactics[twins[0]]['parts']
        row = {'id': tactic, 'name': names[tactic], 'also': sorted(set(tactics[tactic]['names']) - {names[tactic]}),
               'variant': twins.index(tactic) + 1 if len(twins) > 1 else 0,
               'differs': [part for part, digest in tactics[tactic]['parts'].items() if digest != first[part]],
               'whole': tactics[tactic]['whole'], 'matches': size[tactic], 'tests': len(sources[tactic]),
               'circumstances': len(own), 'figures': _figures(own, sorted(own)),
               'difference': compared(tactic, own)}
        if tactic in opened:
            row['lines'] = {**{field: lines(tactic, field) for field in ('quality', 'opponent')},
                            'experiment': [{'label': job, 'n': count} for job, count in sources[tactic].items()]}
        rows.append(row)
    return {'rows': rows, 'hidden': max(0, len(listed) - MOST_ROWS), 'unlisted': len(cells) - len(listed),
            'reference': reference, 'excluded': {key: value for key, value in excluded.items() if value},
            'read': read, 'used': len(matches), 'experiments': len(experiments)}
