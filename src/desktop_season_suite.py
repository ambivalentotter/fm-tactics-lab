"""Whole league seasons as an experiment of the app.

Every season runs through its rounds one after another, because cards, injuries, condition and
morale of one match decide the next line-up. Several seasons run in step: round r of all of them
is one batch for the engines. The rules are in fm27_season.py, which the season script uses too.
Nothing of a season's course is saved on its own: it follows from the finished matches, and a
resume works it out again and compares every match input with the saved one.
"""
import contextlib
import copy
from datetime import date, datetime, timedelta
import hashlib
import json
import random
import secrets
import threading
import time
from collections import Counter
from concurrent.futures import CancelledError

import desktop_match_files as match_files
import desktop_opponent_scope
import fm27_season as rules
import fm27_tactic_pool
from app_version import FORK_VERSION
from desktop_static_plans import POSITION_FIELDS
from fm27_schedule_recovery import models
from fm27_schedule_roster import select

SCHEMA = 1
MAX_SEASONS = 50
NATURAL = 15  # from this familiarity on a player can play a position without a loss
INPUTS = 'season_inputs.json'
# The order of the position attributes at the start of a player's attribute list.
POSITIONS = ('gk', 'sw', 'dl', 'dc', 'dr', 'dm', 'ml', 'mc', 'mr', 'aml', 'amc', 'amr', 'stc', 'wbl', 'wbr')
SWITCHES = ('off', 'away_only', 'top_n', 'away_top_n', 'strength_delta')
# These tactics do not depend on the team they are used against.
INDEPENDENT = ('league-coach:', 'coach:', 'saved-club:', 'draft:')
OWN_MORALE, OPPONENT_MORALE, FIXED_MORALE = 16, 18, 20
MORALE_CHANGE, MORALE_RANGE = dict(W=1, D=0, L=-2), [4, 20]

RULE_LABELS = {
    'premier_league': '英超：第 19 轮前累计 5 张黄牌停赛 1 场，第 32 轮前 10 张停赛 2 场，15 张停赛 3 场；直接红牌停赛 3 场',
    'la_liga': '西甲：每累计 5 张黄牌停赛 1 场；直接红牌停赛 1 场',
    'serie_a': '意甲：第 5、10、14、17、19 张黄牌各停赛 1 场，之后每张停赛 1 场；直接红牌停赛 1 场',
    'bundesliga': '德甲：每累计 5 张黄牌停赛 1 场；直接红牌按 2 场计算（假设）',
    'ligue_1': '法甲：每累计 5 张黄牌停赛 1 场；直接红牌按 2 场计算（假设）',
    'general': '通用规则：每累计 5 张黄牌停赛 1 场；直接红牌停赛 1 场。该联赛的规则未收录',
}


# Settings -------------------------------------------------------------------

def rule_label(rule):
    if rule['id'] == 'custom':
        return f"自定义：每累计 {rule['every']} 张黄牌停赛 1 场；直接红牌停赛 {rule['straight_red_games']} 场"
    return RULE_LABELS[rule['id']]


def chosen_rule(app, data, database_id):
    """The rules picked in the dialog. The bench always follows the save's own league."""
    league = rules.rule_for(database_id)
    name = data.get('rule', 'auto')
    if name == 'auto':
        rule = league
    elif name == 'custom':
        step = app.integer(data.get('rule_every'), 2, 15, '累计黄牌数')
        rule = dict(id='custom', every=step, thresholds=rules.every(step), assumed=False,
                    straight_red_games=app.integer(data.get('rule_red'), 1, 6, '直接红牌停赛场数'))
    else:
        rule = rules.rule_by_name(name)
        if rule is None:
            raise ValueError('未知的停赛规则')
    if name != 'custom' and data.get('rule_red') is not None:
        # The yellow cards of the league with a ban of one's own for a straight red card.
        rule.update(straight_red_games=app.integer(data['rule_red'], 1, 6, '直接红牌停赛场数'), assumed=False, own_red=True)
    return {**rule, 'bench': league['bench'], 'label': rule_label(rule)}


def flag(data, name, default):
    value = data.get(name, default)
    if type(value) is not bool:
        raise ValueError('赛季选项无效')
    return value


def options(app, data):
    """Everything about the seasons that does not depend on the opponents."""
    switch = data.get('switch') or {}
    mode = switch.get('mode', 'off')
    if mode not in SWITCHES:
        raise ValueError('战术切换条件无效')
    delta = switch.get('strength_delta', 0)
    if type(delta) not in (int, float) or not -100 <= delta <= 100:
        raise ValueError('实力差须为 -100–100')
    morale = data.get('morale', 'result_delta')
    if morale not in ('result_delta', 'fixed'):
        raise ValueError('士气选项无效')
    fatigue = flag(data, 'fatigue', True)
    rotation = flag(data, 'rotation', True) and fatigue
    plain = flag(data, 'plain', False)
    if plain and mode == 'off':
        raise ValueError('只有启用战术 B 时才能与只用战术 A 的赛季比较')
    return dict(
        schema=SCHEMA, seasons=app.integer(data.get('seasons', 10), 1, MAX_SEASONS, '赛季数'), plain=plain,
        switch=dict(mode=mode, top_n=app.integer(switch.get('top_n', 6), 1, 40, '强队数量'), strength_delta=delta),
        suspensions=flag(data, 'suspensions', True), fatigue=fatigue, morale=morale,
        rotation=app.integer(data.get('rotation_limit', 82), 60, 95, '轮换体能') if rotation else None,
        injuries=flag(data, 'injuries', True), injury_days=app.integer(data.get('injury_days', 14), 1, 200, '受伤缺阵天数'),
        rest_days=app.integer(data.get('rest_days', 5), 3, 14, '比赛间隔天数'))


def league_of(app, save_id, club):
    """The club's league in the save: its opponents, its id in the game's database and its fixtures, if complete."""
    library = app.SAVE_LIBRARY
    data = library.index_data(library.folder(save_id))
    if data.get('save_mode') == 'online_draft':
        clubs = {row['club_uid'] for row in library.draft_opponents(data, club)['opponents']}
        found = None
    else:
        scope = desktop_opponent_scope.identify(data, club)
        clubs, found = scope['same_league'], scope['league']
    if len(clubs) < 2:
        raise ValueError('存档中无法唯一确认该队的联赛，不能模拟赛季')
    fixtures = league_fixtures(data, found, club, clubs) if found else None
    return dict(clubs=sorted(clubs), database_id=(data.get('competitions') or {}).get(str(found['competition_id'])) if found else None,
                season=found['season_start_year'] if found else None, fixtures=fixtures, date=data['date'])


def league_fixtures(data, league, club, clubs):
    """The club's own league matches by date, or None unless they are a whole season."""
    own = [f for f in data['fixtures'] if f.get('competition_id') == league['competition_id']
           and f.get('season_start_year') == league['season_start_year'] and f.get('stage_id') == league['stage_id']
           and f.get('home_team_slot') == 0 and f.get('away_team_slot') == 0
           and club in (f.get('home_club_uid'), f.get('away_club_uid'))]
    pairs = {(f['home_club_uid'], f['away_club_uid']) for f in own}
    wanted = {pair for other in clubs for pair in ((club, other), (other, club))}
    if pairs != wanted or len(own) != len(wanted) or len({f.get('date') for f in own}) != len(own) or not all(f.get('date') for f in own):
        return None
    rows = [dict(home=f['home_club_uid'] == club, when=f"{f['date']}T{f.get('kick_off_time') or '15:00'}",
                 club=f['away_club_uid'] if f['home_club_uid'] == club else f['home_club_uid']) for f in own]
    return sorted(rows, key=lambda row: row['when'])


def made_up_schedule(count, seed, season, start, rest_days):
    """A double round robin in random order: at most two matches in a row at home or away, venues swapped after half."""
    chance = random.Random(f'season:{seed}:{season}')
    order, venues = list(range(count)), []
    chance.shuffle(order)
    while len(venues) < count - 1:
        first = chance.random() < .5
        venues += [first, not first]
    if len(venues) < count:
        venues.append(not venues[-1])
    first_day = date.fromisoformat(start)
    return [dict(opponent=opponent, home=home, when=f'{first_day + timedelta(days=number * rest_days)}T15:00')
            for number, (opponent, home) in enumerate([*zip(order, venues), *((o, not v) for o, v in zip(order, venues))])]


# Tactics --------------------------------------------------------------------

def team_strength(team):
    """The average of all attributes of the starting eleven."""
    players = [team['players'][index]['attributes'][len(POSITIONS):] for index in team['lineup'][:11]]
    return sum(sum(values) / len(values) for values in players) / len(players)


def select_tactic_for_match(switch, *, is_home, opponent_rank, opponent_strength, own_strength):
    """'B' where the switching rule asks for the second tactic. Rank 1 is the strongest opponent."""
    mode = switch['mode']
    if mode == 'away_only':
        return 'A' if is_home else 'B'
    if mode in ('top_n', 'away_top_n'):
        return 'B' if opponent_rank <= switch['top_n'] and not (is_home and mode == 'away_top_n') else 'A'
    if mode == 'strength_delta':
        return 'B' if opponent_strength - own_strength >= switch['strength_delta'] else 'A'
    return 'A'


def second_tactic(app, data, scenario, save_id, club):
    """The board with tactic B in place of A: same squad, captains, takers and set pieces."""
    index, tactic = data.get('tactic_b_index'), data.get('tactic_b')
    if index is not None:
        library = app.SAVE_LIBRARY
        saved = library.index_data(library.folder(save_id))['tactics']
        app.integer(index, 0, len(saved) - 1, '战术 B')
        if saved[index].get('club_uid') != club or saved[index].get('team_slot') != 0:
            raise ValueError('战术 B 不属于所选球队')
        team = copy.deepcopy(scenario['teams'][0])
        library.apply_plan(team, library.parsed_plan(save_id, index))
        team['tactic_name'] = saved[index]['name']
        tactic = team
    if not isinstance(tactic, dict):
        raise ValueError('请先选择战术 B，或关闭战术切换')
    result = copy.deepcopy(scenario)
    fm27_tactic_pool.apply(result['teams'][0], fm27_tactic_pool.entry_from_team(tactic))
    result['teams'][0]['tactic_name'] = str(tactic.get('tactic_name') or '战术 B')[:120]
    return app.validate_scenario(result)


def eleven_for(fields, people, eleven):
    """A's starting eleven placed in another tactic's positions, only where each player can play.

    Returns a UID or None for each position. As many players as possible stay in the team, then
    the most familiar positions count.
    """
    best = {0: (0, ())}
    for field in fields:
        following = {}
        for taken, (value, placed) in best.items():
            options = [(taken, value, None)]
            for number, uid in enumerate(eleven):
                skill = people[uid]['positions'][field]
                if skill >= NATURAL and not taken >> number & 1:
                    options.append((taken | 1 << number, value + 1000 + skill, uid))
            for key, total, uid in options:
                if key not in following or following[key][0] < total:
                    following[key] = (total, (*placed, uid))
        best = following
    return list(max(best.values(), key=lambda entry: entry[0])[1])


class RestBelow:
    """Rests players whose condition at kick-off would be under a limit, where another can play."""
    position_threshold = NATURAL

    def __init__(self, limit):
        self.limit = limit

    def needs_rest(self, condition):
        return condition is not None and condition < self.limit


# The seasons ----------------------------------------------------------------

class Lane:
    """One season of one kind: 'S' as set up, 'P' the same season with tactic A only."""

    def __init__(self, kind, season, state):
        self.kind, self.season, self.state, self.round = kind, season, state, 0

    def label(self, number=None):
        return f'{self.kind}{self.season + 1}_{(self.round if number is None else number) + 1:02}'


class Seasons:
    """Builds every match of the seasons from the matches before it."""

    def __init__(self, app, settings, inputs):
        self.app, self.settings, self.boards = app, settings, inputs['boards']
        self.model = dict(models()[-1], offset={})
        self.rules = {**{key: settings[key] for key in ('suspensions', 'fatigue', 'injuries', 'injury_days', 'morale')},
                      'cards': settings['rule'], 'morale_change': MORALE_CHANGE, 'morale_range': MORALE_RANGE}
        team = self.boards['A']['teams'][0]
        self.people = {p['source_uid']: dict(positions=dict(zip(POSITIONS, p['attributes'])),
                                             ability=dict(current=p['native_profile'].get('current_ability') or 0))
                       for p in team['squad']}
        self.first_team = [uid for uid in inputs['first_team'] if uid in self.people]
        eleven = [team['players'][index]['source_uid'] for index in team['lineup']]
        self.cells = {name: [cell['position'] for cell in board['teams'][0]['phases'][0]] for name, board in self.boards.items()}
        self.preferred = {'A': eleven}
        if 'B' in self.boards:
            self.preferred['B'] = eleven_for([POSITION_FIELDS[p] for p in self.cells['B']], self.people, eleven)
        self.rounds = 2 * len(settings['opponents'])
        self.applies_state = settings['fatigue'] or settings['morale'] == 'result_delta'
        morale = OWN_MORALE if settings['morale'] == 'result_delta' else FIXED_MORALE
        self.lanes = [Lane(kind, season, rules.first_state(self.people, morale))
                      for season in range(settings['seasons']) for kind in ('SP' if settings['plain'] else 'S')]
        self.by_name = {f'{lane.kind}{lane.season + 1}': lane for lane in self.lanes}
        self.before = {}  # label -> the state of its season before that match
        self.playing, self.schedules, self.teams = {}, {}, {}
        self.lock = threading.Lock()

    total = property(lambda self: len(self.lanes) * self.rounds)

    def fixture(self, season, number):
        schedule = self.settings['schedule']
        if schedule['kind'] == 'save':
            return schedule['fixtures'][number]
        if season not in self.schedules:
            self.schedules[season] = made_up_schedule(len(self.settings['opponents']), self.settings['first_seed'], season,
                                                      schedule['start'], self.settings['rest_days'])
        return self.schedules[season][number]

    def seed(self, season, number):
        """The same for both kinds of a season, so that they are compared as pairs."""
        return (self.settings['first_seed'] + self.app.SEED_STEP * (season * self.rounds + number)) % 2 ** 32

    def opponent(self, row, own_team):
        """The club's team for this match. Some tactics are worked out against the own line-up of the day."""
        key, club = row['key'], row['club_uid']
        library, save_id = self.app.SAVE_LIBRARY, self.settings['save_id']
        if key and not key.startswith(INDEPENDENT):
            return library.opponent_team(save_id, key, row['side'], own_team)
        with self.lock:
            if club not in self.teams:
                self.teams[club] = (library.opponent_team(save_id, key, row['side'], own_team) if key else
                                    rules.coachless_team(self.app, library, save_id, club, row['name']))
            return copy.deepcopy(self.teams[club])

    def choose(self, tactic, condition, out):
        """Starters and bench: the usual eleven, changed where players are out or tired."""
        cells = self.cells[tactic]
        fit = [uid for uid in self.first_team if not any(out[uid])]
        keeper = any(self.people[uid]['positions']['gk'] >= NATURAL for uid in fit)
        # Reserve and youth players come in only when the first team cannot fill the side.
        pool = self.first_team if len(fit) >= 11 and keeper else self.people
        limit = self.settings['rotation']
        return select({uid: self.people[uid] for uid in pool}, cells, out, saved_starters=self.preferred[tactic],
                      bench_limit=self.settings['rule']['bench'], rotation=RestBelow(limit) if limit else None,
                      workload={uid: state['condition'] / 100 for uid, state in condition.items()})

    def build(self, lane, number, state):
        """A match's input, and what its result needs to be judged by."""
        app, settings = self.app, self.settings
        fixture = self.fixture(lane.season, number)
        row = settings['opponents'][fixture['opponent']]
        side = 0 if fixture['home'] else 1
        tactic = 'A' if lane.kind == 'P' else select_tactic_for_match(
            settings['switch'], is_home=fixture['home'], opponent_rank=row['rank'], opponent_strength=row['strength'],
            own_strength=settings['strength'])
        condition, out = rules.kickoff(state, fixture['when'], self.rules, self.model)
        chosen = self.choose(tactic, condition, out)
        board = app.SAVE_LIBRARY.select_squad(self.boards[tactic], 0, chosen['starters'], chosen['bench'], initial=True)
        opponent = self.opponent(row, board['teams'][0])
        eleven = {opponent['players'][index].get('source_uid') for index in opponent['lineup']}
        if len(eleven) != 11 or None in eleven or (opponent.get('roster_source') or {}).get('club_uid') != row['club_uid']:
            raise ValueError(f"无法确认 {row['name']} 的首发阵容，赛季无法继续")
        rules.set_opponent(app, board, opponent, settings['save_id'], side)
        for team in board['teams']:
            team.pop('squad', None)
        if side and 'experimental_execution' in board:
            board['experimental_execution'].reverse()
        if self.applies_state:
            board['save_player_state'] = rules.player_state(
                board['teams'], side, condition, state['morale'],
                dict(morale=OPPONENT_MORALE) if settings['morale'] == 'result_delta' else None)
        board = app.validate_scenario(board)
        team = board['teams'][side]
        starters = [condition[uid]['condition'] for uid in chosen['starters']]
        return board, dict(
            when=fixture['when'], round=number + 1, side=side, condition=condition, rules=self.rules,
            uids={p['native_id']: p['source_uid'] for p in team['players'][:team['roster_size']]},
            notes=dict(kind=lane.kind, season=lane.season, round=number, opponent=fixture['opponent'], home=fixture['home'],
                       day=fixture['when'][:10], tactic=tactic, condition=round(sum(starters) / 1100, 1),
                       suspended=[uid for uid in self.first_team if out[uid][0]],
                       injured=[uid for uid in self.first_team if out[uid][1]],
                       rotated=[[c['previous_uid'], c['uid']] for c in chosen['changes'] if c['reason'] == 'rotation']))

    def scenario(self, label):
        """The input of a finished or current match, for the checks after a resume."""
        lane, number = self.place(label)
        return self.build(lane, number, self.before[label])[0]

    def place(self, label):
        name, number = label.split('_')
        return self.by_name[name], int(number) - 1

    def group(self, label):
        """After a resume one match of each season is checked in full at once, the others beside the play."""
        return label.split('_')[0]

    def due(self):
        """The seasons whose next match is in the earliest unfinished round."""
        waiting = [lane for lane in self.lanes if lane.round < self.rounds]
        first = min((lane.round for lane in waiting), default=0)
        return [lane for lane in waiting if lane.round == first]

    def prepare(self, lane, directory):
        label = lane.label()
        board, match = self.build(lane, lane.round, lane.state)
        config, encoded = directory/f'{label}.bin', self.app.encode_scenario(board)
        if not match_files.exists(directory, config.name):
            config.write_bytes(encoded)
        elif not self.app.legality.same_input(encoded, match_files.restore(directory, config.name)):
            raise ValueError('重新计算的比赛输入与保存的不同，请新建实验')
        self.playing[label] = match
        self.before[label] = lane.state
        return dict(key=f'{label}:{self.seed(lane.season, lane.round)}', variant=label, seed=self.seed(lane.season, lane.round),
                    position_names={p['mask']: p['id'] for p in self.app.POSITIONS.values()}, episode=None,
                    event_details=True, event_telemetry=False, scenario=board, config=config, path=directory/f'{label}_seed_{self.seed(lane.season, lane.round)}.jsonl')

    def finish(self, run):
        """Take a finished match into its season and note in it what the page shows."""
        label = run['variant']
        lane, number = self.place(label)
        match = self.playing[label]
        lane.state, happened = rules.advance(lane.state, match, run)
        lane.round = number + 1
        del self.playing[label]
        run['season'] = {**match['notes'], **happened}

    def restore(self, job, progress):
        """Work the seasons out again from the finished matches. False if the user stops it."""
        runs = {run['variant']: run for run in job['runs']}
        done = 0
        for lane in self.lanes:
            while lane.round < self.rounds and lane.label() in runs:
                if job.get('_cancel'):
                    return False
                progress(done, len(runs))
                label = lane.label()
                board, match = self.build(lane, lane.round, lane.state)
                if not self.app.legality.same_input(self.app.saved_input(job, f'{label}.bin', False), self.app.encode_scenario(board)) or \
                        runs[label]['seed'] != self.seed(lane.season, lane.round):
                    raise ValueError('重新计算的比赛输入与保存的不同，请新建实验')
                self.before[label] = lane.state
                lane.state, _ = rules.advance(lane.state, match, runs[label])
                lane.round += 1
                done += 1
        if done != len(runs):
            raise ValueError('比赛记录的顺序不完整')
        return True


def play(job, runner, settings, result, progress):
    """Play round after round of all seasons until they are over or the run is stopped."""
    seasons = job['_planned']
    app, directory = seasons.app, job['_dir']
    problems = []

    def take(run):
        if not run.get('failed'):
            try:
                seasons.finish(run)
            except ValueError as error:
                problems.append(error)
                return
        result(run)

    with app.LOCK:
        job['season_report'] = report(job['season'], job['runs'])
    with getattr(runner, 'hold_engines', contextlib.nullcontext)():
        while lanes := seasons.due():
            with app.LOCK:
                job['stage'] = f'第 {lanes[0].round + 1} / {seasons.rounds} 轮'
                app.persist(job)
            tasks = []
            for lane in lanes:
                if runner.stop.is_set():
                    return
                tasks.append(seasons.prepare(lane, directory))
            with app.LOCK:
                # A match in play is named on the page by these; a finished one has them itself.
                job['season_now'] = {label: match['notes'] for label, match in seasons.playing.items()}
            try:
                runner.run(tasks, take, progress)
            finally:
                # Also when the engine ends the run: the table shows every match that was kept.
                with app.LOCK:
                    del job['season_now']
                    job['season_report'] = report(job['season'], job['runs'])
            if problems:
                raise problems[0]
            if runner.stop.is_set() or job['failures']:
                return
        with app.LOCK:
            job['stage'] = None


# The table ------------------------------------------------------------------

def report(settings, runs):
    """Figures per season. Ranges are over whole seasons, never over matches."""
    rounds = 2 * len(settings['opponents'])
    tables, split = {}, {}
    for run in runs:
        notes = run['season']
        side = 0 if notes['home'] else 1
        scored, conceded = run['result']['score'][side], run['result']['score'][1 - side]
        shots = [team['xg'] for team in run['statistics']['teams']]
        counted = dict(played=1, won=int(scored > conceded), drawn=int(scored == conceded), lost=int(scored < conceded),
                       scored=scored, conceded=conceded, xg=shots[side], xga=shots[1 - side],
                       points=3 if scored > conceded else int(scored == conceded),
                       yellow=sum(card['yellow'] for card in notes['cards']), red=sum(card['red'] for card in notes['cards']),
                       suspended=len(notes['suspended']), injured=len(notes['injured']), hurt=len(notes['injuries']),
                       rotated=len(notes['rotated']), **({'other_seeds': 1} if 'played_seed' in run else {}))
        tables.setdefault(notes['kind'], {}).setdefault(notes['season'], Counter()).update(counted)
        if notes['kind'] == 'S':
            split.setdefault(notes['tactic'], Counter()).update(counted)
    kinds = {}
    for kind, seasons in tables.items():
        whole = [table for _, table in sorted(seasons.items()) if table['played'] == rounds]
        kinds[kind] = dict(
            seasons=[dict(season=season, **table) for season, table in sorted(seasons.items())], complete=len(whole),
            points=rules.average([table['points'] for table in whole]),
            lowest=min((table['points'] for table in whole), default=None),
            highest=max((table['points'] for table in whole), default=None))
    return dict(rounds=rounds, kinds=kinds, split=split, difference=difference(tables, rounds) if settings['plain'] else None)


def difference(tables, rounds):
    """Points per season with tactic B's matches minus the same seasons with tactic A only.

    A season in which a match had to be played with another seed has no equal partner and is left out."""
    main, plain = tables.get('S', {}), tables.get('P', {})
    pairs = [main[season]['points'] - plain[season]['points'] for season in sorted(main.keys() & plain.keys())
             if main[season]['played'] == plain[season]['played'] == rounds
             and not (main[season].get('other_seeds') or plain[season].get('other_seeds'))]
    value = rules.average(pairs)
    if value:
        value['verdict'] = None if value['low'] is None else 'better' if value['low'] > 0 else 'worse' if value['high'] < 0 else 'none'
    return value


# Requests -------------------------------------------------------------------

def require_free(library):
    if library.real_active:
        raise ValueError('请等待真实AI战术生成完成')
    if library.active:
        raise ValueError('请等待存档／对手解析完成')


def running(jobs):
    """Whether a season is running or waits to: it reads the save again for every round."""
    return any(job.get('season') and job['status'] in ('queued', 'running') for job in jobs)


def dialog_options(app, save_id, club):
    """What the dialog needs to know about the club's league."""
    league = league_of(app, save_id, club)
    rule = rules.rule_for(league['database_id'])
    names = [rule['id'], *(known['id'] for known in rules.LEAGUE_RULES.values() if known['id'] != rule['id'])]
    return dict(rounds=2 * len(league['clubs']), schedule=bool(league['fixtures']), season=league['season'],
                rule=rule_label(rule), rules=[dict(id=name, label=RULE_LABELS[name]) for name in names[1:]],
                max_seasons=MAX_SEASONS)


def start(app, data):
    """Check a request and add the experiment to the queue."""
    app.desktop_engine.require_available(app.ENGINE_COMPATIBILITY)
    library = app.SAVE_LIBRARY
    require_free(library)
    scenario = app.validate_scenario(data['scenario'])
    save_id, club = data['save_id'], app.integer(data.get('club_uid'), 0, 0xffffffff, '己方球队')
    own = scenario['teams'][0]
    if own.get('roster_source') != {'id': save_id, 'club_uid': club} or not own.get('squad'):
        raise ValueError('己方阵容与所选存档或球队不一致，请重新载入')
    if any(own['players'][index].get('source_uid') is None for index in own['lineup']):
        raise ValueError('己方首发中有球员不在存档名单内，请重新载入球队')
    if app.enabled_pool(scenario):
        raise ValueError('战术列表中的对手仅支持自由推演，存档对战不可用')
    for key in ('away_tactic_pool', 'native_generation', 'save_player_state', 'save_morale_fallback'):
        scenario.pop(key, None)
    settings = options(app, data)
    boards = {'A': scenario}
    if settings['switch']['mode'] != 'off':
        boards['B'] = second_tactic(app, data, scenario, save_id, club)
    league = league_of(app, save_id, club)
    schedule = data.get('schedule', 'save')
    if schedule not in ('save', 'made_up'):
        raise ValueError('赛程选项无效')
    if schedule == 'save' and not league['fixtures']:
        schedule = 'made_up'
    mode, (first,) = app.match_seeds(data, 1)
    app.legality.require(app, *boards.values())
    settings.update(save_id=save_id, club_uid=club, club=own['name'], seed_mode=mode, first_seed=first,
                    rule=chosen_rule(app, data, league['database_id']), strength=round(team_strength(own), 3),
                    schedule=dict(kind=schedule, season=league['season']),
                    tactics={name: board['teams'][0]['tactic_name'] for name, board in boards.items()},
                    players={str(p['source_uid']): p['name'] for p in own['squad']})
    rounds = 2 * len(league['clubs'])
    total = settings['seasons'] * rounds * (2 if settings['plain'] else 1)
    app.require_space(app.RUNS, additional_bytes=total * 3 * 1024 ** 2)
    workers = app.experiment_workers(data)
    with app.LOCK:
        require_free(library)
        name = app.new_experiment_name(data, app.desktop_experiment_names.base(
            app, 'season', [(own.get('tactic_name'), app.desktop_experiment_names.words.content(own))], club=own['name']))
        key = secrets.token_hex(6)
        directory = app.RUNS/f'{datetime.now():%Y%m%d_%H%M%S}_{key}'
        directory.mkdir()
        job = {'batch_schema': 1, 'fork_version': FORK_VERSION, 'pack_logs': True, 'id': key, 'status': 'queued', 'preparing': True, 'stage': '正在准备赛季对手',
               'workers': workers, 'completed': 0, 'total': total, 'runs': [], 'metrics': {}, 'failures': [], 'active': [],
               'created': time.time(), 'output_dir': str(directory), '_dir': directory, '_cancel': False, **name,
               'experiment_type': 'season', 'mode': 'single', 'season': settings, 'event_details': True,
               'event_telemetry': False, 'seed_mode': mode, 'runtime_mode': 'reused_native_worker',
               'engine_compatibility': copy.deepcopy(app.ENGINE_COMPATIBILITY),
               'tactic_snapshots': {name: app.experiment_context.tactic_description(board) for name, board in boards.items()}}
        app.JOBS[key] = job
        app.persist(job)
    app.POOL.submit(prepare, app, job, boards, league)
    return {'id': key}


def prepare(app, job, boards, league):
    """Read the opponents, fix the seasons' settings on disk and hand over what plays them."""
    if not app.picked_up(job):
        return

    def stage(text):
        with app.LOCK:
            if job.get('_cancel'):
                raise CancelledError
            job['stage'] = text
            app.persist(job)
    try:
        library, settings = app.SAVE_LIBRARY, copy.deepcopy(job['season'])
        save_id, club = settings['save_id'], settings['club_uid']
        stage('正在读取对手战术')
        found = library.inspect_opponents(save_id, club)
        rows = {}
        for row in found['opponents']:
            if row.get('available') and row['club_uid'] in league['clubs'] and row.get('source_kind') != 'original_ai_generation':
                rows.setdefault(row['club_uid'], row)
        names = {row['club_uid']: row['name'] for row in [*found.get('requested_teams', ()), *found['opponents']]}
        stage('正在读取对手球员')
        folder = library.folder(save_id)
        library.ensure_rosters(folder, [club, *league['clubs']], cancelled=lambda: job.get('_cancel', False))
        opponents = []
        for number, uid in enumerate(league['clubs'], 1):
            stage(f"正在准备对手 {number} / {len(league['clubs'])}")
            row = rows.get(uid, {})
            name = names.get(uid, str(uid))
            opponents.append(dict(club_uid=uid, name=name, key=row.get('fixture_key', row.get('key')), side=row.get('side', 1)))
        inputs = dict(boards=boards, first_team=first_team(folder, club, boards['A']['teams'][0]))
        # Only the teams are needed yet, to rank the clubs.
        teams = Seasons(app, {**settings, 'opponents': opponents}, inputs)
        checked = []
        for number, row in enumerate(opponents, 1):
            stage(f'正在比较对手实力 {number} / {len(opponents)}')
            team = teams.opponent(row, boards['A']['teams'][0])
            row['strength'] = round(team_strength(team), 3)
            checked.append((row['name'], team))
        # A season must not stop halfway because of a later opponent. What the game itself gave a club is only a note.
        app.legality.refuse([(name, app.legality.judge(app, team)) for name, team in checked])
        notes = app.legality.game_notes(app, checked)
        for rank, row in enumerate(sorted(opponents, key=lambda row: (-row['strength'], row['club_uid'])), 1):
            row['rank'] = rank
        settings['opponents'] = opponents
        if settings['schedule']['kind'] == 'save':
            place = {row['club_uid']: index for index, row in enumerate(opponents)}
            settings['schedule']['fixtures'] = [dict(opponent=place[f['club']], home=f['home'], when=f['when'])
                                                for f in league['fixtures']]
        else:
            settings['schedule']['start'] = league['date']
        source = library.status(save_id)
        content = json.dumps(inputs, ensure_ascii=False).encode('utf8')
        # The saved seasons must read back identically, or a resume would refuse them.
        settings = json.loads(json.dumps(settings))
        provenance = {
            'legality': app.legality.RULES, 'host_sha256': app.desktop_engine.sha(app.native_host()),
            'fixture_sha256': hashlib.sha256((app.NATIVE/'fixtures/match.pkm').read_bytes()).hexdigest(),
            'native_dll_sha256': app.ENGINE_DLL_SHA256,
            'engine_resource_fingerprint': app.ENGINE_COMPATIBILITY['resource_fingerprint'],
            'engine_compatibility': copy.deepcopy(app.ENGINE_COMPATIBILITY), 'seed_mode': settings['seed_mode'], 'seeds': [],
            'event_details': True, 'event_telemetry': False, 'config_hashes': {}, 'season': settings,
            'season_inputs_sha256': hashlib.sha256(content).hexdigest(),
            'save_source': {k: source[k] for k in ('id', 'source', 'source_sha256', 'date', 'build')}}
        with app.LOCK:
            if job.get('_cancel'):
                raise CancelledError
            (job['_dir']/INPUTS).write_bytes(content)
            (job['_dir']/'provenance.json').write_text(json.dumps(provenance, ensure_ascii=False), encoding='utf8')
            job.update(season=settings, rule_notes=notes, preparing=False, stage=None, _planned=Seasons(app, settings, json.loads(content)))
            app.persist(job)
        app.POOL.submit(app.execute, job, [], [])
    except CancelledError:
        with app.LOCK:
            job.update(status='cancelled', preparing=False, stage='已取消比赛准备', finished=time.time())
            app.released(job)
            app.persist(job)
    except Exception as error:
        with app.LOCK:
            job.update(status='error', preparing=False, stage='比赛准备失败', error=str(error), finished=time.time())
            app.released(job)
            app.persist(job)


def first_team(folder, club, team):
    """The first-team squad, and whoever else the user has named for the match."""
    members = [p['unique_id'] for p in json.loads((folder/'rosters'/f'{club}.json').read_text(encoding='utf8'))
               if p.get('unique_id') is not None and p.get('team_slot') == 0]
    named = [p['source_uid'] for p in team['players'][:team['roster_size']]]
    everyone = members if len(members) >= 11 else [p['source_uid'] for p in team['squad']]
    return sorted({*everyone, *named})


def resume_refusal(job):
    if job['season'].get('schema') != SCHEMA:
        return '由早期版本生成，此版本无法继续'
    if 'opponents' not in job['season']:
        return '比赛准备尚未完成，请新建实验'
    # The match that ended it is not kept and would come out the same again.
    if job.get('status') == 'error' and str(job.get('error') or '').endswith('赛季无法继续'):
        return job['error']


def resume(app, job, provenance, waited=True):
    """The seasons of a saved experiment. restore() then brings them to where they stopped."""
    library, settings = app.SAVE_LIBRARY, job['season']
    require_free(library)
    if settings != provenance.get('season'):
        raise ValueError('赛季设置已改变，无法续跑')
    if not waited and job['status'] != 'paused' and job['completed'] >= job['total']:
        raise ValueError('该实验已经完成')
    content = (job['_dir']/INPUTS).read_bytes()
    if hashlib.sha256(content).hexdigest() != provenance['season_inputs_sha256']:
        raise ValueError('保存的战术输入已改变')
    library.check_binding(library.folder(settings['save_id']))
    if library.status(settings['save_id']).get('source_sha256') != provenance['save_source']['source_sha256']:
        raise ValueError('存档已改变，无法续跑')
    inputs = json.loads(content)
    app.legality.require(app, *inputs['boards'].values())
    job['_planned'] = Seasons(app, settings, inputs)
    return job['_planned']
