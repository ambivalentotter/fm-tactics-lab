"""Names that tell tactics apart which share one.

A tactic keeps the name it was saved with. Where that says too little, a label adds a few words to be shown after it:

- Several tactics with one name: the one that was there first keeps the bare name. Every other one says what
  sets it apart from that one: the formation if it differs, else the one to three most telling changes, else the date.
- A tactic that Find best tactic found says which tactic it came from and what was changed.

Equal content under equal names is one tactic. A label stays as it was given when more tactics come. All texts exist in Chinese
('zh') and English ('en'), each short for a table and in full for hovering.
"""
import hashlib
import itertools
import json
import re
import threading
import time
from pathlib import Path

VERSION = 1
SHORT = {'zh': 24, 'en': 46}  # letters of the changes named in a table
MOST = 3  # changes named in a table
FILE = 'tactic-names.json'
ORIGINAL = 26  # letters of the original's name in a table

# What a tactic is ---------------------------------------------------------------


def content(tactic):
    """What a team or a saved tactic plays, without its name, players and set pieces.

    ``own_opposition`` stands for opposition instructions other than the standard ones, which only an experiment has: see played().
    """
    return {'mentality': int(tactic['mentality']), 'opposition': tactic.get('own_opposition', ''),
            'team': {str(key): int(value) for key, value in sorted(tactic['instructions'].items(), key=lambda row: int(row[0]))},
            'extra': str(tactic.get('native_extra_team_bits') or '0'),
            'cells': [[[cell['position'], cell['role'], str(cell.get('duty') or '0'),
                        {str(key): int(value) for key, value in sorted(cell['instructions'].items(), key=lambda row: int(row[0])) if value},
                        cell.get('target_player', 255), cell.get('target_position', 0)] for cell in cells]
                      for cells in tactic['phases']]}


def mark(what):
    """A digest of a content."""
    return hashlib.sha256(json.dumps(what, sort_keys=True, separators=(',', ':')).encode('utf8')).hexdigest()[:20]


LINES = (r'D[LCR]|WB', r'DM', r'M', r'AM', r'ST')


def shape(cells):
    """Players per line from the back, wing-backs with the defence: 4-2-3-1. The page counts in the same way."""
    counts = [0] * len(LINES)
    for cell in cells:
        for line, start in enumerate(LINES):
            if re.match(start, cell[0]):
                counts[line] += 1
                break
    return '-'.join(str(count) for count in counts if count)


def _pairs(before, after):
    """Cells of one phase that belong together: the same place, then the same player, then what is left."""
    left, right, found = dict(enumerate(before)), dict(enumerate(after)), []

    def take(a, b):
        found.append((left.pop(a), right.pop(b)))
    places = {cell[0]: number for number, cell in right.items()}
    for number, cell in list(left.items()):
        if cell[0] in places:
            take(number, places[cell[0]])
    for number in list(left):
        if number in right:
            take(number, number)
    for a, b in zip(list(left), list(right)):
        take(a, b)
    return found


# The order in which team instructions say most about a tactic.
TEAM_ORDER = (21, 1, 9, 8, 10, 4, 24, 11, 3, 18, 30, 25, 26, 20, 5, 15, 19, 27, 31, 28, 12, 22, 16, 17, 23, 29, 6, 7, 32)


def changes(before, after):
    """What one content has different from another, the most telling first."""
    if before == after:
        return []
    found = []
    shapes = [(shape(a), shape(b)) for a, b in zip(before['cells'], after['cells'])]
    if any(a != b for a, b in shapes):
        found.append({'kind': 'shape', 'phases': [phase for phase, (a, b) in enumerate(shapes) if a != b], 'value': [b for _, b in shapes]})
    if before['mentality'] != after['mentality']:
        found.append({'kind': 'mentality', 'value': after['mentality']})
    moves, roles, players, rest, duties = [], {}, {}, {}, [0, 0]
    for phase in (0, 1):
        for old, new in _pairs(before['cells'][phase], after['cells'][phase]):
            if old[0] != new[0]:
                moves.append({'kind': 'move', 'phase': phase, 'places': [old[0]], 'to': new[0], 'role': new[1]})
            elif old[1] != new[1]:
                roles.setdefault((phase, new[1]), []).append(new[0])
            elif old[2] != new[2]:
                if '0' in (old[2], new[2]):  # earlier versions wrote no duty beside a changed role
                    duties[old[2] == '0'] += 1
                else:
                    rest.setdefault((phase, 'duty', True), []).append(new[0])
            for group in sorted({*old[3], *new[3]}, key=int):
                # A new role or place brings its own standard instructions; only those it has are worth a word.
                if old[3].get(group, 0) != new[3].get(group, 0) and (old[:2] == new[:2] or new[3].get(group)):
                    players.setdefault((phase, int(group), new[3].get(group, 0)), []).append(new[0])
            if old[4:] != new[4:]:
                rest.setdefault((phase, 'target', True), []).append(new[0])
    found += moves
    found += [{'kind': 'role', 'phase': phase, 'places': places, 'role': role}
              for (phase, role), places in sorted(roles.items(), key=lambda row: row[0][0])]
    team = {**dict.fromkeys(before['team'], None), **dict.fromkeys(after['team'], None)}
    order = {group: number for number, group in enumerate(TEAM_ORDER)}
    found += [{'kind': 'team', 'group': int(group), 'value': after['team'].get(group, 0)}
              for group in sorted(team, key=lambda group: (order.get(int(group), 99), int(group)))
              if before['team'].get(group) != after['team'].get(group)]
    found += [{'kind': 'player', 'phase': phase, 'group': group, 'value': value, 'places': places}
              for (phase, group, value), places in sorted(players.items())]
    found += [{'kind': kind, 'phase': phase, 'places': places, 'value': value} for (phase, kind, value), places in sorted(rest.items())]
    found += [{'kind': 'duties', 'given': bool(given), 'value': count} for given, count in enumerate(duties) if count]
    if before['extra'] != after['extra']:
        found.append({'kind': 'extra'})
    if before.get('opposition', '') != after.get('opposition', ''):
        found.append({'kind': 'opposition' if after.get('opposition') else 'no opposition'})
    if not found:
        # The same places and roles, but other players hold them in the two phases.
        joined = [{with_ball[0]: without[0] for with_ball, without in zip(*side['cells'])} for side in (before, after)]
        found += [{'kind': 'link', 'places': [place], 'to': to} for place, to in joined[1].items() if joined[0].get(place) != to and place != to]
    return found or [{'kind': 'order'}]


# Words --------------------------------------------------------------------------

MENTALITIES = {1: ('极度防守', 'Very Defensive'), 2: ('防守', 'Defensive'), 3: ('谨慎', 'Cautious'), 4: ('均衡', 'Balanced'),
               5: ('积极', 'Positive'), 6: ('进攻', 'Attacking'), 7: ('全力进攻', 'Very Attacking')}
TEAM = {
    1: {1985571685: ('极短传', 'much shorter passing'), 1146434657: ('短传', 'shorter passing'), 1483944022: ('标准传球', 'standard passing'),
        2019653698: ('直传', 'more direct passing'), 1867543624: ('更直接的长传', 'much more direct passing')},
    3: {1450726497: ('得球后保持队形', 'hold shape after winning the ball'), 846284410: ('得球后标准', 'standard attacking transition'),
        1734436950: ('得球后立刻反击', 'counter-attack')},
    4: {1716541542: ('宽度极窄', 'much narrower'), 1111652208: ('宽度较窄', 'narrower'), 1951095402: ('宽度标准', 'standard width'),
        1244744824: ('宽度较宽', 'wider'), 1347573861: ('宽度极宽', 'much wider')},
    5: {1752052821: ('更强调纪律', 'more disciplined'), 1934574368: ('自由度标准', 'balanced freedom'), 1297429358: ('更自由发挥', 'more expressive')},
    6: {1869829494: ('保持比赛进行', 'keep ball in play'), 896626297: ('争取定位球', 'play for set pieces')},
    7: {1315850041: ('少拖延时间', 'less time wasting'), 1329030726: ('拖延时间标准', 'standard time wasting'), 1733973351: ('多拖延时间', 'more time wasting')},
    8: {927550517: ('低位防守', 'low block'), 1196979288: ('中位防守', 'mid block'), 2033537859: ('高位逼抢', 'high press')},
    9: {2003456321: ('防线极低', 'much lower defensive line'), 807423041: ('防线较低', 'lower defensive line'), 894978671: ('防线标准', 'standard defensive line'),
        1329018200: ('防线较高', 'higher defensive line'), 1735747406: ('防线极高', 'much higher defensive line')},
    10: {1500664391: ('逼抢极少', 'press much less'), 1985168495: ('逼抢较少', 'press less'), 1313689463: ('逼抢标准', 'standard pressing'),
         2000905329: ('逼抢较多', 'press more'), 1450268022: ('逼抢极多', 'press much more')},
    11: {2001753209: ('丢球后重新组织', 'regroup after losing the ball'), 1396068403: ('丢球后标准', 'standard defensive transition'),
         928473934: ('丢球后立即反抢', 'counter-press')},
    12: {896480825: ('谨慎铲抢', 'stay on feet'), 1297249398: ('铲抢标准', 'standard tackling'), 1498428227: ('凶狠铲抢', 'get stuck in')},
    15: {825575765: ('防线更多前压', 'line steps up more'), 1397124971: ('防线行为均衡', 'line behaviour balanced'), 1466132292: ('防线更多回撤', 'line drops off more')},
    16: {1398290509: ('门将出球均衡', 'keeper to anyone'), 1097811032: ('门将出球给中后卫', 'keeper to centre-backs'), 1732531317: ('门将出球给边后卫', 'keeper to full-backs'),
         2001361485: ('门将出球到边路', 'keeper to flanks'), 543316536: ('门将出球给组织核心', 'keeper to playmaker'),
         1362654530: ('门将出球给支点前锋', 'keeper to target forward'), 1664119088: ('门将出球越过防线', 'keeper over the defence')},
    17: {1936095309: ('门将放慢节奏', 'keeper slows down'), 842232368: ('门将出球速度均衡', 'keeper speed balanced'), 1380137303: ('门将快速出球', 'keeper distributes quickly')},
    18: {844190326: ('尽早传中', 'early crosses'), 1364668513: ('进攻耐心标准', 'standard patience'), 1196903216: ('将球做入禁区', 'work ball into box')},
    19: {946684999: ('减少盘带', 'dribble less'), 1480870768: ('盘带标准', 'balanced dribbling'), 1313559094: ('更多盘带', 'dribble more')},
    20: {1817268034: ('传至脚下', 'pass to feet'), 1196126273: ('接球方式标准', 'balanced pass reception'), 1987666283: ('传入空当', 'pass into space')},
    21: {1498756423: ('节奏极低', 'much lower tempo'), 1311996258: ('节奏较低', 'lower tempo'), 1496610426: ('节奏标准', 'standard tempo'),
         1345339954: ('节奏较高', 'higher tempo'), 543778113: ('节奏极高', 'much higher tempo')},
    22: {1684615797: ('阻止传中', 'stop crosses'), 1097682775: ('防守传中标准', 'balanced against crosses'), 1280010857: ('允许传中', 'invite crosses')},
    23: {1667524405: ('不阻止门将短传', 'allow short goal kicks'), 1748587383: ('阻止门将短传', 'prevent short goal kicks')},
    24: {1365857100: ('传递破解逼抢', 'play through press'), 1732331848: ('后场组织标准', 'balanced build-up'), 1702379875: ('越过对方逼抢', 'bypass press')},
    25: {1870092139: ('逼向中路', 'trap inside'), 844782149: ('无逼抢陷阱', 'no pressing trap'), 1381658469: ('逼向边路', 'trap outside')},
    26: {1817334343: ('混合传中', 'mixed crosses'), 1649964405: ('高球传中', 'floated crosses'), 1850439286: ('弧线传中', 'whipped crosses'), 542589235: ('低平传中', 'low crosses')},
    27: {2021157752: ('减少远射', 'fewer long shots'), 1951290700: ('远射标准', 'balanced long shots'), 1799907952: ('更多远射', 'more long shots')},
    28: {1128871265: ('无内套', 'no underlaps'), 1246451814: ('左路内套', 'underlap left'), 894725200: ('右路内套', 'underlap right'), 1848850767: ('两翼内套', 'underlap both sides')},
    29: {1730167140: ('球门球短传', 'short goal kicks'), 1248478788: ('球门球混合', 'mixed goal kicks'), 1749839698: ('球门球长传', 'long goal kicks')},
    30: {1800754547: ('推进方向均衡', 'progress anywhere'), 1465200750: ('中路推进', 'progress through middle'), 2001548153: ('左路推进', 'progress left'),
         1299723626: ('右路推进', 'progress right'), 1849981002: ('两翼推进', 'progress through flanks')},
    31: {1700947790: ('无外套', 'no overlaps'), 1496789296: ('左路外套', 'overlap left'), 1484157235: ('右路外套', 'overlap right'), 809924212: ('两翼外套', 'overlap both sides')},
    32: {1466265977: ('门将不参与定位球', 'keeper stays back at set pieces'), 1968654134: ('门将参与定位球', 'keeper up for set pieces')}}
PLAYER = {  # group: its standard value, then its others
    0: (('标准站位', 'standard width'), {25: ('拉开宽度', 'wider'), 26: ('靠近中路', 'narrower'), 27: ('游弋肋部', 'into channels')}),
    1: (('带球方向标准', 'standard dribbling direction'), {15: ('沿边路带球', 'run wide'), 16: ('内切', 'cut inside')}),
    2: (('盘带标准', 'standard dribbling'), {13: ('更多盘带', 'dribble more'), 14: ('减少盘带', 'dribble less')}),
    3: (('前插标准', 'standard runs'), {22: ('更多前插', 'more forward runs'), 23: ('保持位置', 'fewer forward runs')}),
    4: (('保持区域', 'keep position'), {24: ('自由跑位', 'roam')}),
    5: (('不拿住球', 'no hold-up'), {17: ('拿住球', 'hold up ball')}),
    6: (('射门标准', 'standard shooting'), {18: ('更多射门', 'shoot more'), 19: ('减少射门', 'shoot less')}),
    7: (('传球距离标准', 'standard passing'), {1: ('短传', 'shorter passing'), 2: ('更直接传球', 'more direct passing')}),
    8: (('传球风险标准', 'standard passing risk'), {3: ('更多冒险传球', 'riskier passes'), 4: ('减少冒险传球', 'safer passes')}),
    9: (('传中目标混合', 'cross anywhere'), {9: ('传中到前点', 'cross to near post'), 10: ('传中到后点', 'cross to far post'),
                                     11: ('传中到中路', 'cross to centre'), 12: ('传中找支点', 'cross to target forward')}),
    10: (('传中位置标准', 'cross from anywhere'), {7: ('尽早传中', 'cross from deep'), 8: ('下底传中', 'cross from byline')}),
    11: (('逼抢标准', 'standard pressing'), {29: ('更多逼抢', 'press more'), 30: ('减少逼抢', 'press less')}),
    12: (('盯人标准', 'standard marking'), {33: ('紧逼盯人', 'mark tighter')}),
    13: (('铲抢标准', 'standard tackling'), {31: ('凶狠铲抢', 'tackle harder'), 32: ('谨慎铲抢', 'ease off tackles')}),
    14: (('不指定盯防', 'no marking target'), {34: ('盯防指定球员', 'mark a player'), 35: ('盯防指定位置', 'mark a position')}),
    15: (('禁区方向标准', 'attack box anywhere'), {36: ('攻击禁区中路', 'attack box centre'), 37: ('攻击禁区左侧', 'attack box left'), 38: ('攻击禁区右侧', 'attack box right'),
                                           39: ('攻击前点', 'attack near post'), 40: ('攻击后点', 'attack far post')}),
    16: (('禁区纵深标准', 'standard box depth'), {41: ('攻击防线', 'attack defensive line'), 42: ('后插上', 'arrive late')})}
# A place alone, and its family: two of it, every one of it.
PLACES = {'GK': ('门将', 'goalkeeper'), 'DR': ('右后卫', 'right-back'), 'DL': ('左后卫', 'left-back'), 'DC': ('中卫', 'CB'), 'DCR': ('右中卫', 'CB right'),
          'DCL': ('左中卫', 'CB left'), 'WBR': ('右翼卫', 'wing-back right'), 'WBL': ('左翼卫', 'wing-back left'), 'DMC': ('后腰', 'DM'), 'DMR': ('右后腰', 'DM right'),
          'DML': ('左后腰', 'DM left'), 'MR': ('右边前卫', 'right midfielder'), 'ML': ('左边前卫', 'left midfielder'), 'MC': ('中前卫', 'CM'),
          'MCR': ('右中前卫', 'CM right'), 'MCL': ('左中前卫', 'CM left'), 'AMR': ('右边锋', 'right winger'), 'AML': ('左边锋', 'left winger'),
          'AMC': ('前腰', 'AM'), 'AMCR': ('右前腰', 'AM right'), 'AMCL': ('左前腰', 'AM left'), 'ST': ('中锋', 'striker'), 'STR': ('右前锋', 'striker right'),
          'STL': ('左前锋', 'striker left')}
FAMILIES = ((('DR', 'DL'), '边后卫', 'full-backs'), (('DCR', 'DCL', 'DC'), '中卫', 'CBs'), (('WBR', 'WBL'), '翼卫', 'wing-backs'),
            (('DMR', 'DML', 'DMC'), '后腰', 'DMs'), (('MR', 'ML'), '边前卫', 'wide midfielders'), (('MCR', 'MCL', 'MC'), '中前卫', 'CMs'),
            (('AMR', 'AML'), '边锋', 'wingers'), (('AMCR', 'AMCL', 'AMC'), '前腰', 'AMs'), (('STR', 'STL', 'ST'), '前锋', 'strikers'))
ABBREVIATED = (('Defensive Midfielder', 'DM'), ('Central Midfielder', 'CM'), ('Attacking Midfielder', 'AM'), ('Centre-Back', 'CB'))
_chinese_roles = None


def _language(language):
    return int(language != 'zh')


def english_role(role):
    """A role's English name from its id, as the page writes it: OPStoppingCentreBack is Stopping Centre-Back."""
    words = re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', role[2:] if role.startswith('OP') else role)
    for part in ('Centre Back', 'Full Back', 'Wing Back', 'Deep Lying', 'Ball Playing', 'No Nonsense', 'Box To Box'):
        words = words.replace(part, part.replace(' ', '-'))
    return words.replace('Wide Cover ', 'Wide Covering ').replace('Line Keeper', 'Line-Holding Keeper')


def role_name(role, language, short=False):
    if language == 'zh':
        global _chinese_roles
        if _chinese_roles is None:
            try:
                catalogue = json.loads((Path(__file__).resolve().parent/'tactics_ui/catalog.json').read_text(encoding='utf8'))
                _chinese_roles = {row['id']: row['label'] for row in catalogue['roles']}
            except (OSError, ValueError, KeyError):
                _chinese_roles = {}
        return _chinese_roles.get(role) or english_role(role)
    name = english_role(role)
    for long, brief in ABBREVIATED if short else ():
        name = name.replace(long, brief)
    return name


def places(wanted, language):
    """Some places in words: wing-backs, CBs, DM left and striker."""
    at, left, found = _language(language), list(dict.fromkeys(wanted)), []
    for family, chinese, english in FAMILIES:
        here = [place for place in left if place in family]
        if len(here) == 3 or set(here) == set(family[:2]):
            found.append((chinese, english)[at])
            left = [place for place in left if place not in here]
    found += [PLACES.get(place, (place, place))[at] for place in left]
    if language == 'zh':
        return '、'.join(found)
    return ', '.join(found[:-1]) + ' and ' + found[-1] if len(found) > 1 else found[0]


def describe(change, language, short=False):
    """One change in words."""
    at, kind = _language(language), change['kind']
    off = change.get('phase') == 1
    # Without the ball is said once, at the end in English and in front in Chinese.
    around = (('无球时' + '{}' if off else '{}'), ('{} off the ball' if off else '{}'))[at]
    if kind == 'shape':
        with_ball, without = change['value']
        if len(change['phases']) == 2:
            return f'{with_ball} / {without}'
        phase = change['phases'][0]
        return ((('有球 ', '无球 ')[phase] + change['value'][phase]), change['value'][phase] + (' on the ball', ' off the ball')[phase])[at]
    if kind == 'mentality':
        name = MENTALITIES.get(change['value'], (str(change['value']),) * 2)[at]
        return ('心态' + name, name + ' mentality')[at]
    if kind == 'team':
        return TEAM.get(change['group'], {}).get(change['value'], (f'球队指令 {change["group"]}', f'team instruction {change["group"]}'))[at]
    if kind == 'duties':
        count, many = change['value'], 's' * (change['value'] > 1)
        return ((f'{count} 个角色补上职责', f'{count} role{many} with duty added') if change['given']
                else (f'{count} 个角色无职责', f'{count} role{many} without duty'))[at]
    if kind in ('extra', 'order', 'opposition', 'no opposition'):
        return {'extra': ('其他球队指令', 'another team instruction'), 'order': ('球员顺序不同', 'players in another order'),
                'opposition': ('针对性指令不同', 'own opposition instructions'), 'no opposition': ('无针对性指令', 'no opposition instructions')}[kind][at]
    who = places(change['places'], language)
    if kind == 'role':
        name = role_name(change['role'], language, short)
        return around.format((f'{who}改为{name}', f'{who} to {name}')[at])
    if kind == 'move':
        to, name = PLACES.get(change['to'], (change['to'],) * 2)[at], role_name(change['role'], language, short)
        return around.format((f'{who}移到{to}' + ('' if short else f'（{name}）'), f'{who} moved to {to}' + ('' if short else f' as {name}'))[at])
    if kind == 'link':
        to = PLACES.get(change['to'], (change['to'],) * 2)[at]
        return (f'{who}无球时为{to}', f'{who} is {to} off the ball')[at]
    if kind == 'player':
        standard, options = PLAYER.get(change['group'], (('球员指令', 'player instruction'), {}))
        what = (options.get(change['value'], ('球员指令', 'player instruction')) if change['value'] else standard)[at]
        return around.format((f'{who}{what}', f'{who} {what}')[at])
    if kind == 'duty':
        return around.format((f'{who}职责不同', f'{who} with another duty')[at])
    return around.format((f'{who}盯防对象不同', f'{who} marking someone else')[at])


JOIN = {'zh': '，', 'en': ', '}


def _written(some, language, short=True):
    return JOIN[language].join(describe(change, language, short) for change in some)


def short(found, clash=lambda text: False, languages=('zh', 'en')):
    """{language: text} of the changes to be named in a table, or None if no choice of up to three says something new.

    ``clash`` says whether an English text is taken already. The formation stands alone if it is enough.
    """
    words = {}

    def written(some, language):
        for at in some:
            if (at, language) not in words:
                words[at, language] = describe(found[at], language, True)
        return JOIN[language].join(words[at, language] for at in some)

    def fits(some):
        return all(len(written(some, language)) <= SHORT[language] for language in languages)
    first = [0]
    for at in range(1, len(found)):
        if len(first) < MOST and fits(first + [at]):
            first.append(at)

    def choices():
        if found[0]['kind'] == 'shape':
            yield [0]
        yield first
        tried = [some for count in range(1, MOST + 1) for some in itertools.combinations(range(min(len(found), 16)), count)]
        for fitting in (True, False):
            yield from (some for some in tried if fits(some) == fitting)
        yield from ([at] for at in range(16, len(found)))
    for some in choices():
        if not clash(written(some, 'en')):
            more = len(found) - len(some)
            return {language: written(some, language) + (f' +{more}' if more and found[some[0]]['kind'] != 'shape' else '') for language in languages}
    return None


# Names ----------------------------------------------------------------------------

def _seconds(since):
    if isinstance(since, str) and re.match(r'\d{8}_\d{6}', since):
        return time.mktime(time.strptime(since[:15], '%Y%m%d_%H%M%S'))
    return float(since or 0)


MONTHS = ('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')


def _date(since, clock=False):
    at = time.localtime(since)
    hour = f' {at.tm_hour:02d}:{at.tm_min:02d}' if clock else ''
    return {'zh': f'{at.tm_year}年{at.tm_mon}月{at.tm_mday}日{hour}', 'en': f'{at.tm_mday} {MONTHS[at.tm_mon - 1]} {at.tm_year}{hour}'}


def _plain(name):
    return ' '.join(name.split()).casefold()


def _cut(name, size=ORIGINAL):
    return name if len(name) <= size else name[:size - 1].rstrip() + '…'


NONE = {'zh': '', 'en': '', 'zh_full': '', 'en_full': ''}


def assign(items, kept=None):
    """{id: label} of some tactics; see NAMED below for what a label holds.

    An item is {'id', 'name', 'content' (or None), 'since' (seconds, or 20270101_143217), 'start' (the id of the tactic
    that a search began from, or None)}. An id may come several times, also under several names: each name is told apart
    among its own; of several from one time the first in ``items`` counts as the older. ``kept`` holds labels given before, which stay unless they would stand for two tactics now.
    """
    known, uses = {}, {}
    for item in sorted(items, key=lambda item: _seconds(item.get('since'))):
        about = known.setdefault(item['id'], {'content': None, 'start': None, 'name': item['name']})
        about['content'] = about['content'] or item.get('content')
        about['start'] = about['start'] or item.get('start')
        uses.setdefault(_plain(item['name']), {}).setdefault(item['id'], (item['name'], _seconds(item.get('since'))))
    given = {}
    for plain, tactics in uses.items():
        before = {}
        for key, (name, _) in tactics.items():
            label = (kept or {}).get(key) or {}
            label = label if label.get('name') == name else (label.get('also') or {}).get(name)
            if label:
                before[key] = {text: label.get(text, '') for text in NONE}
        taken = {}
        for key, label in before.items():
            taken.setdefault(label['en'], key)
        settled = {key: label for key, label in before.items() if taken[label['en']] == key}
        first = next((key for key, label in settled.items() if not label['en']), None) or next(iter(tactics))
        for key, (name, since) in tactics.items():
            if key not in settled:
                settled[key] = _told(key, name, since, known, None if key == first else first, set(taken))
                taken.setdefault(settled[key]['en'], key)
            given.setdefault(key, {})[name] = settled[key]
    # NAMED: the label of the first name a tactic had, and in 'also' those of its other names.
    found = {}
    for key, names in given.items():
        name = known[key]['name']
        found[key] = {'name': name, **names[name]}
        if len(names) > 1:
            found[key]['also'] = {other: label for other, label in names.items() if other != name}
    return found


def _told(key, name, since, known, first, taken):
    """The label of one tactic under one name. ``first`` is the tactic that has the bare name."""
    about, start = known[key], known.get(known[key]['start'])
    content_, front, whole = about['content'], {'zh': '', 'en': ''}, {'zh': '', 'en': ''}

    def told(other, short_front, full_front):
        found = changes(other, content_)
        if not found:
            return None
        text = short(found, lambda text: short_front['en'] + text in cores)
        return text and {**{language: short_front[language] + text[language] for language in ('zh', 'en')},
                         **{f'{language}_full': full_front[language] + _written(found, language, False) for language in ('zh', 'en')}}
    # What is taken counts without the number of further changes.
    cores = {re.sub(r' \+\d+$', '', text) for text in taken}
    if start and start['content'] and content_ and known[key]['start'] != key:
        if _plain(start['name']) and _plain(start['name']) not in _plain(name):
            front = {'zh': f'源自 {_cut(start["name"])}：', 'en': f'from {_cut(start["name"])}: '}
            whole = {'zh': f'源自 {start["name"]}：', 'en': f'from {start["name"]}: '}
        label = told(start['content'], front, whole)
        if label:
            return label
    if first is None:
        return dict(NONE)
    other = known[first]['content']
    label = told(other, {'zh': '', 'en': ''}, {'zh': '', 'en': ''}) if other and content_ else None
    if label:
        return label
    for clock in (False, True):
        text = _date(since, clock)
        if text['en'] not in taken:
            return {**text, **{f'{language}_full': text[language] for language in ('zh', 'en')}}
    number = next(number for number in itertools.count(2) if f'{text["en"]} ({number})' not in taken)
    return {f'{language}{ending}': f'{text[language]} ({number})' for language in ('zh', 'en') for ending in ('', '_full')}


def of(label, name):
    """The label of a tactic under one of its names, or None."""
    return None if not label else label if label['name'] == name else (label.get('also') or {}).get(name)


def text(label, language='en', full=False, name=None):
    """Name and addition as one text, for exports."""
    shown = of(label, name) if name is not None else label
    name = label['name'] if name is None else name
    added = shown and shown[('zh' if language.startswith('zh') else 'en') + ('_full' if full else '')]
    return f'{name} · {added}' if name and added else name or added or ''


# The tactics of the data folder ------------------------------------------------------

_lock = threading.Lock()  # held briefly, for _books and _reader
_reading = threading.Lock()  # held while experiments are read
_reader = None
_books = {}  # data folder: what FILE holds
_marked = {}  # the app's fingerprint by mark()


def identify(app, tactic):
    """The fingerprint under which the record of a tactic (desktop_combined_results) knows this one."""
    import desktop_combined_results as combined
    import fm27_tactic_pool
    key = mark(content(tactic))
    if key not in _marked:
        scenario = {**app.DEFAULT, 'teams': [dict(app.DEFAULT['teams'][0]), app.DEFAULT['teams'][1]]}
        entry = {'name': 'x', 'weight': 1, 'tactic': {part: tactic[part] for part in ('mentality', 'instructions', 'phases')}}
        entry['tactic'].update(tactic_name='', native_extra_team_bits=str(tactic.get('native_extra_team_bits') or '0'))
        fm27_tactic_pool.apply(scenario['teams'][0], entry)
        _marked[key] = combined._rows(row for row in combined._records(app, scenario) if row[1] == 0 and row[0] in combined.TACTIC_KINDS)
    return _marked[key]


def _opposition(app, team, side):
    """A digest of opposition instructions, or '' for the standard ones."""
    own, standard = team.get('opposition'), app.DEFAULT['teams'][side]['opposition']
    if not own or own['positions'] == standard['positions'] and all(row in standard['players'] for row in own['players']):
        return ''
    return mark(own)


def _from_scenario(app, scenario, side):
    """The fingerprint of a tactic that is more than what a saved one holds, or None."""
    import desktop_combined_results as combined
    if not combined._generated(scenario.get('native_generation'), side) and not _opposition(app, scenario['teams'][side], side):
        return None
    return combined.fingerprint(app, scenario, [])[side]['tactic']


def played(app, job):
    """The whole tactics of an experiment: [(group, name, tactic, fingerprint or None, group of its start or None)].

    Groups: A and B, or the label of a single run; the number of a compared tactic; start and found of a search;
    start of a lab; o and the number of an opponent.
    """
    import desktop_match_files as match_files
    directory, settings = job['_dir'], job.get('tactical_screen') or {}
    documents, found = {}, []

    def document(name):
        if name not in documents:
            try:
                documents[name] = json.loads(match_files.read(directory, name))
            except (OSError, ValueError):
                documents[name] = None
        return documents[name]

    def add(group, scenario, side, name=None, start=None):
        if scenario:
            team = {**scenario['teams'][side], 'own_opposition': _opposition(app, scenario['teams'][side], side)}
            found.append((group, name or team.get('tactic_name') or '', team, _from_scenario(app, scenario, side), start))
    if settings.get('contexts'):
        side = settings.get('side', 0)
        try:
            bases = [name for name, _ in json.loads((directory / 'provenance.json').read_text(encoding='utf8'))['sampling_bases']]
        except (OSError, ValueError, KeyError, TypeError):
            bases = []
        first = document(bases[0]) if bases else None
        if 'compare' in settings:
            found += [(str(number), entry['name'], entry['tactic'], None, None) for number, entry in enumerate(settings['tactics'])]
        else:
            add('start', first, side)
        result = (job.get('tactical_report') or {}).get('result') or {}
        if first and 'best' in settings and result.get('options'):
            from desktop_best_mode import found_scenario
            add('found', found_scenario(app, settings, first, result['options']), side, job.get('name'), 'start')
        seen = set()
        for where in settings['contexts']:
            entry = where.get('entry', where.get('opponent'))
            if entry not in seen and where['base'] < len(bases):
                seen.add(entry)
                add(f'o{entry if type(entry) is int else len(seen) - 1}', document(bases[where['base']]), 1 - side, where.get('opponent'))
        return found
    schedule = job.get('schedule') or {}
    if job.get('attribute_screen'):
        side = job['attribute_screen'].get('side', 0)
        label = next(iter(job.get('variant_names') or ()), None)
        add('start', document(f'{label}.json') if label else None, side)
        return found
    entries = (job.get('tactic_pool') or {}).get('entries') or []
    snapshots, groups, rivals = job.get('tactic_snapshots') or {}, set(), set()
    for label in schedule or job.get('variant_names') or snapshots:
        row = schedule.get(label) or {}
        group, side = row.get('group', label), row.get('tested_side', (job.get('episode_settings') or {}).get('tested_side', 0))
        if group not in groups:
            scenario = document(f'{label}.json') or document(f'{label}_pool0.json')
            add(group, scenario, side, (snapshots.get(group) or {}).get('name'))
            groups.update([group] if scenario else [])
        for entry in entries or [{'index': '', 'name': row.get('opponent')}]:
            rival = f'o{entry["index"]}' if entries else f'o:{row.get("opponent_key") or ""}'
            if rival not in rivals:
                scenario = document(f'{label}_pool{entry["index"]}.json' if entries else f'{label}.json')
                add(rival, scenario, 1 - side, entry.get('name'))
                rivals.update([rival] if scenario else [])
    return found


def _book(app):
    """What is stored of the tactics of a data folder, read once."""
    path = app.RUNS.parent / 'combined-cache' / FILE
    if str(path) not in _books:
        book = {}
        try:
            book = json.loads(path.read_text(encoding='utf8'))
        except (OSError, ValueError):
            pass
        defaults = mark(app.DEFAULT)
        if book.get('version') != VERSION or book.get('defaults') != defaults:
            book = {'version': VERSION, 'defaults': defaults, 'jobs': {}, 'contents': {}, 'labels': {}}
        _books[str(path)] = book
    return path, _books[str(path)]


def _stage(job):
    """Read again once it changes: a search finds its tactic at the end."""
    result = (job.get('tactical_report') or {}).get('result') or {}
    return [job.get('name'), result.get('options')]


def _unread(app, book):
    """The experiments that are new since the book was written, and whether any was deleted."""
    with app.LOCK:
        jobs = {job['id']: dict(job) for job in app.JOBS.values() if job.get('_dir')}
    return ([job for job in jobs.values() if (book['jobs'].get(job['id']) or {}).get('stage') != _stage(job)],
            [key for key in book['jobs'] if key not in jobs])


def collect(app):
    """Reads the experiments that are new and returns the stored book: jobs, contents and labels."""
    with _reading:
        with _lock:
            path, book = _book(app)
        jobs, gone = _unread(app, book)
        read, contents = {}, {}
        for job in jobs:
            rows = []
            try:
                for group, name, tactic, key, start in played(app, job):
                    key = key or identify(app, tactic)
                    contents.setdefault(key, content(tactic))
                    rows.append([group, name, key, start])
            except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError):
                pass  # An experiment that cannot be read has no labels; its tactics keep their bare names.
            read[job['id']] = {'stage': _stage(job), 'since': job.get('created') or 0, 'tactics': rows}
        if read or gone:
            kept = {key: row for key, row in book['jobs'].items() if key not in gone}
            new = {**book, 'jobs': {**kept, **read}, 'contents': {**contents, **book['contents']}}
            new['labels'] = assign(_items(new), book['labels'])
            with _lock:
                _books[str(path)] = book = new
            from desktop_storage import write_text_atomic
            try:
                path.parent.mkdir(exist_ok=True)
                write_text_atomic(path, [json.dumps(book, ensure_ascii=False, separators=(',', ':'))])
            except OSError:
                pass
        return book


def ready(app):
    """(the book as far as it is read, whether more is being read behind it)."""
    global _reader
    with _lock:
        _, book = _book(app)
        jobs, gone = _unread(app, book)
        if (jobs or gone) and (_reader is None or not _reader.is_alive()):
            _reader = threading.Thread(target=collect, args=(app,), daemon=True)
            _reader.start()
        return book, bool(jobs)


def _items(book):
    found = []
    for job in book['jobs'].values():
        keys = {group: key for group, _, key, _ in job['tactics']}
        for group, name, key, start in job['tactics']:
            if name:
                found.append({'id': key, 'name': name, 'content': book['contents'].get(key), 'since': job['since'],
                              'start': keys.get(start) if start else None})
    return found


def labels(app):
    """The label of every whole tactic in the data folder, by its fingerprint in the record of tactics."""
    return collect(app)['labels']


def listed(app, rows):
    """The labels of tactics in a list, {row id: label}, beside those of the experiments read so far."""
    book, keys, items = ready(app)[0], {}, []
    for number, row in enumerate(rows):
        try:
            what = content(row['tactic'])
            try:
                key = identify(app, row['tactic'])
            except (KeyError, ValueError, IndexError):
                key = mark(what)  # against the rules of the game, so it was never played
            # A tactic of the list that was never played comes after those that were.
            items.append({'id': key, 'name': row['name'], 'content': what, 'since': time.time() + number})
            keys[str(row['id'])] = key
        except (KeyError, TypeError, ValueError, IndexError, AttributeError):
            continue  # not a tactic at all
    named = assign(_items(book) + items, book['labels'])
    return {str(row['id']): {**of(named[keys[str(row['id'])]], row['name']), 'name': row['name']} for row in rows if str(row.get('id')) in keys}


def request(app, data):
    """POST /api/tactic-names: every label, and which tactic each group of an experiment played.

    ``more`` says that experiments are still being read: the page asks again.
    """
    book, more = ready(app)
    return {'labels': book['labels'], 'more': more,
            'jobs': {job: {group: key for group, _, key, _ in found['tactics']} for job, found in book['jobs'].items()}}
