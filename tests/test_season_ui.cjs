// Season simulation: tables on the results page, names of matches, and English text.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const ui = path.join(__dirname, '../src/tactics_ui');
const read = name => fs.readFileSync(path.join(ui, name), 'utf8');

const card = (uid, yellow, red, new_ban) => ({uid, yellow, red, new_ban, cumulative: 1});
function match(kind, season, round, home, tactic, score, more = {}) {
 return {variant: `${kind}${season + 1}_0${round + 1}`, seed: 10 * season + round, log: 'x.jsonl', result: {score, tick: 1, clock: 1}, score_changes: [],
  statistics: {teams: [{xg: 1.5}, {xg: .5}]},
  season: {kind, season, round, opponent: round % 2, home, day: '2027-08-1' + round, tactic, condition: 91.5, suspended: [], injured: [], rotated: [], cards: [], injuries: [], ...more}};
}
const row = (season, points, played = 2) => ({season, played, won: 1, drawn: 0, lost: 1, scored: 3, conceded: 2, xg: 3, xga: 2, points, yellow: 4, red: 1, suspended: 1, injured: 2, hurt: 1, rotated: 5});
function seasonJob(change = {}, table = {}) {
 const runs = [match('S', 0, 0, true, 'A', [2, 0], {cards: [card(7, 1, 0, 1)]}), match('S', 0, 1, false, 'B', [2, 1], {suspended: [7], injured: [8], injuries: [{uid: 9}]}),
  match('P', 0, 0, true, 'A', [2, 0]), match('P', 0, 1, false, 'A', [3, 1])];
 return {id: 'job', experiment_type: 'season', status: 'complete', batch_schema: 1, workers: 2, completed: 4, total: 4, mode: 'single', output_dir: '', name: 'Season',
  failures: [], active: [], runs, metrics: {},
  season: {club: 'Our Club', seasons: 3, plain: true, switch: {mode: 'away_top_n', top_n: 6, strength_delta: 1.5}, suspensions: true, fatigue: true, rotation: 82, injuries: true,
   injury_days: 14, rest_days: 5, morale: 'result_delta', schedule: {kind: 'made_up'}, tactics: {A: 'Gegen', B: 'Block'}, players: {7: 'Player Seven', 8: 'Player Eight', 9: 'Player Nine'},
   rule: {id: 'serie_a', label: '意甲：第 5、10、14、17、19 张黄牌各停赛 1 场，之后每张停赛 1 场；直接红牌停赛 1 场'},
   opponents: [{name: 'First Club', rank: 2}, {name: 'Second Club', rank: 1}], ...change},
  season_report: {rounds: 2, kinds: {S: {seasons: [row(0, 6), row(1, 3), row(2, 4)], complete: 3, points: {mean: 4.33, n: 3, low: .5, high: 8.1}, lowest: 3, highest: 6},
   P: {seasons: [row(0, 3), row(1, 3), row(2, 4)], complete: 3, points: {mean: 3.33, n: 3, low: 1.9, high: 4.8}, lowest: 3, highest: 4}},
   split: {A: {played: 3, won: 1, drawn: 1, lost: 1, scored: 4, conceded: 3, xg: 3.3, xga: 3}, B: {played: 3, won: 1, drawn: 1, lost: 1, scored: 4, conceded: 3, xg: 3.3, xga: 3}},
   difference: {mean: 1, n: 3, low: -1.5, high: 3.5, verdict: 'none'}, ...table}};
}

(async () => {
 const context = {window: {addEventListener() {}}, navigator: {language: 'en'},
  document: {addEventListener() {}, activeElement: null, documentElement: {nodeType: 1, childNodes: [], matches: () => false, hasAttribute: () => false}},
  fetch: async () => ({ok: true, json: async () => ({language: 'en'})}), MutationObserver: class { observe() {} disconnect() {} },
  localStorage: {getItem: () => null, setItem() {}}, labMatchupNames: {}, telemetryLink: () => '', tacticalLabNames: {}, matchEventDetails: () => ''};
 vm.createContext(context);
 for (const file of ['desktop-transport.js', 'i18n-messages.js', 'i18n-en.js', 'i18n.js']) vm.runInContext(read(file), context);
 await context.window.FM27I18n.ready;
 const app = read('app.js'), batch = read('batch.js'), results = read('experiment-results.js'), lab = read('tactical-analysis.js');
 const part = (text, from, to) => text.slice(text.indexOf(from), text.indexOf(to));
 vm.runInContext(`var FM27I18n=window.FM27I18n,selectedJob=null,loadingJob=null,view='results',history=[],render=()=>{},bind=()=>{},$=()=>null,$$=()=>[],isTacticComparison=()=>false,stopping=null,pausing=null;
  const pct=x=>(x*100).toFixed(1)+'%',fmt=x=>Number(x).toFixed(2),esc=s=>String(s).replace(/</g,'&lt;');
  const bestMatch=()=>null,labMatch=()=>null,poolCard=()=>'';`, context);
 vm.runInContext(part(app, 'function isComparison(', '// A match\'s scenario without its tactics') + part(app, 'function scenarioLabel(', 'function matchTactics(') + part(app, 'function matchTactics(', '\nfunction tacticsView') .split('\nfunction ').slice(0, 2).join('\nfunction ')
  + part(app, 'const unverifiedEvents', 'function resultsView(') + part(app, 'function runSpeed(', 'function showRunbar(') + part(app, 'function resultsView(', 'function guideView(') + part(app, 'const unknownDuty=', 'function fallbackRole('), context);
 vm.runInContext(part(lab, 'function jobProgress(', 'function automaticReport('), context);
 vm.runInContext('function experimentOverview(){return "OVERVIEW";}', context);
 vm.runInContext(batch.slice(0, batch.indexOf('bind=function(){')), context);
 vm.runInContext(read('season-panel.js'), context);
 const page = job => { context.selectedJob = job; vm.runInContext('selectedJob=globalThis.selectedJob', context); return vm.runInContext('resultsView()', context); };
 // Every piece of visible text and every tooltip must translate completely.
 const english = html => {
  const pieces = [...html.replace(/<[^>]*>/g, '\n').split('\n'), ...[...html.matchAll(/(?:title|aria-label)="([^"]*)"/g)].map(found => found[1])];
  const text = pieces.map(piece => piece.trim()).filter(Boolean).map(piece => context.window.FM27I18n.translate(piece));
  for (const piece of text) assert.doesNotMatch(piece, /[\u3400-\u9fff]/, piece);
  return text.join('\n');
 };

 // The summary names points, their range and the comparison, and claims no league position.
 let html = page(seasonJob()), text = english(html);
 assert.match(text, /Average points per season\n4\.3\n95% range 0\.5 to 8\.1/);
 assert.match(text, /Lowest \/ highest season\n3 \/ 6/);
 assert.match(text, /No difference shown\n\+1\.0 points per season compared with tactic A only\n·\n95% range -1\.5 to \+3\.5\n·\n3 pairs of seasons/);
 assert.match(text, /not a league position/);
 assert.match(text, /The two rows have different opponents and venues, so they do not compare the tactics\./);
 assert.match(text, /Serie A: yellow cards 5, 10, 14, 17 and 19/);
 assert.match(text, /Tactic B away to the 6 strongest opponents/);
 assert.ok(html.indexOf('season-summary') > html.indexOf('batch-status') && html.indexOf('season-summary') < html.indexOf('result-layout'));

 // Rounds of the chosen season: our goals first, home and away, rank, absences.
 assert.match(text, /First Club\nStrength rank 2\nhome\nA\n2 : 0/);
 assert.match(text, /Second Club\nStrength rank 1\naway\nB\n1 : 2/);
 assert.match(text, /New ban: ?\nPlayer Seven/);
 assert.match(text, /Suspended: ?\nPlayer Seven\nInjured: ?\nPlayer Eight\nNew injury: ?\nPlayer Nine/);
 assert.doesNotMatch(html, /1 : 3/, 'the season without tactic B is shown only when chosen');
 assert.match(text, /Season 2 · Tactic A only/);

 // A card that brings no ban, as with bans switched off, is not announced as one.
 {
  const job = seasonJob();
  for (const run of job.runs) for (const card of run.season.cards) card.new_ban = 0;
  assert.doesNotMatch(english(page(job)), /New ban/);
  page(seasonJob());
 }

 // Matches are named by season and round everywhere, with the clubs' own names.
 const call = code => vm.runInContext(code, context);
 assert.equal(call(`FM27I18n.translate(variantLabel('S1_02',selectedJob))`), 'Season 1 · Round 2 · Second Club · away');
 assert.equal(call(`FM27I18n.translate(variantLabel('P3_02',selectedJob))`), 'Season 3 · Round 2 · Tactic A only');
 assert.match(call(`matchTactics(selectedJob,'S1_02')[0]`), /Second Club/);
 assert.match(call(`matchTactics(selectedJob,'S1_02')[1]`), /Block/);
 assert.equal(call(`experimentOverview(selectedJob)`), '');

 // One season has no range and no table of seasons.
 const one = seasonJob({seasons: 1, plain: false, switch: {mode: 'off'}}, {kinds: {S: {seasons: [row(0, 6)], complete: 1, points: {mean: 6, n: 1, low: null, high: null}, lowest: 6, highest: 6}}, split: {A: row(0, 6)}, difference: null});
 html = page(one); text = english(html);
 assert.match(text, /Season points\n6\n/);
 assert.doesNotMatch(text, /range|Lowest|Every season|compare/);

 // While it runs: the finished rounds, the match in play by its opponent, no points yet.
 const running = seasonJob({}, {kinds: {S: {seasons: [row(0, 3, 1)], complete: 0, points: null, lowest: null, highest: null}}, split: {}, difference: null});
 Object.assign(running, {status: 'running', stage: '第 2 / 2 轮', runs: running.runs.slice(0, 1), completed: 1, active: [{variant: 'S1_02', seed: 1}],
  season_now: {S1_02: {opponent: 1, home: false, tactic: 'B'}}});
 text = english(page(running));
 assert.match(text, /The points appear after the first complete season/);
 assert.match(text, /Round 2 of 2/);
 assert.match(text, /Season 1 · Round 2 · Second Club · away\nSecond Club\nBlock/);

 // Before the opponents are known there is nothing to show yet, and other experiments are left alone.
 const waiting = seasonJob({opponents: undefined}, {});
 Object.assign(waiting, {status: 'running', preparing: true, stage: '正在准备赛季对手', runs: [], completed: 0, season_report: undefined});
 assert.doesNotMatch(page(waiting), /season-summary/);
 assert.doesNotMatch(page({id: 'm', status: 'complete', completed: 0, total: 0, runs: [], metrics: {}, failures: []}), /season-/);
 assert.equal(call(`experimentOverview({})`), 'OVERVIEW');

 // The button stands beside the league round, for a team loaded from a save, and nowhere else.
 assert.equal(typeof context.window.openSeasonDialog, 'function');
 const save = read('save-mode.js'), from = save.indexOf("${saveLoaded?'<button id=\"league-round\"");
 const buttons = loaded => vm.runInNewContext('`' + save.slice(from, save.indexOf("<button id=\"career-opponents\"", from)) + '`', {saveLoaded: loaded});
 assert.equal(buttons(null), '');
 assert.match(buttons({}), /id="league-round".*<button id="open-season" class="button" title="[^"]+">赛季<\/button>/);
 assert.match(save, /\$\('#open-season'\)\.onclick=\(\)=>openSeasonDialog\(\)/);
 assert.equal(call(`FM27I18n.translate('赛季')`), 'Season');
 assert.doesNotMatch(read('index.html').match(/<div class="header-actions">.*?<\/div>/)[0], /season|赛季/);

 // A season obeys the worker mode and its memory budget like every other experiment.
 {
  const sent = [], from = batch.indexOf('function workerOptions()'), to = batch.indexOf('const quickModeLabel');
  const page = vm.createContext({workerMode: {value: 'auto'}, workerBudget: {value: '4', checkValidity: () => true}, api: async (url, data) => sent.push(data)});
  vm.runInContext(batch.slice(from, to), page);
  await vm.runInContext("api('/api/season/run',{workers:24})", page);
  assert.deepEqual({...sent[0]}, {workers: 24, worker_mode: 'auto', worker_memory_limit_gib: 4});
  // Every route that starts matches is in the set.
  const routes = new Set(fs.readdirSync(ui).filter(name => name.endsWith('.js')).flatMap(name => read(name).match(/\/api\/(?:season\/|save\/|jobs\/)?(?:run[\w-]*|resume|retest|best-more)(?=')/g) || []));
  const known = batch.match(/workerEndpoints=new Set\(\[([^\]]*)\]/)[1];
  assert.ok(routes.size >= 9);
  for (const route of routes) assert.ok(known.includes(`'${route}'`), route);
 }

 // A ban of one's own for a straight red card is named with the league's rules.
 {
  const job = seasonJob();
  Object.assign(job.season.rule, {own_red: true, straight_red_games: 3});
  assert.match(english(page(job)), /Straight red card changed to a ban of 3 matches/);
  page(seasonJob());
 }

 // A redraw keeps the place in the wide table and the focus on the choice of season.
 {
  const old = {scrollLeft: 140}, drawn = {scrollLeft: 0}; let table = old, focused = 0;
  const picker = {focus() { focused++; }, matches: () => true};
  context.find = selector => selector === '[data-season-pick]' ? picker : selector === '.season-rounds .table-scroll' ? table : null;
  context.document.activeElement = picker;
  vm.runInContext('$=selector=>find(selector)', context);
  page(seasonJob());
  table = drawn;
  call('bind()');
  assert.deepEqual([drawn.scrollLeft, focused], [140, 1]);
  context.document.activeElement = null;
  vm.runInContext('$=()=>null', context);
 }

 // Server messages.
 const translate = context.window.FM27I18n.translate;
 const messages = ['赛季模拟正在进行或等待中，请等它结束或将它移出队列后再读取存档', '自定义：每累计 4 张黄牌停赛 1 场；直接红牌停赛 2 场', '由早期版本生成，此版本无法继续', '比赛准备尚未完成，请新建实验'];
 for (const file of ['desktop_season_suite.py', 'fm27_season.py']) {
  const source = fs.readFileSync(path.join(ui, '..', file), 'utf8');
  messages.push(...[...source.matchAll(/(?:ValueError\(|stage\(|'stage': |\['stage'\] = |^ {4}'\w+': )f?(['"])(.*?[\u3400-\u9fff].*?)\1/gm)].map(found => found[2].replace(/\{[^}]*\}/g, '7')));
 }
 assert.ok(messages.length > 40, String(messages.length));
 for (const message of messages) assert.doesNotMatch(translate(message), /[\u3400-\u9fff]/, message);
 console.log('season UI tests passed');
})().catch(error => { console.error(error); process.exitCode = 1; });
