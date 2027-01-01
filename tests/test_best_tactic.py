import copy
import json
import random
import unittest
import unittest.mock

import source_path
import desktop_best_rating as rating
import desktop_best_search
import desktop_points
import desktop_best_tactic as best


def make(budget=1000, contexts=4, sizes=(2, 3, 1, 4), forbidden=(), key='k', stop=False):
    """Settings with their plan. Without ``stop`` the proof plays every match, as in plans made before it could end early."""
    options = [{'factor': f} for f, n in enumerate(sizes) for _ in range(n)]
    s = dict(options=options, forbidden=[list(p) for p in forbidden], budget=budget, design_key=key, seed_start=77,
             seed_step=2654435769, contexts=[{'side': c % 2} for c in range(contexts)])
    best.make_plan(s)
    if not stop:
        del s['plan']['stop']
    return json.loads(json.dumps(s))


def play(s, needs, effects):
    """A simulated engine: the same label and seed always give the same match."""
    runs = []
    for label, seed in needs:
        options, context = best.parse_label(s, label)
        rng = random.Random(f'{options}/{context}/{seed}')
        gap = -.8 + .3 * context + sum(effects[o] for o in options) + rng.gauss(0, 1.285)
        teams = [{'xg': 2.}, {'xg': 2.}]
        teams[s['contexts'][context]['side']]['xg'] += gap
        runs.append(dict(variant=label, seed=seed, verified=True, statistics={'teams': teams}))
    return runs


def finish(s, effects, runs=(), valid=None):
    runs, tables = list(runs), []
    while True:
        table = best.evaluate(s, *best.split_runs(s, runs), valid)
        tables.append(table)
        if not table['needs']:
            return runs, tables
        runs += play(s, table['needs'], effects)


def best_index(s, run):
    """Place of a search match in the plan."""
    return (run['seed'] - s['seed_start']) * pow(s['seed_step'], -1, best.SEEDS) % best.SEEDS


EFFECTS = [.4, -.3, -.2, .5, .0, -.4, .1, .0, .45, -.1]


class Plan(unittest.TestCase):
    def test_budget_is_spent_exactly_and_blocks_are_equal(self):
        for budget in best.BUDGETS:
            for contexts in (1, 5, 12):
                p = make(budget, contexts)['plan']
                self.assertEqual(sum(p['rounds']), p['search'])
                self.assertEqual(p['search'] + p['proof'], budget)
                self.assertEqual(p['proof'], 2 * contexts * p['per_block'])
                self.assertEqual(p['per_block'] % best.LOOKS, 0)
                self.assertEqual(p['looks'][-1], p['proof'])

    def test_too_small_a_budget_is_refused(self):
        with self.assertRaises(ValueError):
            make(best.BUDGET_MINIMUM - 100)
        s = make(40000, 100)
        least = best.minimum_budget(s)
        self.assertGreater(least, best.BUDGET_MINIMUM)
        s['budget'] = least
        best.make_plan(s)
        s['budget'] = least - 100
        self.assertRaises(ValueError, best.make_plan, s)


class Flow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = make()
        cls.runs, cls.tables = finish(cls.s, EFFECTS)

    def test_finds_and_proves_a_better_tactic(self):
        r = best.report(self.s, self.tables[-1])
        self.assertEqual(r['verdict'], 'better')
        self.assertLessEqual({0, 3, 8}, set(r['options']))
        truth = sum(EFFECTS[o] for o in r['options'])
        self.assertTrue(r['low'] < truth < r['high'])
        self.assertEqual(best.parse_label(self.s, r['label']), (tuple(r['options']), 0))

    def test_spends_the_budget_and_never_repeats_a_match(self):
        self.assertEqual(len(self.runs), self.s['budget'])
        self.assertEqual(len({(r['variant'], r['seed']) for r in self.runs}), len(self.runs))
        self.assertEqual(self.tables[-1]['matches'], self.s['budget'])

    def test_stages_and_live_fields(self):
        self.assertIsNone(self.tables[0]['best'])
        rounds = len(self.s['plan']['rounds'])
        self.assertEqual([t['stage'] for t in self.tables], ['search'] * rounds + ['proof'] * 4 + ['done'])
        self.assertEqual([t['proof']['look'] for t in self.tables[rounds:]], [0, 1, 2, 3, 4])
        json.dumps(self.tables)

    def test_any_interruption_resumes_to_the_same_matches(self):
        everything = {(r['variant'], r['seed']) for r in self.runs}
        for keep in (1, 308, 316, 450, 620, 700, 999):
            part = self.runs[:keep]
            random.Random(keep).shuffle(part)
            best._KEPT.clear()
            runs, tables = finish(self.s, EFFECTS, part)
            self.assertEqual({(r['variant'], r['seed']) for r in runs}, everything)
            self.assertEqual(tables[-1], self.tables[-1])

    def test_incomplete_step_decides_nothing(self):
        table = best.evaluate(self.s, *best.split_runs(self.s, self.runs[:-1]))
        self.assertEqual(table['needs'], [(self.runs[-1]['variant'], self.runs[-1]['seed'])])
        self.assertEqual(table['proof']['look'], 3)

    def test_unverified_matches_are_not_used(self):
        self.assertEqual(best.split_runs(self.s, [dict(r, verified=False) for r in self.runs]), ({}, {}))

    def test_proof_seeds_are_fresh_and_shared_by_both_tactics(self):
        seeds = {'S': set(), (): set(), 'new': set()}
        for r in self.runs:
            options, context = best.parse_label(self.s, r['variant'])
            seeds['S' if r['variant'][0] == 'S' else 'new' if options else ()].add((r['seed']))
        self.assertFalse(seeds['S'] & seeds['new'])
        self.assertEqual(seeds[()], seeds['new'])

    def changed(self, place, edit):
        runs = copy.deepcopy(self.runs)
        edit(runs[place])
        return runs

    def test_proof_stays_with_its_tactic(self):
        search, proof = best.split_runs(self.s, self.runs)
        found, last = self.tables[-1]['best']['options'], self.s['plan']['rounds'][-1]
        # The last search round, altered after the proof, now speaks against one of the found changes.
        first = self.s['plan']['search'] - last
        altered = {i: (o, c, v - 9 * (found[0] in o) if i >= first else v) for i, (o, c, v) in search.items()}
        self.assertNotEqual(best.evaluate(self.s, altered, {})['best']['options'], found)
        with self.assertRaises(ValueError):
            best.evaluate(self.s, altered, proof)
        with self.assertRaises(ValueError):  # a search match vanished after the proof began
            best.evaluate(self.s, *best.split_runs(self.s, self.runs[1:]))

    def test_bad_records_are_refused(self):
        def xg(value):
            return lambda run: run['statistics']['teams'][0].update(xg=value)
        for place in (5, -1):
            for value in (float('nan'), float('inf'), None, 'x'):
                with self.assertRaises(ValueError):
                    best.split_runs(self.s, self.changed(place, xg(value)))
            with self.assertRaises(ValueError):
                best.split_runs(self.s, self.changed(place, lambda run: run['statistics']['teams'][0].pop('xg')))
            with self.assertRaises(ValueError):
                best.split_runs(self.s, self.changed(place, lambda run: run.update(seed=run['seed'] + 1)))
            twice = self.changed(place, xg(9.))[place]
            with self.assertRaises(ValueError):
                best.split_runs(self.s, self.runs + [twice])
            self.assertEqual(best.split_runs(self.s, self.runs + [self.runs[place]]), best.split_runs(self.s, self.runs))
        label = next(r['variant'] for r in self.runs if r['variant'][1:3] == self.runs[5]['variant'][1:3]
                     and r['variant'] != self.runs[5]['variant'] and r['variant'][0] == 'S')
        with self.assertRaises(ValueError):
            best.evaluate(self.s, *best.split_runs(self.s, self.changed(5, lambda run: run.update(variant=label))))

    def test_results_can_be_changed_by_the_caller(self):
        data = best.split_runs(self.s, self.runs)
        table = best.evaluate(self.s, *data)
        table['best']['options'].clear()
        table['history'][0]['options'].clear()
        best.report(self.s, self.tables[-1])['matches'].clear()
        self.assertEqual(best.evaluate(self.s, *data), self.tables[-1])

    def test_finish_with_the_last_completed_look(self):
        table = best.evaluate(self.s, *best.split_runs(self.s, self.runs[:-1]))
        self.assertRaises(ValueError, best.report, self.s, table)
        r = best.report(self.s, table, stopped=True)
        self.assertEqual((r['look'], r['gain'], r['low']), (3, table['proof']['gain'], table['proof']['low']))
        for early in self.tables[:len(self.s['plan']['rounds']) + 1]:
            self.assertRaises(ValueError, best.report, self.s, early, stopped=True)

    def test_kept_results_are_small(self):
        self.assertLess(max(len(repr(value)) for value in best._KEPT.values()), 100_000)
        self.assertFalse(any(isinstance(value, desktop_best_search.learn) for kept in best._KEPT.values()
                             for value in (kept.values() if isinstance(kept, dict) else [kept])))

    def test_depth(self):
        s = make()
        d = best.depth(s)
        self.assertEqual((d['options'], d['search'] + d['proof'], d['blocks']),
                         (len(s['options']), s['budget'], len(s['contexts'])))
        self.assertAlmostEqual(d['smallest'], best.BOUND * best.SD * (4 / d['proof']) ** .5)

    def test_own_tactic_is_part_of_the_design(self):
        s, other = make(), make()
        s['own'], other['own'] = dict(mentality=3), dict(mentality=4)
        self.assertNotEqual(best.design_digest(s), best.design_digest(other))

    def test_the_search_saves_what_it_found_and_no_gain(self):
        for s, effects, found in ((make(), EFFECTS, {'options', 'changes'}), (rated(), [.9, .2, .1, .0], {'options'})):
            with self.subTest(settings=s['plan']['rounds']):
                _, tables = finish(s, effects)
                steps = [row for table in tables for row in table['history']]
                self.assertTrue(steps)
                self.assertEqual({frozenset(table['best']) for table in tables if table['best']}, {frozenset(found)})
                self.assertEqual({frozenset(row) for row in steps}, {frozenset({'round', 'matches', *found})})

    def test_labels_stay_short(self):
        # about the whole game: 22 cells, 110 player instructions, 25 team instructions
        sizes = (90,) * 22 + (2,) * 110 + (3,) * 25
        s = dict(options=[{'factor': f} for f, size in enumerate(sizes) for _ in range(size)])
        rng = random.Random(1)
        starts = [sum(sizes[:f]) for f in range(len(sizes))]
        for chance in (0, .1, .5, 1, 1):
            chosen = tuple(start + rng.randrange(size) for start, size in zip(starts, sizes) if rng.random() < chance)
            label = best._label(s, 'T', chosen, 11)
            self.assertLessEqual(len(label), 84)
            self.assertEqual(best.parse_label(s, label), (chosen, 11))
        last = tuple(start + size - 1 for start, size in zip(starts, sizes))
        self.assertEqual(best.parse_label(s, best._label(s, 'S', last, 0)), (last, 0))
        self.assertRaises(ValueError, best.parse_label, s, 'S0-' + 'v' * 90)

    def test_no_change_worth_trying_needs_no_proof(self):
        s, runs = make(), []
        finished = best._finished_round
        nothing = {'options': []}
        best._KEPT.clear()
        with unittest.mock.patch.object(best, '_finished_round', lambda *a: dict(finished(*a), best=nothing)):
            runs, tables = finish(s, EFFECTS)
        best._KEPT.clear()
        self.assertEqual((tables[-1]['stage'], len(runs)), ('done', s['plan']['search']))
        self.assertEqual(best.report(s, tables[-1])['verdict'], 'none')

    def test_saved_effects_are_part_of_the_design(self):
        s = make()
        before = best.design_digest(s)
        s['start'] = {'role|0|Winger': [.1, .05]}
        self.assertNotEqual(best.design_digest(s), before)

    def test_the_measure_the_search_learns_from(self):
        for s in (self.s, {**self.s, 'measure': 'xg'}, {**self.s, 'measure': 'points'}):
            label, seed = best.evaluate(s, {}, {})['needs'][0]
            side = s['contexts'][best.parse_label(s, label)[1]]['side']
            teams = [dict(xg=.9, shots=8, shots_on_target=3), dict(xg=.9, shots=8, shots_on_target=3)]
            teams[side] = dict(xg=2.1, shots=15, shots_on_target=7)
            score = [1, 1]
            score[side] = 2
            run = dict(variant=label, seed=seed, verified=True, statistics={'teams': teams}, result={'score': score})
            value = best.split_runs(s, [run])[0][0][2]
            if s.get('measure') == 'points':
                self.assertEqual(value, desktop_points.measures(2, 1, 2.1, .9, 15, 8, 7, 3)[2])
                weaker = {**s, 'contexts': [{**context, 'matchup': 'underdog'} for context in s['contexts']]}
                self.assertEqual(best.split_runs(weaker, [run])[0][0][2], .75 * value)
                for broken in ({'score': [2]}, {'score': [None, 1]}, {}):
                    self.assertIsNone(best.split_runs(s, [{**run, 'result': broken}])[0][0][2])
                del teams[side]['shots']
                self.assertIsNone(best.split_runs(s, [run])[0][0][2])
            else:
                self.assertAlmostEqual(value, 1.2)
        self.assertEqual(len({best.design_digest(s) for s in (self.s, {**self.s, 'measure': 'points'})}), 2)

    def lacking(self, runs, gone):
        """The search matches as they look with goals and shots, those in ``gone`` (numbers in playing order) without some of them."""
        found = []
        for number, run in enumerate(runs):
            teams = [dict(xg=max(0., team['xg']), shots=12, shots_on_target=4) for team in run['statistics']['teams']]
            run = {**run, 'statistics': {'teams': teams}, 'result': {'score': [1, 1]}}
            if number in gone:
                which = number % 3
                if which == 2:
                    run['result'] = {'score': [None, 1]}
                else:
                    teams[number % 2].pop(('shots', 'shots_on_target')[which])
            found.append(run)
        return found

    def test_a_match_without_goals_or_shots_is_left_out_of_a_search_by_points(self):
        s, runs, gone = make(key='gone'), [], {3, 4, 5, 200, 450, 610}
        s['measure'] = 'points'
        while True:
            table = best.evaluate(s, *best.split_runs(s, runs))
            if table['stage'] != 'search':
                break
            begun = len(runs)
            self.assertEqual(table['unusable'], len([number for number in gone if number < begun]))
            runs += self.lacking(play(s, table['needs'], EFFECTS), {number - begun for number in gone if number >= begun})
            # Played is played: none of them is asked for again.
            self.assertFalse({(run['variant'], run['seed']) for run in runs}
                             & set(best.evaluate(s, *best.split_runs(s, runs))['needs']))
        search, _ = best.split_runs(s, runs)
        self.assertEqual((table['unusable'], table['matches'], len(runs)), (6, s['plan']['search'], s['plan']['search']))
        self.assertEqual({number for number, (_, _, value) in search.items() if value is None}, {best_index(s, runs[i]) for i in gone})
        # What is learned is what the other matches say.
        rules, matches, size = best._rules(s, None), [search[i] for i in range(len(search))], s['plan']['rounds']
        whole = desktop_best_search.learn(s, matches, size, rules)
        part = desktop_best_search.learn(s, [match for match in matches if match[2] is not None], size, rules)
        self.assertEqual((whole.effects, whole.noise, whole.best), (part.effects, part.noise, part.best))

    def test_a_search_by_points_ends_when_most_matches_are_unusable(self):
        s = make(key='few')
        s['measure'], size = 'points', s['plan']['rounds'][0]
        first = play(s, best.evaluate(s, {}, {})['needs'], EFFECTS)
        half = self.lacking(first, set(range(size // 2)))
        self.assertEqual(best.evaluate(s, *best.split_runs(s, half))['round'], 2)
        most = self.lacking(first, set(range(size // 2 + 1)))
        with self.assertRaisesRegex(ValueError, f'{size - size // 2 - 1} .*{size} '):
            best.evaluate(s, *best.split_runs(s, most))
        # Known before the round is complete: the rest of it could not change that.
        with self.assertRaisesRegex(ValueError, '场'):
            best.evaluate(s, *best.split_runs(s, most[:-1]))

    def test_a_match_without_xg_still_ends_a_search_by_points(self):
        s = make(key='noxg')
        s['measure'] = 'points'
        run = self.lacking(play(s, best.evaluate(s, {}, {})['needs'][:1], EFFECTS), ())[0]
        run['statistics']['teams'][0]['xg'] = None
        self.assertRaises(ValueError, best.split_runs, s, [run])

    def test_a_rating_by_points_leaves_unusable_matches_out(self):
        s = rated()
        s['measure'] = 'points'
        runs = self.lacking(play(s, best.evaluate(s, {}, {})['needs'], [.9, .2, .1, .0]), {7, 30})
        table = best.evaluate(s, *best.split_runs(s, runs))
        self.assertEqual((table['round'], table['unusable']), (2, 2))

    def test_design_digest(self):
        self.assertEqual(best.design_digest(self.s), best.design_digest(json.loads(json.dumps(self.s, sort_keys=True))))
        self.assertNotEqual(best.design_digest(self.s), best.design_digest(make(key='other')))
        # Settings read back from disk may list these in another order.
        own, start = {'team': {'2': 1, '1': 0}, 'mentality': 4}, {'role|1|B': [.1, .05], 'role|0|A': [.2, .05]}
        turned = dict(own=dict(reversed(own.items()), team={'1': 0, '2': 1}), start=dict(reversed(start.items())))
        self.assertEqual(best.design_digest({**self.s, 'own': own, 'start': start}), best.design_digest({**self.s, **turned}))


class Rules(unittest.TestCase):
    def test_forbidden_pairs_and_one_option_per_setting(self):
        s = make(forbidden=((0, 3), (3, 8)))
        runs, _ = finish(s, EFFECTS)
        groups = desktop_best_search.factor_groups(s['options'])
        for run in runs:
            row = set(best.parse_label(s, run['variant'])[0])
            self.assertFalse({0, 3} <= row or {3, 8} <= row)
            self.assertTrue(all(len(row & set(g)) <= 1 for g in groups))

    def test_app_rules_are_always_kept(self):
        # Option 5 needs option 0 (an instruction that needs a new role); at most three changes in all.
        def valid(options):
            return (5 not in options or 0 in options) and len(options) <= 3
        s = make()
        effects = [.3, -.3, -.2, -.2, .0, .5, .1, .0, .2, -.1]
        runs, tables = finish(s, effects, valid=valid)
        self.assertTrue(all(valid(best.parse_label(s, r['variant'])[0]) for r in runs))
        self.assertLessEqual({0, 5}, set(best.report(s, tables[-1])['options']))
        self.assertEqual(best.design_digest(s, valid), best.design_digest(s, valid))
        with self.assertRaises(ValueError):
            best.make_plan(s, lambda options: False)

    def test_live_updates_do_not_repeat_slow_work(self):
        s = make(key='live')
        runs = play(s, best.evaluate(s, {}, {})['needs'], EFFECTS)
        data = best.split_runs(s, runs)
        first = best.evaluate(s, *data)
        learn, desktop_best_search.learn = desktop_best_search.learn, None
        try:
            self.assertEqual(best.evaluate(s, *data), first)
        finally:
            desktop_best_search.learn = learn

    def test_experiments_with_equal_settings_keep_their_own_rules(self):
        s = make(key='same')
        for banned in (0, 3, 8):
            def valid(options, banned=banned):
                return banned not in options
            for label, _ in best.evaluate(s, {}, {}, valid)['needs']:
                self.assertNotIn(banned, best.parse_label(s, label)[0])

    def test_too_many_options_are_refused(self):
        with self.assertRaises(ValueError):
            make(sizes=(5,) * (best.MAX_OPTIONS // 5 + 1))

    def test_verdicts(self):
        s = make()
        for shift, verdict in ((-1., 'worse'), (0., 'unclear'), (1., 'better')):
            proof = {(t, k, i): (shift if t else 0) + (i % 4 - 1.5) for t in ((), (0,))
                     for k in range(4) for i in range(s['plan']['per_block'])}
            self.assertEqual(best.proof_look(s, (0,), proof, 4)['verdict'], verdict)

    def test_nothing_to_try(self):
        s = make(sizes=(1,))
        _, tables = finish(s, [-3.])
        self.assertEqual((tables[-1]['stage'], best.report(s, tables[-1])['verdict']), ('done', 'none'))

    def test_one_block(self):
        self.assertEqual(finish(make(contexts=1), EFFECTS)[1][-1]['stage'], 'done')


NOTHING = {'options': [], 'gain': 0., 'low': 0., 'high': 0.}  # as versions up to 17 saved it


class Additions(unittest.TestCase):
    """Proving again after an unclear proof, and searching further after nothing was found."""

    def setUp(self):
        best._KEPT.clear()
        self.addCleanup(best._KEPT.clear)

    def unclear(self, gain=.1, key='u'):
        """A finished experiment whose proof measured exactly this gain."""
        s = make(key=key)
        runs, tables = finish(s, EFFECTS)
        while tables[-1]['proof']['verdict'] != 'unclear':
            shift = gain - tables[-1]['proof']['gain']
            runs = [copy.deepcopy(r) for r in runs]
            for r in runs:
                options, context = best.parse_label(s, r['variant'])
                if r['variant'][0] == 'T' and options:
                    r['statistics']['teams'][s['contexts'][context]['side']]['xg'] += shift
            tables = finish(s, EFFECTS, runs)[1]
        return s, runs, tables[-1]

    def test_second_proof_is_offered_only_when_unclear_and_in_favour(self):
        s, runs, table = self.unclear(.1)
        offered = best.report(s, table)['offer']
        self.assertEqual((offered['kind'], offered['search'], offered['matches']), ('proof', 0, offered['proof']))
        self.assertIsNone(best.offer(s, self.unclear(-.1)[2]))
        s = make()
        table = finish(s, EFFECTS)[1][-1]
        self.assertEqual(table['proof']['verdict'], 'better')
        self.assertIsNone(best.offer(s, table))
        self.assertRaises(ValueError, best.add, s, table, 'proof')
        self.assertNotIn('more', s)

    def test_second_proof_stands_alone(self):
        s, runs, table = self.unclear()
        digest, first = best.design_digest(s), best.report(s, table)
        self.assertRaises(ValueError, best.add, s, table, 'search')
        offered = best.add(s, table, 'proof')
        s = json.loads(json.dumps(s))
        self.assertEqual(best.design_digest(s), digest)
        waiting = best.evaluate(s, *best.split_runs(s, runs))
        self.assertEqual((waiting['stage'], waiting['matches'], waiting['total']), ('again', 1000, 1000 + offered['proof']))
        # Until its first look there is nothing new to judge.
        self.assertEqual({**best.report(s, waiting, stopped=True), 'offer': None}, {**first, 'offer': None})
        everything, tables = finish(s, EFFECTS, runs)
        fresh = everything[len(runs):]
        self.assertEqual(len(fresh), offered['proof'])
        self.assertFalse({r['seed'] for r in fresh} & {r['seed'] for r in runs})
        self.assertEqual([t['again']['look'] for t in tables], [0, 1, 2, 3, 4])
        result = best.report(s, tables[-1])
        self.assertEqual({key: result['first'][key] for key in ('gain', 'low', 'verdict')}, {key: first[key] for key in ('gain', 'low', 'verdict')})
        self.assertEqual(sum(result['matches'].values()), offered['proof'])
        self.assertIsNone(result['offer'])
        # The figures come from the fresh matches only.
        mean = {}
        for r in fresh:
            options, context = best.parse_label(s, r['variant'])
            mean.setdefault((bool(options), context), []).append(best._value(r, s['contexts'][context]['side']))
        blocks = range(len(s['contexts']))
        average = [sum(sum(mean[new, c]) / len(mean[new, c]) for c in blocks) / len(blocks) for new in (False, True)]
        self.assertAlmostEqual(result['gain'], average[1] - average[0])
        # Interrupted anywhere, it goes on to the same matches and result.
        for keep in (1001, 1000 + offered['proof'] // 3, len(everything) - 1):
            again, ends = finish(s, EFFECTS, everything[:keep])
            self.assertEqual({(r['variant'], r['seed']) for r in again}, {(r['variant'], r['seed']) for r in everything})
            self.assertEqual(ends[-1], tables[-1])
        # Changed records of the first proof are noticed.
        cut = [r for r in everything if r is not runs[-1]]
        self.assertRaises(ValueError, best.evaluate, s, *best.split_runs(s, cut))
        # Without the addition its matches belong to nothing.
        self.assertRaises(ValueError, best.split_runs, {**s, 'more': []}, everything)

    def test_second_proof_can_be_stopped_after_a_look(self):
        s, runs, table = self.unclear()
        size = best.add(s, table, 'proof')['proof']
        everything, tables = finish(s, EFFECTS, runs)
        part = best.evaluate(s, *best.split_runs(s, everything[:1000 + size // 2]))
        self.assertRaises(ValueError, best.report, s, part)
        result = best.report(s, part, stopped=True)
        self.assertEqual((result['look'], result['gain'], result['offer']), (2, tables[2]['again']['gain'], None))
        self.assertIsNotNone(result['first'])

    def test_second_proof_has_its_size_and_never_less_than_the_first(self):
        for budget in (5000, 10000, 20000):
            for contexts in (1, 2, 5, 12, 20, 24):
                s = make(budget, contexts)
                block, step = best._again_block(s), 2 * contexts * best.LOOKS
                self.assertEqual(block % best.LOOKS, 0)
                size = 2 * contexts * block
                self.assertTrue(size == s['plan']['proof'] >= 2400 or 2400 <= size < 2400 + step)

    def test_both_proofs_use_the_same_bound(self):
        self.assertEqual(best.BOUND, 2.024)
        s, runs, table = self.unclear()
        offered = best.add(s, table, 'proof')
        self.assertAlmostEqual(offered['smallest'], 2.024 * best.SD * 2 / offered['proof'] ** .5)
        final = finish(s, EFFECTS, runs)[1][-1]
        for proof, bound, begin, size in ((final['proof'], 2.024, 0, s['plan']['per_block']),
                                          (final['again'], 2.024, s['plan']['per_block'], best._again_block(s))):
            everything = best.split_runs(s, finish(s, EFFECTS, runs)[0])[1]
            groups = [[value for (o, c, n), value in everything.items() if o == options and c == context and begin <= n < begin + size]
                      for options in ((), tuple(final['best']['options'])) for context in range(len(s['contexts']))]
            self.assertEqual({len(group) for group in groups}, {size})
            freedom = len(groups) * (size - 1)
            squares = sum(sum((v - sum(g) / size) ** 2 for v in g) for g in groups)
            error = (squares / freedom * 2 / (size * len(s['contexts']))) ** .5
            self.assertAlmostEqual(proof['high'] - proof['gain'], best._t_bound(bound, freedom) * error)
        self.assertEqual(final['proof'], table['proof'])

    def further(self, last, key='n'):
        """Nothing found in the planned search; ``last`` is what the further search ends with (None: the real search decides)."""
        s, learn = make(key=key), best._finished_round
        planned = len(s['plan']['rounds'])

        def finished(settings, matches, sizes, number, valid):
            state = learn(settings, matches, sizes, number, valid)
            return state if number > planned and last is None else dict(state, best=last if number > planned else NOTHING)
        patch = unittest.mock.patch.object(best, '_finished_round', finished)
        patch.start()
        self.addCleanup(patch.stop)
        return s, *finish(s, EFFECTS)

    def test_search_further_then_prove(self):
        s, runs, tables = self.further(None)
        plan, digest = s['plan'], best.design_digest(s)
        offered = best.report(s, tables[-1])['offer']
        self.assertEqual((offered['kind'], offered['search'], offered['proof']), ('search', plan['proof'], plan['proof']))
        best.add(s, tables[-1], 'search')
        self.assertEqual(best.design_digest(s), digest)
        everything, tables = finish(s, EFFECTS, runs)
        self.assertEqual(len(everything), plan['total'] + plan['proof'])
        self.assertEqual(len({(r['variant'], r['seed']) for r in everything}), len(everything))
        stages = [t['stage'] for t in tables]
        self.assertEqual(stages[0], 'search')
        self.assertEqual(stages[-5:], ['proof'] * 4 + ['done'])
        self.assertEqual((tables[-1]['total'], tables[-1]['matches']), (len(everything),) * 2)
        self.assertEqual(tables[-1]['history'][-1]['matches'], plan['search'] + plan['proof'])
        self.assertEqual(best.report(s, tables[-1])['verdict'], 'better')
        proof = {r['seed'] for r in everything if r['variant'][0] == 'T'}
        self.assertFalse(proof & {r['seed'] for r in everything if r['variant'][0] == 'S'})
        for keep in (len(runs) + 5, len(runs) + plan['proof'] + 9):
            again, ends = finish(s, EFFECTS, everything[:keep])
            self.assertEqual({(r['variant'], r['seed']) for r in again}, {(r['variant'], r['seed']) for r in everything})
            self.assertEqual(ends[-1], tables[-1])

    def test_search_further_can_find_nothing_again(self):
        s, runs, tables = self.further(NOTHING)
        best.add(s, tables[-1], 'search')
        everything, tables = finish(s, EFFECTS, runs)
        self.assertEqual((len(everything), tables[-1]['stage']), (s['plan']['search'] + s['plan']['proof'], 'done'))
        result = best.report(s, tables[-1])
        self.assertEqual((result['verdict'], result['offer']), ('none', None))
        self.assertRaises(ValueError, best.add, s, tables[-1], 'search')

    def test_both_additions(self):
        s, runs, tables = self.further({**NOTHING, 'options': [6], 'gain': .1})  # a true gain of .1: rarely proven at this size
        best.add(s, tables[-1], 'search')
        runs, tables = finish(s, EFFECTS, runs)
        shift = .1 - tables[-1]['proof']['gain']
        for r in runs:
            options, context = best.parse_label(s, r['variant'])
            if r['variant'][0] == 'T' and options:
                r['statistics']['teams'][s['contexts'][context]['side']]['xg'] += shift
        table = best.evaluate(s, *best.split_runs(s, runs))
        size = best.add(s, table, 'proof')['proof']
        self.assertEqual(s['more'], ['search', 'proof'])
        everything, tables = finish(s, EFFECTS, runs)
        self.assertEqual(len(everything), s['plan']['total'] + s['plan']['proof'] + size)
        self.assertEqual(len({(r['variant'], r['seed']) for r in everything}), len(everything))
        self.assertIsNone(best.offer(s, tables[-1]))

    def test_a_false_addition_is_refused(self):
        s = make()
        runs, tables = finish(s, EFFECTS)
        for more in (['proof'], ['search'], ['proof', 'proof'], ['other']):
            changed = {**s, 'more': more}
            with self.assertRaises(ValueError, msg=more):
                best.evaluate(changed, *best.split_runs(changed, runs))


def rated(tactics=5, contexts=4, size=48, key='r', stop=False):
    s = dict(options=[{'factor': 0, 'kind': 'tactic'} for _ in range(tactics - 1)], forbidden=[], design_key=key, rating=size,
             seed_start=77, seed_step=2654435769, contexts=[{'side': c % 2} for c in range(contexts)])
    best.make_plan(s)
    if not stop:
        del s['plan']['stop']
    return json.loads(json.dumps(s))


class Rating(unittest.TestCase):
    """Starting from the best of several tactics."""
    STRENGTH = [.6, 1.4, 1.1, -.5]  # over the user's own

    def test_rates_picks_and_proves(self):
        s = rated()
        runs, tables = finish(s, self.STRENGTH)
        self.assertEqual((len(runs), s['budget']), (s['plan']['total'],) * 2)
        result = best.report(s, tables[-1])
        self.assertEqual((result['options'], result['verdict'], result['offer'], result['small']), ([1], 'better', None, False))
        rating = result['rating']
        self.assertEqual({row['option'] for row in rating['rows']}, {None, 0, 1, 2, 3})
        self.assertEqual(rating['rows'][0]['option'], 1)
        self.assertEqual(sum(row['matches'] for row in rating['rows']), s['plan']['search'])
        self.assertGreaterEqual(rating['short'], 0)
        json.dumps(tables)
        for keep in (100, 700, len(runs) - 3):
            best._KEPT.clear()
            again, ends = finish(s, self.STRENGTH, runs[:keep])
            self.assertEqual({(r['variant'], r['seed']) for r in again}, {(r['variant'], r['seed']) for r in runs})
            self.assertEqual(ends[-1], tables[-1])

    def test_clearly_worse_tactics_drop_out_and_never_come_back(self):
        s = rated()
        runs, tables = finish(s, self.STRENGTH)
        first = s['plan']['rounds'][0]
        dropped = [row['option'] for row in tables[1]['rating']['rows'] if row['out'] == 1]
        self.assertIn(3, dropped)
        for r in runs[first:s['plan']['search']]:
            self.assertNotIn(best.parse_label(s, r['variant'])[0], [(option,) for option in dropped if option is not None])
        self.assertTrue(all(row['out'] is None or row['matches'] < first for row in tables[-1]['rating']['rows']))

    def test_the_users_own_tactic_can_be_the_pick(self):
        s = rated()
        runs, tables = finish(s, [-1.5, -1.2, -2., -1.8])
        result = best.report(s, tables[-1])
        self.assertEqual((result['verdict'], result['options'], result['offer']), ('none', [], None))
        self.assertEqual(len(runs), s['plan']['search'])

    def test_sizes(self):
        for tactics, contexts, size, total in ((10, 12, 48, 1440), (2, 12, 48, 384), (12, 12, 48, 1632), (20, 12, 24, 1200)):
            s = rated(tactics, contexts, size)
            self.assertEqual((s['plan']['search'], s['plan']['proof']), (total, 960))
        for contexts in range(1, 41):
            plan = rated(3, contexts)['plan']
            self.assertEqual(plan['per_block'] % best.LOOKS, 0)
            self.assertTrue(all(size % (3 * contexts) == 0 for size in plan['rounds'][:2]))
        for wrong in (dict(tactics=1), dict(tactics=21), dict(size=50)):
            self.assertRaises(ValueError, rated, **wrong)

    def test_a_tactic_the_app_refuses_is_refused_before_the_start(self):
        s = rated()
        self.assertRaises(ValueError, best.make_plan, s, lambda options: options != (2,))

    def test_an_unclear_proof_can_be_repeated(self):
        s = rated(3)
        runs, tables = finish(s, [.08, .0])
        table = tables[-1]
        if table['best']['options']:
            shift = .08 - table['proof']['gain']
            for r in runs:
                options, context = best.parse_label(s, r['variant'])
                if r['variant'][0] == 'T' and options:
                    r['statistics']['teams'][s['contexts'][context]['side']]['xg'] += shift
            table = best.evaluate(s, *best.split_runs(s, runs))
        self.assertEqual(best.offer(s, table)['kind'], 'proof')
        best.add(s, table, 'proof')
        self.assertEqual(finish(s, [.08, .0], runs)[1][-1]['stage'], 'done')

    def test_the_statement_about_the_pick_holds(self):
        rng, true = random.Random(3), 0
        for case in range(100):
            strength = [0.] + [rng.gauss(0, .15) for _ in range(5)]
            s = dict(options=[{'factor': 0}] * 5, contexts=[None] * 4, rating=24)
            sizes, matches = rating.rounds(s), []
            rows = rating.first_rows(s, sizes[0], None)
            for number, size in enumerate(sizes, 1):
                matches += [(o, c, strength[o[0] + 1 if o else 0] + rng.gauss(0, 1.3)) for o, c in (rows[i % len(rows)] for i in range(size))]
                state = rating.learn(s, matches, sizes[:number], None)
                rows = state.rows(number + 1, 0)
            true += max(strength) - strength[state.pick[0] + 1 if state.pick else 0] <= state.short + 1e-9
        self.assertGreaterEqual(true, 95)


def measured(s, gains, spread=1.):
    """Proof values of both tactics with exactly these gains at the looks, and the same spread everywhere."""
    size, values = s['plan']['per_block'] // best.LOOKS, {}
    sums = [gain * look for look, gain in enumerate(gains, 1)]
    parts = [total - before for total, before in zip(sums, [0, *sums])]
    for context in range(len(s['contexts'])):
        for number in range(s['plan']['per_block']):
            noise = spread if number % 2 else -spread
            values[(), context, number] = noise
            values[(0,), context, number] = noise + parts[number // size]
    return values


class EndsByItself(unittest.TestCase):
    """The proof ends at a look whose answer is clear, and from half the matches on when the new tactic is not ahead."""

    def setUp(self):
        self.s = make(contexts=4, stop=True)

    def judged(self, gains, more=(), s=None):
        s = {**(s or self.s), 'more': list(more)}
        return best._proof(s, (0,), measured(s, gains))[0]

    def test_the_rule_is_part_of_the_plan(self):
        self.assertEqual(self.s['plan']['stop'], {'clear': [1, 2, 3], 'behind': [2, 3]})
        self.assertEqual(rated(stop=True)['plan']['stop'], self.s['plan']['stop'])
        # The looks, their limits and the largest size are those of a plan without it.
        plain = make(contexts=4)
        self.assertEqual({**plain['plan'], 'stop': self.s['plan']['stop']}, self.s['plan'])
        self.assertNotEqual(best.design_digest(plain), best.design_digest(self.s))

    def test_when_it_ends(self):
        for gains, look, why, verdict in (
                ((3., 3., 3., 3.), 1, 'clear', 'better'), ((-3., -3., -3., -3.), 1, 'clear', 'worse'),
                ((.2, .8, .8, .8), 2, 'clear', 'better'), ((.1, .2, .7, .7), 3, 'clear', 'better'),
                ((-.1, .2, .2, .2), 4, None, 'unclear'),             # behind at the first look: too early to tell
                ((.1, -.01, .2, .2), 2, 'behind', 'unclear'), ((.1, 0., .2, .2), 2, 'behind', 'unclear'),
                ((.1, .1, -.01, .2), 3, 'behind', 'unclear'), ((.1, .1, .1, -.1), 4, None, 'unclear'),
                ((.1, .1, .1, .9), 4, None, 'better')):
            result = self.judged(gains)
            self.assertEqual((result['look'], result['early'], result['verdict']), (look, why, verdict), gains)
            self.assertAlmostEqual(result['gain'], gains[look - 1])

    def test_the_range_is_that_of_the_same_look_in_a_full_proof(self):
        values = measured(self.s, (.2, .8, .8, .8))
        ended = best._proof(self.s, (0,), values)[0]
        self.assertEqual({key: value for key, value in ended.items() if key not in ('early', 'earlier')}, best.proof_look(self.s, (0,), values, 2))

    def test_only_the_matches_planned_for_the_look_count(self):
        """Matches that are there beyond the look, whatever they say, change neither the decision nor the range."""
        values = measured(self.s, (.2, .8, .8, .8))
        size = self.s['plan']['per_block'] // best.LOOKS * 2
        kept = {key: value for key, value in values.items() if key[2] < size}
        strange = {key: value if key[2] < size else 99. * bool(key[0]) for key, value in values.items()}
        expected = best._proof(self.s, (0,), values)
        self.assertEqual((expected[0]['look'], expected[1]), (2, []))
        self.assertEqual(best._proof(self.s, (0,), kept), expected)
        self.assertEqual(best._proof(self.s, (0,), strange), expected)
        # While a planned match is missing nothing is decided, and only matches of this look are asked for.
        del kept[(0,), 3, size - 1]
        result, needs = best._proof(self.s, (0,), kept)
        self.assertEqual((result['look'], result['early'], len(needs)), (1, None, 1))

    def test_a_plan_without_the_rule_plays_every_match(self):
        plain = make(contexts=4)
        for gains in ((3., 3., 3., 3.), (-3., -3., -3., -3.), (.1, -.1, -.1, -.1)):
            result = self.judged(gains, s=plain)
            self.assertEqual((result['look'], result['early']), (4, None))

    def test_an_experiment_from_before_the_rule_is_the_same_to_the_last_figure(self):
        """Figures recorded with the version before the rule."""
        s = make()
        self.assertEqual(best.design_digest(s), '25521dfa129272ba1f964943ea2ec68c8a7ff5208fcd6f317eaba699894f62ec')
        runs, tables = finish(s, EFFECTS)
        proof = tables[-1]['proof']
        self.assertEqual((len(runs), proof['look'], proof['verdict'], proof['early']), (1000, 4, 'better', None))
        self.assertAlmostEqual(proof['gain'], 1.2790614898768113)
        self.assertAlmostEqual(proof['low'], 1.0040607167568587)
        self.assertEqual([table['total'] for table in tables], [1000] * len(tables))
        self.assertFalse(any(table['open_total'] for table in tables))
        # Also from its saved table, which does not say whether the proof ended early.
        saved = {**tables[-1], 'proof': {key: value for key, value in proof.items() if key != 'early'}}
        self.assertEqual((best.offer(s, tables[-1]), best.offer(s, saved)), (None, None))
        # Resumed from the middle of its proof, it plays the rest although a look is clear already.
        self.assertEqual(tables[-3]['proof']['verdict'], 'better')
        again, ends = finish(s, EFFECTS, runs[:850])
        self.assertEqual((len(again), ends[-1]), (1000, tables[-1]))
        # What only a plan with the rule can have is refused.
        self.assertRaises(ValueError, best._layout, {**s, 'more': ['rest']})

    def test_the_whole_experiment_ends_early_and_can_be_paused_anywhere(self):
        s, full = self.s, make(contexts=4)
        everything = {(r['variant'], r['seed']) for r in finish(full, EFFECTS)[0]}
        runs, tables = finish(s, EFFECTS)
        played = {(r['variant'], r['seed']) for r in runs}
        last, plan = tables[-1], s['plan']
        look = last['proof']['look']
        self.assertLess(look, best.LOOKS)
        self.assertEqual((last['stage'], last['proof']['early']), ('done', 'clear'))
        # The matches are the first ones of the full experiment.
        self.assertEqual(len(runs), plan['search'] + plan['looks'][look - 1])
        self.assertLess(played, everything)
        for keep in (1, 308, 450, plan['search'] + 5, plan['search'] + plan['looks'][0], len(runs) - 1, len(runs)):
            part = runs[:keep]
            random.Random(keep).shuffle(part)
            best._KEPT.clear()
            again, ends = finish(s, EFFECTS, part)
            self.assertEqual({(r['variant'], r['seed']) for r in again}, played)
            self.assertEqual(ends[-1], last)

    def test_the_order_in_which_matches_finish_changes_nothing(self):
        """Any number of matches may play at once: a look is judged when all of its matches are there."""
        expected = finish(self.s, EFFECTS)
        for seed in range(3):
            rng, runs = random.Random(seed), []
            while True:
                table = best.evaluate(self.s, *best.split_runs(self.s, runs))
                if not table['needs']:
                    break
                # A few at a time, in any order; the decision is asked for after each group.
                needs = list(table['needs'])
                rng.shuffle(needs)
                runs += play(self.s, needs[:rng.randrange(20, 200)], EFFECTS)
            self.assertEqual({(r['variant'], r['seed']) for r in runs}, {(r['variant'], r['seed']) for r in expected[0]})
            self.assertEqual(table, expected[1][-1])

    def test_the_total_is_at_most_until_it_is_certain(self):
        runs, tables = finish(self.s, EFFECTS)
        for table in tables[:-1]:
            self.assertEqual((table['total'], table['open_total']), (self.s['plan']['total'], True), table['stage'])
        self.assertEqual((tables[-1]['total'], tables[-1]['open_total']), (len(runs), False))
        # After the third look nothing can end it any more.
        proof = measured(self.s, (.1, .1, .1, .1))
        size = self.s['plan']['per_block']
        for look, open_total in ((0, True), (1, True), (2, True), (3, False)):
            part = {key: value for key, value in proof.items() if key[2] < size * look // best.LOOKS}
            result, needs = best._proof(self.s, (0,), part)
            self.assertEqual((result['look'], bool(needs), best._may_end(self.s, result)), (look, True, open_total))

    def test_playing_the_rest(self):
        s = json.loads(json.dumps(self.s))
        runs, tables = finish(s, EFFECTS)
        ended, digest = tables[-1], best.design_digest(s)
        left = s['plan']['total'] - len(runs)
        offered = best.report(s, ended)['offer']
        self.assertEqual((offered['kind'], offered['search'], offered['proof'], offered['matches']), ('rest', 0, left, left))
        self.assertRaises(ValueError, best.add, s, ended, 'proof')
        best.add(s, ended, 'rest')
        self.assertEqual((s['more'], best.design_digest(s)), (['rest'], digest))
        everything, tables = finish(s, EFFECTS, runs)
        self.assertEqual((tables[0]['stage'], tables[0]['total'], tables[0]['open_total']), ('proof', 1000, False))
        self.assertEqual(tables[0]['proof']['look'], ended['proof']['look'])
        # The same matches and the same figures as a proof that never ended early.
        full, ends = finish(make(contexts=4), EFFECTS)
        self.assertEqual({(r['variant'], r['seed']) for r in everything}, {(r['variant'], r['seed']) for r in full})
        self.assertEqual(tables[-1]['proof'].pop('earlier'), 'better')
        self.assertIsNone(ends[-1]['proof'].pop('earlier'))
        self.assertEqual(tables[-1], ends[-1])
        tables[-1]['proof']['earlier'] = 'better'
        self.assertIsNone(best.offer(s, tables[-1]))
        self.assertRaises(ValueError, best.add, s, tables[-1], 'rest')
        for keep in (len(runs) + 7, 999):
            self.assertEqual(finish(s, EFFECTS, everything[:keep])[1][-1], tables[-1])

    def test_an_end_because_the_tactic_is_behind_offers_the_rest_and_no_second_proof(self):
        s = self.s
        table = dict(stage='done', proof=self.judged((.1, -.05, .2, .2)), again=None)
        self.assertEqual(best.offer(s, table)['kind'], 'rest')
        table['proof'] = self.judged((.1, -.05, .1, .1), ['rest'])
        self.assertEqual((table['proof']['look'], table['proof']['early']), (4, None))
        self.assertEqual(best.offer({**s, 'more': ['rest']}, table)['kind'], 'proof')

    def test_the_whole_proof_remembers_what_an_earlier_look_had_said(self):
        for gains, more, earlier, verdict in (((.1, .9, .1, .1), ['rest'], 'better', 'unclear'), ((.1, -.9, .1, .1), ['rest'], 'worse', 'unclear'),
                                              ((.1, -.05, .1, .1), ['rest'], 'unclear', 'unclear'), ((.1, .1, .1, .1), [], None, 'unclear')):
            result = self.judged(gains, more)
            self.assertEqual((result['look'], result['early'], result['earlier'], result['verdict']), (4, None, earlier, verdict))

    def test_a_proof_that_version_16_played_in_full_can_be_followed_by_a_second_one(self):
        """Version 16 does not know the rule: it plays past the end and saves a table that does not say so."""
        s, runs, tables = self.second(.5, first=(.1, -.05, .1, .1))
        self.assertEqual(tables[0]['stage'], 'again')
        self.assertEqual((tables[0]['proof']['look'], tables[0]['proof']['verdict']), (4, 'unclear'))
        self.assertEqual((tables[-1]['stage'], tables[-1]['again']['early']), ('done', 'clear'))
        # A second proof after a proof that is not complete is still refused.
        size = s['plan']['per_block'] // 2
        search, proof = best.split_runs(s, runs)
        with self.assertRaises(ValueError):
            best.evaluate(s, search, {key: value for key, value in proof.items() if key[2] < size})

    def second(self, gain, first=None):
        """A first proof that measured +.03, unclear, and a second one that measures ``gain``.

        ``first``: the gains at the looks of the first proof instead, played in full by version 16."""
        s = make(key='u', stop=True)
        inverse = pow(s['seed_step'], -1, best.SEEDS)
        again = best._layout({**s, 'more': ['proof']})['again']
        size, gains = s['plan']['per_block'] // best.LOOKS, first or (.03,) * best.LOOKS
        parts = [gains[look] * (look + 1) - (gains[look - 1] * look if look else 0) for look in range(best.LOOKS)]

        def exact(runs):
            for r in runs:
                options, context = best.parse_label(s, r['variant'])
                if r['variant'][0] == 'T':
                    index = (r['seed'] - s['seed_start']) * inverse % best.SEEDS
                    number = (index - (again if index >= again else s['plan']['search'])) // len(s['contexts'])
                    teams = [{'xg': 9. + (.5 if number % 2 else -.5) + bool(options) * (gain if index >= again else parts[number // size])}, {'xg': 9.}]
                    r['statistics'] = {'teams': teams[::-1] if s['contexts'][context]['side'] else teams}
            return runs
        runs, tables = [], []
        while True:
            old = {**s, 'plan': {key: value for key, value in s['plan'].items() if key != 'stop'}} if first and not s.get('more') else s
            table = best.evaluate(old, *best.split_runs(old, runs))
            if s.get('more'):
                tables.append(table)
                if not table['needs']:
                    return s, runs, tables
            elif not table['needs']:
                self.assertEqual((table['proof']['look'], table['proof']['verdict']), (4, 'unclear'))
                if first:
                    for key in ('early', 'earlier'):
                        table['proof'].pop(key, None)
                best.add(s, table, 'proof')
                continue
            runs += exact(play(s, table['needs'], EFFECTS))

    def test_the_second_proof_ends_by_the_same_rule(self):
        s, runs, tables = self.second(1.)
        last, size = tables[-1], 2 * 4 * best._again_block(s)
        self.assertEqual((last['again']['look'], last['again']['early'], last['again']['verdict']), (1, 'clear', 'better'))
        self.assertEqual((last['total'], last['open_total'], len(runs)), (1000 + size // 4,  False, 1000 + size // 4))
        self.assertEqual((tables[0]['total'], tables[0]['open_total']), (1000 + size, True))
        offered = best.offer(s, last)
        self.assertEqual((offered['kind'], offered['matches']), ('again_rest', size * 3 // 4))
        best.add(s, last, 'again_rest')
        self.assertEqual(s['more'], ['proof', 'again_rest'])
        table = best.evaluate(s, *best.split_runs(s, runs))
        self.assertEqual((table['stage'], table['total'], table['open_total'], table['again']['look']), ('again', 1000 + size, False, 1))
        self.assertEqual(table['proof'], last['proof'])
        # Only after a second proof, and each once.
        for wrong in (['again_rest'], ['proof', 'again_rest', 'again_rest']):
            self.assertRaises(ValueError, best._layout, {**s, 'more': wrong})

    def test_error_rate_without_a_difference_and_cover_with_one(self):
        """Made-up matches of equal tactics: some range leaves 0 in about 5% of proofs, as before the rule, and about
        2.5% end as better. With a true gain the range shown at the end holds it in at least 95% or so."""
        rng, cases = random.Random(20270101), 3000
        contexts, block = 2, self.s['plan']['per_block'] // 2
        s = dict(contexts=[None] * contexts, plan=dict(per_block=block, search=0, rounds=[1], proof=2 * contexts * block,
                                                       stop=self.s['plan']['stop']), options=[{'factor': 0}], seed_start=0, seed_step=1)
        for gain in (0., .3):
            left = better = worse = held = matches = 0
            for _ in range(cases):
                values = {(tactic, context, number): rng.gauss(gain if tactic else 0., 1.285) for tactic in ((), (0,))
                          for context in range(contexts) for number in range(block)}
                left += any(not look['low'] <= gain <= look['high'] for look in
                            (best.proof_look(s, (0,), values, number) for number in range(1, best.LOOKS + 1)))
                result = best._proof(s, (0,), values)[0]
                better += result['verdict'] == 'better'
                worse += result['verdict'] == 'worse'
                held += result['low'] <= gain <= result['high']
                matches += result['look'] / best.LOOKS
            self.assertTrue(.038 < left / cases < .062, left / cases)
            self.assertGreater(held / cases, .945)
            if not gain:
                self.assertTrue(.016 < better / cases < .034, better / cases)
                self.assertLess(worse / cases, .01)  # nearly all of them end at half as not ahead
                self.assertAlmostEqual(matches / cases, 694 / 960, delta=.02)

    def test_error_rate_with_everything_on_offer(self):
        """The shares named on the page and in docs/STATISTICS: how often a tactic that gains nothing is called better.

        A normal walk stands for the four looks of a proof; the planner's own rule ends it."""
        rng, cases = random.Random(7), 150_000
        bounds = [best.BOUND * (best.LOOKS / look) ** .5 for look in range(1, best.LOOKS + 1)]

        def proof():
            """(verdict, gain, whether it ended early) where the proof ends, and the verdict and gain of its last look"""
            total, ended = 0., None
            for look, bound in enumerate(bounds, 1):
                total += rng.gauss(0, 1)
                z = total / look ** .5
                verdict = 'better' if z > bound else 'worse' if z < -bound else 'unclear'
                if not ended and best._ends(self.s, dict(look=look, verdict=verdict, gain=total)):
                    ended = verdict, total, True
            return ended or (verdict, total, False), (verdict, total)
        one = two = everything = 0
        for _ in range(cases):
            (verdict, gain, early), (last, whole) = proof()
            if verdict == 'better':
                one, two, everything = one + 1, two + 1, everything + 1
                continue
            if early and last == 'better':
                everything += 1
                continue
            if (last, whole > 0) == ('unclear', True):
                # A second proof follows: at once, or after the rest of the first.
                again, rest = proof()
                two += not early and again[0] == 'better'
                everything += 'better' in (again[0], rest[0])
        for found, share in ((one, .025), (two, .033), (everything, .037)):
            self.assertAlmostEqual(found / cases, share, delta=.0015)


class Small(unittest.TestCase):
    def test_a_proven_gain_that_may_be_small_is_marked(self):
        s = make()
        table = finish(s, EFFECTS)[1][-1]
        for verdict, low, small in (('better', .01, True), ('better', .099, True), ('better', .1, False), ('unclear', -.1, False)):
            table['proof'].update(verdict=verdict, low=low, gain=.2)
            self.assertEqual(best.report(s, table)['small'], small)


if __name__ == '__main__':
    unittest.main()
