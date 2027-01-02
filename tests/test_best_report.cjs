// Find best tactic: every state of its results, in complete English with the fixed meanings.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const ui = path.join(__dirname, '../src/tactics_ui');
const read = name => fs.readFileSync(path.join(ui, name), 'utf8');
(async()=>{
 const context={window:{},navigator:{language:'en'},document:{addEventListener(){},documentElement:{nodeType:1,childNodes:[],matches:()=>false,hasAttribute:()=>false}},
  state:{teams:[]},fetch:async()=>({ok:true,json:async()=>({language:'en'})}),MutationObserver:class{observe(){}disconnect(){}},resumeNote:j=>j.resuming?'正在继续：正在读取已完成的比赛':'',
  esc:s=>String(s),desktopPositionNames:{AMC:'前腰',MC:'中场'},labMatchupNames:{},labConditionsSummary:()=>'',selectedJob:null};
 vm.createContext(context);
 for(const file of ['desktop-transport.js','i18n-messages.js','i18n-en.js','i18n.js'])vm.runInContext(read(file),context);
 await context.window.FM27I18n.ready;
 vm.runInContext('var FM27I18n=window.FM27I18n,resultsView=()=>"",bind=()=>{},api=async()=>({}),$=()=>null,$$=()=>[],isComparison=()=>false;',context);
 vm.runInContext(read('tactical-analysis.js')+read('experiment-results.js').match(/^const abPlaying=.*$/m)[0],context);
 // The other labs' reports, before the new mode is loaded, to compare below.
 const other={id:'o',status:'running',completed:10,total:900,projected:500,tactical_screen:{kind:'team',automatic:2,target:.3,confidence:.9,direction:'improve',
  plan:{mode:'direct',typical:900,maximum:6000},options:[{phase:0,slot:null,group:'Tempo',option:'Higher',baseline_option:'Standard',adjustments:[],factor:0}]},
  tactical_report:{stage:'retest',look:0,options:[{}],pairs:[],needs:[]}};
 const manual={id:'m',status:'complete',tactical_screen:{kind:'role',exploration_count:8,validation_count:32},tactical_report:[]};
 const before=[context.tacticalReport(other),context.tacticalReport(manual),context.jobProgress(other),vm.runInContext('Object.keys(tacticalLabNames)',context).join()];
 vm.runInContext(read('best-tactic.js'),context);
 assert.deepEqual([context.tacticalReport(other),context.tacticalReport(manual),context.jobProgress(other),vm.runInContext('Object.keys(tacticalLabNames)',context).slice(0,4).join()],before);
 assert.equal(vm.runInContext('Object.keys(tacticalLabNames)',context).join(),'role,team,player,position,best');
 const english=html=>{
  const text=html.replace(/<[^>]*>/g,'\n').split('\n').map(piece=>piece.trim()).filter(Boolean).map(piece=>context.window.FM27I18n.translate(piece));
  for(const piece of text)assert.doesNotMatch(piece,/[\u3400-\u9fff]/,piece);
  return text.join('\n');
 };
 const settings={kind:'best',best:1,side:0,plan:{search:4040,proof:960,total:5000,rounds:[2000,400,400,400,400,440],looks:[240,480,720,960]},
  contexts:[{base:0,opponent:'Rovers',reverse:0,side:0},{base:0,opponent:'Rovers',reverse:1,side:1},{base:1,opponent:'United',reverse:0,side:0},{base:1,opponent:'United',reverse:1,side:1}],
  options:[{kind:'cell',phase:0,slot:8,player:'Ann',position:'AMC',role:3,group:'位置与角色',option:'Standard',baseline_option:'Standard',baseline_position:'MC',adjustments:['Tempo'],factor:0},
   {kind:'team',phase:1,slot:null,player:null,position:null,group:'Width',option:'Wider',baseline_option:'Standard',adjustments:[],factor:1}]};
 const best={options:[0,1],gain:.41,low:.1,high:.72};
 const proof=(look,verdict,gain,low,high)=>({look,looks:4,total:960,won:{own:1.3,new:1.5,against:false},matches:{own:120*look,new:120*look},gain,low,high,own:.2,new:.2+(gain??0),verdict,
  blocks:[{context:0,own:.1,new:.5,gain:.4,matches:120},{context:1,own:.3,new:.6,gain:.3,matches:120},
   {context:2,own:-.1,new:0,gain:.1,matches:90},{context:3,own:.2,new:.5,gain:.3,matches:30}]});
 // The page names the tactic that a search started from, whatever the search itself is called.
 const started=more=>english(context.tacticalReport({id:'s',status:'running',tactical_screen:settings,tactical_report:null,...more})).replace(/\n/g,' ');
 assert.match(started({started_from:'Optimizer-Press-01',series:{id:'x',tactic:'Find best tactic #01'}}),/Started from: Optimizer-Press-01/);
 assert.match(started({variant_names:{'T0-0':'Press'}}),/Started from: Press/);
 assert.doesNotMatch(started({}),/Started from/);
 const show=(status,table)=>{
  const html=context.tacticalReport({id:'j1',status,tactical_screen:settings,tactical_report:table});
  return {html,text:english(html)};
 };
 // What rounds to nothing has no sign.
 assert.equal(vm.runInContext('[.004,-.004,0,.005,-.006].map(bestSigned).join()',context),'0.00,0.00,0.00,+0.01,-0.01');
 // A mentality change belongs to neither phase.
 {
  const row=vm.runInContext('bestChange',context)({kind:'team',phase:null,slot:null,player:null,position:null,group:'Mentality',option:'Attacking',baseline_option:'Positive',adjustments:[],factor:2});
  assert.match(row,/^<tr><td><small><\/small><\/td>/);assert.match(english(row),/Team\nMentality · Attacking\nPositive/);
 }
 // Before the first round there is nothing to show but the plan.
 let view=show('running',null);
 assert.match(view.text,/Step 1 of 2 · Search · Round 1 of 6/);
 assert.match(view.text,/2 changes to search · at most 5,000 matches: 4,040 to search, up to 960 to prove/);
 assert.doesNotMatch(view.html,/data-best-save|data-best-stop/);
 assert.match(view.text,/Best tactic so far against yours: —\nThe estimate comes after the first round of the search\./);
 // Search: the changes so far and what its matches say about them, marked as an estimate. In points where the search learns from points.
 settings.measure='points';
 for(const status of ['running','paused','cancelled']){
  view=show(status,{stage:'search',round:3,rounds:6,best,history:[{round:1,matches:2000,options:[0]}],proof:null});
  assert.match(view.text,/Best tactic so far against yours: \+0\.41 estimated points per match \(95% range \+0\.10 to \+0\.72\)\nSearch estimate, not yet proven\./);assert.doesNotMatch(view.text,/redict/);
 }
 delete settings.measure;
 // With home matches only the page says what the gap is a gap of.
 {
  const note=/Home matches only: this is the gap per home match, not per match of a season\./,all=settings.contexts;
  const table={stage:'done',best,proof:{...proof(4,'better',.2,.1,.3),early:null},result:{verdict:'better'}};
  assert.doesNotMatch(show('complete',table).text,note);
  settings.contexts=all.map(context=>({...context,side:0}));
  assert.match(show('complete',table).text,note);
  assert.match(show('running',{stage:'search',round:3,rounds:6,best,history:[],proof:null}).text,note);
  assert.doesNotMatch(show('running',null).text,note);
  settings.contexts=all;
 }
 // Nothing better so far, and a proof that has no figures yet or already has them.
 assert.match(show('running',{stage:'search',round:3,rounds:6,best:{options:[]},history:[],proof:null}).text,/Best tactic so far against yours: —\nNo tactic looks better than yours so far\./);
 assert.match(show('running',{stage:'search',round:2,rounds:6,best:{...best,gain:-.06,low:-.31,high:.19},history:[],proof:null}).text,
  /against yours: -0\.06 xG difference per match \(95% range -0\.31 to \+0\.19\)\nSearch estimate, not yet proven\. Early in a search it can be below 0\./);
 assert.match(show('running',{stage:'proof',round:6,rounds:6,best,history:[],proof:proof(0,'unclear',null,null,null)}).text,/Search estimate, not yet proven/);
 assert.doesNotMatch(show('running',{stage:'proof',round:6,rounds:6,best,history:[],proof:proof(2,'better',.35,.05,.65)}).text,/Search estimate|\+0\.41/);
 view=show('running',{stage:'search',round:3,rounds:6,best,history:[{round:1,matches:2000,gain:.3,low:-.04,high:.6,options:[0]}],proof:null});
 assert.match(view.text,/\+0\.41 xG difference per match \(95% range/);
 assert.match(view.text,/Changes in the best tactic so far \(2\)/);assert.match(view.html,/<td>1<\/td><td>2,000<\/td><td>1<\/td>/);
 assert.match(view.text,/\nExport this tactic\n/);assert.doesNotMatch(view.text,/Save the new tactic/);
 assert.match(view.text,/Tested together, not one by one\./);
 assert.match(view.html,/data-best-save="j1"/);
 assert.doesNotMatch(view.html,/data-best-stop/);
 assert.doesNotMatch(view.text,/support|chance/i);
 // Stopped during the search: nothing was measured, and the page says so.
 view=show('cancelled',{stage:'search',round:3,rounds:6,best,history:[],proof:null});
 assert.match(view.text,/Stopped before the proof matches gave a result, so no gain was measured\./);assert.match(view.text,/Search estimate, not yet proven/);
 // Proof before its first check: playing, nothing measured.
 view=show('running',{stage:'proof',round:6,rounds:6,best,history:[],proof:proof(0,'unclear',null,null,null)});
 assert.match(view.text,/Step 2 of 2 · Proof · Check 1 of 4/);
 assert.match(view.text,/Now playing fresh matches: new tactic against yours\./);
 assert.doesNotMatch(view.html,/data-best-stop/);
 // After a check the range is shown and the run may be stopped with it.
 view=show('running',{stage:'proof',round:6,rounds:6,best,history:[],proof:proof(2,'better',.35,.05,.65)});
 assert.match(view.text,/The new tactic is ahead so far on estimated points:\nabout \+0\.35 per match \(95% range \+0\.05 to \+0\.65\)\n/);
 assert.match(view.html,/<p class="best-verdict better" title="还会变化：验证结束后才有最终结论。">/);
 assert.equal(context.window.FM27I18n.translate('还会变化：验证结束后才有最终结论。'),'Can still change: the final verdict comes when the proof has ended.');
 assert.doesNotMatch(view.text,/Proven|Save the new tactic/);assert.doesNotMatch(view.html,/button primary/);
 assert.match(view.text,/\+0\.20[^]*\+0\.55/);
 assert.match(view.html,/data-best-stop="j1"/);
 assert.match(view.text,/Stop and keep this result/);
 // Each opponent once, home and away together.
 assert.match(view.text,/Results by opponent\nOpponent\nxG difference\nYour tactic's xG difference\nNew tactic's xG difference\nMatches each\nRovers\n\+0\.35\n\+0\.20\n\+0\.55\n120\nUnited\n\+0\.15\n-0\.03\n\+0\.13\n60$/);
 // Estimated points stand first where an opponent had enough matches for them.
 {
  const rated=proof(2,'better',.35,.05,.65);rated.blocks=rated.blocks.map((block,index)=>({...block,estimate:index<2?[.24,-.06,.54]:null}));
  const {html,text}=show('running',{stage:'proof',round:6,rounds:6,best,history:[],proof:rated});
  assert.match(text,/Opponent\nEstimated points gap\n95% range\nxG difference\n[^]*Rovers\n\+0\.24\n-0\.06 to \+0\.54\n\+0\.35\n\+0\.20\n\+0\.55\n120\nUnited\n—\n—\n\+0\.15\n/);
  assert.match(html,/<th title="估计积分需要每套至少 100 场">/);
 }
 assert.doesNotMatch(view.text,/\b([Hh]ome|[Aa]way|[Vv]enue)\b/);
 // One row per team quality as well, where several were played.
 {const contexts=settings.contexts;context.labMatchupNames={underdog:'劣势',even:'势均力敌'};settings.contexts=contexts.map((row,index)=>({...row,opponent:'Rovers',matchup:index<2?'underdog':'even'}));
  assert.match(show('running',{stage:'proof',round:6,rounds:6,best,history:[],proof:proof(2,'better',.35,.05,.65)}).text,/Opponent\nTeam quality\n[^]*Rovers\nUnderdog\n\+0\.35\n\+0\.20[^]*Rovers\nEvenly matched\n\+0\.15\n-0\.03/);
  settings.contexts=contexts;}
 // While the proof runs or is paused, the page gives the state so far, and no advice.
 for(const status of ['queued','running','paused']){
  view=show(status,{stage:'proof',round:6,rounds:6,best,history:[],proof:proof(2,'worse',-.3,-.6,-.05)});
  assert.match(view.text,/The new tactic is behind so far on estimated points:\nabout -0\.30 per match \(95% range -0\.60 to -0\.05\)\n/);
  assert.match(view.html,/best-verdict worse" title=/);assert.doesNotMatch(view.text,/Proven|keep your tactic|tried/);
 }
 view=show('running',{stage:'proof',round:6,rounds:6,best,history:[],proof:proof(2,'unclear',.1,-.2,.4)});
 assert.match(view.text,/No clear difference so far in estimated points:\nabout \+0\.10 per match \(95% range -0\.20 to \+0\.40\)\n/);
 assert.match(view.text,/Changes in the new tactic \(2\)/);assert.doesNotMatch(view.text,/keep your tactic|tried/);
 view=show('cancelled',{stage:'proof',round:6,rounds:6,best,history:[],proof:proof(2,'unclear',.1,-.2,.4)});
 assert.match(view.text,/Not proven: keep your tactic\. Estimated points per match \+0\.10 \(95% range -0\.20 to \+0\.40\)\./);
 assert.match(view.text,/Stopped early\.\n/);
 assert.doesNotMatch(view.html,/data-best-stop/);
 view=show('error',{stage:'proof',round:6,rounds:6,best,history:[],proof:proof(2,'better',.35,.05,.65)});
 assert.match(view.text,/Some matches failed, so the proof stopped early\. Continue the experiment to retry them\./);
 // Done.
 view=show('complete',{stage:'done',round:6,rounds:6,best,history:[],proof:proof(4,'worse',-.3,-.6,-.05),result:{verdict:'worse'}});
 assert.match(view.text,/Analysis complete/);
 // The verdict comes before what was searched.
 assert.ok(view.text.indexOf('Proven worse')<view.text.indexOf('changes to search'));
 // Only "better" is a recommendation. The tactic that was tried is folded away, still exportable.
 for(const [verdict,gain,low,high,figures] of [['worse',-.3,-.6,-.05,'-0\\.30 \\(95% range -0\\.60 to -0\\.05\\)'],['unclear',.1,-.2,.4,'\\+0\\.10 \\(95% range -0\\.20 to \\+0\\.40\\)']]){
  view=show('complete',{stage:'done',round:6,rounds:6,best,history:[],proof:proof(4,verdict,gain,low,high),result:{verdict}});
  assert.match(view.text,new RegExp((verdict==='worse'?'Proven worse':'Not proven')+': keep your tactic\\. Estimated points per match '+figures+'\\.'));
  assert.doesNotMatch(view.html,/button primary/);assert.doesNotMatch(view.text,/beats yours|Save the new tactic|Changes in the new tactic|Search's estimate/);
  assert.match(view.html,/<details data-fold-key="best-tried"><summary>[^<]*<\/summary><div class="best-actions"><button type="button" class="button" data-best-save="j1">/);
  assert.match(view.text,/The tactic that was tried\nExport tried tactic\nChanges that were tried \(2\)/);
 }
 view=show('complete',{stage:'done',round:6,rounds:6,best,history:[],proof:proof(4,'better',.35,.05,.65),result:{verdict:'better'}});
 assert.match(view.text,/Proven better: the new tactic beats yours by \+0\.35 estimated points per match \(95% range \+0\.05 to \+0\.65\), over 960 fresh matches\./);
 assert.match(view.html,/class="button primary" data-best-save="j1">/);assert.match(view.text,/Save the new tactic\nChanges in the new tactic \(2\)/);
 assert.doesNotMatch(view.html,/best-tried/);
 // Nothing found: the result as the planner gives it, with every figure empty and only the search matches played.
 view=show('complete',{stage:'done',round:6,rounds:6,matches:4040,total:4040,best:{options:[],gain:0,low:0,high:0},history:[],proof:null,
  result:{verdict:'none',options:[],gain:null,low:null,high:null,own:null,new:null,matches:null,look:0,looks:4}});
 assert.match(view.text,/Nothing found in this search\. This does not show your tactic is already the best\.\nNo proof matches were played, so no gain was measured\.\n4,040 matches played; 960 of the 5,000 planned were not used\./);
 assert.doesNotMatch(view.html,/data-best-more/);
 assert.doesNotMatch(view.html,/data-best-save/);assert.doesNotMatch(view.text,/Predicted|[+-]0\.\d\d|NaN|null|undefined|to prove/);
 assert.match(view.text,/\n2 changes to search$/);
 // The planner may offer a further search; the button names both the search and the proof a found tactic needs.
 view=show('complete',{stage:'done',round:6,rounds:6,matches:4040,total:4040,best:{options:[],gain:0,low:0,high:0},history:[],proof:null,
  result:{verdict:'none',offer:{kind:'search',search:960,proof:960,matches:1920,smallest:.2}}});
 assert.match(view.html,/data-best-more="search" data-best-job="j1" data-best-search="960" data-best-proof="960"/);
 assert.match(view.text,/Search further: 960 more matches, then up to 960 to prove what it finds/);
 // Proven, but the range begins low: the range leads and the measured figure follows.
 view=show('complete',{stage:'done',round:6,rounds:6,best,history:[],proof:proof(4,'better',.35,.05,.65),result:{verdict:'better',small:true}});
 assert.match(view.text,/Proven better, but the gain may be small: \+0\.05 to \+0\.65 points per match \(95% range, estimate \+0\.35\)\./);
 assert.match(view.html,/class="button primary" data-best-save="j1">/);
 // Beside the estimate: the points really won and the xG difference. Where the points contradict it beyond luck, one line says so.
 view=show('complete',{stage:'done',round:6,rounds:6,best,history:[],proof:proof(4,'better',.35,.05,.65),result:{verdict:'better'}});
 assert.match(view.text,/\nPer match, yours → new: points won 1\.30 → 1\.50 · xG difference \+0\.20 → \+0\.55 · 480 matches each\n/);assert.doesNotMatch(view.text,/speak against/);
 view=show('complete',{stage:'done',round:6,rounds:6,best,history:[],proof:{...proof(4,'better',.35,.05,.65),won:{own:1.5,new:1.3,against:true}},result:{verdict:'better'}});
 assert.match(view.text,/\nThe points really won speak against this estimate, by more than luck explains\.\n/);
 // Unclear and in favour: a second proof is offered, never started by itself.
 view=show('complete',{stage:'done',round:6,rounds:6,best,history:[],proof:proof(4,'unclear',.1,-.2,.4),result:{verdict:'unclear',offer:{kind:'proof',search:0,proof:2400,matches:2400,smallest:.12}}});
 assert.match(view.text,/Not proven: keep your tactic[^]*Prove further: up to 2,400 more matches/);
 assert.match(view.html,/data-best-more="proof"/);
 const about=english([...view.html.matchAll(/title="([^"]*)"/g)].map(match=>match[1]).join('<br>'));
 assert.match(about,/Each proof has its own 95% range\. If no change does anything, simulations call the tactic better by mistake in about 3% to 4% of cases with one proof and 4% to 5% with two; by a cautious estimate up to about 7% and 11%\./);
 assert.match(about,/Starting new experiments with the same tactic adds new chances of a false "better" each time\./);
 // Only a complete experiment offers it: not one cancelled while its finished matches are checked again.
 assert.doesNotMatch(show('cancelled',{stage:'done',round:6,rounds:6,best,history:[],proof:proof(4,'unclear',.1,-.2,.4),result:{verdict:'unclear',offer:{kind:'proof',search:0,proof:2400,matches:2400,smallest:.12}}}).html,/data-best-more/);
 // The second proof before its first check: no figure of its own, the first proof named as unclear.
 const firstProof=proof(4,'unclear',.1,-.2,.4);
 view=show('running',{stage:'again',round:6,rounds:6,best,history:[],proof:firstProof,again:proof(0,null,null,null,null)});
 assert.match(view.text,/Second proof · Check 1 of 4\nThe second proof is running and has no result yet\.\nThe first proof was unclear: \+0\.10 estimated points per match \(95% range -0\.20 to \+0\.40\), 480 matches each\. Only the second proof decides; the two are not combined\./);
 assert.doesNotMatch(view.html,/data-best-more/);
 // Until the second proof has decided, the tactic is one that was tried: no "new tactic", and nothing to stop and keep yet.
 assert.match(view.text,/Export tried tactic\nChanges that were tried \(2\)/);
 assert.doesNotMatch(view.text,/Export this tactic|Changes in the new tactic|Stop and keep this result/);
 view=show('running',{stage:'again',round:6,rounds:6,best,history:[],proof:firstProof,again:proof(1,'unclear',.06,-.5,.6)});
 assert.match(view.text,/Second proof · Check 2 of 4\nNo clear difference so far in estimated points:\nabout \+0\.06[^]*Export tried tactic\nStop and keep this result\nChanges that were tried \(2\)/);
 // Matches were just added: the old result stays, but the page does not call the analysis complete while it goes on.
 view=show('queued',{stage:'done',round:6,rounds:6,best,history:[],proof:firstProof,result:{verdict:'unclear',offer:{kind:'proof',search:0,proof:2400,matches:2400,smallest:.12}}});
 assert.match(view.text,/Find best tactic\nChecking the finished matches, then continuing\n/);assert.doesNotMatch(view.text,/Analysis complete/);assert.doesNotMatch(view.html,/data-best-more/);
 // The second proof decides, with the first shown below it; nothing is offered again.
 view=show('complete',{stage:'done',round:6,rounds:6,best,history:[],proof:firstProof,again:proof(4,'better',.3,.12,.48),result:{verdict:'better',small:false,offer:null,first:{}}});
 assert.match(view.text,/Proven better: the new tactic beats yours by \+0\.30 estimated points per match \(95% range \+0\.12 to \+0\.48\), over 960 fresh matches\.[^]*The first proof was unclear: \+0\.10 estimated points/);
 assert.doesNotMatch(view.html,/data-best-more/);assert.match(view.html,/class="button primary" data-best-save="j1">/);
 // A plan whose proof can end early: the total is the most it can be, until the proof has ended.
 {
  const open={...settings,plan:settings.plan},shown=(status,table,more)=>{
   const html=context.tacticalReport({id:'j1',status,completed:table?.matches,tactical_screen:{...open,...more},tactical_report:table});return {html,text:english(html)};};
  const base={round:6,rounds:6,best,history:[]},rest={kind:'rest',search:0,proof:720,matches:720,smallest:.17};
  assert.match(shown('running',null).text,/2 changes to search · at most 5,000 matches: 4,040 to search, up to 960 to prove/);
  assert.match(shown('running',{...base,stage:'proof',open_total:true,total:5000,proof:proof(1,'unclear',.1,-.2,.4)}).text,/at most 5,000 matches/);
  // After the third look nothing can end it any more.
  assert.match(shown('running',{...base,stage:'proof',open_total:false,total:5000,proof:proof(3,'unclear',.1,-.2,.4)}).text,/5,000 matches in all: 4,040 to search, 960 to prove/);
  const ended=(verdict,early,look,...figures)=>({...base,stage:'done',matches:4040+240*look,total:4040+240*look,open_total:false,proof:{...proof(look,verdict,...figures),early},result:{verdict,offer:{...rest,proof:960-240*look,matches:960-240*look}}});
  view=shown('complete',ended('better','clear',1,.8,.2,1.4));
  assert.match(view.text,/Proven better: the new tactic beats yours by \+0\.80 estimated points per match \(95% range \+0\.20 to \+1\.40\), over 240 fresh matches\./);
  assert.match(view.text,/The proof ended early, after 240 of 960 matches, because the answer was clear\. That is why the range is wide, and the true difference may be smaller than estimated\./);
  assert.match(view.text,/\nPlay the rest of the proof: 720 more matches\n/);assert.match(view.html,/data-best-more="rest" data-best-job="j1" data-best-search="0" data-best-proof="720"/);
  assert.match(view.text,/2 changes to search · 4,280 matches played: 4,040 to search, 240 to prove/);
  assert.match(english([...view.html.matchAll(/title="([^"]*)"/g)].map(match=>match[1]).join('<br>')),/The range after the last match then counts, and the answer may change\./);
  view=shown('complete',ended('worse','clear',2,-.5,-.9,-.1));
  assert.match(view.text,/Proven worse: keep your tactic\. Estimated points per match -0\.50 \(95% range -0\.90 to -0\.10\)\.[^]*after 480 of 960 matches/);
  view=shown('complete',ended('unclear','behind',2,-.05,-.4,.3));
  assert.match(view.text,/Not proven: keep your tactic\.[^]*The proof ended early, after 480 of 960 matches, because the new tactic was not ahead\. That is why the range is wide\.\nPlay the rest of the proof: 480 more matches/);
  for(const forecast of [/redict/,/expect/i,/likely/i])assert.doesNotMatch(view.text,forecast);
  // While the rest is played the total is certain; afterwards the whole plan was played and nothing says "early".
  view=shown('running',{...base,stage:'proof',open_total:false,total:5000,proof:{...proof(1,'better',.8,.2,1.4),early:null}},{more:['rest']});
  assert.match(view.text,/Check 2 of 4[^]*5,000 matches in all: 4,040 to search, 960 to prove/);assert.doesNotMatch(view.text,/ended early|including those added|Proven/);
  assert.match(view.text,/The new tactic is ahead so far on estimated points:\nabout \+0\.80/);
  // So does a proof that had ended, from the moment its rest is added.
  view=shown('queued',ended('better','clear',1,.8,.2,1.4),{more:['rest']});
  assert.match(view.text,/ahead so far/);assert.doesNotMatch(view.text,/Proven|ended early|Save the new tactic/);
  assert.match(shown('complete',ended('better','clear',1,.8,.2,1.4)).text,/Proven better/);
  view=shown('complete',{...base,stage:'done',matches:5000,total:5000,open_total:false,proof:{...proof(4,'unclear',.1,-.1,.3),early:null},result:{verdict:'unclear',offer:null}},{more:['rest']});
  assert.match(view.text,/Not proven[^]*5,000 matches in all/);assert.doesNotMatch(view.text,/ended early|Play the rest/);
  // The whole proof takes back what an earlier check had proven: the page says so, and only then.
  const taken=(verdict,earlier,status='complete',stage='done')=>shown(status,{...base,stage,matches:5000,total:5000,open_total:false,proof:{...proof(stage==='done'?4:3,verdict,.1,-.1,.3),early:null,earlier},result:{verdict,offer:null}},{more:['rest']}).text;
  assert.match(taken('unclear','better'),/Not proven: keep your tactic[^]*\nAn earlier check had proven it better; the whole proof does not\.\n/);
  for(const text of [taken('better','better'),taken('unclear','unclear'),taken('unclear',null),taken('unclear','better','running','proof')])assert.doesNotMatch(text,/earlier check/);
  // The second proof, ended early as well; the added matches are counted as played.
  const first=proof(4,'unclear',.1,-.2,.4);
  view=shown('complete',{...base,stage:'done',matches:5600,total:5600,open_total:false,proof:first,again:{...proof(1,'better',.5,.1,.9),total:2400,matches:{own:300,new:300},early:'clear'},
   result:{verdict:'better',first:{},offer:{kind:'again_rest',search:0,proof:1800,matches:1800,smallest:.1}}},{more:['proof']});
  assert.match(view.text,/ended early, after 600 of 2,400 matches[^]*The first proof was unclear[^]*Play the rest of the proof: 1,800 more matches/);
  assert.match(view.html,/data-best-more="again_rest"/);assert.match(view.text,/5,600 matches in all, including those added/);
  assert.match(shown('running',{...base,stage:'again',matches:5600,total:7400,open_total:true,proof:first,again:proof(1,'unclear',.1,-.4,.6)},{more:['proof']}).text,/at most 7,400 matches, including those added/);
  // The button asks first, and says what the added matches do.
  const asked=[],button={dataset:{bestMore:'rest',bestJob:'j1',bestSearch:'0',bestProof:'720',bestSmallest:'.17'}};
  context.confirm=text=>{asked.push(context.window.FM27I18n.translate(text));return false;};
  context.view='results';const all=context.$$;context.$$=selector=>selector==='[data-best-more]'?[button]:[];context.bind();await button.onclick();
  button.dataset.bestMore='proof';await button.onclick();context.$$=all;
  assert.match(asked[0],/^This plays the 720 matches left of the proof\. The range after the last one then counts, and the answer may change\. Start now\?$/);
  assert.match(asked[1],/^Prove further plays up to 720 fresh matches/);
 }
 // The totals line counts added matches once there are any.
 {
  const added={...settings,more:['proof']},html=context.tacticalReport({id:'j1',status:'complete',completed:7400,total:7400,tactical_screen:added,
   tactical_report:{stage:'done',round:6,rounds:6,total:7400,best,history:[],proof:firstProof,again:proof(4,'better',.3,.12,.48),result:{verdict:'better'}}});
  assert.match(english(html),/2 changes to search · 7,400 matches in all, including those added/);assert.doesNotMatch(english(html),/5,000 matches in all/);
 }
 assert.match(fs.readFileSync(path.join(ui,'batch.js'),'utf8'),/workerEndpoints=new Set\(\[[^\]]*'\/api\/jobs\/best-more'/);
 // An experiment from another version of the plan.
 view=show('complete',null);
 assert.match(english(context.tacticalReport({id:'j',status:'complete',earlier_version:true,tactical_screen:settings})),/earlier version/);
 // A result saved by an earlier version opens as saved, with its own depth and verdict, and offers nothing to continue.
 {
  const deep={...settings,plan:{...settings.plan,search:16160,proof:3840,total:20000}},old={id:'j',earlier_version:true,tactical_screen:deep};
  const table={stage:'done',round:6,rounds:6,best,history:[],proof:proof(4,'unclear',.1,-.2,.4),result:{verdict:'unclear',offer:{kind:'proof',search:0,proof:3840,matches:3840,smallest:.12}}};
  delete table.proof.won;
  const html=context.tacticalReport({...old,status:'complete',tactical_report:table}),text=english(html);
  assert.match(text,/Made with an earlier version; it can't be continued in this one\./);assert.match(text,/20,000 matches in all: 16,160 to search, 3,840 to prove/);
  assert.match(text,/Judged by xG difference in an earlier version: not proven\.\nYour tactic's xG difference \+0\.20/);assert.doesNotMatch(text,/points/);assert.match(text,/Changes that were tried \(2\)/);assert.doesNotMatch(html,/data-best-more/);
  assert.match(english(context.tacticalReport({...old,status:'complete',tactical_report:{...table,again:{...proof(4,'better',.3,.01,.6),won:undefined},result:{verdict:'better'}}})),/Judged by xG difference in an earlier version: proven better\./);
  assert.doesNotMatch(english(context.tacticalReport({...old,status:'error',tactical_report:{...table,stage:'proof',proof:proof(2,'unclear',.1,-.2,.4),result:undefined}})),/Continue the experiment/);
 }
 // Two players who swap places are one row; other changes are a row each, and the counts follow.
 {
  const cell=(slot,player,from,to)=>({kind:'cell',phase:0,slot,player,position:to,role:3,group:'位置与角色',option:'Standard',baseline_option:'Standard',baseline_position:from,adjustments:[],factor:slot});
  const swapped={...settings,options:[cell(5,'Ann','MC','AMC'),cell(8,'Bea','AMC','MC'),settings.options[1]]},found={...best,options:[0,1,2],changes:[[0,1],[2]]};
  const html=context.tacticalReport({id:'j1',status:'complete',tactical_screen:swapped,tactical_report:{stage:'done',round:6,rounds:6,best:found,history:[{round:1,matches:2000,gain:.3,low:0,high:.6,options:[0,1,2],changes:[[0,1],[2]]}],proof:proof(4,'better',.35,.05,.65),result:{verdict:'better'}}});
  assert.match(english(html),/Changes in the new tactic \(2\)/);
  const rows=html.match(/<table class="best-changes">[^]*?<tbody>([^]*?)<\/tbody>/)[1].match(/<tr>[^]*?<\/tr>/g);
  assert.equal(rows.length,2);
  for(const text of ['Ann','Bea','Attacking Midfielder','Central Midfielder','互换位置'])assert.ok(rows[0].includes(text),text);
  // A changed role names the position once, beside the player; a new position stands before the role.
  const role={...cell(5,'Ann','MC','MC'),option:'Playmaker',baseline_option:'Box-to-Box'},one=english(context.tacticalReport({id:'j2',status:'complete',tactical_screen:{...settings,options:[role,cell(8,'Bea','AMC','MC')]},tactical_report:{stage:'done',round:6,rounds:6,best:{...best,options:[0,1],changes:undefined},history:[],proof:proof(4,'better',.35,.05,.65),result:{verdict:'better'}}}));
  assert.equal(one.match(/Central Midfielder/g).length,2);assert.match(one,/Playmaker\s+Box-to-Box/);assert.match(one,/Your tactic/);
  assert.match(html,/<td>2<\/td><\/tr><\/tbody><\/table><\/div><\/details>/);
 }
 // So are those of a proof, which are not in its matches but were played.
 view=show('complete',{stage:'done',round:6,rounds:6,best,history:[],proof:{...proof(1,'better',.8,.1,1.5),early:'clear',matches:{own:118,new:118},unusable:4},result:{verdict:'better'}});
 assert.match(view.text,/Matches left out of the proof: 4, without goals, shots or shots on target, or without a partner on the same seed\./);assert.match(view.text,/after 240 of 960 matches/);assert.match(view.text,/118 matches each/);
 // Matches a search by points could not use are counted, in the search and after it; without any there is no line.
 {
  const search={stage:'search',round:3,rounds:6,best,history:[],proof:null},done={stage:'done',round:6,rounds:6,best,history:[],proof:proof(4,'better',.35,.05,.65),result:{verdict:'better'}};
  for(const table of [search,done]){
   assert.match(show('running',{...table,unusable:1204}).text,/Matches left out of the search: 1,204, without goals, shots or shots on target\./);
   assert.equal(show('running',{...table,unusable:0}).html,show('running',table).html);
  }
  assert.equal(english('最多只有 800 场搜索比赛可用（共 2000 场），无法继续搜索：1200 场没有进球、射门或射正数据。'),
   'The search cannot go on. At most 800 of its 2000 matches can be used: 1200 have no goals, shots or shots on target.');
 }
 // A proven result reads the same with the search's estimate and without.
 {
  const step={round:1,matches:2000,options:[0]},old={gain:.3,low:-.04,high:.6},found={options:[0,1]};
  for(const rest of [{stage:'done',round:6,proof:proof(4,'better',.35,.05,.65),result:{verdict:'better'}}])
   assert.equal(show('complete',{rounds:6,...rest,best:{...found,...old},history:[{...step,...old}]}).html,show('complete',{rounds:6,...rest,best:found,history:[step]}).html);
 }
 // The other labs keep their own report.
 assert.equal(context.jobProgress({completed:1200,total:5000,projected:5000,status:'running',tactical_screen:settings}),'1,200 / 5,000');
 // An open total is "at most" while the experiment is not complete, in every place that shows it.
 {
  const job={completed:1200,total:5000,projected:5000,open_total:true,status:'running'},translate=context.window.FM27I18n.translate;
  assert.equal(context.jobProgress(job),'1,200 / 最多 5,000');assert.equal(context.jobProgress({...job,completed:4280,total:4280,status:'complete'}),'4,280 / 4,280');
  assert.equal(translate(context.jobProgress(job)),'1,200 of at most 5,000');assert.equal(translate('正在模拟 '+context.jobProgress(job)),'Simulating 1,200 of at most 5,000');
  assert.equal(translate('已暂停 '+context.jobProgress(job)),'Paused 1,200 of at most 5,000');assert.equal(translate(context.jobProgress(job)+' 场'),'1,200 of at most 5,000 matches');
 }
 console.log('Find best tactic report states and English text verified');
})().catch(error=>{console.error(error);process.exit(1);});
// The Lab page has Find best tactic first and five labs for one change, with the open one marked for sight and for assistive tools.
{
 const read=name=>fs.readFileSync(path.join(ui,name),'utf8'),source=read('tactical-analysis.js');
 const context=vm.createContext({});
 vm.runInContext(source.slice(source.indexOf('const labTabNames'),source.indexOf('let labKind'))+source.slice(source.indexOf('function labTabs'),source.indexOf('// A lab')),context);
 const tabs=context.labTabs('attribute');
 assert.deepEqual([...tabs.matchAll(/data-lab-kind="(\w+)"/g)].map(match=>match[1]),['best','role','position','player','team','attribute']);
 assert.equal((tabs.match(/aria-pressed="true"/g)||[]).length,1);
 // Every lab is drawn on the page, none in a window of its own.
 for(const file of ['attribute-analysis.js','best-page.js','tactical-analysis.js'])assert.match(read(file),/labPane\('/,file);
 assert.match(source,/kind==='attribute'\)openAttributeScreen\(\);else if\(kind==='best'\)openBestTactic\(\);else openTacticalLab\(kind\)/);
}
