"""Names that tell tactics apart which share one.

A tactic keeps the name it was saved with. Where that says too little, a label adds a few words to be shown after it:

- Several tactics with one name: the one that was there first keeps the bare name. Every other one says what
  sets it apart from that one: the formation if it differs, else the one to three most telling changes, else the date.
- A tactic that Find best tactic found says what was changed, and which tactic it came from unless its name does.
- A tactic that a search found and an experiment still has under the name that an earlier version gave it says its present name.

Equal content under equal names is one tactic. A label stays as it was given when more tactics come. All texts exist in Chinese
('zh') and English ('en'), each short for a table and in full for hovering.
"""
import itertools
import json
import re
import threading
import time

from desktop_tactic_words import FOUND_BEFORE, OPTIMIZER, _written, changes, content, mark, short, shorten

VERSION = 1
FILE = 'tactic-names.json'
ORIGINAL = 26  # letters of the original's name in a table

# Names ----------------------------------------------------------------------------

def _seconds(since):
    if isinstance(since, str) and re.match(r'\d{8}_\d{6}', since):
        return time.mktime(time.strptime(since[:15], '%Y%m%d_%H%M%S'))
    return float(since or 0)


MONTHS = ('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')


def _date(since, clock=False):
    at = time.localtime(since)
    hour = f' {at.tm_hour:02d}:{at.tm_min:02d}' if clock else ''
    return {'zh': f'{at.tm_year}年{at.tm_mon}月{at.tm_mday}日{hour}', 'en': f'{at.tm_mday} {MONTHS[at.tm_mon - 1]} {at.tm_year}{hour}'}


def _plain(name):
    return ' '.join(name.split()).casefold()


NONE = {'zh': '', 'en': '', 'zh_full': '', 'en_full': ''}


def assign(items, kept=None):
    """{id: label} of some tactics; see NAMED below for what a label holds.

    An item is {'id', 'name', 'content' (or None), 'since' (seconds, or 20270101_143217), 'start' (the id of the tactic
    that a search began from, or None), 'start_name' (what that one is called now, if known)}. An id may come several times, also under several names: each name is told apart
    among its own; of several from one time the first in ``items`` counts as the older. ``kept`` holds labels given before, which stay unless they would stand for two tactics now.
    """
    known, uses = {}, {}
    for item in sorted(items, key=lambda item: _seconds(item.get('since'))):
        about = known.setdefault(item['id'], {'content': None, 'start': None, 'start_name': '', 'name': item['name'], 'found': ''})
        about['content'] = about['content'] or item.get('content')
        about['start'] = about['start'] or item.get('start')
        about['start_name'] = about['start_name'] or item.get('start_name') or ''
        if OPTIMIZER.fullmatch(item['name']):
            about['found'] = about['found'] or item['name']
        uses.setdefault(_plain(item['name']), {}).setdefault(item['id'], (item['name'], _seconds(item.get('since'))))
    given = {}
    for plain, tactics in uses.items():
        before = {}
        for key, (name, _) in tactics.items():
            label = (kept or {}).get(key) or {}
            label = label if label.get('name') == name else (label.get('also') or {}).get(name)
            if label:
                before[key] = {text: label.get(text, '') for text in NONE}
        taken = {}
        for key, label in before.items():
            taken.setdefault(label['en'], key)
        settled = {key: label for key, label in before.items() if taken[label['en']] == key}
        first = next((key for key, label in settled.items() if not label['en']), None) or next(iter(tactics))
        for key, (name, since) in tactics.items():
            if key not in settled:
                settled[key] = _told(key, name, since, known, None if key == first else first, set(taken))
                taken.setdefault(settled[key]['en'], key)
            given.setdefault(key, {})[name] = settled[key]
    # NAMED: the label of the first name a tactic had, and in 'also' those of its other names.
    found = {}
    for key, names in given.items():
        name = known[key]['name']
        found[key] = {'name': name, **names[name]}
        if len(names) > 1:
            found[key]['also'] = {other: label for other, label in names.items() if other != name}
    return found


def _told(key, name, since, known, first, taken):
    """The label of one tactic under one name. ``first`` is the tactic that has the bare name."""
    about, start = known[key], known.get(known[key]['start'])
    content_, front, whole = about['content'], {'zh': '', 'en': ''}, {'zh': '', 'en': ''}

    def told(other, short_front, full_front):
        found = changes(other, content_)
        if not found:
            return None
        text = short(found, lambda text: short_front['en'] + text in cores)
        return text and {**{language: short_front[language] + text[language] for language in ('zh', 'en')},
                         **{f'{language}_full': full_front[language] + _written(found, language, False) for language in ('zh', 'en')}}
    if about['found'] and FOUND_BEFORE.fullmatch(name):
        return dict.fromkeys(NONE, about['found'])
    # What is taken counts without the number of further changes.
    cores = {re.sub(r' \+\d+$', '', text) for text in taken}
    if start and start['content'] and content_ and known[key]['start'] != key:
        # A search keeps the name of the first original; one that began from a found tactic says which.
        start_name = about['start_name'] or start['name']
        if _plain(start_name) and _plain(start_name) not in _plain(name):
            front = {'zh': f'源自 {shorten(start_name, ORIGINAL)}：', 'en': f'from {shorten(start_name, ORIGINAL)}: '}
            whole = {'zh': f'源自 {start_name}：', 'en': f'from {start_name}: '}
        label = told(start['content'], front, whole)
        if label:
            return label
    if first is None:
        return dict(NONE)
    other = known[first]['content']
    if other and content_ and not changes(other, content_):
        return dict(NONE)  # the same tactic but for what earlier versions left out
    label = told(other, {'zh': '', 'en': ''}, {'zh': '', 'en': ''}) if other and content_ else None
    if label:
        return label
    for clock in (False, True):
        text = _date(since, clock)
        if text['en'] not in taken:
            return {**text, **{f'{language}_full': text[language] for language in ('zh', 'en')}}
    number = next(number for number in itertools.count(2) if f'{text["en"]} ({number})' not in taken)
    return {f'{language}{ending}': f'{text[language]} ({number})' for language in ('zh', 'en') for ending in ('', '_full')}


def of(label, name):
    """The label of a tactic under one of its names, or None."""
    return None if not label else label if label['name'] == name else (label.get('also') or {}).get(name)


def text(label, language='en', full=False, name=None):
    """Name and addition as one text, for exports."""
    shown = of(label, name) if name is not None else label
    name = label['name'] if name is None else name
    added = shown and shown[('zh' if language.startswith('zh') else 'en') + ('_full' if full else '')]
    return f'{name} · {added}' if name and added else name or added or ''


# The tactics of the data folder ------------------------------------------------------

_lock = threading.Lock()  # held briefly, for _books and _reader
_reading = threading.Lock()  # held while experiments are read
_reader = None
_books = {}  # data folder: what FILE holds
_marked = {}  # the app's fingerprint by mark()


def identify(app, tactic):
    """The fingerprint under which the record of a tactic (desktop_combined_results) knows this one."""
    import desktop_combined_results as combined
    import fm27_tactic_pool
    key = mark(content(tactic))
    if key not in _marked:
        scenario = {**app.DEFAULT, 'teams': [dict(app.DEFAULT['teams'][0]), app.DEFAULT['teams'][1]]}
        entry = {'name': 'x', 'weight': 1, 'tactic': {part: tactic[part] for part in ('mentality', 'instructions', 'phases')}}
        entry['tactic'].update(tactic_name='', native_extra_team_bits=str(tactic.get('native_extra_team_bits') or '0'))
        fm27_tactic_pool.apply(scenario['teams'][0], entry)
        _marked[key] = combined._rows(row for row in combined._records(app, scenario) if row[1] == 0 and row[0] in combined.TACTIC_KINDS)
    return _marked[key]


def _opposition(app, team, side):
    """A digest of opposition instructions, or '' for the standard ones."""
    own, standard = team.get('opposition'), app.DEFAULT['teams'][side]['opposition']
    if not own or own['positions'] == standard['positions'] and all(row in standard['players'] for row in own['players']):
        return ''
    return mark(own)


def _from_scenario(app, scenario, side):
    """The fingerprint of a tactic that is more than what a saved one holds, or None."""
    import desktop_combined_results as combined
    if not combined._generated(scenario.get('native_generation'), side) and not _opposition(app, scenario['teams'][side], side):
        return None
    return combined.fingerprint(app, scenario, [])[side]['tactic']


def played(app, job):
    """The whole tactics of an experiment: [(group, name, tactic, fingerprint or None, group of its start or None)].

    Groups: A and B, or the label of a single run; the number of a compared tactic; start and found of a search;
    start of a lab; o and the number of an opponent.
    """
    import desktop_match_files as match_files
    directory, settings = job['_dir'], job.get('tactical_screen') or {}
    documents, found = {}, []

    def document(name):
        if name not in documents:
            try:
                documents[name] = json.loads(match_files.read(directory, name))
            except (OSError, ValueError):
                documents[name] = None
        return documents[name]

    def add(group, scenario, side, name=None, start=None):
        if scenario:
            team = {**scenario['teams'][side], 'own_opposition': _opposition(app, scenario['teams'][side], side)}
            found.append((group, name or team.get('tactic_name') or '', team, _from_scenario(app, scenario, side), start))
    if settings.get('contexts'):
        side = settings.get('side', 0)
        try:
            bases = [name for name, _ in json.loads((directory / 'provenance.json').read_text(encoding='utf8'))['sampling_bases']]
        except (OSError, ValueError, KeyError, TypeError):
            bases = []
        first = document(bases[0]) if bases else None
        if 'compare' in settings:
            found += [(str(number), entry['name'], entry['tactic'], None, None) for number, entry in enumerate(settings['tactics'])]
        else:
            add('start', first, side)
        result = _result(job)
        if first and 'best' in settings and result.get('options'):
            from desktop_best_mode import found_scenario
            add('found', found_scenario(app, settings, first, result['options']), side, job.get('name'), 'start')
        seen = set()
        for where in settings['contexts']:
            entry = where.get('entry', where.get('opponent'))
            if entry not in seen and where['base'] < len(bases):
                seen.add(entry)
                add(f'o{entry if type(entry) is int else len(seen) - 1}', document(bases[where['base']]), 1 - side, where.get('opponent'))
        return found
    schedule = job.get('schedule') or {}
    if job.get('attribute_screen'):
        side = job['attribute_screen'].get('side', 0)
        label = next(iter(job.get('variant_names') or ()), None)
        add('start', document(f'{label}.json') if label else None, side)
        return found
    entries = (job.get('tactic_pool') or {}).get('entries') or []
    snapshots, groups, rivals = job.get('tactic_snapshots') or {}, set(), set()
    for label in schedule or job.get('variant_names') or snapshots:
        row = schedule.get(label) or {}
        group, side = row.get('group', label), row.get('tested_side', (job.get('episode_settings') or {}).get('tested_side', 0))
        if group not in groups:
            scenario = document(f'{label}.json') or document(f'{label}_pool0.json')
            add(group, scenario, side, (snapshots.get(group) or {}).get('name'))
            groups.update([group] if scenario else [])
        for entry in entries or [{'index': '', 'name': row.get('opponent')}]:
            rival = f'o{entry["index"]}' if entries else f'o:{row.get("opponent_key") or ""}'
            if rival not in rivals:
                scenario = document(f'{label}_pool{entry["index"]}.json' if entries else f'{label}.json')
                add(rival, scenario, 1 - side, entry.get('name'))
                rivals.update([rival] if scenario else [])
    return found


def _book(app):
    """What is stored of the tactics of a data folder, read once."""
    path = app.RUNS.parent / 'combined-cache' / FILE
    if str(path) not in _books:
        book = {}
        try:
            book = json.loads(path.read_text(encoding='utf8'))
        except (OSError, ValueError):
            pass
        defaults = mark(app.DEFAULT)
        if book.get('version') != VERSION or book.get('defaults') != defaults:
            book = {'version': VERSION, 'defaults': defaults, 'jobs': {}, 'contents': {}, 'labels': {}}
        _books[str(path)] = book
    return path, _books[str(path)]


def _result(job):
    """What a search found. The report of a manual lab is a list of its options."""
    report = job.get('tactical_report')
    return report.get('result') or {} if isinstance(report, dict) else {}


def _stage(job):
    """Read again once it changes: a search finds its tactic at the end."""
    result = _result(job)
    return [job.get('name'), result.get('options'), job.get('started_from')]


def _unread(app, book):
    """The experiments that are new since the book was written, and whether any was deleted."""
    with app.LOCK:
        jobs = {job['id']: dict(job) for job in app.JOBS.values() if job.get('_dir')}
    return ([job for job in jobs.values() if (book['jobs'].get(job['id']) or {}).get('stage') != _stage(job)],
            [key for key in book['jobs'] if key not in jobs])


def collect(app):
    """Reads the experiments that are new and returns the stored book: jobs, contents and labels."""
    with _reading:
        with _lock:
            path, book = _book(app)
        jobs, gone = _unread(app, book)
        read, contents = {}, {}
        for job in jobs:
            rows = []
            try:
                for group, name, tactic, key, start in played(app, job):
                    key = key or identify(app, tactic)
                    contents.setdefault(key, content(tactic))
                    rows.append([group, name, key, start])
            except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError):
                pass  # An experiment that cannot be read has no labels; its tactics keep their bare names.
            read[job['id']] = {'stage': _stage(job), 'since': job.get('created') or 0, 'started_from': job.get('started_from') or '', 'tactics': rows}
        if read or gone:
            kept = {key: row for key, row in book['jobs'].items() if key not in gone}
            new = {**book, 'jobs': {**kept, **read}, 'contents': {**contents, **book['contents']}}
            new['labels'] = assign(_items(new), book['labels'])
            with _lock:
                _books[str(path)] = book = new
            from desktop_storage import write_text_atomic
            try:
                path.parent.mkdir(exist_ok=True)
                write_text_atomic(path, [json.dumps(book, ensure_ascii=False, separators=(',', ':'))])
            except OSError:
                pass
        return book


def ready(app):
    """(the book as far as it is read, whether more is being read behind it)."""
    global _reader
    with _lock:
        _, book = _book(app)
        jobs, gone = _unread(app, book)
        if (jobs or gone) and (_reader is None or not _reader.is_alive()):
            _reader = threading.Thread(target=collect, args=(app,), daemon=True)
            _reader.start()
        return book, bool(jobs)


def _items(book):
    found = []
    for job in book['jobs'].values():
        keys = {group: key for group, _, key, _ in job['tactics']}
        for group, name, key, start in job['tactics']:
            if name:
                found.append({'id': key, 'name': name, 'content': book['contents'].get(key), 'since': job['since'],
                              'start': keys.get(start) if start else None, 'start_name': job.get('started_from', '') if start else ''})
    return found


def labels(app):
    """The label of every whole tactic in the data folder, by its fingerprint in the record of tactics."""
    return collect(app)['labels']


def listed(app, rows):
    """The labels of tactics in a list, {row id: label}, beside those of the experiments read so far."""
    book, keys, items = ready(app)[0], {}, []
    for number, row in enumerate(rows):
        try:
            what = content(row['tactic'])
            try:
                key = identify(app, row['tactic'])
            except (KeyError, ValueError, IndexError):
                key = mark(what)  # against the rules of the game, so it was never played
            # A tactic of the list that was never played comes after those that were.
            items.append({'id': key, 'name': row['name'], 'content': what, 'since': time.time() + number})
            keys[str(row['id'])] = key
        except (KeyError, TypeError, ValueError, IndexError, AttributeError):
            continue  # not a tactic at all
    named = assign(_items(book) + items, book['labels'])
    return {str(row['id']): {**of(named[keys[str(row['id'])]], row['name']), 'name': row['name']} for row in rows if str(row.get('id')) in keys}


def request(app, data):
    """POST /api/tactic-names: every label, and which tactic each group of an experiment played.

    ``more`` says that experiments are still being read: the page asks again.
    """
    book, more = ready(app)
    return {'labels': book['labels'], 'more': more,
            'jobs': {job: {group: key for group, _, key, _ in found['tactics']} for job, found in book['jobs'].items()}}
