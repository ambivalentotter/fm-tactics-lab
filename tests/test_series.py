"""Find best tactic for several tactics: one search after another and a final round, with made-up matches."""
import json
import random
import threading
import time
import unittest
from unittest.mock import patch

from server_inputs import app
import desktop_best_tactic as best
import desktop_lab_conditions as lab
import desktop_compare as compare
import desktop_queue
import desktop_resume
import desktop_series as series
from test_compare import entries, request
from test_history import HistoryCase, match


class SearchCase(HistoryCase):
    """Plays searches with made-up matches; ``stops`` posts a request after that many of them."""
    def setUp(self):
        super().setUp()
        self.stops, self.played, self.gain, self.familiarity = {}, [], 1.5, {}
        app.POOL.reset()
        app.POOL.playing.clear()
        self.addCleanup(app.POOL.reset)
        test = self

        class Runner:
            counted_sessions = True

            def __init__(self, *args, **kwargs):
                self.stop = threading.Event()

            def cancel(self):
                self.stop.set()

            def run(self, tasks, result, progress):
                for task in tasks:
                    if self.stop.is_set():
                        return
                    if 'prepare' in task:
                        task['prepare'](task)
                    job = next(job for job in app.JOBS.values() if job['status'] == 'running')
                    made, label, seed = job['tactical_screen'], task['variant'], task['seed']
                    test.played.append((job['id'], label, seed))
                    test.familiarity.setdefault(job['id'], set()).add(json.dumps(task['scenario'].get('experimental_execution')))
                    if 'compare' in made:
                        tactic, context = compare.parse_label(made, label)
                        value = 1.5 * made['tactics'][tactic]['name'].startswith('Optimizer-')
                    else:
                        options, context = best.parse_label(made, label)
                        value = test.gain * (0 in options) - .02 * len(options)
                    side = made['contexts'][context]['side']
                    value += random.Random(f'{label}{seed}').gauss(0, 1.3)
                    teams = [{'xg': max(0., 2 + half), 'shots': 12, 'shots_on_target': 4} for half in (value / 2, -value / 2)]
                    task['path'].write_text(f'log {seed}', encoding='utf8')
                    result({**match(seed, 0), 'variant': label, 'verified': True, 'log': task['path'].name, 'statistics': {'teams': teams[::-1] if side else teams}})
                    if len(test.played) % 50 == 0 or len(test.played) in test.stops:
                        progress([])
                    for path, job_id in test.stops.pop(len(test.played), ()):
                        test.post(path, {'id': job_id or job['id']})

        # A small depth of its own keeps the test short.
        for patcher in (patch.object(app, 'DesktopWarmRunner', Runner), patch.object(desktop_resume, 'validate_saved_run'),
                        patch.object(app.POOL, 'submit', lambda *call: desktop_queue.ExperimentQueue.submit(app.POOL, *call)),
                        patch.object(app.POOL, 'closing', True), patch.object(best, 'BUDGETS', (1000,)), patch.dict(series.FINAL, {1000: 40})):
            patcher.start()
            self.addCleanup(patcher.stop)

    def request(self, count=2, final=True, **more):
        made = entries(count + 2)
        asked = request(made[:count], made[count:], budget=1000, final=final)
        del asked['plan'], asked['matches']
        choice = dict(kinds=['role'], phases=[0], slots=[1, 2, 3, 4], positions={}, experimental=False)
        return {**asked, 'choices': [choice] * count, **more}

    def begin(self, **more):
        self.key = self.post('/api/run-best-series', self.request(**more), 202)['series']
        return self.jobs()

    def jobs(self):
        return series.members(app, self.key)

    def work(self):
        """Plays until nothing waits; at other times nothing starts."""
        app.POOL.closing, end = False, time.time() + 300
        app.POOL.advance()
        while app.POOL.playing or app.POOL.waiting:
            self.assertLess(time.time(), end)
            time.sleep(.01)
        app.POOL.closing = True

    def view(self):
        return self.get(f'/api/series?id={self.key}')


class Chain(SearchCase):
    def resume(self, status=202):
        return self.post('/api/series/resume', {'id': self.key, 'workers': 1}, status)

    def check_final(self):
        """The final round is there, complete, and played no match of a search again."""
        view = self.view()
        self.assertEqual([row['status'] for row in view['searches'] + [view['last']]], ['complete'] * 3)
        self.assertEqual(view['last']['tactics'], ['Tactic 0', 'Tactic 1'] + [job['name'] for job in self.jobs()[:2]])
        self.assertIn(view['last']['table']['leader'], (2, 3))
        for row in view['searches']:
            self.assertEqual((row['result']['verdict'], row['result']['low'] > 0, row['changes'] > 0), ('better', True, True))
        seeds = [{seed for job_id, _, seed in self.played if job_id == job['id']} for job in self.jobs()]
        self.assertEqual(sum(map(len, seeds)), len(set.union(*seeds)))
        self.assertEqual(len(self.played), len(set(self.played)))

    def test_from_start_to_the_final_round(self):
        jobs = self.begin()
        self.assertEqual([job['status'] for job in jobs], ['queued'] * 2)
        self.assertEqual([job['series']['tactic'] for job in jobs], ['Tactic 0', 'Tactic 1'])
        self.assertEqual([job['name'] for job in jobs], ['Optimizer-Tactic 0-01', 'Optimizer-Tactic 1-01'])
        self.assertEqual([row['result'] for row in self.view()['searches']], [None, None])
        # A second series waits behind it, and can be taken out again.
        other = self.post('/api/run-best-series', self.request(), 202)['series']
        waiting = [job['id'] for job in series.members(app, other)]
        self.assertEqual([app.JOBS[key]['name'] for key in waiting], ['Optimizer-Tactic 0-02', 'Optimizer-Tactic 1-02'])
        self.assertEqual([row['id'] for row in self.get('/api/queue')['experiments']], [job['id'] for job in jobs] + waiting)
        for job_id in waiting:
            self.post('/api/cancel', {'id': job_id})
        self.work()
        self.check_final()
        last = self.jobs()[2]
        self.assertEqual(last['name'], 'Optimizer final round-Tactic 0 and 3 more #01')
        self.assertEqual((last['completed'], last['tactical_screen']['drop']), (4 * 40, False))
        # The improved tactic is the one the search would save.
        found = last['tactical_screen']['tactics'][2]['tactic']['phases']
        self.assertNotEqual(found, last['tactical_screen']['tactics'][0]['tactic']['phases'])
        # Nothing is left to continue, and there is only one final round.
        self.assertIn('已经存在', self.resume(400)['error'])
        # After a restart the overview is the same.
        before = self.view()
        self.start()
        self.assertEqual(json.loads(json.dumps(self.view())), json.loads(json.dumps(before)))

    def test_stops_and_restarts_at_every_stage(self):
        self.begin()
        # In the first search: the second one does not start in its place.
        self.stops = {7: [('/api/pause', None)]}
        self.work()
        self.assertEqual([(job['status'], job['completed']) for job in self.jobs()], [('paused', 7), ('paused', 0)])
        self.start()
        # Its proof ends at the first look; the second search is stopped after 100 matches.
        plan = self.jobs()[0]['tactical_screen']['plan']
        first = plan['search'] + plan['looks'][0]
        self.stops = {first + 100: [('/api/cancel', None)]}
        self.resume()
        self.work()
        self.assertEqual([(job['status'], job['completed']) for job in self.jobs()], [('complete', first), ('cancelled', 100)])
        self.assertEqual([(row['total'], row['open_total']) for row in self.view()['searches']], [(first, False), (1000, True)])
        self.assertEqual(self.view()['searches'][0]['result']['verdict'], 'better')
        # The program closes while the second search waits: it still waits afterwards, until the user goes on.
        self.resume()
        self.start()
        self.assertEqual(([job['status'] for job in self.jobs()], app.POOL.held), (['complete', 'queued'], True))
        # And while the final round plays.
        self.stops = {2 * first + 3: [('/api/pause', None)]}
        self.resume()
        self.work()
        self.assertEqual([job['status'] for job in self.jobs()], ['complete', 'complete', 'paused'])
        # The overview can be read before every tactic has a match.
        self.assertEqual(self.jobs()[2]['completed'], 3)
        self.assertNotIn('leader', self.view()['last']['table'])
        self.start()
        self.resume()
        self.work()
        self.check_final()

    def test_familiarity_and_venue_stay_as_they_were_at_the_start(self):
        """Interrupted and resumed after a restart, in every search and the final round. The second one is of an earlier
        version: its request names no familiarity, and it goes on with 70."""
        chosen = {'understanding': 40, 'buy_in': 60, 'opposition': 50}
        for value, home_away in ((chosen, False), (lab.EXECUTION, True)):
            self.played.clear()
            self.familiarity.clear()
            asked = self.request(home_away=home_away)
            if value is chosen:
                asked['scenario']['experimental_execution'] = [value] * 2
            with patch.object(self, 'request', lambda **more: asked):
                self.begin()
            self.stops = {7: [('/api/pause', None)]}
            self.work()
            self.assertEqual(self.jobs()[0]['completed'], 7)
            self.start()
            self.resume()
            self.work()
            self.check_final()
            self.assertEqual([self.familiarity[job['id']] for job in self.jobs()], [{json.dumps([value] * 2)}] * 3)
            for job in self.jobs():
                self.assertEqual(self.get('/api/jobs/' + job['id'])['familiarity'], [value['understanding']] * 2)
                made = job['tactical_screen']
                self.assertEqual((made['home_away'], {row['reverse'] for row in made['contexts']}), (home_away, {0, 1} if home_away else {0}))
            # Four tactics, 40 matches each: as many in all at home as over both venues.
            self.assertEqual(self.jobs()[2]['completed'], 4 * 40)

    def test_a_pause_keeps_the_matches_added_to_another_search(self):
        self.begin(final=False)
        self.work()
        jobs = self.jobs()
        before = [job['completed'] for job in jobs]
        for job in jobs:
            offer = job['tactical_report']['result']['offer']['kind']
            self.post('/api/jobs/best-more', {'id': job['id'], 'kind': offer, 'workers': 1}, 202)
        self.stops = {len(self.played) + 20: [('/api/pause', None)]}
        self.work()
        self.assertEqual([(job['status'], job['completed']) for job in jobs], [('paused', before[0] + 20), ('paused', before[1])])
        self.assertEqual([len(job['tactical_screen'].get('more', ())) for job in jobs], [1, 1])
        self.start()
        self.resume()
        self.work()
        jobs = self.jobs()
        self.assertEqual([job['status'] for job in jobs], ['complete'] * 2)
        self.assertTrue(all(job['completed'] > count for job, count in zip(jobs, before)), before)

    def test_without_a_final_round_it_can_still_be_asked_for(self):
        self.begin(final=False)
        self.work()
        self.assertIsNone(self.view()['last'])
        self.resume()
        self.work()
        self.check_final()

    def test_a_search_that_finds_nothing_sends_only_its_original(self):
        self.gain = -.5
        self.begin()
        self.work()
        view = self.view()
        nothing = [row['nothing'] for row in view['searches']]
        self.assertEqual(len(view['last']['tactics']), 4 - sum(nothing))
        self.assertTrue(any(nothing))
        self.assertTrue(all(row['result'] is None and row['changes'] == 0 for row in view['searches'] if row['nothing']))

    def test_a_final_round_that_cannot_start_says_why_and_can_be_tried_again(self):
        first = self.begin()[0]
        request_file = first['_dir'] / series.REQUEST
        saved = request_file.read_bytes()
        with patch.object(series, 'improved', side_effect=ValueError('disk full')):
            self.work()
        self.assertEqual((self.view()['problem'], self.view()['last']), ('disk full', None))
        self.assertEqual(request_file.read_bytes(), saved)
        self.resume()
        self.work()
        self.check_final()
        self.assertIsNone(self.view()['problem'])

    def last_made(self):
        end = time.time() + 30
        while len(self.jobs()) < 3:
            self.assertLess(time.time(), end, self.view())
            time.sleep(.01)

    def test_the_final_round_waits_while_a_save_is_read_or_tactics_are_generated(self):
        library, settled, improved = app.SAVE_LIBRARY, series.settled, series.improved
        for busy, name in (('active', 'settled'), ('real_active', 'settled'), ('active', 'improved')):
            # It begins before the round is prepared, or while it is.
            def begins(*args, real=dict(settled=settled, improved=improved)[name]):
                if args[1]['series']['place'] == 1:  # with the last search; generating earlier holds up the searches themselves
                    setattr(library, busy, {'key': 'x'})
                return real(*args)
            with self.subTest(busy=busy, at=name), patch.object(library, 'active', None), patch.object(library, 'real_active', None), \
                    patch.object(series, 'AGAIN', .05):
                self.played.clear()
                self.begin()
                with patch.object(series, name, begins):
                    self.work()
                    time.sleep(.2)
                self.assertEqual((self.view()['last'], self.view()['problem']), (None, None))
                setattr(library, busy, None)
                self.last_made()
                self.work()
                self.check_final()

    def test_a_final_round_that_was_due_when_the_app_closed_follows_after_the_restart(self):
        self.begin()
        with patch.object(series, 'settled', lambda *_: None):
            self.work()
        self.assertIsNone(self.view()['last'])
        self.start()
        self.last_made()
        self.work()
        self.check_final()
        # Deleted by the user, it does not come back.
        self.post('/api/jobs/delete', {'id': self.jobs()[2]['id']})
        with patch.object(series, 'follow') as follow:
            self.start()
            time.sleep(.3)
        follow.assert_not_called()
        self.assertIsNone(self.view()['last'])

    def test_a_search_without_a_match_is_not_kept_and_the_next_takes_over_what_the_final_round_needs(self):
        first, second, third = self.begin(count=3)
        saved = (first['_dir'] / series.REQUEST).read_bytes()
        self.post('/api/cancel', {'id': first['id']})
        end = time.time() + 20
        while first['_dir'].exists():
            self.assertLess(time.time(), end)
            time.sleep(.01)
        self.assertEqual([row['id'] for row in self.view()['searches']], [second['id'], third['id']])
        self.assertEqual((second['_dir'] / series.REQUEST).read_bytes(), saved)
        self.assertFalse((third['_dir'] / series.REQUEST).exists())
        self.assertEqual([job['status'] for job in self.jobs()], ['queued'] * 2)
        # One that fails at once does not hold up the start of the others.
        real = app.POOL.submit

        def fails(call, job, *rest):
            if job['series']['place'] == 0:
                job.update(status='error', error='no host')
                return app.persist(job)
            return real(call, job, *rest)
        with patch.object(app.POOL, 'submit', fails):
            jobs = self.begin(count=3)
        self.assertEqual([job['series']['place'] for job in jobs], [1, 2])
        self.assertEqual(json.loads((jobs[0]['_dir'] / series.REQUEST).read_text(encoding='utf8')).keys(), json.loads(saved).keys())

    def test_what_cannot_be_started(self):
        made = entries(3)
        for more, words in ((dict(tactics=made[:1], choices=[{}]), '2–8'), (dict(final=None), '2–8'), (dict(budget=300), '2–8'),
                            (dict(tactics=[made[0], {**made[0], 'name': 'Twin'}]), '战术相同'),
                            (dict(choices=[dict(kinds=['role'], phases=[0], slots=[1], positions={})] + [dict(kinds=['role'], phases=[0], slots=[], positions={})]), 'Tactic 1')):
            self.assertIn(words, self.post('/api/run-best-series', self.request(**more), 400)['error'])
        self.assertEqual(app.JOBS, {})
        # A failure on the way takes back what has started.
        real = series.created
        with patch.object(series, 'created', lambda app_, asked, row: real(app_, asked, row) if not row['place'] else (_ for _ in ()).throw(ValueError('no'))):
            self.post('/api/run-best-series', self.request(), 400)
        self.assertEqual(app.JOBS, {})
        self.assertEqual(app.TacticsApi('/api/series?id=x').get()[1], 404)


if __name__ == '__main__':
    unittest.main()
