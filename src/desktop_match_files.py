"""The match logs of an experiment and the small files beside them, loose or packed.

Everything in the app that reads such a file asks here. A loose file always counts before its copy in
a pack. match_packs.py describes the packs, desktop_packing.py makes them.
"""
from collections import OrderedDict
import os
from pathlib import Path
import threading

import match_packs

LOCK = threading.Lock()
INDEXES = OrderedDict()   # folder: (its packs as listed, their index)
CONTENTS = OrderedDict()  # the packs read last: (path, size, time): {name: bytes}
KEPT_INDEXES, KEPT_PACKS = 8, 4


def _known(cache, key):
    with LOCK:
        if key in cache:
            cache.move_to_end(key)
            return cache[key]


def _keep(cache, key, value, most):
    with LOCK:
        cache[key] = value
        while len(cache) > most:
            cache.popitem(last=False)
    return value


def packed_in(directory):
    """match_packs.index of an experiment. Read again only when its packs have changed."""
    try:
        with os.scandir(Path(directory) / match_packs.FOLDER) as entries:
            state = sorted((entry.name, entry.stat().st_size, entry.stat().st_mtime_ns) for entry in entries)
    except (FileNotFoundError, NotADirectoryError):
        state = []
    known = _known(INDEXES, str(directory))
    if known and known[0] == state:
        return known[1]
    index = match_packs.index(directory)
    # A pack that could not be read may only have been held by another program for a moment.
    return index if index.damaged else _keep(INDEXES, str(directory), (state, index), KEPT_INDEXES)[1]


def contents(pack):
    """Every file of a pack, each one checked. The last few packs stay in memory."""
    details = os.stat(pack)
    key = str(pack), details.st_size, details.st_mtime_ns
    return _known(CONTENTS, key) or _keep(CONTENTS, key, match_packs.read_all(pack), KEPT_PACKS)


def release(directory):
    """Keep nothing of an experiment in memory that was read through for once."""
    with LOCK:
        INDEXES.pop(str(directory), None)
        folder = Path(directory) / match_packs.FOLDER
        for key in [key for key in CONTENTS if Path(key[0]).parent == folder]:
            del CONTENTS[key]


def exists(directory, name):
    return (Path(directory) / name).exists() or name in packed_in(directory).files


def read(directory, name):
    """A file's bytes. A loose file that is missing, or locked because it is just being deleted, is looked up
    in the packs only then: one that is being packed is always in one of the two places."""
    try:
        return (Path(directory) / name).read_bytes()
    except PermissionError:
        return match_packs.read(directory, name)
    except FileNotFoundError:
        place = packed_in(directory).files.get(name)
        try:
            if place:
                return contents(place.pack)[name]
        except match_packs.PackDamaged:
            pass  # the damage may lie behind this file
        return match_packs.read(directory, name)


def read_text(directory, name):
    return read(directory, name).decode('utf8')


def restore(directory, name):
    """Make sure a packed file is there for the engine as well. Its time is kept, so that the next packing
    recognises it. Returns its content."""
    path = Path(directory) / name
    content = read(directory, name)
    if not path.exists():
        temporary = path.with_name(path.name + '.tmp')
        with open(temporary, 'wb') as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        time = packed_in(directory).files[name].mtime_ns
        os.utime(temporary, ns=(time, time))
        temporary.replace(path)
    return content


def manifests(directory):
    """The lists of matches the engines were given, by name, loose and packed."""
    loose = {path.relative_to(directory).as_posix() for path in Path(directory).glob('worker_sessions/*/manifest.txt')}
    return sorted(loose | {name for name in packed_in(directory).files
                           if name.startswith('worker_sessions/') and name.endswith('/manifest.txt')})
