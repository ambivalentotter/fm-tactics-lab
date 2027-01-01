import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from desktop_experiment_context import comparison_context, league_name, numbered_name, old_tactics, run_name, setup_differences, tactic_description


class ExperimentContextTests(unittest.TestCase):
    def setUp(self):
        self.scenario = {'teams': [{'name': 'Own', 'tactic_name': 'Tactic', 'mentality': 4},
                                   {'name': 'Opponent', 'mentality': 4}]}
        self.engine = {'actual_dll_sha256': 'dll', 'resource_fingerprint': 'resource'}

    def test_comparison_allows_tactic_changes_and_detects_different_opponent_and_seed(self):
        previous = comparison_context(self.scenario, self.engine, [4, 5])
        changed = copy.deepcopy(self.scenario)
        changed['teams'][0]['mentality'] = 5
        current = comparison_context(changed, self.engine, [6, 7])
        self.assertEqual(previous['settings'], current['settings'])
        self.assertNotEqual(previous['sample'], current['sample'])
        self.assertNotEqual(tactic_description(self.scenario)['strategy'], tactic_description(changed)['strategy'])
        changed['teams'][1]['mentality'] = 5
        self.assertNotEqual(previous['settings'], comparison_context(changed, self.engine, [4, 5])['settings'])

    def test_setup_differences_follow_players_not_places(self):
        cell = lambda position='DC': {'position': position, 'role': 'R', 'duty': '1', 'instructions': {}}
        player = lambda uid: {'source_uid': uid, 'name': f'P{uid}', 'attributes': [uid]}
        team = {'mentality': 4, 'instructions': {'1': 0}, 'phases': [[cell(), cell()], [cell(), cell()]],
                'players': [player(1), player(2), player(3)], 'lineup': [0, 1], 'captains': [0], 'takers': {'penalty': [1]},
                'setpieces': {'routines': {}, 'role_priorities': {'x': [2]}}, 'opposition': {'players': []}}
        before, after = {'teams': [team]}, copy.deepcopy({'teams': [team]})
        own = after['teams'][0]
        # The same players listed in another order are the same setup.
        own['players'].reverse()
        own.update(lineup=[2, 1], captains=[2], takers={'penalty': [1]})
        own['setpieces']['role_priorities'] = {'x': [0]}
        self.assertEqual(setup_differences(before, after), [])
        own['phases'][1][0] = cell('WBL')
        own['players'][2]['attributes'] = [9]
        own['players'][0] = player(4)
        own['opposition'] = {'players': [1]}
        self.assertEqual([(row['key'], row['count'], row['names']) for row in setup_differences(before, after)], [
            ('positions', 1, []), ('squad', 1, ['P4']), ('attributes', 1, ['P1']), ('setpieces', None, []), ('opposition', None, [])])

    def test_save_comparison_uses_opponent_set_and_seeds_of_the_reported_round(self):
        rounds = [{'seeds': [1, 2]}, {'seeds': [3, 4]}]
        first = comparison_context(self.scenario, self.engine, [1, 2, 3, 4],
                                   save='source', opponents=['a', 'b'], rounds=rounds)
        second = comparison_context(self.scenario, self.engine, [7, 8, 3, 4],
                                    save='source', opponents=['b', 'a'],
                                    rounds=[{'seeds': [7, 8]}, rounds[-1]])
        self.assertEqual(first, second)

    def test_auto_name_reserves_number_after_manual_rename(self):
        first = numbered_name('Tactic', [])
        first['name'] = 'My first test'
        next_name = numbered_name('Tactic', [first, {'name': 'Tactic #02'}])
        self.assertEqual(next_name['name'], 'Tactic #03')

    def test_a_run_is_named_after_what_it_compares(self):
        other = copy.deepcopy(self.scenario)
        other['teams'][0]['tactic_name'] = 'Press ' + 'x' * 60
        self.assertEqual(run_name(None, self.scenario, None), 'Tactic')
        self.assertEqual(run_name(self.scenario, other, None), 'Tactic v Press ' + 'x' * 34)
        self.assertEqual(run_name(self.scenario, other, {'kind': 'saved'}), 'A/B: ' + other['teams'][0]['tactic_name'])
        del other['teams'][0]['tactic_name']
        self.assertIn(run_name(self.scenario, other, {'kind': 'saved'}), ('A/B: Home', 'A/B: 主队'))

    def test_a_season_and_a_whole_league_are_named_after_the_club(self):
        self.assertIn(league_name('赛季', 'Adelaide'), ('Season · Adelaide', '赛季 · Adelaide'))
        self.assertIn(league_name('联赛', 'Adelaide'), ('League · Adelaide', '联赛 · Adelaide'))
        self.assertEqual(numbered_name(league_name('赛季', 'Adelaide'), [])['name'], league_name('赛季', 'Adelaide') + ' #01')

    def test_old_away_fixture_displays_the_tested_tactic(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'A_0_A.json').write_text(json.dumps(self.scenario), encoding='utf8')
            result = old_tactics({'_dir': root, 'schedule': {'A_0_A': {'group': 'A', 'tested_side': 1}}})
            self.assertEqual(result['A']['team'], 'Opponent')
            self.assertIsNone(result['A']['name'])
