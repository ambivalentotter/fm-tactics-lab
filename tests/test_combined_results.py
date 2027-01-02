"""The record of one tactic, worked out from made-up experiments."""
import copy
import hashlib
import json
import math
import random
import shutil
import sqlite3
import tempfile
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from server_inputs import app, scenario
import desktop_combined_results as combined
import desktop_record_store as store

ENGINE = {'native_dll_sha256': 'dll', 'engine_resource_fingerprint': 'resources', 'fixture_sha256': 'fixture',
          'host_sha256': 'host'}


def match(variant, seed, xg, xga=1.0, side=0, score=(1, 0)):
    teams = [{'xg': xg, 'shots': 12, 'shots_on_target': 5}, {'xg': xga, 'shots': 9, 'shots_on_target': 3}]
    score = list(score)
    if side:
        teams, score = teams[::-1], score[::-1]
    return {'variant': variant, 'seed': seed, 'result': {'score': score}, 'statistics': {'teams': teams}, 'verified': True}


def venues(tactic):
    """The home and away inputs of one lab match, as the app builds them."""
    rows = app.condition_variants('B', tactic, {'matchup': {'id': 'even'}, 'home_away': True})
    return {label: item for label, item in rows}


def trial_changes(base):
    """One change each of a tactic: nothing, a team instruction, a role, a player instruction, a position."""
    import desktop_best_mode
    team = base['teams'][0]
    key = next(k for k, v in changed_instruction(base)['teams'][0]['instructions'].items() if team['instructions'][k] != v)
    value = changed_instruction(base)['teams'][0]['instructions'][key]

    def valid(item):
        try:
            return app.validate_scenario(item)
        except ValueError:
            return None

    def cell_change(phases, places):
        for phase in phases:
            for slot, cell in enumerate(team['phases'][phase]):
                for position in places(cell):
                    for role in app.role_options(team['phases'][phase], phase, position):
                        if role == cell['role']:
                            continue
                        item = copy.deepcopy(base)
                        changed, _ = desktop_best_mode.moved(app, 0, phase, slot, cell, position, role)
                        item['teams'][0]['phases'][phase][slot] = changed
                        if valid(item):
                            return {'kind': 'cell', 'phase': phase, 'slot': slot, 'position': position, 'role': role}, item
        raise AssertionError('no cell change')

    def player_instruction():
        for slot, cell in enumerate(team['phases'][0]):
            policy = app.cell_policy(0, 0, slot, cell)
            for group, current in cell['instructions'].items():
                for trial in range(43):
                    if trial == current or trial and policy[trial] != '0':
                        continue
                    item = copy.deepcopy(base)
                    item['teams'][0]['phases'][0][slot]['instructions'][group] = trial
                    if valid(item):
                        return {'kind': 'player', 'phase': 0, 'slot': slot, 'group_id': group, 'value': trial}, item
        raise AssertionError('no player instruction')

    def places(cell):
        taken = {other['position'] for other in team['phases'][1]}
        return [name for name in app.POSITIONS if name not in taken]

    nothing = {'kind': 'team', 'group_id': key, 'value': team['instructions'][key]}, copy.deepcopy(base)
    instruction = {'kind': 'team', 'group_id': key, 'value': value}, changed_instruction(base)
    changes = [nothing, instruction, cell_change((0,), lambda cell: [cell['position']]), player_instruction(),
               cell_change((1,), places)]
    for index, (option, _) in enumerate(changes):
        option['factor'] = f'factor{index}'
    return changes


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.runs = Path(folder.name) / 'runs'
        self.runs.mkdir()
        self.count = 0
        # The two teams of the match sample are not equally good. Here that does not matter.
        self.alike = combined._alike
        unknown = patch.object(combined, '_alike', return_value=None)
        unknown.start()
        self.addCleanup(unknown.stop)

    def experiment(self, variants, runs, engine=None, **fields):
        self.count += 1
        key = f'exp{self.count}'
        directory = self.runs / key
        directory.mkdir()
        hashes = {}
        for label, item in variants.items():
            payload = app.encode_scenario(item)
            (directory / f'{label}.json').write_text(json.dumps(item), encoding='utf8')
            (directory / f'{label}.bin').write_bytes(payload)
            hashes[label] = hashlib.sha256(payload).hexdigest()
        (directory / 'provenance.json').write_text(
            json.dumps({**ENGINE, **(engine or {}), 'config_hashes': hashes}), encoding='utf8')
        return {'id': key, 'name': key, '_dir': directory, 'runs': runs, 'completed': len(runs), 'status': 'complete',
                'finished': 1, **fields}

    def ready(self, jobs):
        return [(job['id'], combined.prepare(app, job, job['runs'])) for job in jobs]

    def stored(self, jobs, tests=()):
        """The stored summary of some experiments; those with an id in ``tests`` as matches from a test."""
        self.count += 1
        kept = store.Store(self.runs.parent / f'store{self.count}.sqlite', 'test')
        self.addCleanup(kept.close)
        for (key, data), job in zip(self.ready(jobs), jobs):
            with kept.change() as change:
                change.experiment(key, test=int(key in tests))
                change.add(data)
                change.done('', job.get('name') or '', job.get('created'))
        return kept

    def listed(self, jobs, variants=True):
        return self.stored(jobs).listed(variants=variants)[0]

    def record(self, jobs, item, **options):
        """The record of the tactic that ``item``'s home team plays."""
        return self.stored(jobs).record(identity(item), **options)


def identity(item, side=0):
    return combined.fingerprint(app, item, [])[side]['tactic']


def turned(item):
    """The same two teams with home and away exchanged."""
    item = copy.deepcopy(item)
    combined._swap(app, item)
    return app.validate_scenario(item)


def against(item, tactic):
    """``item`` with another tactic's home team as the opponent."""
    item = copy.deepcopy(item)
    item['teams'][1] = app.transplant_team(tactic['teams'][0], 1)
    return app.validate_scenario(item)


def changed_instruction(tactic):
    item = copy.deepcopy(tactic)
    for group in app.CATALOG['team_instructions']:
        key = str(group['id'])
        for option in group['options']:
            if option['id'] != item['teams'][0]['instructions'][key]:
                trial = {**item['teams'][0]['instructions'], key: option['id']}
                if not app.team_conflicts(trial):
                    item['teams'][0]['instructions'] = trial
                    return app.validate_scenario(item)
    raise AssertionError('no other instruction')


class Matching(Case):
    def test_same_tactic_in_two_experiments_is_one_tactic(self):
        first = self.experiment({'B': scenario('Mine')}, [match('B', 1, 1.0), match('B', 2, 2.0)])
        second = self.experiment({'B': scenario('Renamed')}, [match('B', 3, 3.0)])
        other, item = sorted(self.listed([first, second]), key=lambda item: item['name'])
        self.assertEqual((item['name'], item['also'], item['matches'], item['experiments'], item['variant']),
                         ('Mine', ['Renamed'], 3, 2, 0))
        self.assertEqual((other['name'], other['matches']), ('', 3))
        record = self.record([first, second], scenario())
        self.assertEqual([(item['id'], item['n'], item['changed']) for item in record['experiments']], [('exp1', 2, 0), ('exp2', 1, 0)])
        [row] = record['rows']
        self.assertEqual((row['n'], row['xg']), (3, 2.0))

    def test_equal_names_with_different_content_are_told_apart(self):
        jobs = [self.experiment({'B': scenario('Press')}, [match('B', 1, 1.0), match('B', 2, 1.0)]),
                self.experiment({'B': changed_instruction(scenario('Press'))}, [match('B', 1, 1.0)])]
        first, second = [item for item in self.listed(jobs) if item['name'] == 'Press']
        self.assertEqual([(item['variant'], item['matches'], item['differs'], item['jobs']) for item in (first, second)],
                         [(1, 2, [], ['exp1']), (2, 1, ['team'], ['exp2'])])

    def test_a_match_counts_from_the_tactics_own_side_whoever_was_tested(self):
        mine, rival = scenario('Mine'), changed_instruction(scenario('Rival'))
        away = turned(against(rival, mine))  # Mine at home to Rival, Rival being tested
        jobs = [
            # Tested at home: won 2-1 with 1.5 xG against 1.0.
            self.experiment({'B': against(mine, rival)}, [match('B', 1, 1.5, 1.0, score=(2, 1))],
                            run_conditions={'matchup': {'id': 'underdog'}}),
            # The opponent away, in the rival's experiment as an underdog: lost 0-3 with 0.5 against 2.0.
            self.experiment({'B': against(rival, mine)}, [match('B', 2, 2.0, .5, score=(3, 0))],
                            run_conditions={'matchup': {'id': 'underdog'}}),
            # The opponent at home: drew 1-1 with 1.0 against 0.4.
            self.experiment({'V': away}, [match('V', 3, .4, 1.0, side=1, score=(1, 1))], schedule={'V': {'tested_side': 1}})]
        record = self.record(jobs, mine, opened=[identity(rival)])
        [row] = record['rows']
        self.assertEqual((row['name'], row['n'], row['won'], row['drawn'], row['lost']), ('Rival', 3, 1, 1, 1))
        self.assertAlmostEqual(row['points'], 4 / 3)
        self.assertAlmostEqual(row['xg'], 1.0)
        self.assertAlmostEqual(row['xga'], 3.4 / 3)
        self.assertAlmostEqual(row['net'], -.4 / 3)
        self.assertEqual(list(row['lines']), ['quality', 'experiment'])
        # An underdog's opponent is the favourite.
        self.assertEqual([(line['value'], line['n']) for line in row['lines']['quality']],
                         [('underdog', 1), ('favourite', 1), ('', 1)])
        # The rival's record is the mirror image.
        [other] = self.record(jobs, rival)['rows']
        self.assertEqual((other['name'], other['won'], other['drawn'], other['lost']), ('Mine', 1, 1, 1))
        self.assertAlmostEqual(other['net'], .4 / 3)

    def test_the_same_match_in_two_experiments_counts_once_whichever_side_each_tested(self):
        mine, rival = scenario('Mine'), changed_instruction(scenario('Rival'))
        game = against(mine, rival)
        jobs = [self.experiment({'B': game}, [match('B', 1, 1.0, .5), match('B', 2, 2.0, .5), match('B', 3, 3.0, .5)]),
                # The same input and seeds, with the away team tested.
                self.experiment({'V': game}, [match('V', 1, .5, 1.0, side=1, score=(0, 1)),
                                              match('V', 2, .5, 2.5, side=1, score=(0, 1))], schedule={'V': {'tested_side': 1}})]
        record = self.record(jobs, mine)
        self.assertEqual((record['duplicates'], record['conflicts']), (1, 2))
        [row] = record['rows']
        self.assertEqual((row['n'], row['xg']), (2, 2.0))
        self.assertEqual([item['matches'] for item in self.listed(jobs)], [2, 2])
        # With only one of the two ticked there is nothing twice.
        record = self.record(jobs, mine, ids=['exp1'])
        self.assertEqual((record['total']['n'], record['duplicates'], record['conflicts'], record['chosen']), (3, 0, 0, ['exp1']))

    def test_a_tactic_against_itself_is_a_row_seen_from_the_tested_side(self):
        mine = scenario('Mine')
        game = against(mine, mine)
        jobs = [self.experiment({'B': game, 'V': game}, [match('B', 1, 2.0, 1.0), match('V', 2, .5, 1.0, side=1, score=(0, 1))],
                                schedule={'V': {'tested_side': 1}})]
        [item] = self.listed(jobs)
        self.assertEqual(item['matches'], 2)
        [row] = self.record(jobs, mine)['rows']
        self.assertEqual((row['itself'], row['n'], row['won'], row['lost'], row['net']), (True, 2, 1, 1, .25))

    def test_a_tactic_against_itself_under_another_name_counts_once(self):
        mine, twin = scenario('Mine'), scenario('Twin')
        jobs = [self.experiment({'B': against(mine, twin), 'V': mine}, [match('B', 1, 2.0), match('B', 2, 1.0), match('V', 3, 1.0)])]
        item = next(item for item in self.listed(jobs) if item['name'])
        self.assertEqual((item['name'], item['also'], item['matches']), ('Mine', ['Twin'], 3))
        record = self.record(jobs, mine)
        self.assertEqual([(job['id'], job['n']) for job in record['experiments']], [('exp1', 3)])
        self.assertEqual(sum(row['n'] for row in record['rows']), 3)

    def test_a_squad_too_large_for_the_home_side_still_has_a_record(self):
        base = scenario()
        squads = [len(team['players']) for team in app.DEFAULT['teams']]
        self.assertGreater(squads[1], squads[0])
        other = copy.deepcopy(base)
        last = other['teams'][1]['players'][-1]['attributes']
        last[20] += 1 if last[20] < 100 else -1
        home, away = zip(*(combined.fingerprint(app, item, []) for item in (base, app.validate_scenario(other))))
        self.assertEqual(away[0]['tactic'], away[1]['tactic'])
        # Who does not fit at home still makes it another setting.
        self.assertNotEqual(away[0]['setting'], away[1]['setting'])
        self.assertNotEqual(home[0]['setting'], home[1]['setting'])

    def test_another_engine_or_attribute_is_another_match_of_the_same_tactics(self):
        base = scenario()
        attribute = copy.deepcopy(base)
        value = attribute['teams'][1]['players'][0]['attributes'][20]
        attribute['teams'][1]['players'][0]['attributes'][20] = value + 1 if value < 100 else value - 1
        attribute = app.validate_scenario(attribute)
        jobs = [self.experiment({'B': base}, [match('B', 1, 1.0)]),
                self.experiment({'B': attribute}, [match('B', 1, 1.0)]),
                self.experiment({'B': base}, [match('B', 1, 1.0), match('B', 2, 1.0)], engine={'native_dll_sha256': 'newer'})]
        record = self.record(jobs, base)
        self.assertEqual((len(record['rows']), record['total']['n'], record['duplicates']), (1, 4, 0))
        [setup] = record['circumstances']
        self.assertEqual((setup['field'], [item['n'] for item in setup['values']]), ('setup', [2, 1, 1]))
        self.assertEqual({value: (item['experiments'], item['differs']) for value, item in setup['setups'].items()},
                         {'1': ([['exp3', '']], []), '2': ([['exp1', '']], ['engine']),
                          '3': ([['exp2', '']], ['rival_players', 'engine'])})

    def test_other_players_or_set_pieces_are_the_same_tactic_in_another_setup(self):
        base = scenario('Mine')
        taker, order, rival = (copy.deepcopy(base) for _ in range(3))
        taker['teams'][0]['takers']['penalties'] = [3, 4]
        lineup = order['teams'][0]['lineup']
        lineup[9], lineup[10] = lineup[10], lineup[9]
        rival['teams'][1]['captains'] = [5]
        whole = app.validate_scenario(base), app.validate_scenario(taker), app.validate_scenario(order), app.validate_scenario(rival)
        # An A/B against a saved setup, an older one of the save mode with a schedule, and a single run.
        jobs = [self.experiment({'A': whole[0], 'B': whole[1]}, [match('A', 1, 1.0), match('A', 2, 1.0), match('A', 3, 1.0),
                                                                 match('B', 1, 2.0), match('B', 2, 2.0)],
                                setups={'kind': 'saved', 'saved_at': 1, 'differences': []}),
                self.experiment({'A_0_H': whole[0], 'B_0_H': whole[2]}, [match('A_0_H', 1, 1.0), match('B_0_H', 5, 1.0)],
                                schedule={'A_0_H': {'group': 'A', 'tested_side': 0}, 'B_0_H': {'group': 'B', 'tested_side': 0}}),
                self.experiment({'B': whole[3]}, [match('B', 7, 1.0)])]
        mine, other = sorted(self.listed(jobs), key=lambda item: item['name'], reverse=True)
        self.assertEqual((mine['name'], mine['variant'], mine['matches'], other['matches']), ('Mine', 0, 7, 7))
        record = self.record(jobs, whole[1], opened=[identity(base, 1)])
        # Seed 1 of the first setup was played in both comparisons.
        self.assertEqual((record['total']['n'], record['duplicates'], record['conflicts']), (7, 1, 0))
        [row] = record['rows']
        self.assertEqual([(line['value'], line['n'], line['xg']) for line in row['lines']['setup']],
                         [('1', 3, 1.0), ('2', 2, 2.0), ('3', 1, 1.0), ('4', 1, 1.0)])
        [setup] = record['circumstances']
        self.assertEqual({value: (item['experiments'], item['differs']) for value, item in setup['setups'].items()},
                         {'1': ([['exp1', 'A']], []), '2': ([['exp1', 'B']], ['setpieces']),
                          '3': ([['exp2', 'B']], ['players']), '4': ([['exp3', '']], ['rival_setpieces'])})
        # One setup alone; the opponent sees the same matches from the other side.
        self.assertEqual(self.record(jobs, base, where={'setup': '2'})['total']['xg'], 2.0)
        [setup] = self.opponents_record(jobs, base)['circumstances']
        self.assertEqual([item['differs'] for item in setup['setups'].values()],
                         [[], ['rival_setpieces'], ['rival_players'], ['setpieces']])

    def opponents_record(self, jobs, item):
        return self.stored(jobs).record(identity(item, 1))

    def test_home_and_away_are_one_setup(self):
        taker = scenario('Mine')
        taker['teams'][0]['takers']['penalties'] = [3, 4]
        taker['teams'][1]['captains'] = [5]
        inputs = venues(app.validate_scenario(taker))
        sides = {label: int(label.endswith('A')) for label in inputs}
        job = self.experiment(inputs, [match(label, 1, 1.0, side=sides[label]) for label in inputs],
                              schedule={label: {'group': 'B', 'tested_side': side} for label, side in sides.items()})
        record = self.record([job], taker)
        self.assertEqual(record['circumstances'], [])


class Showing(Case):
    """Filters, the total and the circumstances."""

    def setUp(self):
        super().setUp()
        self.mine = scenario('Mine')
        self.rivals = [changed_instruction(scenario('Rival')), scenario('Other', mentality=1)]
        first, second = (against(self.mine, rival) for rival in self.rivals)
        # No engine is checked here, and only a checked one accepts familiarity.
        available = patch.object(app, 'execution_available', lambda: True)
        available.start()
        self.addCleanup(available.stop)
        known = {**first, 'experimental_execution': [{'understanding': 70, 'buy_in': 70, 'opposition': 70}] * 2}
        levels = {'P': 'underdog', 'Q': 'favourite', 'R': 'favourite'}
        # Rival: 2 as underdog (0 and 1 points, xG -1 and -2), 4 as favourite (3 each, +1 to +4). Other: 1 win.
        runs = [match('P', 1, 0., 1., score=(0, 1)), match('P', 2, 0., 2., score=(1, 1)),
                *(match('Q', seed, float(seed), 0.) for seed in (1, 2, 3, 4)), match('R', 1, 5., 1.)]
        self.jobs = [self.experiment({'P': first, 'Q': known, 'R': second}, runs, schedule={
            label: {'matchup': level, 'tested_side': 0} for label, level in levels.items()})]

    def test_the_total_covers_the_rows_shown(self):
        record = self.record(self.jobs, self.mine)
        self.assertEqual([(row['name'], row['n']) for row in record['rows']], [('Rival', 6), ('Other', 1)])
        total = record['total']
        self.assertEqual((total['n'], total['won'], total['drawn'], total['lost']), (7, 5, 1, 1))
        self.assertAlmostEqual(total['points'], 16 / 7)
        self.assertAlmostEqual(total['net'], (-3 + 10 + 4) / 7)
        self.assertEqual(record['hidden'], {'tactics': 0, 'matches': 0})
        # What the total is made of.
        self.assertEqual(total['mix'][0], {'field': 'quality', 'values': [{'value': 'underdog', 'n': 2}, {'value': 'favourite', 'n': 5}]})
        record = self.record(self.jobs, self.mine, minimum=2)
        self.assertEqual(([row['name'] for row in record['rows']], record['hidden'], record['total']['n']),
                         (['Rival'], {'tactics': 1, 'matches': 1}, 6))
        record = self.record(self.jobs, self.mine, minimum=7)
        self.assertEqual((record['rows'], record['hidden'], record['total']), ([], {'tactics': 2, 'matches': 7}, None))

    def test_circumstances_under_a_row_and_as_a_filter(self):
        rival = identity(self.rivals[0])
        record = self.record(self.jobs, self.mine, opened=[rival, store.TOTAL])
        self.assertEqual([item['field'] for item in record['circumstances']], ['quality', 'familiarity'])
        [row, other] = record['rows']
        self.assertNotIn('lines', other)
        low, high = row['lines']['quality']
        self.assertEqual((low['value'], low['n'], low['points'], low['net']), ('underdog', 2, .5, -1.5))
        self.assertEqual((high['value'], high['n'], high['points'], high['net']), ('favourite', 4, 3.0, 2.5))
        self.assertEqual([(line['value'], line['n']) for line in row['lines']['familiarity']], [('', 2), ('70:70', 4)])
        self.assertEqual([(line['value'], line['n']) for line in record['total']['lines']['quality']],
                         [('underdog', 2), ('favourite', 5)])
        # The minimum looks at the matches that the filter leaves.
        record = self.record(self.jobs, self.mine, where={'quality': 'underdog', 'venue': 'gone'}, minimum=2, opened=[rival])
        self.assertEqual((record['where'], record['total']['n'], record['hidden']), ({'quality': 'underdog'}, 2, {'tactics': 0, 'matches': 0}))
        self.assertEqual(sorted(record['rows'][0]['lines']), ['experiment', 'familiarity'])
        self.assertEqual([item['n'] for item in record['circumstances'][0]['values']], [2, 5])

    def test_ranges_by_hand(self):
        [row, other] = self.record(self.jobs, self.mine, where={'quality': 'favourite'})['rows']
        # 1, 2, 3, 4: standard error 0.6455, and 3.182 of them on either side at 3 degrees of freedom.
        for found, want in zip(row['net_range'], (2.5 - 2.054, 2.5 + 2.054)):
            self.assertAlmostEqual(found, want, 3)
        # Four wins in four: as if the next three were a win, a draw and a defeat. Variance of 5, 1, 1 over 7.
        error = math.sqrt((46 / 7 - (16 / 7) ** 2) / 7)
        self.assertAlmostEqual(row['points_range'][0], 3 - 3.182 * error)
        self.assertEqual(row['points_range'][1], 3)
        # One match has no range.
        self.assertEqual((other['n'], other['net_range'], other['points_range']), (1, None, None))

    def test_differences_between_circumstances_are_not_taken_for_luck_and_shared_seeds_are(self):
        groups = [[(1, 0.), (2, 2.)], [(3, 10.), (4, 12.)]]
        # Within each group a variance of 2: (2*2 + 2*2) / 16.
        variance, freedom = store.spread(groups)
        self.assertAlmostEqual(variance, .5)
        self.assertEqual(freedom, 2)
        # The same seeds move alike: (1 + 1) * sqrt(2) / 4 for one seed and minus that for the other.
        variance, freedom = store.spread([[(1, 0.), (2, 2.)], [(1, 10.), (2, 12.)]])
        self.assertAlmostEqual(variance, 1.0)
        self.assertEqual(freedom, 1)
        # Opposite moves do not make the range narrower than independent matches would.
        self.assertAlmostEqual(store.spread([[(1, 0.), (2, 2.)], [(1, 12.), (2, 10.)]])[0], .5)
        # Only single matches: one group. One match: nothing.
        self.assertAlmostEqual(store.spread([[(1, 0.)], [(2, 2.)]])[0], 1.0)
        self.assertIsNone(store.spread([[(1, 0.)]]))


class Kinds(Case):
    def test_what_cannot_be_established_is_left_out_and_counted(self):
        good = self.experiment({'B': scenario()}, [match('B', 1, 1.0)])
        record = self.experiment({'B': scenario()}, [match('B', 2, 1.0)])
        (record['_dir'] / 'provenance.json').write_text(json.dumps({'config_hashes': {}}), encoding='utf8')
        missing = self.experiment({'B': scenario()}, [match('B', 3, 1.0)])
        (missing['_dir'] / 'B.bin').unlink()
        changed = self.experiment({'B': scenario()}, [match('B', 4, 1.0)])
        (changed['_dir'] / 'B.json').write_text(json.dumps(changed_instruction(scenario())), encoding='utf8')
        episode = self.experiment({'B': scenario()}, [match('B', 5, 1.0)], experiment_type='setpiece_episode')
        quick = self.experiment({'B': scenario()}, [{'variant': 'B', 'seed': 6, 'result': {'score': [1, 0]}}])
        ready = self.ready([good, record, missing, changed, episode, quick])
        excluded = [dict(data['excluded']) for _, data in ready]
        self.assertEqual(excluded, [{}, {'record': 1}, {'inputs': 1}, {'version': 1}, {'setpiece': 1}, {'noxg': 1}])
        self.assertEqual([len(data['matches']) for _, data in ready], [1, 0, 0, 0, 0, 0])

    def test_changed_versions_are_left_out_until_asked_for(self):
        base = scenario('Mine')
        changed = changed_instruction(base)
        lab = self.experiment({'T0000B': base, 'T0000V000': changed},
                              [match('T0000B', 1, 1.0), match('T0000V000', 1, 5.0, score=(0, 2)), match('T0000B', 2, 3.0)],
                              tactical_screen={'exploration_seeds': [1], 'validation_seeds': [2], 'cases': [
                                  {'entries': [{'baseline': 'T0000B', 'variant': 'T0000V000', 'side': 0}]}]})
        self.assertEqual([(item['name'], item['matches']) for item in self.listed([lab], variants=False)], [('', 3), ('Mine', 2)])
        self.assertEqual(len(self.listed([lab])), 3)
        # The opponent met the changed version once; it counts on request, from the opponent's side.
        kept, opponent = self.stored([lab]), identity(base, 1)
        plain = kept.record(opponent)
        self.assertEqual((plain['total']['n'], plain['changed']), (2, 1))
        self.assertEqual(plain['experiments'], [{'id': 'exp1', 'n': 3, 'changed': 1, 'name': 'exp1', 'created': None, 'source': 'own'}])
        full = kept.record(opponent, changed=True)
        self.assertEqual((full['total']['n'], full['total']['won'], full['changed']), (3, 1, 1))
        self.assertEqual([row['whole'] for row in full['rows']], [True, False])
        # The same version entered as a tactic of its own is one like any other.
        entered = self.experiment({'B': changed}, [match('B', 4, 1.0)])
        self.assertEqual([item['matches'] for item in self.listed([lab, entered], variants=False)], [4, 2, 2])

    def test_a_plan_without_saved_documents_is_rebuilt_from_what_was_sent(self):
        base = scenario()
        edited = changed_instruction(base)
        key = next(k for k, v in edited['teams'][0]['instructions'].items() if base['teams'][0]['instructions'][k] != v)
        settings = {'automatic': app.tactical_analysis.sampling_plan.VERSION, 'side': 0,
                    'contexts': [{'base': 0, 'side': 0, 'reverse': False, 'matchup': 'even'}],
                    'options': [{'slot': None, 'phase': None,
                                 'edit': {'instructions': {key: edited['teams'][0]['instructions'][key]}}}]}
        job = self.experiment({}, [match('C000x000', 1, 1.0), match('P00000', 2, 1.0)], tactical_screen=settings)
        content = json.dumps(base).encode('utf8')
        (job['_dir'] / 'base000.json').write_bytes(content)
        (job['_dir'] / 'C000x000.bin').write_bytes(app.encode_scenario(edited))
        (job['_dir'] / 'provenance.json').write_text(json.dumps(
            {**ENGINE, 'sampling_bases': [['base000.json', hashlib.sha256(content).hexdigest()]]}), encoding='utf8')
        data = combined.prepare(app, job, job['runs'])
        self.assertEqual((len(data['matches']), dict(data['excluded'])), (1, {'inputs': 1}))
        self.assertEqual([side[2] for side in data['inputs'][0]['sides']], [0, 1])
        self.assertEqual(data['tactics'][0]['id'], identity(edited))


class Rebuilt(Case):
    def test_rebuilding_keeps_the_player_instructions_that_were_sent(self):
        base = scenario()
        option, sent = trial_changes(base)[3]
        settings = {'automatic': app.tactical_analysis.sampling_plan.VERSION, 'side': 0, 'options': [],
                    'contexts': [{'base': 0, 'side': 0, 'reverse': False, 'matchup': 'even'}]}
        # The plan itself no longer makes the instruction; the sent input still has it.
        job = self.experiment({}, [match('Cx000', 1, 1.0)], tactical_screen=settings)
        content = json.dumps(base).encode('utf8')
        (job['_dir'] / 'base000.json').write_bytes(content)
        (job['_dir'] / 'Cx000.bin').write_bytes(app.encode_scenario(sent))
        (job['_dir'] / 'provenance.json').write_text(json.dumps(
            {**ENGINE, 'sampling_bases': [['base000.json', hashlib.sha256(content).hexdigest()]]}), encoding='utf8')
        data = combined.prepare(app, job, job['runs'])
        self.assertEqual((dict(data['excluded']), data['tactics'][0]['id']), ({}, identity(sent)))


class LongShots(Case):
    def test_the_calm_score_gets_back_what_long_shots_cost_it(self):
        group, more, fewer = '27', 1799907952, 2021157752
        for home, away, lean in ((None, None, 0.), (more, None, .034), (None, more, -.034), (more, fewer, .068), (fewer, fewer, 0.)):
            item = scenario()
            for team, value in zip(item['teams'], (home, away)):
                if value:
                    team['instructions'][group] = value
            runs = [match('B', seed, 1.0) for seed in (1, 2)]
            for run in runs:
                for shots, team in zip((14, 9), run['statistics']['teams']):
                    team.update(shots=shots, shots_on_target=shots // 3)
            found = combined.prepare(app, *(lambda job: (job, job['runs']))(self.experiment({'B': item}, runs)))['matches']
            plain = [combined._calm(run['result']['score'], [float(team['xg']) for team in run['statistics']['teams']], run['statistics']['teams']) for run in runs]
            for row, calm in zip(found, plain, strict=True):
                self.assertAlmostEqual(row[-1] - calm, lean / 2, 9)


class VariedTactics(Case):
    """Only the matches whose sent tactic is exactly the same count for it."""

    def check(self, own, trials, **fields):
        base = scenario()
        changes = trial_changes(base)
        sent = {own: base, **{label: changes[number][1] for number, label in enumerate(trials)}}
        matches, seed = [], 0
        for number, label in enumerate(sent):
            for _ in range(number + 1):
                seed += 1
                matches.append(match(label, seed, 1.0 + number))
        lab = self.experiment(sent, matches, **fields)
        # Direct calculation: the matches whose sent bytes are those of the starting tactic.
        start = app.encode_scenario(base)
        same = [item for item in matches if app.encode_scenario(sent[item['variant']]) == start]
        self.assertEqual(len(same), 1 + 2)  # the tactic itself and the change that changes nothing
        counts = {item['id']: item['matches'] for item in self.listed([lab])}
        self.assertEqual(len(counts), 1 + 5)
        self.assertEqual(counts[identity(base)], len(same))
        self.assertEqual(counts[identity(base, 1)], len(matches))
        # Each changed version is the tactic that importing it on its own gives.
        for number in range(1, 5):
            self.assertEqual(counts[identity(changes[number][1])], number + 2)
        # Opponents of a plan are worked out once; every input still reads as if worked out alone.
        prepared = combined.prepare(app, lab, lab['runs'])
        for entry, item in zip(prepared['inputs'], sent.values()):
            alone = combined.fingerprint(app, item, [ENGINE[key] for key in combined.ENGINE_FIELDS])
            for place, side in zip(entry['sides'], alone):
                self.assertEqual((prepared['tactics'][place[0]]['id'], prepared['settings'][place[1]]['id']),
                                 (side['tactic'], side['setting']))

    def test_a_lab_screen(self):
        changes = trial_changes(scenario())
        options = []
        for option, changed in changes:
            if option['kind'] == 'team':
                edit = {'instructions': {option['group_id']: option['value']}}
                options.append({'slot': None, 'phase': None, 'edit': edit})
            else:
                cell = changed['teams'][0]['phases'][option['phase']][option['slot']]
                options.append({'slot': option['slot'], 'phase': option['phase'],
                                'edit': {'cell': cell, 'instructions': cell['instructions']}})
        settings = {'automatic': app.tactical_analysis.sampling_plan.VERSION, 'side': 0, 'options': options,
                    'contexts': [{'base': 0, 'side': 0, 'reverse': False, 'matchup': 'even'}]}
        self.check(app.tactical_analysis.sampling_plan.cell_label((), 0),
                   [app.tactical_analysis.sampling_plan.cell_label((number,), 0) for number in range(5)],
                   tactical_screen=settings)

    def test_a_search(self):
        import desktop_best_tactic
        options = [option for option, _ in trial_changes(scenario())]
        settings = {'best': 1, 'side': 0, 'options': options,
                    'contexts': [{'base': 0, 'side': 0, 'reverse': False, 'matchup': 'even'}]}
        self.check('T0-0', [desktop_best_tactic._label(settings, 'S', (number,), 0) for number in range(5)],
                   tactical_screen=settings)


class Listed(Case):
    def test_a_comparison_of_listed_tactics(self):
        first, second = scenario('First'), changed_instruction(scenario('Second'))
        pool = app.tactical_analysis.compare_mode().fm27_tactic_pool
        entries = [{key: value for key, value in pool.entry_from_team(item['teams'][0], name).items() if key != 'weight'}
                   for item, name in ((first, 'First'), (second, 'Second'))]
        settings = {'compare': app.tactical_analysis.compare_mode().compare.VERSION, 'side': 0, 'tactics': entries,
                    'contexts': [{'base': 0, 'side': 0, 'reverse': 0, 'opponent': 'Rival', 'matchup': 'even'}]}
        job = self.experiment({'M0-0': first}, [match('M0-0', 1, 1.0), match('M1-0', 1, 2.0)], tactical_screen=settings)
        content = json.dumps(first).encode('utf8')
        (job['_dir'] / 'base000.json').write_bytes(content)
        # Only the first tactic has a saved document; the other is rebuilt from the sent input.
        (job['_dir'] / 'M1-0.bin').write_bytes(app.encode_scenario(second))
        (job['_dir'] / 'provenance.json').write_text(json.dumps(
            {**ENGINE, 'sampling_bases': [['base000.json', hashlib.sha256(content).hexdigest()]]}), encoding='utf8')
        # Every listed tactic is one as it was entered, not a changed version of the first.
        listed = self.listed([job], variants=False)
        self.assertEqual(sorted((item['name'], item['matches']) for item in listed), [('First', 1), ('Rival', 2), ('Second', 1)])
        self.assertEqual(self.record([job], second)['total']['xg'], 2.0)


class Saving(Case):
    def test_new_experiments_save_fingerprints_and_they_are_used(self):
        base = scenario()
        job = self.experiment({'B': base}, [match('B', 1, 1.0)])
        worked_out = combined.prepare(app, job, job['runs'])
        recorder = combined.Recorder(app, job, [('B', 'B', base)])
        for _ in range(400):
            if recorder.waiting.empty():
                break
            time.sleep(0.01)
        recorder.close()
        saved = json.loads((job['_dir'] / combined.FINGERPRINTS).read_text(encoding='utf8'))
        self.assertEqual((saved['app_version'], saved['fork_version'], list(saved['inputs'])), (app.APP_VERSION, app.FORK_VERSION, ['B']))
        with patch.object(combined, 'fingerprint', side_effect=AssertionError('worked out again')):
            self.assertEqual(combined.prepare(app, job, job['runs']), worked_out)
        # A changed input is not believed.
        (job['_dir'] / 'B.bin').write_bytes(app.encode_scenario(changed_instruction(base)))
        self.assertEqual(dict(combined.prepare(app, job, job['runs'])['excluded']), {'inputs': 1})

    def test_stopping_does_not_wait_for_the_tactics_still_to_come(self):
        base, began = scenario(), threading.Event()
        job = self.experiment({'B': base}, [match('B', 1, 1.0)])
        def slow(*args):
            began.set()
            time.sleep(0.05)
            return {}
        with patch.object(combined, '_entry', side_effect=slow) as entry:
            with combined.Recorder(app, job) as recorder:
                for number in range(200):
                    recorder.add('B', f'B{number}', base)
                self.assertTrue(began.wait(5))
        self.assertLess(entry.call_count, 5)
        # What was done by then is kept.
        saved = json.loads((job['_dir'] / combined.FINGERPRINTS).read_text(encoding='utf8'))
        self.assertEqual(len(saved['inputs']), entry.call_count)


class Uneven(Case):
    """Matches in which one team is better though nobody chose that are not counted."""

    def test_teams_are_compared_by_what_was_sent(self):
        even = venues(scenario())
        sent = [app.encode_scenario(item) for item in even.values()]
        self.assertEqual([self.alike(app, payload) for payload in sent], [True, True])
        self.assertFalse(self.alike(app, app.encode_scenario(scenario())))
        for phase, place, value in (('outfield', 24, 5), ('keeper', 26, 5), ('familiarity', None, 1)):
            item = copy.deepcopy(next(iter(even.values())))
            team = item['teams'][1]
            starters = [team['players'][number]['attributes'] for number in team['lineup']]
            for starter in starters[1:] if phase == 'outfield' else starters[:1] if phase == 'keeper' else starters[1:4]:
                if place is None:
                    starter[2:15] = [value] * 13
                else:
                    for index in combined.OUTFIELD if phase == 'outfield' else combined.KEEPING:
                        starter[index] += value
            with self.subTest(phase):
                self.assertFalse(self.alike(app, app.encode_scenario(item)))

    def test_only_matches_without_a_chosen_strength_are_looked_at(self):
        runs = [match('B', 1, 1.0), match('B', 2, 1.0)]
        for alike, chosen, counted, quality, left in ((False, {}, 0, None, {'uneven': 2}), (True, {}, 2, 'even', {}), (None, {}, 2, None, {}),
                                                      (False, {'run_conditions': {'matchup': {'id': 'underdog'}}}, 2, 'underdog', {}),
                                                      (False, {'attribute_screen': {'side': 0}}, 2, None, {})):
            with self.subTest(alike=alike, chosen=chosen), patch.object(combined, '_alike', return_value=alike):
                job = self.experiment({'B': scenario()}, runs, **chosen)
                data = combined.prepare(app, job, runs)
                self.assertEqual((len(data['matches']), data['excluded'], [item['quality'] for item in data['settings'][:1]]),
                                 (counted, left, [quality] if counted else []))


class Filters(Case):
    def test_the_index_names_the_tactics_and_opponents_of_an_experiment(self):
        base, other = scenario('Press'), scenario('Block')
        other['teams'][1]['tactic_name'] = 'Rival'
        jobs = [self.experiment({'B': base}, [match('B', 1, 1.0)],
                                tactic_snapshots={'B': {'name': 'Press', 'opponent': {'name': 'Old'}}}),
                self.experiment({'B': other}, [match('B', 1, 2.0)])]
        with patch.object(app, 'RUNS', self.runs), patch.object(app, 'JOBS', {job['id']: job for job in jobs}):
            kept = combined._store(app)
            self.addCleanup(kept.close)
            combined._take(app, kept, jobs[1])
            found = combined.request(app, {'index': True})['jobs']
        nothing = {'xp': None, 'xp_range': None, 'net': None}
        self.assertEqual(found['exp1'], {'tactics': [['', 'Press']], 'opponents': ['Old'], **nothing})
        self.assertEqual(found['exp2'], {'tactics': [[identity(other), 'Block']], 'opponents': ['Rival'], **nothing, 'net': 1.0})


class Apart(Case):
    """Large experiments are worked out in separate processes, with the same result."""

    def build(self):
        changes = trial_changes(scenario())
        sent = {f'V{number}': changed for number, (_, changed) in enumerate(changes)}
        return self.experiment(sent, [match(label, number, 1.0) for number, label in enumerate(sent)])

    def test_the_processes_give_what_the_server_gives_and_a_stopped_read_goes_on(self):
        job = self.build()
        alone = combined.prepare(app, job, job['runs'])
        key = ['a key']
        with patch.object(app, 'RUNS', self.runs), patch.object(combined, 'SHARE', 2):
            solved = combined._solved(app, job, job['runs'], key)
            self.assertEqual(len(solved), 5)
            with patch.object(combined, '_solve', side_effect=AssertionError('worked out in the server')):
                self.assertEqual(combined.prepare(app, job, job['runs'], solved=solved), alone)
            # Half of the file, with its last line cut off, is what closing the app can leave behind.
            part = self.runs.parent / combined.CACHE / f'{job["id"]}.part'
            done = [(stem, solved.get(stem)) for stem in list(solved)[:2]]
            part.write_text('\n'.join([json.dumps(key), json.dumps(done), '[["V4", {"si']), encoding='utf8')
            asked = []

            def record(slim, provenance, todo, emit, playing):
                asked.extend(stem for _, stem in todo)
                return todo
            with patch('desktop_combined_workers.solve', side_effect=record):
                again = combined._solved(app, job, job['runs'], key)
            self.assertEqual(sorted(asked), sorted(set(solved) - {stem for stem, _ in done}))
            # What no process worked out, the server does itself.
            self.assertEqual(combined.prepare(app, job, job['runs'], solved=again), alone)
            asked.clear()
            with patch('desktop_combined_workers.solve', side_effect=record):
                combined._solved(app, job, job['runs'], ['another version'])
            self.assertEqual(len(asked), 5)

    def test_one_process_while_matches_are_played(self):
        import desktop_combined_workers as workers
        started, emitted, pause = [], [], 0

        class Fake:
            def __init__(self):
                self.stdin, self.stdout, self.sent = self, self, None

            def write(self, text):
                self.sent = json.loads(text)

            def readline(self):
                time.sleep(pause)
                return json.dumps([[stem, 'inputs'] for _, stem in self.sent])

            def flush(self):
                pass
            close = kill = flush

            def wait(self, timeout):
                pass

        def start(job, provenance):
            started.append(Fake())
            return started[-1]
        todo = [(f'v{n}', f's{n}') for n in range(workers.CHUNK * 8)]
        with patch.object(workers, '_start', start), patch.object(workers, '_processes', return_value=4):
            self.assertEqual(workers.solve({}, {}, todo, emitted.extend, lambda: True), [])
            self.assertEqual((len(started), len(emitted)), (1, len(todo)))
            started.clear()
            pause = .2  # long enough for all four to get a share
            workers.solve({}, {}, todo, emitted.extend, lambda: False)
            self.assertEqual(len(started), 4)


class Reading(Case):
    """What the page gets, from experiments that come, grow and go."""

    def setUp(self):
        super().setUp()
        self.jobs = {}
        for name, value in (('RUNS', self.runs), ('JOBS', self.jobs)):
            changed = patch.object(app, name, value)
            changed.start()
            self.addCleanup(changed.stop)
        for kept in (combined._stores, combined._failed):
            changed = patch.dict(kept, clear=True)
            changed.start()
            self.addCleanup(changed.stop)
        self.addCleanup(self.close)

    def close(self):
        """As when the app is closed."""
        while combined._worker:
            time.sleep(.01)
        for kept in combined._stores.values():
            kept.close()
        combined._stores.clear()
        combined._checked.clear()

    def add(self, *args, **fields):
        job = self.experiment(*args, **fields)
        self.jobs[job['id']] = job
        return job

    def ask(self, **more):
        deadline = time.time() + 30
        while True:
            answer = combined.request(app, {'list': True, 'tactic': identity(scenario()), **more})
            if 'preparing' not in answer or time.time() > deadline:
                return answer
            time.sleep(.02)

    def test_the_list_agrees_with_the_record_when_the_quality_of_some_matches_is_unknown(self):
        self.add({'B': scenario()}, [match('B', seed, 2.0) for seed in range(60)])
        self.add({'B': scenario()}, [match('B', seed, 1.0, score=(0, 1) if seed % 3 else (2, 1)) for seed in range(60, 180)],
                 run_conditions={'matchup': {'id': 'even'}})
        answer = self.ask()
        total, item = answer['record']['total'], next(item for item in answer['tactics'] if item['name'])
        self.assertEqual((item['qualities'], item['counted'], total['n'], item['xp_matches']), ({'even': 120}, 180, 180, 120))
        for field in ('points', 'net', 'xp'):
            self.assertAlmostEqual(item[field], total[field])
        self.assertTrue(item['xp_range'][0] < item['xp'] < item['xp_range'][1])

    def test_an_experiment_that_ends_is_taken_in_without_being_asked(self):
        kept = combined._store(app)
        self.add({'B': scenario()}, [match('B', 1, 1.0)])
        with patch.object(combined, '_following', False):
            combined.follow(app)  # not before the app has started up
            self.assertEqual((combined._worker, kept.experiments(0)), (None, {}))
            combined.begin(app, 0)
            deadline = time.time() + 30
            while 'exp1' not in kept.experiments(0) and time.time() < deadline:
                time.sleep(.02)
            self.add({'B': scenario()}, [match('B', 2, 1.0)])
            combined.follow(app)
            while len(kept.experiments(0)) < 2 and time.time() < deadline:
                time.sleep(.02)
            while combined._worker:
                time.sleep(.01)
        self.assertEqual(list(kept.experiments(0)), ['exp1', 'exp2'])

    def test_an_experiment_is_read_once_and_then_only_what_was_added(self):
        job = self.add({'B': scenario()}, [match('B', 1, 1.0)])
        answer = self.ask()
        self.assertEqual((answer['record']['total']['n'], len(answer['tactics']), answer['ready'], answer['left']), (1, 2, 1, {}))
        # After a restart as well.
        self.close()
        with patch.object(combined, 'prepare', side_effect=AssertionError('read twice')):
            self.assertEqual(self.ask()['record']['total']['n'], 1)
        self.assertEqual(combined.index(app)['jobs'][job['id']]['tactics'][0][1], 'Mine')
        # While it is continued, what was taken in stays.
        job['status'] = 'running'
        self.assertEqual(self.ask()['record']['total']['n'], 1)
        job['runs'] = job['runs'] + [match('B', 2, 1.0), match('B', 3, 1.0)]
        job.update(completed=3, finished=2, status='complete')
        with patch.object(combined, 'prepare', side_effect=combined.prepare) as prepare:
            self.assertEqual(self.ask()['record']['total']['n'], 3)
        self.assertEqual([[run['seed'] for run in call.args[2]] for call in prepare.call_args_list], [[2, 3]])
        self.assertEqual(self.ask(ids=[])['record']['total'], None)
        self.assertNotIn('record', self.ask(tactic='unknown'))
        # Other matches in place of the ones known: everything is read again.
        job['runs'] = [match('B', seed, 2.0, score=(3, 0)) for seed in range(7, 12)]
        job.update(completed=5, finished=3)
        answer = self.ask()
        self.assertEqual((answer['record']['total']['n'], answer['record']['total']['xg'], answer['tactics'][0]['matches']), (5, 2.0, 5))

    def test_a_deleted_experiment_goes_and_one_that_is_not_listed_yet_stays(self):
        first, second = (self.add({'B': scenario()}, [match('B', seed, 1.0)]) for seed in (1, 2))
        self.assertEqual(self.ask()['record']['total']['n'], 2)
        del self.jobs[second['id']]
        self.assertEqual(self.ask()['record']['total']['n'], 2)
        shutil.rmtree(second['_dir'])
        combined.forget(app, second['id'])
        answer = self.ask()
        self.assertEqual((answer['record']['total']['n'], answer['ready'], answer['tactics'][0]['matches']), (1, 1, 1))

    def test_a_damaged_file_or_one_of_another_version_is_made_again(self):
        self.add({'B': scenario()}, [match('B', 1, 1.0)])
        whole = self.ask()
        path = self.runs.parent / combined.STORE
        size = path.stat().st_size
        for damage in (b'not a database' * 100, None, 'version'):
            with self.subTest(damage):
                self.close()
                if damage == 'version':
                    with closing(sqlite3.connect(path)) as db:
                        db.execute("UPDATE meta SET value='older'")
                        db.commit()
                elif damage:
                    path.write_bytes(damage)
                else:  # the middle of the file, which the page would read only later
                    with open(path, 'r+b') as stream:
                        stream.seek(4096)
                        stream.write(b'\xff' * (size - 2 * 4096))
                again = self.ask()
                self.assertEqual([again[name] for name in ('record', 'tactics', 'left')], [whole[name] for name in ('record', 'tactics', 'left')])

    def test_an_unreadable_experiment_is_counted_and_not_tried_over_and_over(self):
        self.add({'B': scenario()}, [match('B', 1, 1.0)])
        bad = self.add({'B': scenario()}, [{'variant': 'B'}])
        answer = self.ask()
        self.assertEqual((answer['left'], answer['ready'], 'preparing' in answer), ({'unreadable': 1}, 1, False))
        bad['runs'], bad['finished'] = [match('B', 2, 1.0)], 2
        self.assertEqual((self.ask()['left'], self.ask()['record']['total']['n']), ({}, 2))

    def test_what_an_earlier_version_prepared_is_used(self):
        job = self.add({'B': scenario(), 'C': changed_instruction(scenario())}, [match('B', 1, 1.0), match('C', 2, 1.5), match('B', 3, 1.0)])
        data = combined.prepare(app, job, job['runs'])
        for entry in data['inputs']:
            del entry['stem'], entry['start']
        data['matches'] = [row[:-1] for row in data['matches']]
        for tactic in data['tactics']:
            tactic.pop('shape', None)
        folder = self.runs.parent / combined.CACHE
        folder.mkdir()
        (folder / f'{job["id"]}.json').write_text(json.dumps(
            {**data, 'key': [combined.VERSION, combined._digest(app.DEFAULT), 3, 1, 'interrupted']}), encoding='utf8')
        with patch.object(combined, '_solve', side_effect=AssertionError('worked out again')):
            answer = self.ask()
        self.assertEqual(answer['record']['total']['n'], 2)
        self.assertEqual({len(tactic['shape']) for tactic in answer['tactics']}, {2})
        job['runs'] = job['runs'] + [match('B', 4, 1.0)]
        job.update(completed=4)
        self.assertEqual(self.ask()['record']['total']['n'], 3)
        with combined._store(app).change() as change:
            self.assertEqual(change.db.execute('SELECT COUNT(*) FROM inputs').fetchone()[0], 2)

    def test_matches_from_tests_are_counted_on_request_and_never_listed_as_experiments(self):
        own = self.add({'B': scenario('Mine')}, [match('B', 1, 1.0), match('B', 2, 1.0)])
        test = self.experiment({'B': scenario('Variant of Mine')}, [match('B', 2, 1.0), match('B', 3, 2.0, score=(0, 1))])
        folder = self.runs.parent / combined.TESTS
        folder.mkdir()
        combined.write_tests(folder / 'tests.sqlite', 'Tests', [('a', 'First test', 5., combined.prepare(app, test, test['runs']))])
        answer = self.ask()
        self.assertEqual([(item['file'], item['title'], item['matches'], item['tactics'], item['state']) for item in answer['datasets']],
                         [('tests.sqlite', 'Tests', 2, 1, 'ready')])
        # The match that was also played in the own experiment counts once, and the own name comes first.
        mine = next(item for item in answer['tactics'] if item['id'] == identity(scenario()))
        self.assertEqual([mine[name] for name in ('name', 'also', 'matches', 'own', 'test')], ['Mine', ['Variant of Mine'], 3, 2, 1])
        record = answer['record']
        self.assertEqual((record['total']['n'], record['duplicates'], answer['ready']), (3, 1, 1))
        self.assertEqual([(item['id'], item['name'], item['source']) for item in record['experiments']],
                         [(own['id'], own['name'], 'own'), ('test:tests:a', 'First test', 'test')])
        self.assertIn({'field': 'source', 'values': [{'value': 'own', 'n': 2}, {'value': 'test', 'n': 1}]}, record['circumstances'])
        self.assertEqual(self.ask(where={'source': 'test'})['record']['total']['n'], 1)
        without = self.ask(tests=False)
        self.assertEqual((without['record']['total']['n'], without['tactics'][0]['matches']), (2, 2))
        self.assertEqual(list(combined.index(app)['jobs']), [own['id']])
        # Another file of the same name, then none.
        combined.write_tests(folder / 'tests.sqlite', 'Tests', [('a', 'First test', 5., combined.prepare(app, test, test['runs'][1:]))])
        self.assertEqual(self.ask()['record']['duplicates'], 0)
        (folder / 'tests.sqlite').write_bytes(b'nothing of use')
        answer = self.ask()
        self.assertEqual((answer['datasets'][0]['state'], answer['record']['total']['n']), ('unreadable', 2))
        (folder / 'tests.sqlite').unlink()
        self.assertEqual(self.ask()['datasets'], [])

    def test_the_list_is_filtered_and_sorted_by_estimated_points(self):
        strong, weak = scenario('Strong'), changed_instruction(scenario('Weak'))
        source = random.Random(3)

        def some(variant, win, count):
            won = [source.random() < win for _ in range(count)]
            return [match(variant, seed, source.random() + (1.4 if good else .4), .9 if good else 1.9, score=source.choice(((1, 0), (2, 1), (2, 0)))[::1 if good else -1])
                    for seed, good in enumerate(won)]
        self.add({'B': strong}, some('B', .7, 150), created=10., run_conditions={'matchup': {'id': 'even'}})
        self.add({'B': weak}, some('B', .3, 200), created=20., run_conditions={'matchup': {'id': 'even'}})

        def names(**choices):
            return [item['name'] or 'rival' for item in self.ask(list=choices)['tactics']]
        self.assertEqual(names(sort='xp'), ['Strong', 'rival', 'Weak'])
        self.assertEqual(names(sort='xp', direction=1, limit=1), ['Weak'])
        self.assertEqual(names(text='stro'), ['Strong'])
        self.assertEqual(names(minimum=160), ['rival', 'Weak'])
        self.assertEqual(names(quality='even'), ['rival', 'Weak', 'Strong'])
        self.assertEqual(names(quality='favourite'), [])
        self.assertEqual(names(source='test'), [])
        item = next(item for item in self.ask(list={})['tactics'] if item['name'] == 'Strong')
        self.assertEqual((item['last'], item['qualities'], item['origin'], item['counted'], item['tested']), (10., {'even': 150}, None, 150, 150))
        rival = next(item for item in self.ask(list={})['tactics'] if not item['name'])
        self.assertEqual((rival['matches'], rival['tested']), (350, 0))
        total = self.ask(tactic=item['id'])['record']['total']
        self.assertAlmostEqual(item['xp'], total['xp'])
        for one, other in zip(item['xp_range'], total['xp_range']):
            self.assertAlmostEqual(one, other)
        self.assertTrue(item['xp_range'][0] < item['xp'] < item['xp_range'][1])
        alone = combined.index(app)['jobs']['exp1']
        self.assertAlmostEqual(alone['xp'], item['xp'])

    def test_points_are_estimated_from_matches_between_even_teams_only(self):
        for quality, goals, first in (('even', (1, 1), 0), ('favourite', (3, 0), 120), ('underdog', (0, 2), 240)):
            self.add({'B': scenario()}, [match('B', seed, 1.0 + seed % 5 / 10, score=goals if seed % 4 else (1, 0)) for seed in range(first, first + 120)],
                     run_conditions={'matchup': {'id': quality}})
        item = next(item for item in self.ask(list={})['tactics'] if item['name'])
        alone, jobs = self.ask(ids=['exp1'])['record']['total'], combined.index(app)['jobs']
        self.assertEqual((item['counted'], item['xp_matches'], item['xp'], item['xp_range']), (360, 120, alone['xp'], alone['xp_range']))
        self.assertEqual([jobs[key]['xp'] for key in ('exp1', 'exp2', 'exp3')], [alone['xp'], None, None])
        # The others stand apart, with what was really won.
        self.assertEqual({level: (row['counted'], row['points'], row['xp'] is None) for level, row in item['levels'].items()},
                         {'even': (120, 1.5, False), 'favourite': (120, 3, True), 'underdog': (120, .75, True)})
        record = self.ask(open=['total'])['record']['total']
        self.assertEqual((record['n'], record['xp']), (360, alone['xp']))
        self.assertEqual([(row['value'], row['xp'] is None) for row in record['lines']['quality']],
                         [('underdog', True), ('even', False), ('favourite', True)])

    def test_matches_without_shots_have_no_estimate(self):
        runs = [match('B', seed, 1.0) for seed in range(150)]
        for run in runs[:60]:
            for team in run['statistics']['teams']:
                del team['shots']
        self.add({'B': scenario()}, runs, run_conditions={'matchup': {'id': 'even'}})
        item = next(item for item in self.ask(list={})['tactics'] if item['name'])
        self.assertEqual((item['counted'], item['xp_matches'], item['xp'], item['points']), (150, 90, None, 3))

    def test_a_malformed_request_is_refused(self):
        for wrong in ({'ids': 'all'}, {'tactic': 3}, {'minimum': '5'}, {'where': ['even']}, {'open': [1]},
                      {'list': {'sort': 'luck'}}, {'list': {'minimum': -1}}, {'list': {'text': 5}}):
            with self.subTest(wrong), self.assertRaises(ValueError):
                combined.request(app, wrong)


class Coverage(unittest.TestCase):
    """The 95% ranges hold the truth about 95 times in 100."""

    def covered(self, sizes, draw, truth, name, trials=2000):
        """``draw(group, luck)`` gives one match; ``luck`` is shared by the matches with one seed."""
        source, hits = random.Random(7), 0
        for _ in range(trials):
            luck = [source.random() for _ in range(max(sizes))]
            groups = [[(seed, *draw(source, group, luck[seed])) for seed in range(size)] for group, size in enumerate(sizes)]
            low, high = store.figures(groups, [])[name]
            hits += low <= truth + 1e-9 and truth - 1e-9 <= high
        return hits / trials

    def test_xg_difference(self):
        means = [1.0, .2, -.6, .5, 0., .8]

        def draw(share):
            def one(source, group, luck):
                noise = math.sqrt(share) * (luck - .5) * math.sqrt(12) + math.sqrt(1 - share) * source.gauss(0, 1)
                return 1, 0, means[group % 6] + (.6 + .1 * (group % 6)) * noise, 0.
            return one
        for sizes, share, least in (([40, 5, 12], 0, .935), ([10] * 6, 0, .935), ([10] * 6, .5, .92), ([20, 6, 3], .5, .92),
                                    ([2] * 12, 0, .935), ([1, 4, 3, 1, 5, 2], 0, .9)):
            truth = sum(size * means[group % 6] for group, size in enumerate(sizes)) / sum(sizes)
            with self.subTest(sizes=sizes, share=share):
                found = self.covered(sizes, draw(share), truth, 'net_range')
                self.assertGreater(found, least)
                # Two seeds tell little about how alike their matches are, so that range is wide.
                self.assertTrue(found < .995 or max(sizes) == 2, found)

    def test_points(self):
        for win, drawn in ((.37, .26), (.6, .2), (.93, .05), (.1, .15)):
            def draw(source, group, luck):
                value = source.random()
                return (1, 0, 0., 0.) if value < win else (0, 0, 0., 0.) if value < win + drawn else (0, 1, 0., 0.)
            for sizes in ([4], [10], [50], [20, 20]):
                with self.subTest(win=win, sizes=sizes):
                    self.assertGreater(self.covered(sizes, draw, 3 * win + drawn, 'points_range', 1000), .92)


if __name__ == '__main__':
    unittest.main()
