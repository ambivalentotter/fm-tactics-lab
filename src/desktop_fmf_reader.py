"""Reading tactic files with the game's own reader.

Nearly all of the time goes into starting one native host per file, so several files are read at once and
what the reader said about a file is kept: under the file's SHA-256 and the engine that read it. An export
is checked by a real read, never from here.
"""
import contextlib
import hashlib
import json
import threading

AT_ONCE = 4
BESIDE_MATCHES = 2
VERSION = 1


class NotStarted(ValueError):
    """The game's reader did not start, which says nothing about the file."""


class ImportLock:
    """``with lock`` has the importer alone, as before. ``with lock.shared(limit)`` lets several files be read at once.

    Whoever wants it alone goes first: no further file starts until that is done.
    """

    def __init__(self):
        self._changed = threading.Condition()
        self._owner, self._depth, self._waiting, self._reading = None, 0, 0, 0

    def __enter__(self):
        me = threading.get_ident()
        with self._changed:
            if self._owner != me:
                self._waiting += 1
                try:
                    self._changed.wait_for(lambda: self._owner is None and not self._reading)
                finally:
                    self._waiting -= 1
                self._owner = me
            self._depth += 1

    def __exit__(self, *_):
        with self._changed:
            self._depth -= 1
            if not self._depth:
                self._owner = None
                self._changed.notify_all()

    @contextlib.contextmanager
    def shared(self, limit=AT_ONCE):
        if self._owner == threading.get_ident():
            yield
            return
        with self._changed:
            self._changed.wait_for(lambda: self._owner is None and not self._waiting and self._reading < limit)
            self._reading += 1
        try:
            yield
        finally:
            with self._changed:
                self._reading -= 1
                self._changed.notify_all()


class KeptReads:
    """Accepted reads on disk. Two requests for the same file start one reader."""

    def __init__(self, folder):
        self.folder, self._busy, self._guard = folder, {}, threading.Lock()

    def path(self, payload, engine):
        return self.folder / f'{hashlib.sha256(payload).hexdigest()}-{hashlib.sha256(engine.encode()).hexdigest()[:16]}.json'

    def read(self, payload, engine, reader):
        """What ``reader()`` returns for this file; it is called only if no earlier answer is kept."""
        path = self.path(payload, engine)
        with self._guard:
            busy = self._busy.setdefault(path, [threading.Lock(), 0])
            busy[1] += 1
        try:
            with busy[0]:
                try:
                    kept = json.loads(path.read_text(encoding='utf8'))
                    if kept['version'] == VERSION:
                        return kept['read']
                except (OSError, ValueError, KeyError, TypeError):
                    pass
                found = reader()
                with contextlib.suppress(OSError):
                    self.folder.mkdir(parents=True, exist_ok=True)
                    pending = path.with_suffix('.pending')
                    pending.write_text(json.dumps({'version': VERSION, 'read': found}), encoding='utf8')
                    pending.replace(path)
                return found
        finally:
            with self._guard:
                busy[1] -= 1
                if not busy[1]:
                    del self._busy[path]
