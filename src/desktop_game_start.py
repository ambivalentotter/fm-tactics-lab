"""Starts Football Manager through Steam while experiments are being played.

Steam does not open a game that it counts as running. It counts every match engine, because an engine uses the
game's own library and its licence. So the experiments are paused first and continued when the game is up:
beside a running game, engines may start. Nothing here ends a process or tells Steam anything but to open the game.

Scripts that play matches with servers of their own can wait meanwhile. The environment variable FM27_HOLD_FOLDER
names a folder; while matches have to wait, a file is there and is written again every few seconds.
"""
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import threading
import time

GAME = 4530370
ADDRESS = f'steam://rungameid/{GAME}'
ENGINE, PROGRAM, STEAM = 'fm27simulator.exe', 'fm.exe', 'steam.exe'
HOLD_FOLDER, HOLD_FILE = 'FM27_HOLD_FOLDER', 'hold-matches'

LOOK = .5            # seconds between two looks
PAUSE_LIMIT = 90     # for the engines to end and Steam to notice
START_LIMIT = 120    # for the game to come up; Steam may have to start first
HOLD_AGAIN = 5       # a signal that is not renewed comes from a program that is gone
HOLD_LONGEST = 600   # nobody answered: other scripts need not wait for ever
ENGINE_PATIENCE = 600  # no engine is ended by force because of the game


class Entry(ctypes.Structure):
    _fields_ = [('size', wintypes.DWORD), ('usage', wintypes.DWORD), ('pid', wintypes.DWORD), ('heap', ctypes.c_size_t),
                ('module', wintypes.DWORD), ('threads', wintypes.DWORD), ('parent', wintypes.DWORD), ('base', wintypes.LONG),
                ('flags', wintypes.DWORD), ('name', wintypes.WCHAR * 260)]


class Computer:
    """What is looked at and asked for outside this program. Tests have one of their own."""

    def processes(self):
        """{process id: (id of its parent, name in lower case)}"""
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        for step in (kernel.Process32FirstW, kernel.Process32NextW):
            step.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
            step.restype = wintypes.BOOL
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        snapshot = kernel.CreateToolhelp32Snapshot(2, 0)
        if snapshot == ctypes.c_void_p(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            entry, found = Entry(size=ctypes.sizeof(Entry)), {}
            more = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
            while more:
                found[entry.pid] = (entry.parent, entry.name.lower())
                more = kernel.Process32NextW(snapshot, ctypes.byref(entry))
            return found
        finally:
            kernel.CloseHandle(snapshot)

    def path(self, pid):
        """The file of a process, or None where Windows does not say."""
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        process = kernel.OpenProcess(0x1000, False, pid)  # may only ask for simple facts
        if not process:
            return None
        try:
            text, size = ctypes.create_unicode_buffer(32768), wintypes.DWORD(32768)
            return text.value if kernel.QueryFullProcessImageNameW(process, 0, text, ctypes.byref(size)) else None
        finally:
            kernel.CloseHandle(process)

    def steam_counts(self):
        """Whether Steam itself says that the game is running."""
        import winreg

        def value(key, name):
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as opened:
                    return winreg.QueryValueEx(opened, name)[0]
            except OSError:
                return 0
        steam = r'Software\Valve\Steam'
        return bool(value(rf'{steam}\Apps\{GAME}', 'Running')) or value(steam, 'RunningAppID') == GAME

    def open(self, address):
        os.startfile(address)


class Seen:
    """One look at the computer."""

    def __init__(self, computer):
        processes = computer.processes()
        names = {name for _, name in processes.values()}
        root = os.environ.get('FM27_GAME_ROOT')
        wanted = os.path.normcase(os.path.abspath(Path(root)/PROGRAM)) if root else None
        paths = [computer.path(pid) for pid, (_, name) in processes.items() if name == PROGRAM]
        # Another year's game has the same file name.
        self.game = any(not path or not wanted or os.path.normcase(os.path.abspath(path)) == wanted for path in paths)
        self.own = self.others = 0
        for pid, (parent, name) in processes.items():
            # An engine is two processes, one started by the other.
            if name != ENGINE or processes.get(parent, (0, ''))[1] == ENGINE:
                continue
            passed = {pid}
            while parent in processes and parent not in passed and parent != os.getpid():
                passed.add(parent)
                parent = processes[parent][0]
            if parent == os.getpid():
                self.own += 1
            else:
                self.others += 1
        self.steam = STEAM in names and computer.steam_counts()


class GameStart:
    """One start at a time. What it says is guarded by the app's LOCK, as the queue is."""

    def __init__(self, app, computer=None):
        self.app, self.computer = app, computer or Computer()
        self.step = None     # pausing, steam, starting, resuming, or blocked: it asks what to do
        self.message = ''
        self.paused = []     # the experiments paused here, in the order they played
        self.answer = None
        self.asked = threading.Event()
        self.thread = None
        self.held = 0

    # Asked by the page ---------------------------------------------------------

    def status(self):
        with self.app.LOCK:
            return {'available': self.available(), 'step': self.step, 'message': self.message,
                    'busy': self.step not in (None, 'blocked'), 'offer': self.step == 'blocked'}

    def available(self):
        return os.name == 'nt' and self.app.ENGINE_COMPATIBILITY.get('adapter') == 'steam'

    def start(self):
        if not self.available():
            raise ValueError('只有 Steam 版游戏可以从这里启动')
        game = Seen(self.computer).game
        with self.app.LOCK:
            if self.step == 'blocked':
                return self.reply('start')
            if self.step:
                return self.status()
            if game:
                self.say(None, 'Football Manager 已在运行')
                return self.status()
            for job in self.app.POOL.playing.values():
                if job['status'] in ('queued', 'running') and self.app.resume_refusal(job):
                    raise ValueError(f'实验“{self.name(job)}”无法暂停，请等它结束后再启动游戏')
            self.paused, self.answer = [], None
            self.asked.clear()
            self.app.POOL.blocked = True
            self.say('pausing', '正在暂停比赛')
            self.thread = threading.Thread(target=self._run, name='fm27-game-start', daemon=True)
            self.thread.start()
            return self.status()

    def resume(self):
        """Go on with the matches without the game."""
        with self.app.LOCK:
            return self.reply('resume') if self.step == 'blocked' else self.status()

    def reply(self, answer):
        self.answer = answer
        self.asked.set()
        if answer == 'start':
            self.say('pausing', '正在暂停比赛')
        else:
            self.say('resuming', '正在继续比赛')
        return self.status()

    # The steps -----------------------------------------------------------------

    def say(self, step, message):
        with self.app.LOCK:
            self.step, self.message = step, message

    @staticmethod
    def name(job):
        return job.get('name') or job['id']

    def _run(self):
        said = ''
        try:
            while (reason := self._free()) and self._asks(reason) == 'start':
                pass
            if not reason:
                said = self._open()
            elif Seen(self.computer).game:
                said = 'Football Manager 已启动'
        except Exception as error:
            said = f'未能启动 Football Manager：{error}'
        finally:
            try:
                if not self.app.POOL.closing:
                    self._go_on(said)
            finally:
                self.hold(False)

    def _free(self):
        """Pause, and wait until Steam counts nothing. Returns what is still counted after the limit."""
        app, end = self.app, time.monotonic()+PAUSE_LIMIT
        while not app.POOL.closing:
            self.hold(True)
            playing = self._pause()
            seen = Seen(self.computer)
            if seen.game or not (playing or seen.own or seen.others or seen.steam):
                return None
            if not (playing or seen.own):
                self.say('steam', '正在等待 Steam 不再显示游戏运行')
            if time.monotonic() > end:
                if playing:
                    return f'实验“{playing[0]}”还没有暂停'
                if seen.own:
                    return f'本程序还有 {seen.own} 个比赛引擎没有结束'
                if seen.others:
                    return f'Steam 仍计入其他程序的 {seen.others} 个比赛引擎'
                return 'Steam 仍显示 Football Manager 正在运行'
            time.sleep(LOOK)
        return 'closing'

    def _pause(self):
        """Ask everything that plays to pause. Returns the names of what still has to end."""
        app, runners = self.app, []
        with app.LOCK:
            for job in app.POOL.playing.values():
                if job['status'] in ('queued', 'running') and job.get('pausable') and not job.get('_cancel'):
                    job['_cancel'] = 'pause'
                    self.paused.append(job)
                    runners.append(job.get('_runner'))
                if job.get('_runner') and any(other is job for other in self.paused):
                    job['_runner'].cleanup_timeout = ENGINE_PATIENCE
            names = [self.name(job) for job in app.POOL.playing.values()]
        for runner in filter(None, runners):
            runner.cancel()
        return names

    def _asks(self, reason):
        """Say what is in the way and wait for an answer. Starting the game or an experiment by hand is one too."""
        app, since = self.app, time.monotonic()
        with app.LOCK:
            self.answer = None
            self.asked.clear()
            self.say('blocked', reason)
        while not self.asked.wait(LOOK*2):
            if app.POOL.closing:
                return None
            self.hold(time.monotonic()-since < HOLD_LONGEST)
            with app.LOCK:
                if any(entry.direct and not entry.job.get('preparing') for entry in app.POOL.waiting):
                    return self.reply('resume') and 'resume'
            if Seen(self.computer).game:
                return 'resume'
        return self.answer

    def _open(self):
        if not Seen(self.computer).game:
            self.say('starting', '正在通过 Steam 启动 Football Manager')
            self.computer.open(ADDRESS)
            end, looks = time.monotonic()+START_LIMIT, 0
            while looks < 2:  # one that closes again at once is not up
                if self.app.POOL.closing:
                    return ''
                if time.monotonic() > end:
                    return 'Football Manager 没有启动'
                self.hold(True)
                time.sleep(LOOK)
                looks = looks+1 if Seen(self.computer).game else 0
        return 'Football Manager 已启动'

    def _go_on(self, said):
        """Continue the experiments paused here, and only those that are paused still."""
        app = self.app
        self.say('resuming', '正在继续比赛')
        ready, failed = [], []
        for job in self.paused:
            # Its last turn may still be ending.
            while job['id'] in app.POOL.playing or '_runner' in job:
                if app.POOL.closing:
                    return
                time.sleep(LOOK)
            try:
                if app.JOBS.get(job['id']) is not job or job['status'] != 'paused':
                    continue
                app.desktop_engine.require_available(app.ENGINE_COMPATIBILITY)
                app.load_runs(job)
                read = app.read_inputs(job)
                with app.LOCK:
                    if job['status'] == 'paused':
                        app.resume_job(job, job['workers'], read)
                        ready.append(job)
            except Exception:
                failed.append(f'实验“{self.name(job)}”未能继续，仍为暂停状态')
        with app.LOCK:
            for job in reversed(ready):
                if app.POOL.entry(job):
                    app.POOL.move(job, 0)
            app.POOL.blocked = False
            app.POOL.release(ready)
            self.paused = []
            self.say(None, '；'.join(filter(None, [said or ('比赛继续进行' if ready else ''), *failed])))

    # The signal for other scripts ------------------------------------------------

    def hold(self, on):
        folder = os.environ.get(HOLD_FOLDER)
        if not folder or on and self.held and time.monotonic()-self.held < HOLD_AGAIN or not on and not self.held:
            return
        path = Path(folder)/HOLD_FILE
        try:
            if on:
                path.write_text('The game is being started. Play no matches until this file is gone.\n', encoding='utf8')
            else:
                path.unlink(missing_ok=True)
            self.held = time.monotonic() if on else 0
        except OSError:
            pass  # matches that did not wait are seen as engines of others
