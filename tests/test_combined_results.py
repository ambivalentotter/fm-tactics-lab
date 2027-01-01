"""Combined results: the same tactic in the same circumstances, pooled across made-up experiments."""
import copy
import hashlib
import json
import math
import random
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from server_inputs import app, scenario
import desktop_combined_results as combined

ENGINE = {'native_dll_sha256': 'dll', 'engine_resource_fingerprint': 'resources', 'fixture_sha256': 'fixture',
          'host_sha256': 'host'}


def match(variant, seed, xg, xga=1.0, side=0, score=(1, 0)):
    teams = [{'xg': xg}, {'xg': xga}]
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

    def pooled(self, jobs, **options):
        return combined.combine([(job['id'], combined.prepare(app, job, job['runs'])) for job in jobs], **options)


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
    def test_same_tactic_in_two_experiments_is_one_row(self):
        first = self.experiment({'B': scenario('Mine')}, [match('B', 1, 1.0), match('B', 2, 2.0)])
        second = self.experiment({'B': scenario('Renamed')}, [match('B', 3, 3.0)])
        data = self.pooled([first, second])
        [row] = data['rows']
        self.assertEqual((row['matches'], row['tests'], row['circumstances']), (3, 2, 1))
        self.assertAlmostEqual(row['figures']['xg'], 2.0)
        self.assertEqual({row['name'], *row['also']}, {'Mine', 'Renamed'})

    def test_an_instruction_is_another_tactic_and_an_attribute_or_engine_other_circumstances(self):
        base = scenario()
        attribute = copy.deepcopy(base)
        value = attribute['teams'][1]['players'][0]['attributes'][20]
        attribute['teams'][1]['players'][0]['attributes'][20] = value + 1 if value < 100 else value - 1
        attribute = app.validate_scenario(attribute)
        jobs = [self.experiment({'B': base}, [match('B', 1, 1.0)]),
                self.experiment({'B': changed_instruction(base)}, [match('B', 1, 1.0)]),
                self.experiment({'B': attribute}, [match('B', 1, 1.0)]),
                self.experiment({'B': base}, [match('B', 1, 1.0)], engine={'native_dll_sha256': 'newer'})]
        data = self.pooled(jobs)
        first, other = data['rows']
        self.assertEqual((first['matches'], other['matches']), (3, 1))
        self.assertEqual(other['differs'], ['team'])
        # Three circumstances for the first tactic; the changed one played one of them.
        self.assertEqual((first['circumstances'], other['circumstances']), (3, 1))
        self.assertEqual(data['excluded'], {})

    def test_home_and_away_of_one_tactic_read_alike(self):
        sent = venues(scenario())
        schedule = {label: {'tested_side': int(label[-1] == 'A')} for label in sent}
        job = self.experiment(sent, [match(label, 1, 1.0, side=spec['tested_side']) for label, spec in schedule.items()],
                              schedule=schedule)
        data = combined.prepare(app, job, job['runs'])
        self.assertEqual(len(data['tactics']), 1)
        self.assertEqual(len({context['id'] for context in data['contexts']}), 1)
        self.assertEqual(sorted(row[2] for row in data['matches']), [0, 1])
        pooled = combined.combine([(job['id'], data)])
        # The venue is part of the circumstances: two of them, weighted alike.
        self.assertEqual(pooled['rows'][0]['circumstances'], 2)
        self.assertAlmostEqual(pooled['rows'][0]['figures']['xg'], 1.0)

    def test_same_seed_counts_once_and_conflicting_copies_not_at_all(self):
        first = self.experiment({'B': scenario()}, [match('B', 1, 1.0), match('B', 2, 2.0), match('B', 3, 3.0)])
        second = self.experiment({'B': scenario()}, [match('B', 1, 1.0), match('B', 2, 2.5)])
        data = self.pooled([first, second])
        self.assertEqual(data['excluded'], {'duplicate': 1, 'conflict': 2})
        [row] = data['rows']
        self.assertEqual(row['matches'], 2)
        self.assertAlmostEqual(row['figures']['xg'], 2.0)
        self.assertEqual(data['used'], 2)

    def test_circumstances_weigh_alike_however_many_matches_each_has(self):
        away = {'B': scenario()}
        strong = copy.deepcopy(away['B'])
        strong['teams'][1]['players'][0]['attributes'][20] = 1
        strong = app.validate_scenario(strong)
        mine, other = scenario(), changed_instruction(scenario())
        jobs = [self.experiment({'B': mine}, [match('B', seed, 2.0) for seed in range(8)]),
                self.experiment({'B': strong}, [match('B', seed, 0.0) for seed in range(100, 102)]),
                self.experiment({'B': other}, [match('B', seed, 2.0) for seed in range(2)]),
                self.experiment({'B': changed_instruction(strong)}, [match('B', seed, 0.0) for seed in range(100, 108)])]
        data = self.pooled(jobs)
        for row in data['rows']:
            # The plain averages are 1.6 and 0.4; both tactics are equally good in each circumstance.
            self.assertAlmostEqual(row['figures']['xg'], 1.0)
            self.assertEqual(row['circumstances'], 2)
        compared = self.pooled(jobs, reference=data['rows'][0]['id'])
        self.assertAlmostEqual(compared['rows'][1]['difference']['value'], 0.0)

    def test_a_row_holds_everything_and_a_difference_only_what_both_played(self):
        strong = scenario()
        strong['teams'][1]['players'][0]['attributes'][20] = 1
        strong = app.validate_scenario(strong)
        jobs = [self.experiment({'B': scenario()}, [match('B', seed, 1.0) for seed in range(6)]),
                self.experiment({'B': changed_instruction(scenario())}, [match('B', seed, 2.0) for seed in range(2)]),
                self.experiment({'B': changed_instruction(strong)}, [match('B', seed, 9.0) for seed in range(3)])]
        data = self.pooled(jobs)
        reference, other = data['rows']
        self.assertAlmostEqual(other['figures']['xg'], 5.5)
        self.assertIsNone(other['difference'])
        other = self.pooled(jobs, reference=reference['id'])['rows'][1]
        self.assertEqual((other['matches'], other['difference']['shared']), (5, 1))
        self.assertAlmostEqual(other['difference']['value'], 1.0)
        # Nothing in common: the row stays, without a difference.
        alone = self.pooled([jobs[0], jobs[2]], reference=reference['id'])['rows'][1]
        self.assertEqual((alone['matches'], alone['difference']), (3, None))
        lines = self.pooled(jobs, opened=[reference['id']])['rows'][0]['lines']
        self.assertEqual(lines['experiment'], [{'label': jobs[0]['id'], 'n': 6}])

    def test_reference_difference_against_a_direct_calculation(self):
        values = {1: (1.0, 1.5), 2: (2.0, 2.2), 3: (0.5, 1.6), 4: (1.4, 1.5)}
        mine, other = scenario(), changed_instruction(scenario())
        jobs = [self.experiment({'B': mine}, [match('B', seed, a) for seed, (a, _) in values.items()]),
                self.experiment({'B': other}, [match('B', seed, b) for seed, (_, b) in values.items()])]
        reference = combined.prepare(app, jobs[0], jobs[0]['runs'])['tactics'][0]['id']
        difference = self.pooled(jobs, reference=reference)['rows'][1]['difference']
        deltas = [b - a for a, b in values.values()]
        mean = sum(deltas) / 4
        self.assertAlmostEqual(difference['value'], mean)
        self.assertAlmostEqual(difference['variance'], sum((d - mean) ** 2 for d in deltas) / 3 / 4)
        self.assertEqual((difference['pairs'], difference['freedom']), (4, 3))
        # Different seeds: Welch.
        jobs[1] = self.experiment({'B': other}, [match('B', seed + 10, b) for seed, (_, b) in values.items()])
        difference = self.pooled(jobs, reference=reference)['rows'][1]['difference']
        p, q = (sum((v - sum(part) / 4) ** 2 for v in part) / 3 / 4 for part in zip(*values.values()))
        self.assertAlmostEqual(difference['variance'], p + q)
        self.assertAlmostEqual(difference['freedom'], (p + q) ** 2 / (p * p / 3 + q * q / 3))
        self.assertEqual(difference['pairs'], 0)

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
        data = self.pooled([good, record, missing, changed, episode, quick])
        self.assertEqual(data['excluded'], {'record': 1, 'inputs': 1, 'version': 1, 'setpiece': 1, 'noxg': 1})
        self.assertEqual((data['read'], data['used']), (6, 1))

    def test_every_match_of_the_same_tactic_counts_and_trial_changes_are_listed_on_request(self):
        base = scenario()
        lab = self.experiment({'T0000B': base, 'T0000V000': changed_instruction(base)},
                              [match('T0000B', 1, 1.0), match('T0000V000', 1, 5.0), match('T0000B', 2, 3.0)],
                              tactical_screen={'exploration_seeds': [1], 'validation_seeds': [2], 'cases': [
                                  {'entries': [{'baseline': 'T0000B', 'variant': 'T0000V000', 'side': 0}]}]})
        plain = self.experiment({'B': base}, [match('B', 3, 5.0)])
        data = self.pooled([lab, plain])
        [row] = data['rows']
        self.assertEqual((row['matches'], data['unlisted'], data['excluded']), (3, 1, {}))
        self.assertAlmostEqual(row['figures']['xg'], 3.0)
        self.assertEqual([item['matches'] for item in self.pooled([lab, plain], variants=True)['rows']], [3, 1])
        # The same changed version entered as a tactic of its own makes it a row by itself.
        entered = self.experiment({'B': changed_instruction(base)}, [match('B', 4, 1.0)])
        self.assertEqual([item['matches'] for item in self.pooled([lab, plain, entered])['rows']], [3, 2])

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
        self.assertEqual((len(data['matches']), dict(data['excluded'])), (1, {'version': 1}))
        self.assertEqual(data['matches'][0][-1], 0)
        direct = self.experiment({'B': edited}, [match('B', 3, 1.0)])
        self.assertEqual(data['tactics'][0]['id'], combined.prepare(app, direct, direct['runs'])['tactics'][0]['id'])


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
        direct = self.experiment({'B': sent}, [match('B', 2, 1.0)])
        self.assertEqual((dict(data['excluded']), data['tactics'][0]['id']),
                         ({}, combined.prepare(app, direct, direct['runs'])['tactics'][0]['id']))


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
        data = self.pooled([lab], variants=True)
        # Direct calculation: the matches whose sent bytes are those of the starting tactic.
        start = app.encode_scenario(base)
        same = [item for item in matches if app.encode_scenario(sent[item['variant']]) == start]
        self.assertEqual(len(same), 1 + 2)  # the tactic itself and the change that changes nothing
        first = self.experiment({'B': base}, [match('B', 500, 1.0)])
        rows = self.pooled([first, lab], variants=True)['rows']
        by_id = {row['id']: row for row in rows}
        identity = combined.prepare(app, first, first['runs'])['tactics'][0]['id']
        self.assertEqual(by_id[identity]['matches'], len(same) + 1)
        self.assertEqual(len(data['rows']), 5)
        self.assertEqual(data['used'], len(matches))
        # Each changed version is the tactic that importing it on its own gives.
        for number in range(1, 5):
            alone = self.experiment({'B': changes[number][1]}, [match('B', 900 + number, 1.0)])
            identity_alone = combined.prepare(app, alone, alone['runs'])['tactics'][0]['id']
            self.assertNotEqual(identity_alone, identity)
            count = self.pooled([lab, alone], variants=True)['rows']
            self.assertEqual({row['id']: row for row in count}[identity_alone]['matches'], number + 2 + 1)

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


class Saving(Case):
    def test_new_experiments_save_fingerprints_and_they_are_used(self):
        base = scenario()
        job = self.experiment({'B': base}, [match('B', 1, 1.0)])
        worked_out = combined.prepare(app, job, job['runs'])
        combined.record_safe(app, job, [('B', 'B', base)])
        saved = json.loads((job['_dir'] / combined.FINGERPRINTS).read_text(encoding='utf8'))
        self.assertEqual((saved['app_version'], list(saved['inputs'])), (app.APP_VERSION, ['B']))
        with patch.object(combined, 'fingerprint', side_effect=AssertionError('worked out again')):
            self.assertEqual(combined.prepare(app, job, job['runs']), worked_out)
        # A changed input is not believed.
        (job['_dir'] / 'B.bin').write_bytes(app.encode_scenario(changed_instruction(base)))
        self.assertEqual(dict(combined.prepare(app, job, job['runs'])['excluded']), {'inputs': 1})


class Filters(Case):
    def test_filters_narrow_rows_and_matches_and_the_index_names_experiments(self):
        base = scenario('Press')
        other = changed_instruction(scenario('Block'))
        other['teams'][1]['tactic_name'] = 'Rival'
        jobs = [self.experiment({'B': base}, [match('B', 1, 1.0)],
                                tactic_snapshots={'B': {'name': 'Press', 'opponent': {'name': 'Old'}}}),
                self.experiment({'B': other}, [match('B', 1, 2.0)])]
        prepared = [(job['id'], combined.prepare(app, job, job['runs'])) for job in jobs]
        ids = {row['name']: row['id'] for row in combined.combine(prepared)['rows']}
        for chosen in ({'id': ids['Block'], 'name': 'Block'}, {'id': '', 'name': 'Block'}):
            self.assertEqual([row['name'] for row in combined.combine(prepared, only=[chosen])['rows']], ['Block'])
        data = combined.combine(prepared, opponents=['Rival'])
        self.assertEqual(([row['name'] for row in data['rows']], data['used']), (['Block'], 1))
        with patch.object(app, 'JOBS', {job['id']: job for job in jobs}), patch.dict(combined._memory, clear=True):
            found = combined.request(app, {'index': True})['jobs']
        self.assertEqual(found[jobs[0]['id']], {'tactics': [['', 'Press']], 'opponents': ['Old']})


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
            done = list(solved.items())[:2]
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
        started, emitted = [], []

        class Fake:
            def __init__(self):
                self.stdin, self.stdout, self.sent = self, self, None

            def write(self, text):
                self.sent = json.loads(text)

            def readline(self):
                time.sleep(.02)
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
            workers.solve({}, {}, todo, emitted.extend, lambda: False)
            self.assertEqual(len(started), 4)


class Reading(Case):
    def test_cache_is_read_again_after_a_resume(self):
        job = self.experiment({'B': scenario()}, [match('B', 1, 1.0)])

        def ask():
            deadline = time.time() + 30
            while True:
                answer = combined.request(app, {'ids': [job['id']]})
                if 'preparing' not in answer or time.time() > deadline:
                    return answer
                time.sleep(.05)
        with patch.object(app, 'RUNS', self.runs), patch.object(app, 'JOBS', {job['id']: job}),\
                patch.dict(combined._memory, clear=True):
            self.assertEqual(ask()['used'], 1)
            self.assertTrue((self.runs.parent / combined.CACHE / f'{job["id"]}.json').is_file())
            combined._memory.clear()
            with patch.object(combined, 'prepare', side_effect=AssertionError('read twice')):
                self.assertEqual(ask()['used'], 1)
            # After a restart the filters still know what was read.
            combined._memory.clear()
            self.assertEqual(combined.index(app)['jobs'][job['id']]['tactics'][0][1], 'Mine')
            job['runs'] = job['runs'] + [match('B', 2, 1.0)]
            job.update(completed=2, finished=2)
            self.assertEqual(ask()['used'], 2)
            job['status'] = 'running'
            self.assertEqual(ask()['experiments'], 0)

    def test_request_needs_a_list(self):
        with self.assertRaises(ValueError):
            combined.request(app, {'ids': 'all'})


def critical(freedom):
    """abCritical of the results page."""
    table = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228]
    n, z = math.floor(freedom), 1.959964
    if n <= 10:
        return table[n - 1]
    return (z + (z ** 3 + z) / (4 * n) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96 * n ** 2)
            + (3 * z ** 7 + 19 * z ** 5 + 17 * z ** 3 - 15 * z) / (384 * n ** 3))


class Coverage(unittest.TestCase):
    """The 95% range holds the truth about 95 times in 100."""

    def check(self, sizes, seeds_shared, shared_noise=0.0, trials=2500):
        source = random.Random(7)
        means = [1.0, .2, -.6, .5, 0.0, .8, -.2, .3, .1, -.4, .6, .9]
        spreads = [.6, .8, 1.0, .7, .9, .6, .8, 1.0, .7, .9, .6, .8]
        hits = 0
        for _ in range(trials):
            common = {}

            def draw(cell, tactic, number):
                block = f'{cell} {number if seeds_shared else (tactic, number)}'
                luck = common.setdefault(block, source.gauss(0, 1))
                value = means[cell] + .3 * tactic + spreads[cell] * (
                    math.sqrt(shared_noise) * luck + math.sqrt(1 - shared_noise) * source.gauss(0, 1))
                return block, value
            groups, value = [], 0.
            for cell, (first, second) in enumerate(sizes):
                for tactic, count in ((0, first), (1, second)):
                    weight = (1 if tactic else -1) / len(sizes)
                    values = [draw(cell, tactic, number) for number in range(count)]
                    groups.append((weight, values))
                    value += weight * sum(v for _, v in values) / count
            variance, freedom = combined.spread(groups)
            hits += abs(value - .3) <= critical(freedom) * math.sqrt(variance)
        return hits / trials

    def test_coverage(self):
        for name, sizes, shared, noise in (
                ('unpaired, unequal', [(40, 5), (3, 30), (12, 12)], False, 0),
                ('paired', [(10, 10)] * 3, True, .5),
                ('partly paired', [(20, 6), (6, 20), (9, 9)], True, .5),
                ('many circumstances, two matches', [(2, 2)] * 12, False, 0),
                ('some single matches', [(1, 4), (4, 1), (3, 3), (1, 1), (5, 2), (2, 2)] * 2, False, 0)):
            covered = self.check(sizes, shared, noise)
            with self.subTest(name, covered=covered):
                self.assertGreater(covered, .925 if 'single' not in name else .90)
                self.assertLess(covered, .985)


if __name__ == '__main__':
    unittest.main()
