"""The record of one tactic: every match it played, against whom and how it went.

A tactic is recognised by its content, whatever its name. The engine's input records are split into
the two teams' tactics, each read as if its team played at home, and the setting: squads and line-ups,
set pieces with takers and captain, familiarity, match settings and engine. A match is the input with its seed. Experiments that played the same input
with the same seed played the same match, whichever tactic each of them was testing.

New experiments save these fingerprints for every match input in fingerprint.json, with the
versions of the app. Older ones are worked out from their saved inputs. What is needed of the finished matches is
taken in once, in the background, and kept in one file (desktop_record_store.py), from which the page is answered.
Only what is new is read: experiments that were added, continued or deleted, and files with matches from tests in
the folder "record" beside the experiments. A match whose inputs cannot be established is left out and counted.
"""
import hashlib
import json
import math
import queue
import re
import sqlite3
import struct
import threading
import time
import zlib
from array import array
from collections import Counter
from itertools import chain, islice
from pathlib import Path

import desktop_legality as legality
import desktop_match_files as match_files
import desktop_match_log as match_log
import desktop_points as points
import desktop_record_store as record_store

MEASURE = points.now()
VERSION = 4
CACHE = 'combined-cache'  # what is worked out before it is taken in, and the files of earlier versions
STORE = 'tactic-record.sqlite'
TESTS = 'record'  # a folder with files of test matches, see _import()
TESTS_FORMAT = 2
TEST = 'test:'  # begins the id of an experiment from such a file
CHUNK = 2000  # matches read at once
SHARE = 100  # tactics of one experiment from which on separate processes work them out
FINGERPRINTS = 'fingerprint.json'
UNNAMED = '当前对手'  # what the app calls an opponent without a name
# Input record kinds that make up a team's tactic. Every other record describes the setting.
PARTS = {'mentality': (3,), 'team': (2, 60), 'positions': (4, 5, 7, 14, 18), 'player': (6,),
         'opposition': (20, 21)}
TACTIC_KINDS = frozenset(kind for kinds in PARTS.values() for kind in kinds)
CONDITIONS = (61, 63)  # familiarity and match importance, which the page shows by name
PLAYERS = (1, 11, 15, 17)
SETPIECES = (30, 31, 40, 41, 42, 43, 44, 45, 46, 47, 64)  # with takers and captain
ENGINE_FIELDS = ('native_dll_sha256', 'engine_resource_fingerprint', 'fixture_sha256', 'host_sha256')

_stores = {}
_checked = set()
_failed = {}  # experiments that cannot be read: tried again in the next session, or after a change
_queue = []
_following = False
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


LINES = tuple(map(re.compile, ('D[LCR]|WB', 'DM', 'M', 'AM', 'ST')))


def _shape(app, payload, side):
    """A team's formation with and without the ball, such as ['4-2-3-1', '3-2-5']; None if the game makes its tactic."""
    count = struct.unpack_from('<I', payload, 8)[0]
    end = 12 + 20 * count
    if payload[:8] == b'FM27CFG2' and not struct.unpack_from('<I', payload, end + 8 + 288 * side + 272)[0]:
        return None
    places = {phase * 16 + (app.OOP_MAP[side][index] if phase else index): cell['position']
              for phase, cells in enumerate(app.DEFAULT['teams'][side]['phases']) for index, cell in enumerate(cells)}
    names = {item['mask']: name for name, item in app.POSITIONS.items()}
    places.update((slot, names[mask]) for kind, of, slot, _, mask in struct.iter_unpack('<5I', payload[12:end]) if kind == 5 and of == side)
    found = []
    for phase in (0, 1):
        counts = Counter(next((line for line, start in enumerate(LINES) if start.match(name)), None)
                         for slot, name in places.items() if slot // 16 == phase)
        found.append('-'.join(str(counts[line]) for line in range(len(LINES)) if counts[line]))
    return found


def _lean(app, payload, side):
    """What the calm score misses of a team's tactic for its team instructions; 0 if the game makes its tactic."""
    count, = struct.unpack_from('<I', payload, 8)
    end = 12 + 20 * count
    if payload[:8] == b'FM27CFG2' and not struct.unpack_from('<I', payload, end + 8 + 288 * side + 272)[0]:
        return 0.
    team = dict(app.DEFAULT['teams'][side]['instructions'])  # the input names only what differs
    team.update((str(group), value) for kind, of, group, _, value in struct.iter_unpack('<5I', payload[12:end]) if kind == 2 and of == side)
    return MEASURE.lean(team)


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

    def start(self, variant):
        """In a search: 1 for the tactic it started from, 0 for one it found. None for everything else."""
        if not self.planned or 'best' not in self.settings or self.settings.get('rating') or not self.whole(variant):
            return None
        return int(not self.app.tactical_analysis.planner(self.settings).parse_label(self.settings, variant)[0])

    def shape(self, variant, stem, side):
        try:
            return _shape(self.app, _read(self.directory, self.input_file(variant, stem)), side)
        except (OSError, ValueError, KeyError, struct.error):
            return None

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

class _Texts(dict):
    """Fingerprints by file stem, each kept as its text: a search has thousands, and as objects they take ten times the room."""

    def get(self, stem):
        text = super().get(stem)
        return None if text is None else json.loads(text)

    def put(self, stem, value):
        self[stem] = json.dumps(value, ensure_ascii=False, separators=(',', ':'))


_space = re.compile(r'[\s,:]*')


def _stored(app, directory):
    found, decoder = _Texts(), json.JSONDecoder()
    try:
        text = (directory / FINGERPRINTS).read_text(encoding='utf8')
        place = re.search(r'"inputs"\s*:\s*\{', text)
        head = json.loads(text[:place.end()] + '}}')
        if head['version'] != VERSION or head['defaults'] != _digest(app.DEFAULT):
            return found
        at = _space.match(text, place.end()).end()
        while text[at] != '}':
            stem, at = decoder.raw_decode(text, at)
            start = _space.match(text, at).end()
            at = decoder.raw_decode(text, start)[1]
            found[stem] = text[start:at]
            at = _space.match(text, at).end()
        return found
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        return _Texts()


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
                    inputs.put(stem, {**_entry(app, experiment, variant, scenario, app.encode_scenario(scenario, began=legality.PLAYED)),
                                      'tested': experiment.side_and_context(variant)[0], 'whole': experiment.whole(variant)})
                    self.stop.wait(3 * (time.perf_counter() - began))
        except Exception:
            pass
        try:
            if experiment and len(inputs) > before:
                from desktop_storage import write_text_atomic
                head = json.dumps({'version': VERSION, 'app_version': app.APP_VERSION, 'fork_version': app.FORK_VERSION,
                                   'defaults': _digest(app.DEFAULT), 'inputs': {}}, ensure_ascii=False, separators=(',', ':'))
                write_text_atomic(directory / FINGERPRINTS, [
                    head[:-2], ',\n'.join(f'{json.dumps(stem)}:{text}' for stem, text in inputs.items()), '}}'])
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


def _experiment(app, job):
    return _Experiment(app, job, json.loads((job['_dir'] / 'provenance.json').read_text(encoding='utf8')))


def prepare(app, job, runs, step=lambda done: None, solved=None, experiment=None):
    """What the record of a tactic needs of some of an experiment's finished matches.

    ``solved`` holds _solve() results by file stem, where they were worked out beforehand.
    """
    tactics, settings, inputs, matches, excluded = [], [], [], [], Counter()
    data = {'tactics': tactics, 'settings': settings, 'inputs': inputs, 'matches': matches, 'excluded': excluded, 'groups': []}
    if job.get('experiment_type') == 'setpiece_episode':
        excluded['setpiece'] += len(runs)
        return data
    try:
        experiment = experiment or _experiment(app, job)
    except (OSError, ValueError, KeyError, TypeError):
        excluded['record'] += len(runs)
        return data
    resolved, known, leans = {}, {}, {}
    data['groups'] = sorted({((job.get('schedule') or {}).get(run['variant']) or {}).get('group', run['variant']) for run in runs})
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
            whole, start = experiment.whole(variant), experiment.start(variant)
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
        if quality is None and not job.get('attribute_screen'):
            # Nobody chose how strong the teams are. Teams that are not equally good all the same say nothing about a tactic.
            alike = _alike(app, _read(experiment.directory, experiment.input_file(variant, stem)))
            if alike is False:
                return 'uneven'
            quality = 'even' if alike else None
        sides = [None, None]
        for side, own in enumerate(saved['sides']):
            level = quality if side == tested else record_store.TURNED.get(quality, quality)
            place = index(settings, {
                'id': own['setting'], 'quality': level, 'importance': saved['importance'], 'setup': own['setup'], 'about': own['about'],
                'familiarity': saved['familiarity'][::-1] if side else saved['familiarity']})
            sides[side] = [index(tactics, {'id': own['tactic'], 'name': names[side], 'parts': own['parts']}), place,
                           int(side != tested or whole)]
            if sides[side][2] and 'shape' not in tactics[sides[side][0]]:
                tactics[sides[side][0]]['shape'] = experiment.shape(variant, stem, side)
        group = spec.get('group', variant)
        return index(inputs, {'match': saved['match'], 'sides': sides, 'tested': tested, 'stem': stem, 'start': start,
                              # Which of the two it was, for an experiment that compares A and B.
                              'group': group if group in ('A', 'B') else ''}, stem)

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
            if not isinstance(resolved[key], str):
                payload = _read(experiment.directory, experiment.input_file(run['variant'], inputs[resolved[key]]['stem']))
                leans[key] = _lean(app, payload, 0) - _lean(app, payload, 1)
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
        matches.append([resolved[key], points.seed_played(run), *score, *xg, _calm(score, xg, teams, leans[key])])
    return data


def _calm(score, xg, teams, lean=0.):
    """What the match says in the program's estimate of points, by its chances. None without shots."""
    try:
        shots = [float(team[name]) for name in ('shots', 'shots_on_target') for team in teams]
    except (KeyError, TypeError, ValueError):
        return None
    return MEASURE.calm_half(*score, *xg, *shots) + lean / 2 if all(map(math.isfinite, shots)) else None


# Uneven teams ---------------------------------------------------------------------

OUTFIELD = (15, 16, 17, 18, 19, 20, 21, 22, 24, 25, 32, 33, 35, 37, 38, 41, 43, 44, 49, 51, 52, 53, 54, 57, 58, 60, 61, 66, 67, 68)
KEEPING = (26, 27, 28, 29, 30, 31, 34, 36, 47)
# Where a player's familiarity with a position stands among his attributes.
FAMILIARITY = {'GK': 0, 'SW': 1, 'DL': 2, 'DC': 3, 'DCR': 3, 'DCL': 3, 'DR': 4, 'DMC': 5, 'DMR': 5, 'DML': 5, 'ML': 6, 'MC': 7, 'MCL': 7, 'MCR': 7, 'MR': 8,
               'AML': 9, 'AMC': 10, 'AMCL': 10, 'AMCR': 10, 'AMR': 11, 'ST': 12, 'STR': 12, 'STL': 12, 'WBL': 13, 'WBR': 14}
CONDITION = (15, 16, 18, 20, 21, 22)  # of a player's profile: condition, sharpness, fatigue, cohesion, club cohesion, morale
UNLIKE = .5  # how far apart two teams' averages may be, on the scales of 1 to 100 and 1 to 20


def _alike(app, payload):
    """Whether the starters of both teams are equally good, by the input that was sent. None for the teams of a save."""
    if payload[:8] != b'FM27CFG1':
        return None
    count, = struct.unpack_from('<I', payload, 8)
    records = list(struct.iter_unpack('<5I', payload[12:12 + 20 * count]))
    if any(record[0] == 65 for record in records):
        return None
    named, teams = {item['mask']: name for name, item in app.POSITIONS.items()}, []
    for side, base in enumerate(app.DEFAULT['teams']):
        players, lineup, profile = [list(player) for player in app.NATIVE_ATTRIBUTES[side]], list(base['lineup']), {}
        places = {phase * 16 + (app.OOP_MAP[side][slot] if phase else slot): cell['position']
                  for phase, cells in enumerate(base['phases']) for slot, cell in enumerate(cells)}
        for kind, of, first, second, value in records:
            if of != side:
                continue
            if kind == 1:
                players += [[0] * len(players[0]) for _ in range(first + 1 - len(players))]
                players[first][second] = value
            elif kind == 5:
                places[first] = named.get(value)
            elif kind == 11:
                lineup[first] = value
            elif kind == 15 and second in CONDITION:
                profile[first, second] = value
        starters = [players[number] for number in lineup]
        teams.append((
            [_mean([player[place] for player in starters[1:] for place in OUTFIELD]), _mean([starters[0][place] for place in KEEPING]),
             _mean([starters[slot if slot < 16 else app.OOP_MAP[side].index(slot % 16)][FAMILIARITY[place]] for slot, place in places.items()
                    if place in FAMILIARITY])],
            [_mean([profile[number, field] for number in lineup]) if all((number, field) in profile for number in lineup) else None
             for field in CONDITION]))
    (own, state), (other, their) = teams
    return state == their and all(abs(one - two) <= UNLIKE for one, two in zip(own, other))


def _mean(values):
    return math.fsum(values) / len(values)


# Reading ------------------------------------------------------------------------

def _finished(app, job, first=0):
    """The finished matches without their evidence, as they finished, from the ``first`` + 1st on."""
    from desktop_storage import each_run, read_page_runs
    with app.LOCK:
        held, log = job.get('runs', job.get('_page_runs')), job.get('_log')
        held = None if held is None else list(held)
    if held is None and log:
        yield from match_log.each(job['_dir'], log, first)
        return
    if held is not None:
        if all('sequence' in run for run in held):
            held.sort(key=lambda run: run['sequence'])
        yield from held[first:]
        return
    with app.HISTORY_LOCK:
        packed = read_page_runs(job['_dir'], True)
    yield from islice(each_run(packed), first, None)


def _mark(run):
    """Recognises the match up to which an experiment was taken in."""
    return _digest(run['variant'], (run.get('tactic_pool_entry') or {}).get('index'), run['seed'], run['result']['score'])


def _key(job):
    return json.dumps([job.get('completed'), job.get('finished')])


def _playing(app):
    with app.LOCK:
        return any(job.get('status') == 'running' for job in app.JOBS.values())


def _solved(app, job, runs, key):
    """The fingerprints of a large experiment's tactics, worked out in separate processes.

    Every finished share is added to a file, from which a later start goes on.
    """
    try:
        provenance = json.loads((job['_dir'] / 'provenance.json').read_text(encoding='utf8'))
        experiment, todo = _Experiment(app, job, provenance), {}
        inputs = len(experiment.hashes) if experiment.hashes or provenance.get('pool') else math.inf
        if inputs - len(experiment.stored) < SHARE:
            return None
        for run in runs:
            pool = run.get('tactic_pool_entry')
            stem = _stem(experiment, run['variant'], pool.get('index') if pool else None)
            if stem not in experiment.stored:
                todo[stem] = run['variant']
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if len(todo) < SHARE:
        return None
    folder = app.RUNS.parent / CACHE
    part = folder / f'{job["id"]}.part'
    solved = _Texts()
    try:
        lines = part.read_text(encoding='utf8').split('\n')
        if json.loads(lines[0]) == key:
            for line in lines[1:]:
                for stem, value in json.loads(line):
                    solved.put(stem, value)
    except (OSError, ValueError, IndexError):
        pass  # No such file, or its last line was cut off; what was read before it stands.
    try:
        folder.mkdir(exist_ok=True)
        part.write_text('\n'.join([json.dumps(key), *(f'[[{json.dumps(stem)},{text}]]' for stem, text in solved.items())]), encoding='utf8')
    except OSError:
        pass

    def emit(share):
        for stem, value in share:
            solved.put(stem, value)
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


def _earlier(app, job):
    """The fingerprints an earlier version of the app prepared of an experiment, as from _solved(), or None."""
    try:
        data = json.loads((app.RUNS.parent / CACHE / f'{job["id"]}.json').read_text(encoding='utf8'))
        if data['key'][:4] != [VERSION, _digest(app.DEFAULT), job.get('completed'), job.get('finished')]:
            return None
        experiment = _experiment(app, job)
        place, solved = {}, _Texts()
        for number, seed, *result in data['matches']:
            key = seed, *result
            place[key] = number if place.get(key, number) == number else None
        for run in _finished(app, job):
            pool = run.get('tactic_pool_entry')
            stem = _stem(experiment, run['variant'], pool.get('index') if pool else None)
            if stem in solved or run.get('verified') is False:
                continue
            try:
                number = place.get((points.seed_played(run), *run['result']['score'], *(float(team['xg']) for team in run['statistics']['teams'])))
            except (KeyError, TypeError, ValueError):
                number = None
            if number is None:
                continue  # The same result in two inputs: which one it was is not known, and it is worked out again.
            entry, sides = data['inputs'][number], []
            for tactic, setting, _ in entry['sides']:
                tactic, setting = data['tactics'][tactic], data['settings'][setting]
                sides.append({'tactic': tactic['id'], 'name': tactic['name'], 'parts': tactic['parts'],
                              'setting': setting['id'], 'setup': setting['setup'], 'about': setting['about']})
            solved.put(stem, {'sides': sides, 'match': entry['match'], 'familiarity': setting['familiarity'][::-1],
                              'importance': setting['importance']})
        return solved
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return None


# Taking in ----------------------------------------------------------------------

def _store(app):
    path = app.RUNS.parent / STORE
    with _guard:
        if path not in _stores:
            _stores[path] = record_store.Store(path, [VERSION, _digest(app.DEFAULT)])
        return _stores[path]


class _Deleted(Exception):
    """The experiment was deleted while it was read."""


def _take(app, store, job):
    """Take in an experiment, or what was added to it since the last time."""
    key, known = _key(job), store.experiments(0).get(job['id'])
    about = {'name': job.get('name') or '', 'created': job.get('created')}
    last, more = None, 0
    if known and known[3] and 0 < known[3] <= (job.get('completed') or 0):
        # Finished matches are only added to. If that does not hold, all is read again.
        last = next(_finished(app, job, known[3] - 1), None)
        more = known[3] if last and _mark(last) == known[4] else 0
    solved = None
    if not more:
        solved = _earlier(app, job) or _solved(app, job, _finished(app, job), key)
    count, runs = more, _finished(app, job, more)
    with store.change() as change:
        change.experiment(job['id'], folder=job['_dir'].name, more=bool(more))
        try:
            experiment = _experiment(app, job)
        except (OSError, ValueError, KeyError, TypeError):
            experiment = None
        while some := list(islice(runs, CHUNK)):
            change.add(prepare(app, job, some, lambda done: _progress.update(match=count + done, matches=job.get('completed') or 0, unit='matches'),
                               solved, experiment))
            count, last = count + len(some), some[-1]
        change.done(key, **about, taken=count, mark=last and _mark(last))
        if job['id'] not in app.JOBS:
            raise _Deleted
    (app.RUNS.parent / CACHE / f'{job["id"]}.part').unlink(missing_ok=True)


def _build(app, store, job):
    if job['id'] not in app.JOBS:
        return
    key = _key(job)
    _failed.pop(job['id'], None)
    try:
        try:
            _take(app, store, job)
        except (ValueError, OSError):
            if 'runs' in job or '_log' not in job:
                raise
            # A damaged log: the app's own reader counts what is still there, if only the end is missing.
            app.read_log(job, False)
            _take(app, store, job)
    except _Deleted:
        pass
    except sqlite3.Error:
        raise
    except Exception:
        _failed[job['id']] = key, job.get('completed') or 0
    finally:
        match_files.release(job['_dir'])


def write_tests(path, title, experiments):
    """Write a file for the folder "record". ``experiments``: (id, name, time, what prepare() gives) of each."""
    path.unlink(missing_ok=True)
    db = sqlite3.connect(path)
    try:
        db.executescript('CREATE TABLE about(name TEXT PRIMARY KEY, value); CREATE TABLE experiments(id TEXT PRIMARY KEY, name TEXT, created REAL, data BLOB);')
        count, tactics = 0, set()
        for key, name, created, data in experiments:
            count += len(data['matches'])
            tactics.update(data['tactics'][entry['sides'][entry['tested']][0]]['id'] for entry in data['inputs'])
            db.execute('INSERT INTO experiments VALUES(?, ?, ?, ?)', (key, name, created, zlib.compress(
                json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode('utf8'), 9)))
        db.executemany('INSERT INTO about VALUES(?, ?)', {'format': TESTS_FORMAT, 'method': points.FIGURES['version'], 'fingerprint': VERSION, 'title': title, 'matches': count,
                                                          'tactics': len(tactics)}.items())
        db.commit()
    finally:
        db.close()
    return count, len(tactics)


def _files(app):
    """The files with test matches: {name: [size, time]}"""
    try:
        return {path.name: [path.stat().st_size, path.stat().st_mtime_ns] for path in sorted((app.RUNS.parent / TESTS).glob('*.sqlite'))}
    except OSError:
        return {}


def _import(app, store, name):
    """Take in a file of test matches: a table of experiments, each with what prepare() gives of it, compressed.

    Only experiments that are new or changed are read. A file that is gone takes its experiments with it.
    """
    stamp = _files(app).get(name)
    known = {uid: key for uid, (key, file, *_) in store.experiments(1).items() if file == name}
    about, kept, state = {}, set(), 'ready'
    if stamp:
        try:
            db = sqlite3.connect((app.RUNS.parent / TESTS / name).resolve().as_uri() + '?mode=ro', uri=True)
            try:
                about = dict(db.execute('SELECT name, value FROM about'))
                if [about.get(name) for name in ('format', 'method', 'fingerprint')] != [TESTS_FORMAT, points.FIGURES['version'], VERSION]:
                    state = 'other version'
                else:
                    done = 0
                    for key, title, created, packed in db.execute('SELECT id, name, created, data FROM experiments ORDER BY id'):
                        uid, mark = f'{TEST}{Path(name).stem}:{key}', hashlib.sha256(packed).hexdigest()[:20]
                        kept.add(uid)
                        data = json.loads(zlib.decompress(packed))
                        if known.get(uid) != mark:
                            with store.change() as change:
                                change.experiment(uid, test=1, file=name)
                                change.add(data)
                                change.done(mark, title, created, len(data['matches']))
                        done += len(data['matches'])
                        _progress.update(match=done, matches=about.get('matches') or done, unit='matches')
            finally:
                db.close()
        except (sqlite3.DatabaseError, ValueError, KeyError, TypeError, IndexError, zlib.error) as error:
            # Of the two files it is the one with the test matches unless the store itself cannot be read.
            if isinstance(error, sqlite3.DatabaseError) and not store.sound():
                raise
            state = 'unreadable'
    gone = [uid for uid in known if uid not in kept]
    with store.change() as change:
        for uid in gone:
            change.drop(uid)
        change.file(name, stamp and json.dumps(stamp), state, about)


def _sync(app, store):
    """What the store does not hold yet or any more: [(name, how it is taken in)]"""
    with app.LOCK:
        listed = set(app.JOBS)
        jobs = [job for job in app.JOBS.values() if job['status'] not in ('queued', 'running') and job.get('completed')
                and job.get('experiment_type') != 'setpiece_episode']
    known = store.experiments(0)
    found = [(job.get('name') or job['id'], job.get('completed') or 0, ('job', job['id']), lambda job=job: _build(app, store, job))
             for job in jobs if (known.get(job['id']) or [None])[0] != _key(job) and _failed.get(job['id'], [None])[0] != _key(job)]
    for uid, (_, _, folder, *_) in known.items():
        # One that is not listed can still be on its way: its folder decides.
        if uid not in listed and not (app.RUNS / folder).exists():
            found.append((uid, 0, ('job', uid), lambda uid=uid: _drop(app, store, uid)))
    for uid in [uid for uid in _failed if uid not in listed]:
        _failed.pop(uid, None)
    files, held = _files(app), store.files()
    for name in sorted({*files, *held}):
        if name not in files or name not in held or held[name]['stamp'] != json.dumps(files[name]):
            found.append((name, 0, ('file', name), lambda name=name: _import(app, store, name)))
    return sorted(found, key=lambda item: item[1])


def _drop(app, store, uid):
    with store.change() as change:
        if uid not in app.JOBS:
            change.drop(uid)


def _work(app, store):
    global _worker
    try:
        if store.path not in _checked:
            _checked.add(store.path)
            if not store.sound():
                store.reset()
        while True:
            with _guard:
                item = _queue[0] if _queue else None
                if item:
                    _progress.update(name=item[0], match=0, matches=item[1], unit='matches')
            if item:
                item[3]()
                with _guard:
                    _queue.pop(0)
                    _progress['done'] += 1
                continue
            store.ranges(lambda: bool(_queue), lambda done, total: _progress.update(
                name='', done=done, total=total, match=0, matches=0, unit='ranges'))
            with _guard:
                if not _queue:
                    _worker = None
                    return
                _progress.update(done=0, total=len(_queue))
    except BaseException as error:
        with _guard:
            _queue.clear()
            _worker = None
        if not isinstance(error, sqlite3.Error):
            raise
        if record_store.damaged(error):
            store.reset()  # Everything is taken in again when the page asks next.


def _start(app, store, items=()):
    """Queue what is to be taken in. How far it has come, or None if there is nothing to do."""
    global _worker
    with _guard:
        if _worker is None:
            _progress.update(done=0, total=0, name='', match=0, matches=0)
        waiting = {item[2] for item in _queue}
        added = [item for item in items if item[2] not in waiting]
        _queue.extend(added)
        _progress['total'] += len(added)
        if _worker is None and (_queue or store.path not in _checked):
            _worker = threading.Thread(target=_work, args=(app, store), name='fm27-record', daemon=True)
            _worker.start()
        return dict(_progress) if _queue or _progress.get('unit') == 'ranges' and _worker else None


def begin(app, wait=20.):
    """From now on take in what is new without being asked, so that the page finds it done; first when the app has started up."""
    global _following
    _following = True
    first = threading.Timer(wait, follow, (app,))
    first.daemon = True
    first.start()


def follow(app):
    """Take in an experiment that has ended or was deleted, if begin() asked for it. Never fails."""
    if not _following:
        return
    try:
        store = _store(app)
        _start(app, store, _sync(app, store))
    except Exception:
        pass


def forget(app, key):
    """Remove what was kept of a deleted experiment."""
    for ending in ('json', 'names', 'part'):
        try:
            (app.RUNS.parent / CACHE / f'{key}.{ending}').unlink(missing_ok=True)
        except OSError:
            pass
    follow(app)


# Answers ------------------------------------------------------------------------

def index(app):
    """The tactics and opponents of every experiment, from what is already small: {id: {...}}.

    A tactic is [fingerprint, name]; the fingerprint is '' where only the name is known without reading
    the experiment's inputs. An experiment with one tested tactic also has its estimated points and xG difference.
    """
    with app.LOCK:
        jobs = [(key, job.get('tactic_snapshots') or {}, job.get('schedule') or {},
                 (job.get('tactic_pool') or {}).get('entries') or []) for key, job in app.JOBS.items()]
    found, stored = {}, _store(app).filters()
    for key, snapshots, schedule, pool in jobs:
        known = stored.get(key) or {}
        tactics, opponents = dict(known.get('tactics') or {}), set(known.get('opponents') or ())
        names = set(tactics.values())
        for item in snapshots.values():
            if item.get('name') and item['name'] not in names:
                tactics.setdefault('name:' + item['name'], item['name'])
            opponents.add(_text((item.get('opponent') or {}).get('name')))
        opponents.update(_text(item.get('opponent')) for item in schedule.values())
        opponents.update(_text(item.get('name')) for item in pool if isinstance(item, dict))
        found[key] = {'tactics': [['' if digest.startswith('name:') else digest, name]
                                  for digest, name in tactics.items() if name],
                      'opponents': sorted(opponents - {''}), **{field: known.get(field) for field in ('xp', 'xp_range', 'net')}}
    return {'jobs': found}


CHOICES = {'text': ('', str), 'source': ('', ('', 'own', 'test')), 'quality': ('', ('', 'underdog', 'even', 'favourite')), 'minimum': (0, int),
           'sort': ('matches', ('matches', 'xp', 'points', 'net', 'name')), 'direction': (-1, (-1, 1)), 'limit': (None, int), 'offset': (0, int)}


def _choices(asked):
    """How the list is filtered and sorted, from a request."""
    found = {}
    for name, (usual, allowed) in CHOICES.items():
        value = asked.get(name, usual)
        if value is not None and not (type(value) is int and value >= 0 if allowed is int else isinstance(value, allowed) if allowed is str
                                      else value in allowed) or value is None and usual is not None:
            raise ValueError('战绩请求无效')
        found[name] = value
    return found


def request(app, data):
    """The tactics that can be chosen and the record of one of them.

    ``list`` asks for the tactics, all of them or filtered and sorted (CHOICES); ``tactic`` for a record. ``ids`` narrows
    that record to some experiments (None: every one the tactic was in). Changed versions that a search or screen only
    tried are left out: ``variants`` adds them to the list, ``changed`` to the opponents. ``tests`` counts the matches
    from the folder "record" as well.
    """
    try:
        return _request(app, data)
    except sqlite3.DatabaseError as error:
        if not record_store.damaged(error):
            raise
        _store(app).reset()
        return _request(app, data)


def _request(app, data):
    if data.get('index') is True:
        return index(app)
    ids, where, minimum = data.get('ids'), data.get('where') or {}, data.get('minimum') or 0
    opened, tactic, wanted = data.get('open') or [], data.get('tactic'), data.get('list')
    if (not all(isinstance(value, list) and all(isinstance(item, str) for item in value) for value in (ids or [], opened))
            or not isinstance(where, dict) or type(minimum) is not int or tactic is not None and not isinstance(tactic, str)):
        raise ValueError('战绩请求无效')
    choices = _choices(wanted if isinstance(wanted, dict) else {})
    store, scope = _store(app), record_store.OWN if data.get('tests') is False else record_store.ALL
    missing = _sync(app, store)
    progress = _start(app, store, missing)
    stamp, ready = store.stamp(), store.count(record_store.OWN)
    answer = {'stamp': stamp, **({'preparing': progress} if progress else {})}
    # While waiting, the page says what it has; worked out again only when there is more.
    if progress and data.get('have') in (stamp, ready):
        return answer
    answer['ready'] = ready
    answer['datasets'] = _datasets(app, store)
    if wanted is True or isinstance(wanted, dict):
        answer['tactics'], answer['found'] = store.listed(scope, data.get('variants') is True, **choices)
        left = store.excluded()
        if _failed:
            left['unreadable'] += sum(count for _, count in _failed.values())
        answer['left'] = dict(left)
    if tactic and (found := store.record(tactic, scope, ids, data.get('changed') is True, minimum, where, opened)):
        answer['record'] = found
    return answer


def _datasets(app, store):
    """The files with test matches, as the page lists them."""
    held = store.files()
    return [{'file': name, 'title': item.get('title') or '', 'matches': item.get('matches') or 0, 'tactics': item.get('tactics') or 0,
             'state': item['state'] if item.get('stamp') == json.dumps(stamp) else 'waiting'}
            for name, stamp in _files(app).items() for item in [held.get(name) or {}]]
