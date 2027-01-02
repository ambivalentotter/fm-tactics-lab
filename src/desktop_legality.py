"""Whether the game's own screens can make or keep a tactic: one check for every tactic, whatever its origin.

The answer follows from the tactic and the game's rule tables only: the roles per place and line-up, and the
status of every player instruction per place, role and duty. The app ships the tables of the builds it knows.
An unknown build is asked once (see use_tables).

Status of an instruction: 0 can be set, 1 not available, 2 fixed off by the role, 3 fixed on by the role.
"""
import hashlib
import json
import os
import subprocess
import threading

import desktop_role_duty as role_duty

RULES = 1  # raised when a search under these rules would propose other tactics; saved with every experiment
# Not known yet: does the game keep a role when another player's move takes it off the list of that place?
# 'illegal' refuses such a tactic, 'note' lets it play and says so. This is the only place to change.
LOST_ROLE = 'illegal'
MARK_PLAYER, MARK_PLACE, NOBODY = 34, 35, 255
DUTIES = ('0', '2097152', '4194304', '8388608', '33554432', '67108864', '17179869184')
PHASES = ('有球阶段', '无球阶段')
PLAYED = 'played'  # see refuse()
PLACES = {'GK': '门将', 'DR': '右后卫', 'DL': '左后卫', 'DC': '中后卫', 'DCR': '右中卫', 'DCL': '左中卫', 'WBR': '右翼卫',
          'WBL': '左翼卫', 'DMC': '后腰', 'DMR': '右后腰', 'DML': '左后腰', 'MR': '右边前卫', 'ML': '左边前卫', 'MC': '中场',
          'MCR': '右中前卫', 'MCL': '左中前卫', 'AMR': '右边锋', 'AML': '左边锋', 'AMC': '前腰', 'AMCR': '右前腰',
          'AMCL': '左前腰', 'ST': '中锋', 'STR': '右前锋', 'STL': '左前锋'}


class IllegalTactic(ValueError):
    """Every reason why a tactic is refused. ``findings`` holds them as check() gives them."""

    def __init__(self, text, findings):
        super().__init__(text)
        self.findings = findings


def status(app, phase, position, role, duty, value):
    """The game's status of one instruction value at a place, as the table writes it."""
    row = app.CATALOG['pi_policies'].get(f'{phase}:{position}:{role}:{duty}', {}).get(app.CATALOG['pi_policy_version'])
    return row[value] if row and value < len(row) else '1'


def own_duty(phase, role, duty):
    """Whether the duty may stand beside the role. With the ball the game writes only the role's own, and the statuses
    depend on it. Older versions of this app wrote 0. Without the ball the statuses are the same for every duty."""
    return phase == 1 or duty in (role_duty.UNKNOWN, role_duty.of(role)) or role not in role_duty.DUTIES


def kept(app, phase, position, role, duty, value):
    """'legal' if the game offers the instruction here or the role fixes it on, 'note' if the game offers it only at
    other places, or None. An instruction that the role fixes off here is None."""
    here = status(app, phase, position, role, duty, value)
    return 'legal' if here in '03' else 'note' if here == '1' and elsewhere(app, phase, role, duty, value) else None


def elsewhere(app, phase, role, duty, value):
    """Whether the role has this instruction at any place, set by the user or fixed by the role."""
    return any(status(app, phase, position, role, duty, value) in '03' for position in app.POSITIONS)


def other_line_up(app, phase, position, role):
    """Whether the game offers the role at this place with another number of centre-backs or defensive midfielders."""
    return any(role in places[position][phase] for places in app.CATALOG['role_eligibility_context'].values())


def may_stay(app, phase, cell):
    """Whether a role that the line-up rules out may stay, by LOST_ROLE."""
    return LOST_ROLE == 'note' and other_line_up(app, phase, cell['position'], cell['role'])


def _one_of(value, allowed):
    """Membership for values from a file, which can be of any type. True is not 1 here."""
    return isinstance(value, (str, int)) and not isinstance(value, bool) and value in allowed


def _shown(value):
    return str(value)[:40]


def where(tactic, phase, slot):
    """The phase, place and player of a cell, in words. Nothing about the tactic is taken for granted."""
    place = tactic['phases'][phase][slot].get('position')
    text = f'{PHASES[phase]}，{PLACES[place] if _one_of(place, PLACES) else f"第 {slot + 1} 名球员"}'
    try:
        name = tactic['players'][tactic['lineup'][slot]]['name']
    except (IndexError, KeyError, TypeError):
        name = None
    return f'{text}（{_shown(name)}）' if name else text


def check(app, tactic, base=None, more=()):
    """Every rule a tactic breaks, and every note about it, in the order of the pitch.

    Each finding has ``level`` ('illegal' or 'note'), ``kind`` ('form': not a tactic of this game at all, 'rule', or
    'lost': see LOST_ROLE), ``phase`` and ``slot`` where they apply, and ``text``. ``tactic`` may come from a file
    written by hand, so nothing about it is taken for granted. ``base`` gives the duties a very old file leaves out.
    ``more``: (phase, slot, text) for what a reader found and the lab's form of a tactic cannot hold.
    """
    found = []

    def add(text, phase=None, slot=None, kind='rule', level='illegal'):
        at = where(tactic, phase, slot) if slot is not None else PHASES[phase] if phase is not None else ''
        found.append({'level': level, 'kind': kind, 'phase': phase, 'slot': slot, 'text': f'{at}：{text}' if at else text})

    if type(tactic.get('mentality')) is not int or not 1 <= tactic['mentality'] <= 7:
        add(f'未知比赛心态“{_shown(tactic.get("mentality"))}”', kind='form')
    chosen, instructions = {}, tactic.get('instructions')
    if not isinstance(instructions, dict):
        add('缺少球队指令', kind='form')
        instructions = None
    for group in app.GROUPS.values() if instructions is not None else ():
        value = instructions.get(str(group['id']))
        options = {option['id']: option for option in group['options']}
        if value is None and base is not None:
            value = base['instructions'][str(group['id'])]
        if _one_of(value, options):
            chosen[options[value]['native_bit']] = f'“{group["label"]}”的“{options[value]["label"]}”'
        else:
            add(f'球队指令“{group["label"]}”的选项未知', kind='form')
    for first, second in app.CATALOG['team_conflicting_bits']:
        if first in chosen and second in chosen:
            add(f'球队指令{chosen[first]}与{chosen[second]}不能同时使用')

    phases = tactic.get('phases')
    if not isinstance(phases, list) or len(phases) != 2:
        add('必须配置有球和无球阶段', kind='form')
        return found
    for phase, cells in enumerate(phases):
        if not isinstance(cells, list) or len(cells) != 11 or not all(isinstance(cell, dict) for cell in cells):
            add('每个阶段必须有11个位置', phase, kind='form')
            continue
        places = [cell.get('position') for cell in cells]
        keepers = places.count('GK')
        if keepers != 1:
            add(f'必须有且只有一名门将，现在有 {keepers} 名', phase, kind='form')
        elif places[0] != 'GK':
            add('门将必须是第一名球员', phase, kind='form')
        line = [cell for cell in cells if _one_of(cell.get('position'), app.POSITIONS)]
        for slot, cell in enumerate(cells):
            _check_cell(app, phase, slot, cell, cells, line, places,
                        base['phases'][phase][slot] if base is not None else None, add)
    for phase, slot, text in more:
        add(text, phase, slot, 'form')
    return found


def _check_cell(app, phase, slot, cell, cells, line, places, original, add):
    place, role = cell.get('position'), cell.get('role')

    def report(text, kind='rule', level='illegal'):
        add(text, phase, slot, kind, level)

    known_place = _one_of(place, app.POSITIONS)
    if not known_place:
        report(f'未知位置“{_shown(place)}”', 'form')
    elif place != 'GK' and place in places[:slot]:
        report('该位置已有另一名球员', 'form')
    known_role = _one_of(role, app.ROLES)
    if not known_role:
        report(f'未知角色“{_shown(role)}”', 'form')
    elif app.ROLES[role]['phase'] != phase:
        report(f'角色“{app.ROLES[role]["label"]}”属于另一阶段', 'form')
        known_role = False
    elif known_place and role not in app.role_options(line, phase, place):
        label = app.ROLES[role]['label']
        if other_line_up(app, phase, place, role):
            report(f'以现在的中后卫和后腰人数，游戏在此不提供角色“{label}”', 'lost', LOST_ROLE)
        else:
            report(f'游戏在此不提供角色“{label}”')
    duty = str(cell.get('duty', duty_of(role, original) if known_role else role_duty.UNKNOWN))
    if duty not in DUTIES:
        report(f'未知角色职责“{_shown(duty)}”', 'form')
    elif known_role and not own_duty(phase, role, duty):
        report(f'职责值“{duty}”不属于角色“{app.ROLES[role]["label"]}”')
        duty = role_duty.of(role)
    values = cell.get('instructions')
    for group in app.PIS.values():
        value = values.get(str(group['id'])) if isinstance(values, dict) else None
        if type(value) is not int or value not in [option['id'] for option in group['options']]:
            report(f'个人指令“{group["label"]}”的选项未知', 'form')
            continue
        if not value:
            continue
        label = next(option['label'] for option in group['options'] if option['id'] == value)
        if group['phase'] != phase:
            report(f'个人指令“{group["label"]}”属于另一阶段')
        elif known_place and known_role and duty in DUTIES:
            answer = kept(app, phase, place, role, duty, value)
            if answer == 'note':
                report(f'游戏只在其他位置提供个人指令“{group["label"]}”的“{label}”', level='note')
            elif answer is None:
                report(f'个人指令“{group["label"]}”的“{label}”不能用于角色“{app.ROLES[role]["label"]}”')
        if value == MARK_PLACE and not cell.get('target_position'):
            report('盯防指定位置时必须选择位置', 'form')
    target = cell.get('target_player')
    if type(target) is not int or not 0 <= target <= NOBODY:
        report('要盯防的球员不存在', 'form')
    if not _one_of(cell.get('target_position'), [0, *(row['mask'] for row in app.POSITIONS.values())]):
        report('要盯防的位置不存在', 'form')


def duty_of(role, original):
    """The duty of a cell that a file gives without one: that of the sample tactic while the role is the same."""
    return original['duty'] if original is not None and original['role'] == role else role_duty.of(role)


def refuse(named, forms_only=False, began=False):
    """Raise IllegalTactic with every problem of every tactic. ``named``: (name, findings of check()) per tactic.

    forms_only: for tactics that are only loaded or repaired; the match input is checked in full.
    began: for an experiment that began before this check. It may go on with a role that its search had kept
    while another player moved. PLAYED: only to read what has been played; then nothing is refused but a form that
    cannot be read.
    """
    lines, findings = [], []
    for name, found in named:
        bad = [row for row in found if row['level'] == 'illegal' and (row['kind'] == 'form' or not forms_only)
               and not (began and (row['kind'] == 'lost' or began == PLAYED and row['kind'] != 'form'))]
        if bad:
            lines += [f'战术“{name}”不符合游戏规则' if name else '战术不符合游戏规则', *(row['text'] for row in bad)]
            findings += bad
    if findings:
        raise IllegalTactic('\n'.join(lines), findings)


def name_of(tactic):
    return str(tactic.get('tactic_name') or tactic.get('name') or '')[:120]


def require(app, *scenarios, tested=0):
    """Check every tactic that would play: both teams and an opponent mix that is switched on.

    tested: the side of the user's own team, which judge() gives no exception."""
    named = []
    for scenario in scenarios:
        pool = scenario.get('away_tactic_pool') or {}
        named += [(name_of(team), (check if side == tested else judge)(app, team)) for side, team in enumerate(scenario['teams'])]
        if pool.get('enabled'):
            named += [(entry['name'], judge(app, entry['tactic'])) for entry in pool['entries']]
    refuse(named)


# ---- Opponents whose tactic the game made ----
#
# A computer club's tactic is read from the save or from the game's own presets. Whatever it holds, the game itself
# put it there and plays against it, so a finding says that our tables do not know something the game does, not that
# somebody broke a rule. Refusing it would only stop a season or a save run because of a club the user cannot change.
# It is a note that names the club and the finding. What is not a tactic the lab can hold at all ('form') is still
# refused, because another tactic would play in its place.
#
# The exception belongs to the exact tactic, by its hash. Only the readers of the save write the list (remember), so
# nothing in a request can claim it, and a tactic changed by a single value in the lab is judged like any other.

GAME_TACTICS = 'game_tactics.json'
GAME_TACTICS_LOCK = threading.Lock()


def fingerprint(tactic):
    """Everything the rules look at but the players to mark, which are put in again for every match."""
    cells = [[(cell['position'], cell['role'], str(cell.get('duty')), sorted((int(key), value) for key, value in cell['instructions'].items()))
              for cell in phase] for phase in tactic['phases']]
    return hashlib.sha256(json.dumps([tactic['mentality'], str(tactic.get('native_extra_team_bits')), cells,
                                      sorted((int(key), value) for key, value in tactic['instructions'].items())]).encode('utf8')).hexdigest()


def _game_tactics(app):
    path = app.RUNS.parent/'game_rules'/GAME_TACTICS
    try:
        return path, {mark for mark in json.loads(path.read_text(encoding='utf8')) if isinstance(mark, str)}
    except (OSError, ValueError, TypeError):
        return path, set()


def remember(app, tactic):
    """Note that the game made this tactic. For the readers of the save and the presets only. The list is kept, so
    that a run can be resumed or repeated later; it holds only tactics with a finding."""
    if not any(row['level'] == 'illegal' for row in check(app, tactic)):
        return
    with GAME_TACTICS_LOCK:
        path, known = _game_tactics(app)
        mark = fingerprint(tactic)
        if mark not in known:
            path.parent.mkdir(parents=True, exist_ok=True)
            pending = path.with_suffix('.pending')
            pending.write_text(json.dumps(sorted(known | {mark})), encoding='utf8')
            pending.replace(path)


def judge(app, tactic, base=None):
    """check(), but what an unchanged tactic of the game breaks is a note, marked ``theirs``."""
    found = check(app, tactic, base)
    bad = [row for row in found if row['level'] == 'illegal']
    if bad and not any(row['kind'] == 'form' for row in bad) and fingerprint(tactic) in _game_tactics(app)[1]:
        for row in bad:
            row.update(level='note', theirs=True)
    return found


def own_findings(app, tactic):
    """What require() refuses in the user's own team although judge() lets it pass: the unchanged tactic of a computer club."""
    passed = not any(row['level'] == 'illegal' for row in judge(app, tactic))
    return [row['text'] for row in check(app, tactic) if row['level'] == 'illegal'] if passed else []


def game_notes(app, named):
    """What a run says about its opponents: [{'name': club, 'notes': [...]}]. ``named``: (club, tactic)."""
    found = {}
    for name, tactic in named:
        for row in judge(app, tactic):
            if row.get('theirs') and row['text'] not in found.setdefault(name, []):
                found[name].append(row['text'])
    return [{'name': name, 'notes': texts} for name, texts in found.items() if texts]


def notes(app, tactic):
    return [row['text'] for row in check(app, tactic) if row['level'] == 'note']


def settable(app, tactic):
    """Whether the game's screens could set every single value of this tactic as it stands.

    The engine host has a check of its own that refuses anything else, also what the game keeps: an instruction
    the role fixes anyway, or one that is offered only at another place. It changes nothing in a match, so it is
    switched on where it agrees with check() and off for those tactics.
    """
    if app.team_conflicts(tactic['instructions']):
        return False
    for phase, cells in enumerate(tactic['phases']):
        for cell in cells:
            if cell['role'] not in app.role_options(cells, phase, cell['position']):
                return False
            if any(value and status(app, phase, cell['position'], cell['role'], cell['duty'], value) != '0'
                   for value in cell['instructions'].values()):
                return False
    return True


HOST_CHECK = 13  # the record that switches the host's own check on or off
RULES_RECORD = (62).to_bytes(4, 'little')  # the record with the version of the rules


def same_input(one, other):
    """Whether two engine inputs play the same match: equal in every byte but the switch of the host's check.

    Version 19 left the version of the rules out of an input in which the game prepares the home team."""
    def without_rules(config):
        records = [config[start:start + 20] for start in range(12, 12 + 20 * int.from_bytes(config[8:12], 'little'), 20)]
        kept = [record for record in records if record[:4] != RULES_RECORD]
        return config[:8] + len(kept).to_bytes(4, 'little') + b''.join(kept) + config[12 + 20 * len(records):], len(kept) < len(records)
    if one[:8] == other[:8] == b'FM27CFG2':
        (short_one, had_one), (short_other, had_other) = without_rules(one), without_rules(other)
        if had_one != had_other:
            one, other = short_one, short_other
    def plain(config):
        value, count = bytearray(config), int.from_bytes(config[8:12], 'little')
        for start in range(12, 12 + 20 * count, 20):
            if value[start:start + 4] == HOST_CHECK.to_bytes(4, 'little'):
                value[start + 16:start + 20] = bytes(4)
        return value
    return one == other or plain(one) == plain(other)


# ---- The tables of an unknown build ----

def use_tables(app, build, shipped, folder, ask=None):
    """Put the tables of the installed build into the catalogue; returns where they come from: 'shipped' with the
    app and made from this build, 'installed', read from this build, or 'unconfirmed', shipped but of another build.

    ``shipped``: the app's own tables. An unknown build is asked once through the host's --policy-audit, which
    plays no match; the answer is kept under the hash of its game_plugin.dll. If it gives none, the shipped
    tables stay in use.
    """
    tables, source = shipped, 'shipped'
    if build.get('can_simulate') and not build.get('original_build_verified'):
        path = folder/(build['actual_dll_sha256'] + '.json')
        try:
            tables = json.loads(path.read_text(encoding='utf8'))
            if set(tables) != set(shipped):
                raise ValueError('not a rules file')
        except (OSError, ValueError):
            tables = None
        if tables is None:
            try:
                tables = read_audit(app, (ask or ask_game)(app, folder), build['actual_dll_sha256'])
                pending = path.with_suffix('.pending')
                pending.write_text(json.dumps(tables), encoding='utf8')
                pending.replace(path)
            except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                tables = tables or shipped
        source = 'installed' if tables is not shipped else 'unconfirmed'
    app.CATALOG.update(tables)
    return source


def ask_game(app, folder):
    folder.mkdir(parents=True, exist_ok=True)
    output = folder/'audit.jsonl'
    output.unlink(missing_ok=True)
    try:
        result = subprocess.run([str(app.native_host()), '--policy-audit', '--output', str(output)], cwd=app.ROOT, env=os.environ.copy(),
                                capture_output=True, timeout=app.desktop_engine.CHECK_LIMIT, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if result.returncode:
            raise ValueError('the host could not read the rules')
        return [json.loads(line) for line in output.read_text(encoding='utf8').splitlines()]
    finally:
        output.unlink(missing_ok=True)


def read_audit(app, rows, build):
    """The host's answer in the form of the shipped tables. Raises ValueError if it is not complete."""
    if not any(row.get('event') == 'native_image_fingerprint' and row.get('sha256') == build for row in rows):
        raise ValueError('the rules are not those of the installed build')
    version = app.CATALOG['pi_policy_version']
    places = {row['mask']: row['id'] for row in app.POSITIONS.values()}
    roles = {(row['phase'], int(row['flags'])): row['id'] for row in app.ROLES.values()}
    policies, context = {}, {key: {place: [[], []] for place in app.POSITIONS}
                             for key in app.CATALOG['role_eligibility_context']}
    masks = {}
    for row in rows:
        if row.get('event') == 'pi_policy' and f'{row["version"]:08x}' == version:
            if len(row['statuses']) != 43 or set(row['statuses']) - set('0123'):
                raise ValueError('unknown instruction status')
            key = f'{row["phase"]}:{places[row["position"]]}:{roles[row["phase"], int(row["role"])]}:{row["duty"]}'
            policies[key] = {version: row['statuses']}
        elif row.get('event') == 'role_policy':
            key = f'{3 if row["cb"] >= 3 else 0}:{int(row["dm"] == 1)}', places[row['position']], row['phase']
            if masks.setdefault(key, row['mask']) != row['mask']:
                raise ValueError('the roles depend on the line-up in an unknown way')
    if set(policies) != set(app.CATALOG['pi_policies']) or len(masks) != len(context) * len(app.POSITIONS) * 2:
        raise ValueError('the rules are incomplete')
    for (key, place, phase), mask in masks.items():
        context[key][place][phase] = [role for (own, flag), role in roles.items() if own == phase and int(mask) & flag]
    return {'pi_policies': policies, 'role_eligibility_context': context}
