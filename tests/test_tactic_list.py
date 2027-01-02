"""The tactic list on disk: there again after the program is closed and opened, and safe to write."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from server_inputs import ROOT, app


def rows(count):
    team = app.DEFAULT['teams'][0]
    tactic = {key: team[key] for key in ('mentality', 'instructions', 'native_extra_team_bits', 'phases')}
    return [dict(id=f'id{number}', name=f'Tactic “{number}” 战术', below=number % 3 == 0, test=number % 2 == 0, opponent=number % 5 == 0,
                 weight=1 + number % 4, tactic={'tactic_name': str(number), **tactic}) for number in range(count)]


def without_labels(answer):
    """An answer without the words beside the names, which have tests of their own; every tactic has some."""
    answer = dict(answer)
    labels = answer.pop('labels', {})
    for row in answer.get('rows') or []:
        assert labels[row['id']]['name'] == row['name']
    return answer


class OnDisk(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name)/'tactic-list.json'
        patcher = patch.object(app, 'TACTIC_LIST', self.file)
        patcher.start()
        self.addCleanup(patcher.stop)

    def post(self, data, status=200):
        value, code, _ = app.TacticsApi('/api/tactic-list').post(data)
        self.assertEqual(code, status, value)
        return value

    def get(self):
        return without_labels(app.TacticsApi('/api/tactic-list').get()[0])

    def test_a_list_reads_back_as_it_was_saved(self):
        self.assertEqual(self.get(), {'rows': None})
        for made in (rows(30), rows(3), []):
            self.post({'rows': made})
            self.assertEqual(self.get(), {'rows': made, 'findings': {}})
        self.assertEqual([entry.name for entry in self.file.parent.iterdir()], [self.file.name])

    def test_a_save_that_fails_leaves_the_list_as_it_was(self):
        self.post({'rows': rows(3)})
        with patch('desktop_storage.os.replace', side_effect=OSError('full')):
            self.post({'rows': rows(4)}, 500)
        for wrong in ({}, {'rows': None}, {'rows': [1]}, {'rows': [{'name': 'x'}]}):
            self.post(wrong, 400)
        self.assertEqual(self.get(), {'rows': rows(3), 'findings': {}})

    def test_a_tactic_that_breaks_the_rules_is_kept_and_named(self):
        made = rows(3)
        made[1]['tactic'] = json.loads(json.dumps(made[1]['tactic']))
        made[1]['tactic']['phases'][0][5]['position'] = 'GK'
        found = self.post({'rows': made})['findings']
        self.assertEqual(list(found), ['id1'])
        self.assertTrue(all(isinstance(text, str) and text for text in found['id1']))
        self.assertEqual(self.get(), {'rows': made, 'findings': found})

    def test_a_damaged_file_is_kept_aside(self):
        self.file.write_text('{"rows": [', encoding='utf8')
        self.assertEqual(self.get(), {'rows': None, 'damaged': True})
        self.post({'rows': rows(1)})
        self.assertEqual(self.file.with_name('tactic-list.damaged.json').read_text(encoding='utf8'), '{"rows": [')

    def test_five_hundred_tactics_fit_in_one_request(self):
        size = len(json.dumps({'rows': rows(500)}).encode('utf8'))
        self.assertLess(size, app.request_size_limit('/api/tactic-list'))


class Restart(unittest.TestCase):
    """The desktop program's own way: a service that answers over its pipes, stopped by closing them."""

    def service(self, data, *requests):
        environment = {**os.environ, 'FM27_DESKTOP_DATA': data, 'PYTHONPATH': os.pathsep.join(filter(None, [str(ROOT/'src'), os.environ.get('PYTHONPATH')]))}
        process = subprocess.Popen([sys.executable, '-B', '-X', 'utf8', str(ROOT/'src/fm27_tactics_server.py'), '--stdio'], env=environment,
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        try:
            self.assertEqual(json.loads(process.stdout.readline())['ready'], 1)
            answers = []
            for number, (method, body) in enumerate(requests):
                frame = {'id': number, 'method': method, 'target': '/api/tactic-list', **({'body': json.dumps(body)} if body else {})}
                process.stdin.write(json.dumps(frame).encode('utf8') + b'\n')
                process.stdin.flush()
                answers.append(without_labels(json.loads(process.stdout.readline())['data']))
            return answers
        finally:
            process.stdin.close()
            process.wait(30)
            process.stdout.close()

    def test_the_list_is_there_after_closing_and_opening(self):
        made = rows(200)
        with tempfile.TemporaryDirectory() as data:
            self.assertEqual(self.service(data, ('GET', None), ('POST', {'rows': made})), [{'rows': None}, {'saved': 200, 'findings': {}}])
            self.assertEqual(self.service(data, ('GET', None)), [{'rows': made, 'findings': {}}])
            # An update replaces the program, not the data folder; this is the file it finds.
            self.assertEqual(json.loads((Path(data)/'tactic-list.json').read_text(encoding='utf8')), {'version': 1, 'rows': made})


if __name__ == '__main__':
    unittest.main()
