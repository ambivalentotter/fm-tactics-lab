"""Rules and running state of a simulated season, used by the app and by the season script.

Everything here is a pure function of its arguments, or changes only the tables it is given.
Players are named by their UID in the save. A competition's yellow cards and bans are kept apart
from those of other competitions; a ban for a red card counts for every domestic match.
"""
import copy
from collections import Counter
from datetime import date, datetime, timedelta
import math

# One table of league rules, by the competition's id in the game's database.
# thresholds: [yellow cards, last round in which reaching them brings a ban, matches].
# bench: substitutes that may be named; the engine takes 12 at most.
# assumed: the length of a ban for a straight red card is a typical one, not a fixed rule.
WHOLE_SEASON = 80  # more rounds than any league has, and more yellow cards than a player can collect
LEAGUE_RULES = {
    11: dict(id='premier_league', thresholds=[[5, 19, 1], [10, 32, 2], [15, WHOLE_SEASON, 3]],
             straight_red_games=3, bench=9, assumed=False),
    67: dict(id='la_liga', thresholds=[[n, WHOLE_SEASON, 1] for n in range(5, 39, 5)],
             straight_red_games=1, bench=12, assumed=False),
    32: dict(id='serie_a', thresholds=[[n, WHOLE_SEASON, 1] for n in (5, 10, 14, 17, *range(19, 39))],
             straight_red_games=1, bench=12, assumed=False),
    22: dict(id='bundesliga', thresholds=[[n, WHOLE_SEASON, 1] for n in range(5, 35, 5)],
             straight_red_games=2, bench=9, assumed=True),
    16: dict(id='ligue_1', thresholds=[[n, WHOLE_SEASON, 1] for n in range(5, 35, 5)],
             straight_red_games=2, bench=9, assumed=True),
}
# Calendars name a competition by another id, the save's own. The other three are not known, so nothing is assumed for them.
COMPETITION_THRESHOLDS = {7: LEAGUE_RULES[11]['thresholds'], 51: LEAGUE_RULES[67]['thresholds']}
GENERAL_BENCH = 12


def every(step, length=1):
    return [[n, WHOLE_SEASON, length] for n in range(step, WHOLE_SEASON, step)]


def rule_for(database_id):
    """The rules of a league. A league without an entry gets the general rule, which names itself."""
    known = LEAGUE_RULES.get(database_id)
    return copy.deepcopy(known) if known else dict(
        id='general', thresholds=every(5), straight_red_games=1, bench=GENERAL_BENCH, assumed=True)


def rule_by_name(name):
    return next((copy.deepcopy(rule) for rule in LEAGUE_RULES.values() if rule['id'] == name), None)


# Cards, bans and injuries ---------------------------------------------------

def book(tally, bookings, round_number, rules):
    old = tally
    tally += bookings
    ban = sum(length for threshold, cutoff, length in rules
              if old < threshold <= tally and round_number <= cutoff)
    return tally, ban


def availability(players, bans, red, out_until, competition, day):
    """uid -> (suspended, injured) on the day of a match."""
    return {uid: (bans[uid][competition] > 0 or red[uid] > 0,
                  bool(out_until[uid] and day < out_until[uid])) for uid in players}


def serve_bans(players, bans, red, competition):
    """Serve one match of each ban. Call it before the match's own cards are entered."""
    for uid in players:
        if red[uid] > 0:
            red[uid] -= 1
        elif bans[uid][competition] > 0:
            bans[uid][competition] -= 1


def enter_cards(totals, side, uids, yellows, bans, red, competition, round_number, thresholds, straight_red_games):
    """Enter a match's cards from the engine's final player totals, which also cover bookings missing from the feed.

    With a second yellow card neither of the two counts towards the yellow-card limits.
    """
    cards = []
    for player in totals:
        yellow, sent_off = player.get('yellow_cards', 0), player.get('red_cards', 0)
        if player['side'] != side or not (yellow or sent_off):
            continue
        uid = uids[player['native_id']]
        double = sent_off and yellow >= 2
        yellows[uid][competition], extra = book(
            yellows[uid][competition], 0 if double else yellow, round_number, thresholds)
        bans[uid][competition] += extra
        sent = (1 if double else straight_red_games) if sent_off else 0
        red[uid] += sent
        cards.append(dict(uid=uid, yellow=yellow, red=sent_off, cumulative=yellows[uid][competition],
                          new_ban=extra + sent))
    return cards


def enter_injuries(injuries, side, uids, out_until, day, days):
    entered = []
    for event in injuries:
        if event['side'] == side:
            uid = uids[event['native_id']]
            out_until[uid] = (date.fromisoformat(day) + timedelta(days=days)).isoformat()
            entered.append(dict(uid=uid, minute=event['nominal_minute'], projected_return=out_until[uid]))
    return entered


# Condition, fatigue and morale ----------------------------------------------

def recover(states, model, minutes, gap_hours):
    """Condition and fatigue of every player at the next kick-off."""
    from fm27_schedule_recovery import predict
    return {uid: predict(model, uid, state, minutes.get(uid, 0), gap_hours) for uid, state in states.items()}


def interval_morale(finished, kickoff_gap_hours):
    """Coruna paired kickoffs. Outside observed intervals, carry the native value."""
    if kickoff_gap_hours is None or not 63 <= kickoff_gap_hours <= 337:
        return finished
    retained = 2 ** (-kickoff_gap_hours / 168)
    return round(18 + (finished - 18) * retained)


def morale_after(morale, change, low=1, high=20):
    return max(low, min(high, morale + change))


def player_state(teams, side, states, morale, opponents=None):
    """The state each nominated player starts the match with. The other team starts fully fit."""
    import fm27_profiles as profiles
    result = {}
    for team_side, team in enumerate(teams):
        for player in team['players'][:team['roster_size']]:
            uid = player.get('source_uid')
            if type(uid) is not int or uid <= 0:
                raise ValueError('比赛名单中有球员没有存档编号，无法写入体能和士气')
            values = profiles.CONTROLLED_START.copy()
            values.update(dict(states[uid], morale=morale[uid]) if team_side == side else opponents or {})
            result[str(uid)] = values
    return result


# Teams ----------------------------------------------------------------------

def coachless_team(app, library, save_id, club, title):
    """A club whose coach's tactic cannot be read: the tool's default formation with the club's own players."""
    import desktop_static_plans
    team = copy.deepcopy(app.DEFAULT['teams'][1])
    team['name'] = title
    desktop_static_plans.roster(library, save_id, club, team)
    return team


def set_opponent(app, board, opponent, save_id, side):
    """Put the opponent on the board, with the opposition instructions meant for it, and take the right venue."""
    app.match_opposition(board['teams'][0], board['teams'][1], opponent, save_id)
    board['teams'][1] = opponent
    if side:
        board['teams'] = [app.transplant_team(opponent, 0), app.transplant_team(board['teams'][0], 1)]


# One season of the app ------------------------------------------------------

LEAGUE = 'league'
FULLY_FIT = dict(condition=10000, fatigue_raw=0)


def first_state(players, morale):
    return dict(condition={uid: dict(FULLY_FIT) for uid in players}, minutes={}, played=None,
                morale={uid: morale for uid in players}, yellows={uid: Counter() for uid in players},
                bans={uid: Counter() for uid in players}, red=Counter(), out_until=dict.fromkeys(players))


def kickoff(state, when, rules, model):
    """What the players bring to a match: condition, and who may not play."""
    condition = state['condition']
    if rules['fatigue'] and state['played']:
        gap = (datetime.fromisoformat(when) - datetime.fromisoformat(state['played'])).total_seconds() / 3600
        condition = recover(condition, model, state['minutes'], gap)
    out = availability(condition, state['bans'], state['red'], state['out_until'], LEAGUE, when[:10])
    return condition, {uid: (rules['suspensions'] and suspended, rules['injuries'] and injured)
                       for uid, (suspended, injured) in out.items()}


def advance(state, match, result):
    """The state after a match, and what happened to the players. The given state is left as it was.

    match: when, round, side, condition (at kick-off), uids (engine id -> UID of the nominated
    players) and the season's rules. result: the finished match as the runner reports it.
    """
    state, rules, events = copy.deepcopy(state), match['rules'], result.get('events') or {}
    side, uids, day = match['side'], match['uids'], match['when'][:10]
    minutes, totals = {}, events.get('native_player_totals')
    if totals is None:
        raise ValueError('比赛记录缺少球员红黄牌，赛季无法继续')
    if rules['fatigue']:
        played = events.get('playing_time')
        minutes = {uids.get(p['native_id']): p['minutes'] for p in (played or {}).get('players', ()) if p['side'] == side}
        if minutes.keys() != set(uids.values()):
            raise ValueError('比赛记录缺少出场时间，赛季无法继续')
        check_condition(events, match)
    if rules['injuries'] and events.get('registered_match_injuries') is None:
        raise ValueError('比赛记录缺少伤病，赛季无法继续')
    serve_bans(state['condition'], state['bans'], state['red'], LEAGUE)
    injuries = enter_injuries(events['registered_match_injuries'], side, uids, state['out_until'], day,
                              rules['injury_days']) if rules['injuries'] else []
    cards = enter_cards(totals, side, uids, state['yellows'], state['bans'], state['red'], LEAGUE,
                        match['round'], rules['cards']['thresholds'], rules['cards']['straight_red_games'])
    if not rules['suspensions']:
        for card in cards:
            card['new_ban'] = 0
    scored, conceded = (result['result']['score'][i] for i in (side, 1 - side))
    if rules['morale'] == 'result_delta':
        change = rules['morale_change']['W' if scored > conceded else 'L' if scored < conceded else 'D']
        for uid in state['morale']:
            state['morale'][uid] = morale_after(state['morale'][uid], change, *rules['morale_range'])
    state.update(condition=match['condition'], minutes=minutes, played=match['when'])
    return state, dict(cards=cards, injuries=injuries)


def check_condition(events, match):
    """The match must have started with the condition that was asked for."""
    seen = {match['uids'].get(p['native_id']): p['percent'][0] for p in
            (events.get('live_condition') or {}).get('players', ()) if p['side'] == match['side'] and p['percent']}
    if any(seen.get(uid) is None or abs(seen[uid] * 100 - match['condition'][uid]['condition']) > 6
           for uid in match['uids'].values()):
        raise ValueError('球员开赛体能与设定不同，赛季无法继续')


# Figures over seasons -------------------------------------------------------

def t_limit(df, share=.95):
    """The value that Student's t with whole degrees of freedom stays within, both ways, with this chance."""
    def inside(t):
        angle = math.atan(t / math.sqrt(df))
        sine, cosine = math.sin(angle), math.cos(angle)
        total = term = 1. if df % 2 == 0 else cosine
        for n in range(2 if df % 2 == 0 else 3, df - 1, 2):
            term *= cosine ** 2 * (n - 1) / n
            total += term
        if df % 2 == 0:
            return sine * total
        return 2 / math.pi * (angle + (sine * total if df > 1 else 0))
    low, high = 0., 1.
    while inside(high) < share:
        high *= 2
    for _ in range(80):
        middle = (low + high) / 2
        low, high = (middle, high) if inside(middle) < share else (low, middle)
    return high


def average(values):
    """The mean of whole seasons and its 95 % range. One season has no range."""
    n = len(values)
    if not n:
        return None
    mean = sum(values) / n
    if n == 1:
        return dict(mean=mean, n=1, low=None, high=None)
    error = math.sqrt(sum((v - mean) ** 2 for v in values) / (n - 1) / n) * t_limit(n - 1)
    return dict(mean=mean, n=n, low=mean - error, high=mean + error)
