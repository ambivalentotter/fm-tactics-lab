"""All set pieces of a team in one FMF file, as the game's set piece screen saves and loads them.

The file holds the routines of the ten types one after another: a count, then each routine in the format of a single
routine. It names no players, so takers, captains and the order of players per set-piece role are not part of it.
"""
import base64
import copy
import struct

import fm27_fmf
import fm27_setpieces as setpieces

HANDLER = 'SET_PIECE_ROUTINE_COLLECTION_TYPE_HANDLER'
EXTENSION = '.sprc'
# The only version of this format that has been checked, with a file the game saved.
CONTENT = b'\x03\x01rps.'+struct.pack('<H', 61)
DAMAGED = '定位球文件的内容不完整或已损坏，未改动当前配置。'


def decode(content):
    """{type: routines} of the content of a file. Anything unexpected is refused, so nothing is left out silently."""
    if content[:6] != CONTENT[:6]:
        raise ValueError('此文件不是整套定位球。')
    if content[:len(CONTENT)] != CONTENT:
        raise ValueError('此文件的定位球格式版本尚不支持，未改动当前配置。')
    at = len(CONTENT)

    def take(size):
        nonlocal at
        if at+size > len(content):
            raise ValueError(DAMAGED)
        value = content[at:at+size]
        at += size
        return value

    def byte():
        return take(1)[0]

    def number():
        return struct.unpack('<I', take(4))[0]

    def routine(kind):
        extra = list(take(3)) if kind == 9 else None
        # A type without a delivery setting has no byte for it.
        sample = setpieces.DEFAULTS[0]['routines'][str(kind)][0]
        swing = byte() if sample['swing'] != 255 else 255
        strategy = byte() if sample['strategy'] != 255 else 255
        groups = []
        for group in range(8):
            if byte() != group:
                raise ValueError(DAMAGED)
            groups.append(list(take(byte())))
        priority = list(take(byte()))
        backups = [[0]*len(group) for group in groups]
        for _ in range(byte()):
            group, place, task = take(3)
            if group >= 8 or place >= len(backups[group]):
                raise ValueError(DAMAGED)
            backups[group][place] = task
        try:
            name = take(number()).decode('utf8')
        except UnicodeDecodeError:
            raise ValueError(DAMAGED) from None
        frequency = byte()
        take(4)  # The name of the game's preset a routine started from. It has no effect on a match.
        row = dict(name=name, frequency=frequency, strategy=strategy, swing=swing, groups=groups, backups=backups,
                   priority=priority, opaque_flags=byte())
        if extra and any(extra):
            row['throw_in_variant_bytes'] = extra
        return row

    routines = {}
    for kind in range(10):
        count = number()
        if count > 3:
            raise ValueError(DAMAGED)
        routines[str(kind)] = [routine(kind) for _ in range(count)]
    if at != len(content):
        raise ValueError(DAMAGED)
    return routines


def encode(routines):
    content = bytearray(CONTENT)
    for kind in range(10):
        rows = routines[str(kind)]
        content += struct.pack('<I', len(rows))
        for row in rows:
            if kind == 9:
                content += bytes(row.get('throw_in_variant_bytes', (0, 0, 0)))
            content += fm27_fmf.routine_bytes(row)
    return bytes(content)


def read(app, payload):
    """The routines in a file, opened by the game's own archive reader."""
    if not app.ENGINE_COMPATIBILITY.get('can_simulate'):
        raise ValueError('定位球套路只能由比赛引擎读取，请设置游戏目录并检查诊断。')
    handler, content = app.read_fmf_content(payload)
    if handler == 'TACTICS_TYPE_HANDLER':
        raise ValueError('这是比赛战术，不含定位球。请用球队的“导入 FMF”载入。')
    if handler in [name+'_ROUTINE_TYPE_HANDLER' for name in fm27_fmf.SP_HANDLERS]:
        raise ValueError('此文件只有一套定位球套路。请选择对应的比赛情形，再用“导入本定位球 FMF / JSON”。')
    if handler != HANDLER:
        raise ValueError('此文件不是整套定位球。')
    return decode(content)


def load(app, data):
    """What a file would change for one team. Nothing is changed here: the page applies ``routines`` after a yes."""
    side = app.integer(data['side'], 0, 1, '球队')
    team = app.validate_scenario(data['scenario'])['teams'][side]
    found = read(app, app.fmf_payload(data))
    current = team['setpieces']
    routines, types, missing = {}, [], []
    for kind, label in enumerate(setpieces.TYPE_NAMES):
        key = str(kind)
        rows = found[key]
        if not rows:
            missing.append(kind)
            continue
        for place, row in enumerate(rows):
            row['name'] = row['name'].strip() or f'{label} {place+1}'
        changed = copy.deepcopy(current)
        changed['routines'][key] = rows
        try:
            routines[key] = setpieces.normalize(changed, side, len(team['players']))['routines'][key]
        except ValueError as error:
            raise ValueError(f'文件中的{label}无法导入：{error}') from None
        types.append({'type': kind, 'before': [row['name'] for row in current['routines'][key]],
                      'after': [row['name'] for row in routines[key]], 'same': routines[key] == current['routines'][key]})
    if not routines:
        raise ValueError('此文件不含任何定位球套路，未改动当前配置。')
    return {'routines': routines, 'types': types, 'missing': missing}


def save(app, data):
    """All routines of one team as a file, returned only when it reads back to the same routines."""
    side = app.integer(data['side'], 0, 1, '球队')
    team = app.validate_scenario(data['scenario'])['teams'][side]
    title = str(data.get('name') or team.get('tactic_name') or team['name'] or '')[:100]
    title = ''.join(c for c in title if c not in '\\/:*?"<>|' and ord(c) >= 32).strip(' .') or '定位球'
    routines = team['setpieces']['routines']
    payload = fm27_fmf.archive(title, EXTENSION, encode(routines), HANDLER)
    if read(app, payload) != routines:
        raise ValueError('定位球导出回读不一致，未下载')
    return {'filename': title+'.fmf', 'file_base64': base64.b64encode(payload).decode(),
            'report': {'notice': '整套定位球已写入并回读核对，不含主罚人和球员顺序。'}}
