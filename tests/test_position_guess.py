"""The role tried first at a new place, and the lab that tests one role per place."""
import copy
import unittest

from server_inputs import app
import desktop_position_guess as guess
import desktop_role_duty as role_duty
import desktop_tactical_analysis as tactical

CELLS = app.DEFAULT['teams'][0]['phases']


def first(phase, slot, position, cells=None):
    return guess.ranked(app, cells or CELLS[phase], phase, slot, position)[0]


class Guess(unittest.TestCase):
    def test_every_place_ranks_exactly_the_roles_it_offers(self):
        for phase in (0, 1):
            for slot in range(1, 11):
                for position in app.POSITIONS:
                    if position == 'GK':
                        continue
                    shape = copy.deepcopy(CELLS[phase])
                    shape[slot]['position'] = position
                    rows = guess.ranked(app, CELLS[phase], phase, slot, position)
                    roles = [row['role'] for row in rows]
                    self.assertEqual(sorted(roles), sorted(app.role_options(shape, phase, position)), (phase, position))
                    self.assertEqual(len(roles), len(set(roles)))
                    self.assertEqual([row['duty'] for row in rows], [role_duty.of(role) for role in roles])
                    self.assertEqual([index for index, row in enumerate(rows) if 'reason' in row], [0])

    def test_every_role_in_the_table_exists(self):
        names = {role for phase in guess.USED for roles in phase.values() for role in roles}
        self.assertLessEqual(names, set(app.ROLES))

    def test_a_pair_shares_a_role(self):
        cells = copy.deepcopy(CELLS[0])
        left = next(cell for cell in cells if cell['position'] == 'AML')
        left['role'] = 'InsideForward'
        found = first(0, 8, 'AMR', cells)
        self.assertEqual((found['role'], found['reason']), ('InsideForward', guess.MATE))

    def test_without_a_pair_the_usual_role_of_strong_tactics(self):
        for phase, position, role in ((0, 'DMC', 'DefensiveMidfielder'), (0, 'WBR', 'PlaymakingWingBack'),
                                      (1, 'WBL', 'OPWingBack'), (1, 'AML', 'OPWideOutletWinger')):
            found = first(phase, 6, position)
            self.assertEqual((found['role'], found['reason']), (role, guess.STRONG))

    def test_a_place_strong_tactics_leave_empty_says_so(self):
        self.assertEqual(first(0, 6, 'AMC')['reason'], guess.USUAL)
        self.assertEqual(first(1, 7, 'MC')['reason'], guess.USUAL)

    def test_the_players_own_cell_is_not_his_partner(self):
        # He leaves the right for the left: his old place is empty by then.
        cells = copy.deepcopy(CELLS[0])
        for cell in cells:
            if cell['position'] == 'AML':
                cell['position'] = 'AMC'
        slot = next(i for i, cell in enumerate(cells) if cell['position'] == 'AMR')
        cells[slot]['role'] = 'InsideForward'
        self.assertEqual(first(0, slot, 'AML', cells)['reason'], guess.STRONG)

    def test_the_phase_is_left_as_it_was(self):
        before = copy.deepcopy(CELLS)
        first(0, 6, 'STR')
        self.assertEqual(before, CELLS)


class OneRolePerPlace(unittest.TestCase):
    def plan(self, positions, scenario=None, **changes):
        data = dict(kind='position', side=0, phases=[0], slots=[5], plan='automatic', target=.16, confidence=.95,
                    opponents=['current'], seed_mode='fixed', first_seed=7, home_away=True, positions=positions, **changes)
        return app.tactical_screen_plan(data, app.validate_scenario(scenario or copy.deepcopy(app.DEFAULT)))

    def test_one_candidate_a_place_and_fewer_matches(self):
        places = ['DMR', 'WBL', 'AMC']
        every, _, all_matches = self.plan(places)
        changes, _, estimate = self.plan(places, place_roles={})
        self.assertEqual(sorted(change['position'] for change in changes), sorted(places))
        self.assertGreater(len(every), 3 * len(changes))
        self.assertEqual(all_matches['place_roles'], [])
        self.assertEqual({row['position']: row['role'] for row in estimate['place_roles']},
                         {change['position']: change['cell']['role'] for change in changes})
        for row in estimate['place_roles']:
            self.assertEqual(row['role'], row['guess'])
            self.assertIn(row['role'], [role['id'] for role in row['roles']])

    def test_the_users_role_replaces_the_suggested_one(self):
        changes, _, estimate = self.plan(['DMR', 'AMC'], place_roles={'AMC': 'FreeRole'})
        found = {change['position']: change['cell']['role'] for change in changes}
        self.assertEqual(found['AMC'], 'FreeRole')
        row = next(row for row in estimate['place_roles'] if row['position'] == 'AMC')
        self.assertEqual((row['role'], row['guess']), ('FreeRole', guess.USED[0]['AMC'][0]))

    def test_the_present_place_keeps_all_its_roles(self):
        both, _, _ = self.plan(['DMC'])
        one, _, estimate = self.plan(['DMC'], place_roles={})
        self.assertEqual(len(one), len(both))
        self.assertEqual(estimate['place_roles'], [])

    def test_candidates_are_the_same_as_when_all_roles_are_tested(self):
        # The same option with the same instructions and duty, whichever way it was chosen.
        every, _, _ = self.plan(['DMR', 'WBL', 'AMC'])
        for change in self.plan(['DMR', 'WBL', 'AMC'], place_roles={})[0]:
            self.assertIn(change, every)

    def test_refusals(self):
        for chosen in ({'AMC': 'Winger'}, {'AMC': 3}, 'one', ['AMC'], None):
            with self.subTest(chosen), self.assertRaises(ValueError):
                self.plan(['AMC'], place_roles=chosen)

    def test_manual_plan_has_the_roles_too(self):
        _, _, estimate = self.plan(['DMR'], place_roles={}, **{})
        data = dict(kind='position', side=0, phases=[0], slots=[5], plan='manual', opponents=['current'], seed_mode='fixed',
                    first_seed=7, home_away=True, positions=['DMR'], place_roles={}, exploration_count=4, validation_count=8)
        _, _, manual = app.tactical_screen_plan(data, app.validate_scenario(copy.deepcopy(app.DEFAULT)))
        self.assertEqual(manual['place_roles'], estimate['place_roles'])


if __name__ == '__main__':
    unittest.main()
