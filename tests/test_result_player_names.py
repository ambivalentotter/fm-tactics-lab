"""Names of an experiment's players: one reading of the save for all of its clubs."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
import desktop_player_display as display

DATA = {'source_sha256': 'aa', 'clubs': [{'uid': 1}, {'uid': 2}], 'league_clubs': {str(uid): {} for uid in (1, 2, 11, 12, 13)}}


def rows(club):
    return {str(club*10+n): {'raw': f'P{club}.{n}', 'club': club, 'zh': f'球员{club}{n}'} for n in range(2)}


class NameTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)/'save'
        self.folder.mkdir()
        self.directory = Path(temporary.name)/'experiment'
        self.directory.mkdir()
        self.lib = SimpleNamespace(folder=lambda key: self.folder, index_data=lambda folder: DATA,
                                   _source=lambda key, folder, data: {'source': 'save.fm'})
        self.asked = []
        self.broken = set()
        self.fault = None
        for name, value in (('subprocess.run', self.process), ('_lang_db_path', lambda root: None)):
            change = patch.object(display.subprocess, 'run', value) if '.' in name else patch.object(display, name, value)
            change.start()
            self.addCleanup(change.stop)

    def process(self, command, **options):
        """The reading process: what it stores for the clubs it is asked for."""
        self.assertEqual(options['timeout'], 180)
        slots = [int(slot) if slot else None for slot in command[-1].split(',')]
        self.asked.append(slots)
        if self.fault:
            raise self.fault
        done = [slot for slot in slots if slot not in self.broken]
        for slot in done:
            display.store(self.folder, display.label_stamp(DATA, None), slot, {**rows(1), **rows(2)} if slot is None else rows(slot))
        return SimpleNamespace(returncode=0 if done else 1)

    def experiment(self, *clubs):
        (self.directory/'provenance.json').write_text(json.dumps({'save_source': {'id': 'save'}}))
        for index, club in enumerate(clubs):
            def team(uid):
                return {'roster_source': {'club_uid': uid}, 'roster_size': 1,
                        'players': [{'name': f'P{uid}.{n}', 'source_uid': uid*10+n, 'native_id': 500+n} for n in range(2)]}
            (self.directory/f'B_{index}_H.json').write_text(json.dumps({'teams': [team(1), team(club)]}))
        return [f'B_{index}_H' for index in range(len(clubs))]

    def names(self, variants):
        return display.result_labels(self.lib, self.directory, variants)

    def test_one_reading_serves_every_club_and_is_kept(self):
        variants = self.experiment(2, 11, 12, 13)
        value = self.names(variants)
        self.assertEqual(self.asked, [[None, 11, 12, 13]])
        # Only the players of the match squad, by the number the match uses.
        self.assertEqual(value['B_1_H'], [{'500': ['P1.0', '球员10']}, {'500': ['P11.0', '球员110']}])
        self.assertTrue((self.directory/'result_player_names.json').exists())
        self.assertEqual(self.names(variants), value)
        self.assertEqual(len(self.asked), 1)

    def test_an_unknown_club_is_left_out_and_not_kept_as_finished(self):
        variants = self.experiment(11, 99, 12)
        value = self.names(variants)
        self.assertEqual([bool(value[name][1]) for name in variants], [True, False, True])
        self.assertFalse((self.directory/'result_player_names.json').exists())

    def test_a_club_without_a_result_is_left_out_and_asked_for_again(self):
        variants = self.experiment(11, 12)
        self.broken = {12}
        value = self.names(variants)
        self.assertEqual([bool(value[name][1]) for name in variants], [True, False])
        self.assertFalse((self.directory/'result_player_names.json').exists())
        self.broken = set()
        self.assertTrue(self.names(variants)['B_1_H'][1])
        self.assertEqual(self.asked, [[None, 11, 12], [12]])

    def test_a_reading_that_fails_is_not_tried_club_by_club(self):
        variants = self.experiment(11, 12, 13)
        for fault in (subprocess.TimeoutExpired('python', 180), OSError('not found')):
            self.asked.clear()
            self.fault = fault
            self.assertEqual(self.names(variants)['B_0_H'], [{}, {}])
            self.assertEqual(len(self.asked), 1)
            with self.assertRaisesRegex(ValueError, '暂时无法读取'):
                display.current_rows(self.lib, 'save', club=11)
        self.assertFalse((self.directory/'result_player_names.json').exists())

    def test_a_single_club_uses_the_same_way(self):
        self.assertEqual(display.current_rows(self.lib, 'save', club=2), {**rows(1), **rows(2)})
        self.assertEqual(display.current_rows(self.lib, 'save', club=11), rows(11))
        display.current_rows(self.lib, 'save', club=11)
        self.assertEqual(self.asked, [[None], [11]])
        display.current_rows(self.lib, 'save', club=11, force=True)
        self.assertEqual(self.asked[-1], [11])
        for club in (99, '11', True):
            with self.assertRaisesRegex(ValueError, '请选择当前存档球队'):
                display.current_rows(self.lib, 'save', club=club)
        # A file of another version of the save is not taken for the result.
        (self.folder/'player_display_12.json').write_text('{"stamp": [], "rows": {"1": {}}}')
        self.broken = {12}
        with self.assertRaises(ValueError):
            display.current_rows(self.lib, 'save', club=12)

    def test_the_reading_process_keeps_the_clubs_it_can_read(self):
        source = self.folder/'save.fm'
        source.write_bytes(b'save')
        data = {**DATA, 'source_sha256': display.hashlib.sha256(b'save').hexdigest()}
        calls = []

        def generate(source, data, lang, club=None):
            calls.append(club)
            if club and 12 in club:
                raise KeyError('damaged club')
            return {uid: row for one in (club or (1, 2)) for uid, row in rows(one).items()}
        with patch.object(display, 'generate', generate), patch.object(display.traceback, 'print_exc'):
            self.assertEqual(display.read_save(self.folder, source, data, None, [None, 11, 12, 13]), 3)
            self.assertEqual(calls, [None, [11, 12, 13], [11], [12], [13]])
            self.assertEqual(json.loads((self.folder/'player_display_13.json').read_text('utf8'))['rows'], rows(13))
            self.assertFalse((self.folder/'player_display_12.json').exists())
            calls.clear()
            source.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, '存档已更新'):
                display.read_save(self.folder, source, data, None, [11, 12])
            self.assertEqual(calls, [])


if __name__ == '__main__':
    unittest.main()
