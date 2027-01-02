"""The names the program gives to experiments and to the tactics that Find best tactic finds.

    Optimizer-Turtle Harmonia v15.6-07            a search; the tactic it finds has the same name
    Optimizer final round-Turtle Harmonia v15.6 and 2 more #01
    Press v Wall #03, Press and 5 more #02, Position Lab-Press-01, Match-Press v Wall #01, Season-City · Press-01

What stands for a tactic stands for exactly one. It is the tactic's name, shortened only if it is long, by whole words, and
only as far as no other known name fits the rest. Where two different tactics share a name, the later one says what it has
different. What a tactic is called here is kept in FILE and never changes. The form is the same in every language.
A name the user typed is never changed.
"""
import json
import re

import desktop_match_files as match_files
import desktop_tactic_words as words
from desktop_storage import write_text_atomic

FILE = 'tactic-short-names.json'  # beside the list of tactics
BESIDE = 'name.json'  # in the folder of an experiment of an earlier version, whose one file holds its matches too
BESIDE_KEYS = ('name', 'old_name', 'auto_name_base', 'auto_name_number', 'auto_name_form', 'started_from')
ROOM, WIDE, WHOLE = 40, 56, 97  # letters of a tactic's name; where it says what differs; of an experiment's without its number
FORM = 2  # marks an automatic name of this form
UNNAMED = 'Manual tactic'
SIDES = {'主队': 'Home', '客队': 'Away'}
OPTIMIZER = re.compile(r'Optimizer-(.+)-(\d{2,})')
FOUND_BEFORE = re.compile(r'(Find best tactic|寻找最佳战术)( · .+)? #\d{2,}|.+ · (新版|new)')
KINDS = {'role': 'Role Lab', 'position': 'Position Lab', 'player': 'Player Lab', 'team': 'Team Lab', 'attribute': 'Attribute Lab',
         'match': 'Match', 'save': 'Match', 'season': 'Season', 'episode': 'Set Piece', 'final': 'Optimizer final round'}
DAMAGED = (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError)


# One name for one tactic -------------------------------------------------------

def clean(name):
    """A name without what a file name cannot hold."""
    name = re.sub(r'\s*[\\/]\s*', ' & ', str(name or '')) if re.search(r'\s[\\/]\s', str(name or '')) else str(name or '')
    return ' '.join(''.join(' ' if letter in '\\/:*?"<>|' or ord(letter) < 32 else letter for letter in name).split()).strip(' .')


def _could_be(kept, name):
    """Whether these words, in their order, are all in a name."""
    rest = iter(re.findall(r'\([^()]*\)\S*|\S+', name.casefold()))
    return all(word.casefold() in rest for word in kept)


def shorten(name, room, others=()):
    """The name within ``room`` letters, without ordinary words from its middle, so that it fits none of the others.

    Words and brackets stay whole. Up to WIDE letters stay if more words are needed to tell the name apart; beyond that it
    gets a number for it.
    """
    if len(name) <= room:
        return name
    parts, others = re.findall(r'\([^()]*\)\S*|\S+', name), [other for other in others if other.casefold() != name.casefold()]
    kept = dict(enumerate(parts))

    def text():
        shown, last = '', -1
        for at, word in kept.items():
            shown += ('' if not shown else '… ' if at > last + 1 else ' ') + word
            last = at
        return shown + ('…' if last < len(parts) - 1 else '')

    def worth(at):
        # Version numbers, brackets and markers such as P100 or ATT go last, the first word never.
        word = parts[at]
        return bool(re.search(r'\d|\(', word)), word.isupper() and len(word) <= 4, -len(word)
    for at in sorted(range(1, len(parts)), key=worth):
        word = kept.pop(at)
        if any(_could_be(kept.values(), other) for other in others):
            kept = dict(sorted([*kept.items(), (at, word)]))
        elif len(text()) <= room:
            break
    shown, taken, number = text(), {other.casefold() for other in others}, 2
    if len(shown) > max(room, WIDE):
        end = next((word for word in reversed(parts[1:]) if re.search(r'\d', word) and len(word) <= 12), '')
        shown, room = parts[0], max(room, WIDE) - 5 - len(end)
        if len(shown) > room:
            shown = shown[:room]  # a single word longer than any name can be
        for word in parts[1:]:
            if word == end or len(shown) + 1 + len(word) > room:
                break
            shown += ' ' + word
        shown += '…' + (' ' + end if end else '')
    first = shown
    while shown.casefold() in taken:
        shown, number = f'{first} ({number})', number + 1
    return shown


_books = {}
_listed = [None, []]


def _file(app):
    return app.RUNS.parent / FILE


def _book(app):
    """What FILE holds: tactics {digest and name: {as, content}}, found {digest: {as, content}}, and what was renamed already."""
    path = _file(app)
    if str(path) not in _books:
        try:
            book = json.loads(path.read_text(encoding='utf8'))
            [row['as'] for part in ('tactics', 'found') for row in book[part].values()]
        except DAMAGED:
            book = {'version': 1, 'tactics': {}, 'found': {}}
        _books[str(path)] = book
    return _books[str(path)]


def _keep(app):
    try:
        write_text_atomic(_file(app), [json.dumps(_book(app), ensure_ascii=False, separators=(',', ':'))])
    except OSError:
        pass  # kept in memory, and written with the next one


def listed(app):
    """The tactics in the list: [(name, tactic)]. Read again only when the file has changed."""
    try:
        stat = app.TACTIC_LIST.stat()
        stamp = str(app.TACTIC_LIST), stat.st_mtime_ns, stat.st_size
        if _listed[0] != stamp:
            _listed[:] = stamp, [(row['name'], row['tactic']) for row in json.loads(app.TACTIC_LIST.read_text(encoding='utf8'))['rows']]
        return _listed[1]
    except DAMAGED:
        return []


def _without_duties(what):
    """A content without duties: a role has one only, and tactics of earlier versions may lack it."""
    return {**what, 'cells': [[[*cell[:2], '', *cell[3:]] for cell in cells] for cells in what['cells']]}


def _mark(what):
    return words.mark(_without_duties(what))


def tactic_name(app, name, what=None, rows=None):
    """What a tactic is called in the names of experiments; ``what`` is its content, if known. Needs LOCK."""
    book, name, rows = _book(app), clean(name) or UNNAMED, listed(app) if rows is None else rows
    what = _without_duties(what) if what else None
    mark = words.mark(what) if what else ''
    if mark in book['found'] and FOUND_BEFORE.fullmatch(name):
        return book['found'][mark]['as']
    key = f'{mark} {name}'
    if key in book['tactics']:
        return book['tactics'][key]['as']
    same = [row for known, row in book['tactics'].items() if known.split(' ', 1)[1].casefold() == name.casefold()]
    if not mark and same:
        return same[0]['as']
    for other, tactic in rows if what else ():
        # Of several in the list with one name, only the first is called by the name alone.
        if clean(other).casefold() == name.casefold():
            try:
                first = _without_duties(words.content(tactic))
            except DAMAGED:
                continue
            if not same and words.mark(first) != mark:
                same = [{'as': tactic_name(app, other, first, rows), 'content': first}]
            break
    taken = {row['as'].casefold() for row in book['tactics'].values()}
    others = {clean(other) for other, _ in rows} | {known.split(' ', 1)[1] for known in book['tactics']} | {row['as'] for row in book['tactics'].values()}
    given = shorten(name, ROOM + 14 if OPTIMIZER.fullmatch(name) else ROOM, others)
    if same or given.casefold() in taken:
        given = _told_apart(given, what, next((row['content'] for row in same if row.get('content')), None), taken)
    book['tactics'][key] = {'as': given, 'content': what}
    _keep(app)
    return given


def _plain(change):
    text = clean(words.describe(change, 'en', True))
    return text.removesuffix(' mentality').lower() if text.endswith(' mentality') else text


def _told_apart(name, what, first, taken):
    """A name with what this tactic has different from the first of that name."""
    found = words.changes(first, what) if first and what else []
    texts = [_plain(change) for change in found if change['kind'] != 'order']
    for text in (*texts, *(f'{a}, {b}' for number, a in enumerate(texts) for b in texts[number + 1:])):
        brief = shorten(name, WIDE - len(text) - 3) if WIDE - len(text) - 3 >= 12 else name
        if len(f'{brief} ({text})') <= WIDE and f'{brief} ({text})'.casefold() not in taken:
            return f'{brief} ({text})'
    number = 2
    while f'{shorten(name, ROOM)} (version {number})'.casefold() in taken:
        number += 1
    return f'{shorten(name, ROOM)} (version {number})'


def original(app, name, what=None):
    """The original of a search: what it finds from a tactic that was itself found keeps the name of the first one."""
    given = tactic_name(app, name, what)
    found = OPTIMIZER.match(given)
    return found[1] + given[found.end():] if found else given


# Experiments --------------------------------------------------------------------

def base(app, kind, tested, rival=None, club=None, setups=False):
    """A name up to its number. ``tested`` is [(name, content or None)], ``rival`` such a pair or a text. Needs LOCK."""
    def named(pair):
        return pair if isinstance(pair, str) else tactic_name(app, *pair)

    def fitted(before, *pair, after=' #', between=' v '):
        """One name or two within the room that is left; a short one leaves more of it to the other."""
        given = [named(one) for one in pair]
        room = WHOLE - len(before) - len(after) - len(between) * (len(given) - 1)
        half = room // len(given)
        others = [row['as'] for row in _book(app)['tactics'].values()]
        return before + between.join(shorten(name, max(half, room - sum(map(len, given)) + len(name)), others) for name in given) + after
    first = tested[0] if tested else ('', None)
    more = f' and {len(tested) - 1} more #' if len(tested) > 1 else ' #'
    if kind == 'best':
        return f'Optimizer-{original(app, *first)}-'
    if kind == 'final':
        return f'{KINDS[kind]}-{original(app, *first)}{more}'
    if kind == 'compare':
        return fitted('', first, after=more)
    if len(tested) == 2:
        if setups or tested[0][1] and tested[0][1] == tested[1][1]:
            return fitted('', tested[1], after=', two setups #')
        return fitted('', *tested)
    place = f'{shorten(clean(club), 24)} · ' if clean(club) else ''
    return fitted(f'{KINDS[kind]}-{place}', first, *([rival] if rival else []), after=' #' if rival else '-')


def numbered(app, base, jobs):
    """The fields of a name that starts with ``base``, with the next number: above every one that an experiment or a tactic in the list has."""
    form = re.compile(re.escape(base) + r'(\d{2,})', re.I)
    used = [job['auto_name_number'] for job in jobs if type(job.get('auto_name_number')) is int and str(job.get('auto_name_base')).casefold() == base.casefold()]
    names = [str(job.get('name')) for job in jobs] + [str(name) for name, _ in listed(app)]
    used += [int(match[1]) for name in names if (match := form.fullmatch(name))]
    number = max(used, default=0) + 1
    return {'name': f'{base}{number:02d}', 'auto_name_base': base, 'auto_name_number': number, 'auto_name_form': FORM}


def _document(job, name):
    return json.loads(match_files.read(job['_dir'], name))


def about(app, job):
    """What base() needs to know of a stored experiment, and the content that a search found or None."""
    settings, series, found = job.get('tactical_screen') or {}, job.get('series') or {}, None
    attribute, kind = job.get('attribute_screen') or {}, job.get('experiment_type')

    if 'compare' in settings:
        return dict(kind='final' if series.get('last') else 'compare', tested=[(row['name'], words.content(row['tactic'])) for row in settings['tactics']]), None
    if settings or attribute:
        kind = 'attribute' if attribute else 'best' if 'best' in settings else settings.get('kind')
        side = (settings or attribute).get('side', 0)
        try:
            first = _document(job, 'base000.json')
        except DAMAGED:
            first = _document(job, next(iter(job['variant_names'])) + '.json')
        tested = _team(first, side)
        chosen = ((job.get('tactical_report') or {}).get('best') or {}).get('options')
        if kind == 'best' and chosen:
            try:
                from desktop_best_mode import found_scenario
                found = words.content(found_scenario(app, settings, first, chosen)['teams'][side])
            except DAMAGED:
                pass
        return dict(kind=kind, tested=[(series.get('tactic') or tested[0], tested[1])]), found
    if kind == 'season':
        season = job['season']
        return dict(kind=kind, tested=[(name, None) for name in list(season['tactics'].values())[:1]], club=season.get('club')), None
    groups, rivals, schedule, rival = {}, set(), job.get('schedule') or {}, None
    for label in schedule or job.get('variant_names') or ():
        row = schedule.get(label) or {}
        group = row.get('group', label[0])
        side = row.get('tested_side', (job.get('episode_settings') or {}).get('tested_side', 0))
        rivals.add(row.get('opponent_key') or row.get('opponent') or '')
        if group not in groups:
            try:
                scenario = _document(job, f'{label}.json')
                groups[group] = _team(scenario, side)
                other = _team(scenario, 1 - side)
                rival = other if other[0] else _club(scenario, 1 - side)
            except DAMAGED:
                snapshot = (job.get('tactic_snapshots') or {}).get(group) or {}
                groups[group] = (snapshot.get('name') or (job.get('variant_names') or {}).get(label) or '', None)
    if not groups:
        groups = {group: (row.get('name') or '', None) for group, row in (job.get('tactic_snapshots') or {}).items()}
    tested = [groups[group] for group in sorted(groups)][-2:]
    pool = (job.get('tactic_pool') or {}).get('entries') or []
    kind = {'setpiece_episode': 'episode', 'save_opponents': 'save'}.get(kind, 'match')
    return dict(kind=kind, tested=tested, rival=_rival(rival, pool, len(rivals) if kind == 'save' else 1), setups=bool(job.get('setups'))), None


def _club(scenario, side):
    name = scenario['teams'][side].get('name')
    return SIDES.get(name, clean(name))


def _rival(one, pool, teams=1):
    """Whom a run of one tactic plays."""
    if teams > 1:
        return f'{teams} teams'
    if len(pool) > 1:
        return f'{len(pool)} tactics'
    return (pool[0]['name'], words.content(pool[0]['tactic']) if 'tactic' in pool[0] else None) if pool else one


def _team(scenario, side):
    team = scenario['teams'][side]
    return team.get('tactic_name') or '', words.content(team)


def for_screen(app, scenario, settings=None, attribute=None, series=None):
    """The base of a lab, a search or a comparison of several tactics."""
    if settings and 'compare' in settings:
        kind = 'final' if (series or {}).get('last') else 'compare'
        return base(app, kind, [(row['name'], words.content(row['tactic'])) for row in settings['tactics']])
    return base(app, 'attribute' if attribute else settings['kind'], [_team(scenario, (settings or attribute).get('side', 0))])


def start_of(app, scenario, settings):
    """What the tactic is called that a search starts from. Needs LOCK."""
    return tactic_name(app, *_team(scenario, settings['side']))


def for_run(app, scenario, reference=None, setups=None, side=0, pool=None, teams=None, kind='match'):
    """The base of a run of one tactic or of two. ``teams``: how many clubs of a save it plays, or the name of the only one."""
    tested = [_team(item, side) for item in (reference, scenario) if item is not None]
    rival = None
    if teams:
        rival = f'{teams} teams' if type(teams) is int else clean(teams)
    elif len(tested) < 2:
        one = _team(scenario, 1 - side)
        rival = _rival(one if one[0] else _club(scenario, 1 - side), (pool or {}).get('entries') or [])
    return base(app, kind, tested, rival, setups=bool(setups))


# Experiments and tactics named by earlier versions ------------------------------------

def automatic(app, job):
    """Whether an earlier version of the program gave an experiment its name; one that may have been typed stays."""
    name, number = job.get('name'), job.get('auto_name_number')
    if not isinstance(name, str) or job.get('auto_name_form') == FORM:
        return False
    if type(number) is int and isinstance(job.get('auto_name_base'), str):
        return name == f'{job["auto_name_base"]} #{number:02d}'
    if name in app.tactical_analysis.LABELS.values():
        return True
    teams = {str(team) for pair in (job.get('team_names') or {}).values() for team in pair}
    return any(name.startswith(team + ' · ') and re.fullmatch(r'属性实验室|\d+队( · \d+场/队)?|.+ · \d+场', name[len(team) + 3:]) for team in teams)


def read_beside(folder, job):
    """The name of an experiment whose own file is not written for it. It counts as long as that file has the old one."""
    try:
        saved = json.loads((folder / BESIDE).read_text(encoding='utf8'))
        if saved['old_name'] == job.get('name') and isinstance(saved['name'], str):
            job.update({key: saved[key] for key in BESIDE_KEYS if key in saved})
    except DAMAGED:
        pass


def typed(job):
    """The user has named an experiment: what was written beside it no longer counts."""
    if job.get('_one_file'):
        try:
            (job['_dir'] / BESIDE).unlink(missing_ok=True)
        except OSError:
            pass  # it has the earlier name and no longer counts


def _save(app, job):
    if job.get('_one_file'):
        # Its one file holds every match, often hundreds of MB, and stays as it is.
        write_text_atomic(job['_dir'] / BESIDE, [json.dumps({key: job[key] for key in BESIDE_KEYS if key in job}, ensure_ascii=False)])
    else:
        app.write_job(job)  # persist() would let one without a finished match go


def rename_all(app):
    """Once, after an update: gives every automatic name of an earlier version the present form. No figure and no match changes.

    Each experiment is saved by itself, so a stop leaves old and new names, and the next start goes on.
    One that is playing just then is left for the next start.
    """
    with app.LOCK:
        book, jobs = _book(app), sorted(app.JOBS.values(), key=lambda job: job.get('created') or 0)
        jobs = [job for job in jobs if automatic(app, job) or not book.get('read')]
    known = []
    for job in jobs:
        try:
            known.append((job, *about(app, job)))
        except DAMAGED:
            pass  # its files cannot be read: it keeps its name
    waiting = {job['id'] for job, _, _ in known}
    for job, settings, found in known:
        with app.LOCK:
            waiting.discard(job['id'])
            if app.JOBS.get(job['id']) is not job:
                continue
            if automatic(app, job) and job['status'] != 'running' and '_runner' not in job:
                before = {key: job[key] for key in BESIDE_KEYS if key in job}
                # The numbers of those that are still to be renamed are free again.
                others = [other for other in app.JOBS.values() if other is not job and not (other['id'] in waiting and automatic(app, other))]
                job.update(numbered(app, base(app, **settings), [*others, *app.desktop_unkept.named(app)]), old_name=job['name'])
                if settings['kind'] == 'best':
                    job['started_from'] = tactic_name(app, *settings['tested'][0])
                try:
                    _save(app, job)
                except OSError:
                    for key in BESIDE_KEYS:
                        job.pop(key, None)
                    job.update(before)
                    continue
            if found and OPTIMIZER.fullmatch(job['name']):
                book['found'].setdefault(_mark(found), {'as': job['name'], 'content': _without_duties(found)})
                _keep(app)
    with app.LOCK:
        if not book.get('read'):
            book['read'] = True
            _keep(app)


def rename_listed(app, rows, save):
    """Once: the tactics in the list that a search found and that still have the name it gave them. ``save`` writes the rows.

    A tactic counts as found only if it plays what the search found.
    """
    with app.LOCK:
        book = _book(app)
        if not book.get('read') or book.get('listed'):
            return
        names, changed = [row.get('name') for row in rows], False
        for row in rows:
            try:
                name = (book['found'].get(_mark(words.content(row['tactic']))) or {}).get('as')
                if name and name not in names and FOUND_BEFORE.fullmatch(row['name']):
                    names.append(name)
                    row['name'] = row['tactic']['tactic_name'] = name
                    changed = True
            except DAMAGED:
                continue
        if changed:
            try:
                save(rows)
            except OSError:
                return  # tried again the next time
        book['listed'] = True
        _keep(app)
