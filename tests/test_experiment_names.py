"""The names of experiments and of the tactics a search finds, and the new names for those of earlier versions."""
import copy
import json
import re
import unittest
from unittest.mock import patch

from server_inputs import app, scenario
import desktop_match_log
import desktop_tactic_words as words
from test_history import HistoryCase, match
import test_queue

names = app.desktop_experiment_names


def tactic(number=0):
    """Different tactics: the instruction for passing and the mentality."""
    team = copy.deepcopy(app.DEFAULT['teams'][0])
    team['mentality'] = (team['mentality'] + number) % 7 + 1
    return {key: team[key] for key in ('mentality', 'instructions', 'native_extra_team_bits', 'phases')}


class NameCase(HistoryCase):
    def setUp(self):
        super().setUp()
        patcher = patch.object(app, 'TACTIC_LIST', self.runs.parent/'tactic-list.json')
        patcher.start()
        self.addCleanup(patcher.stop)

    def list(self, *rows):
        app.TACTIC_LIST.write_text(json.dumps({'version': 1, 'rows': [
            {'id': str(number), 'name': name, 'tactic': {**made, 'tactic_name': name}} for number, (name, made) in enumerate(rows)]}), encoding='utf8')

    def called(self, name, number=0):
        with app.LOCK:
            return names.tactic_name(app, name, words.content(tactic(number)))


class TacticNames(NameCase):
    def test_versions_stay_apart(self):
        self.assertEqual([self.called('Turtle Harmonia v14.6', 1), self.called('Turtle Harmonia v15.6', 2)], ['Turtle Harmonia v14.6', 'Turtle Harmonia v15.6'])

    def test_a_long_name_keeps_what_tells_it_apart(self):
        long = ['Turtle Harmonia Extended Counter Pressing Edition v15.6 ATT', 'Turtle Harmonia Extended Counter Pressing Edition v15.6 DEF',
                'Turtle Harmonia Extended Counter Pressing Edition v14.6 ATT']
        self.list(*((name, tactic(number)) for number, name in enumerate(long)))
        found = [self.called(name, number) for number, name in enumerate(long)]
        self.assertEqual(len(set(found)), 3)
        for name, short in zip(long, found):
            self.assertLessEqual(len(short), names.ROOM)
            self.assertTrue(short.startswith('Turtle') and short.endswith(name[-9:]), short)
            self.assertEqual([names._could_be(short.replace('…', '').split(), other) for other in long], [other == name for other in long])

    def test_words_that_only_one_has_are_not_dropped(self):
        pair = ['Ajax Possession Wonderful Football Extraordinary Edition', 'Ajax Possession Wonderful Football Conservative Edition']
        short = [names.shorten(name, 30, pair) for name in pair]
        self.assertTrue('Extraordinary' in short[0] and 'Conservative' in short[1], short)

    def test_two_tactics_of_one_name_differ_in_words(self):
        self.list(('Press', tactic(0)), ('Press', tactic(1)))
        later = self.called('Press', 1)
        self.assertRegex(later, r'^Press \([a-z ]+\)$')
        self.assertEqual(self.called('Press', 0), 'Press')

    def test_a_name_once_given_stays(self):
        first = self.called('Press', 0)
        self.assertNotEqual(self.called('Press', 1), first)
        self.list(('Press', tactic(2)), ('Press', tactic(0)))
        names._books.clear()  # as after a restart
        self.assertEqual(self.called('Press', 0), first)

    def test_what_is_found_from_a_found_tactic_keeps_the_original(self):
        with app.LOCK:
            for name in ('Turtle Harmonia v15.6', 'Optimizer-Turtle Harmonia v15.6-07'):
                self.assertEqual(names.base(app, 'best', [(name, words.content(tactic(len(name))))]), 'Optimizer-Turtle Harmonia v15.6-')

    def test_words_and_brackets_stay_whole(self):
        for name in ('Optimizer-Press (very attacking)-01 With Words', 'RIDICU EQUI ( AML - AMR Wingers ) (OOP) Second Edition', 'One Two Three Four Five'):
            for room in range(8, 40):
                short = names.shorten(name, room, ['Press', 'RIDICU EQUI', 'One Two Nine'])
                self.assertEqual(short.count('('), short.count(')'), short)
                self.assertLessEqual(set(short.replace('…', '').split()), set(name.split()), short)

    def test_a_name_never_outgrows_the_list(self):
        import fm27_tactic_pool
        many = [f'Press With {"Very " * 10}Special Wonderful {word} Football v1{number}.2' for number, word in enumerate(('Left', 'Right', 'Central'))] + ['x' * 80, 'x' * 79 + 'y']
        with app.LOCK:
            found = [names.base(app, 'best', [(name, words.content(tactic(number)))]) + '123' for number, name in enumerate(many)]
        self.assertEqual(len(set(found)), len(many), found)
        for name in found:
            self.assertLessEqual(len(name), fm27_tactic_pool.MAX_NAME, name)
        self.assertTrue(all(f'v1{number}.2' in name for number, name in enumerate(found[:3])), found)

    def test_a_tactic_without_its_duties_is_the_same_one(self):
        found = words.content(tactic(1))
        names._book(app)['found'][names._mark(found)] = {'as': 'Optimizer-Press-01', 'content': found}
        played = copy.deepcopy(found)
        next(cell for cell in played['cells'][0] if cell[2] != '0')[2] = '0'
        with app.LOCK:
            self.assertEqual(names.tactic_name(app, 'Find best tactic #01', found), 'Optimizer-Press-01')
            self.assertEqual(names.tactic_name(app, 'Find best tactic #01', played), 'Optimizer-Press-01')
            self.assertEqual([names.tactic_name(app, 'Press', what) for what in (played, found)], ['Press', 'Press'])

    def test_two_long_names_share_the_room(self):
        long = ['Alpha Counter Pressing Football With Extraordinary Width v1', 'Omega Possession Football With Remarkable Patience And Width v2']
        with app.LOCK:
            pairs = [(name, words.content(tactic(number))) for number, name in enumerate(long)]
            self.assertLessEqual(len(names.base(app, 'match', pairs)), names.WHOLE)
            found = names.base(app, 'match', [('Press', words.content(tactic(3))), pairs[0]])
        self.assertTrue(found.startswith('Press v Alpha') and found.endswith('v1 #'), found)

    def test_numbers_go_on_above_those_of_experiments_and_of_the_list(self):
        self.list(('Optimizer-Press-04', tactic()))
        with app.LOCK:
            self.assertEqual(names.numbered(app, 'Optimizer-Press-', [{'name': 'mine', 'auto_name_base': 'Optimizer-Press-', 'auto_name_number': 2}])['name'], 'Optimizer-Press-05')
            self.assertEqual(names.numbered(app, 'Optimizer-Press-', [{'name': 'Optimizer-Press-99'}])['name'], 'Optimizer-Press-100')
            self.assertEqual(names.numbered(app, 'Press v Wall #', [])['name'], 'Press v Wall #01')

    def test_a_file_name_can_hold_it(self):
        self.assertNotRegex(names.clean('a/b: "c" <d>|e?*\\ f\n'), r'[\\/:*?"<>|\n]')
        self.assertEqual(names.clean('4-1-2-3 / 5-2-3'), '4-1-2-3 & 5-2-3')


class Created(test_queue.QueueCase):
    def test_runs_are_named_when_they_are_made(self):
        self.addCleanup(self.finish)
        other = scenario('Wall', mentality=1)
        one, two = self.add('Press'), self.add('Press')
        versus = self.add('Press', reference=other)
        typed = self.post('/api/run', {'scenario': scenario('Press'), 'workers': 1, 'seed_mode': 'fixed', 'first_seed': 1, 'count': 1,
                                       'name': 'My own'}, 202)['id']
        found = [app.JOBS[key]['name'] for key in (one, two, versus, typed)]
        self.assertRegex(found[0], r'^Match-Press v .+ #01$')
        self.assertEqual(found[1], found[0][:-2] + '02')
        self.assertEqual(found[2:], ['Wall v Press #01', 'My own'])

    def test_a_renamed_one_that_was_paused_goes_on(self):
        self.addCleanup(self.finish)
        key = self.add('Press')
        self.until(lambda: self.order == [key])
        self.allow(key, 2)
        self.until(lambda: app.JOBS[key]['completed'] == 2)
        self.post('/api/pause', {'id': key})
        self.until(lambda: self.states()['paused'] == [key])
        with app.LOCK:
            del app.JOBS[key]['auto_name_form']
            app.JOBS[key].update(name='Press #01', auto_name_base='Press', auto_name_number=1)
            app.persist(app.JOBS[key])
        log = (app.JOBS[key]['_dir']/'matches.log').read_bytes()
        names.rename_all(app)
        job = app.JOBS[key]
        self.assertRegex(job['name'], r'^Match-Press v .+ #01$')
        self.assertEqual((job['old_name'], (job['_dir']/'matches.log').read_bytes()), ('Press #01', log))
        self.start()
        self.assertEqual(app.JOBS[key]['name'], job['name'])
        self.free = True
        self.post('/api/resume', {'id': key, 'workers': 4}, 202)
        self.ended(key)
        self.assertEqual((app.JOBS[key]['completed'], app.JOBS[key]['name']), (4, job['name']))


class Renamed(NameCase):
    """Made-up experiments of every kind and age."""
    def old(self, key, name, base=None, number=None, files=(), one_file=False, **more):
        fields = {'auto_name_base': base, 'auto_name_number': number} if base else {}
        folder, job = self.save(key, created=int(key), **fields, **more)
        job['name'] = name
        (folder/'summary.json').write_text(json.dumps(job, ensure_ascii=False), encoding='utf8')
        for file, content in dict(files).items():
            (folder/file).write_text(json.dumps(content), encoding='utf8')
        if not one_file:
            (folder/'summary.json').unlink()
            desktop_match_log.save({**job, '_dir': folder})
        return folder

    def match_input(self, home='Press', away='Wall', number=0):
        made = scenario(home)
        made['teams'][0].update(tactic(number))
        made['teams'][1]['tactic_name'] = away
        return made

    def every_kind(self):
        one, two, other = self.match_input(), self.match_input('Turtle v15.6', number=1), self.match_input('Turtle v14.6', number=2)
        best = {'kind': 'best', 'best': {}, 'side': 0, 'contexts': [{'base': 0}]}
        self.old('1', 'Press #01', 'Press', 1, {'B.json': one}, one_file=True, variant_names={'B': 'Press'})
        self.old('2', '寻找最佳战术 #01', '寻找最佳战术', 1, {'base000.json': two}, tactical_screen=best, variant_names={'S': 'Turtle v15.6'})
        self.old('3', 'Find best tactic #02', 'Find best tactic', 2, {'base000.json': other}, tactical_screen=best, variant_names={'S': 'Turtle v14.6'})
        self.old('4', 'Find best tactic · Turtle v15.6 #01', 'Find best tactic · Turtle v15.6', 1, {'base000.json': two}, tactical_screen=best,
                 series={'id': 's', 'place': 0, 'count': 1, 'tactic': 'Turtle v15.6', 'final': True, 'last': False}, variant_names={'S': 'Turtle v15.6'})
        played = {'compare': {}, 'contexts': [], 'tactics': [{'name': 'Turtle v15.6', 'tactic': tactic(1)}, {'name': 'Press', 'tactic': tactic(0)}]}
        self.old('5', 'Tactic comparison #01', 'Tactic comparison', 1, tactical_screen=played)
        self.old('6', 'Turtle v15.6 v Turtle v14.6 #01', 'Turtle v15.6 v Turtle v14.6', 1, {'A.json': two, 'B.json': other},
                 mode='comparison', variant_names={'A': 'Turtle v15.6', 'B': 'Turtle v14.6'})
        self.old('7', '属性实验室 #01', '属性实验室', 1, {'S.json': one}, one_file=True, attribute_screen={'side': 0}, variant_names={'S': 'Press'})
        self.old('8', 'Position + Role Lab #01', 'Position + Role Lab', 1, {'S.json': one}, tactical_screen={'kind': 'position', 'side': 0}, variant_names={'S': 'Press'})
        self.old('9', 'Press #03', 'Press', 3, experiment_type='season', season={'tactics': {'A': 'Press'}, 'club': 'Adelaide'})
        self.old('10', '主队 · Press · 4场', None, None, {'B.json': one}, one_file=True, variant_names={'B': 'Press'}, team_names={'B': ['主队', '客队']})
        self.old('11', 'Cup final, second try', 'Press', 4, {'B.json': one}, variant_names={'B': 'Press'})
        self.old('12', 'Press #1', None, None, {'B.json': one}, variant_names={'B': 'Press'})

    NEW = {'1': 'Match-Press v Wall #01', '2': 'Optimizer-Turtle v15.6-01', '3': 'Optimizer-Turtle v14.6-01', '4': 'Optimizer-Turtle v15.6-02',
           '5': 'Turtle v15.6 and 1 more #01', '6': 'Turtle v15.6 v Turtle v14.6 #01', '7': 'Attribute Lab-Press-01', '8': 'Position Lab-Press-01',
           '9': 'Season-Adelaide · Press-01', '10': 'Match-Press v Wall #02', '11': 'Cup final, second try', '12': 'Press #1'}

    def shown(self):
        return {row['id']: row['name'] for row in self.get('/api/jobs?brief=1')}

    def test_automatic_names_change_and_nothing_else(self):
        self.every_kind()
        heavy = {path: path.read_bytes() for path in self.runs.rglob('*') if path.name in ('summary.json', 'matches.log', 'provenance.json') or path.suffix == '.jsonl'}
        before = {row['id']: row for row in map(lambda path: json.loads(path.read_text(encoding='utf8')), self.runs.glob('*/experiment.json'))}
        self.start()
        self.assertEqual(self.shown(), self.NEW)
        self.assertEqual({path: path.read_bytes() for path in heavy}, heavy)
        for key, job in before.items():
            now = json.loads((self.runs/key/'experiment.json').read_text(encoding='utf8'))
            changed = {name for name in {*now, *job} if now.get(name) != job.get(name)} - {'output_dir'}
            self.assertLessEqual(changed, {'name', 'old_name', 'auto_name_base', 'auto_name_number', 'auto_name_form', 'started_from'})
            self.assertEqual(now.get('old_name'), None if key in ('11', '12') else job['name'])
            self.assertEqual(now.get('started_from'), {'2': 'Turtle v15.6', '3': 'Turtle v14.6', '4': 'Turtle v15.6'}.get(key))
        # The next start changes nothing more, also if what is known of the tactics is lost.
        names._books.clear()
        self.start()
        self.assertEqual(self.shown(), self.NEW)
        (self.runs.parent/names.FILE).unlink()
        names._books.clear()
        self.start()
        self.assertEqual(self.shown(), self.NEW)

    def test_a_stop_half_way_does_no_harm(self):
        self.every_kind()
        saved, save = [], names._save

        def stops(server, job):
            if len(saved) == 4:
                raise SystemExit  # ends the thread, as closing the program does
            saved.append(job['id'])
            save(server, job)
        with patch.object(names, '_save', stops), patch('threading.excepthook'):
            self.start()
        names._books.clear()
        self.start()
        self.assertEqual(self.shown(), self.NEW)

    def test_one_that_is_playing_waits_for_the_next_start(self):
        self.every_kind()
        with patch.object(names, 'rename_all'):
            self.start()
        app.JOBS['2']['status'] = 'running'
        names.rename_all(app)
        self.assertEqual(self.shown(), {**self.NEW, '2': '寻找最佳战术 #01', '4': 'Optimizer-Turtle v15.6-01'})
        app.JOBS['2']['status'] = 'complete'
        names.rename_all(app)
        self.assertEqual(self.shown(), {**self.NEW, '2': 'Optimizer-Turtle v15.6-02', '4': 'Optimizer-Turtle v15.6-01'})

    def test_one_whose_files_cannot_be_read_keeps_its_name(self):
        self.every_kind()
        (self.runs/'2'/'base000.json').write_text('{"damaged', encoding='utf8')
        for _ in range(2):
            self.start()
            self.assertEqual(self.shown(), {**self.NEW, '2': '寻找最佳战术 #01', '4': 'Optimizer-Turtle v15.6-01'})

    def test_a_name_typed_later_wins(self):
        self.every_kind()
        self.start()
        for key in ('1', '2'):
            self.post('/api/jobs/rename', {'id': key, 'name': 'Typed ' + key})
        self.start()
        self.assertEqual([self.shown()[key] for key in ('1', '2')], ['Typed 1', 'Typed 2'])

    def test_tactics_in_the_list_follow_if_they_are_what_the_search_found(self):
        self.old('2', 'Find best tactic #01', 'Find best tactic', 1, {'base000.json': self.match_input('Turtle v15.6', number=1)},
                 tactical_screen={'kind': 'best', 'best': {}, 'side': 0, 'contexts': [{'base': 0}]}, tactical_report={'best': {'options': [[0, 1]]}})
        rows = [('Find best tactic #01', tactic(4)), ('Find best tactic #01', tactic(5)), ('Mine', tactic(4))]
        self.list(*rows)

        def found(server, settings, base, chosen):
            made = copy.deepcopy(base)
            made['teams'][0].update(tactic(4))
            return made
        with patch('desktop_best_mode.found_scenario', found):
            self.start()
        for _ in range(2):
            listed = self.get('/api/tactic-list')['rows']
            self.assertEqual([row['name'] for row in listed], ['Optimizer-Turtle v15.6-01', 'Find best tactic #01', 'Mine'])
        self.assertEqual(listed[0]['tactic']['tactic_name'], 'Optimizer-Turtle v15.6-01')


if __name__ == '__main__':
    unittest.main()
