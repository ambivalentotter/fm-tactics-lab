"""Loading a team from a save keeps the name of the tactic on the board."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

import source_path  # noqa: F401
import desktop_league_testing


class Library:
    app = SimpleNamespace(integer=lambda value, low, high, label: int(value), validate_scenario=lambda scenario: scenario)

    def __init__(self, folder):
        self.path = folder

    def folder(self, key):
        return self.path

    def index_data(self, folder):
        return {'date': '2027-01-01', 'clubs': [{'uid': 77, 'name': 'Test Club'}], 'managed': [{'club_uid': 77}],
                'leagues': [], 'competitions': {}, 'first_team_counts': {'77': 23}}

    def board_roster(self, key, club, side, scenario):
        return scenario['teams'][side]


class BoardTacticNameTests(unittest.TestCase):
    def test_a_named_tactic_keeps_its_name_and_others_get_the_board_s(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            (folder/'rosters').mkdir()
            (folder/'rosters/77.json').write_text('[]', encoding='utf8')
            for name, shown in (('Custom Counter 4231', 'Custom Counter 4231'),
                                ('默认／手动设置', '当前战术板 · 存档真实阵容'), ('', '当前战术板 · 存档真实阵容')):
                scenario = {'teams': [{'tactic_name': name, 'roster_size': 23, 'players': []}, {}]}
                loaded = desktop_league_testing.load_board(Library(folder), 'save1', 77, scenario, side=0)
                self.assertEqual(loaded['scenario']['teams'][0]['tactic_name'], shown)
                self.assertEqual(loaded['source']['tactic_name'], shown)


if __name__ == '__main__':
    unittest.main()
