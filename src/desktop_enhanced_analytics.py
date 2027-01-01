"""What the detailed analysis of an experiment needs from its matches and match inputs.

- goals by 15 minutes, on the minute the game displays
- the tested team's own players: matches, minutes, goals, assists, cards, condition at the end
- opponents grouped by strength

The page works out the team figures itself, with the functions of its A/B card, so both always agree.
"""
from collections import Counter
import json

from desktop_season_suite import team_strength
from fm27_match_events import goal_minute

BANDS = ((15, '1–15'), (30, '16–30'), (45, '31–45+'), (60, '46–60'), (75, '61–75'), (90, '76–90+'), (120, 'extra'))
POSITION_GROUPS = {'GK': 'GK', 'DM': 'DM', 'AMC': 'AM', 'AML': 'WING', 'AMR': 'WING', 'ST': 'FWD',
                   'D': 'DEF', 'WB': 'DEF', 'M': 'MID'}
# A player's first attributes are the ratings for these positions.
NATURAL = ('GK', '', 'DL', 'DC', 'DR', 'DMC', 'ML', 'MC', 'MR', 'AML', 'AMC', 'AMR', 'ST', 'WBL', 'WBR')


def offered(job):
    """Whole matches of one tactic or two. The labs, set pieces and seasons have results of their own."""
    return not (job.get('tactical_screen') or job.get('attribute_screen') or job.get('preparing')
                or job.get('experiment_type') in ('setpiece_episode', 'season'))


def position_group(position):
    return next((POSITION_GROUPS[position[:size]] for size in (3, 2, 1) if position[:size] in POSITION_GROUPS), None)


def best_position(player):
    """For players who come on: where they are rated highest."""
    ratings = player.get('attributes', [])[:len(NATURAL)]
    return NATURAL[ratings.index(max(ratings))] if ratings else ''


def counted_matches(job, quality=None, venue=None):
    """(match, group, side, team quality) as abMatches picks them on the page: with two rounds only the latest.

    With a quality or a venue ('H' or 'A') only the matches there, as abFiltered does.
    """
    schedule, runs = job.get('schedule') or {}, job['runs']
    for stage in reversed(job.get('test_rounds') or []):
        seeds = set(stage['seeds'])
        if any(run['seed'] in seeds for run in runs):
            runs = [run for run in runs if run['seed'] in seeds]
            break
    counted = []
    # In a fixed order, so that the result is the same before and after a restart.
    for run in sorted(runs, key=lambda run: (run['seed'], run['variant'])):
        game = schedule.get(run['variant']) or {}
        group = game.get('group', run['variant'])
        if group in ('A', 'B') and quality in (None, game.get('matchup')) and venue in (None, game.get('venue', 'H')):
            counted.append((run, group, game.get('tested_side', 0), game.get('matchup')))
    return counted


def read_scenario(directory, variant):
    """A match input as it was saved, or None."""
    try:
        return json.loads((directory / f'{variant}.json').read_text(encoding='utf8'))
    except (OSError, ValueError):
        return None


def strength_groups(job, scenario):
    """Opponents in three groups by the attributes of their starting eleven, in two if there are fewer than six."""
    games = {}
    for variant, game in (job.get('schedule') or {}).items():
        games.setdefault(game.get('opponent_key'), (variant, game))
    if len(games) < 2:
        return []
    rows = []
    for key, (variant, game) in games.items():
        try:
            rows.append((team_strength(scenario(variant)['teams'][1 - game['tested_side']]), str(key), game.get('opponent') or ''))
        except (KeyError, IndexError, TypeError, ZeroDivisionError):
            return []
    rows.sort(key=lambda row: (-row[0], row[1]))
    if rows[0][0] == rows[-1][0]:
        return []
    names = ('top', 'middle', 'bottom') if len(rows) >= 6 else ('stronger', 'weaker')
    cuts = [round(len(rows) * part / len(names)) for part in range(len(names) + 1)]
    return [{'id': name, 'keys': [row[1] for row in rows[low:high]], 'names': [row[2] for row in rows[low:high]]}
            for name, low, high in zip(names, cuts, cuts[1:])]


def goal_times(run):
    """(side, minute) of every goal that stood, or None if they do not add up to the score.

    Without player events the changes of the score still tell when goals fell.
    """
    events, score = run.get('events') or {}, run['result']['score']
    if events.get('collected') and events.get('scorers_verified_against_native_totals') is not False:
        found = [(goal['side'], goal) for goal in events['goals'] if not goal.get('cancelled')]
    else:
        found, before = [], [0, 0]
        for change in run.get('score_changes') or ():
            for side in (0, 1):
                more = change['score'][side] - before[side]
                found += [(side, change)] * max(0, more)
                for _ in range(-more):
                    last = max((i for i, (scored, _) in enumerate(found) if scored == side), default=None)
                    if last is None:
                        return None
                    del found[last]
            before = change['score']
    if [sum(scored == side for scored, _ in found) for side in (0, 1)] != list(score):
        return None
    length = (events.get('playing_time') or {}).get('match_minutes', 90)
    return [(side, goal_minute(goal, length)) for side, goal in found]


def bands(matches):
    """Goals by 15 minutes. Several team qualities count equally, as in the page's totals."""
    parts, counts, unknown = Counter(), Counter(), 0
    for run, _, own, quality in matches:
        times = goal_times(run)
        if times is None:
            continue
        parts[quality] += 1
        for side, minute in times:
            if minute is None:
                unknown += 1
            else:
                name = next((name for last, name in BANDS if minute <= last), 'extra')
                counts[name, side == own, quality] += 1
    rows = []
    for _, name in BANDS:
        scored, conceded = ([counts[name, ours, quality] for quality in parts] for ours in (True, False))
        if name == 'extra' and not any(scored + conceded):
            continue
        season = [38 * sum(count / n for count, n in zip(side, parts.values())) / max(1, len(parts)) for side in (scored, conceded)]
        rows.append({'band': name, 'scored': sum(scored), 'conceded': sum(conceded),
                     'scored_38': season[0], 'conceded_38': season[1]})
    return {'matches': sum(parts.values()), 'unknown': unknown, 'rows': rows}


class Squad:
    """The tested team's players. The same person keeps one row home and away, and namesakes get a row each."""

    def __init__(self, scenario):
        self.rosters, self.rows, self.scenario = {}, {}, scenario

    def roster(self, variant, side):
        """Players by the id they have in the events of this match input, and the ids of the starting eleven."""
        if variant not in self.rosters:
            people, starting = {}, []
            try:
                document = self.scenario(variant)
                team, generated = document['teams'][side], 'native_generation' in document
                ids = [player.get('source_uid', player['native_id']) if generated else player['native_id'] for player in team['players']]
                places = dict(zip(team['lineup'][:11], (cell['position'] for cell in team['phases'][0])))
                for index, player in enumerate(team['players'][:team.get('roster_size')]):
                    uid = player.get('source_uid')
                    # Without a save the place in the squad list names the person: the native id differs home and away.
                    people[ids[index]] = {'key': ('uid', uid) if uid else ('place', index), 'name': player['name'],
                                          'position': places.get(index) or best_position(player)}
                starting = [ids[index] for index in places]
            except (KeyError, IndexError, TypeError):
                people, starting = {}, []
            self.rosters[variant] = people, starting
        return self.rosters[variant]

    def row(self, run, side, native_id, event=None):
        person = self.roster(run['variant'], side)[0].get(native_id) or {'key': (side, native_id), 'name': '', 'position': ''}
        row = self.rows.get(person['key'])
        if row is None:
            row = self.rows[person['key']] = {
                'name': person['name'], 'position': '', 'variant': run['variant'], 'side': side, 'native_id': native_id,
                'matches': 0, 'minutes': 0, 'goal_minutes': 0, 'card_minutes': 0, 'goals': 0, 'assists': 0, 'own_goals': 0,
                'yellow': 0, 'red': 0, 'timed': dict.fromkeys(('goals', 'assists', 'yellow', 'red'), 0), 'condition': []}
        event = event or {}
        row['name'] = row['name'] or event.get('name', '')
        row['position'] = row['position'] or person['position'] or event.get('ip_position', '')
        return row

    def add(self, run, side):
        """One match with player events."""
        events, variant = run['events'], run['variant']
        goals, cards = events.get('scorers_verified_against_native_totals') is not False, events.get('cards_verified_against_native_totals') is not False
        timed = events.get('playing_time')
        if timed:
            played = {player['native_id']: player['minutes'] for player in timed['players'] if player['side'] == side and player['minutes'] > 0}
        else:
            # Matches of earlier versions do not hold the minutes: only the starting eleven are known to have played.
            played = dict.fromkeys(self.roster(variant, side)[1], 0)
        for native_id, minutes in played.items():
            row = self.row(run, side, native_id)
            row['matches'] += 1
            row['minutes'] += minutes
            row['goal_minutes'] += minutes if goals else 0
            row['card_minutes'] += minutes if cards else 0

        def credit(player, *metrics):
            if player and player['side'] == side:
                row = self.row(run, side, player['native_id'], player)
                for metric in metrics:
                    row[metric] += 1
                    if timed and metric in row['timed']:
                        row['timed'][metric] += 1

        for goal in events['goals'] if goals else ():
            if not goal.get('cancelled'):
                credit(goal.get('scorer'), 'own_goals' if goal.get('own_goal') else 'goals')
                if not goal.get('own_goal'):
                    credit(goal.get('assist'), 'assists')
        for card in events['cards'] if cards else ():
            credit(card.get('player'), *{'yellow': ('yellow',), 'red': ('red',), 'second_yellow': ('yellow', 'red')}[card['card']])
        for player in (events.get('live_condition') or {}).get('players', ()):
            known = [value for value in player['percent'] if value is not None]
            if player['side'] == side and player['native_id'] in played and known:
                self.row(run, side, player['native_id'], player)['condition'].append(known[-1])

    def table(self):
        rows = []
        for row in self.rows.values():
            timed, condition = row.pop('timed'), row.pop('condition')
            goal_minutes, card_minutes = row.pop('goal_minutes'), row.pop('card_minutes')
            for metric, count in timed.items():
                minutes = goal_minutes if metric in ('goals', 'assists') else card_minutes
                row[metric + '_90'] = 90 * count / minutes if minutes else None
            rows.append({**row, 'minutes': row['minutes'] or None, 'position_group': position_group(row['position']),
                         'condition': sum(condition) / len(condition) if condition else None})
        return sorted(rows, key=lambda row: (-row['goals'] - row['assists'], -row['matches'], row['name'], row['native_id']))


def analyze_job(job, directory, quality=None, venue=None):
    """The analysis of the matches in job['runs'], or of those at one team quality or venue."""
    groups, matches = {}, counted_matches(job, quality, venue)

    def scenario(variant):
        return read_scenario(directory, variant)

    for group in 'AB':
        part = [match for match in matches if match[1] == group]
        if not part:
            continue
        squad, events = Squad(scenario), [run['events'] for run, *_ in part if (run.get('events') or {}).get('collected')]
        for run, _, side, _ in part:
            if (run.get('events') or {}).get('collected'):
                squad.add(run, side)
        groups[group] = {
            'matches': len(part), 'events': len(events),
            'goals_used': sum(event.get('scorers_verified_against_native_totals') is not False for event in events),
            'cards_used': sum(event.get('cards_verified_against_native_totals') is not False for event in events),
            'bands': bands(part), 'players': squad.table()}
    return {'groups': groups, 'strength': strength_groups(job, scenario)}
