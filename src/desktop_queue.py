"""The queue of experiments, and the workers that the ones playing at the same time share.

An experiment never learns how many others play: its seeds, match inputs, plan and decisions
are its own, and only the number of its engines changes.
"""
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import desktop_unkept


class Member:
    """One experiment's part of the workers. A slot is held from before an engine starts until it has closed."""
    def __init__(self, share, limit):
        self.share, self.limit = share, limit
        self.used = self.leaving = 0
        self.demand = lambda: self.limit
        self.resize = lambda workers: None

    def target(self):
        with self.share.lock:
            return self.share.targets()[self]

    def take(self):
        """A slot for one more engine, if there is one for this experiment now."""
        share = self.share
        with share.lock:
            if (self not in share.members or sum(member.used for member in share.members) >= share.total()
                    or self.used - self.leaving >= share.targets()[self]):
                return False
            self.used += 1
            return True

    def give(self, leaving=False):
        with self.share.lock:
            self.used -= 1
            self.leaving -= leaving

    def excess(self):
        """Whether an engine of this experiment should close: another one is owed its slot, or there are fewer workers now."""
        if len(self.share.members) < 2 and self.used <= self.limit:
            return False
        with self.share.lock:
            return self._excess()

    def _excess(self):
        if self not in self.share.members:
            return False
        targets = self.share.targets()
        return (self.used - self.leaving > targets[self]
                and (sum(member.used - member.leaving for member in self.share.members) > self.share.total()
                     or any(member.used < target for member, target in targets.items() if member is not self)))

    def claim(self):
        """True for the engine that is to close. The next one that asks sees one fewer to go."""
        with self.share.lock:
            if not self._excess():
                return False
            self.leaving += 1
            return True

    def leave(self):
        with self.share.lock:
            if self in self.share.members:
                self.share.members.remove(self)
                self.share.changes += 1


class WorkerShare:
    """Divides one number of workers evenly among the experiments that play.

    The number is the largest one set for any of them, and no experiment gets more than its own.
    What one cannot use goes to the others.
    """
    patience = 10.  # seconds an engine without a match keeps its slot: the next round often follows soon

    def __init__(self):
        self.lock = threading.Lock()
        self.members = []
        self.several = False  # whether more than one may play: then engines hold fewer matches in advance
        self.changes = 0
        self.changing = False  # from a new number of workers until as many engines play
        self._starts = None

    def join(self, limit):
        member = Member(self, limit)
        with self.lock:
            self.members.append(member)
            self.changes += 1
        return member

    def starts(self, most):
        """The one limit on engines that start at the same moment."""
        with self.lock:
            if self._starts is None:
                self._starts = threading.BoundedSemaphore(most)
            return self._starts

    def resize(self, workers):
        """Another number of workers for everything that plays. Engines too many close, missing ones start."""
        with self.lock:
            members = list(self.members)
            for member in members:
                member.limit = workers
            self.changes += 1
            self.changing = bool(members)
        for member in members:
            member.resize(workers)

    def settling(self, matches):
        """Whether engines still start or close after a new number of workers, with this many matches being played."""
        with self.lock:
            targets = self.targets()
            if all(member.used == target for member, target in targets.items()) and matches >= sum(targets.values()):
                self.changing = False
            return self.changing

    def total(self):
        return max((member.limit for member in self.members), default=0)

    def targets(self):
        """Slots for each experiment: one at a time to the one with the fewest. Under the lock."""
        wanted = {member: max(0, min(member.limit, member.demand())) for member in self.members}
        given = dict.fromkeys(self.members, 0)
        for _ in range(self.total()):
            short = [member for member in self.members if given[member] < wanted[member]]
            if not short:
                break
            given[min(short, key=given.get)] += 1
        return given


class Pace:
    """(seconds, matches) from which speed and time left follow.

    They start again when the workers are divided anew: another experiment starts or ends, or their number changes.
    Until a few matches are finished at the new speed, the last figures stand.
    """
    enough = 10

    def __init__(self, share):
        self.share = share
        self.changes = share.changes if share else 0
        self.since = (0, 0)
        self.last = None

    def __call__(self, seconds, matches):
        if self.share and self.share.changes != self.changes:
            self.changes = self.share.changes
            self.since = (seconds, matches) if matches else (0, 0)
        part = seconds - self.since[0], matches - self.since[1]
        if self.since == (0, 0) or part[1] >= self.enough:
            self.last = part
        return self.last or part


def own_workers(job, workers):
    """The number of workers to continue an experiment with: the one it was given while it played, else this one."""
    return job['workers'] if job.get('workers_changed') else workers


WAITING = '在队列中等待'
MOST_AT_ONCE = 32


class Entry:
    def __init__(self, job, direct=False):
        self.job = job
        self.call = None      # what plays it; None while it is prepared or waits: then it is read from its folder
        self.direct = direct  # started by the user while nothing played: a stopped queue does not hold it


def alone(job):
    """Whether an experiment never plays beside another: a season reads the save for every round."""
    return bool(job.get('season'))


class ExperimentQueue:
    """Plays experiments in order, one or several at once, each in a thread of its own.

    ``submit`` takes what plays an experiment. One that has to wait is read back from its folder when its
    turn comes, as after a restart: a later edit on the page changes nothing in it, and its tactics, the
    engine and its files are checked again at that moment.
    Everything here is guarded by the app's LOCK.
    """
    FILE = 'queue.json'

    def __init__(self, app):
        self.app = app
        self.share = WorkerShare()
        self.preparation = ThreadPoolExecutor(max_workers=1, thread_name_prefix='fm27-prepare')
        self.closing = False
        self.playing = {}
        self.timer = None
        self.reset()

    def reset(self):
        self.waiting = []
        self.paused = []    # ids, the one paused last at the end
        self.held = False   # a stopped queue: nothing starts by itself
        self.blocked = False  # the game is being started: nothing starts at all
        self.at_once = 1
        self.share.several = False
        self.written = None

    # Adding --------------------------------------------------------------------

    def entry(self, job):
        return next((entry for entry in self.waiting if entry.job is job), None)

    def busy(self):
        return any(job['status'] in ('queued', 'running') for job in self.playing.values())

    def submit(self, function, *args):
        """Play ``function(*args)`` when it is the turn of the experiment among ``args``.

        For an experiment marked as preparing the function prepares it, at once and apart from the
        matches, and then submits what plays it. It keeps the place it was given first.
        """
        app = self.app
        job = next(value for value in args if isinstance(value, dict) and 'id' in value)
        with app.LOCK:
            entry = self.entry(job)
            if entry is None:
                entry = Entry(job, not self.busy() and not any(other.direct for other in self.waiting))
                self.waiting.append(entry)
                if job.get('preparing'):
                    self.preparation.submit(self._prepare, function, job, *args)
                    return self._save()
            job.pop('_picked', None)
            if job.get('_cancel'):
                self.take_out(job)
                job.update(status='cancelled', preparing=False, stage=None, finished=time.time())
                app.as_before_more(job)
                app.persist(job)
                return
            entry.call = (function, *args)
            self.advance()
            if entry in self.waiting:
                job['stage'], entry.call = WAITING, None
                for key in ('_pool_variants', '_pool_draws', '_planned'):
                    job.pop(key, None)
            self._save()

    def _prepare(self, function, job, *args):
        try:
            # A save is read by one reader at a time.
            with self.app.IMPORT_LOCK:
                function(*args)
        except Exception as error:
            self._failed(job, error)
        finally:
            with self.app.LOCK:
                entry = self.entry(job)
                if entry and job['status'] != 'queued':
                    self.waiting.remove(entry)
                    self._save()
                self.advance()

    def _failed(self, job, error):
        with self.app.LOCK:
            if job['status'] in ('queued', 'running'):
                job.update(status='error', error=str(error), preparing=False, stage=None, finished=time.time())
                self.app.persist(job)

    # Playing -------------------------------------------------------------------

    def _next(self):
        if self.closing or self.blocked:
            return None
        ready = [entry for entry in self.waiting if not entry.job.get('preparing') and (entry.direct or not self.held)]
        if not ready:
            return None
        if self.app.SAVE_LIBRARY.real_active:
            # Generating tactics takes every worker. Nothing tells when it ends, so look again.
            if not (self.timer and self.timer.is_alive()):
                self.timer = threading.Timer(1, self.advance)
                self.timer.daemon = True
                self.timer.start()
            return None
        entry, playing = ready[0], self.playing.values()
        if playing:
            workers = max(job.get('workers', 1) for job in [entry.job, *playing])
            # Just paused and resumed, its last turn may still be ending.
            if (len(playing) >= min(self.at_once, workers) or entry.job['id'] in self.playing
                    or alone(entry.job) or any(map(alone, playing))):
                return None
        return entry

    def advance(self):
        """Start whatever can start now."""
        with self.app.LOCK:
            started = False
            while entry := self._next():
                self.waiting.remove(entry)
                job = entry.job
                job['_picked'] = started = True
                if job.get('stage') == WAITING:
                    job['stage'] = None
                self.playing[job['id']] = job
                threading.Thread(target=self._play, args=(entry,), name='fm27-experiment').start()
            if not self.waiting:
                self.held = False
            if started:
                self._save()

    def _play(self, entry):
        job = entry.job
        try:
            function, *args = entry.call or self._read_back(job)
            function(*args)
        except Exception as error:
            self.app.resuming(job)
            self._failed(job, error)
        finally:
            with self.app.LOCK:
                if slots := job.pop('_slots', None):
                    slots.leave()
                job.pop('_picked', None)
                self.playing.pop(job['id'], None)
                if job['status'] == 'paused':
                    self.remember_pause(job)
                self._save()
                self.advance()

    def _read_back(self, job):
        app = self.app
        app.desktop_engine.require_available(app.ENGINE_COMPATIBILITY)
        if job.get('completed'):
            app.resuming(job, 0)
        app.load_runs(job)
        inputs, added = app.read_inputs(job, waited=True)
        with app.LOCK:
            job.update(added)
        return (app.resume_checked, job, *inputs)

    def attach(self, job, runner):
        """Give a runner its part of the workers."""
        with self.app.LOCK:
            if self.playing.get(job['id']) is job:
                if '_slots' not in job:
                    job['_slots'] = self.share.join(job['workers'])
                runner.slots = job['_slots']
                runner.slots.demand = getattr(runner, 'wanted', lambda: 0)
                # Older engines are given all their matches before the first one starts, so their number stays.
                runner.slots.resize = getattr(runner, 'resize', None) if getattr(runner, 'feeds', True) else None
                runner.workers = job['workers']  # changed since the runner was made, perhaps
        return runner

    def resizable(self):
        """Whether the number of workers of what plays now can be changed."""
        return self.busy() and all('_slots' not in job or job['_slots'].resize for job in self.playing.values())

    def resize(self, workers):
        """Another number of workers for the experiments that play, at once. They keep it when they are continued later."""
        app = self.app
        with app.LOCK:
            playing = [job for job in self.playing.values() if job['status'] in ('queued', 'running')]
            if not playing:
                raise ValueError('没有正在进行的实验')
            if not self.resizable():
                raise ValueError('此实验进行中不能更改并行数')
            if workers < len(playing):
                raise ValueError(f'同时进行 {len(playing)} 项实验，并行数至少为 {len(playing)}')
            # What was started together goes on together: the searches after this one in a series of several tactics too.
            series = {job['series']['id'] for job in playing if job.get('series')}
            playing += [job for job in app.JOBS.values() if job['status'] in ('queued', 'paused') and job['id'] not in self.playing
                        and (job.get('series') or {}).get('id') in series]
            for job in playing:
                job.update(workers=workers, workers_changed=time.time())
                app.persist(job)
            self.share.resize(workers)
            self.advance()

    def pace(self):
        return Pace(self.share)

    # The list ------------------------------------------------------------------

    def remember_pause(self, job):
        self.paused = [key for key in self.paused if key != job['id']] + [job['id']]

    def take_out(self, job):
        entry = self.entry(job)
        if entry:
            self.waiting.remove(entry)
            self._save()
            self.advance()

    def move(self, job, place):
        """Put a waiting experiment at a place of the queue; 0 is the next one."""
        with self.app.LOCK:
            entry = self.entry(job)
            if entry is None:
                raise ValueError('该实验不在等待中')
            self.waiting.remove(entry)
            self.waiting.insert(max(0, place), entry)
            self._save()
            self.advance()

    def release(self, jobs):
        """The user goes on with these waiting experiments: a stopped queue does not hold them any longer."""
        with self.app.LOCK:
            for entry in self.waiting:
                if entry.job in jobs:
                    entry.direct = True
            self.advance()

    def change(self, at_once=None, held=None):
        with self.app.LOCK:
            if at_once is not None:
                self.at_once = at_once
                self.share.several = at_once > 1
            if held is not None:
                self.held = held
            self.advance()
            self._save()

    def clashing(self):
        """The experiments that play, are being prepared, or will start without being asked."""
        return [job for job in self.app.JOBS.values()
                if job['status'] == 'running' or '_runner' in job or job.get('_picked') or job.get('preparing')
                or job['status'] == 'queued' and not (self.held and self.entry(job) and not self.entry(job).direct)]

    def require_idle(self, action):
        """Refuse what would disturb experiments, and say which ones have to end first."""
        jobs = self.clashing()
        if len(jobs) == 1:
            raise ValueError(f"请等待或取消实验“{jobs[0].get('name') or jobs[0]['id']}”，然后再{action}")
        if jobs:
            raise ValueError(f'请等待或取消进行中和等待中的 {len(jobs)} 项实验，然后再{action}')

    def preparing(self):
        return any(entry.job.get('preparing') for entry in self.waiting)

    def status(self):
        with self.app.LOCK:
            rows = []

            def add(job, state, **more):
                keys = ('id', 'name', 'status', 'completed', 'total', 'open_total', 'projected', 'matches_per_minute', 'eta_seconds', 'stage',
                        'preparing', 'pausable', 'workers', 'error', 'resuming')
                row = {key: job[key] for key in keys if key in job}
                if drop := self.app.compare_mode.drop_state(job):
                    row['drop'] = drop
                if job.get('tactical_screen', {}).get('automatic'):
                    row['tactical_screen'] = {'automatic': True}
                rows.append({**row, 'state': state, **more})
            for job in self.playing.values():
                if job['status'] in ('queued', 'running'):
                    add(job, 'playing', stopping=bool(job.get('_cancel')), idle=not job.get('active'), workers_now=job['_slots'].used if '_slots' in job else 0)
            for place, entry in enumerate(self.waiting):
                add(entry.job, 'waiting', place=place, direct=entry.direct, alone=alone(entry.job))
            for key in reversed(self.paused):
                job = self.app.JOBS.get(key)
                if job and job['status'] == 'paused':
                    add(job, 'paused')
            matches = sum(len(job.get('active') or ()) for job in self.playing.values())
            workers = {'number': max((job['workers'] for job in self.playing.values()), default=0),
                       'now': matches, 'changing': self.share.settling(matches), 'resizable': self.resizable()}
            return {'at_once': self.at_once, 'held': self.held, 'most': MOST_AT_ONCE, 'workers': workers, 'experiments': rows,
                    'ended': desktop_unkept.ended()}

    # Over a restart ------------------------------------------------------------

    def _save(self):
        jobs = self.app.JOBS
        self.paused = [key for key in self.paused if key in jobs and jobs[key]['status'] == 'paused']
        state = {'version': 1, 'at_once': self.at_once, 'waiting': [entry.job['id'] for entry in self.waiting], 'paused': self.paused}
        if state == (self.written or {**state, 'at_once': 1, 'waiting': [], 'paused': []}):
            return
        from desktop_storage import write_text_atomic
        try:
            write_text_atomic(self.app.RUNS/self.FILE, [json.dumps(state)])
            self.written = json.loads(json.dumps(state))
        except OSError:
            pass  # written with the next change

    def saved(self):
        """The queue as it was left. Starts from nothing if the file is missing or damaged."""
        try:
            state = json.loads((self.app.RUNS/self.FILE).read_text(encoding='utf8'))
            lists = [[key for key in state[name] if isinstance(key, str)] for name in ('waiting', 'paused')]
            at_once = state['at_once'] if type(state['at_once']) is int else 1
            return {'at_once': max(1, min(MOST_AT_ONCE, at_once)), 'waiting': lists[0], 'paused': lists[1]}
        except (OSError, ValueError, KeyError, TypeError):
            return {'at_once': 1, 'waiting': [], 'paused': []}

    def interrupted(self, job, state):
        """An experiment that had not ended when the program was closed."""
        if job['status'] == 'queued' and job['id'] in state['waiting'] and not job.get('preparing'):
            return
        job.update(current=None, active=[], eta_seconds=None)
        if job.get('preparing') or self.app.resume_refusal(job):
            job.update(status='interrupted', preparing=False, error='服务重启，任务未完整完成；已完成比赛仍可查看。')
        else:
            job.update(status='paused', stage=None, error=None, finished=time.time())
            state['paused'].append(job['id'])

    def restore(self, state):
        """Take up the waiting experiments again. None of them starts before the user says so."""
        with self.app.LOCK:
            self.reset()
            jobs = [self.app.JOBS[key] for key in dict.fromkeys(state['waiting']) if key in self.app.JOBS]
            self.waiting = [Entry(job) for job in jobs if job['status'] == 'queued']
            self.held = bool(self.waiting)
            self.paused = list(dict.fromkeys(state['paused']))
            self.at_once = state['at_once']
            self.share.several = self.at_once > 1
            self._save()

    def shutdown(self, wait=False, cancel_futures=True):
        self.closing = True
        self.preparation.shutdown(wait=wait, cancel_futures=cancel_futures)
