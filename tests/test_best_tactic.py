import copy
import json
import math
import random
import unittest
import unittest.mock

import source_path
import desktop_best_rating as rating
import desktop_best_search
import desktop_best_tactic as best
import desktop_points as points

MEASURE = points.now()


def make(budget=1200, contexts=4, sizes=(2, 3, 1, 4), forbidden=(), key='k'):
    """Settings with their plan. With 1,200 matches the proof has 800 and looks after 100, 200, 300 and 400 per tactic."""
    options = [{'factor': f} for f, n in enumerate(sizes) for _ in range(n)]
    s = dict(options=options, forbidden=[list(p) for p in forbidden], budget=budget, design_key=key, seed_start=77,
             seed_step=2654435769, contexts=[{'side': c % 2} for c in range(contexts)])
    best.make_plan(s)
    return json.loads(json.dumps(s))


def played(s, label, seed, ours, theirs, goals):
    """A recorded match with these xG and goals of the user's side and the other."""
    side = s['contexts'][best.parse_label(s, label)[1]]['side']
    teams, score = [dict(xg=xg, shots=12, shots_on_target=4) for xg in (ours, theirs)], list(goals)
    return dict(variant=label, seed=seed, verified=True, statistics={'teams': teams[::-1] if side else teams},
                result={'score': score[::-1] if side else score})


def count(rng, mean):
    """A Poisson count."""
    left, k = rng.random(), 0
    chance = math.exp(-mean)
    while left > chance and k < 20:
        left -= chance
        k += 1
        chance *= mean / k
    return k


def play(s, needs, effects):
    """A simulated engine: the same label and seed always give the same match."""
    runs = []
    for label, seed in needs:
        options, context = best.parse_label(s, label)
        rng = random.Random(f'{options}/{context}/{seed}')
        gap = -.8 + .3 * context + sum(effects[o] for o in options) + rng.gauss(0, 1.285)
        ours, theirs = max(.05, 4 + gap / 2), max(.05, 4 - gap / 2)
        runs.append(played(s, label, seed, ours, theirs, (count(rng, ours / 3), count(rng, theirs / 3))))
    return runs


def exact(s, needs, more):
    """Matches in which the new tactic is as lucky as the user's own and has ``more(number)`` xG more in match ``number`` of a block."""
    runs, inverse, layout = [], pow(s['seed_step'], -1, best.SEEDS), best._layout(s)
    for label, seed in needs:
        options, _ = best.parse_label(s, label)
        index = (seed - s['seed_start']) * inverse % best.SEEDS
        number = (index - (layout['again'] if index >= layout['again'] else layout['proof'])) // len(s['contexts'])
        ours, theirs, goals = ((2., 1., (2, 1)), (1., 2., (0, 1)), (1.5, 1.5, (1, 1)), (1.2, .8, (1, 1)))[number % 4]
        runs.append(played(s, label, seed, ours + (more(number) if options else 0), theirs, goals))
    return runs


def whole_proofs(test):
    """For this test no look ends a proof."""
    patch = unittest.mock.patch.object(best, '_ends', lambda result: None)
    patch.start()
    test.addCleanup(patch.stop) if isinstance(test, unittest.TestCase) else test.addClassCleanup(patch.stop)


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
                self.assertEqual(p['looks'][-1], p['proof'])

    def test_looks_have_the_matches_the_estimate_needs(self):
        for budget in best.BUDGETS:
            for contexts in (1, 2, 20, 24, 60, 120):
                for kind in ('cell', 'team'):  # a search of team instructions needs 2,000 matches of its own
                    s = dict(options=[dict(factor=0, kind=kind)], contexts=[None] * contexts, budget=budget, design_key='k', seed_start=0, seed_step=1)
                    if budget < best.minimum_budget(s):
                        continue
                    plan = best.make_plan(s)
                    for proof in (plan, plan['again']):
                        self.assertGreaterEqual(proof['checks'][0] * contexts, 100)
                        self.assertGreaterEqual(proof['checks'][0], 2)
                        self.assertEqual(proof['checks'], sorted(set(proof['checks'])))
                        self.assertEqual((proof['checks'][-1], len(proof['chances'])), (proof['per_block'], len(proof['checks'])))
                        self.assertTrue(.015 < proof['chances'][-1] <= .025)
                    self.assertGreaterEqual(2 * contexts * plan['again']['per_block'], 2400)
                    self.assertGreaterEqual(plan['again']['per_block'], plan['per_block'])
        self.assertEqual([look // 2 for look in make(2500)['plan']['looks']], [100, 200, 300, 400])
        self.assertEqual([look // 2 for look in make(5000)['plan']['looks']], [128, 252, 376, 500])
        self.assertEqual([look // 2 for look in make(10000)['plan']['looks']], [252, 500, 752, 1000])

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
        whole_proofs(cls)
        cls.s = make()
        cls.runs, cls.tables = finish(cls.s, EFFECTS)

    def test_finds_and_proves_a_better_tactic(self):
        r = best.report(self.s, self.tables[-1])
        self.assertEqual(r['verdict'], 'better')
        self.assertLessEqual({0, 3, 8}, set(r['options']))
        truth = sum(EFFECTS[o] for o in r['options'])
        self.assertAlmostEqual(r['new'] - r['own'], truth, delta=.3)
        self.assertTrue(0 < r['low'] < r['gain'] < r['high'])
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
        for keep in (1, 200, 316, 450, 620, 900, 1199):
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

    def test_a_proof_match_with_another_seed_is_no_pair(self):
        proof = best.split_runs(self.s, self.runs)[1]
        places = [place for place, run in enumerate(self.runs) if run['variant'][0] != 'S']
        own = next(place for place in places if not best.parse_label(self.s, self.runs[place]['variant'])[0])
        new = next(place for place in places if self.runs[place]['seed'] == self.runs[own]['seed'] and place != own)
        for place in (own, new):
            changed = best.split_runs(self.s, self.changed(place, lambda run: run.update(played_seed=77)))[1]
            lost = [key for key in proof if changed[key] != proof[key]]
            self.assertEqual([(key[0] != (), changed[key]) for key in lost], [(True, None)])
        both = copy.deepcopy(self.runs)
        for place in (own, new):
            both[place]['played_seed'] = 77
        self.assertEqual(best.split_runs(self.s, both)[1], proof)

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
        # The proof also rests on goals and shots: a match without them is known, but has no value.
        for spoil in (lambda run: run.pop('result'), lambda run: run['result'].update(score=[1]),
                      lambda run: run['statistics']['teams'][1].pop('shots'), lambda run: run['statistics']['teams'][0].update(shots_on_target=None)):
            proof = best.split_runs(self.s, self.changed(-1, spoil))[1]
            self.assertEqual((len(proof), list(proof.values()).count(None)), (len(best.split_runs(self.s, self.runs)[1]), 1))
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
        # The range of a whole proof with the usual spread, at the limit of its last look.
        self.assertEqual(d['smallest'], MEASURE.usual_reach(4 / d['proof'], ('even',) * 4, s['plan']['chances'][-1]))
        self.assertTrue(.1 < d['smallest'] < .15)

    def test_own_tactic_is_part_of_the_design(self):
        s, other = make(), make()
        s['own'], other['own'] = dict(mentality=3), dict(mentality=4)
        self.assertNotEqual(best.design_digest(s), best.design_digest(other))

    def test_the_search_saves_what_it_found_and_its_estimate(self):
        figures = {'gain', 'low', 'high'}
        for s, effects, found in ((make(), EFFECTS, {'options', 'changes'}), (rated(), [.9, .2, .1, .0], {'options'}),
                                  ({**make(), 'measure': 'points'}, EFFECTS, {'options', 'changes'})):
            with self.subTest(settings=s['plan']['rounds']):
                _, tables = finish(s, effects)
                steps = [row for table in tables for row in table['history']]
                self.assertTrue(steps)
                # None before the first round has ended, then one after each round, of the tactic it found.
                self.assertIsNone(tables[0]['best'])
                for best_, known in [(table['best'], found) for table in tables if table['best']] + [(row, {'round', 'matches', *found}) for row in steps]:
                    self.assertEqual(set(best_), known | figures if best_['options'] else known)
                    if best_['options']:
                        self.assertLess(best_['low'], best_['gain'])
                        self.assertLess(best_['gain'], best_['high'])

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
                self.assertEqual(value, MEASURE.measures(2, 1, 2.1, .9, 15, 8, 7, 3)[2])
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
        s, runs, gone = make(key='gone'), [], {3, 4, 5, 200, 300, 390}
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
        for shift, verdict in ((-.3, 'worse'), (0., 'unclear'), (.3, 'better')):
            look = best.proof_look(s, (0,), measured(s, [shift] * 4), 4)
            self.assertEqual((look['verdict'], look['gain']), (verdict, shift))

    def test_it_judges_by_points_and_shows_the_xg_difference(self):
        s, size = make(), 4 * 100
        proof = {key: (value[0] - 2 * bool(key[0]), *value[1:]) for key, value in measured(s, [.3] * 4).items()}
        look = best.proof_look(s, (0,), proof, 4)
        self.assertEqual((look['verdict'], look['gain']), ('better', .3))
        self.assertAlmostEqual(look['new'] - look['own'], .3 - 2)
        self.assertTrue(all(abs(block['gain'] - (.3 - 2)) < 1e-9 and block['matches'] == size // 2 for block in look['blocks']))
        # Without names the four blocks are one opponent: its estimate is that of all matches, with a plain 95% range.
        self.assertEqual({block['estimate'][0] for block in look['blocks']}, {look['gain']})
        # The same figures as the method itself gives for these matches.
        sides = [{(context, None, 'even'): MEASURE.summary([proof[tactic, context, number][1:] for number in range(100)]) for context in range(4)}
                 for tactic in ((), (0,))]
        self.assertEqual([look['gain'], look['low'], look['high']], MEASURE.of_pair(*sides, s['plan']['chances'][-1]))

    def test_points_really_won_and_a_warning_when_they_contradict(self):
        s = make()
        for shift, won, verdict, against in ((.3, .3, 'better', False), (.3, .25, 'better', False), (.3, -.1, 'better', True), (.3, .9, 'better', False),
                                             (-.3, .1, 'worse', True), (-.3, -.4, 'worse', False), (0., -.9, 'unclear', False)):
            proof = {key: (value[0], value[1] + (won - shift) * bool(key[0]), *value[2:]) for key, value in measured(s, [shift] * 4).items()}
            look = best.proof_look(s, (0,), proof, 4)
            self.assertEqual((look['verdict'], look['won']['against']), (verdict, against), (shift, won))
            self.assertAlmostEqual(look['won']['new'] - look['won']['own'], won)

    def test_unequal_teams_are_judged_as_such(self):
        s = make()
        s['contexts'] = [dict(context, matchup=quality) for context, quality in zip(s['contexts'], ('underdog', 'even', 'favourite', 'even'))]
        best.make_plan(s)
        look = best.proof_look(s, (0,), measured(s, [.3] * 4), 4)
        self.assertAlmostEqual(look['gain'], .3 * (.75 + 1 + .85 + 1) / 4, 3)
        self.assertLess(best.depth(s)['smallest'], best.depth(make())['smallest'])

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
        whole_proofs(self)

    def unclear(self, more=.1, key='u'):
        """A finished experiment whose proof measured about this much more xG with equal luck: unclear."""
        s = make(key=key)
        runs, tables = finish(s, EFFECTS)
        runs = [r for r in runs if r['variant'][0] == 'S']
        runs += exact(s, best.evaluate(s, *best.split_runs(s, runs))['needs'], lambda number: more)
        while needs := (table := best.evaluate(s, *best.split_runs(s, runs)))['needs']:
            runs += exact(s, needs, lambda number: more)
        self.assertEqual((table['proof']['verdict'], table['proof']['gain'] > 0), ('unclear', more > 0))
        return s, runs, table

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
        self.assertEqual((waiting['stage'], waiting['matches'], waiting['total']), ('again', 1200, 1200 + offered['proof']))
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
        groups = {}
        for r in fresh:
            options, context = best.parse_label(s, r['variant'])
            groups.setdefault(bool(options), {}).setdefault((context, None, 'even'), []).append(best._judged(r, s['contexts'][context]['side'], MEASURE)[1:])
        sides = [{key: MEASURE.summary(rows) for key, rows in groups[new].items()} for new in (False, True)]
        self.assertEqual([result['gain'], result['low'], result['high']], MEASURE.of_pair(*sides, s['plan']['again']['chances'][-1]))
        # Interrupted anywhere, it goes on to the same matches and result.
        for keep in (1201, 1200 + offered['proof'] // 3, len(everything) - 1):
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
        part = best.evaluate(s, *best.split_runs(s, everything[:1200 + size // 2]))
        self.assertRaises(ValueError, best.report, s, part)
        result = best.report(s, part, stopped=True)
        self.assertEqual((result['look'], result['gain'], result['offer']), (2, tables[2]['again']['gain'], None))
        self.assertIsNotNone(result['first'])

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
        s, runs, tables = self.further({**NOTHING, 'options': [6], 'gain': .1})
        best.add(s, tables[-1], 'search')
        while needs := (table := best.evaluate(s, *best.split_runs(s, runs)))['needs']:
            runs += exact(s, needs, lambda number: .1) if table['stage'] == 'proof' else play(s, needs, EFFECTS)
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


def rated(tactics=5, contexts=4, size=48, key='r'):
    s = dict(options=[{'factor': 0, 'kind': 'tactic'} for _ in range(tactics - 1)], forbidden=[], design_key=key, rating=size,
             seed_start=77, seed_step=2654435769, contexts=[{'side': c % 2} for c in range(contexts)])
    best.make_plan(s)
    return json.loads(json.dumps(s))


class Rating(unittest.TestCase):
    """Starting from the best of several tactics."""
    STRENGTH = [.6, 1.4, 1.1, -.5]  # over the user's own

    def setUp(self):
        whole_proofs(self)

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
            self.assertTrue(all(size % (3 * contexts) == 0 for size in plan['rounds'][:2]))
        for wrong in (dict(tactics=1), dict(tactics=21), dict(size=50)):
            self.assertRaises(ValueError, rated, **wrong)

    def test_a_tactic_the_app_refuses_is_refused_before_the_start(self):
        s = rated()
        self.assertRaises(ValueError, best.make_plan, s, lambda options: options != (2,))

    def test_an_unclear_proof_can_be_repeated(self):
        s, runs = rated(3), []
        while needs := (table := best.evaluate(s, *best.split_runs(s, runs)))['needs']:
            runs += exact(s, needs, lambda number: .1) if table['stage'] == 'proof' else play(s, needs, [1., .0])
        self.assertEqual(best.offer(s, table)['kind'], 'proof')
        best.add(s, table, 'proof')
        self.assertEqual(finish(s, [1., .0], runs)[1][-1]['stage'], 'done')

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


def measured(s, gains, spread=1., proof=None):
    """Proof values of both tactics with exactly these estimated gains at the looks, and the same spread everywhere."""
    proof, values = proof or s['plan'], {}
    scale = [MEASURE.quality[(context or {}).get('matchup') or 'even'] for context in s['contexts']]
    parts, before, had = [], 0, 0.
    for check, gain in zip(proof['checks'], gains):
        parts += [(gain * check - had) / (check - before)] * (check - before)
        before, had = check, gain * check
    for context in range(len(s['contexts'])):
        for number in range(proof['per_block']):
            noise = spread if number % 2 else -spread
            for tactic, more in (((), 0.), ((0,), parts[number])):
                values[tactic, context, number] = tuple(part * noise + more for part in (1.3, 1.2, 1., .7))
    return values


class EndsByItself(unittest.TestCase):
    """The proof ends at a look whose answer is clear, and at one where the new tactic is not ahead."""

    def setUp(self):
        self.s = make(contexts=4)

    def judged(self, gains, more=()):
        s = {**self.s, 'more': list(more)}
        return best._proof(s, (0,), measured(s, gains))[0]

    def test_when_it_ends(self):
        for gains, look, why, verdict in (
                ((.5, .5, .5, .5), 1, 'clear', 'better'), ((-.5, -.5, -.5, -.5), 1, 'clear', 'worse'),
                ((.05, .3, .3, .3), 2, 'clear', 'better'), ((.05, .05, .2, .2), 3, 'clear', 'better'),
                ((-.05, .2, .2, .2), 1, 'behind', 'unclear'), ((0., .2, .2, .2), 1, 'behind', 'unclear'),
                ((.05, -.01, .2, .2), 2, 'behind', 'unclear'), ((.05, .05, -.01, .2), 3, 'behind', 'unclear'),
                ((.05, .05, .05, -.05), 4, None, 'unclear'), ((.05, .05, .05, .2), 4, None, 'better')):
            result = self.judged(gains)
            self.assertEqual((result['look'], result['early'], result['verdict']), (look, why, verdict), gains)
            self.assertAlmostEqual(result['gain'], gains[look - 1])

    def test_the_range_is_that_of_the_same_look_in_a_full_proof(self):
        values = measured(self.s, (.05, .3, .3, .3))
        ended = best._proof(self.s, (0,), values)[0]
        self.assertEqual({key: value for key, value in ended.items() if key not in ('early', 'earlier')}, best.proof_look(self.s, (0,), values, 2))

    def test_only_the_matches_planned_for_the_look_count(self):
        """Matches that are there beyond the look, whatever they say, change neither the decision nor the range."""
        values, size = measured(self.s, (.05, .3, .3, .3)), self.s['plan']['checks'][1]
        kept = {key: value for key, value in values.items() if key[2] < size}
        strange = {key: value if key[2] < size else (99. * bool(key[0]),) * 4 for key, value in values.items()}
        expected = best._proof(self.s, (0,), values)
        self.assertEqual((expected[0]['look'], expected[1]), (2, []))
        self.assertEqual(best._proof(self.s, (0,), kept), expected)
        self.assertEqual(best._proof(self.s, (0,), strange), expected)
        # While a planned match is missing nothing is decided, and only matches of this look are asked for.
        del kept[(0,), 3, size - 1]
        result, needs = best._proof(self.s, (0,), kept)
        self.assertEqual((result['look'], result['early'], len(needs)), (1, None, 1))

    def test_points_against_an_opponent_count_home_and_away_together_from_100_matches_on(self):
        values, settings = measured(self.s, (.05, .3, .3, .3)), copy.deepcopy(self.s)
        settings['contexts'] = [dict(base=base, opponent=str(base), reverse=reverse) for base in (0, 1) for reverse in (0, 1)]
        for look in (1, 2, 4):
            result, size = best.proof_look(settings, (0,), values, look), settings['plan']['checks'][look - 1]
            sides = [{(context, None, 'even'): MEASURE.summary([values[tactic, context, number][1:] for number in range(size)]) for context in range(4)}
                     for tactic in ((), (0,))]
            for block in result['blocks']:
                members = {0, 1} if block['context'] < 2 else {2, 3}
                wanted = MEASURE.of_pair(*({key: row for key, row in side.items() if key[0] in members} for side in sides))
                self.assertEqual(block['estimate'], wanted)
                self.assertEqual(wanted is None, 2 * size < 100)

    def test_a_proof_match_without_goals_or_shots_is_left_out_with_its_pair(self):
        values, lacking = measured(self.s, (.05, .3, .3, .3)), {((0,), 1, 3), ((), 2, 30), ((), 1, 40), ((0,), 1, 40)}
        part = {key: None if key in lacking else value for key, value in values.items()}
        result, needs = best._proof(self.s, (0,), part)
        # The first look has 99 matches of each left, too few to decide anything. None is played again.
        self.assertEqual((result['look'], result['early'], result['verdict'], needs), (2, 'clear', 'better', []))
        self.assertEqual((result['matches'], result['unusable']), (dict(own=197, new=197), 6))
        self.assertEqual([block['matches'] for block in result['blocks']], [100, 96, 98, 100])
        # Only the pairs left out are missing: whatever the other half of a pair says does not count.
        strange = {key: (9.,) * 4 if value is not None and (((), *key[1:]) in lacking or ((0,), *key[1:]) in lacking) else value
                   for key, value in part.items()}
        self.assertEqual(best._proof(self.s, (0,), strange)[0], result)
        self.assertEqual(best._proof(self.s, (0,), values)[0]['unusable'], 0)
        # A look that decides nothing asks for the matches of the next.
        begun = {key: value for key, value in part.items() if key[2] < 25}
        result, needs = best._proof(self.s, (0,), begun)
        self.assertEqual((result['look'], len(needs)), (0, 200))
        # With fewer than 100 usable matches of each there is no result at all.
        few = {key: value if key[2] < 24 else None for key, value in values.items()}
        with self.assertRaisesRegex(ValueError, '100 场'):
            best._proof(self.s, (0,), few)

    def test_such_a_match_does_not_end_the_experiment(self):
        s, runs = self.s, []
        while (table := best.evaluate(s, *best.split_runs(s, runs)))['needs']:
            new = play(s, table['needs'], EFFECTS)
            if table['stage'] == 'proof':
                new[5]['result'] = {'score': [None, 1]}
                del new[9]['statistics']['teams'][0]['shots']
            runs += new
        self.assertGreater(table['proof']['unusable'], 0)
        self.assertEqual(table['proof']['matches']['own'], table['proof']['matches']['new'])
        self.assertEqual((table['matches'], best.report(s, table)['verdict']), (len(runs), 'better'))

    def test_the_whole_experiment_ends_early_and_can_be_paused_anywhere(self):
        s = self.s
        with unittest.mock.patch.object(best, '_ends', lambda result: None):
            everything = {(r['variant'], r['seed']) for r in finish(s, EFFECTS)[0]}
        runs, tables = finish(s, EFFECTS)
        played = {(r['variant'], r['seed']) for r in runs}
        last, plan = tables[-1], s['plan']
        look = last['proof']['look']
        self.assertLess(look, last['proof']['looks'])
        self.assertEqual((last['stage'], last['proof']['early']), ('done', 'clear'))
        # The matches are the first ones of the full experiment.
        self.assertEqual(len(runs), plan['search'] + plan['looks'][look - 1])
        self.assertLess(played, everything)
        for keep in (1, 200, 350, plan['search'] + 5, plan['search'] + plan['looks'][0], len(runs) - 1, len(runs)):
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
        # After the third of four looks nothing can end it any more.
        proof = measured(self.s, (.05, .05, .05, .05))
        for look, open_total in ((0, True), (1, True), (2, True), (3, False)):
            size = [0, *self.s['plan']['checks']][look]
            result, needs = best._proof(self.s, (0,), {key: value for key, value in proof.items() if key[2] < size})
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
        self.assertEqual((tables[0]['stage'], tables[0]['total'], tables[0]['open_total']), ('proof', 1200, False))
        self.assertEqual(tables[0]['proof']['look'], ended['proof']['look'])
        # The same matches and the same figures as a proof that never ended early.
        with unittest.mock.patch.object(best, '_ends', lambda result: None):
            full, ends = finish(self.s, EFFECTS)
        self.assertEqual({(r['variant'], r['seed']) for r in everything}, {(r['variant'], r['seed']) for r in full})
        self.assertEqual(tables[-1]['proof'].pop('earlier'), 'better')
        self.assertIsNone(ends[-1]['proof'].pop('earlier'))
        self.assertEqual(tables[-1], ends[-1])
        tables[-1]['proof']['earlier'] = 'better'
        self.assertIsNone(best.offer(s, tables[-1]))
        self.assertRaises(ValueError, best.add, s, tables[-1], 'rest')
        for keep in (len(runs) + 7, 1199):
            self.assertEqual(finish(s, EFFECTS, everything[:keep])[1][-1], tables[-1])

    def test_an_end_because_the_tactic_is_behind_offers_the_rest_and_no_second_proof(self):
        s = self.s
        table = dict(stage='done', proof=self.judged((.05, -.05, .05, .05)), again=None)
        self.assertEqual(best.offer(s, table)['kind'], 'rest')
        table['proof'] = self.judged((.05, -.05, .05, .05), ['rest'])
        self.assertEqual((table['proof']['look'], table['proof']['early']), (4, None))
        self.assertEqual(best.offer({**s, 'more': ['rest']}, table)['kind'], 'proof')

    def test_the_whole_proof_remembers_what_an_earlier_look_had_said(self):
        for gains, more, earlier, verdict in (((.05, .4, .05, .05), ['rest'], 'better', 'unclear'), ((.05, -.4, .05, .05), ['rest'], 'worse', 'unclear'),
                                              ((.05, -.05, .05, .05), ['rest'], 'unclear', 'unclear'), ((.05, .05, .05, .05), [], None, 'unclear')):
            result = self.judged(gains, more)
            self.assertEqual((result['look'], result['early'], result['earlier'], result['verdict']), (4, None, earlier, verdict))

    def test_the_second_proof_ends_by_the_same_rule(self):
        s, runs = self.s, []
        while needs := (table := best.evaluate(s, *best.split_runs(s, runs)))['needs']:
            runs += exact(s, needs, lambda number: .1) if table['stage'] == 'proof' else play(s, needs, EFFECTS)
        self.assertEqual((table['proof']['look'], table['proof']['verdict']), (4, 'unclear'))
        again = s['plan']['again']
        size = best.add(s, table, 'proof')['proof']
        self.assertEqual(size, 8 * again['per_block'])
        tables = []
        while needs := (table := best.evaluate(s, *best.split_runs(s, runs)))['needs']:
            tables.append(table)
            runs += exact(s, needs, lambda number: 2.)
        self.assertEqual((table['again']['look'], table['again']['early'], table['again']['verdict']), (1, 'clear', 'better'))
        first = 1200 + 8 * again['checks'][0]
        self.assertEqual((table['total'], table['open_total'], len(runs)), (first, False, first))
        self.assertEqual((tables[0]['total'], tables[0]['open_total']), (1200 + size, True))
        offered = best.offer(s, table)
        self.assertEqual((offered['kind'], offered['matches']), ('again_rest', 1200 + size - first))
        best.add(s, table, 'again_rest')
        self.assertEqual(s['more'], ['proof', 'again_rest'])
        later = best.evaluate(s, *best.split_runs(s, runs))
        self.assertEqual((later['stage'], later['total'], later['open_total'], later['again']['look']), ('again', 1200 + size, False, 1))
        self.assertEqual(later['proof'], table['proof'])
        # Only after a second proof, and each once.
        for wrong in (['again_rest'], ['proof', 'again_rest', 'again_rest']):
            self.assertRaises(ValueError, best._layout, {**s, 'more': wrong})


class LongShots(unittest.TestCase):
    def test_search_and_proof_add_what_the_calm_score_misses(self):
        s = make(sizes=(2, 1))
        s.update(measure='points', own={'team': {'27': 1951290700, '1': 7}}, figures=points.saved())
        s['options'] = [dict(factor=0, kind='team', group_id=27, value=value) for value in (2021157752, 1799907952)] + [
            dict(factor=1, kind='team', group_id=1, value=8)]
        labels = {options: best._label(s, 'T', options, 0) for options in ((), (0,), (1,), (2,), (1, 2))}
        runs = [played(s, label, best.seed_at(s, s['plan']['search']), 1.5, 1.2, (2, 1)) for label in labels.values()]
        def proof(**more):
            return {options: row for (options, _, _), row in best.split_runs({**s, **more}, runs)[1].items()}
        found, before = proof(), proof(figures=None)
        for options, lean in (((), 0), ((0,), -.034), ((1,), .034), ((2,), 0), ((1, 2), .034)):
            self.assertEqual(found[options][:3], before[options][:3])       # xG, points and goal score stay
            self.assertAlmostEqual(found[options][3] - before[options][3], lean)
        label, seed = best.evaluate(s, *best.split_runs(s, []))['needs'][0]
        (options, _, value), = best.split_runs(s, [played(s, label, seed, 1.5, 1.2, (2, 1))])[0].values()
        self.assertAlmostEqual(value - before[()][3], {0: -.034, 1: .034}.get(next(iter(options), None), 0))


class ErrorRates(unittest.TestCase):
    """The shares named on the page and in docs/STATISTICS, with the usual luck and misfit of desktop_points."""

    @classmethod
    def setUpClass(cls):
        cls.rng, cls.plan = random.Random(20270102), make(5000)['plan']
        # Luck of one match as a lower triangle: each figure is a mixture of independent draws.
        cls.mix = [[0.] * 3 for _ in range(3)]
        for a in range(3):
            for b in range(a + 1):
                rest = MEASURE.luck[a][b] - sum(cls.mix[a][c] * cls.mix[b][c] for c in range(b))
                cls.mix[a][b] = math.sqrt(rest) if a == b else rest / cls.mix[b][b]

    def proof(self, plan, gap, misfit):
        """[(verdict, gain, look, contradicted)] where the proof ends, and at its last look."""
        contexts, sums, before, found = 4, [[0.] * 3, [0.] * 3], 0, []
        for look, check in enumerate(plan['checks'], 1):
            count, sides = check * contexts, []
            for tactic in range(2):
                drawn = [self.rng.gauss(0, math.sqrt(count - before)) for _ in range(3)]
                sums[tactic] = [total + sum(part * one for part, one in zip(row, drawn)) for total, row in zip(sums[tactic], self.mix)]
                sides.append({(0, None, 'even'): (count, [total / count + tactic * (gap + wrong) for total, wrong in zip(sums[tactic], misfit)], MEASURE.luck)})
            before = count
            gain, low, high = MEASURE.of_pair(*sides, plan['chances'][look - 1])
            result = dict(look=look, looks=len(plan['checks']), gain=gain, verdict='better' if low > 0 else 'worse' if high < 0 else 'unclear')
            if not found and best._ends(result):
                found.append((result['verdict'], gain, look, MEASURE.contradicted(*sides)))
        found.append((result['verdict'], gain, look, MEASURE.contradicted(*sides)))
        return found[0], found[-1]

    def misfit(self):
        return [self.rng.gauss(0, math.sqrt(2 * miss)) for miss in MEASURE.misfit]

    def test_one_proof_two_proofs_and_everything_on_offer(self):
        one = two = everything = warned = 0
        cases = 5000
        for _ in range(cases):
            misfit = self.misfit()
            (verdict, gain, look, against), last = self.proof(self.plan, 0., misfit)
            one += verdict == 'better'
            warned += against
            second = last[0] == 'unclear' and last[1] > 0 and self.proof(self.plan['again'], 0., misfit)
            two += verdict == 'better' or bool(second) and look == 4 and second[0][0] == 'better'
            everything += 'better' in (verdict, last[0]) or bool(second) and 'better' in (second[0][0], second[1][0])
        self.assertLess(one / cases, .030)
        self.assertLess(two / cases, .040)
        self.assertLess(everything / cases, .045)
        self.assertTrue(.015 < warned / cases < .032, warned / cases)

    def test_a_real_gain_is_found_and_rarely_questioned(self):
        better = warned = matches = 0
        for _ in range(1000):
            (verdict, gain, look, against), _ = self.proof(self.plan, .2, self.misfit())
            better += verdict == 'better'
            warned += verdict == 'better' and against
            matches += self.plan['checks'][look - 1] / self.plan['per_block']
        self.assertGreater(better / 1000, .9)
        self.assertLess(warned / better, .04)
        self.assertLess(matches / 1000, .65)


class Small(unittest.TestCase):
    def test_a_proven_gain_that_may_be_small_is_marked(self):
        s = make()
        table = finish(s, EFFECTS)[1][-1]
        for verdict, low, small in (('better', .01, True), ('better', .049, True), ('better', .05, False), ('unclear', -.1, False)):
            table['proof'].update(verdict=verdict, low=low, gain=.2)
            self.assertEqual(best.report(s, table)['small'], small)


if __name__ == '__main__':
    unittest.main()
