"""The detailed analysis: goal times, players and opponents by strength, from matches in memory and on disk."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
import unittest.mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'tests'))
import desktop_enhanced_analytics as analytics
import fm27_match_events as match_events

TEAM = {'xg': 1.0, 'shots': 10, 'shots_on_target': 4, 'passes': 400, 'completed_passes': 300, 'possession': .5}
PLACES = ['GK', 'DR', 'DCR', 'DCL', 'DL', 'MCR', 'MCL', 'AMR', 'AMC', 'AML', 'ST']


def team(name, level=10, first=0, uids=None, names=None):
    """Eleven and two on the bench. `first` moves the native ids, as the away side has others."""
    return {'name': name, 'lineup': list(range(11)), 'phases': [[{'position': place} for place in PLACES]] * 2, 'roster_size': 13,
            'players': [{'native_id': first + i, 'name': (names or {}).get(i, f'{name} {i}'), 'attributes': [0] * 12 + [20, 0, 0] + [level] * 54,
                         **({'source_uid': uids + i} if uids else {})} for i in range(13)]}


def goal(side, player=None, clock=None, minute=None, added=0, tick=None, **more):
    return {'side': side, 'clock': clock, 'tick': tick if tick is not None or clock is None else clock + 1, 'assist': None, 'own_goal': False, 'cancelled': False,
            'scorer': None if player is None else {'side': side, 'native_id': player, 'name': 'as shown', 'ip_position': 'ST'},
            **({} if minute is None else {'nominal_minute': minute, 'added_minute': added}), **more}


def match(variant, seed, score, goals=(), minutes=None, side=0, cards=(), **more):
    """`minutes` are the tested side's, by native id."""
    events = {'collected': True, 'goals': list(goals), 'cards': list(cards), 'scorers_verified_against_native_totals': True,
              'cards_verified_against_native_totals': True, 'playing_time': minutes and {
                  'match_minutes': 90, 'players': [{'side': side, 'native_id': key, 'minutes': value} for key, value in minutes.items()]}, **more}
    return {'variant': variant, 'seed': seed, 'result': {'score': score}, 'score_changes': [], 'statistics': {'teams': [TEAM, TEAM]}, 'events': events}


class Folder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def save(self, variant, home, away):
        (self.folder / f'{variant}.json').write_text(json.dumps({'teams': [home, away]}), encoding='utf8')

    def analyze(self, runs, group='B', **job):
        return analytics.analyze_job({'runs': runs, **job}, self.folder)['groups'][group]

    def bands(self, runs, **job):
        return {row['band']: (row['scored'], row['conceded']) for row in self.analyze(runs, **job)['bands']['rows'] if row['scored'] or row['conceded']}


class GoalTimeTests(Folder):
    def one(self, **place):
        return self.bands([match('B', 1, [1, 0], [goal(0, 3, **place)])])

    def test_the_displayed_minute_decides_the_band(self):
        for place, band in [(dict(minute=45, added=2), '31–45+'), (dict(minute=46), '46–60'), (dict(clock=14 * 240 + 120), '1–15'),
                            (dict(minute=90, added=4), '76–90+'), (dict(minute=15), '1–15'), (dict(minute=16), '16–30'),
                            (dict(clock=15 * 240), '16–30'), (dict(clock=0), '1–15'), (dict(minute=97), 'extra'),
                            # The minute of the registry goes before the clock.
                            (dict(minute=45, added=1, clock=46 * 240, tick=99999), '31–45+')]:
            self.assertEqual(self.one(**place), {band: (1, 0)}, place)

    def test_a_clock_past_45_minutes_is_placed_by_the_tick(self):
        clock = 46 * 240 + 100
        self.assertEqual(self.one(clock=clock, tick=clock + 1), {'31–45+': (1, 0)})
        self.assertEqual(self.one(clock=clock, tick=clock + 480), {'46–60': (1, 0)})
        self.assertEqual(self.one(clock=93 * 240, tick=93 * 240 + 480), {'76–90+': (1, 0)})
        unclear = match('B', 1, [1, 0], [goal(0, 3, clock=clock)])
        unclear['events']['goals'][0]['tick'] = None
        self.assertEqual(self.bands([unclear]), {})
        self.assertEqual(self.analyze([unclear])['bands']['unknown'], 1)

    def test_a_clock_past_90_minutes_with_extra_time_is_left_out(self):
        run = match('B', 1, [1, 0], [goal(0, 3, clock=91 * 240, tick=99999)], minutes={3: 120})
        run['events']['playing_time']['match_minutes'] = 120
        self.assertEqual((self.bands([run]), self.analyze([run])['bands']['unknown']), ({}, 1))

    def test_without_player_events_the_score_changes_tell_the_time(self):
        def change(clock, *score):
            return {'clock': clock, 'tick': clock + 1, 'score': list(score)}
        run = match('B', 1, [1, 1])
        run['events'] = {'collected': False, 'goals': [], 'cards': []}
        # A goal taken back, then one each.
        run['score_changes'] = [change(2400, 1, 0), change(2500, 0, 0), change(5000, 0, 1), change(9000, 1, 1)]
        self.assertEqual(self.bands([run]), {'16–30': (0, 1), '31–45+': (1, 0)})
        run['score_changes'].pop()
        self.assertEqual(self.analyze([run])['bands']['matches'], 0)

    def test_team_qualities_count_equally(self):
        schedule = {f'B_{i}_H': {'group': 'B', 'tested_side': 0, 'venue': 'H', 'opponent_key': 'opponent', 'matchup': name} for i, name in enumerate(('even', 'favourite'))}
        runs = [match('B_0_H', 1, [1, 0], [goal(0, 3, minute=5)])] + [match('B_1_H', seed, [0, 0]) for seed in range(9)]
        row = self.analyze(runs, schedule=schedule)['bands']['rows'][0]
        self.assertEqual((row['scored'], row['scored_38']), (1, 19))

    def test_new_matches_keep_the_registered_minute_beside_the_clock(self):
        def person(native_id):
            return {'side': 0, 'native_id': native_id}
        names = lambda native_id: {'native_id': native_id, 'roster_index': native_id, 'side': 0, 'goals': 0}
        rows = [{'event': 'native_player_match_totals', 'observer_installed': True, 'players': [{**names(7), 'goals': 2}, {**names(8), 'goals': 1}]}]
        for tick, clock, player, score in [(2401, 2400, 7, 1), (11001, 11000, 8, 2), (12000, 11000, 7, 3)]:
            rows += [{'event': 'native_goal_event', 'tick': tick, 'scoring_side': 0, 'scorer': {**person(player), 'ip_position': 1, 'oop_position': 1}},
                     {'event': 'observed_score_change', 'tick': tick, 'clock': clock, 'score': [score, 0]}]
        registry = [(7, 46, 0), (8, 45, 1), (7, 11, 0)]
        rows += [{'event': 'natural_match_finished', 'score': [3, 0]},
                 {'event': 'native_final_incident_registry', 'valid': True, 'incidents': [
                     {'native_type': 1, 'side': 0, 'roster_index': player, 'nominal_minute': minute, 'added_minute': added, 'native_tick': 1,
                      'other_side': 255, 'other_index': 255} for player, minute, added in registry]}]
        scenario = {'teams': [team('Home'), team('Away')]}
        events = match_events.collect(rows, scenario, {1: 'ST'})
        self.assertTrue(events['integrity']['registry_verified'], events['integrity'])
        self.assertEqual([(g['scorer']['native_id'], g['clock'], g['nominal_minute'], g['added_minute']) for g in events['goals']],
                         [(7, 2400, 11, 0), (8, 11000, 45, 1), (7, 11000, 46, 0)])
        # A registry that does not agree with the match adds nothing.
        rows[-1]['incidents'][0]['roster_index'] = 8
        self.assertNotIn('nominal_minute', match_events.collect(rows, scenario, {1: 'ST'})['goals'][0])


class PlayerTests(Folder):
    def players(self, runs, **job):
        return {row['name']: row for row in self.analyze(runs, **job)['players']}

    def test_a_substitute_with_20_minutes_and_a_goal(self):
        self.save('B', team('Our'), team('Other'))
        minutes = {**dict.fromkeys(range(10), 90), 10: 70, 11: 20, 12: 0}
        table = self.players([match('B', 1, [1, 0], [goal(0, 11, minute=80)], minutes)])
        substitute = table['Our 11']
        self.assertEqual((substitute['matches'], substitute['minutes'], substitute['goals'], substitute['goals_90']), (1, 20, 1, 4.5))
        self.assertEqual((substitute['position'], substitute['position_group'], table['Our 10']['minutes']), ('ST', 'FWD', 70))
        self.assertNotIn('Our 12', table)

    def test_namesakes_get_a_row_each_and_one_person_one_row_home_and_away(self):
        same = {5: 'Same Name', 6: 'Same Name'}
        for uids in (None, 1000):
            self.save('B_0_H', team('Our', uids=uids, names=same), team('Other', first=50))
            self.save('B_0_A', team('Other'), team('Our', first=50, uids=uids, names=same))
            schedule = {f'B_0_{venue}': {'group': 'B', 'tested_side': side, 'venue': venue, 'opponent_key': 'opponent'} for side, venue in enumerate('HA')}
            rows = self.analyze([match('B_0_H', 1, [1, 0], [goal(0, 5, minute=3)], dict.fromkeys(range(11), 90)),
                                 match('B_0_A', 1, [0, 2], [goal(1, 55, minute=3), goal(1, 56, minute=9)], dict.fromkeys(range(50, 61), 90), side=1)],
                                schedule=schedule)['players']
            self.assertEqual(len(rows), 11)
            self.assertEqual([(row['goals'], row['matches'], row['minutes']) for row in rows if row['name'] == 'Same Name'], [(2, 2, 180), (1, 2, 180)])

    def test_matches_without_playing_time_count_starts_and_give_no_rate(self):
        self.save('B', team('Our'), team('Other'))
        table = self.players([match('B', 1, [2, 0], [goal(0, 3, minute=5), goal(0, 12, minute=88)])])
        self.assertEqual((table['Our 3']['matches'], table['Our 3']['minutes'], table['Our 3']['goals_90']), (1, None, None))
        self.assertEqual((table['Our 12']['matches'], table['Our 12']['goals'], table['Our 12']['goals_90']), (0, 1, None))

    def test_cards_condition_and_goals_that_do_not_count(self):
        self.save('B', team('Our'), team('Other'))
        card = lambda side, player, kind: {'card': kind, 'player': {'side': side, 'native_id': player, 'name': 'x', 'ip_position': 'DC'}}
        condition = {'live_condition': {'players': [{'side': 0, 'native_id': 3, 'name': 'x', 'percent': [99, 80, None]}, {'side': 0, 'native_id': 12, 'name': 'x', 'percent': [99, 99]}]}}
        assisted = goal(0, 3, minute=5, assist={'side': 0, 'native_id': 4, 'name': 'x'})
        run = match('B', 1, [1, 1], [assisted, goal(1, None, minute=6, own_goal=True, scorer={'side': 0, 'native_id': 5, 'name': 'x'}), goal(0, 6, minute=7, cancelled=True)],
                    dict.fromkeys(range(11), 90), cards=[card(0, 3, 'yellow'), card(0, 4, 'second_yellow'), card(0, 5, 'red'), card(1, 3, 'red')], **condition)
        table = self.players([run])
        self.assertEqual([(table[f'Our {i}'][key]) for i, key in ((3, 'goals'), (4, 'assists'), (5, 'own_goals'), (6, 'goals'))], [1, 1, 1, 0])
        self.assertEqual([(table[f'Our {i}']['yellow'], table[f'Our {i}']['red']) for i in (3, 4, 5)], [(1, 0), (1, 1), (0, 1)])
        self.assertEqual(table['Our 3']['condition'], 80)
        self.assertNotIn('Our 12', table)

    def test_only_verified_matches_give_goals_or_cards(self):
        self.save('B', team('Our'), team('Other'))
        minutes = dict.fromkeys(range(11), 90)
        runs = [match('B', seed, [1, 0], [goal(0, 3, minute=5)], minutes, cards=[{'card': 'yellow', 'player': {'side': 0, 'native_id': 3, 'name': 'x'}}]) for seed in range(3)]
        runs[1]['events']['scorers_verified_against_native_totals'] = False
        runs[2]['events']['cards_verified_against_native_totals'] = False
        group = self.analyze(runs)
        row = next(row for row in group['players'] if row['name'] == 'Our 3')
        self.assertEqual((group['events'], group['goals_used'], group['cards_used']), (3, 2, 2))
        self.assertEqual((row['matches'], row['goals'], row['yellow'], row['goals_90'], row['yellow_90']), (3, 2, 2, 1, 1))

    def test_no_player_events(self):
        run = match('B', 1, [0, 0])
        run['events'] = {'collected': False, 'disabled': True, 'goals': [], 'cards': []}
        group = self.analyze([run])
        self.assertEqual((group['matches'], group['events'], group['players']), (1, 0, []))


class SelectionTests(Folder):
    def strength(self, levels):
        schedule = {}
        for i, level in enumerate(levels):
            for side, venue in enumerate('HA'):
                teams = [team('Our'), team('Same Club', level)]
                self.save(f'B_{i}_{venue}', *(reversed(teams) if side else teams))
                schedule[f'B_{i}_{venue}'] = {'group': 'B', 'tested_side': side, 'venue': venue, 'opponent': 'Same Club', 'opponent_key': f'club {i}'}
        return [(part['id'], part['keys']) for part in analytics.analyze_job({'runs': [], 'schedule': schedule}, self.folder)['strength']]

    def test_groups_by_strength_keep_clubs_of_one_name_apart(self):
        self.assertEqual(self.strength([5, 9, 7, 11, 6, 10]), [('top', ['club 3', 'club 5']), ('middle', ['club 1', 'club 2']), ('bottom', ['club 4', 'club 0'])])
        self.assertEqual(self.strength([5, 9, 7, 11]), [('stronger', ['club 3', 'club 1']), ('weaker', ['club 2', 'club 0'])])
        self.assertEqual(self.strength([9, 9]), [])
        self.assertEqual(self.strength([9]), [])

    def test_with_two_rounds_only_the_latest_with_matches_counts(self):
        rounds = [{'number': 1, 'seeds': [1, 2]}, {'number': 2, 'seeds': [3, 4]}]
        runs = [match('B', seed, [0, 0]) for seed in (1, 2, 3)]
        self.assertEqual(self.analyze(runs, test_rounds=rounds)['matches'], 1)
        self.assertEqual(self.analyze(runs[:2], test_rounds=rounds)['matches'], 2)

    def test_the_schedule_names_the_group(self):
        schedule = {'odd label': {'group': 'A', 'tested_side': 1, 'venue': 'A', 'opponent_key': 'x'}}
        self.assertEqual(self.bands([match('odd label', 1, [0, 1], [goal(1, 3, minute=5)])], group='A', schedule=schedule), {'1–15': (1, 0)})

    def test_labs_set_pieces_and_seasons_are_not_offered(self):
        self.assertTrue(analytics.offered({'experiment_type': 'save_opponents'}))
        for job in ({'tactical_screen': {}, 'experiment_type': 'season'}, {'tactical_screen': {'a': 1}}, {'attribute_screen': {'a': 1}}, {'experiment_type': 'setpiece_episode'}):
            self.assertFalse(analytics.offered(job))


try:
    from test_history import HistoryCase, app, match as saved_match
except unittest.SkipTest:
    HistoryCase = None


@unittest.skipUnless(HistoryCase, 'needs the private inputs, see docs/DEVELOPMENT.md')
class SavedExperimentTests(HistoryCase or unittest.TestCase):
    def matches(self, folder):
        (folder / 'B.json').write_text(json.dumps({'teams': [team('Our'), team('Other')]}), encoding='utf8')
        minutes = {**dict.fromkeys(range(10), 90), 10: 60, 11: 30}
        return [{**saved_match(seed, seed, folder), **match('B', seed, [1, 0], [goal(0, 11, minute=70)], minutes)} for seed in (3, 1, 2)]

    def analysis(self):
        return self.get('/api/jobs/one/analytics')

    def test_a_saved_experiment_of_either_format_gives_the_same_as_before_the_restart(self):
        folder, job = self.save()
        runs = self.matches(folder)
        app.JOBS['one'] = {**job, 'runs': runs, '_dir': folder}
        before = json.loads(json.dumps(self.analysis()))
        self.assertEqual(before['groups']['B']['players'][0]['minutes'], 90)
        # summary.json of an earlier version
        (folder / 'summary.json').write_text(json.dumps({**job, 'runs': runs}), encoding='utf8')
        self.start()
        self.assertNotIn('runs', app.JOBS['one'])
        self.assertEqual(json.loads(json.dumps(self.analysis())), before)
        # the log of finished matches
        for name in folder.glob('summary*'):
            name.unlink()
        app.JOBS['one'] = {**job, 'runs': runs, '_dir': folder}
        app.persist(app.JOBS['one'])
        self.assertTrue((folder / 'matches.log').is_file())
        self.start()
        self.assertNotIn('runs', app.JOBS['one'])
        self.assertEqual(json.loads(json.dumps(self.analysis())), before)

    def test_the_result_is_kept_until_the_experiment_changes_and_worked_out_beside_the_lock(self):
        folder, job = self.save()
        app.JOBS['one'] = {**job, 'runs': self.matches(folder), '_dir': folder}
        calls, original = [], analytics.analyze_job

        def analyze(*given):
            # Another request must be able to take the lock meanwhile.
            import threading
            free = []
            other = threading.Thread(target=lambda: free.append(app.LOCK.acquire(timeout=30)) or app.LOCK.release())
            other.start()
            other.join()
            calls.append(free)
            return original(*given)
        with unittest.mock.patch.object(analytics, 'analyze_job', analyze):
            first = self.analysis()
            self.assertIs(self.analysis(), first)
            self.assertEqual(calls, [[True]])
            app.JOBS['one']['completed'] = 4
            self.analysis()
        self.assertEqual(len(calls), 2)

    def test_only_the_matches_at_one_team_quality_or_venue(self):
        folder, job = self.save()
        runs, schedule = self.matches(folder), {}
        for number, run in enumerate(runs):
            run['variant'] = f'B_{number}'
            schedule[run['variant']] = {'group': 'B', 'tested_side': 0, 'venue': 'HAH'[number], 'matchup': ('even', 'even', 'underdog')[number]}
            (folder / f'B_{number}.json').write_bytes((folder / 'B.json').read_bytes())
        app.JOBS['one'] = {**job, 'runs': runs, 'schedule': schedule, '_dir': folder}
        for query, count in (('', 3), ('?venue=H', 2), ('?quality=even', 2), ('?quality=even&venue=A', 1)):
            group = self.get('/api/jobs/one/analytics' + query)['groups']['B']
            self.assertEqual((group['matches'], group['bands']['matches'], group['players'][0]['matches']), (count,) * 3, query)
        self.assertEqual(self.get('/api/jobs/one/analytics?quality=underdog&venue=A')['groups'], {})

    def test_opening_an_experiment_does_not_analyse_it(self):
        self.save()
        self.start()
        with unittest.mock.patch.object(analytics, 'analyze_job', side_effect=AssertionError):
            self.get('/api/jobs/one')
        self.assertNotIn('_analytics', app.JOBS['one'])

    def test_a_season_has_no_detailed_analysis(self):
        self.save(experiment_type='season')
        self.start()
        self.assertEqual(app.TacticsApi('/api/jobs/one/analytics').get()[1], 404)


del HistoryCase

if __name__ == '__main__':
    unittest.main()
