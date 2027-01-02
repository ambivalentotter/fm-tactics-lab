"""The words that tell tactics of one name apart, on made-up tactics and made-up experiments."""
import copy
import json
import re
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from server_inputs import app, scenario
import desktop_combined_results as combined
import desktop_names as names
import desktop_tactic_words as words

WIDE, TEMPO = {value: text[1] for value, text in words.TEAM[1].items()}, words.TEAM[9]


def tactic(**changed):
    """The program's own first tactic; ``team_1=value`` changes an instruction, ``cell_0_3={...}`` a place."""
    team = copy.deepcopy(app.DEFAULT['teams'][0])
    for key, value in changed.items():
        kind, *at = key.split('_')
        if kind == 'team':
            team['instructions'][at[0]] = value
        elif kind == 'cell':
            team['phases'][int(at[0])][int(at[1])].update(value)
        else:
            team[key] = value
    return team


def other(group, count=1):
    """A value of a team instruction that the program's own tactic does not have."""
    now = tactic()['instructions'].get(str(group))
    return [value for value in words.TEAM[group] if value != now][count - 1]


def item(key, name='Press', what=None, since=0, start=None, **more):
    return {'id': key, 'name': name, 'content': names.content(what or tactic()), 'since': since, 'start': start, **more}


class WordsTests(unittest.TestCase):
    def test_equal_content_is_no_change(self):
        renamed = tactic(tactic_name='another name')
        self.assertEqual(names.content(renamed), names.content(tactic()))
        self.assertEqual(names.changes(names.content(tactic()), names.content(renamed)), [])

    def test_every_change_has_words_in_both_languages(self):
        for changed in ({'mentality': 1 if tactic()['mentality'] != 1 else 2}, {'team_1': other(1)}, {'team_9': other(9)},
                        {'cell_0_3': {'position': 'WBR'}}, {'cell_0_1': {'target_position': 64}}):
            found = names.changes(names.content(tactic()), names.content(tactic(**changed)))
            self.assertTrue(found, changed)
            for change in found:
                english, chinese = words.describe(change, 'en'), words.describe(change, 'zh')
                self.assertNotRegex(english, r'[\u4e00-\u9fff]|None|undefined')
                self.assertRegex(chinese, r'[\u4e00-\u9fff]|\d-\d')

    def test_short_words_fit_a_table_and_count_the_rest(self):
        changed = tactic(**{f'team_{group}': other(group) for group in (1, 9, 8, 4, 24, 11)})
        found = names.changes(names.content(tactic()), names.content(changed))
        text = names.short(found)
        for language, size in words.SHORT.items():
            written, more = re.fullmatch(r'(.*?)(?: \+(\d+))?', text[language]).groups()
            self.assertLessEqual(len(written), size)
            self.assertEqual(len(re.split(', |，', written)) + int(more or 0), len(found))

    def test_short_english_role_names_are_those_of_the_page(self):
        shown = (Path(app.__file__).parent / 'tactics_ui/i18n-en.js').read_text(encoding='utf8')
        for role in {cell['role'] for cells in tactic()['phases'] for cell in cells}:
            english = words.english_role(role)
            self.assertTrue(f'"{english}"' in shown or f"'{english}'" in shown, (role, english))


class AssignTests(unittest.TestCase):
    def test_the_first_keeps_the_name_and_the_others_say_what_differs(self):
        found = names.assign([item('b', what=tactic(team_1=other(1)), since=2), item('a', since=1), item('c', name='Alone', since=3)])
        self.assertEqual((found['a']['en'], found['a']['zh'], found['c']['en']), ('', '', ''))
        self.assertEqual(found['b']['en'], WIDE[other(1)])
        self.assertEqual(names.text(found['b']), f'Press · {WIDE[other(1)]}')
        self.assertEqual(names.text(found['a'], 'zh'), 'Press')

    def test_one_tactic_played_twice_is_one_tactic(self):
        found = names.assign([item('a', since=1), item('a', since=5)])
        self.assertEqual(list(found), ['a'])
        self.assertEqual(found['a']['en'], '')

    def test_every_name_is_unique(self):
        groups = (1, 9, 8, 4, 24, 11)
        played = [item('a', since=1)]
        for first in groups:
            for second in groups:
                changed = {f'team_{first}': other(first), f'team_{second}': other(second)}
                key = names.mark(names.content(tactic(**changed)))
                played.append(item(key, what=tactic(**changed), since=2 + len(played)))
        found = names.assign(played)
        for language in ('en', 'zh'):
            given = [re.sub(r' \+\d+$', '', label[language]) for label in found.values()]
            self.assertEqual(len(given), len(set(given)))
            self.assertFalse([text for text in given if re.search(r'20\d\d', text)])

    def test_names_stay_when_tactics_come(self):
        first = [item('a', since=5), item('b', what=tactic(team_1=other(1)), since=6)]
        before = names.assign(first)
        # One that is older than all the others, and one that changes the same and more.
        more = first + [item('old', what=tactic(team_9=other(9)), since=1), item('c', what=tactic(team_1=other(1), team_9=other(9)), since=7)]
        after = names.assign(more, before)
        self.assertEqual([after[key] for key in 'ab'], [before[key] for key in 'ab'])
        self.assertEqual(len({label['en'] for label in after.values()}), 4)

    def test_a_found_tactic_names_its_original(self):
        found = names.assign([item('a', since=1), item('f', name='Find best tactic #01', what=tactic(team_1=other(1)), since=2, start='a')])
        self.assertEqual(found['f']['en'], f'from Press: {WIDE[other(1)]}')
        self.assertTrue(found['f']['zh'].startswith('源自 Press：'))

    def test_a_search_says_its_start_unless_its_name_does(self):
        one, two = tactic(team_1=other(1)), tactic(team_1=other(1), mentality=1)
        found = names.assign([item('a', name='Press v2', since=1), item('b', name='Optimizer-Press v2-01', what=one, since=2, start='a', start_name='Press v2'),
                              item('c', name='Optimizer-Press v2-02', what=two, since=3, start='b', start_name='Optimizer-Press v2-01'),
                              item('b', name='Find best tactic #01', what=one, since=4)])
        self.assertNotIn('from', found['b']['en'])
        self.assertTrue(found['c']['en_full'].startswith('from Optimizer-Press v2-01: '), found['c'])
        # An experiment that still has the name an earlier version gave it says the present one.
        self.assertEqual(found['b']['also']['Find best tactic #01']['en'], 'Optimizer-Press v2-01')

    def test_another_duty_sets_nothing_apart(self):
        first, second = tactic(), tactic()
        first['phases'][0][3]['duty'], second['phases'][0][3]['duty'] = '2097152', '4194304'
        self.assertEqual(names.changes(names.content(first), names.content(second)), [])

    def test_a_duty_that_is_missing_sets_nothing_apart(self):
        old = tactic()
        for cells in old['phases']:
            for cell in cells:
                cell['duty'] = '0'
        found = names.assign([item('a', since=1), item('b', what=old, since=2)])
        self.assertEqual((found['a']['en'], found['b']['en']), ('', ''))

    def test_the_date_is_the_last_resort(self):
        unknown = {**item('b', since='20270101_120000'), 'content': None}
        self.assertEqual(names.assign([item('a', since=1), unknown])['b']['en'], '1 Jan 2027')
        again = {**unknown, 'id': 'c'}
        self.assertEqual(names.assign([item('a', since=1), unknown, again])['c']['en'], '1 Jan 2027 12:00')

    def test_a_tactic_of_two_names_has_words_for_each(self):
        changed = tactic(team_1=other(1))
        found = names.assign([item('a', since=1), item('b', name='Mine', what=changed, since=2), item('b', what=changed, since=3)])
        self.assertEqual(found['b']['name'], 'Mine')
        self.assertEqual(names.of(found['b'], 'Mine')['en'], '')
        self.assertEqual(names.of(found['b'], 'Press')['en'], WIDE[other(1)])


class DataFolderTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.runs = Path(folder.name) / 'runs'
        self.runs.mkdir()
        self.jobs = {}
        for name, value in (('RUNS', self.runs), ('JOBS', self.jobs), ('LOCK', threading.RLock())):
            patcher = patch.object(app, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def experiment(self, key, *played):
        """A tactic comparison of some tactics, as the program stores it."""
        folder = self.runs / key
        folder.mkdir()
        schedule = {}
        for group, team in zip('AB', played):
            match = scenario()
            match['teams'][0].update({part: copy.deepcopy(team[part]) for part in ('mentality', 'instructions', 'phases', 'native_extra_team_bits') if part in team})
            match['teams'][0]['tactic_name'] = 'Press'
            (folder / f'{group}.json').write_text(json.dumps(match), encoding='utf8')
            schedule[group] = {'group': group, 'tested_side': 0, 'opponent': 'Wall'}
        self.jobs[key] = {'id': key, 'name': key, 'status': 'complete', 'created': key, '_dir': folder, 'schedule': schedule}

    def answer(self):
        for _ in range(200):
            found = names.request(app, {})
            if not found['more']:
                return found
            time.sleep(.05)
        self.fail('never ready')

    def test_groups_of_experiments_have_labels(self):
        changed = tactic(team_1=other(1))
        self.experiment('20270101_100000', tactic(), changed)
        found = self.answer()
        groups = found['jobs']['20270101_100000']
        self.assertEqual(found['labels'][groups['A']]['en'], '')
        self.assertEqual(found['labels'][groups['B']]['en'], WIDE[other(1)])
        # The record of a tactic knows it under the same fingerprint.
        match = json.loads((self.runs / '20270101_100000/B.json').read_text(encoding='utf8'))
        self.assertEqual(groups['B'], combined.fingerprint(app, match, [])[0]['tactic'])

    def test_opposition_instructions_make_another_tactic(self):
        self.experiment('20270101_100000', tactic(), tactic())
        file = self.runs / '20270101_100000/B.json'
        match = json.loads(file.read_text(encoding='utf8'))
        place, row = next(iter(match['teams'][0]['opposition']['positions'].items()))
        option = next(key for key, value in row.items() if type(value) is int)
        row[option] += 1
        file.write_text(json.dumps(match), encoding='utf8')
        found = self.answer()
        groups = found['jobs']['20270101_100000']
        self.assertEqual(found['labels'][groups['A']]['en'], '')
        self.assertEqual(found['labels'][groups['B']]['en'], 'own opposition instructions')

    def test_a_manual_lab_has_a_list_for_its_report(self):
        self.experiment('20270101_100000', tactic())
        self.jobs['20270101_100000']['tactical_report'] = [{'variant': 'A'}]
        self.assertIn('A', self.answer()['jobs']['20270101_100000'])

    def test_labels_last_and_a_list_has_them_too(self):
        changed = tactic(team_1=other(1))
        self.experiment('20270101_100000', tactic(), changed)
        before = self.answer()['labels']
        self.experiment('20261231_100000', tactic(team_9=other(9)))
        names._books.clear()  # as after a restart
        after = self.answer()['labels']
        self.assertEqual({key: after[key] for key in before}, before)
        rows = [{'id': number, 'name': 'Press', 'tactic': team} for number, team in enumerate((tactic(), changed))]
        listed = names.listed(app, rows)
        self.assertEqual([listed[str(number)]['en'] for number in range(2)], ['', WIDE[other(1)]])


if __name__ == '__main__':
    unittest.main()
