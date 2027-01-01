"""The proof of a tactic search ends by itself, in the app: totals, pausing, a restart, an old plan, playing the rest."""
import copy
import json
import unittest
from unittest.mock import patch

from server_inputs import app
import desktop_best_tactic as best
from test_series import SearchCase


class ProofStop(SearchCase):
    def search(self, status=202, **changes):
        """One search of 1,000 matches. The same request always plays the same matches."""
        series = self.request(count=2)
        scenario = copy.deepcopy(series['scenario'])
        shared = {key: value for key, value in series.items() if key not in ('tactics', 'choices', 'final', 'scenario')}
        made = self.post('/api/run-tactical-screen', {**shared, **series['choices'][0], 'plan': 'best', 'side': 0, 'scenario': scenario, **changes}, status)
        return app.JOBS[made['id']]

    def continued(self, job):
        """After a restart of the app, until the experiment ends or is stopped again."""
        self.start()
        self.post('/api/resume', {'id': job['id'], 'workers': 1}, 202)
        self.work()
        return app.JOBS[job['id']]

    def matches(self, job):
        return sorted((label, seed) for key, label, seed in self.played if key == job['id'])

    def figures(self, job):
        return json.dumps(job['tactical_report'], sort_keys=True)

    def test_it_ends_early_with_the_right_totals_and_plays_the_rest_when_asked(self):
        job = self.search()
        plan = job['tactical_screen']['plan']
        early = plan['search'] + plan['looks'][0]
        row = self.get('/api/queue')['experiments'][0]
        self.assertEqual((row['total'], row['open_total']), (1000, True))
        self.stops = {plan['search'] + 3: [('/api/pause', None)]}
        self.work()
        self.assertEqual((job['status'], job['total'], job['projected'], job['open_total']), ('paused', 1000, 1000, True))
        job = self.continued(job)
        table = job['tactical_report']
        self.assertEqual((job['status'], job['completed'], job['total'], job['projected'], job['open_total'], job['eta_seconds']),
                         ('complete', early, early, early, False, 0))
        self.assertEqual((table['proof']['look'], table['proof']['early'], table['result']['verdict']), (1, 'clear', 'better'))
        self.assertEqual(len(self.matches(job)), len(set(self.matches(job))))
        # Finished is finished, until the rest is asked for.
        self.assertIn('已经完成', self.post('/api/resume', {'id': job['id'], 'workers': 1}, 400)['error'])
        offered = table['result']['offer']
        self.assertEqual((offered['kind'], offered['matches']), ('rest', 1000 - early))
        for wrong in ('proof', 'search', 'again_rest', 'other'):
            self.post('/api/jobs/best-more', {'id': job['id'], 'kind': wrong, 'workers': 1}, 400)
        self.post('/api/jobs/best-more', {'id': job['id'], 'kind': 'rest', 'workers': 1}, 202)
        self.stops = {len(self.played) + 20: [('/api/pause', None)]}
        self.work()
        self.assertEqual((job['status'], job['completed'], job['total'], job['open_total']), ('paused', early + 20, 1000, False))
        job = self.continued(job)
        self.assertEqual((job['status'], job['completed'], job['total']), ('complete', 1000, 1000))
        self.assertEqual((job['tactical_report']['proof']['look'], job['tactical_report']['result']['offer']), (4, None))
        self.post('/api/jobs/best-more', {'id': job['id'], 'kind': 'rest', 'workers': 1}, 400)

    def test_the_rest_cancelled_while_it_waits_leaves_the_experiment_complete(self):
        job = self.search()
        self.work()
        record = job['_dir']/'provenance.json'

        def state(job):
            return [copy.deepcopy(job[key]) for key in ('status', 'completed', 'total', 'tactical_screen', 'finished')] + [self.figures(job), json.loads(record.read_text(encoding='utf8'))]
        before = state(job)
        self.assertEqual(before[0], 'complete')
        for restart in (False, True):
            self.post('/api/jobs/best-more', {'id': job['id'], 'kind': 'rest', 'workers': 1}, 202)
            if restart:
                self.start()
                job = app.JOBS[job['id']]
            self.assertEqual((job['status'], job['tactical_screen']['more']), ('queued', ['rest']))
            self.post('/api/cancel', {'id': job['id']})
            self.assertEqual(state(job), before)
            self.assertEqual(self.get('/api/queue')['experiments'], [])
        self.start()
        job = app.JOBS[job['id']]
        self.assertEqual(state(job), before)
        # The rest is still on offer, and once a match of it is played a cancel counts as one.
        self.post('/api/jobs/best-more', {'id': job['id'], 'kind': 'rest', 'workers': 1}, 202)
        self.stops = {len(self.played) + 20: [('/api/cancel', None)]}
        self.work()
        self.assertEqual((job['status'], job['completed']), ('cancelled', before[1] + 20))

    def test_the_rest_cancelled_before_its_first_match_leaves_the_experiment_complete(self):
        job = self.search()
        self.work()
        record, index_files = job['_dir']/'provenance.json', app.best_mode.index_files

        def state(job):
            keys = [key for key in job if not key.startswith('_') and key not in ('runs', 'session_diagnostics', 'pausable', 'started', 'validated_runs')]
            return json.loads(json.dumps({key: job[key] for key in keys})), json.loads(record.read_text(encoding='utf8'))
        before, played = state(job), len(self.played)
        for path in ('/api/cancel', '/api/pause'):
            def stop(*args):
                self.post(path, {'id': job['id']})
                return index_files(*args)
            self.post('/api/jobs/best-more', {'id': job['id'], 'kind': 'rest', 'workers': 1}, 202)
            with patch.object(app.best_mode, 'index_files', stop):
                self.work()
            if path == '/api/pause':
                # Paused, the request stays; given up after a restart, the experiment is as it was.
                self.assertEqual((job['status'], job['tactical_screen']['more']), ('paused', ['rest']))
                self.start()
                job = app.JOBS[job['id']]
                self.post('/api/cancel', {'id': job['id']})
            now = state(job)
            self.assertEqual({key for key in before[0].keys() | now[0].keys() if before[0].get(key) != now[0].get(key)}, set())
            self.assertEqual(now[1], before[1])
        self.assertEqual(len(self.played), played)

    def test_paused_at_any_point_it_ends_with_the_same_matches_and_figures(self):
        whole = self.search()
        self.work()
        plan = whole['tactical_screen']['plan']
        ends = plan['search'] + plan['looks'][0]
        self.assertEqual(whole['completed'], ends)
        # In the proof, and after the last match, just before the look is judged.
        for at in (ends - 7, ends):
            job = self.search()
            self.stops = {len(self.played) + at: [('/api/pause', None)]}
            self.work()
            if at < ends:
                self.assertEqual((job['status'], job['completed']), ('paused', at))
            if job['status'] == 'paused':
                job = self.continued(job)
            self.assertEqual((job['status'], job['total']), ('complete', ends))
            self.assertEqual(self.matches(job), self.matches(app.JOBS[whole['id']]))
            self.assertEqual(self.figures(job), self.figures(app.JOBS[whole['id']]))

    def test_an_experiment_from_before_the_rule_plays_its_whole_plan(self):
        make = best.make_plan

        def before(settings, valid=None):
            plan = make(settings, valid)
            del plan['stop']
            return plan
        with patch.object(best, 'make_plan', before):
            job = self.search()
        self.assertNotIn('stop', job['tactical_screen']['plan'])
        self.assertFalse(job['open_total'])
        plan = job['tactical_screen']['plan']
        self.stops = {plan['search'] + plan['looks'][1] + 5: [('/api/pause', None)]}
        self.work()
        # It is clear already, and goes on all the same.
        self.assertEqual((job['status'], job['tactical_report']['proof']['verdict'], job['total']), ('paused', 'better', 1000))
        job = self.continued(job)
        self.assertEqual((job['status'], job['completed'], job['total'], job['open_total']), ('complete', 1000, 1000, False))
        self.assertEqual((job['tactical_report']['proof']['look'], job['tactical_report']['result']['offer']), (4, None))
        self.post('/api/jobs/best-more', {'id': job['id'], 'kind': 'rest', 'workers': 1}, 400)


if __name__ == '__main__':
    unittest.main()
