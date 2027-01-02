"""Actual local engine identity, static compatibility and stable batch inputs."""
import ctypes
from ctypes import wintypes
import hashlib
import json
import msvcrt
import os
from pathlib import Path
import subprocess
import threading
import time
from xml.etree import ElementTree

LEASES = []
# An engine reads the whole game library before it starts. Beside running matches that took more than half a minute,
# so only a wait that no working engine reaches counts as a fault.
CHECK_LIMIT = 600
CHECK_TRIES = 3  # an engine that crashed, or gave no answer in that time, is asked again
CHECK_WAIT = 2.  # seconds before that, doubled each time
PATIENCE = 10  # seconds a start waits for the check; after that it goes on and the check runs behind it
CHECK = None
NATIVE_ADAPTER_VARIANTS = {'steam_27_2_1': 'steam', 'steam_27_2_0': 'steam', 'steam_27_1_1': 'steam',
                           'epic_27_1': 'epic', 'epic': 'epic', 'xbox_27_1_1': 'xbox'}


def close_leases():
    for stream in LEASES:
        stream.close()
    LEASES.clear()


def require_available(status):
    if not status.get('can_simulate'):
        raise ValueError('暂不能模拟：'+status.get('message','请设置游戏目录并检查诊断'))


def crashed(returncode):
    """Whether the host was ended from outside or by a fault: its own codes, each with a reason, are 2 to 255."""
    return returncode == 1 or not 0 <= returncode <= 255


def ask_image(command, env):
    """(exit code, rows, error text) of the host's check of a game library. TimeoutExpired if it never answers.

    What it says about the library is final. Without a word about it, it failed for another reason, such as
    a full computer, and is asked again."""
    for attempt in range(1, CHECK_TRIES + 1):
        try:
            checked = subprocess.run(command, env=env, capture_output=True, timeout=CHECK_LIMIT,
                                     creationflags=subprocess.CREATE_NO_WINDOW)
            rows = []
            for line in checked.stdout.decode('utf8', errors='replace').splitlines():
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    pass
            answer = checked.returncode, rows, checked.stderr.decode('utf8', errors='replace')[:2000]
            told = next((row for row in rows if row.get('event') == 'native_engine_compatibility'), None)
            if told and (checked.returncode == 0 or not (told.get('compatible') or told.get('trial_allowed'))):
                return answer
        except subprocess.TimeoutExpired:
            if attempt == CHECK_TRIES:
                raise
        except OSError as error:
            answer = None, [], str(error)
        if attempt < CHECK_TRIES:
            time.sleep(CHECK_WAIT * 2 ** (attempt - 1))
    return answer


def readable_rows(path):
    """The whole rows of an engine log that may be missing, damaged or still being written."""
    rows=[]
    try:lines=Path(path).read_text(encoding='utf8',errors='replace').splitlines()
    except OSError:return rows
    for line in lines:
        try:row=json.loads(line)
        except ValueError:continue
        if isinstance(row,dict)and'event'in row:rows.append(row)
    return rows


def activation_failure(returncode, rows):
    """(kind, message) when the game platform did not let the host start (exit code 82), else None.

    ``no_steam``: the engine says itself that it found no running Steam. ``pending``: the platform had not
    answered in time, so another start can succeed. ``other``: the host gave no reason."""
    if returncode != 82:
        return None
    if any(row.get('event') == 'native_debug_text'
           and 'did not locate a running instance of Steam' in str(row.get('text', '')) for row in rows):
        return 'no_steam', '比赛引擎未连接到 Steam。请在同一 Windows 用户下启动 Steam，并登录拥有 FM27 的账号。'
    if any(row.get('event') == 'activation_still_pending' for row in rows):
        return 'pending', '游戏平台未及时确认 FM27 的授权。请确认游戏平台已启动，并已登录拥有 FM27 的账号。'
    return 'other', '比赛引擎未能通过游戏平台激活 FM27。请启动游戏平台，并登录拥有 FM27 的账号。'


def require_activation(returncode, path):
    """Say why the host could not start, for a single file or save that is read or written."""
    failure = activation_failure(returncode, readable_rows(path))
    if failure:
        raise ValueError(failure[1]+'处理后请重试。')


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def remembered_sha(path):
    """sha(path), read again only when the file's size or time has changed since it was last hashed.

    The game's files are several hundred megabytes and were read in full at every start. The record
    is kept in the app's data folder; a record that cannot be read or written only costs the time.
    """
    folder = os.environ.get('FM27_DESKTOP_DATA')
    if not folder:
        return sha(path)
    record, key, stat = Path(folder)/'engine_file_hashes.json', str(Path(path).resolve()), Path(path).stat()
    try:
        known = json.loads(record.read_text(encoding='utf8'))
        if not isinstance(known, dict):
            known = {}
    except (OSError, ValueError):
        known = {}
    entry = known.get(key)
    if (isinstance(entry, list) and len(entry) == 3 and entry[:2] == [stat.st_size, stat.st_mtime_ns]
            and isinstance(entry[2], str) and len(entry[2]) == 64):
        return entry[2]
    digest = sha(path)
    known[key] = [stat.st_size, stat.st_mtime_ns, digest]
    try:
        pending = record.with_name(record.name+'.pending')
        pending.write_text(json.dumps(known, indent=1, sort_keys=True), encoding='utf8')
        pending.replace(record)
    except OSError:
        pass
    return digest


def adapter_for(native, dll_sha256):
    # This observed Steam 27.1.1 build uses the same layout. Native preflight still runs.
    if dll_sha256 == '9a9a68c2fa0a6709fa9a47e97d9d83beba0021be7bf07af5e0f265603e1d6d11':
        candidate = native / 'steam_27_1_1'
        if (candidate / 'engine_compat_profile.json').is_file():
            return 'steam', candidate
    for variant, platform in NATIVE_ADAPTER_VARIANTS.items():
        adapter = native/variant
        if reference_matches(adapter, dll_sha256):
            return platform, adapter
    if reference_matches(native, dll_sha256):
        profile = json.loads((native/'engine_compat_profile.json').read_text(encoding='utf8'))
        layout = profile.get('native_layout')
        if layout in NATIVE_ADAPTER_VARIANTS:
            return NATIVE_ADAPTER_VARIANTS[layout], native
    return 'steam', native


def reference_matches(adapter, dll_sha256):
    profile = adapter/'engine_compat_profile.json'
    return profile.is_file() and json.loads(profile.read_text(encoding='utf8'))['reference_sha256'] == dll_sha256


def xbox_installation(game, plugins):
    manifest = game / 'MicrosoftGame.config'
    if manifest.is_file():
        try:
            identities = ElementTree.parse(manifest).getroot().iter()
            if any(entry.tag.rsplit('}', 1)[-1] == 'Identity'
                   and entry.get('Name') == 'SportsInteractive.FootballManager27' for entry in identities):
                return True
        except (OSError, ElementTree.ParseError):
            pass
    return (plugins / 'PlayFabMultiplayerGDK.dll').is_file() and (plugins / 'XCurl.dll').is_file()


def host_for(root, status):
    native = root/'fm27_native'
    variant = status.get('adapter_variant', status.get('adapter'))
    if NATIVE_ADAPTER_VARIANTS.get(variant) == status.get('adapter') and variant is not None:
        native = native/variant
    return native/'FM27Simulator.exe'


def lease(path):
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    handle = kernel.CreateFileW(str(path), 0x80000000, 1, None, 3, 0x80, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        stream = open(msvcrt.open_osfhandle(handle, 0), 'rb')
    except BaseException:
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.CloseHandle(handle)
        raise
    LEASES.append(stream)


class Check(threading.Thread):
    """One check of an installation, which the caller need not wait for."""
    def __init__(self, root, installation):
        super().__init__(name='fm27-engine-check', daemon=True)
        self.root, self.installation, self.known, self.status, self.error = root, installation, {}, None, None
        self.start()

    def run(self):
        try:
            self.status = checked(self.root, self.installation, self.known.update)
        except BaseException as error:
            self.error = error

    def result(self, patience=None):
        self.join(patience)
        if self.is_alive():
            return {**self.known, 'compatible': False, 'can_simulate': False, 'reason': 'checking', 'message': '正在检查比赛引擎'}
        if self.error:
            raise self.error
        return self.status


def initialize(root, installation=None):
    """The state of the engine. ``reason`` is ``checking`` if that takes longer; ``settled`` then waits for it."""
    global CHECK
    if CHECK is None or not CHECK.is_alive():
        CHECK = Check(root, installation)
    elif installation is not None and str(installation) != str(CHECK.installation or os.environ.get('FM27_GAME_ROOT')):
        raise ValueError('正在检查比赛引擎')    # its answer is for the other folder
    return CHECK.result(PATIENCE)


def settled():
    """The state after the check that is running, or after the last one."""
    return CHECK and CHECK.result()


def checked(root, installation, known):
    status = check_installation(root, installation, known)
    if not status['can_simulate'] and status['reason'] != 'check_timed_out' and os.environ.get('FM27_DESKTOP_DATA'):
        # A store may put a changed file in place with the old size and time. The next check reads every file again.
        try:
            (Path(os.environ['FM27_DESKTOP_DATA'])/'engine_file_hashes.json').unlink(missing_ok=True)
        except OSError:
            pass
    return status


def check_installation(root, installation=None, known=lambda status: None):
    close_leases()
    os.environ.pop('FM27_EXPECTED_DLL_SHA256', None)
    if installation is not None:
        os.environ['FM27_GAME_ROOT'] = str(installation)
    native = root / 'fm27_native'
    game = Path(os.environ['FM27_GAME_ROOT']) if os.environ.get('FM27_GAME_ROOT') else native
    if (os.environ.get('FM27_GAME_ROOT')
            and not (game/'fm_Data/Plugins/x86_64/game_plugin.dll').is_file()
            and (game/'Content/fm_Data/Plugins/x86_64/game_plugin.dll').is_file()):
        game = game / 'Content'
        os.environ['FM27_GAME_ROOT'] = str(game)
    plugins = game / 'fm_Data/Plugins/x86_64' if os.environ.get('FM27_GAME_ROOT') else native/'libs'
    dll = plugins/'game_plugin.dll' if os.environ.get('FM27_GAME_ROOT') else native/'game_plugin.dll'
    files = {'game_plugin.dll':dll, 'icudt65l.dat':game/'icudt65l.dat',
             'shared/data/simatch.fmf':game/'shared/data/simatch.fmf',
             'shared/data/simatchshared.fmf':game/'shared/data/simatchshared.fmf'}
    is_xbox = dll.is_file() and xbox_installation(game, plugins)
    dll_names = (['icuuc65.dll','icuin65.dll','icudt65.dll','PlayFabMultiplayerGDK.dll',
                  'Party.dll','libHttpClient.GDK.dll','XCurl.dll']
                 if is_xbox else
                 ['icuuc65.dll','icuin65.dll','icudt65.dll','EOSSDK-Win64-Shipping.dll',
                  'PartyWin.dll','PlayFabMultiplayerWin.dll','steam_api64.dll'])
    for name in dll_names:
        files['libs/'+name] = plugins/name
    status={'policy':'graded-adapter-compatibility-v2','compatible':False,'can_simulate':False,
            'disposition':'blocked','selected_game_root':str(game.resolve()),
            'actual_dll_sha256':None,'resource_fingerprint':None,
            'whole_file_sha_is_admission_gate':False,'whole_engine_behavior_equivalence_proven':False}
    try:
        if is_xbox:
            xbox_sha = remembered_sha(dll)
            xbox_platform, _ = adapter_for(native, xbox_sha)
            if xbox_platform != 'xbox':
                return {**status, 'adapter':'xbox_pc', 'actual_dll_sha256':xbox_sha,
                        'reason':'xbox_build_unverified',
                        'message':'已识别 Xbox PC／Game Pass 安装。当前构建尚未通过原生比赛验证，请运行 XGP 诊断并提供日志。'}
        missing=[name for name,path in files.items() if not path.is_file()]
        if missing:
            return {**status,'reason':'missing_resources','missing_files':missing,
                    'message':'请选择完整的游戏安装目录；缺少：'+', '.join(missing)}
        for path in files.values():
            lease(path)
        actual = remembered_sha(dll)
        platform, adapter = adapter_for(native, actual)
        status.update(adapter=platform, actual_dll_sha256=actual,
                      whole_file_sha_is_admission_gate=platform in ('epic', 'xbox'))
        if adapter != native:
            status['adapter_variant'] = adapter.name
        profile = json.loads((adapter/'engine_compat_profile.json').read_text(encoding='utf8'))
        version_file = adapter/'adapter_version.json'
        adapter_version = json.loads(version_file.read_text(encoding='utf8')) if version_file.is_file() else {}
        status.update(adapter_version=adapter_version.get('version'), reference_dll_sha256=profile['reference_sha256'])
        if adapter_version.get('tactic_version'):
            status['tactic_version'] = adapter_version['tactic_version']
        executable = adapter/'FM27Simulator.exe'
        env = os.environ.copy()
        env['FM27_EXPECTED_DLL_SHA256'] = actual
        known(status)
        try:
            exit_code, rows, diagnostic_error = ask_image([str(executable),'--check-image',str(dll)], env)
        except subprocess.TimeoutExpired as error:
            close_leases()
            return {**status,'reason':'check_timed_out','diagnostic_error':str(error),
                    'message':f'比赛引擎检查在 {CHECK_LIMIT//60} 分钟后仍未完成'}
        validation = next((r for r in rows if r.get('event')=='native_engine_compatibility'),None)
        if validation and not (validation.get('compatible') or validation.get('trial_allowed')):
            close_leases()
            return {**status,'reason':validation.get('reason'),'diagnostics':rows,
                    'message':'关键接口或布局不匹配：'+str(validation.get('reason'))+'，位置 '+hex(validation.get('rva',0))}
        if exit_code != 0 or not validation or (platform in ('epic', 'xbox') and not validation.get('compatible')):
            close_leases()
            return {**status,'reason':'preflight_failed','diagnostics':rows,
                    'diagnostic_error':diagnostic_error,'preflight_exit_code':exit_code,
                    'message':'引擎未通过原生检查，请查看诊断信息。'}
        entries = [{'path':name,'sha256':actual if name=='game_plugin.dll' else remembered_sha(path)} for name,path in sorted(files.items())]
        fingerprint = hashlib.sha256(json.dumps(entries,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        os.environ['FM27_EXPECTED_DLL_SHA256'] = actual
        verified=bool(validation.get('compatible'))
        return {**status,'profile':validation.get('profile'),
                'compatible':verified,'can_simulate':True,'trial_allowed':not verified,
                'disposition':'verified' if verified else 'unverified',
                'reason':validation.get('reason'),
                'message':'引擎关键接口检查通过' if verified else '此版本尚未验证，可试运行；每场仍须通过原生完赛、比分和统计校验。',
                'diagnostics':rows,'diagnostic_error':diagnostic_error,
                'match_importance_available':any(
                    row.get('event')=='native_match_importance_capability' and row.get('supported') is True
                    for row in rows),
                'resource_fingerprint':fingerprint,
                'original_build_verified':actual==profile['reference_sha256'],
                'files':entries,'whole_engine_behavior_equivalence_proven':False}
    except (OSError,ValueError,KeyError) as error:
        close_leases()
        return {**status,'reason':'resource_access_failed','message':'无法读取游戏资源：'+str(error)}
