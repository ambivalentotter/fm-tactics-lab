"""Experiments that ended without one finished match are not kept: no entry in the history, no folder.

One that waits, plays, is being prepared or is paused has not ended. How each one ended stays in memory for the
page, because nothing else is left to tell it.

A folder goes only if it is the experiment's own and holds no finished match, which is looked up on disk and not
taken from memory. Its last state is saved first, marked 'unkept'. What another program holds on to is tried again
for a while, and then at the next start. Experiments of earlier versions that ended like this stay on disk as they
are and are only left out of the list.
"""
from collections import OrderedDict
import json
import shutil
import threading
import time

import desktop_match_log
from desktop_storage import write_text_atomic

ENDED = ('cancelled', 'error', 'interrupted')
TOLD = ('id', 'name', 'status', 'error', 'stage', 'completed', 'total', 'created', 'finished', 'experiment_type', 'series')
NAMES = 'names.json'    # beside the experiments: the highest number each name has had, {name: number}
MOST = 50
SINCE = 19              # the first version that keeps none
WAITS = (.1, .3, .6, 1, 2, 5, 10, 30)   # seconds between attempts to delete a folder

RECORDS = OrderedDict()     # id: how it ended
HIDDEN = {}                 # {name: number} of those that only stay on disk, or could not be written


def empty(job):
    """Whether an experiment has ended without one finished match."""
    return (job['status'] in ENDED and not job.get('completed') and not job.get('runs') and not job.get('_page_runs')
            and not job.get('_log', {}).get('records') and '_runner' not in job)


def ours(app, job):
    """Whether the folder is the one made for this experiment, and nothing in it says that a match was finished."""
    directory, root = job['_dir'], app.RUNS.resolve()
    try:
        if (directory.parent.resolve() != root or directory.resolve().parent != root or directory.is_symlink()
                or directory.is_junction() or directory.name.rsplit('_', 1)[-1] != job['id']):
            return False
        log = directory/desktop_match_log.LOG
        if log.exists() and log.stat().st_size:
            return False
        for name in (desktop_match_log.EXPERIMENT, desktop_match_log.PENDING, 'summary.json', 'summary.pending.json'):
            if (directory/name).exists():
                saved = json.loads((directory/name).read_text(encoding='utf8'))
                if (saved['id'] != job['id'] or saved.get('completed') or saved.get('runs')
                        or saved.get('match_log', {}).get('records')):
                    return False
        return True
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


def gone(job):
    return RECORDS.get(job['id'], {}).get('_job') is job


def drop(app, job):
    """Forget an ended experiment that persist() has just saved. Needs LOCK. False if it has to stay."""
    if app.JOBS.get(job['id']) is not job or not ours(app, job):
        return False
    remember(app, job)
    del app.JOBS[job['id']]
    failures = job.get('failures') or [{}]
    told = {key: job[key] for key in TOLD if key in job}
    if cause := (failures[0].get('errors') or [None])[0]:
        told['error'] = str(cause)  # its files are not kept, so the page names the cause itself
    RECORDS[job['id']] = {**told, 'unkept': True, '_job': job}
    while len(RECORDS) > MOST:
        RECORDS.popitem(last=False)
    if job.get('series'):
        app.desktop_series.hand_on(app, job)
    threading.Thread(target=_remove, args=(app, job), name='fm27-unkept', daemon=True).start()
    return True


def _remove(app, job):
    directory = job['_dir']
    with app.LOCK:
        pass    # what ended it still holds this, and may have given the folder to the packing
    app.PACKING.release(directory)
    for wait in (*WAITS, None):
        try:
            # The saved state goes last: as long as anything is left, the next start knows what it is.
            for path in directory.iterdir():
                if path.name not in desktop_match_log.FILES:
                    shutil.rmtree(path) if path.is_dir() and not path.is_junction() else path.unlink()
            shutil.rmtree(directory)
        except FileNotFoundError:
            pass
        except OSError:
            if wait is None:
                return
            time.sleep(wait)
            continue
        break
    import desktop_combined_results
    desktop_combined_results.forget(app, job['id'])


def listed(app, job, interrupted):
    """For an experiment read at the start of the app: whether it belongs in the list. Needs LOCK.

    ``interrupted``: it had not ended when the app was closed.
    """
    if not empty(job):
        return True
    if job.get('unkept') or interrupted and job.get('fork_version', 0) >= SINCE:
        app.JOBS[job['id']] = job
        app.persist(job)
        if not interrupted:
            RECORDS.pop(job['id'], None)    # told when it ended
        return True
    remember(app, job, False)
    return False


# Numbers in names -------------------------------------------------------------

def _names(app):
    try:
        found = json.loads((app.RUNS/NAMES).read_text(encoding='utf8'))
        return {name: number for name, number in found.items() if type(number) is int}
    except (OSError, ValueError, AttributeError):
        return {}


def remember(app, job, save=True):
    """The number in its name is not given again."""
    name, number = job.get('auto_name_base'), job.get('auto_name_number')
    if not isinstance(name, str) or type(number) is not int:
        return
    known = _names(app)
    if known.get(name, 0) >= number:
        return
    try:
        if save:
            return write_text_atomic(app.RUNS/NAMES, [json.dumps({**known, name: number}, ensure_ascii=False)])
    except OSError:
        pass
    HIDDEN[name] = max(number, HIDDEN.get(name, 0))


def named(app):
    """These numbers in the form desktop_experiment_names.numbered() reads from experiments."""
    known = _names(app)
    for name, number in HIDDEN.items():
        known[name] = max(number, known.get(name, 0))
    return [{'name': f'{name}{number:02d}', 'auto_name_base': name, 'auto_name_number': number} for name, number in known.items()]


# For the page -----------------------------------------------------------------

def told(key):
    """How an experiment ended that is not kept, or None."""
    record = RECORDS.get(key)
    return record and {name: value for name, value in record.items() if not name.startswith('_')}


def ended():
    return [told(key) for key in RECORDS]
