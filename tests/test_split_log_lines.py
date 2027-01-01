"""Rows of a match log that the host's crash handler interrupted with a row of its own."""
import json
from pathlib import Path
import tempfile
import unittest

import source_path  # noqa: F401  (src and a place for the engine, which no test starts)
from desktop_warm_batch import read_rows

A, B = '{"event":"a","v":1}\n', '{"event":"b","v":2}\n'
FAULT = '{"event":"exception","code":"0x80000004"}'


class SplitLineTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)/'match.jsonl'

    def read(self, text, **options):
        self.path.write_text(text, encoding='utf8', newline='')
        return read_rows(self.path, **options)

    def events(self, text, **options):
        return [row['event'] for row in self.read(text, **options)]

    def refused(self, text, **options):
        """The error is the one of the line as it stands in the file."""
        with self.assertRaises(json.JSONDecodeError) as caught:
            self.read(text, **options)
        return caught.exception

    def test_a_whole_file_reads_as_before(self):
        mended = []
        self.assertEqual(self.read(A+'\n'+FAULT+'\n'+B, mended=mended),
                         [json.loads(line) for line in (A, FAULT, B)])
        self.assertEqual(mended, [])

    def test_both_rows_of_a_split_line_are_read(self):
        for end in ('\n', '\r\n'):
            mended = []
            rows = self.read(A+'{"event":"state","players":[{"slot":0}'+FAULT+end+',{"slot":1}]}'+end+B, mended=mended)
            self.assertEqual([row['event'] for row in rows], ['a', 'exception', 'state', 'b'])
            self.assertEqual(rows[2]['players'], [{'slot': 0}, {'slot': 1}])
            self.assertEqual(mended, [rows[2]])

    def test_several_exceptions_and_text_behind_one(self):
        two = ['exception', 'exception', 'state', 'b']
        self.assertEqual(self.events('{"event":"state","v":[1'+FAULT+'\n,2'+FAULT+'\n,3]}\n'+B), two)
        self.assertEqual(self.events('{"event":"state","v":[1'+FAULT+'\n'+FAULT+'\n,3]}\n'+B), two)
        self.assertEqual(self.events('{"event":"state","v":[1'+FAULT+FAULT+'\n,3]}\n'+B), two)
        self.assertEqual(self.events('{"event":"state","v":[1'+FAULT+',3]}\n'+B), two[1:])

    def test_missing_text_is_refused_with_the_first_error(self):
        whole = self.refused('{"event":"state","v":[1'+FAULT+'\n'+B+A)
        self.assertEqual((whole.lineno, whole.doc[:16]), (1, '{"event":"state"'))
        self.refused('{"event":"state","v":[1\n,2]}\n')                     # no exception row
        self.refused('{"event":"state","v":[1{"event":"exception","co\n,2]}\n')  # which is itself cut
        self.refused('{"v":[1'+FAULT+'\n,2]}\n')                            # not a row of the log
        self.refused('[1'+FAULT+'\n,2]\n')
        self.refused('{"event":"state","v":[1'+FAULT+'\n,2\n,3]}\n')         # split once more, without a reason

    def test_a_file_that_is_still_being_written(self):
        start = A+'{"event":"state","v":[1'+FAULT
        self.assertEqual(self.events(start, live=True), ['a'])
        for end in ('\n', '\n,2', '\n,2]}', '\n'+FAULT[:15]):
            with self.subTest(end=end):
                self.assertEqual(self.events(start+end, live=True), ['a', 'exception'])
        for end in ('\n', '\n,2'):
            self.refused(start+end)
        self.assertEqual(self.events(start+'\n,2]}\n', live=True), ['a', 'exception', 'state'])


if __name__ == '__main__':
    unittest.main()
