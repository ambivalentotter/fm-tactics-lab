"""A queued job starts, says why it cannot, or can be cancelled: it never just sits there."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from server_inputs import app



def job(**more):
    return dict({'id': 'q1', 'status': 'queued', 'workers': 2, 'completed': 0, 'total': 4, 'runs': [], 'failures': [],
                 '_dir': Path(tempfile.mkdtemp()), '_cancel': False}, **more)


class QueuedJobTests(unittest.TestCase):
    def test_a_start_that_fails_ends_the_job_with_the_reason(self):
        queued = job()
        with patch.object(app, 'persist'), patch.object(app, 'native_host', side_effect=OSError('host file is in use')):
            app.execute(queued, [], [])
        self.assertEqual(queued['status'], 'error')
        self.assertEqual(queued['error'], '比赛引擎未能启动：host file is in use')
        self.assertNotIn('_picked', queued)

    def test_cancel_ends_a_job_the_worker_has_not_reached(self):
        queued = job()
        with patch.object(app, 'persist'):
            self.assertTrue(app.cancel_waiting(queued))
            self.assertEqual(queued['status'], 'cancelled')
            # If its turn comes all the same, nothing is played.
            with patch.object(app, 'native_host', side_effect=AssertionError('must not start')):
                app.execute(queued, [], [])
            self.assertEqual(queued['status'], 'cancelled')
            # Queued again afterwards, the new task is the one that runs.
            queued.update(status='queued')
            with patch.object(app, 'native_host', side_effect=OSError('reached')):
                app.execute(queued, [], [])
            self.assertEqual(queued['error'], '比赛引擎未能启动：reached')

    def test_a_job_the_worker_has_reached_is_cancelled_by_its_own_checks(self):
        queued = job()
        self.assertTrue(app.picked_up(queued))
        with patch.object(app, 'persist'):
            self.assertFalse(app.cancel_waiting(queued))
        self.assertEqual(queued['status'], 'queued')
        app.released(queued)

    def test_a_job_queued_behind_another_says_that_it_waits(self):
        first, second, third = job(id='a'), job(id='b'), job(id='c')
        with patch.dict(app.POOL.playing, {'a': first}):
            app.waiting_stage(second)
        self.assertEqual(second['stage'], '在队列中等待')
        app.waiting_stage(third)
        self.assertNotIn('stage', third)


if __name__ == '__main__':
    unittest.main()
