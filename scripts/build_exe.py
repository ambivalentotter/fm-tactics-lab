"""Build a unified Tauri executable using native adapters and CPython 3.12."""
import argparse
import hashlib
from importlib.metadata import distribution
import json
from pathlib import Path
import zipfile

from prepare_private import ASSETS
from build_native import check_host_build
from generate_profile import ADAPTERS, REQUIRED_ADAPTERS, adapter_built, adapter_paths
from run import ROOT, check_inputs, runtime_sources, stage_source
from shell import compile_shell, only_build, target_folder, write_exe, write_payload


def checked_dependency(package):
    dependency = distribution(package)
    pins = (ROOT / 'requirements.txt').read_text(encoding='utf8').splitlines()
    if f'{package}=={dependency.version}' not in pins:
        raise ValueError(f'Unexpected {package} {dependency.version}. Install the versions in requirements.txt.')
    return dependency


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python-home', required=True, type=Path,
                        help='Full CPython 3.12 x64 distribution containing Lib and DLLs')
    parser.add_argument('--offline', action='store_true', help='Use cached Cargo dependencies')
    parser.add_argument('--output', type=Path, help='Write a local build to this EXE path')
    args = parser.parse_args()
    engines = {}
    for platform in ADAPTERS:
        if platform not in REQUIRED_ADAPTERS and not adapter_built(platform):
            print('Optional adapter not built, skipping: ' + platform)
            continue
        check_inputs(platform)
        _, engines[platform] = adapter_paths(platform)
        check_host_build(platform, engines[platform] / 'fm27_native')
    python = args.python_home.resolve()
    for name in ['python.exe', 'python312.dll', 'python3.dll', 'vcruntime140.dll',
                 'vcruntime140_1.dll', 'LICENSE.txt', 'Lib', 'DLLs']:
        if not (python / name).exists():
            raise SystemExit('Missing Python runtime component: ' + name)
    build, dist = ROOT / 'build', ROOT / 'dist'
    build.mkdir(exist_ok=True)
    dist.mkdir(exist_ok=True)
    source = build / 'source'
    stage_source(source)
    library = build / 'python312.zip'
    with zipfile.ZipFile(library, 'w', zipfile.ZIP_DEFLATED) as archive:
        for path in (python / 'Lib').rglob('*.py'):
            relative = path.relative_to(python / 'Lib')
            if relative.parts[0] not in {'site-packages', 'ensurepip', 'idlelib', 'tkinter', 'turtledemo', 'test', 'lib2to3'}:
                archive.write(path, relative.as_posix())
    payload = build / 'payload.zip'
    # Use explicit source types and asset paths, never archive the working directory.
    sources = {'source/' + relative.as_posix(): source / relative for _, relative in runtime_sources()}
    parts = {'source/tactics_ui/catalog.json': ROOT / 'private/catalog.json'}
    # Keep the save reader and its licenses alongside the bundled Python runtime.
    for package, module in [('fmsave', 'fmsave'), ('backports-zstd', 'backports/zstd')]:
        dependency = checked_dependency(package)
        for entry in dependency.files:
            name = entry.as_posix()
            if '__pycache__' in entry.parts or entry.name in {'direct_url.json', 'uv_cache.json', 'REQUESTED', 'INSTALLER'}:
                continue
            if name.startswith(module + '/') or entry.parts[0].endswith('.dist-info'):
                parts['source/vendor/' + name] = Path(dependency.locate_file(entry))
    for name in ['python.exe', 'python312.dll', 'python3.dll', 'vcruntime140.dll', 'vcruntime140_1.dll', 'LICENSE.txt']:
        parts['python/' + name] = python / name
    for path in (python / 'DLLs').iterdir():
        if path.suffix.lower() in {'.pyd', '.dll'}:
            parts['python/DLLs/' + path.name] = path
    parts['python/python312.zip'] = library
    for name in ASSETS:
        parts['engine/' + name] = ROOT / 'private/engine' / name
    for platform, engine in engines.items():
        folder = 'engine/fm27_native' if platform == 'steam' else f'engine/fm27_native/{platform}'
        for name in ('FM27Simulator.exe', 'engine_compat_profile.json', 'adapter_version.json'):
            parts[f'{folder}/{name}'] = engine / 'fm27_native' / name
    target = target_folder()
    version = 'v1216'
    exe = args.output.resolve() if args.output else dist / f'FM27-Tactics-Lab-{version}.exe'
    with only_build(target):
        write_payload(payload, parts, sources, target)
        built = write_exe(compile_shell(target, args.offline), payload, exe)
    adapters = {platform: hashlib.sha256((engine / 'fm27_native/FM27Simulator.exe').read_bytes()).hexdigest()
                for platform, engine in engines.items()}
    manifest = {'version': version, **built, 'transport': 'stdio', 'native_adapters': adapters}
    receipt = exe.with_suffix('.build.json') if args.output else dist / 'private-build.json'
    receipt.write_text(json.dumps(manifest, indent=2), encoding='utf8')
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    main()
