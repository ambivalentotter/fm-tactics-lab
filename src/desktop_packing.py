"""Packs the match logs of experiments in one background thread, without losing a byte.

Several experiments may be played at once; each has its own list of matches to pack, and the thread serves them in
turn. While an experiment is played, every 64 matches that count in matches.log go into a pack; the rest, with
the engines' records and the inputs made on the way, when it has finished. Experiments of earlier versions
are packed only when the user asks for it.

Order of a step: match_packs.write writes the pack, flushes it, reads it back and gives it its name. Then
match_packs.remove_loose reads it from disk again, compares it with each loose file and deletes only those
that are the same. After a crash between these steps a file is both loose and packed, and the next pass over the
folder finishes the deletion. Whatever goes wrong, the loose files stay.
"""
from collections import deque
import contextlib
import ctypes
import hashlib
import json
import os
import sys
import threading
import time

import desktop_match_files as match_files
import match_packs

GROUP = 64
FINISHED = ('complete', 'cancelled')
RETRY_SECONDS = 60


class LowPriority:
    """Lowers the calling thread's priority around work that does not hold Python's lock.

    A thread that is pushed aside while it holds that lock would stop the match loop, so the rest of the
    work, which is little, is done at normal priority.
    """
    def __init__(self):
        try:
            self.set = ctypes.PyDLL('kernel32').SetThreadPriority  # does not hand Python's lock over
        except (AttributeError, OSError):
            self.set = lambda thread, priority: None
        self.thread = ctypes.c_void_p(-2)  # the calling thread

    def __enter__(self):
        self.set(self.thread, -2)

    def __exit__(self, *error):
        self.set(self.thread, 0)


QUIET = LowPriority()


def loose_groups(directory):
    """The loose files of an experiment that can go into packs, one list for each pack.

    Inputs first: versions 15 and 16 stop harmlessly at a missing input, but save an experiment that has its
    inputs and not its logs as failed.
    """
    packed = match_files.packed_in(directory).files
    groups = match_packs.groups({name: details for name, details in match_packs.loose_files(directory).items()
                                 if name not in packed}, packed)
    return sorted(groups, key=lambda names: match_packs.kind(names[0]) != 'inputs')


def loose_inputs(directory):
    return any(match_packs.kind(name) == 'inputs' for name in os.listdir(directory))


class Playing:
    """A running experiment whose logs are packed."""

    def __init__(self, job):
        self.job = job
        self.waiting = deque(sorted((run['sequence'], run['log'], run.get('log_sha256')) for run in job['runs']))
        self.tidied = False
        self.retry = 0     # not before this time, after a problem


class Packing:
    """The one thread. ``app`` is the server module."""

    def __init__(self, app):
        self.app = app
        self.turn = threading.Condition()  # held only for a moment, never while a pack is made
        self.thread = None
        self.playing = {}      # the running experiments whose logs are packed, by folder
        self.folders = deque()  # finished experiments still to be packed
        self.active = None     # the folder of the step in hand
        self.blocked = set()
        self.report = None
        self.asked = set()     # the folders the report is about

    # Called by the server.

    def begin(self, job):
        """An experiment starts or continues. Those begun by earlier versions are left as they are."""
        with self.turn:
            self.blocked.discard(job['_dir'])
            self.playing.pop(job['_dir'], None)
            try:
                if job.get('_one_file') or not (job.get('pack_logs') or match_packs.packs(job['_dir'])):
                    return
            except OSError as error:
                return self._problem(job['_dir'], error)
            self.playing[job['_dir']] = Playing(job)
            self._wake()

    def add(self, job, run):
        with self.turn:
            playing = self.playing.get(job['_dir'])
            if playing:
                playing.waiting.append((run['sequence'], run['log'], run['log_sha256']))

    def end(self, job, saved=True):
        """The run is over. ``saved`` is false if its last state could not be written: then its files are left alone."""
        with self.turn:
            playing = self.playing.pop(job['_dir'], None)
            if playing and playing.job is job and saved and job['status'] in FINISHED:
                self.asked.discard(job['_dir'])
                self.folders.appendleft(job['_dir'])
                self._wake()

    def release(self, directory):
        """Leave a folder alone, before it is resumed or deleted. Waits for the step in hand, a fraction of a second."""
        with self.turn:
            self.blocked.add(directory)
            while directory in self.folders:
                self.folders.remove(directory)
            while self.active == directory:
                self.turn.wait(.1)

    def finish_later(self, directories):
        """Finished experiments with something left to pack: from an earlier session, or released and not continued."""
        with self.turn:
            self.blocked.difference_update(directories)
            self.folders.extend(directory for directory in directories if directory not in self.folders)
            self._wake()

    def pack_all(self, directories):
        with self.turn:
            if self.report and self.report['active']:
                return
            self.report = {'active': True, 'done': 0, 'total': len(directories), 'files': 0, 'saved': 0, 'problems': []}
            self.blocked.difference_update(directories)
            queued = [directory for directory in directories if directory not in self.folders]
            self.report.update(active=bool(queued), total=len(queued))
            self.folders.extend(queued)
            self.asked = set(queued)
            self._wake()

    def cancel(self):
        with self.turn:
            if self.report and self.report['active']:
                self.folders = deque(directory for directory in self.folders if directory not in self.asked)
                self.report.update(active=False, cancelled=True)

    def status(self):
        with self.turn:
            return json.loads(json.dumps(self.report)) if self.report else None

    def busy(self):
        """Whether files are being packed or deleted, or are about to be."""
        with self.turn:
            return bool(self.playing or self.active or self.folders)

    # The thread.

    def _wake(self):
        if not self.thread or not self.thread.is_alive():
            self.thread = threading.Thread(target=self._run, name='fm27-pack-logs', daemon=True)
            self.thread.start()
        self.turn.notify_all()

    def _run(self):
        while True:
            with self.turn:
                playing = list(self.playing.values())
                folder = self._just_finished() or (None if playing or not self.folders else self.folders[0])
                if not playing and not folder:
                    self.thread = None
                    return
            served = [self._serve(one) for one in playing]  # one pack of each, so that none waits for another
            if folder:
                self._finished(folder)
            elif not any(served):
                with self.turn:
                    if self.playing:
                        self.turn.wait(.5)

    def _just_finished(self):
        """The next finished experiment that the button did not ask for.

        It is not left until the others have been played, which a long queue can put off for days: versions 15 and 16
        save a finished experiment whose logs are packed and whose inputs are not as failed.
        """
        return next((folder for folder in self.folders if folder not in self.asked), None)

    def _serve(self, playing):
        """Pack the next matches of a running experiment. False if there is nothing to do for it now."""
        directory = playing.job['_dir']
        if time.monotonic() < playing.retry:
            return False
        try:
            if not playing.tidied:
                self._tidy(directory, playing=True)
                self._skip_packed(playing)
                playing.tidied = True
            return self._play(playing)
        except Exception as error:
            self._problem(directory, repr(error) if not str(error) else error)
            playing.retry = time.monotonic() + RETRY_SECONDS
            playing.tidied = False
            return False

    @contextlib.contextmanager
    def _step(self, directory, playing=False):
        """True inside if the folder may be changed until the step ends.

        Asked for every step: a finished experiment can have been released, and even continued, since the last.
        """
        with self.turn:
            if playing:
                allowed = directory in self.playing
            else:
                allowed = directory in self.folders and directory not in self.blocked
            if allowed:
                self.active = directory
        try:
            yield allowed
        finally:
            with self.turn:
                if allowed:
                    self.active = None
                self.turn.notify_all()

    def _tidy(self, directory, playing=False):
        """Finish the deletions that a crash or a locked file interrupted.

        While matches are played only logs are deleted: the inputs were put back for the engine.
        """
        with self._step(directory, playing) as allowed:
            if allowed:
                match_packs.clean(directory)
                files = match_files.packed_in(directory).files
                packs = {place.pack for name, place in files.items() if (directory / name).exists()}
                inputs = {place.pack for name, place in files.items() if match_packs.kind(name) == 'inputs'}
                if playing:
                    packs -= {place.pack for name, place in files.items() if match_packs.kind(name) != 'logs'}
        for pack in sorted(packs, key=lambda pack: (pack not in inputs, pack)) if allowed else ():
            with self._step(directory, playing) as allowed:
                if allowed:
                    try:
                        self._drop(directory, pack, 0)
                    except ValueError as error:
                        self._problem(directory, error)

    def _skip_packed(self, playing):
        """Forget the matches of an earlier session that are packed already, so that packs are full."""
        directory = playing.job['_dir']
        with self.turn:
            count = len(playing.waiting)
        packed = match_files.packed_in(directory).files
        with os.scandir(directory) as entries:
            loose = {entry.name for entry in entries} - packed.keys()
        with self.turn:
            rows = list(playing.waiting)
            playing.waiting = deque([row for row in rows[:count] if row[1] in loose] + rows[count:])

    def _play(self, playing):
        """Pack the next 64 matches that are recorded. False if there are not enough yet."""
        job, waiting = playing.job, playing.waiting
        counted = job.get('_log', {}).get('records', 0)
        if len(waiting) < GROUP or waiting[GROUP - 1][0] > counted:
            return False
        rows = [waiting[i] for i in range(GROUP)]
        directory = job['_dir']
        with self._step(directory, playing=True) as allowed:
            if allowed:
                packed = match_files.packed_in(directory).files
                names = [name for _, log, _ in rows for name in (log, log + '.worker_done')
                         if name not in packed and (directory / name).is_file()]
                self._pack(directory, names, {log: digest for _, log, digest in rows if digest})
        with self.turn:
            for _ in rows:
                waiting.popleft()
        return True

    def _finished(self, directory):
        """Pack what is left of a finished experiment."""
        app = self.app
        done = False
        try:
            groups = runs = None
            while True:
                with app.LOCK:
                    job = next((job for job in app.JOBS.values() if job.get('_dir') == directory), None)
                    fit = app.packing_allowed(job) if job else True
                    # Those of a stopped queue do not count: they may wait for days.
                    playing = app.SEASON_MANAGER.is_busy() or bool(app.POOL.clashing())
                with self.turn:
                    if directory not in self.folders:
                        return
                    if self.report:
                        self.report['waiting'] = playing
                    if playing and directory in self.asked:
                        # Its files can wait for the matches.
                        if self.playing or self._just_finished():
                            return
                        self.turn.wait(.5)
                        continue
                if not fit or not directory.is_dir():
                    done = True
                    return
                if groups is None:
                    self._tidy(directory)
                    groups = deque(loose_groups(directory))
                    if groups:
                        runs = app.runs_to_pack(directory, job)
                        if runs is None:
                            done = True
                            return
                        expected = {run['log']: run['log_sha256'] for run in runs if run.get('log_sha256')}
                    continue
                if not groups:
                    done = True
                    return
                names = groups.popleft()
                if match_packs.kind(names[0]) != 'inputs' and loose_inputs(directory):
                    done = True  # one could not be packed, as _problem said: see loose_groups
                    return
                with self._step(directory) as allowed:
                    if not allowed:
                        done = True
                        return
                    self._pack(directory, names, expected)
        except Exception as error:
            # Whatever it was, the loose files are there, and the other experiments get their turn.
            self._problem(directory, repr(error) if not str(error) else error)
            done = True
        finally:
            with self.turn:
                if done and directory in self.folders:
                    self.folders.remove(directory)
                if self.report and self.report['active']:
                    left = sum(folder in self.asked for folder in self.folders)
                    self.report['done'] = self.report['total'] - left
                    self.report['active'] = left > 0

    def _pack(self, directory, names, expected):
        """One pack. A log that is not as it was recorded is left out and stays as it is."""
        fit = []
        for name in names:
            if name not in expected or hashlib.sha256((directory / name).read_bytes()).hexdigest() == expected[name]:
                fit.append(name)
            else:
                self._problem(directory, f'{name}: changed since it was recorded')
        if fit:
            pack = match_packs.write(directory, fit, expected, QUIET)
            self._drop(directory, pack, pack.stat().st_size)

    def _drop(self, directory, pack, cost):
        removed, kept = match_packs.remove_loose(directory, pack, QUIET)
        for name, reason in kept:
            self._problem(directory, f'{name}: {reason}')
        sizes = {entry.name: entry.length for entry in match_packs.header(pack).entries}
        with self.turn:
            if self.report and self.report['active'] and directory in self.asked:
                self.report['files'] += len(removed)
                self.report['saved'] += sum(sizes[name] for name in removed) - cost

    def _problem(self, directory, error):
        """Say it in the service's log, and beside the button if that started it. The loose files stay."""
        print(f'Match logs kept as loose files in {directory.name}: {error}', file=sys.stderr, flush=True)
        with self.turn:
            if self.report and self.report['active'] and directory in self.asked and len(self.report['problems']) < 20:
                self.report['problems'].append(f'{directory.name}: {error}')
