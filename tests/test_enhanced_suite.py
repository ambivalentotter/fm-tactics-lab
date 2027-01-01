"""Unit tests for the enhanced FM27 Tactics Lab modules (100% generic synthetic data)."""
import copy
import json
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'src'))

import desktop_season_suite as ss
import fm27_season as rules


class TestSeasonSuite(unittest.TestCase):
    def test_five_league_rules(self):
        def ban(name, yellows, match):
            return rules.book(yellows - 1, 1, match, rules.rule_by_name(name)['thresholds'])[1]
        # Serie A: 5, 10, 14, 17, 19, then every card
        self.assertEqual([yellows for yellows in range(1, 23) if ban('serie_a', yellows, 30)], [5, 10, 14, 17, 19, 20, 21, 22])
        # Premier League cutoff: the 5th yellow at round 25 does not ban
        self.assertEqual((ban('premier_league', 5, 25), ban('premier_league', 5, 19), ban('premier_league', 10, 28)), (0, 1, 2))
        # The league's id in the database names its rule
        self.assertEqual([rules.rule_for(number)['id'] for number in (11, 67, 32, 22, 16, 999)],
                         ['premier_league', 'la_liga', 'serie_a', 'bundesliga', 'ligue_1', 'general'])

    def test_dual_tactic_switching(self):
        self.assertEqual(ss.select_tactic_for_match({'mode': 'off'}, is_home=False, opponent_rank=1, opponent_strength=80, own_strength=70), 'A')
        self.assertEqual(ss.select_tactic_for_match({'mode': 'away_only'}, is_home=False, opponent_rank=18, opponent_strength=60, own_strength=70), 'B')
        self.assertEqual(ss.select_tactic_for_match({'mode': 'away_only'}, is_home=True, opponent_rank=1, opponent_strength=80, own_strength=70), 'A')
        self.assertEqual(ss.select_tactic_for_match({'mode': 'top_n', 'top_n': 6}, is_home=True, opponent_rank=5, opponent_strength=75, own_strength=70), 'B')
        self.assertEqual(ss.select_tactic_for_match({'mode': 'away_top_n', 'top_n': 6}, is_home=True, opponent_rank=2, opponent_strength=80, own_strength=70), 'A')
        self.assertEqual(ss.select_tactic_for_match({'mode': 'away_top_n', 'top_n': 6}, is_home=False, opponent_rank=2, opponent_strength=80, own_strength=70), 'B')
        self.assertEqual(ss.select_tactic_for_match({'mode': 'strength_delta', 'strength_delta': 2.0}, is_home=True, opponent_rank=4, opponent_strength=73.0, own_strength=70.5), 'B')


class TestReliabilityAndPerformanceFixes(unittest.TestCase):
    def test_load_board_preserves_imported_tactic_name(self):
        import tempfile
        from types import SimpleNamespace
        import desktop_league_testing as dlt

        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            (folder / 'rosters').mkdir()
            (folder / 'rosters' / '77.json').write_text('[]', encoding='utf8')
            fake_app = SimpleNamespace(
                integer=lambda v, lo, hi, lbl: int(v),
                validate_scenario=lambda s: s,
            )

            class DummyLib:
                app = fake_app
                def folder(self, key): return folder
                def index_data(self, f):
                    return {'date': '2027-01-01', 'clubs': [{'uid': 77, 'name': 'Test Club'}], 'managed': [{'club_uid': 77}], 'leagues': [], 'competitions': {}, 'first_team_counts': {'77': 23}}
                def board_roster(self, key, club, side, scenario):
                    return scenario['teams'][side]

            lib = DummyLib()
            # 1. Custom imported .fmf tactic name is preserved
            scen_custom = {'teams': [{'tactic_name': 'Custom Counter 4231', 'roster_size': 23, 'players': []}, {}]}
            res_custom = dlt.load_board(lib, 'save1', 77, scen_custom, side=0)
            self.assertEqual(res_custom['scenario']['teams'][0]['tactic_name'], 'Custom Counter 4231')
            self.assertEqual(res_custom['source']['tactic_name'], 'Custom Counter 4231')

            # 2. Blank or default placeholder gets the standard board label
            scen_default = {'teams': [{'tactic_name': '默认／手动设置', 'roster_size': 23, 'players': []}, {}]}
            res_default = dlt.load_board(lib, 'save1', 77, scen_default, side=0)
            self.assertEqual(res_default['scenario']['teams'][0]['tactic_name'], '当前战术板 · 存档真实阵容')


if __name__ == '__main__':
    unittest.main()
