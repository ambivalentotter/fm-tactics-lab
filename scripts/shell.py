"""The Rust shell of the EXE, and the payload that is put into it after compiling.

The shell knows nothing of the payload, so a build with changed pages, Python files or documents compiles
nothing. It is compiled from a copy in the target folder: a file there is replaced only when its content has
changed, so Cargo recompiles for a changed source and never for a new checkout or another worktree.
"""
import contextlib
import ctypes
from ctypes import wintypes
import hashlib
import json
import msvcrt
import os
from pathlib import Path
import subprocess
import time
import zipfile

from run import ROOT

TARGET = 'x86_64-pc-windows-msvc'
STAMP = (1980, 1, 1, 0, 0, 0)  # The same contents give the same payload, and the release folder its hash names.
RCDATA, AS_DATA = 10, 0x22  # RT_RCDATA; LOAD_LIBRARY_AS_DATAFILE | LOAD_LIBRARY_AS_IMAGE_RESOURCE


def target_folder():
    return Path(os.environ.get('CARGO_TARGET_DIR', ROOT / 'build/tauri-target')).resolve()


@contextlib.contextmanager
def only_build(target):
    """One build at a time in a target folder; the next one waits."""
    target.mkdir(parents=True, exist_ok=True)
    with open(target / 'build.lock', 'a+b') as lock:
        while True:
            try:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                time.sleep(1)
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def copy_sources(stage, root=ROOT):
    wanted = [path for path in (root / 'tauri').rglob('*') if path.is_file()
              and path.relative_to(root / 'tauri').parts[0] not in {'gen', 'target'}]
    wanted = {path.relative_to(root) for path in [*wanted, *(root / 'assets').glob('app-icon.*')]}
    for path in [path for path in stage.rglob('*') if path.is_file()]:
        name = path.relative_to(stage)
        if name not in wanted and name.parts[:2] != ('tauri', 'gen'):
            path.unlink()
    for name in wanted:
        content = (root / name).read_bytes()
        if not (stage / name).is_file() or (stage / name).read_bytes() != content:
            (stage / name).parent.mkdir(parents=True, exist_ok=True)
            (stage / name).write_bytes(content)
    # Tauri asks Cargo to watch this folder. While it is missing, every build counts as changed.
    (stage / 'tauri/capabilities').mkdir(exist_ok=True)


def compile_shell(target, offline):
    stage = target / 'shell'
    copy_sources(stage)
    cargo_home = Path(os.environ.get('CARGO_HOME', Path.home() / '.cargo')).resolve()
    # Keeps the folders of the building computer out of the EXE. No path of the checkout may be among the
    # flags: Cargo would compile every library again for each checkout.
    flags = [f'--remap-path-prefix={cargo_home}=cargo', f'--remap-path-prefix={target}=build']
    command = ['cargo', 'build', '--release', '--locked', '--target', TARGET, '--target-dir', str(target)]
    subprocess.run(command + ['--offline'] * offline, cwd=stage / 'tauri', check=True,
                   env={**os.environ, 'CARGO_ENCODED_RUSTFLAGS': '\x1f'.join(flags)})
    return target / TARGET / 'release/fm27-tactics-lab.exe'


def add(archive, name, content):
    entry = zipfile.ZipInfo(name, STAMP)
    entry.external_attr = 0o644 << 16
    archive.writestr(entry, content, zipfile.ZIP_DEFLATED, 9)


def write_payload(payload, parts, sources, cache):
    """parts change rarely: their packed form is kept in cache under the hash of their names and contents."""
    parts = {name: path.read_bytes() for name, path in sorted(parts.items())}
    sources = {name: path.read_bytes() for name, path in sorted(sources.items())}
    key = hashlib.sha256(json.dumps([[name, hashlib.sha256(content).hexdigest()]
                                     for name, content in parts.items()]).encode()).hexdigest()
    packed = cache / f'parts-{key}.zip'
    if not packed.is_file():
        for old in cache.glob('parts-*'):
            old.unlink()
        with zipfile.ZipFile(packed.with_suffix('.new'), 'w') as archive:
            for name, content in parts.items():
                add(archive, name, content)
        packed.with_suffix('.new').replace(packed)
    payload.write_bytes(packed.read_bytes())
    with zipfile.ZipFile(payload, 'a') as archive:
        for name, content in sources.items():
            add(archive, name, content)
    # Whatever came from the cache is compared with the files themselves.
    with zipfile.ZipFile(payload) as archive:
        if (archive.namelist() != [*parts, *sources]
                or any(archive.read(name) != content for name, content in [*parts.items(), *sources.items()])):
            packed.unlink()
            raise SystemExit('The payload does not hold the files it was made from. Build again.')


def kernel():
    library = ctypes.WinDLL('kernel32', use_last_error=True)
    for name, result, arguments in (
            ('BeginUpdateResourceW', wintypes.HANDLE, [wintypes.LPCWSTR, wintypes.BOOL]),
            ('UpdateResourceW', wintypes.BOOL, [wintypes.HANDLE, ctypes.c_void_p, wintypes.LPCWSTR, wintypes.WORD,
                                               ctypes.c_char_p, wintypes.DWORD]),
            ('EndUpdateResourceW', wintypes.BOOL, [wintypes.HANDLE, wintypes.BOOL]),
            ('LoadLibraryExW', wintypes.HMODULE, [wintypes.LPCWSTR, wintypes.HANDLE, wintypes.DWORD]),
            ('FindResourceW', wintypes.HANDLE, [wintypes.HMODULE, wintypes.LPCWSTR, ctypes.c_void_p]),
            ('SizeofResource', wintypes.DWORD, [wintypes.HMODULE, wintypes.HANDLE]),
            ('LoadResource', wintypes.HANDLE, [wintypes.HMODULE, wintypes.HANDLE]),
            ('LockResource', ctypes.c_void_p, [wintypes.HANDLE]),
            ('FreeLibrary', wintypes.BOOL, [wintypes.HMODULE])):
        function = getattr(library, name)
        function.restype, function.argtypes = result, arguments
    return library


def checked(value):
    if not value:
        raise ctypes.WinError(ctypes.get_last_error())
    return value


def read_payload(exe):
    library = kernel()
    module = checked(library.LoadLibraryExW(str(exe), None, AS_DATA))
    try:
        found = checked(library.FindResourceW(module, 'PAYLOAD', RCDATA))
        data = checked(library.LockResource(checked(library.LoadResource(module, found))))
        return ctypes.string_at(data, library.SizeofResource(module, found))
    finally:
        library.FreeLibrary(module)


def write_exe(shell, payload, exe):
    """The shell with the payload in it, read back before it gets its name."""
    content = payload.read_bytes()
    exe.parent.mkdir(parents=True, exist_ok=True)
    new = exe.with_name(exe.name + '.new')
    new.write_bytes(shell.read_bytes())
    library = kernel()
    update = checked(library.BeginUpdateResourceW(str(new), False))
    checked(library.UpdateResourceW(update, RCDATA, 'PAYLOAD', 0, content, len(content)))
    checked(library.EndUpdateResourceW(update, False))
    if read_payload(new) != content:
        raise SystemExit('The EXE does not hold the payload it was given.')
    new.replace(exe)
    return {'file': exe.name, 'bytes': exe.stat().st_size, 'payload_sha256': hashlib.sha256(content).hexdigest(),
            'sha256': hashlib.sha256(exe.read_bytes()).hexdigest()}
