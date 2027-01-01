// The comparison of several tactics: what the form sends, the ranking, the grid, more matches and the export.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const ui=path.join(__dirname,'../src/tactics_ui'),read=name=>fs.readFileSync(path.join(ui,name),'utf8');
const results=read('experiment-results.js'),labs=read('tactical-analysis.js'),form=read('tactic-experiment.js');
const fields={'#seed-mode':{value:'fixed'},'#seed':{value:'42'},'#workers':{value:'4'}};
const tactic=name=>({tactic_name:'x',mentality:name.length,instructions:{},phases:[]});
const rows=['One','Two','Three'].map(name=>({name,tactic:tactic(name)}));
const c=vm.createContext({structuredClone,esc:String,fmt:x=>Number(x).toFixed(2),FM27I18n:{language:'en',translate:x=>x,label:x=>x},
 labMatchupNames:{even:'实力相当',underdog:'弱队'},labConditionsSummary:()=>'',bind(){},tacticalReport:()=>'other',$:key=>fields[key]??null,$$:()=>[],view:'other',
 localStorage:{getItem:()=>null},history:[],openTacticList(){},poolData:()=>({profile:'p',entries:['old']}),clone:value=>structuredClone(value),
 state:{rules:'lab',teams:[{name:'A',players:[1],native_source_plan:'signed',tactic_name:'board'},{name:'B'}]},ticked:{test:rows,opponent:rows.slice(1)}});
c.tacticsTaking=box=>c.ticked[box];
vm.runInContext(labs.slice(labs.indexOf('function sortHeader'),labs.indexOf('const automaticHelp'))
 +results.slice(results.indexOf('const abT95'),results.indexOf('// Matches from the tested team'))
 +results.slice(results.indexOf('const abNumber'),results.indexOf('function abVerdict'))+read('tactic-table.js')+read('compare-results.js')
 +form.slice(0,form.indexOf('function tacticTestForm('))+';this.choose=value=>{tacticTest={...tacticTest,...value};};',c);
const plain=value=>JSON.parse(JSON.stringify(value));

// What the form sends: every ticked tactic once, and the ticked opponents as the mix.
c.choose({matches:100,qualities:['even','underdog'],both:true,drop:true});
let sent=plain(c.tacticTestPayload());
assert.deepEqual([sent.plan,sent.tactics.map(row=>row.name),sent.scenario.away_tactic_pool.entries.map(row=>row.name),sent.scenario.away_tactic_pool.enabled],['compare',['One','Two','Three'],['Two','Three'],true]);
assert.deepEqual([sent.matches,sent.drop,sent.home_away,sent.players,sent.matchups,sent.first_seed,sent.workers],[100,true,true,'automatic',['even','underdog'],42,4]);
c.choose({qualities:[]});assert.equal(c.tacticTestPayload().players,'edited');
// Two tactics: the board's A/B comparison. The first is the reference, and the board's own tactic is left as it is.
c.ticked.test=rows.slice(0,2);c.choose({qualities:['even','underdog']});
const pair=plain(c.tacticPairPayload());
assert.deepEqual([pair.reference.teams[0].tactic_name,pair.scenario.teams[0].tactic_name,pair.count,pair.home_away,pair.matchups],['One','Two',25,true,['even','underdog']]);
assert.deepEqual([pair.scenario.teams[0].players,pair.scenario.teams[0].native_source_plan,pair.reference.scenario],[[1],undefined,undefined]);
assert.equal(pair.plan,undefined);assert.equal(c.state.teams[0].tactic_name,'board');assert.equal(c.state.away_tactic_pool,undefined);

// The results: three tactics against two opponents, one of them a tested tactic.
const columns=['matches','net','variance','freedom','xg','xga','gf','ga','points'],figures=(net,matches=40,variance=.01)=>[matches,net,variance,30,1.5+net,1.5,2,1,1.4];
const job=(stage='done',status='complete')=>({id:'j'+stage+status,status,tactical_screen:{compare:1,tactics:[{name:'Wing'},{name:'Press'},{name:'Block'}],opponent_names:['Press','Wall'],opponent_tactics:[1,null],
 contexts:[{matchup:'even',reverse:0},{matchup:'even',reverse:1},{matchup:'even',reverse:0},{matchup:'even',reverse:1}],plan:{each:10},shared:true,drop:false},
 tactical_report:{stage,matches:120,round:1,rounds:1,dropped:[null,null,null],columns,leader:1,behind:[0],
  tactics:[{figures:figures(-.4)},{figures:figures(.3)},{figures:figures(.2)}],pairs:[[],[[.02,50]],[[.02,50],[.02,50]]],
  groups:{matchups:[[figures(-.4)],[figures(.3)],[figures(.2)]],venues:[0,1,2].map(()=>[figures(.1),figures(.2)]),opponents:[[figures(-.5),figures(-.3)],[figures(0,10,0),figures(.6)],[figures(.1),null]]}}});
const text=html=>html.replace(/<[^>]*>/g,' ').replace(/\s+/g,' ').trim(),done=job();
let html=c.tacticalReport(done);
assert.doesNotMatch(html,/NaN|undefined|null/);assert.doesNotMatch(html,/共同情境/);
assert.match(text(html),/Press 净 xG 最高。 与它无法区分（1 套）： Block/);
const order=html=>[...html.matchAll(/<\/i><span translate="no">(\w+)/g)].map(x=>x[1]).join();
assert.equal(order(html),'Press,Block,Wing');
// Behind is said only when all matches are done, and nothing can be added before.
assert.equal(html.match(/>落后</g).length,1);assert.match(html,/继续比赛（2）/);assert.equal(html.match(/data-compare-tick="\d" checked/g).length,2);
const playing=c.tacticalReport(job('search','running'));
assert.doesNotMatch(playing,/落后|data-compare-more/);assert.match(text(playing),/目前净 xG 最高： Press/);
// A page opened while it played ticks the right tactics once it is done.
const same={...done,id:'later'};c.tacticalReport({...job('search','running'),id:'later'});assert.match(c.tacticalReport(same),/继续比赛（2）/);
// A difference has the sign of the row, whichever tactic is the reference.
const difference=(reference,tactic)=>{c.compareView(done).reference=String(reference);return plain(c.compareModel(done)).rows.find(row=>row.id===String(tactic)).difference;};
assert.ok(Math.abs(difference(0,1).value-.7)<1e-9);assert.ok(Math.abs(difference(1,0).value+.7)<1e-9);assert.equal(difference(1,1),null);
c.compareView(done).reference='';c.compareView(done).open.add('1');html=c.tacticalReport(done);
assert.match(html,/实力相当/);assert.match(html,/>主场</);
// The grid: a tactic against itself is named as such, and a cell without matches is a dash.
assert.match(html,/title="同一套战术">0\.00/);assert.match(html,/<td>—<\/td>/);assert.match(html,/95% 区间 \+0\.40 ～ \+0\.80 · 40 场/);
const csv=c.compareCsv(done).split('\r\n');
assert.equal(csv.length,4+1+1+6);assert.match(csv[1],/^"Press"/);assert.match(csv[6],/"Press","Press","10"/);
assert.equal(c.tacticalReport({tactical_screen:{}}),'other');
// Against the leader, a range as wide as the verdict asks for; against any other tactic the plain one.
const wide=c.tacticRange({value:-.1,variance:.01,freedom:50,critical:3},'value');assert.ok(Math.abs(wide[0]+.4)<1e-9&&Math.abs(wide[1]-.2)<1e-9);
assert.ok(c.tacticRange({value:-.1,variance:.01,freedom:50},'value')[1]<.11);
const limits=job();limits.tactical_report.critical=[3,null,3];
assert.equal(c.compareDifference(limits.tactical_report,0,1).critical,3);assert.ok(!c.compareDifference(limits.tactical_report,0,2).critical);
console.log('Tactic comparison verified');
