"""Packs: many files of one experiment in one compressed file, byte for byte.

A pack lies in <experiment>/packs/ and needs no other file to be read:

    128 bytes  prefix: magic, version, lengths, three SHA-256 (see PREFIX)
    data       one xz stream: the contents of all files, one after the other
    index      zlib-compressed JSON {"folder", "files": [[name, length, SHA-256, mtime in ns], ...]}

write() puts files into a new pack and deletes nothing. remove_loose() deletes a
loose file only while it holds that file closed to writers and has just compared
it with the pack on disk. Only one program at a time packs or unpacks an
experiment (Busy). Reading takes the loose file first, then the pack, and
returns only bytes whose SHA-256 is the recorded one.

Standard library only. As a program:

    python match_packs.py list|verify|unpack|pack <experiment folder>

A copy named unpack.py in a packs folder, started without arguments, restores
the experiment that the folder belongs to.
"""
import contextlib
import errno
import functools
import hashlib
import json
import lzma
import os
import re
import shutil
import stat
import struct
import sys
import time
import uuid
import zlib
from collections import namedtuple
from pathlib import Path

VERSION = 1
MAGIC = b'FM27PACK'
FOLDER = 'packs'
SUFFIX = '.fm27pack'
PARTIAL = '.partial'
LOCK = 'fm27pack.lock'
OWN_PARTIAL = re.compile(r'(\d{6,}-[0-9a-f]{8}\.fm27pack|[0-9a-f]{32})\.partial')
# magic, version, index length, data length, unpacked length, SHA-256 of data and of index;
# the SHA-256 of these 96 bytes follows.
PREFIX = struct.Struct('<8sIIQQ32s32s')
PREFIX_SIZE = PREFIX.size + 32
CHUNK = 1 << 20
FILES_PER_PACK = 64
BYTES_PER_PACK = 32 << 20  # of unpacked files, so that unusually long logs do not make one match slow to read
PRESET = 3
WINDOWS = os.name == 'nt'

Entry = namedtuple('Entry', 'name length sha256 mtime_ns')
Place = namedtuple('Place', 'pack length sha256 mtime_ns')
Index = namedtuple('Index', 'files damaged')      # {name: Place}, [(pack, reason)]
Removal = namedtuple('Removal', 'removed kept')   # [name], [(name, reason)]
Header = namedtuple('Header', 'entries data_length raw_length data_sha256 folder by_key')


class PackError(ValueError):
    """A pack cannot be used. ``pack`` is its path, ``names`` the files known to be in it."""
    def __init__(self, message, pack=None, names=()):
        super().__init__(message)
        self.pack, self.names = pack, tuple(names)


class PackDamaged(PackError):
    """The bytes of a pack are not the ones that were written."""


class AlreadyPacked(PackError):
    """A file of this name is in a pack of the experiment already."""


class Busy(PackError):
    """Another program or thread is packing or unpacking this experiment."""


class Changed(PackError):
    """A loose file is not what it should be; nothing was packed."""


class Cancelled(Exception):
    """The caller asked to stop. Nothing was lost or half done."""


def _never():
    return False


# ---------------------------------------------------------------- names and places

def check_name(name):
    """Names are relative to the experiment, with '/', and never lead out of it."""
    if (not isinstance(name, str) or not name or '\\' in name or ':' in name or '\0' in name
            or any(part in ('', '.', '..') for part in name.split('/'))
            or os.path.normcase(name.split('/')[0]) == FOLDER):
        raise ValueError(f'not a valid file name for a pack: {name!r}')
    return name


def _key(name):
    return os.path.normcase(name).replace('\\', '/')


def packs(directory):
    """The packs of an experiment, oldest first."""
    try:
        with os.scandir(Path(directory) / FOLDER) as found:
            return sorted(Path(e.path) for e in found if e.name.endswith(SUFFIX))
    except (FileNotFoundError, NotADirectoryError):
        return []


def _new_pack_path(folder):
    used = [int(m[1]) for m in (re.match(r'(\d+)-', name) for name in os.listdir(folder)) if m]
    # The random part keeps two writers apart and a deleted pack's name from coming back.
    return folder / f'{max(used, default=0) + 1:06d}-{uuid.uuid4().hex[:8]}{SUFFIX}'


# ---------------------------------------------------------------- reading

def _read_header(stream, path):
    prefix = stream.read(PREFIX_SIZE)
    if len(prefix) < PREFIX_SIZE or prefix[:8] != MAGIC:
        raise PackDamaged(f'{path}: not a pack, or its beginning is damaged', path)
    if hashlib.sha256(prefix[:PREFIX.size]).digest() != prefix[PREFIX.size:]:
        raise PackDamaged(f'{path}: the prefix is damaged', path)
    _, version, index_length, data_length, raw_length, data_sha, index_sha = PREFIX.unpack(prefix[:PREFIX.size])
    if version != VERSION:
        raise PackError(f'{path}: made by a newer version (format {version})', path)
    stream.seek(PREFIX_SIZE + data_length)
    index = stream.read(index_length)
    if hashlib.sha256(index).digest() != index_sha or stream.read(1):
        raise PackDamaged(f'{path}: the index is damaged or cut off', path)
    try:
        content = json.loads(zlib.decompress(index))
        entries = tuple(Entry(check_name(n), int(l), str(h), int(t)) for n, l, h, t in content['files'])
    except (ValueError, KeyError, TypeError, zlib.error) as error:
        raise PackDamaged(f'{path}: the index cannot be read ({error})', path) from error
    if sum(e.length for e in entries) != raw_length:
        raise PackDamaged(f'{path}: the index does not fit the data', path)
    return Header(entries, data_length, raw_length, data_sha, content.get('folder'), {_key(e.name): e for e in entries})


@functools.lru_cache(maxsize=2048)
def _cached_header(path, size, mtime_ns):
    with open(path, 'rb') as stream:
        return _read_header(stream, Path(path))


def header(pack):
    """Header of a pack: checked itself, without reading the data."""
    status = os.stat(pack)
    return _cached_header(str(pack), status.st_size, status.st_mtime_ns)


def index(directory):
    """Which file is in which pack, from the headers only. Damaged packs are listed, not raised.

    A name that two packs give with different contents (two programs packed at the
    same moment) counts for the newer pack; conflicts() names it.
    """
    files, damaged = {}, []
    for pack in packs(directory):
        try:
            for e in header(pack).entries:
                files[e.name] = Place(pack, e.length, e.sha256, e.mtime_ns)
        except FileNotFoundError:
            continue  # unpacked meanwhile
        except (PackError, OSError) as error:
            damaged.append((pack, str(error)))
    return Index(files, damaged)


def conflicts(directory):
    """Names that packs hold with different contents."""
    seen, bad = {}, set()
    for pack in packs(directory):
        with contextlib.suppress(PackError, OSError):
            for e in header(pack).entries:
                if seen.setdefault(_key(e.name), e.sha256) != e.sha256:
                    bad.add(e.name)
    return sorted(bad)


class _Contents:
    """The files of an open pack in order, unpacked piece by piece."""
    def __init__(self, stream, path, head, heavy):
        self.stream, self.path, self.head, self.heavy = stream, path, head, heavy
        self.left, self.raw, self.hash = head.data_length, lzma.LZMADecompressor(lzma.FORMAT_XZ), hashlib.sha256()
        self.names = [e.name for e in head.entries]
        self.done = 0  # bytes given out
        stream.seek(PREFIX_SIZE)

    def _damaged(self, why):
        return PackDamaged(f'{self.path}: {why}', self.path, self.names)

    def _feed(self):
        if not self.raw.needs_input or not self.left:
            return b''
        piece = self.stream.read(min(CHUNK, self.left))
        if not piece:
            raise self._damaged('the data is cut off')
        self.left -= len(piece)
        with self.heavy:
            self.hash.update(piece)
        return piece

    def pieces(self, length):
        """Exactly ``length`` further bytes."""
        while length:
            if self.raw.eof or self.raw.needs_input and not self.left:
                raise self._damaged('the data ends too early')
            fed = self._feed()
            try:
                with self.heavy:
                    piece = self.raw.decompress(fed, min(length, CHUNK))
            except (lzma.LZMAError, EOFError) as error:
                raise self._damaged(f'the data is damaged ({error})') from error
            length -= len(piece)
            self.done += len(piece)
            if piece:
                yield piece

    def finish(self):
        """After the last file: nothing may be left over, and the checksum of the data must fit."""
        while not self.raw.eof:
            if self.raw.needs_input and not self.left:
                raise self._damaged('the data is cut off')
            fed = self._feed()
            try:
                extra = self.raw.decompress(fed, 1)
            except (lzma.LZMAError, EOFError) as error:
                raise self._damaged(f'the data is damaged ({error})') from error
            if extra:
                raise self._damaged('the data is longer than the index says')
        if self.left or self.raw.unused_data or self.hash.digest() != self.head.data_sha256:
            raise self._damaged('the checksum of the data is wrong')


def _files(stream, pack, head, heavy, cancelled=_never, keep=True):
    """Yields (entry, contents or None) of an open pack; every SHA-256 is checked."""
    contents = _Contents(stream, pack, head, heavy)
    for entry in head.entries:
        if cancelled():
            raise Cancelled
        digest, parts = hashlib.sha256(), []
        for piece in contents.pieces(entry.length):
            with heavy:
                digest.update(piece)
            if keep:
                parts.append(piece)
        if digest.hexdigest() != entry.sha256:
            raise PackDamaged(f'{pack}: {entry.name} is damaged', pack, contents.names)
        yield entry, b''.join(parts) if keep else None
    contents.finish()


def check(pack, heavy=contextlib.nullcontext(), cancelled=_never):
    """Unpack a pack once; yields (name, SHA-256 of the bytes) of each file. Raises PackDamaged.

    Only a run to the end has also checked the checksum over the whole pack.
    """
    with open(pack, 'rb') as stream:
        for entry, _ in _files(stream, Path(pack), _read_header(stream, Path(pack)), heavy, cancelled, keep=False):
            yield entry.name, entry.sha256


def verify(pack, heavy=contextlib.nullcontext(), cancelled=_never):
    """Read a pack from beginning to end. Returns its entries; raises PackDamaged."""
    with open(pack, 'rb') as stream:
        head = _read_header(stream, Path(pack))
        for _ in _files(stream, Path(pack), head, heavy, cancelled, keep=False):
            pass
        return head.entries


def read_all(pack, heavy=contextlib.nullcontext()):
    """{name: contents} of a whole pack."""
    with open(pack, 'rb') as stream:
        return {entry.name: data for entry, data in
                _files(stream, Path(pack), _read_header(stream, Path(pack)), heavy)}


def salvage(pack):
    """{name: contents} of the files that lie before the damage in a damaged pack."""
    found = {}
    with contextlib.suppress(PackDamaged), open(pack, 'rb') as stream:
        for entry, data in _files(stream, Path(pack), _read_header(stream, Path(pack)), contextlib.nullcontext()):
            found[entry.name] = data
    return found


def read_packed(pack, name):
    """One file from one pack. Damage behind this file does not matter."""
    pack = Path(pack)
    with open(pack, 'rb') as stream:
        head = _read_header(stream, pack)
        wanted = head.by_key.get(_key(name))
        if wanted is None:
            raise FileNotFoundError(errno.ENOENT, 'not in this pack', name)
        contents = _Contents(stream, pack, head, contextlib.nullcontext())
        for entry in head.entries:
            if entry is wanted:
                data = b''.join(contents.pieces(entry.length))
                break
            for _ in contents.pieces(entry.length):
                pass
    if hashlib.sha256(data).hexdigest() != wanted.sha256:
        raise PackDamaged(f'{pack}: {name} is damaged', pack, [e.name for e in head.entries])
    return data


def find(directory, name):
    """Place of a packed file, or None. Upper and lower case count as the file system counts them."""
    for pack in reversed(packs(directory)):
        with contextlib.suppress(PackError, OSError):
            e = header(pack).by_key.get(_key(name))
            if e:
                return Place(pack, e.length, e.sha256, e.mtime_ns)
    return None


def _busy_copy(path, place):
    """True if a loose file that cannot be opened now is the packed one, about to be deleted."""
    try:
        status = os.stat(path)
    except FileNotFoundError:
        return True
    return (status.st_size, status.st_mtime_ns) == (place.length, place.mtime_ns)


def read(directory, name):
    """Contents of a file: the loose one if there is one, otherwise from its pack.

    FileNotFoundError if it is nowhere, PackDamaged if its pack is damaged. If it is
    nowhere and a pack has a damaged index, that pack may have held it: PackDamaged too.
    """
    path = Path(directory) / check_name(name)
    for wait in (.01, .1, 0):  # the file may move between loose and packed meanwhile
        try:
            return path.read_bytes()
        except (FileNotFoundError, NotADirectoryError, PermissionError) as error:
            missing = error
        place = find(directory, name)
        if place and not (isinstance(missing, PermissionError) and not _busy_copy(path, place)):
            try:
                return read_packed(place.pack, name)
            except (FileNotFoundError, PermissionError) as error:  # the pack is being deleted
                missing = error
        if isinstance(missing, PermissionError):
            time.sleep(wait)
    damaged = index(directory).damaged
    if damaged and not isinstance(missing, PermissionError):
        raise PackDamaged(f'{name} is not there; it may have been in a damaged pack: '
                          + '; '.join(reason for _, reason in damaged), damaged[0][0])
    raise missing


def exists(directory, name):
    """True if the file is loose or in a pack. PackDamaged if only a damaged index could tell."""
    for _ in range(3):  # the file may move between loose and packed meanwhile
        if (Path(directory) / name).exists() or find(directory, name):
            return True
    damaged = index(directory).damaged
    if damaged:
        raise PackDamaged(f'{name} may be in a damaged pack: {damaged[0][1]}', damaged[0][0])
    return False


# ---------------------------------------------------------------- writing

def _sync_folder(folder):
    if WINDOWS:
        return  # NTFS writes renames and deletions to its journal in their order
    handle = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(handle)
    finally:
        os.close(handle)


@contextlib.contextmanager
def _alone(directory):
    """One program at a time packs or unpacks an experiment; Busy for the second.

    The system releases the lock when a program ends, however it ends. The file stays.
    """
    path = Path(directory) / FOLDER / LOCK
    path.parent.mkdir(exist_ok=True)
    with open(path, 'ab') as stream:
        try:
            if WINDOWS:
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise Busy(f'{directory} is being packed or unpacked by another program') from error
        yield


def _link(status):
    """True for symbolic links, junctions and the like."""
    return stat.S_ISLNK(status.st_mode) or bool(getattr(status, 'st_file_attributes', 0) & 0x400)


def _regular(path):
    status = os.lstat(path)
    if not stat.S_ISREG(status.st_mode) or _link(status):
        raise Changed(f'{path} is not an ordinary file')
    return status


def _remove_quietly(path):
    with contextlib.suppress(OSError):
        os.remove(path)


def _checked(names):
    names = [check_name(name) for name in names]
    if not names or len({_key(name) for name in names}) != len(names):
        raise ValueError('a pack needs files, each of them once')
    return names


def write(directory, names, expected=None, heavy=contextlib.nullcontext(), cancelled=_never, preset=PRESET):
    """Copy loose files into one new pack and return its path. Deletes nothing.

    ``expected`` may give the recorded SHA-256 of some names; a file that differs
    raises Changed. The pack is written to a temporary file, flushed to disk, opened
    again and compared before it gets its name. After any error there is no new pack
    and all loose files are as they were.
    """
    names = _checked(names)
    with _alone(directory):
        return _write(directory, names, expected, heavy, cancelled, preset)


def _write(directory, names, expected, heavy, cancelled, preset):
    directory, names = Path(directory), _checked(names)
    expected = expected or {}
    taken = {_key(name) for name in index(directory).files}
    for name in names:
        if _key(name) in taken:
            raise AlreadyPacked(f'{name} is in a pack already', names=[name])
    folder = directory / FOLDER
    final = _new_pack_path(folder)
    temporary = final.with_name(final.name + PARTIAL)
    try:
        with open(temporary, 'xb') as out:
            out.write(bytes(PREFIX_SIZE))
            packer = lzma.LZMACompressor(lzma.FORMAT_XZ, check=lzma.CHECK_NONE, preset=preset)
            data_hash, data_length, raw_length, entries = hashlib.sha256(), 0, 0, []

            def put(piece):
                nonlocal data_length
                if piece:
                    data_hash.update(piece)
                    out.write(piece)
                    data_length += len(piece)

            for name in names:
                path = directory / name
                before = _regular(path)
                digest, length = hashlib.sha256(), 0
                with open(path, 'rb') as stream:
                    while True:
                        if cancelled():
                            raise Cancelled
                        piece = stream.read(CHUNK)
                        if not piece:
                            break
                        length += len(piece)
                        with heavy:
                            digest.update(piece)
                            packed = packer.compress(piece)
                        put(packed)
                after = os.stat(path)
                if (length, before.st_size, before.st_mtime_ns) != (after.st_size, after.st_size, after.st_mtime_ns):
                    raise Changed(f'{name} changed while it was read', names=[name])
                if expected.get(name) not in (None, digest.hexdigest()):
                    raise Changed(f'{name} is not the file that was recorded', names=[name])
                raw_length += length
                entries.append([name, length, digest.hexdigest(), before.st_mtime_ns])
            with heavy:
                packed = packer.flush()
            put(packed)
            listing = zlib.compress(json.dumps({'folder': directory.resolve().name, 'files': entries},
                                               separators=(',', ':')).encode('ascii'), 9)
            out.write(listing)
            prefix = PREFIX.pack(MAGIC, VERSION, len(listing), data_length, raw_length,
                                 data_hash.digest(), hashlib.sha256(listing).digest())
            out.seek(0)
            out.write(prefix + hashlib.sha256(prefix).digest())
            out.flush()
            os.fsync(out.fileno())
        if [list(entry) for entry in verify(temporary, heavy, cancelled)] != entries:
            raise PackDamaged(f'{temporary}: reads back differently', temporary, names)
        os.rename(temporary, final)
        _sync_folder(folder)
        return final
    except BaseException:
        _remove_quietly(temporary)
        raise


# ---------------------------------------------------------------- deleting what is packed

if WINDOWS:
    import ctypes
    import msvcrt
    from ctypes import wintypes
    _kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    _kernel.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                    wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    _kernel.CreateFileW.restype = wintypes.HANDLE
    _kernel.SetFileInformationByHandle.argtypes = (wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD)
    _kernel.SetFileInformationByHandle.restype = wintypes.BOOL
    _kernel.CloseHandle.argtypes = (wintypes.HANDLE,)


@contextlib.contextmanager
def _held(path):
    """Open a file so that nobody can write to it meanwhile; yields (stream, delete)."""
    if not WINDOWS:
        with open(path, 'rb') as stream:
            yield stream, lambda: os.remove(path)
        return
    # GENERIC_READ | DELETE, shared for reading only, existing file, do not follow links
    handle = _kernel.CreateFileW(str(path), 0x80000000 | 0x00010000, 1, None, 3, 0x00200000, None)
    if handle in (None, wintypes.HANDLE(-1).value):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        number = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except BaseException:
        _kernel.CloseHandle(handle)
        raise

    def delete():
        flag = ctypes.c_ubyte(1)  # FileDispositionInfo: gone when this handle closes
        if not _kernel.SetFileInformationByHandle(handle, 4, ctypes.byref(flag), 1):
            raise ctypes.WinError(ctypes.get_last_error())
    with open(number, 'rb') as stream:
        yield stream, delete


def remove_loose(directory, pack, heavy=contextlib.nullcontext(), cancelled=_never):
    """Delete the loose files that ``pack`` holds. Returns Removal(removed, kept with reasons).

    First the whole pack is read from disk and checked (PackDamaged: nothing is
    deleted). Then each loose file is locked against writing, compared with the pack
    in length, modification time and SHA-256, and deleted only if all agree. Files
    that are not there any more are skipped, so an interrupted run is simply repeated.
    """
    with _alone(directory):
        return _remove_loose(directory, pack, heavy, cancelled)


def _remove_loose(directory, pack, heavy, cancelled):
    directory, pack = Path(directory), Path(pack)
    removed, kept = [], []
    with open(pack, 'rb') as stream:  # open until the end, so that nobody deletes it meanwhile
        head = _read_header(stream, pack)
        for _ in _files(stream, pack, head, heavy, cancelled, keep=False):
            pass
        for entry in head.entries:
            if cancelled():
                break
            path = directory / entry.name
            try:
                _regular(path)
                with _held(path) as (loose, delete):
                    status = os.fstat(loose.fileno())
                    digest, length = hashlib.sha256(), 0
                    for piece in iter(lambda: loose.read(CHUNK), b''):
                        length += len(piece)
                        with heavy:
                            digest.update(piece)
                    if (length, digest.hexdigest()) != (entry.length, entry.sha256):
                        kept.append((entry.name, 'differs from the packed file'))
                    elif status.st_mtime_ns != entry.mtime_ns:
                        kept.append((entry.name, 'was written again after it was packed'))
                    else:
                        delete()
                        removed.append(entry.name)
            except (FileNotFoundError, NotADirectoryError):
                continue
            except (OSError, PackError) as error:
                kept.append((entry.name, str(error)))
    return Removal(removed, kept)


def _clean(directory):
    for name in os.listdir(Path(directory) / FOLDER):
        if OWN_PARTIAL.fullmatch(name):
            _remove_quietly(Path(directory) / FOLDER / name)


def clean(directory):
    """Delete temporary files that an interrupted run left. Does nothing while another program packs."""
    if (Path(directory) / FOLDER).is_dir():
        with contextlib.suppress(Busy), _alone(directory):
            _clean(directory)


# ---------------------------------------------------------------- a whole experiment

def _same(path, entry):
    digest, length = hashlib.sha256(), 0
    with open(path, 'rb') as stream:
        for piece in iter(lambda: stream.read(CHUNK), b''):
            digest.update(piece)
            length += len(piece)
    return (length, digest.hexdigest()) == (entry.length, entry.sha256)


def _restore(directory, entry, pieces):
    """Write one packed file under its name, with its modification time, unless something is there."""
    path = directory / entry.name
    if os.path.lexists(path):
        for _ in pieces:
            pass
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = directory / FOLDER / f'{uuid.uuid4().hex}{PARTIAL}'
    digest = hashlib.sha256()
    try:
        with open(temporary, 'xb') as out:
            for piece in pieces:
                digest.update(piece)
                out.write(piece)
            out.flush()
            os.fsync(out.fileno())
        if digest.hexdigest() != entry.sha256:
            raise PackDamaged(f'{entry.name} is damaged in its pack')
        os.utime(temporary, ns=(entry.mtime_ns, entry.mtime_ns))
        if os.path.lexists(path):
            raise FileExistsError(errno.EEXIST, 'appeared meanwhile', str(path))
        os.rename(temporary, path)
    finally:
        _remove_quietly(temporary)


def unpack(directory, cancelled=_never):
    """Restore every packed file with its modification time, then delete the packs.

    Returns [(name or pack, reason)] of what could not be restored; empty means that
    the experiment is as it was. A pack is deleted only when each of its files was
    read again from disk and is right. An existing loose file is never overwritten.
    From a damaged pack everything before the damage is restored; the pack stays.
    """
    directory = Path(directory)
    folder = directory / FOLDER
    if not folder.is_dir():
        return []
    with _alone(directory):
        problems = _unpack(directory, cancelled)
    if not problems and set(os.listdir(folder)) <= {'unpack.py', LOCK}:
        with contextlib.suppress(OSError):  # a lock in use means that another program has begun
            os.remove(folder / LOCK)
            _remove_quietly(folder / 'unpack.py')
            folder.rmdir()
    return problems


def _unpack(directory, cancelled):
    _clean(directory)
    problems = [(name, 'two packs hold different contents') for name in conflicts(directory)]
    disputed = {_key(name) for name, _ in problems}
    for pack in packs(directory):
        try:
            failed, position = set(), 0
            with open(pack, 'rb') as stream:
                head = _read_header(stream, pack)
                contents = _Contents(stream, pack, head, contextlib.nullcontext())
                for entry in head.entries:
                    if cancelled():
                        raise Cancelled
                    pieces = contents.pieces(entry.length)
                    position += entry.length
                    if _key(entry.name) not in disputed:
                        try:
                            _restore(directory, entry, pieces)
                        except OSError as error:  # this file only; the others can still be restored
                            failed.add(entry.name)
                            problems.append((entry.name, str(error)))
                    for _ in pieces:
                        pass
                    if contents.done != position:
                        raise PackError(f'{pack} could not be read to its end', pack)
                contents.finish()
            # From here nobody can write to the pack or delete it, until it is known that it may go.
            with _held(pack) as (_, delete):
                wrong = [(e.name, 'a different loose file is there; it was left alone') for e in head.entries
                         if _key(e.name) not in disputed and e.name not in failed and not _same(directory / e.name, e)]
                problems += wrong
                if not wrong and not failed and disputed.isdisjoint(head.by_key):
                    delete()
        except (PackError, OSError) as error:
            problems.append((str(pack), str(error)))
    return problems


LOG = re.compile(r'[^/]*_seed_\d+[^/]*\.jsonl\Z')
SESSION = re.compile(r'worker_sessions/[^/]+/(manifest\.txt|session\.jsonl|lifetime\.json|failure\.json)\Z')


def kind(name):
    """'logs', 'inputs', 'phases' or 'sessions'; None for a file that stays loose."""
    if LOG.match(name) or name.endswith('.worker_done') and LOG.match(name[:-12]):
        return 'logs'
    if '/' not in name and name.endswith('.bin'):
        return 'inputs'
    if '/' not in name and name.endswith('.phases.json'):
        return 'phases'
    if SESSION.match(name):
        return 'sessions'
    return None


def loose_files(directory):
    """Every file of an experiment outside the packs folder, as {name: os.stat_result}.

    Links are not files of the experiment: they are neither followed nor listed.
    """
    found, folders = {}, ['']
    while folders:
        base = folders.pop()
        with os.scandir(Path(directory) / base) as entries:
            for e in entries:
                name, status = base + e.name, os.lstat(e.path)
                if _link(status):
                    continue
                if stat.S_ISDIR(status.st_mode):
                    if _key(name) != FOLDER:
                        folders.append(name + '/')
                elif stat.S_ISREG(status.st_mode):
                    found[name] = status
    return found


def split(names, files):
    """Names in order, at most FILES_PER_PACK and about BYTES_PER_PACK to a list."""
    result, size = [], 0
    for name in names:
        if not result or len(result[-1]) == FILES_PER_PACK or size + files[name].st_size > BYTES_PER_PACK:
            result.append([])
            size = 0
        result[-1].append(name)
        size += files[name].st_size
    return result


def groups(files, packed=()):
    """Lists of names for one pack each, from {name: stat} as loose_files() gives it.

    Logs in the order they were finished, their markers behind them; the
    other kinds sorted so that similar files are neighbours. Files of a session that has
    not ended are left out; ``packed`` names what is in packs already, which may be the sign
    that it has ended.
    """
    by_kind = {}
    for name in files:
        by_kind.setdefault(kind(name), []).append(name)
    logs = sorted((n for n in by_kind.get('logs', ()) if not n.endswith('.worker_done')),
                  key=lambda n: (files[n].st_mtime_ns, n))
    result = [part + [n + '.worker_done' for n in part if n + '.worker_done' in files] for part in split(logs, files)]
    known = set(logs)
    alone = sorted(n for n in by_kind.get('logs', ()) if n.endswith('.worker_done') and n[:-12] not in known)
    sessions = by_kind.get('sessions', [])
    ended = {n.rsplit('/', 1)[0] for n in (*sessions, *packed) if n.endswith(('/lifetime.json', '/failure.json'))}
    sessions = sorted((n for n in sessions if n.rsplit('/', 1)[0] in ended), key=lambda n: (n.rsplit('/', 1)[1], n))
    for names in (alone, sorted(by_kind.get('inputs', ())), sorted(by_kind.get('phases', ())), sessions):
        result += split(names, files)
    return result


def _readable(directory, name):
    """Raises for a file that would spoil its whole pack, so that it alone stays loose."""
    _regular(directory / name)
    with open(directory / name, 'rb'):
        return True


def pack_experiment(directory, heavy=contextlib.nullcontext(), cancelled=_never, preset=PRESET):
    """Pack everything of a finished experiment that groups() names. Returns [(name or pack, reason)]
    of what could not be packed; empty means that all is packed.

    Can be stopped at any time (Cancelled) and started again. The caller makes sure that nothing
    writes to the experiment. A full disk ends it with the OSError.
    """
    directory, kept = Path(directory), []

    def attempt(what, action, *arguments):
        if cancelled():
            raise Cancelled
        try:
            return action(directory, *arguments)
        except (ValueError, OSError) as error:
            if getattr(error, 'errno', None) == errno.ENOSPC:
                raise
            kept.extend((name, str(error)) for name in what)

    if not (directory / FOLDER).is_dir() and not groups(loose_files(directory)):
        return kept
    with _alone(directory):
        _clean(directory)
        for pack in packs(directory):  # finish what an interrupted run began
            kept += (attempt([str(pack)], _remove_loose, pack, heavy, cancelled) or Removal([], [])).kept
        packed = index(directory).files
        taken = {_key(name) for name in packed}
        files = {name: status for name, status in loose_files(directory).items() if _key(name) not in taken}
        for names in groups(files, packed):
            good = [name for name in names if attempt([name], _readable, name)]
            pack = attempt(good, _write, good, None, heavy, cancelled, preset) if good else None
            if pack:
                kept += (attempt([str(pack)], _remove_loose, pack, heavy, cancelled) or Removal([], [])).kept
        if cancelled():
            raise Cancelled
    return kept


def main(arguments):
    own = Path(__file__).resolve()
    if not arguments and own.name == 'unpack.py' and own.parent.name == FOLDER:
        arguments = ['unpack', str(own.parent.parent)]
    if len(arguments) != 2 or arguments[0] not in ('list', 'verify', 'unpack', 'pack'):
        print(__doc__)
        return 2
    command, directory = arguments[0], Path(arguments[1])
    if not directory.is_dir() or command != 'pack' and not (directory / FOLDER).is_dir():
        print(f'{str(directory)!a} is not an experiment folder with packs.')
        return 1
    try:
        listing, problems = index(directory)
        if command == 'unpack':
            needed = sum(place.length for place in listing.values())
            if shutil.disk_usage(directory).free < needed + (64 << 20):
                print(f'Not enough free space: {needed / 1e6:.0f} MB needed. Nothing was changed.')
                return 1
            problems = unpack(directory)
        elif command == 'pack':
            problems = pack_experiment(directory)
        else:
            problems = problems + [(name, 'two packs hold different contents') for name in conflicts(directory)]
            broken = {pack for pack, _ in problems}
            for pack in packs(directory) if command == 'verify' else ():
                try:
                    verify(pack)
                except (PackError, OSError) as error:
                    if pack not in broken:
                        problems.append((pack, str(error)))
            if command == 'list':
                for name, place in listing.items():
                    print(f'{place.length:12} {place.sha256} {place.pack.name} {name!a}')
            print(f'{len(listing)} files in {len(packs(directory))} packs')
    except (PackError, OSError) as error:
        problems = [(directory, str(error))]
    for name, reason in problems:
        print(f'PROBLEM {str(name)!a}: {reason!a}')
    if not problems:
        print('OK')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
