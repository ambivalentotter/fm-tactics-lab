"""Reading tactic files: several at once, each file once, and alone when something else needs the importer."""
import base64
import copy
import threading
import unittest
from unittest.mock import patch

from server_inputs import app, scenario
import desktop_fmf_reader as reader

WAIT = 20  # only reached when something is broken


def file(number):
    return base64.b64encode(bytes.fromhex('0201666d662e') + number.to_bytes(4, 'big') + app.os.urandom(4) + bytes(30)).decode()


def answer(name='Made up', mentality=4):
    """What the game's reader says about the sample tactic."""
    team = app.DEFAULT['teams'][0]
    bits = int(team['native_extra_team_bits'])
    for group in app.GROUPS.values():
        bits |= next((1 << option['native_bit'] for option in group['options']
                      if option['id'] == team['instructions'][str(group['id'])] and option['native_bit']), 0)
    phases = [[dict(position=app.POSITIONS[cell['position']]['mask'],
                    role_flags=str(int(app.ROLES[cell['role']]['flags']) | int(cell['duty'])), pi_flags='0',
                    target_player=255, target_position=0) for cell in cells] for cells in team['phases']]
    return {'parsed': dict(accepted=True, stream_error=False, consumed=1, size=1, mentality=mentality, mapping=[255] * 11,
                           team_bits=bits.to_bytes(16, 'little').hex(), phases=phases),
            'decoded': dict(name_utf8_hex=name.encode().hex()), 'routine': None}


class Reading(unittest.TestCase):
    def post(self, path, data, status=200):
        value, code, _ = app.TacticsApi(path).post(data)
        self.assertEqual(code, status, value)
        return value

    def setUp(self):
        for target, value in ((app.desktop_engine, 'require_available'),):
            patcher = patch.object(target, value, lambda *_: None)
            patcher.start()
            self.addCleanup(patcher.stop)

    def together(self, jobs):
        """Run the calls at the same time; returns their results in order."""
        results = [None] * len(jobs)

        def call(index):
            try:
                results[index] = jobs[index]()
            except Exception as error:
                results[index] = error
        threads = [threading.Thread(target=call, args=(index,)) for index in range(len(jobs))]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(WAIT)
            self.assertFalse(thread.is_alive())
        return results

    def test_a_file_is_read_once_whoever_asks(self):
        data, reads = file(1), []
        with patch.object(app, 'read_fmf', lambda payload: reads.append(payload) or answer('Turn', 5)):
            first = self.post('/api/tactics/read', {'file_base64': data, 'name': 'My file'})
            self.assertEqual((first['entry']['name'], first['entry']['tactic']['tactic_name'], first['entry']['tactic']['mentality']),
                             ('My file', 'Turn', 5))
            same = self.together([lambda: self.post('/api/tactics/read', {'file_base64': data, 'name': 'My file'})] * 3)
            self.assertEqual(same, [first] * 3)
            other = self.post('/api/import-fmf', {'side': 1, 'scenario': scenario(), 'file_base64': data})
            self.assertEqual(other['scenario']['teams'][1]['phases'], first['entry']['tactic']['phases'])
            pool = self.post('/api/pool/import-fmf', {'scenario': scenario(), 'file_base64': data, 'name': 'Mix'})
            self.assertEqual(pool['entry']['tactic']['phases'], first['entry']['tactic']['phases'])
            self.assertEqual(len(reads), 1)
            # Two requests at the same moment for a new file.
            fresh = file(2)
            self.together([lambda: self.post('/api/tactics/read', {'file_base64': fresh})] * 4)
            self.assertEqual(len(reads), 2)
            # A check after an export always asks the game.
            app.import_fmf({'side': 0, 'scenario': scenario(), 'file_base64': data}, fresh=True)
            self.assertEqual(len(reads), 3)

    def test_another_engine_reads_again(self):
        data, reads = file(3), []
        with patch.object(app, 'read_fmf', lambda payload: reads.append(payload) or answer()):
            for build in ('one', 'two', 'one'):
                with patch.object(app, 'ENGINE_COMPATIBILITY', {**app.ENGINE_COMPATIBILITY, 'resource_fingerprint': build}):
                    self.post('/api/tactics/read', {'file_base64': data})
            self.assertEqual(len(reads), 2)
            with patch.object(app, 'ENGINE_DLL_SHA256', 'another'):
                self.post('/api/tactics/read', {'file_base64': data})
            self.assertEqual(len(reads), 3)

    def test_a_bad_file_harms_nobody_and_is_not_kept(self):
        good, bad, calls = [file(10 + n) for n in range(4)], file(20), []

        def read(payload):
            calls.append(payload)
            if base64.b64encode(payload).decode() == bad:
                raise ValueError('本机游戏解析器未完整接受此战术，未改动当前配置')
            return answer(str(payload[9]))
        with patch.object(app, 'read_fmf', read):
            files = [good[0], good[1], bad, good[2], good[3]]
            results = self.together([lambda data=data: app.TacticsApi('/api/tactics/read').post({'file_base64': data}) for data in files])
            self.assertEqual([status for _, status, _ in results], [200, 200, 400, 200, 200])
            self.assertEqual([value['entry']['name'] for value, status, _ in results if status == 200], ['10', '11', '12', '13'])
            self.post('/api/tactics/read', {'file_base64': bad}, 400)
        self.assertEqual(len(calls), 6)

    def test_a_damaged_record_is_read_again(self):
        data, reads = file(30), []
        with patch.object(app, 'read_fmf', lambda payload: reads.append(payload) or answer()):
            first = self.post('/api/tactics/read', {'file_base64': data})
            engine = f"{app.ENGINE_DLL_SHA256}/{app.ENGINE_COMPATIBILITY.get('resource_fingerprint')}"
            app.KEPT_READS.path(base64.b64decode(data), engine).write_text('{"version":1,"re', encoding='utf8')
            self.assertEqual(self.post('/api/tactics/read', {'file_base64': data}), first)
        self.assertEqual(len(reads), 2)

    def busiest(self, jobs, count=8):
        """The most readers at work at once when ``count`` files arrive together."""
        gate, state, most = threading.Condition(), [0], [0]
        limit = reader.BESIDE_MATCHES if any(job['status'] == 'running' for job in jobs.values()) else reader.AT_ONCE

        def read(payload):
            with gate:
                state[0] += 1
                most[0] = max(most[0], state[0])
                gate.notify_all()
                # Every reader waits until the allowed number has been seen once.
                gate.wait_for(lambda: most[0] >= limit, WAIT)
            with gate:
                state[0] -= 1
            return answer()
        with patch.object(app, 'read_fmf', read), patch.dict(app.JOBS, jobs, clear=True):
            self.together([lambda data=file(40 + n): self.post('/api/tactics/read', {'file_base64': data}) for n in range(count)])
        return most[0]

    def test_four_at_once_and_two_beside_matches(self):
        self.assertEqual(self.busiest({}), 4)
        self.assertEqual(self.busiest({'x': {'status': 'complete'}}), 4)
        self.assertEqual(self.busiest({'x': {'status': 'running'}}), 2)


class Lock(unittest.TestCase):
    def test_alone_means_alone_and_goes_first(self):
        lock, order, inside, go = reader.ImportLock(), [], threading.Event(), threading.Event()

        def slow():
            with lock.shared():
                inside.set()
                go.wait(WAIT)
                order.append('read')

        def alone():
            with lock:
                with lock, lock.shared():  # the holder may go on using it
                    order.append('alone')

        def later():
            with lock.shared():
                order.append('later')
        threads = [threading.Thread(target=slow)]
        threads[0].start()
        inside.wait(WAIT)
        threads.append(threading.Thread(target=alone))
        threads[1].start()
        with lock._changed:
            lock._changed.wait_for(lambda: lock._waiting, .01)
        while not lock._waiting:
            threading.Event().wait(.001)
        threads.append(threading.Thread(target=later))
        threads[2].start()
        go.set()
        for thread in threads:
            thread.join(WAIT)
        self.assertEqual(order, ['read', 'alone', 'later'])


if __name__ == '__main__':
    unittest.main()
