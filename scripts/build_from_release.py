"""Build the EXE from this source tree and the parts of an installed release.

The engine hosts, Python runtime, fmsave and catalogue are taken unchanged from a release that has been
started once. They cannot be built here without the older game DLLs. Everything else comes from this tree.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import zipfile

from run import ROOT, runtime_sources

TARGET = 'x86_64-pc-windows-msvc'
KEPT = ('source/vendor/', 'source/tactics_ui/catalog.json')


def release_parts(release):
    """Files taken from the release: everything outside source/, and the KEPT entries."""
    for path in sorted(release.rglob('*')):
        name = path.relative_to(release).as_posix()
        if path.is_file() and '__pycache__' not in path.parts and name != '.ready' and (
                not name.startswith('source/') or name.startswith(KEPT)):
            yield name, path


def write_payload(release, payload):
    entries = dict(release_parts(release))
    for required in ('python/python.exe', 'engine/fm27_native/FM27Simulator.exe', KEPT[1]):
        if required not in entries:
            raise SystemExit(f'Not an installed release, {required} is missing: {release}')
    entries.update(('source/' + relative.as_posix(), path) for path, relative in runtime_sources())
    with zipfile.ZipFile(payload, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name in sorted(entries):
            archive.write(entries[name], name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release', required=True, type=Path,
                        help='A folder in data/FM27TacticsDesktop/releases of the FM27 installation')
    parser.add_argument('--output', required=True, type=Path, help='The EXE to write')
    parser.add_argument('--offline', action='store_true', help='Use cached Cargo dependencies')
    args = parser.parse_args()
    build = ROOT / 'build'
    build.mkdir(exist_ok=True)
    payload = build / 'payload.zip'
    write_payload(args.release.resolve(), payload)
    target = Path(os.environ.get('CARGO_TARGET_DIR', build / 'tauri-target')).resolve()
    cargo_home = Path(os.environ.get('CARGO_HOME', Path.home() / '.cargo')).resolve()
    # Keeps the folders of the building computer out of the EXE.
    flags = [f'--remap-path-prefix={cargo_home}=cargo', f'--remap-path-prefix={ROOT}=build']
    command = ['cargo', 'build', '--release', '--locked', '--target', TARGET, '--target-dir', str(target)]
    subprocess.run(command + ['--offline'] * args.offline, cwd=ROOT / 'tauri', check=True,
                   env={**os.environ, 'CARGO_ENCODED_RUSTFLAGS': '\x1f'.join(flags)})
    exe = args.output.resolve()
    exe.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(target / TARGET / 'release/fm27-tactics-lab.exe', exe)
    print(json.dumps({'file': exe.name, 'bytes': exe.stat().st_size,
                      'payload_sha256': hashlib.sha256(payload.read_bytes()).hexdigest(),
                      'sha256': hashlib.sha256(exe.read_bytes()).hexdigest()}, indent=2))


if __name__ == '__main__':
    main()
