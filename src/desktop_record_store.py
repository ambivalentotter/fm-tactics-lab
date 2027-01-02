"""The stored summary behind the tactic record: one SQLite file in the data folder, from which the page is answered.

What is kept of a match is its input, seed, score and xG. An input belongs to a fixture, which is two tactics in
one setting: the same fixture with the same seed is the same match, whichever experiment played it. Equal copies
count once; copies with different results are all left out. What is counted of each fixture (played) and of each
tactic (catalogue) is worked out when matches come in, for what they touch only.

Experiments come from two sources: the user's own (test = 0) and the files in the folder "record" beside the
experiments (test = 1). Everything is counted twice, without (scope 0) and with (scope 1) those files.
"""
import hashlib
import json
import math
import sqlite3
import threading
from collections import Counter
from contextlib import closing

import desktop_points as points

MEASURE = points.now()
FORMAT = 2
OWN, ALL = 0, 1
QUALITIES = ('underdog', 'even', 'favourite', '')
TURNED = {'underdog': 'favourite', 'favourite': 'underdog'}  # the team quality as the other team sees it
MOST_SETUPS = 20  # different squads, set pieces or engines that a tactic's record tells apart
TOTAL = 'total'   # the name under which the total's row is opened
AT_ONCE = 400     # rows asked for in one statement

TABLES = """
CREATE TABLE meta(name TEXT PRIMARY KEY, value TEXT);
CREATE TABLE experiments(id INTEGER PRIMARY KEY, uid TEXT UNIQUE, test INTEGER, file TEXT, folder TEXT, key TEXT, name TEXT, created REAL,
    taken INTEGER, mark TEXT, groups TEXT, excluded TEXT, filters TEXT);
CREATE TABLE files(name TEXT PRIMARY KEY, stamp TEXT, state TEXT, title TEXT, matches INTEGER, tactics INTEGER);
CREATE TABLE tactics(id INTEGER PRIMARY KEY, digest TEXT UNIQUE, parts TEXT, shape TEXT, origin TEXT);
CREATE TABLE names(id INTEGER PRIMARY KEY, text TEXT UNIQUE);
CREATE TABLE settings(id INTEGER PRIMARY KEY, text TEXT UNIQUE);
CREATE TABLE fixtures(id INTEGER PRIMARY KEY, digest TEXT UNIQUE, home INTEGER, away INTEGER);
CREATE INDEX fixtures_home ON fixtures(home);
CREATE INDEX fixtures_away ON fixtures(away);
CREATE TABLE inputs(id INTEGER PRIMARY KEY, experiment INTEGER, stem INTEGER, fixture INTEGER, home_setting INTEGER, away_setting INTEGER,
    home_whole INTEGER, away_whole INTEGER, home_name INTEGER, away_name INTEGER, tested INTEGER, part TEXT, start INTEGER,
    n INTEGER DEFAULT 0, twice INTEGER DEFAULT 0, clash INTEGER DEFAULT 0);
CREATE INDEX inputs_fixture ON inputs(fixture);
CREATE INDEX inputs_experiment ON inputs(experiment, stem);
CREATE TABLE matches(input INTEGER, seed INTEGER, copy INTEGER, home INTEGER, away INTEGER, xg REAL, xga REAL, calm REAL,
    PRIMARY KEY(input, seed, copy)) WITHOUT ROWID;
CREATE TABLE played(tactic INTEGER, scope INTEGER, fixture INTEGER, quality TEXT, opponent INTEGER, n INTEGER, won INTEGER, drawn INTEGER,
    net REAL, judged INTEGER, middle REAL, points REAL, goals REAL, calm REAL, tested INTEGER, PRIMARY KEY(tactic, scope, fixture, quality)) WITHOUT ROWID;
CREATE INDEX played_fixture ON played(fixture);
CREATE TABLE catalogue(scope INTEGER, tactic INTEGER, name TEXT, also TEXT, whole INTEGER, jobs TEXT, matches INTEGER DEFAULT 0, tested INTEGER DEFAULT 0,
    variant INTEGER DEFAULT 0, differs TEXT DEFAULT '[]', figures TEXT DEFAULT '{}', ranges TEXT, PRIMARY KEY(scope, tactic)) WITHOUT ROWID;
CREATE INDEX catalogue_name ON catalogue(scope, name);
"""


def _text(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def _short(text):
    """A number in place of a text that only has to be recognised."""
    return int.from_bytes(hashlib.sha256(text.encode('utf8')).digest()[:8], 'little', signed=True)


def _parts(values):
    values = list(values)
    return [values[start:start + AT_ONCE] for start in range(0, len(values), AT_ONCE)]


def _marks(values):
    return ','.join('?' * len(values))


def damaged(error):
    """Whether an error of the database says that the file itself cannot be used."""
    return not isinstance(error, sqlite3.OperationalError) or any(
        word in str(error) for word in ('no such', 'malformed', 'not a database', 'disk I/O'))


class Store:
    """``version`` names everything the contents depend on; a file with another one is made anew."""

    def __init__(self, path, version):
        self.path, self.version = path, _text([FORMAT, points.FIGURES['version'], version])
        self.reading, self.writing = threading.RLock(), threading.RLock()
        self._reader = self._writer = None

    # The file -----------------------------------------------------------------------

    def _connect(self):
        connection = sqlite3.connect(self.path, timeout=30, isolation_level=None, check_same_thread=False)
        try:
            connection.execute('PRAGMA journal_mode=WAL')
            connection.execute('PRAGMA synchronous=NORMAL')
            connection.execute('PRAGMA cache_size=-16000')
        except BaseException:
            connection.close()
            raise
        return connection

    def _remove(self):
        for ending in ('', '-wal', '-shm'):
            self.path.with_name(self.path.name + ending).unlink(missing_ok=True)

    def _open(self):
        """Both connections, on a file of this version. An unusable file is replaced by an empty one."""
        if self._reader:
            return
        with self.writing, self.reading:
            if self._reader:
                return
            found = None
            try:
                self._writer = self._connect()
                found = self._writer.execute("SELECT value FROM meta WHERE name='version'").fetchone()
            except sqlite3.DatabaseError as error:
                if not damaged(error):
                    self.close()
                    raise
            if not found or found[0] != self.version:
                self.close()
                self._remove()
                self._writer = self._connect()
                self._writer.executescript('BEGIN;' + TABLES)
                self._writer.execute("INSERT INTO meta VALUES('version', ?), ('stamp', '0')", (self.version,))
                self._writer.execute('COMMIT')
            self._reader = self._connect()

    def close(self):
        with self.writing, self.reading:
            for connection in (self._reader, self._writer):
                if connection:
                    connection.close()
            self._reader = self._writer = None

    def reset(self):
        """Start again with an empty file."""
        with self.writing, self.reading:
            self.close()
            self._remove()
            self._open()

    def sound(self):
        """Whether the whole file can be read. Reading goes on meanwhile."""
        try:
            self._open()
            with self.writing, closing(self._connect()) as own:
                return own.execute('PRAGMA quick_check(1)').fetchone()[0] == 'ok'
        except sqlite3.DatabaseError as error:
            if damaged(error):
                return False
            raise

    def read(self, statement, values=()):
        self._open()
        with self.reading:
            self._open()
            return self._reader.execute(statement, values).fetchall()

    def stamp(self):
        """Another text after every change of the contents."""
        return str(self.read("SELECT value FROM meta WHERE name='stamp'")[0][0])

    def change(self):
        """A transaction: everything written in it counts, or nothing."""
        return _Change(self)

    def experiments(self, test):
        """{uid: (key, file, folder, matches taken in, the last of them)} of the experiments."""
        return {uid: rest for uid, *rest in self.read('SELECT uid, key, file, folder, taken, mark FROM experiments WHERE test=?', (test,))}

    def filters(self):
        """{uid: what the experiment page shows and filters by}, of the user's own experiments."""
        return {uid: json.loads(text) for uid, text in self.read('SELECT uid, filters FROM experiments WHERE test=0')}

    def files(self):
        """{name: what is known of it} of the files with test matches."""
        return {name: dict(zip(('stamp', 'state', 'title', 'matches', 'tactics'), rest)) for name, *rest in self.read('SELECT * FROM files')}

    def excluded(self):
        return sum((Counter(json.loads(text)) for text, in self.read('SELECT excluded FROM experiments')), Counter())

    def count(self, scope):
        return self.read('SELECT COUNT(*) FROM experiments WHERE test<=?', (scope,))[0][0]

    # Choosing -------------------------------------------------------------------------

    def listed(self, scope=ALL, variants=False, text='', source='', quality='', minimum=0, sort='matches', direction=-1,
               limit=None, offset=0):
        """(the tactics to choose from, how many there are without ``limit``)."""
        words, found = text.casefold().split(), []
        for row in self.read(
                'SELECT t.digest, t.shape, t.origin, c.name, c.also, c.whole, c.jobs, c.matches, c.variant, c.differs, c.figures, c.ranges, '
                'COALESCE(o.matches, 0), c.tested FROM catalogue c JOIN tactics t ON t.id=c.tactic LEFT JOIN catalogue o ON o.scope=0 AND o.tactic=c.tactic '
                'WHERE c.scope=? AND c.matches>0 AND (c.whole OR ?)', (scope, variants)):
            digest, _, _, name, also, whole, _, matches, variant, _, sums, _, own, _ = row
            if words:
                names = f'{name} #{variant} {" ".join(json.loads(also))}'.casefold()
                if not all(word in names for word in words):
                    continue
            if source == 'own' and not own or source == 'test' and own == matches:
                continue
            judged = _judged(json.loads(sums), quality)
            if quality and not judged['counted'] or minimum and judged['counted'] < minimum:
                continue
            value = (name.casefold() or None if sort == 'name' else matches if sort == 'matches' and not quality
                     else judged['counted' if sort == 'matches' else sort])
            found.append((value, (not whole, -matches, digest), row, judged))
        # Equal values: tactics before tried versions, then the most matches.
        found.sort(key=lambda item: item[1])
        if sort != 'matches' or quality or direction > 0:
            known = sorted((item for item in found if item[0] is not None), key=lambda item: item[0], reverse=direction < 0)
            found = known + [item for item in found if item[0] is None]
        played = {number: rest for number, *rest in self.read('SELECT id, uid, created FROM experiments')}
        rows = []
        for _, _, row, judged in found[offset:None if limit is None else offset + limit]:
            digest, shape, origin, name, also, whole, jobs, matches, variant, differs, sums, ranges, own, tested = row
            jobs, span = [played[int(job)] for job in json.loads(jobs) if int(job) in played], json.loads(ranges or 'null')
            rows.append({'id': digest, 'name': name, 'also': json.loads(also), 'variant': variant, 'differs': json.loads(differs),
                         'whole': bool(whole), 'matches': matches, 'experiments': len(jobs), 'own': own, 'test': matches - own, 'tested': tested,
                         **judged, 'xp_range': span if quality in ('', 'even') else None,
                         'qualities': {level: item[0] for level, item in json.loads(sums).items() if level},
                         'levels': {level: {field: value for field, value in _judged({level: item}, level).items() if field != 'xp_matches'}
                                    for level, item in json.loads(sums).items() if level},
                         'shape': json.loads(shape) if shape else None, 'origin': origin,
                         'last': max((created for _, created in jobs if created is not None), default=None),
                         **({'jobs': sorted(uid for uid, _ in jobs)} if variant else {})})
        return rows, len(found)

    def _named(self, scope, digests):
        """{digest: what the page shows of the tactic's name}"""
        found = {}
        for some in _parts(digests):
            for digest, name, also, variant, differs, whole in self.read(
                    'SELECT t.digest, c.name, c.also, c.variant, c.differs, c.whole FROM tactics t JOIN catalogue c '
                    f'ON c.tactic=t.id AND c.scope=? WHERE t.digest IN ({_marks(some)})', (scope, *some)):
                found[digest] = {'id': digest, 'name': name, 'also': json.loads(also), 'variant': variant,
                                 'differs': json.loads(differs), 'whole': bool(whole)}
        return found

    # The record of a tactic -------------------------------------------------------------

    def _gathered(self, tactic, scope, ids=None, changed=False):
        """(the counted matches, {experiment: matches against tried versions}, duplicates, conflicts) of one tactic.

        The matches come as groups with the same input. ``changed`` also gives those against tried versions.
        """
        uids, both = {}, set()
        for number, uid, test, groups in self.read('SELECT id, uid, test, groups FROM experiments WHERE test<=?', (scope,)):
            if ids is None or uid in ids:
                uids[number] = test, uid
            if json.loads(groups) == ['A', 'B']:
                both.add(number)
        entered = {number for number, in self.read('SELECT tactic FROM catalogue WHERE scope=? AND whole', (scope,))} | {tactic}
        fixtures = {}
        for row in self.read(
                'SELECT f.id, f.home, f.away, i.id, i.experiment, i.home_setting, i.away_setting, i.tested, i.part, i.n, i.twice, i.clash '
                'FROM (SELECT * FROM fixtures WHERE home=?1 UNION ALL SELECT * FROM fixtures WHERE away=?1 AND home<>?1) f '
                'JOIN inputs i ON i.fixture=f.id WHERE i.n>0', (tactic,)):
            if row[4] in uids:
                fixtures.setdefault(row[0], []).append(row)
        tried, duplicates, conflicts, wanted = Counter(), 0, 0, []
        for inputs in fixtures.values():
            inputs.sort(key=lambda row: (uids[row[4]], row[3]))
            _, home, away, _, job, *_, count, twice, clash = inputs[0]
            if changed or len(inputs) > 1 or (away if home == tactic else home) in entered:
                wanted.append(inputs)
            else:
                tried[uids[job][1]] += count - twice - clash
                duplicates, conflicts = duplicates + twice, conflicts + clash
        found, settings = [], {}
        for some in _parts(wanted):
            with self.reading:
                stored = _results(self._reader, [row[3] for inputs in some for row in inputs])
            for inputs in some:
                _, home, away, *_ = inputs[0]
                opponent = away if home == tactic else home
                kept, twice, clash = unique([(row, stored.get(row[3], ())) for row in inputs])
                duplicates, conflicts = duplicates + twice, conflicts + clash
                for row, results in kept:
                    if opponent not in entered:
                        tried[uids[row[4]][1]] += len(results)
                        if not changed:
                            continue
                    # Against itself it is the side that was tested.
                    side = row[7] if home == away else int(home != tactic)
                    found.append((uids[row[4]], min(result[0] for result in results), row[3], side, row[5 + side], opponent,
                                  row[8] if row[4] in both else '', results))
        found.sort(key=lambda item: item[:3])
        for some in _parts({item[4] for item in found}):
            settings.update((number, json.loads(text)) for number, text in
                            self.read(f'SELECT id, text FROM settings WHERE id IN ({_marks(some)})', some))
        digests = {}
        for some in _parts({item[5] for item in found}):
            digests.update(self.read(f'SELECT id, digest FROM tactics WHERE id IN ({_marks(some)})', some))
        matches = []
        for (test, uid), _, _, side, place, opponent, part, results in found:
            setting = settings[place]
            own, other = setting['familiarity']
            matches.append({
                'opponent': digests[opponent], 'quality': setting['quality'] or '',
                'familiarity': '' if own is None and other is None else f'{own or "-"}:{other or "-"}',
                'importance': '' if setting['importance'] is None else str(setting['importance']),
                'source': 'test' if test else 'own', 'setup': setting['setup'], 'about': setting['about'], 'experiment': uid, 'group': part,
                'cell': (opponent, setting['id'], side),
                'results': _turned(results) if side else results})
        return matches, tried, duplicates, conflicts

    def record(self, tactic, scope=ALL, ids=None, changed=False, minimum=0, where=None, opened=()):
        """How one tactic fared against every other, from its own side whichever side an experiment tested, or None.

        ``changed`` also counts the matches against versions that a search or screen only tried.
        """
        self._open()
        with self.reading:   # one state of the file for all that is read
            self._reader.execute('BEGIN')
            try:
                row = self.read('SELECT t.id, c.jobs, t.shape, t.origin FROM tactics t JOIN catalogue c ON c.tactic=t.id AND c.scope=? '
                                'WHERE t.digest=?', (scope, tactic))
                if not row:
                    return None
                number, jobs, shape, origin = row[0]
                matches, tried, duplicates, conflicts = self._gathered(number, scope, ids, changed)
                names = self._named(scope, {tactic, *(match['opponent'] for match in matches)})
                about = {number: rest for number, *rest in self.read('SELECT id, uid, name, created, test FROM experiments')}
            finally:
                self._reader.execute('ROLLBACK')
        circumstances = _circumstances(matches)
        # A filter that no longer leaves a choice is dropped.
        where = {field: value for field, value in (where or {}).items() if value in circumstances.get(field, ())}

        def counted(field, some):
            counts = _counts(field, some)
            return [{'value': value, 'n': counts[value]} for value in circumstances[field] if counts[value]]

        def worked_out(some):
            cells, even = {}, {}
            for match in some:
                for groups in (cells, even) if match['quality'] == 'even' else (cells,):
                    groups.setdefault(match['cell'], []).extend(match['results'])
            return figures(list(cells.values()), list(even.values()))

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
        sizes = {opponent: sum(len(match['results']) for match in some) for opponent, some in opponents.items()}
        few = [size for size in sizes.values() if size < minimum]
        shown = {opponent: some for opponent, some in opponents.items() if sizes[opponent] >= minimum}
        rows = [{**names[opponent], 'itself': opponent == tactic, **worked_out(some), **({'lines': lines(some)} if opponent in opened else {})}
                for opponent, some in sorted(shown.items(), key=lambda row: (-sizes[row[0]], row[0]))]
        everything = [match for some in shown.values() for match in some]
        played = sorted((*about[int(job)], count) for job, count in json.loads(jobs).items())
        return {**names[tactic], 'shape': json.loads(shape) if shape else None, 'origin': origin,
                'experiments': [{'id': uid, 'n': count, 'changed': tried[uid], 'name': name, 'created': created,
                                 'source': 'test' if test else 'own'} for uid, name, created, test, count in played],
                'chosen': [uid for uid, *_ in played if ids is None or uid in ids],
                'circumstances': [{'field': field, 'values': counted(field, matches),
                                   **({'setups': _setups(matches)} if field == 'setup' else {})} for field in circumstances],
                'where': where, 'rows': rows,
                # The total covers the rows that are shown, whatever filter hides the others.
                'total': {**worked_out(everything), 'mix': [{'field': field, 'values': counted(field, everything)}
                                                            for field in circumstances if field not in where],
                          **({'lines': lines(everything)} if TOTAL in opened else {})} if everything else None,
                'hidden': {'tactics': len(few), 'matches': sum(few)},
                # Against changed versions, counted above only if they were asked for.
                'changed': sum(tried.values()), 'duplicates': duplicates, 'conflicts': conflicts}

    def ranges(self, pause=lambda: False, step=lambda done, total: None):
        """Work out the missing 95% ranges of the list, until ``pause()``. They need every match of a tactic."""
        waiting = [(scope, tactic) for scope, tactic, text in self.read(
            'SELECT scope, tactic, figures FROM catalogue WHERE ranges IS NULL AND matches>=? ORDER BY tactic, scope', (MEASURE.least,))
            if _judged(json.loads(text), '')['xp'] is not None]
        for done, (scope, tactic) in enumerate(waiting):
            if pause():
                return
            step(done, len(waiting))
            stamp, cells = self.stamp(), {}
            for match in self._gathered(tactic, scope)[0]:
                if match['quality'] == 'even':
                    cells.setdefault(match['cell'], []).extend(match['results'])
            span = estimate(list(cells.values()))[1]
            with self.writing:
                if self.stamp() == stamp:   # Otherwise matches came in meanwhile, and it is worked out the next time.
                    self._writer.execute('UPDATE catalogue SET ranges=? WHERE scope=? AND tactic=?', (_text(span), scope, tactic))
        if waiting:
            with self.writing:
                self._writer.execute("UPDATE meta SET value=value+1 WHERE name='stamp'")


def _results(db, inputs):
    """{input: [(seed, goals at home, goals away, their xG, half the gap in the calm score or None)]}"""
    found = {}
    for some in _parts(inputs):
        for number, *result in db.execute(
                f'SELECT input, seed, home, away, xg, xga, calm FROM matches WHERE input IN ({_marks(some)}) ORDER BY input, seed, copy', some):
            found.setdefault(number, []).append(tuple(result))
    return found


def _turned(results):
    """Matches as the away team sees them."""
    return [(seed, away, home, xga, xg, None if calm is None else -calm) for seed, home, away, xg, xga, calm in results]


def unique(inputs):
    """Each match of a fixture once: ([(input, its results)], duplicates, conflicts).

    ``inputs``: [(input, results)], the first one first. Copies with different results are all left out.
    """
    if len(inputs) == 1 and len({result[0] for result in inputs[0][1]}) == len(inputs[0][1]):
        return [inputs[0]] if inputs[0][1] else [], 0, 0
    kept, clashes, twice = {}, {}, 0
    for number, (_, results) in enumerate(inputs):
        for result in results:
            seed = result[0]
            if seed in clashes:
                clashes[seed] += 1
            elif seed not in kept:
                kept[seed] = number, result
            elif [round(value, 6) for value in kept[seed][1][:5]] == [round(value, 6) for value in result[:5]]:
                twice += 1
            else:
                del kept[seed]
                clashes[seed] = 2
    found = {}
    for number, result in kept.values():
        found.setdefault(number, []).append(result)
    return [(inputs[number][0], found[number]) for number in sorted(found)], twice, sum(clashes.values())


class _Change:
    def __init__(self, store):
        self.store, self.fixtures, self.tactics, self.numbers = store, set(), set(), {}

    def __enter__(self):
        self.store.writing.acquire()
        try:
            self.store._open()
            self.db = self.store._writer
            self.db.execute('BEGIN IMMEDIATE')
        except BaseException:
            self.store.writing.release()
            raise
        return self

    def __exit__(self, kind, error, trace):
        try:
            if kind is None:
                self._count()
                self._catalogue()
                self.db.execute("UPDATE meta SET value=value+1 WHERE name='stamp'")
                self.db.execute('COMMIT')
        finally:
            try:
                if self.db.in_transaction:
                    self.db.execute('ROLLBACK')
            except sqlite3.Error:
                pass
            self.store.writing.release()

    # Experiments ------------------------------------------------------------------------

    def drop(self, uid):
        row = self.db.execute('SELECT id FROM experiments WHERE uid=?', (uid,)).fetchone()
        if row:
            self._clear(row[0])
            self.db.execute('DELETE FROM experiments WHERE id=?', row)

    def file(self, name, stamp, state, about):
        """Note what was found in a file with test matches; without ``stamp`` it is gone."""
        self.db.execute('DELETE FROM files WHERE name=?', (name,))
        if stamp:
            self.db.execute('INSERT INTO files VALUES(?, ?, ?, ?, ?, ?)', (name, stamp, state, *(about.get(field) for field in ('title', 'matches', 'tactics'))))

    def _clear(self, number):
        self.fixtures.update(fixture for fixture, in self.db.execute('SELECT DISTINCT fixture FROM inputs WHERE experiment=?', (number,)))
        self.db.execute('DELETE FROM matches WHERE input IN (SELECT id FROM inputs WHERE experiment=?)', (number,))
        self.db.execute('DELETE FROM inputs WHERE experiment=?', (number,))

    def experiment(self, uid, test=0, file='', folder='', more=False):
        """Begin to take in an experiment. What is stored of it goes first, unless ``more`` matches are added to it."""
        row = self.db.execute('SELECT id, groups, excluded FROM experiments WHERE uid=?', (uid,)).fetchone()
        if row and not more:
            self._clear(row[0])
        self.number = row[0] if row else self.db.execute(
            'INSERT INTO experiments(uid, test, file, folder) VALUES(?, ?, ?, ?)', (uid, test, file, folder)).lastrowid
        self.groups = set(json.loads(row[1])) if row and more else set()
        self.excluded = Counter(json.loads(row[2])) if row and more else Counter()

    def _number(self, table, column, value, **rest):
        """The number of a row that is kept once, recognised by one column."""
        key = table, value
        if key not in self.numbers:
            row = self.db.execute(f'SELECT id FROM {table} WHERE {column}=?', (value,)).fetchone()
            self.numbers[key] = row[0] if row else self.db.execute(
                f'INSERT INTO {table}({", ".join([column, *rest])}) VALUES({_marks([column, *rest])})', (value, *rest.values())).lastrowid
        return self.numbers[key]

    def add(self, data):
        """Some matches of the experiment, as desktop_combined_results.prepare() gives them."""
        if len(self.numbers) > 50000:
            self.numbers.clear()
        tactics = [self._number('tactics', 'digest', item['id'], parts=_text(item['parts'])) for item in data['tactics']]
        for number, item in zip(tactics, data['tactics']):
            for field, value in (('shape', item.get('shape') and _text(item['shape'])), ('origin', item.get('origin'))):
                if value:
                    self.db.execute(f'UPDATE tactics SET {field}=? WHERE id=? AND {field} IS NULL', (value, number))
        inputs, counts = {}, Counter(row[0] for row in data['matches'])
        for place, entry in enumerate(data['inputs']):
            if not counts[place]:
                continue
            fixture = self._number('fixtures', 'digest', entry['match'], **dict(zip(('home', 'away'), (tactics[side[0]] for side in entry['sides']))))
            stem = None if entry.get('stem') is None else _short(entry['stem'])
            row = stem is not None and self.db.execute('SELECT id FROM inputs WHERE experiment=? AND stem=?', (self.number, stem)).fetchone()
            inputs[place] = row[0] if row else self.db.execute(
                'INSERT INTO inputs(experiment, stem, fixture, home_setting, away_setting, home_whole, away_whole, home_name, away_name, tested, part, start) '
                f'VALUES({_marks(range(12))})',
                (self.number, stem, fixture, *(self._number('settings', 'text', _text(data['settings'][side[1]])) for side in entry['sides']),
                 *(side[2] for side in entry['sides']), *(self._number('names', 'text', data['tactics'][side[0]]['name']) for side in entry['sides']),
                 entry['tested'], entry['group'], entry.get('start'))).lastrowid
            self.fixtures.add(fixture)
        copies, rows = {}, []
        for place, seed, *result in data['matches']:
            key = inputs[place], seed
            if key not in copies:
                copies[key] = self.db.execute('SELECT COUNT(*) FROM matches WHERE input=? AND seed=?', key).fetchone()[0]
            rows.append((*key, copies[key], *result))
            copies[key] += 1
        self.db.executemany('INSERT INTO matches VALUES(?, ?, ?, ?, ?, ?, ?, ?)', rows)
        self.db.executemany('UPDATE inputs SET n=n+? WHERE id=?', [(counts[place], number) for place, number in inputs.items()])
        self.groups.update(data.get('groups') or {entry['group'] for entry in data['inputs']} - {''})
        self.excluded.update(data['excluded'])

    def done(self, key, name='', created=None, taken=0, mark=None):
        """The experiment is complete: what the experiment page shows of it, and where its searched tactics come from."""
        names, opponents, tested = {}, set(), set()
        for side, *sides in self.db.execute(
                'SELECT DISTINCT i.tested, f.home, h.digest, i.home_whole, n.text, f.away, a.digest, i.away_whole, m.text FROM inputs i '
                'JOIN fixtures f ON f.id=i.fixture JOIN tactics h ON h.id=f.home JOIN tactics a ON a.id=f.away '
                'JOIN names n ON n.id=i.home_name JOIN names m ON m.id=i.away_name WHERE i.experiment=? ORDER BY i.id', (self.number,)):
            own, other = (sides[:4], sides[4:])[::-1 if side else 1]
            tested.add(own[0])
            if own[2]:
                names[own[1]] = own[3]
            opponents.add(other[3])
        filters = {'tactics': names, 'opponents': sorted(opponents - {''})}
        if len(tested) == 1:
            filters.update(self._alone())
        own = 'CASE i.tested WHEN 0 THEN f.home ELSE f.away END'
        start = self.db.execute(f'SELECT t.id, t.digest FROM inputs i JOIN fixtures f ON f.id=i.fixture JOIN tactics t ON t.id={own} '
                                'WHERE i.experiment=? AND i.start=1 LIMIT 1', (self.number,)).fetchone()
        if start:
            self.db.execute(f'UPDATE tactics SET origin=? WHERE origin IS NULL AND id<>? AND id IN (SELECT {own} FROM inputs i '
                            'JOIN fixtures f ON f.id=i.fixture WHERE i.experiment=? AND i.start=0)', (start[1], start[0], self.number))
        self.db.execute('UPDATE experiments SET key=?, name=?, created=?, taken=?, mark=?, groups=?, excluded=?, filters=? WHERE id=?',
                        (key, name, created, taken, mark, _text(sorted(self.groups)), _text(self.excluded), _text(filters), self.number))

    def _alone(self):
        """Estimated points and xG difference of an experiment's only tested tactic."""
        cells, sides = {}, {number: (fixture, side, json.loads(text)['quality'] == 'even') for number, fixture, side, text in self.db.execute(
            'SELECT i.id, i.fixture, i.tested, s.text FROM inputs i JOIN settings s ON s.id=i.home_setting WHERE i.experiment=?', (self.number,))}
        for some in _parts(sides):
            for number, results in _results(self.db, some).items():
                cells.setdefault(sides[number], []).extend(_turned(results) if sides[number][1] else results)
        groups = list(cells.values())
        count = sum(map(len, groups))
        if not count:
            return {}
        value, around = estimate([group for (_, _, even), group in cells.items() if even])
        return {'xp': value, 'xp_range': around, 'net': math.fsum(row[3] - row[4] for group in groups for row in group) / count}

    # Counting ---------------------------------------------------------------------------

    def _count(self):
        """What was played of each fixture that was touched, seen from each of its tactics."""
        for some in _parts(sorted(self.fixtures)):
            places = _marks(some)
            fixtures = {number: (home, away, []) for number, home, away in
                        self.db.execute(f'SELECT id, home, away FROM fixtures WHERE id IN ({places})', some)}
            qualities = {}
            for fixture, *row, setting in self.db.execute(
                    f'SELECT i.fixture, i.id, e.test, i.tested, i.home_setting FROM inputs i JOIN experiments e ON e.id=i.experiment '
                    f'WHERE i.fixture IN ({places}) ORDER BY e.test, e.uid, i.id', some):
                if setting not in qualities:
                    text, = self.db.execute('SELECT text FROM settings WHERE id=?', (setting,)).fetchone()
                    qualities[setting] = json.loads(text)['quality'] or ''
                fixtures[fixture][2].append((*row, qualities[setting]))
            stored = _results(self.db, [row[0] for *_, inputs in fixtures.values() for row in inputs])
            self.db.execute(f'DELETE FROM played WHERE fixture IN ({places})', some)
            rows, left = [], []
            for number, (home, away, inputs) in fixtures.items():
                self.tactics.update((home, away))
                for row in inputs:
                    _, twice, clash = unique([(row, stored.get(row[0], ()))])
                    left.append((twice, clash, row[0], twice, clash))
                for scope in (OWN, ALL):
                    sums, asked = {}, Counter()
                    for (_, _, tested, quality), results in unique([(row, stored.get(row[0], ())) for row in inputs if row[1] <= scope])[0]:
                        for side in (0, 1) if home != away else (tested,):
                            key = (away if side else home), (TURNED.get(quality, quality) if side else quality), (home if side else away)
                            asked[key] += len(results) * (side == tested)
                            sums.setdefault(key, []).extend(_turned(results) if side else results)
                    for (tactic, quality, opponent), results in sums.items():
                        judged = [(*MEASURE.halves(*row[1:3]), row[5]) for row in results if row[5] is not None] if quality == 'even' else []
                        rows.append((tactic, scope, number, quality, opponent, len(results), sum(row[1] > row[2] for row in results),
                                     sum(row[1] == row[2] for row in results), math.fsum(row[3] - row[4] for row in results),
                                     len(judged), *(map(math.fsum, zip(*judged)) if judged else (0.,) * 4), asked[tactic, quality, opponent]))
            self.db.executemany(f'INSERT INTO played VALUES({_marks(range(15))})', rows)
            self.db.executemany('UPDATE inputs SET twice=?, clash=? WHERE id=? AND (twice<>? OR clash<>?)', left)
            # Fixtures that are in no experiment any more.
            self.db.execute(f'DELETE FROM fixtures WHERE id IN ({places}) AND NOT EXISTS (SELECT 1 FROM inputs WHERE fixture=fixtures.id)', some)

    def _catalogue(self):
        """Names, matches and figures of each tactic that was touched."""
        names, turned = set(), set()
        for some in _parts(sorted(self.tactics)):
            places = _marks(some)
            before = {(scope, tactic): (name, whole) for scope, tactic, name, whole in self.db.execute(
                f'SELECT scope, tactic, name, whole FROM catalogue WHERE tactic IN ({places})', some)}
            found = {}
            one = ('SELECT f.{0} tactic, i.experiment job, i.{0}_name name, i.{0}_whole whole, i.n n FROM fixtures f JOIN inputs i ON i.fixture=f.id '
                   f'WHERE f.{{0}} IN ({places}) AND f.home<>f.away')
            # Against itself a match counts once, for the side that was entered whole. The other side only adds its name.
            itself = ('SELECT f.home, i.experiment, CASE WHEN i.away_whole>i.home_whole THEN i.away_name ELSE i.home_name END, '
                      f'MAX(i.home_whole, i.away_whole), i.n FROM fixtures f JOIN inputs i ON i.fixture=f.id WHERE f.home IN ({places}) AND f.home=f.away')
            other = ('SELECT f.home, i.experiment, CASE WHEN i.away_whole>i.home_whole THEN i.home_name ELSE i.away_name END, 0, 0 '
                     f'FROM fixtures f JOIN inputs i ON i.fixture=f.id WHERE f.home IN ({places}) AND f.home=f.away AND i.n>0')
            for tactic, job, test, name, whole, count in self.db.execute(
                    'SELECT p.tactic, p.job, e.test, n.text, MAX(p.whole), SUM(p.n) FROM '
                    f'({one.format("home")} UNION ALL {one.format("away")} UNION ALL {itself} UNION ALL {other}) p '
                    'JOIN experiments e ON e.id=p.job JOIN names n ON n.id=p.name GROUP BY 1, 2, 4', some * 4):
                for scope in range(test, ALL + 1):
                    called, jobs, entered = found.setdefault((scope, tactic), (Counter(), Counter(), set()))
                    called[test, name] += count
                    jobs[job] += count
                    entered.add(whole)
            rows = []
            for key, (called, jobs, entered) in found.items():
                # The names from the user's own experiments come before those from tests, then the more frequent ones.
                ordered = sorted(called.items(), key=lambda row: (row[0][0], -row[1], row[0][1]))
                name, *also = list(dict.fromkeys(name for (_, name), _ in ordered if name)) or ['']
                whole = int(any(entered))
                rows.append((*key, name, _text(also), whole, _text({str(job): count for job, count in sorted(jobs.items())})))
                old = before.pop(key, (name, 0))
                names.update(((key[0], name), (key[0], old[0])))
                if whole != old[1]:
                    turned.add(key[1])
            for key, (name, whole) in before.items():   # no longer in any experiment
                self.db.execute('DELETE FROM catalogue WHERE scope=? AND tactic=?', key)
                names.add((key[0], name))
                if whole:
                    turned.add(key[1])
            self.db.executemany(
                'INSERT INTO catalogue(scope, tactic, name, also, whole, jobs) VALUES(?, ?, ?, ?, ?, ?) ON CONFLICT(scope, tactic) DO UPDATE '
                'SET name=excluded.name, also=excluded.also, whole=excluded.whole, jobs=excluded.jobs', rows)
        # The figures leave out matches against tried versions, so they also change where an opponent was entered whole.
        wanted = set(self.tactics)
        for some in _parts(sorted(turned)):
            wanted.update(opponent for opponent, in self.db.execute(f'SELECT DISTINCT opponent FROM played WHERE tactic IN ({_marks(some)})', some))
        for some in _parts(sorted(wanted)):
            found = {}
            for scope, tactic, quality, entered, *sums, tested in self.db.execute(
                    'SELECT p.scope, p.tactic, p.quality, o.whole OR p.opponent=p.tactic, SUM(p.n), SUM(p.won), SUM(p.drawn), SUM(p.net), '
                    'SUM(p.judged), SUM(p.middle), SUM(p.points), SUM(p.goals), SUM(p.calm), SUM(p.tested) '
                    f'FROM played p JOIN catalogue o ON o.scope=p.scope AND o.tactic=p.opponent WHERE p.tactic IN ({_marks(some)}) GROUP BY 1, 2, 3, 4', some):
                item = found.setdefault((scope, tactic), [0, 0, {}])
                item[0] += sums[0]
                item[1] += tested
                if entered:
                    item[2][quality] = sums
            self.db.execute(f"UPDATE catalogue SET matches=0, tested=0, figures='{{}}', ranges=NULL WHERE tactic IN ({_marks(some)})", some)
            self.db.executemany('UPDATE catalogue SET matches=?, tested=?, figures=? WHERE scope=? AND tactic=?',
                                [(count, tested, _text(by_quality), *key) for key, (count, tested, by_quality) in found.items()])
        for scope, name in names:
            twins = self.db.execute('SELECT c.tactic, t.parts, c.variant, c.differs FROM catalogue c JOIN tactics t ON t.id=c.tactic '
                                    'WHERE c.scope=? AND c.name=? ORDER BY c.whole DESC, c.matches DESC, t.digest', (scope, name)).fetchall()
            first, rows = json.loads(twins[0][1]) if twins else {}, []
            for number, (tactic, parts, variant, differs) in enumerate(twins, 1):
                new = number if len(twins) > 1 else 0, _text([part for part, digest in json.loads(parts).items() if digest != first[part]])
                if new != (variant, differs):
                    rows.append((*new, scope, tactic))
            self.db.executemany('UPDATE catalogue SET variant=?, differs=? WHERE scope=? AND tactic=?', rows)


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


def _judged(by_quality, quality):
    """The figures of the list from the sums of each team quality. ``quality`` '' means all, also those of unknown quality.
    The estimated points are those between even teams."""
    sums = [by_quality[quality]] if quality and quality in by_quality else [] if quality else list(by_quality.values())
    if not sums:
        return {'counted': 0, 'points': None, 'net': None, 'xp': None, 'xp_matches': 0}
    count, won, drawn, net = (sum(column) for column in list(zip(*sums))[:4])
    judged, *parts = by_quality['even'][4:] if quality in ('', 'even') and 'even' in by_quality else [0]
    return {'counted': count, 'points': (3 * won + drawn) / count, 'net': net / count, 'xp_matches': judged,
            'xp': MEASURE.of_one(judged, parts[0] / judged, [part / judged for part in parts[1:]]) if judged else None}


def estimate(groups):
    """(estimated points per match, their 95% range) of matches between even teams, grouped as for spread(); None for too few."""
    groups = [[(match[0], *MEASURE.halves(*match[1:3]), match[5]) for match in group if match[5] is not None] for group in groups]
    groups = list(filter(None, groups))
    count = sum(map(len, groups))
    if count < MEASURE.least:
        return None, None
    middle, *gaps = (math.fsum(column) / count for column in list(zip(*(match for group in groups for match in group)))[1:])
    found, weight = MEASURE.of_one(count, middle, gaps), MEASURE.weights(2 / count)
    variance, freedom = spread([[(match[0], match[1] + math.fsum(w * gap for w, gap in zip(weight, match[2:]))) for match in group]
                                for group in groups])
    variance, freedom = MEASURE.error_of_one(variance, freedom, found - middle, weight)
    width = critical(freedom) * math.sqrt(variance)
    return found, [max(0., found - width), min(3., found + width)]


def figures(groups, even):
    """What the page shows of some matches: [[(seed, goals for, against, xG, opponent xG, ...)]], grouped as for spread().
    ``even``: those of the groups that were played between even teams."""
    matches = [match for group in groups for match in group]
    count = len(matches)
    won, drawn = (sum(_points(match) == value for match in matches) for value in (3, 1))
    own, xg, xga = (3 * won + drawn) / count, *(math.fsum(match[place] for match in matches) / count for place in (3, 4))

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
    between = bounds(own, _points, least)
    expected, around = estimate(even)
    return {'n': count, 'won': won, 'drawn': drawn, 'lost': count - won - drawn, 'points': own,
            'points_range': between and [max(0., between[0]), min(3., between[1])], 'xp': expected, 'xp_range': around, 'xg': xg, 'xga': xga,
            'net': xg - xga, 'net_range': bounds(xg - xga, lambda match: match[3] - match[4])}


# The circumstances of a record --------------------------------------------------------

def _counts(field, matches):
    counts = Counter()
    for match in matches:
        counts[match[field]] += len(match['results'])
    return counts


def _circumstances(matches):
    """The circumstances in which the matches differ: {field: [value]}, in the order shown."""
    values = {field: _counts(field, matches) for field in ('quality', 'familiarity', 'importance')}
    order = {'quality': QUALITIES.index}
    found = {field: sorted(counts, key=order.get(field, lambda value: (len(value), value)))
             for field, counts in values.items() if len(counts) > 1}
    # Squads change with the team quality, so they count as different only within one.
    if len({(match['quality'], match['setup']) for match in matches}) > len(values['quality']):
        setups = _counts('setup', matches).most_common()
        numbers = {setup: str(min(number, MOST_SETUPS + 1)) for number, (setup, _) in enumerate(setups, 1)}
        for match in matches:
            match['setup'] = numbers[match['setup']]
        found['setup'] = sorted({match['setup'] for match in matches}, key=int)
    if len({match['source'] for match in matches}) > 1:
        found['source'] = ['own', 'test']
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
