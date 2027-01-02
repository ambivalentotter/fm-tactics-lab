"""Find best tactic for several tactics.

Every tactic gets an ordinary search of its own, with its own proof. The searches are experiments of
the queue like any other: each can be looked at, paused, resumed and exported. When all of them are done,
an optional final round plays the originals and the improved tactics against the same opponents, on matches
of its own, as an ordinary comparison.
"""
import copy
import json
import secrets
import threading

import desktop_best_mode as best_mode
import desktop_compare_mode as compare_mode
import desktop_lab_conditions as lab_conditions
import desktop_locale
import desktop_queue
import desktop_unkept
import fm27_tactic_pool
from desktop_storage import write_text_atomic

MOST = 8
FINAL = {2500: 500, 5000: 1000, 10000: 2000}  # matches per tactic in the final round, by search depth
CHOICES = ('kinds', 'phases', 'slots', 'positions', 'experimental')  # what each tactic sets for itself
AGAIN = 1  # seconds
REQUEST = 'series.json'  # in the folder of the first search that is kept: what the final round needs
STOPPED = ('paused', 'cancelled', 'interrupted', 'error')


def members(app, key):
    return sorted((job for job in app.JOBS.values() if (job.get('series') or {}).get('id') == key), key=lambda job: job['series']['place'])


def found(app, key):
    jobs = members(app, key)
    if not jobs:
        raise ValueError('实验不存在')
    return [job for job in jobs if not job['series']['last']], next((job for job in jobs if job['series']['last']), None)


def created(app, request, series):
    """Start one experiment of the series as the page would. Returns its job."""
    if app.experiment_matchups(request) != [None] and app.execution_available():
        # start() puts the familiarity into the request. One without it is from an earlier version and goes on with that one's.
        execution = [dict(lab_conditions.EARLIER_EXECUTION) for _ in range(2)]
        request = {**request, 'scenario': {'experimental_execution': execution, **request['scenario']}}
    value, status, _ = app.TacticsApi('/api/run-tactical-screen', series).post(request)
    if status != 202:
        raise ValueError(value['error'])
    # One that failed at once may be gone already; the others go on.
    return app.JOBS.get(value['id']) or desktop_unkept.RECORDS[value['id']]['_job']


def hand_on(app, job):
    """An experiment of a series is not kept: what the final round needs goes to the next one. Needs LOCK."""
    if (job['_dir']/REQUEST).exists():
        write_request(app, job['series']['id'], (job['_dir']/REQUEST).read_text(encoding='utf8'))


def write_request(app, key, text):
    first = next((job for job in members(app, key) if not job['series']['last']), None)
    if first and not (first['_dir']/REQUEST).exists():
        write_text_atomic(first['_dir']/REQUEST, [text])


def start(app, data):
    final = data.get('final')
    listed, choices = data.get('tactics'), data.get('choices')
    if (not isinstance(listed, list) or not 2 <= len(listed) <= MOST or not isinstance(choices, list) or len(choices) != len(listed)
            or any(not isinstance(choice, dict) or set(choice) - set(CHOICES) for choice in choices) or type(final) is not bool
            or data.get('budget') not in FINAL):
        raise ValueError(f'请选择 2–{MOST} 套测试战术')
    shared = {key: value for key, value in data.items() if key not in ('tactics', 'choices', 'final', 'name')}
    scenario = app.validate_scenario(data['scenario'])
    if app.experiment_matchups(data) != [None] and app.execution_available():
        scenario.setdefault('experimental_execution', [dict(lab_conditions.EXECUTION) for _ in range(2)])
        shared['scenario'] = {**data['scenario'], 'experimental_execution': scenario['experimental_execution']}
    requests, total = [], 0
    for entry, choice in zip(compare_mode.chosen(app, data, scenario), choices):
        own = copy.deepcopy(scenario)
        fm27_tactic_pool.apply(own['teams'][0], {**entry, 'weight': 1})
        own['teams'][0]['tactic_name'] = entry['name']
        request = {**shared, **choice, 'plan': 'best', 'side': 0, 'scenario': own}
        # All of them are checked before the first one starts.
        try:
            estimate = app.tactical_screen_plan(request, app.validate_scenario(copy.deepcopy(own)))[2]
        except ValueError as error:
            raise ValueError(f'“{entry["name"]}”：{error}')
        if 'problem' in estimate:
            raise ValueError(f'“{entry["name"]}”：{estimate["problem"]}')
        total += estimate['total']
        requests.append((entry['name'], request))
    if final:
        total += 2 * len(requests) * FINAL[data['budget']]
    app.require_space(app.RUNS, additional_bytes=total * 256 * 1024)
    key, jobs = secrets.token_hex(6), []
    try:
        for place, (name, request) in enumerate(requests):
            jobs.append(created(app, request, dict(id=key, place=place, count=len(requests), tactic=name, final=final, last=False,
                                                   **({'due': True} if final and not place else {}))))
            with app.LOCK:
                write_request(app, key, json.dumps({**shared, 'tactics': listed}, ensure_ascii=False))
    except Exception:
        for job in reversed(jobs):
            stop(app, job)
        raise
    return {'id': jobs[0]['id'], 'series': key}


def stop(app, job):
    with app.LOCK:
        runner = None
        if job['status'] in ('queued', 'running') and not app.cancel_waiting(job):
            job['_cancel'], runner = True, job.get('_runner')
    if runner:
        runner.cancel()


def hold(app, job, pause):
    """The user pauses or stops the search that is being played: the ones after it do not start either. Needs LOCK."""
    if not job.get('series'):
        return
    for other in members(app, job['series']['id']):
        if other is job:
            continue
        if other['status'] == 'paused' and not pause:
            other['status'] = 'cancelled'
            app.as_before_more(other)
        elif app.cancel_waiting(other, 'paused' if pause else 'cancelled'):
            if pause:
                app.POOL.remember_pause(other)
        else:
            continue
        app.persist(other)


def resume(app, key, workers):
    """Continue everything in the series that is not finished, in its order. Returns the first of them."""
    searches, last = found(app, key)
    everything = searches + [last] * bool(last)
    jobs = [job for job in everything if job['status'] in STOPPED]
    waiting = [job for job in everything if job['status'] == 'queued']
    # Reading them can take a while; the page shows it for each of them.
    for job in jobs:
        app.resuming(job, 0)
    try:
        for job in jobs:
            app.load_runs(job)
        with app.LOCK:
            app.desktop_engine.require_available(app.ENGINE_COMPATIBILITY)
            if any('_runner' in job or app.POOL.entry(job) for job in jobs):
                raise ValueError('该实验正在运行或已在队列中')
        read = [app.read_inputs(job) for job in jobs]
        with app.LOCK:
            for job, inputs in zip(jobs, read):
                app.resume_job(job, desktop_queue.own_workers(job, workers), inputs)
            app.POOL.release(waiting)
    finally:
        with app.LOCK:
            for job in jobs:
                # The turn of the first may have come already.
                if (job.get('resuming') or {}).get('total') is None:
                    app.resuming(job)
    if jobs or waiting:
        return (jobs + waiting)[0]
    return play_final(app, key, workers)


def improved(app, job):
    """The tactic a search found, as an entry, or None when it found nothing that reached its proof."""
    settings, table = job['tactical_screen'], job.get('tactical_report') or {}
    chosen = (table.get('best') or {}).get('options')
    if not chosen or table.get('stage') == 'search' or (table.get('result') or {}).get('verdict') == 'none':
        return None
    base = json.loads((job['_dir'] / 'base000.json').read_text(encoding='utf8'))
    team = best_mode.found_scenario(app, settings, base, chosen)['teams'][settings['side']]
    # The tactic has the name of the search that found it.
    return fm27_tactic_pool.entry_from_team(team, job['name'].strip()[:fm27_tactic_pool.MAX_NAME].rstrip())


def play_final(app, key, workers=None):
    """The originals and what the searches found, against the same opponents. The seeds follow from these
    tactics and opponents, so no match of a search is used again."""
    with app.LOCK:
        searches, last = found(app, key)
        if last or any(job['status'] in ('queued', 'running') for job in searches):
            raise ValueError('最后一轮已经存在，或还有搜索没有结束')
        if searches[0].get('_final'):
            raise ValueError('正在准备最后一轮')
        searches[0]['_final'] = True
    return _final(app, searches, workers)


def _final(app, searches, workers=None):
    """Needs the mark '_final' of the first search, which keeps a second one from being made."""
    try:
        with app.LOCK:
            for job in searches:
                job['series'].pop('problem', None)
        try:
            request = json.loads((searches[0]['_dir'] / REQUEST).read_text(encoding='utf8'))
        except FileNotFoundError:
            raise ValueError('缺少第一套战术的实验，无法进行最后一轮')
        tactics = request['tactics'] + [entry for job in searches if (entry := improved(app, job))]
        known, distinct = set(), []
        for entry in tactics:
            mark = compare_mode.signature(entry['tactic'])
            if mark not in known:
                known.add(mark)
                distinct.append(entry)
        series = dict(searches[0]['series'], place=searches[0]['series']['count'], tactic=desktop_locale.localize('最后一轮'), last=True)
        series.pop('problem', None)
        series.pop('due', None)
        changed = max((job for job in searches if job.get('workers_changed')), key=lambda job: job['workers_changed'], default=None)
        made = created(app, {**request, 'plan': 'compare', 'tactics': distinct, 'matches': FINAL[request['budget']], 'drop': False,
                             'workers': changed['workers'] if changed else workers or request.get('workers')}, series)
        with app.LOCK:
            if changed:
                made['workers_changed'] = changed['workers_changed']
                app.persist(made)
            if searches[0]['series'].pop('due', None):
                app.persist(searches[0])
        return made
    finally:
        searches[0].pop('_final', None)


def settled(app, job):
    """A job has ended. When it was the last search of its series, the final round follows by itself."""
    series = job.get('series')
    if not series or series['last'] or not series['final'] or job['status'] != 'complete':
        return
    follow(app, series['id'])


def follow(app, key):
    """Start the final round of a series if every search is complete."""
    def blocked():
        # Reading a save or generating tactics refuses every start. Nothing tells when it ends, so look again.
        if not (app.SAVE_LIBRARY.active or app.SAVE_LIBRARY.real_active):
            return False
        timer = threading.Timer(AGAIN, follow, (app, key))
        timer.daemon = True
        timer.start()
        return True

    with app.LOCK:
        jobs = members(app, key)
        searches = [job for job in jobs if not job['series']['last']]
        # Two searches may end at the same moment; one of them makes the final round.
        if (not searches or len(searches) < len(jobs) or len(searches) < searches[0]['series']['count']
                or any(job['status'] != 'complete' for job in searches) or searches[0].get('_final') or blocked()):
            return
        searches[0]['_final'] = True
    try:
        _final(app, searches)
    except Exception as error:
        with app.LOCK:
            if not blocked():
                searches[0]['series']['problem'] = str(error)
                app.persist(searches[0])


def restored(app):
    """After a start of the app: final rounds that it was closed before. 'due' is there until the round is made,
    so one that the user deleted is not played again."""
    with app.LOCK:
        keys = [job['series']['id'] for job in app.JOBS.values() if (job.get('series') or {}).get('due') and 'problem' not in job['series']]
    for key in keys:
        follow(app, key)


def row(job):
    """What the overview shows of one search: its proof or, before that has figures, the estimate of the search."""
    table = job.get('tactical_report') if isinstance(job.get('tactical_report'), dict) else {}
    again = table.get('again') or {}
    proof = again if again.get('gain') is not None else table.get('proof') or {}
    best = table.get('best') or {}
    result = None
    if proof.get('gain') is not None:
        result = {key: proof[key] for key in ('verdict', 'gain', 'low', 'high', 'own', 'new')}
        result['won'] = proof.get('won')    # without it: judged by an earlier version, in xG
        result['matches'] = proof['matches']['own']
    # Until the proof has figures: what the search estimates from its matches so far.
    estimate = None
    if result is None and best.get('gain') is not None and best.get('options') and table.get('stage') != 'done':
        estimate = dict({key: best[key] for key in ('gain', 'low', 'high')}, measure=job['tactical_screen'].get('measure', 'xg'))
    nothing = table.get('stage') == 'done' and (table.get('result') or {}).get('verdict') == 'none'
    return dict(id=job['id'], place=job['series']['place'], tactic=job.get('started_from') or job['series']['tactic'], status=job['status'], completed=job['completed'], total=job['total'],
                resuming=job.get('resuming'), stage=None if job.get('active') else job.get('stage'), open_total=job.get('open_total', False), step=table.get('stage', 'search'), nothing=nothing, result=result, estimate=estimate,
                changes=0 if nothing or not (result or estimate) else len(best.get('changes') or best.get('options') or ()))


def overview(app, key):
    with app.LOCK:
        searches, last = found(app, key)
        value = dict(id=key, count=searches[0]['series']['count'] if searches else last['series']['count'], final=(searches or [last])[0]['series']['final'],
                     searches=[row(job) for job in searches], preparing=any(job.get('_final') for job in searches),
                     problem=next((job['series']['problem'] for job in searches if 'problem' in job['series']), None), last=None)
        if last:
            table = last.get('tactical_report')
            value['last'] = dict(id=last['id'], resuming=last.get('resuming'), status=last['status'], completed=last['completed'], total=last['total'],
                                 tactics=[entry['name'] for entry in last['tactical_screen']['tactics']],
                                 home=not any(row['reverse'] for row in last['tactical_screen']['contexts']),
                                 table={name: value for name, value in table.items() if name not in ('needs', 'groups')}
                                 if isinstance(table, dict) and 'tactics' in table else None)
        return copy.deepcopy(value)
