"""Build the EXE from this source tree and the parts of an installed release.

The engine hosts, Python runtime, fmsave and catalogue are taken unchanged from a release that has been
started once. They cannot be built here without the older game DLLs. Everything else comes from this tree.
"""
import argparse
import json
from pathlib import Path

from run import ROOT, runtime_sources
from shell import compile_shell, only_build, target_folder, write_exe, write_payload

KEPT = ('source/vendor/', 'source/tactics_ui/catalog.json')


def release_parts(release):
    """Files taken from the release: everything outside source/, and the KEPT entries."""
    for path in sorted(release.rglob('*')):
        name = path.relative_to(release).as_posix()
        if path.is_file() and '__pycache__' not in path.parts and name != '.ready' and (
                not name.startswith('source/') or name.startswith(KEPT)):
            yield name, path


def payload_files(release):
    parts = dict(release_parts(release))
    for required in ('python/python.exe', 'engine/fm27_native/FM27Simulator.exe', KEPT[1]):
        if required not in parts:
            raise SystemExit(f'Not an installed release, {required} is missing: {release}')
    sources = {'source/' + relative.as_posix(): path for path, relative in runtime_sources()}
    return {name: path for name, path in parts.items() if name not in sources}, sources


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release', required=True, type=Path,
                        help='A folder in data/FM27TacticsDesktop/releases of the FM27 installation')
    parser.add_argument('--output', required=True, type=Path, help='The EXE to write')
    parser.add_argument('--offline', action='store_true', help='Use cached Cargo dependencies')
    args = parser.parse_args()
    target, payload = target_folder(), ROOT / 'build/payload.zip'
    payload.parent.mkdir(exist_ok=True)
    with only_build(target):
        write_payload(payload, *payload_files(args.release.resolve()), target)
        print(json.dumps(write_exe(compile_shell(target, args.offline), payload, args.output.resolve()), indent=2))


if __name__ == '__main__':
    main()
