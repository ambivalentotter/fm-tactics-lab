// The distributions table, the results' key figure and state line, and the small menus of the calmer pages.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),{tacticNames}=require('./page_stub.cjs');
const read=name=>fs.readFileSync(path.join(__dirname,'../src/tactics_ui',name),'utf8');
const part=(text,start,end)=>text.slice(text.indexOf(start),text.indexOf(end));
const events=read('match-events.js');
const c=vm.createContext({esc:String,document:{addEventListener(){}},labMatchupNames:{underdog:'劣势',favourite:'优势'},eventPosition:id=>'P'+id,
 resultPlayerName:p=>p.name,select:(options,value,attributes)=>`<select ${attributes}>${options.map(o=>`<option>${o.label}</option>`).join('')}</select>`});
vm.runInContext(part(events,'const distributionChoice','const saveLeaderboardCache')+';Object.assign(globalThis,{distributionChoice,distributionRows,distributionVariants,eventDistribution,distributionBody})',c);

// The tested team plays side 0 at home and side 1 away; the same player has another number there.
const player=(side,native_id,name,goals)=>({side,native_id,name,goals,assists:1,own_goals:0,yellow_cards:0,red_cards:0});
const place=(side,ip_position,goals)=>({side,ip_position,oop_position:ip_position,goals,assists:0,own_goals:0,yellow_cards:0,red_cards:0});
const data=(players,positions,unverified=0)=>({matches_with_events:10,unverified_goal_matches:unverified,unverified_card_matches:0,players,positions});
const job={id:'x',schedule:{},distributions:{}};
['underdog','favourite'].forEach((matchup,q)=>['H','A'].forEach(venue=>{
 const tested=+(venue==='A'),label=`B_${q}_${venue}`;
 job.schedule[label]={group:'B',venue,matchup,tested_side:tested};
 job.distributions[label]=data([player(tested,tested?501:11,'Own striker',3),player(1-tested,tested?11:501,'Their striker',2),player(1-tested,tested?12:502,'Own striker',1)],[place(tested,9,3),place(1-tested,9,3)]);
}));
const figures=(position=false)=>Array.from(c.distributionRows(c.distributionVariants(job),position),row=>[row.person.name??row.person.ip_position,row.goals]);
assert.deepEqual(figures(),[['Own striker',12],['Their striker',8],['Own striker',4]]);
assert.deepEqual(figures(true),[[9,12],[9,12]]);
// Two players of one name in the same team are never added together.
const twins={id:'t',distributions:{B:data([player(0,1,'Twin',2),player(0,2,'Twin',1)],[])}};
assert.equal(c.distributionRows(c.distributionVariants(twins),false).length,2);
// One closed section with the totals; a selector only where there is a choice.
const html=c.eventDistribution(job);
assert.equal(html.match(/<table/g).length,1);assert.match(html,/^<details class="card ab-more event-distribution" data-fold-key="event-distribution"><summary>/);
assert.match(html,/40 场有事件记录/);assert.match(html,/球队实力/);assert.doesNotMatch(html,/场地|[主客]场/);assert.doesNotMatch(html,/战术 A/);
assert.doesNotMatch(c.eventDistribution(twins),/球队实力/);
assert.equal(c.eventDistribution({id:'n',distributions:{}}),'');
c.distributionChoice.set('x',{quality:'underdog'});
assert.match(c.distributionBody(job),/20 场有事件记录/);assert.doesNotMatch(c.distributionBody(job),/未通过核对/);
job.distributions.B_0_A.unverified_goal_matches=1;assert.match(c.distributionBody(job),/未通过核对/);

// The key figures start with points and xG difference, each with its range; without a range they say so. A comparison has them in its report.
const results=read('experiment-results.js');
const r=vm.createContext({esc:String,fmt:x=>x.toFixed(2),pct:x=>(x*100).toFixed(1)+'%',history:[],FM27I18n:{label:x=>x,translate:x=>x},bind(){},
 comparedName:(job,group)=>group==='A'?'战术 A':'战术 B',isComparison:j=>j.mode==='comparison',careerResultScope:()=>null,sortHeader:()=>"",});
vm.runInContext(tacticNames+part(results,'const historyBaselines','// The past experiment a result'),r);
const metrics={n:40,wins:13,draws:7,losses:20,win_rate:.325,win_interval:[.2,.48],goals_for:1,goals_against:1,points:1.1};
const overview=more=>r.experimentOverview({id:'o',status:'complete',metrics:{B:metrics},tactic_snapshots:{B:{name:'T'}},...more});
const runs=(variant,...differences)=>differences.map((xg,seed)=>({variant,seed,result:{score:[1,0]},statistics:{teams:[{xg},{xg:0}]}}));
const shown=overview({runs:runs('B',.5,1.5,1)}),[,low,high]=/95% 区间 ([+-][\d.]+) ～ ([+-][\d.]+)/.exec(shown);
assert.ok(shown.indexOf('场均实得积分')<shown.indexOf('场均净 xG')&&shown.indexOf('场均净 xG')<shown.indexOf('胜率')&&shown.includes('<strong>+1.00</strong>')&&low<1&&high>1);
// Points of the matches shown: won, drawn, lost; the range stays within 0 to 3.
assert.match(overview({runs:runs('B',1,1,1).map((run,i)=>({...run,result:{score:[[1,0],[1,1],[0,1]][i]}}))}),/场均实得积分<\/small><strong>1\.33<[^]*?95% 区间 0\.00 ～ 3\.00/);
assert.match(overview({runs:runs('B',.5)}),/还不能给出 95% 区间/);
assert.doesNotMatch(overview({runs:[{variant:'B',seed:1,result:{score:[1,0]}}]}),/场均净 xG/);
assert.doesNotMatch(overview({mode:'comparison',runs:[...runs('A',1,2),...runs('B',1,3)]}),/<small>场均净 xG/);
assert.doesNotMatch(shown,/战术 B/);

// The state line keeps the count of failed matches, the error and the way to resume.
const s=vm.createContext({barJob:null,stopping:null,pausing:null,resumeNote:()=>'',runSpeed:()=>'',isTacticComparison:()=>false,resultsView:()=>'',bind(){},isComparison:()=>false,jobProgress:j=>j.completed+' / '+j.total,unknownDuty:()=>'',scenarioLabel:String,matchTactics:()=>[],esc:String});
vm.runInContext('let selectedJob;'+part(read('batch.js'),'const formatDuration','bind=function')+';globalThis.show=j=>{selectedJob=j;return resultsView()}',s);
const state=s.show({id:'f',batch_schema:1,status:'interrupted',completed:900,total:1000,failures:[{},{}],error:'engine stopped',elapsed_seconds:5,workers:4});
for(const text of ['实验已中断','900 / 1000','失败 2 场','engine stopped','batch-resume','batch-csv','export-results'])assert.ok(state.includes(text),text);
assert.equal(state.match(/<strong>/g).length,1);
// What a run was played for: one tactic, several, or changes to one.
{
 const about=job=>{const html=s.show({id:'r',batch_schema:1,status:'complete',completed:4,total:4,workers:1,runtime_mode:'reused_native_worker',...job});return html.slice(html.indexOf('关于本次运行'),html.indexOf('run-state-actions'));};
 assert.match(about({}),/一套战术的比赛/);assert.match(about({tactical_screen:{}}),/测试对一套战术的改动/);assert.match(about({attribute_screen:{}}),/测试球员属性的改动/);
 s.isTacticComparison=()=>true;assert.match(about({tactical_screen:{tactics:[1,2,3]}}),/3 套战术对相同的对手/);s.isTacticComparison=()=>false;
}

// Every setting is in the bar, which is the same on every page; the page opens with both engine and data folder hidden.
const calm=read('calm.js'),page=read('index.html'),app=read('app.js');
for(const [,id] of page.slice(page.indexOf('class="run-inputs"')).split('id="run-progress"')[0].matchAll(/<(?:input|select|button)[^>]* id="([^"]+)"/g))assert.ok(calm.includes(`'${id}'`)||calm.includes(`'#${id}'`),id);
for(const id of ['experiment-name','run-venues','run-familiarity','quick-score-mode','event-telemetry'])assert.ok(calm.includes(id),id);
assert.match(page,/id="engine-settings"[^>]* hidden/);
// A match is marked only when its scorers or cards failed their check.
vm.runInContext(app.match(/const unverifiedEvents=.*/)[0]+';globalThis.unverifiedEvents=unverifiedEvents',s);
assert.deepEqual([{},{events:{scorers_verified_against_native_totals:true}},{events:{scorers_verified_against_native_totals:false}},{events:{cards_verified_against_native_totals:false}}].map(s.unverifiedEvents),[false,false,true,true]);
// One way to the tactics: the bar's button. No part of the bar for a reference or an opponent mix beside it.
const everything=fs.readdirSync(path.join(__dirname,'../src/tactics_ui')).filter(name=>/\.(js|html)$/.test(name)).map(read).join('\n');
assert.doesNotMatch(everything,/save-reference|remove-reference|random-mode|random-manage|对手战术组合|保存当前为对照|A\/B 对照|id="compare"/);
assert.match(calm,/main\.append\(label\('count'\),tacticsButton/);assert.doesNotMatch(calm,/compare/);
// A click on the other phase's board edits that phase, except on a player or at the end of a drag that began on one.
const desktop=read('desktop.js'),board={dataset:{board:'1'}},target=slot=>({target:{closest:()=>slot||null}});
const d=vm.createContext({board,$$:selector=>selector==='[data-board]'?[board]:[],render(){d.renders++;},renders:0});
vm.runInContext('let phase=0;'+part(desktop,'function desktopBindDrag','const desktopBindPrevious')+';desktopBindDrag();globalThis.phaseNow=value=>value===undefined?phase:phase=value;',d);
board.onpointerdown(target('slot'));board.onclick(target());assert.equal(d.phaseNow(),0);
board.onpointerdown(target());board.onclick(target('slot'));assert.equal(d.phaseNow(),0);
board.onpointerdown(target());board.onclick(target());assert.deepEqual([d.phaseNow(),d.renders],[1,1]);
board.onclick(target());assert.equal(d.renders,1);
// The menu order, and every lab on the Lab page.
assert.ok(page.indexOf('data-view="lab"')>0&&page.indexOf('data-view="lab"')<page.indexOf('data-view="results"'));
const labs=read('tactical-analysis.js'),l=vm.createContext({teamSwitch:()=>''});
vm.runInContext(part(labs,'const labTabNames','let labKind')+"let labKind='best';"+part(labs,'function labTabs','// A lab')+labs.match(/function labPage\(\).*/)[0]+';globalThis.view=labPage()',l);
assert.equal(l.view.match(/data-lab-kind/g).length,6);assert.doesNotMatch(l.view,/undefined/);
console.log('ok');
