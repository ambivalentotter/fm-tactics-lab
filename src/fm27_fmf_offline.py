"""Match tactics in FMF files without the game's engine, for instance right after an update of the game.

``read_tactic`` takes a file apart and returns the record the engine's own reader gives; SaveLibrary.apply_plan
turns either of them into a tactic. ``write_tactic`` makes a file, but no such file has been opened by the game yet.
"""
import struct

import fm27_fmf

# The first six bytes: as this app and the game's exchange files are stored, and as the game encrypts its own.
OPEN_ARCHIVE = bytes.fromhex('0201666d662e')
GAME_ARCHIVE = bytes.fromhex('02016166652e')
# Set this once files written here have passed the game's own reader in every field.
WRITTEN_FILES_CHECKED_BY_GAME = False

PLAN_HEAD = bytes.fromhex('2244001b02000101')
SLOT_HEAD = b'D\x00\x02'
SLOT_MIDDLE = b'\x00\x01\x01'
ENTRY_MIDDLE = b'\x02\x02\x02'
TEAM_HEAD, TEAM_MIDDLE, TEAM_END = b'\x04\x02', b'\x07\x02\x03', b'\xff'
NO_STYLE = b'LLUN'
TEAM_BITS = 96
# The game writes values here whose meaning is not known.
TAIL = bytes.fromhex('01'+'00'*12+'01'+'00'*190)
UNREADABLE = '此文件含有离线无法读取的内容。请设置游戏目录并启动游戏平台后再导入。'


class _Reader:
    def __init__(self, raw):
        self.raw, self.at = raw, 0

    def take(self, size):
        end = self.at+size
        if end > len(self.raw):
            raise ValueError(UNREADABLE)
        value = self.raw[self.at:end]
        self.at = end
        return value

    def number(self, size):
        return int.from_bytes(self.take(size), 'little')

    def expect(self, value):
        if self.take(len(value)) != value:
            raise ValueError(UNREADABLE)

    def text(self):
        size = self.number(4)
        if size > 4096:
            raise ValueError(UNREADABLE)
        try:
            return self.take(size).decode('utf8')
        except UnicodeDecodeError:
            raise ValueError(UNREADABLE) from None


def decode_plan(raw, role_mask):
    """(name, record) of a plan. Anything that is not exactly as expected is refused: nothing is dropped silently."""
    data = _Reader(raw)
    data.expect(PLAN_HEAD)
    name = data.text()
    data.expect(bytes(12))
    data.expect(TEAM_HEAD)
    mentality = data.number(1)
    data.expect(TEAM_MIDDLE)
    bits = data.take(TEAM_BITS//8)
    data.expect(TEAM_END)
    data.text()
    data.expect(NO_STYLE)
    if not 1 <= mentality <= 7:
        raise ValueError(UNREADABLE)
    phases, mapping = ([], []), []
    for block in range(22):
        phase = block % 2
        data.expect(SLOT_HEAD)
        position = data.number(4)
        data.expect(SLOT_MIDDLE)
        entries = {}
        for _ in range(data.number(4)):
            # Instructions are kept for each role the slot has had.
            role = data.number(8)
            data.expect(ENTRY_MIDDLE)
            entries[role] = data.number(8), data.number(1), data.number(4)
        data.expect(bytes(4))
        role = data.number(8)
        instructions, player, target = entries.get(role & role_mask, (0, 255, 0))
        phases[phase].append(dict(position=position, role_flags=str(role), pi_flags=str(instructions),
                                  target_player=player, target_position=target))
        if phase:
            # Which of the out-of-possession blocks belongs to the player at this place.
            mapping.append(data.number(1))
    if len(data.raw)-data.at != len(TAIL):
        raise ValueError(UNREADABLE)
    return name, dict(team_bits=bits.ljust(16, b'\0').hex(), mentality=mentality, mapping=mapping, phases=list(phases),
                      consumed=len(raw), size=len(raw))


def read_tactic(payload, role_mask):
    """(name, record) of a file that needs no engine."""
    if payload[:6] == GAME_ARCHIVE:
        raise ValueError('此战术由游戏保存，只有比赛引擎能打开。请设置游戏目录并启动游戏平台后再导入。')
    return decode_plan(fm27_fmf.tactics_plan(payload), role_mask)


def encode_plan(app, team, title):
    """A plan with the tactic of a checked team, or ValueError when the format cannot hold it."""
    bits = int(team['native_extra_team_bits'])
    for group, option in team['instructions'].items():
        found = next(o for o in app.GROUPS[int(group)]['options'] if o['id'] == option)
        if found['native_bit']:
            bits |= 1 << found['native_bit']
    if bits >> TEAM_BITS:
        raise ValueError('此战术含有无法离线写入的球队指令，请在比赛引擎可用时导出。')
    name = title.encode('utf8')
    plan = bytearray(PLAN_HEAD+struct.pack('<I', len(name))+name+bytes(12))
    plan += TEAM_HEAD+bytes([team['mentality']])+TEAM_MIDDLE+bits.to_bytes(TEAM_BITS//8, 'little')+TEAM_END+bytes(4)+NO_STYLE
    for slot in range(11):
        for phase in range(2):
            cell = team['phases'][phase][slot]
            role, duty = int(app.ROLES[cell['role']]['flags']), int(cell['duty'])
            if not duty:
                raise ValueError('此战术有角色缺少职责，无法离线写入。')
            instructions = sum(1 << option for option in cell['instructions'].values() if option)
            plan += SLOT_HEAD+struct.pack('<I', app.POSITIONS[cell['position']]['mask'])+SLOT_MIDDLE+struct.pack('<I', 1)
            plan += struct.pack('<Q', role)+ENTRY_MIDDLE
            plan += struct.pack('<QBI', instructions, cell['target_player'], cell['target_position'])
            plan += bytes(4)+struct.pack('<Q', role | duty)
            if phase:
                plan.append(slot)
    return bytes(plan)+TAIL


def write_tactic(app, team, title):
    return fm27_fmf.tactics_archive(encode_plan(app, team, title), title)
