"""The rules the app and the season script share: cards, bans, injuries, condition and the figures over seasons."""
import copy
from collections import Counter
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'src'), str(ROOT/'scripts')]
import fm27_career_calibration as calibration
import fm27_season as rules


def cards(yellow=0, red=0, side=0, player=1):
    return [dict(side=side, native_id=player, goals=0, yellow_cards=yellow, red_cards=red)]


class Table(unittest.TestCase):
    def bans(self, database_id, bookings):
        league, total, found = rules.rule_for(database_id), 0, []
        for number in range(1, bookings + 1):
            total, ban = rules.book(total, 1, min(number, 30), league['thresholds'])
            if ban:
                found.append(number)
        return found

    def test_serie_a_shortens_the_steps(self):
        self.assertEqual(self.bans(32, 22), [5, 10, 14, 17, 19, 20, 21, 22])

    def test_spain_germany_and_france_ban_at_every_fifth_card(self):
        for database_id in (67, 22, 16):
            self.assertEqual(self.bans(database_id, 16), [5, 10, 15])

    def test_england_has_last_rounds(self):
        thresholds = rules.rule_for(11)['thresholds']
        self.assertEqual(rules.book(4, 1, 19, thresholds), (5, 1))
        self.assertEqual(rules.book(4, 1, 20, thresholds), (5, 0))
        self.assertEqual(rules.book(9, 1, 32, thresholds), (10, 2))
        self.assertEqual(rules.book(14, 1, 38, thresholds), (15, 3))

    def test_a_league_without_an_entry_gets_the_general_rule_by_name(self):
        for database_id in (None, 999):
            general = rules.rule_for(database_id)
            self.assertEqual((general['id'], general['straight_red_games'], general['bench']), ('general', 1, 12))
            self.assertEqual(self.bans(database_id, 11), [5, 10])

    def test_yellow_cards_count_to_the_end_of_a_longer_league(self):
        for name, cards_before in (('premier_league', 14), ('la_liga', 4), ('serie_a', 4), ('bundesliga', 4), ('ligue_1', 4)):
            thresholds = rules.rule_by_name(name)['thresholds']
            self.assertGreater(rules.book(cards_before, 1, 46, thresholds)[1], 0, name)

    def test_a_rule_can_be_changed_without_changing_the_table(self):
        rules.rule_for(32)['thresholds'].clear()
        self.assertEqual(self.bans(32, 5), [5])

    def test_the_script_knows_its_leagues_by_the_save_s_own_ids(self):
        self.assertEqual(set(rules.COMPETITION_THRESHOLDS), {7, 51})
        self.assertEqual(rules.COMPETITION_THRESHOLDS[7], [[5, 19, 1], [10, 32, 2], [15, rules.WHOLE_SEASON, 3]])
        self.assertEqual(rules.COMPETITION_THRESHOLDS[51], [[n, rules.WHOLE_SEASON, 1] for n in range(5, 39, 5)])

    def test_calibration_does_not_judge_a_competition_it_has_no_rules_for(self):
        def history(competition):
            before = dict(league=competition, league_season=2027, as_of='2027-09-01', games=[],
                          bookings={5: (4, 360, 0)}, league_rounds={})
            after = dict(before, as_of='2027-09-08', bookings={5: (5, 450, 0)}, league_rounds={'2027-09-05': 5})
            game = dict(competition_id=competition, season_start_year=2027, date='2027-09-05',
                        home_club_uid=1, away_club_uid=2, minutes={5: 90})
            return [before, after], [game]
        self.assertEqual(calibration.audit_bookings(*history(16), {}), [])
        self.assertEqual([row['rule_ban'] for row in calibration.audit_bookings(*history(7), {})], [1])


class Match(unittest.TestCase):
    """What one match changes, in a season with every option on."""

    def setUp(self):
        self.rules = dict(suspensions=True, fatigue=True, injuries=True, injury_days=14, morale='result_delta',
                          morale_change=dict(W=1, D=0, L=-2), morale_range=[4, 20], cards=rules.rule_for(67))
        self.state = rules.first_state([101, 102], 16)

    def play(self, totals=(), injuries=(), score=(1, 0), side=0, minutes=90, state=None, **changes):
        state = state or self.state
        match = dict(when='2027-09-05T15:00', round=5, side=side, uids={1: 101, 2: 102}, rules=self.rules,
                     condition={uid: dict(rules.FULLY_FIT) for uid in (101, 102)})
        events = dict(native_player_totals=list(totals), registered_match_injuries=list(injuries),
                      playing_time=dict(players=[dict(side=side, native_id=n, minutes=minutes) for n in (1, 2)]),
                      live_condition=dict(players=[dict(side=side, native_id=n, percent=[100., 70.]) for n in (1, 2)]))
        return rules.advance(state, match, dict(result=dict(score=list(score)), events={**events, **changes}))

    def with_yellows(self, count):
        self.state['yellows'][101][rules.LEAGUE] = count

    def test_a_second_yellow_card_leaves_the_total_alone_and_bans_for_one_match(self):
        self.with_yellows(4)
        state, notes = self.play(cards(yellow=2, red=1))
        self.assertEqual(state['yellows'][101][rules.LEAGUE], 4)
        self.assertEqual((state['red'][101], state['bans'][101][rules.LEAGUE]), (1, 0))
        self.assertEqual(notes['cards'][0]['new_ban'], 1)

    def test_a_yellow_card_before_a_straight_red_counts(self):
        self.with_yellows(4)
        state, notes = self.play(cards(yellow=1, red=1))
        self.assertEqual((state['yellows'][101][rules.LEAGUE], state['red'][101], state['bans'][101][rules.LEAGUE]), (5, 1, 1))
        self.assertEqual(notes['cards'][0]['new_ban'], 2)

    def test_without_bans_a_card_announces_none(self):
        self.with_yellows(4)
        self.rules['suspensions'] = False
        for totals in (cards(yellow=1), cards(red=1), cards(yellow=2, red=1)):
            self.assertEqual(self.play(totals)[1]['cards'][0]['new_ban'], 0)

    def test_a_ban_is_served_before_the_new_one_is_entered(self):
        self.with_yellows(4)
        state, _ = self.play(cards(yellow=1))
        when, model = '2027-09-12T15:00', dict(offset={}, **self.model())
        self.assertEqual(rules.kickoff(state, when, self.rules, model)[1][101], (True, False))
        state, _ = self.play(state=state)
        self.assertEqual(rules.kickoff(state, when, self.rules, model)[1][101], (False, False))

    def model(self):
        from fm27_schedule_recovery import models
        return {key: value for key, value in models()[-1].items() if key != 'offset'}

    def test_the_other_team_s_cards_and_injuries_are_not_ours(self):
        state, notes = self.play(cards(yellow=1, side=1), [dict(side=1, native_id=1, nominal_minute=9)])
        self.assertEqual(notes, dict(cards=[], injuries=[]))
        self.assertEqual(state['yellows'][101], Counter())

    def test_an_injury_keeps_a_player_out_until_its_day(self):
        state, notes = self.play(injuries=[dict(side=0, native_id=2, nominal_minute=30)])
        self.assertEqual(notes['injuries'][0]['projected_return'], '2027-09-19')
        model = dict(self.model(), offset={})
        self.assertTrue(rules.kickoff(state, '2027-09-18T15:00', self.rules, model)[1][102][1])
        self.assertFalse(rules.kickoff(state, '2027-09-19T15:00', self.rules, model)[1][102][1])

    def test_recovery_carries_the_game_s_own_fatigue(self):
        state, _ = self.play()
        model = dict(self.model(), offset={})
        soon, _ = rules.kickoff(state, '2027-09-08T15:00', self.rules, model)
        later, _ = rules.kickoff(state, '2027-09-15T15:00', self.rules, model)
        self.assertLess(soon[101]['condition'], later[101]['condition'])
        self.assertLess(later[101]['condition'], 10001)
        self.assertNotEqual(soon[101]['fatigue_raw'], 0)
        self.rules['fatigue'] = False
        self.assertEqual(rules.kickoff(state, '2027-09-08T15:00', self.rules, model)[0][101], rules.FULLY_FIT)

    def test_morale_follows_the_result_seen_from_our_side(self):
        for score, side, expected in (((1, 0), 0, 17), ((1, 0), 1, 14), ((1, 1), 0, 16)):
            state, _ = self.play(score=score, side=side)
            self.assertEqual(state['morale'][101], expected)
        self.rules['morale'] = 'fixed'
        self.assertEqual(self.play()[0]['morale'][101], 16)

    def test_the_given_state_is_left_as_it_was(self):
        before = copy.deepcopy(self.state)
        self.play(cards(yellow=1), [dict(side=0, native_id=2, nominal_minute=30)], (0, 3))
        self.assertEqual(self.state, before)

    def test_missing_records_stop_the_season(self):
        for change, message in ((dict(playing_time=None), '出场时间'), (dict(registered_match_injuries=None), '伤病'),
                                (dict(native_player_totals=None), '红黄牌'), (dict(live_condition=None), '开赛体能')):
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                self.play(**change)

    def test_a_different_condition_at_kick_off_stops_the_season(self):
        rows = [dict(side=0, native_id=n, percent=[99., 70.]) for n in (1, 2)]
        with self.assertRaisesRegex(ValueError, '开赛体能'):
            self.play(live_condition=dict(players=rows))


class Figures(unittest.TestCase):
    def test_limits_of_student_s_t(self):
        for df, limit in ((1, 12.706), (2, 4.303), (3, 3.182), (4, 2.776), (9, 2.262), (30, 2.042), (99, 1.984)):
            self.assertAlmostEqual(rules.t_limit(df), limit, 3)

    def test_the_range_is_over_seasons(self):
        figure = rules.average([50, 60, 70])
        self.assertEqual((figure['mean'], figure['n']), (60, 3))
        self.assertAlmostEqual(figure['high'] - 60, 4.303 * 10 / 3 ** .5, 2)
        self.assertEqual(rules.average([61]), dict(mean=61, n=1, low=None, high=None))
        self.assertIsNone(rules.average([]))


if __name__ == '__main__':
    unittest.main()
