const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const {tacticNames}=require('./page_stub.cjs');
const ui=path.join(__dirname,'../src/tactics_ui');
function fragment(file,start,end){const text=fs.readFileSync(path.join(ui,file),'utf8');return text.slice(text.indexOf(start),end?text.indexOf(end,text.indexOf(start)):undefined);}
function context(values){return vm.createContext(values);}
test('the active tactic uses the global list index and a manual choice survives redraws',()=>{
 const saveRoster={tactics:[
  {index:4,name:'4-3-3-0',available:true},
  {index:5,name:'4-1-5-0',available:true,selected:true},
  {index:'board',name:'Board',available:true},
 ]};
 const c=context({saveRoster,saveLoaded:{tactic_index:5},esc:String});
 vm.runInContext(fragment('save-mode.js','function storedTacticChoice','function drawSaveMode'),c);
 saveRoster.tacticChoice=c.storedTacticChoice(saveRoster,null);
 assert.equal(saveRoster.tacticChoice,'5');
 assert.match(c.storedTacticOptions(saveRoster),/value="5" selected>存档选中 · 4-1-5-0/);
 assert.equal(c.unappliedTactic(),false);
 saveRoster.tacticChoice='4';
 assert.match(c.storedTacticOptions(saveRoster),/value="4" selected>4-3-3-0/);
 assert.equal(c.unappliedTactic(),true);
 assert.equal(c.storedTacticChoice(saveRoster,{tactic_index:4}),'4');
 assert.equal(c.storedTacticChoice(saveRoster,{tactic_index:'board'}),'board');
 delete saveRoster.tactics[1].selected;
 assert.equal(c.storedTacticChoice(saveRoster,null),'');
});
test('a kept set piece is compared in the place of the one tested, for its own situation only',()=>{
 const c=context({side:0,spType:'corner',spVariant:1,esc:String,clone:structuredClone});
 vm.runInContext(fragment('setpieces.js','let spKeptRoutine','function spKeptControl')+'globalThis.kept=()=>spKept();',c);
 assert.equal(c.kept(),null);
 vm.runInContext("spKeptRoutine={side:0,type:'corner',routine:{name:'Old'},compare:true}",c);
 const scenario={teams:[{setpieces:{routines:{corner:[{name:'First'},{name:'New'}]}}}]};
 const reference=c.spKeptScenario(scenario,c.kept());
 assert.deepEqual(reference.teams[0].setpieces.routines.corner.map(row=>row.name),['First','Old']);
 assert.equal(scenario.teams[0].setpieces.routines.corner[1].name,'New');
 c.spType='throw';assert.equal(c.kept(),null);c.spType='corner';c.side=1;assert.equal(c.kept(),null);
});
test('the form of a lab is laid out in two steps, once, and Find best tactic keeps its own',()=>{
 const element=mark=>({mark,className:'',children:[],matches:all=>all.includes(mark),append(...nodes){this.children=this.children.filter(node=>!nodes.includes(node));this.children.push(...nodes);}});
 const form=element('form');form.classList={add(name){form.className=name;}};form.querySelector=()=>form.children.some(child=>child.className.includes('lab-step'))||null;
 const parts=['[choice]','[data-lab-conditions]','[players]','.tactical-lab-toggles','.dialog-actions'].map(element);form.append(...parts);
 const append=form.append;form.append=(...nodes)=>{form.children=[];append.apply(form,nodes);};
 const c=context({document:{createElement:()=>element('section')}});
 vm.runInContext(fragment('tactical-analysis.js','function labSteps','// change(kind)'),c);
 const pane={querySelector:wanted=>{assert.equal(wanted,'form:not(.best-form)');return form;}};
 c.labSteps(pane);c.labSteps(pane);
 assert.equal(form.className,'lab-form');
 assert.deepEqual(form.children.map(step=>[/<\/i>(.*)<\/h2>/.exec(step.innerHTML)[1],...step.children.map(part=>part.mark)]),
  [['测试什么','[choice]','[players]'],['对手、场数与开始','[data-lab-conditions]','.tactical-lab-toggles','.dialog-actions']]);
 c.labSteps({querySelector:()=>null});
});
test('result overview identifies both tactic snapshots and compares B with a compatible past experiment',()=>{
 const metrics=(rate,conceded)=>({n:100,wins:40,draws:20,losses:40,win_rate:rate,
  win_interval:[.30,.50],goals_for:1,goals_against:conceded,points:1.4});
 const job=(id,created,settings,sample,rate,conceded)=>({id,created,name:id,status:'complete',
  comparison_context:{settings,sample},metrics:{B:metrics(rate,conceded)}});
 const now={...job('Now',5,'same','new',.432,.9), mode:'comparison',
  tactic_snapshots:{A:{name:'Same FMF',strategy:'a'},B:{name:'Same FMF',strategy:'b'}}};
 const same=job('Earlier',2,'same','old',.4,1.1);
 const different=job('Different opponent',4,'other','new',.5,.8);
 const c=context({history:[now,different,same],esc:String,fmt:x=>x.toFixed(2),pct:x=>(x*100).toFixed(1)+'%',
  bind(){},comparedName:(job,group)=>group==='A'?'战术 A':'战术 B',isComparison:j=>j.mode==='comparison',careerResultScope:()=>null,FM27I18n:{label:name=>name}});
 vm.runInContext(tacticNames+fragment('experiment-results.js','const historyBaselines','function openExperimentPicker'),c);
 assert.equal(c.historyBaseline(now,c.history),null);
 assert.equal(c.historyBaseline(now,c.history,'auto').id,'Earlier');
 assert.doesNotMatch(c.experimentOverview(now),/metric-delta/);
 vm.runInContext("historyBaselines.set('Now','Earlier')",c);
 const html=c.experimentOverview(now);
 assert.match(html,/战术 A.*Same FMF/s);
 assert.match(html,/战术 B.*Same FMF/s);
 assert.match(html,/同名，战术设置有改动/);
 assert.match(html,/metric-delta up">\+3\.2 个百分点/);
 assert.match(html,/metric-delta up">-0\.20/);
 assert.match(html,/不同种子或对手安排/);
 assert.equal(c.historyBaseline(now,c.history,'Different opponent').id,'Different opponent');
 assert.equal(c.historyBaseline(now,c.history,false),null);
 assert.match(c.resultDelta(.1,.2,2,'',false,false),/neutral/);
});
test('the experiment history gives the same progress as the page of the experiment',()=>{
 let shown;const button={set onclick(_){}};
 const dialog={set innerHTML(html){shown=html;},querySelectorAll:()=>[],querySelector:()=>button,append(){},showModal(){}};
 const job={id:'a',name:'Lab',status:'cancelled',completed:8,total:218780,projected:9537,created:1,tactical_screen:{automatic:7}};
 const c=context({selectedJob:job,history:[job,{id:'b',name:'Run',completed:1200,total:1500,created:1}],historyBaselines:new Map(),esc:String,runConditionsText:()=>[],resultFilterBind(){},
  FM27I18n:{label:name=>name,translate:text=>text},window:{FM27I18n:{language:'en'}},document:{createElement:()=>dialog,body:{append(){}}}});
 vm.runInContext(fragment('tactical-analysis.js','function jobProgress','function automaticReport')+fragment('experiment-results.js','function historyTime','const historyPickerBind'),c);
 c.openExperimentPicker(false);
 // One that did not simply finish says how it stands.
 assert.match(shown,/<small><b>已取消<\/b> · 8 \/ 约 9,500 · /);assert.match(shown,/<small>1,200 \/ 1,500 · /);
 const now=new Date(2027,0,2,12),at=(...day)=>c.historyTime(new Date(...day)/1000,now);
 assert.match(at(2027,0,2,9,5),/^今天 09:05/);assert.match(at(2027,0,1,23,59),/^昨天 11:59/);assert.match(at(2026,11,24,8),/^Dec 24, 2026 08:00/);
});
test('a search of the history without a match says so',()=>{
 const element=more=>({hidden:false,textContent:'',dataset:{},...more}),entry=element({textContent:'Adelaide',dataset:{experiment:'a'}}),none=element({hidden:true}),search=element();
 const dialog={set innerHTML(_){},querySelectorAll:what=>what==='[data-experiment]'?[entry]:[],querySelector:what=>what==='[data-filter]'?search:what==='[data-no-match]'?none:element(),showModal(){}};
 const c=context({selectedJob:{id:'a'},history:[{id:'a',name:'Adelaide',status:'complete',created:1}],historyBaselines:new Map(),esc:String,runConditionsText:()=>[],jobProgress:()=>'',resultFilterBind(){},resultExperimentShown:()=>true,
  FM27I18n:{label:name=>name,translate:text=>text},window:{FM27I18n:{language:'en'}},document:{createElement:()=>dialog,body:{append(){}}}});
 vm.runInContext(fragment('experiment-results.js','function historyTime','const historyPickerBind'),c);
 c.openExperimentPicker(false);
 const type=value=>{search.oninput({target:{value}});return [entry.hidden,none.hidden];};
 assert.deepEqual(type('lions'),[true,false]);assert.deepEqual(type('ade'),[false,true]);
});
test('the experiment history also finds an experiment by the name it had before',()=>{
 const input={},button={set onclick(_){}};let entries=[];
 const dialog={set innerHTML(html){entries=[...html.matchAll(/data-experiment="(.)" data-old-name="([^"]*)">\s*<span[^>]*>([^<]*)/g)].map(([,id,oldName,textContent])=>({id,dataset:{experiment:id,oldName},textContent}));},
  querySelectorAll:()=>entries,querySelector:selector=>selector==='[data-filter]'?input:button,append(){},showModal(){}};
 const c=context({selectedJob:{id:'b'},history:[{id:'a',name:'Optimizer-Press-01',old_name:'Find best tactic #03',created:1},{id:'b',name:'Cup final',created:1}],historyBaselines:new Map(),
  esc:String,jobProgress:()=>'',runConditionsText:()=>[],resultFilterBind(){},resultExperimentShown:()=>true,
  FM27I18n:{label:name=>name,translate:text=>text},window:{FM27I18n:{language:'en'}},document:{createElement:()=>dialog,body:{append(){}}}});
 vm.runInContext(fragment('experiment-results.js','function historyTime','const historyPickerBind'),c);
 c.openExperimentPicker(false);
 const found=text=>{input.oninput({target:{value:text}});return entries.filter(entry=>!entry.hidden).map(entry=>entry.id).join('');};
 assert.deepEqual(['best tactic #03','optimizer','cup','undefined',''].map(found),['a','a','b','','ab']);
});
test('a run that ended without figures is not said to be preparing',()=>{
 const c=context({esc:String});
 vm.runInContext('const resumeNote=()=>"";'+fragment('batch.js','const jobNotice','const batchResultsView')+';globalThis.notice=jobNotice',c);
 for(const status of ['error','cancelled','interrupted'])assert.equal(c.notice({status}),'');
 assert.equal(c.notice({status:'error',error:'no answer'}),'<div class="results-error">no answer</div>');
 assert.equal(c.notice({status:'error',error:'no answer',stage:'正在准备'}),'<div class="results-error">no answer</div>');
 assert.match(c.notice({status:'error',error:"Expecting ',' delimiter: line 1 column 8586 (char 8585)"}),/title="Expecting[^>]*>有一场比赛的日志无法读取。已完成的场次已保留。</);
 // Why it cannot be continued, unless the error says so already.
 assert.match(c.notice({status:'error',error:'broke',resume_refusal:'older rules',completed:1,total:2}),/broke<\/div><div class="notice">older rules/);
 assert.doesNotMatch(c.notice({status:'error',error:'broke',resume_refusal:'broke',completed:1,total:2}),/notice/);
 assert.match(c.notice({status:'error',stage:'stopped early'}),/stopped early/);
 for(const status of ['queued','running'])assert.match(c.notice({status}),/正在准备/);
});
test('the import of a league says how many tactics were equal and how many were left out',()=>{
 const c=context({tacticSignature:tactic=>tactic,window:{FM27I18n:{language:'zh-CN',translate:text=>text}}});
 vm.runInContext(fragment('tactic-library.js','function libraryImportText','async function importLibraryPool'),c);
 const entries=['old','a','b','b','c'].map(tactic=>({tactic}));
 const text=(count,known,more={})=>c.libraryImportText({imported:Array(count).fill({}),...more},entries,new Set(known));
 assert.equal(text(4,[]),'已导入 4 套战术。相同的战术只列一次，少列 1 套');
 assert.equal(text(4,['old','a'],{source:'real_ai',skipped:[1]}),'已导入 4 套真实AI战术。相同的战术只列一次，少列 2 套。1 套未能导入');
 assert.equal(text(2,['old'],{source:'mixed'}),'已导入 2 套真实AI战术与预设');
 assert.equal(text(0,['old']),'已导入 0 套战术');
});
test('late save status cannot overwrite a new import of the same cached save',async()=>{
 let oldReply,rendered=0,loaded=0;
 const c=context({saveMode:'save',saveReadGeneration:2,saveInfo:{id:'save'},saveTimer:0,saveClub:99,careerLeague:'',
  clearTimeout(){},drawSaveMode(){rendered++},toast:assert.fail,careerClubs:()=>[{uid:7}],
  readSaveClub(){loaded++;assert.equal(c.saveClub,7)},
  api:()=>new Promise(resolve=>{oldReply=resolve})});
 vm.runInContext(fragment('save-mode.js','async function pollSave()','function savedBench'),c);
 const oldPoll=c.pollSave();
 c.saveReadGeneration++;
 c.saveInfo={id:'save',status:'reading'};
 oldReply({status:'error',stage:'stale'});
 await oldPoll;
 assert.equal(c.saveInfo.status,'reading');
 assert.equal(rendered,0);
 c.api=async()=>({id:'save',status:'complete'});
 await c.pollSave();
 assert.equal(c.saveInfo.status,'complete');
 assert.equal(rendered,1);
 assert.equal(loaded,1);
});
test('a failed save status request restores the read control and keeps the source path',async()=>{
 let seen;
 let rendered=0;
 const c=context({saveMode:'save',saveReadGeneration:2,saveInfo:{id:'saved',status:'reading',source:'career.fm'},
  saveTimer:0,clearTimeout(){},drawSaveMode(){rendered++},toast:text=>seen=text,
  api:async()=>{throw Error('Status failed')}});
 vm.runInContext(fragment('save-mode.js','async function pollSave()','function savedBench'),c);
 await c.pollSave();
 assert.equal(c.saveInfo.status,'error');
 assert.equal(c.saveInfo.source,'career.fm');
 assert.equal(seen,'Status failed');
 assert.equal(rendered,1);
});
test('automatic squad accounts for both shapes, current ability and reserve coverage',()=>{
 const c=context({});
 vm.runInContext(fragment('app.js','const POS_ATTR=','function autoLineup'),c);
 vm.runInContext(fragment('squad-editor.js','const savedPositionKeys=','showSaveLineup=function'),c);
 const positions=['GK','DL','DCL','DR','DCR','DMC','ML','MCL','MR','AMR','ST'];
 const phases=[positions,positions.map((p,i)=>i===1?'WBL':p)]
  .map(shape=>shape.map(position=>({position})));
 const roster=[
  {uid:1,ca:120,positions:{gk:20}},
  {uid:2,ca:85,positions:{gk:18}},
  {uid:3,ca:140,positions:{dl:20,wbl:20,dc:20}},
  {uid:4,ca:110,positions:{dl:18,wbl:18}},
  {uid:5,ca:200,positions:{dl:20,wbl:5}},
  {uid:6,ca:100,positions:{dr:20}},
  {uid:7,ca:125,positions:{dr:20}},
  ...['dc','dm','ml','mc','mr','amr','stc'].map((p,i)=>({uid:8+i,ca:100,positions:{[p]:20}})),
  ...Array.from({length:13},(_,i)=>({uid:30+i,ca:90,positions:{mc:13,dl:14,wbl:14}})),
 ];
 const picks=c.automaticMatchSquad(roster,phases);
 assert.deepEqual([picks.starters[0],picks.starters[1],picks.starters[3]],[1,4,7]);
 assert.deepEqual(new Set([picks.starters[2],picks.starters[4]]),new Set([3,8]));
 assert.equal(picks.substitutes[0],2);
 assert.equal(picks.substitutes.length,12);
 assert.equal(new Set([...picks.starters,...picks.substitutes]).size,23);
 const attributes=Array(15).fill(1);attributes[2]=20;
 assert.equal(c.squadPositionFit({attributes,positions:{dl:8}},'DL'),20);
 const onlyStarters=roster.filter(p=>picks.starters.includes(p.uid));
 assert.deepEqual(Array.from(c.automaticMatchSquad(onlyStarters,phases).substitutes),[]);
});
test('free and save matches share the preset, and only custom requires a valid number',async()=>{
 const controls={
  '#match-importance':{value:'13',disabled:false,checkValidity:()=>true},
  '#match-importance-custom':{value:'',checkValidity:()=>false},
  '#match-importance-custom-label':{},
  '#match-importance-availability':{},
  '#experiment-name':{value:''},
  '#execution-enabled':{checked:false},
 };
 const c=context({
  $:selector=>controls[selector],saveApiPrevious:async(url,data)=>({url,data}),
  saveMode:'free',saveLoaded:{club_uid:1,save_id:'save'},saveClub:1,saveInfo:{id:'save'},
  saveChosen:new Set(['other']),saveOpponents:[{key:'other'}],careerTwoRounds:false,careerRetest:100,
  updateMatchSettingsSummary(){},
 });
 vm.runInContext(fragment('save-mode.js','function updateMatchImportanceAvailability','function updateExecutionAvailability'),c);
 c.updateMatchImportanceAvailability(true);
 assert.equal(controls['#match-importance-custom-label'].hidden,true);
 c.saveRoster={tacticChoice:'1'};
 c.saveLoaded.tactic_index=1;
 vm.runInContext(fragment('save-mode.js','function unappliedTactic','function drawSaveMode'),c);
 vm.runInContext(fragment('save-mode.js','api=async function(url,data){','const saveResultsPrevious'),c);
 const input={scenario:{},reference:{}};
 const free=await c.api('/api/run',input);
 assert.equal(free.data.scenario.match_importance,13);
 assert.equal(free.data.reference.match_importance,13);
 assert.equal(input.scenario.match_importance,undefined);
 c.saveMode='save';
 controls['#match-importance'].value='19';
 const save=await c.api('/api/run',input);
 assert.equal(save.url,'/api/save/run');
 assert.equal(save.data.scenario.match_importance,19);
 c.saveRoster.tacticChoice='0';
 await assert.rejects(c.api('/api/run',input),/请先将所选战术载入战术板/);
 c.saveRoster.tacticChoice='1';
 controls['#match-importance'].value='custom';
 controls['#match-importance'].onchange();
 assert.equal(controls['#match-importance-custom-label'].hidden,false);
 await assert.rejects(c.api('/api/run',input),/1–20/);
 controls['#match-importance-custom'].value='7';
 controls['#match-importance-custom'].checkValidity=()=>true;
 const custom=await c.api('/api/run',input);
 assert.equal(custom.data.scenario.match_importance,7);
 assert.equal(custom.data.reference.match_importance,7);
 c.careerTwoRounds=true;
 const league=await c.api('/api/run',{...input,count:2,
  leagueRun:{two_rounds:false,retest_count:0,opponents:[{key:'different'}]}});
 assert.equal(league.data.count,2);
 assert.equal(league.data.two_rounds,false);
 assert.equal(league.data.opponents[0].key,'different');
 assert.equal(league.data.leagueRun,undefined);
 assert.ok(c.saveChosen.has('other'));
});
test('historical conditions and round labels use the completed experiment',()=>{
 const c=context({});
 vm.runInContext(fragment('save-mode.js','function historicalConditions','const saveResultsPrevious'),c);
 vm.runInContext(fragment('league-testing.js','function careerResultScope'),c);
 assert.equal(c.historicalConditions({match_conditions:{B:{importance:19,manual_execution:false}},runs:[]}),
  '比赛重要性 19 / 20 · 执行力自动');
 assert.equal(c.historicalConditions({runs:[{match_importance:13}]}),'比赛重要性 13 / 20 · 执行力自动');
 const job={test_rounds:[{},{}],round_results:{2:{completed:0}}};
 assert.equal(c.careerResultScope(job),'首轮');
 job.round_results[2].completed=1;
 assert.equal(c.careerResultScope(job),'复测');
 assert.equal(c.careerResultScope(job,true),'两轮合计');
});
test('the two rounds name and rank the tactics only where there are two',()=>{
 const c=context({esc:String,pct:x=>x+'%',isComparison:j=>j.mode==='comparison',comparedName:(j,g)=>'战术 '+g});
 vm.runInContext(fragment('league-testing.js','const careerRoundLeader','function careerResultScope'),c);
 const m={n:8,win_rate:50,wins:4,draws:0,losses:4},round=groups=>({name:'复测',seed_first:1,seed_last:8,ranking:Object.keys(groups),metrics:groups});
 const heads=html=>[...html.matchAll(/<th>(.*?)<\/th>/g)].map(row=>row[1]),cells=html=>html.match(/<td>/g).length;
 const one=c.careerRoundResults({test_rounds:[{}],round_results:{2:round({B:m})}}),two=c.careerRoundResults({mode:'comparison',test_rounds:[{}],round_results:{2:round({B:m,A:m})}});
 assert.deepEqual(heads(one),['轮次','场数','胜率','胜／平／负','种子范围']);assert.equal(cells(one),5);
 assert.deepEqual(heads(two),['轮次','方案','场数','胜率','胜／平／负','种子范围','排名']);assert.equal(cells(two),14);assert.match(two,/本轮实测领先/);
});
test('save leaderboards rank goals and assists independently',()=>{
 const c=context({esc:String,resultPlayerName:p=>p.name});
 vm.runInContext(fragment('match-events.js','function saveLeaderboardTable','const eventDetailPrevious'),c);
 const players=[
  {name:'Forward',team:'Own',scope:'own',source_uid:1,goals:5,assists:1},
  {name:'Playmaker',team:'Own',scope:'own',source_uid:2,goals:2,assists:6},
 ];
 const scorers=c.saveLeaderboardTable(players,'goals',{});
 const assists=c.saveLeaderboardTable(players,'assists',{});
 assert.ok(scorers.indexOf('Forward')<scorers.indexOf('Playmaker'));
 assert.ok(assists.indexOf('Playmaker')<assists.indexOf('Forward'));
});
test('opposition button opens the save opponent picker on a DOM click',async()=>{
 const button={};let opened=0;
 const c=context({view:'opposition',$:s=>s==='[data-oi-choose]'?button:null,$$:()=>[],saveOpponentRequest:0,saveInfo:{id:'save'},saveClub:1,saveMode:'save',api:async()=>({status:'complete',opponents:[]}),showSaveOpponents:()=>opened++,toast:assert.fail});
 vm.runInContext(fragment('save-mode.js','async function discoverSaveOpponents','function showSaveOpponents'),c);
 vm.runInContext(fragment('advanced.js','function bindOpposition','function setPiecesView'),c);
 c.bindOpposition();await button.onclick({type:'click'});assert.equal(opened,1);
});
function team(ids,id='save',club=1){return {name:'Club',players:ids.map(source_uid=>({source_uid,name:String(source_uid)})),lineup:ids.map((_,i)=>i),roster_size:ids.length,roster_source:{id,club_uid:club},opposition:{players:ids.map(()=>({press:0,mark:0,tackle:0,foot:0,personal:false})),positions:{GK:{press:2}}},phases:[[{instructions:{14:34},target_player:0}]]};}
async function loadRoster(ids,id='save',automatic=false){
 const old=team([1,2]),other=team([9,10]);other.opposition.players[0]={press:2,mark:1,tackle:0,foot:0,personal:true};
 const loaded=team(ids,id,2),button={dataset:{loadRoster:'1'}};
 const c=context({state:{teams:[other,old]},saveMode:'free',saveClub:null,saveInfo:null,$$:s=>s==='[data-load-roster]'?[button]:[],$:()=>({value:'2'}),refreshPlayerLabels:async()=>{},save(){},saveModeDraft(){},render(){},toast:assert.fail,showActionError:(_,e)=>assert.fail(e),localStorage:{getItem:()=>null,setItem(){}},api:async url=>url.endsWith('board-clubs')?{id,own:null,opponent:2,clubs:[{uid:2,name:'Club'}]}:loaded});
 vm.runInContext(fragment('desktop-workspace.js','let boardRosterSource'),c);
 vm.runInContext("boardRosterSource={id:'save',clubs:[{uid:2}]};",c);
 if(automatic)await c.initializeBoardRoster();else{c.bindBoardRosterControls();await button.onclick();}
 return {other,loaded};
}
test('replacing a club clears player-specific instructions and missing marking targets',async()=>{
 const {other}=await loadRoster([3,4]);assert.equal(other.opposition.players[0].personal,false);assert.equal(other.opposition.players[0].press,0);assert.equal(other.phases[0][0].target_player,255);assert.equal(other.phases[0][0].instructions[14],0);assert.equal(other.opposition.positions.GK.press,2);
});
test('same-save roster reorder follows player identities and match roster order',async()=>{
 const {other}=await loadRoster([2,1]);assert.equal(other.opposition.players[1].personal,true);assert.equal(other.opposition.players[1].press,2);assert.equal(other.phases[0][0].target_player,1);
});
test('automatic save rebinding clears old-save personal targets even with reused UIDs',async()=>{
 const {other}=await loadRoster([1,2],'another-save',true);assert.equal(other.opposition.players[0].personal,false);assert.equal(other.phases[0][0].target_player,255);
});
function latestRound(second){
 const c=context({});
 vm.runInContext(fragment('experiment-results.js','const abT95','// Kept outside the page'),c);
 const job={test_rounds:[{number:1,name:'First round',seeds:[1]},{number:2,name:'Retest',seeds:[2]}],runs:[{variant:'A',seed:1,result:{score:[0,0]}},{variant:'B',seed:1,result:{score:[10,0]}}]};
 if(second)job.runs.push({variant:'A',seed:2,result:{score:[2,0]}},{variant:'B',seed:2,result:{score:[0,0]}});
 const {matches,stage}=c.abMatches(job);
 return [stage.name,c.abDifference(matches).gd,c.abDifference(matches).n];
}
test('only a finished generation of real tactics is reported as one',async()=>{
 for(const [last,said] of [[{status:'complete',count:2,variant_count:3},/2 队 \/ 3 套/],[{status:'error',stage:'no answer'},/失败：no answer/],[{status:'idle',total:0,done:0},null]]){
  const answers=[{status:'reading',done:0,total:2},last],toasts=[];let loaded=0;
  const c=context({libraryRealToken:1,librarySave:{id:'save'},libraryLeague:'1',libraryRealProgress:null,libraryRefresh(){},
   loadLibraryLeague:async()=>{loaded++;},toast:text=>toasts.push(text),setTimeout:done=>done(),api:async()=>answers.shift()});
  vm.runInContext(fragment('tactic-library.js','async function pollLibraryReal','async function importLibraryPool'),c);
  await c.pollLibraryReal(1,'save','1');
  assert.equal(c.libraryRealProgress,null);
  assert.equal(loaded,last.status==='error'?0:1);
  if(said)assert.match(toasts[0],said);
  assert.equal(toasts.length,said?1:0);
 }
});
test('A/B results use only the retest once it starts',()=>assert.deepEqual(latestRound(true),['Retest',-2,1]));
test('A/B results use the first round before the retest starts',()=>assert.deepEqual(latestRound(false),['First round',10,1]));

test('opening a legacy real-player draft preserves edits across repeated initialization',async()=>{
 const own=team([1,2]);delete own.roster_source;own.lineup=[1,0];own.players[0].attributes=[99];
 const initial=structuredClone(own),stored=new Map();let reads=0;
 const c=context({state:{teams:[own,team([8,9])]},saveMode:'free',saveClub:null,saveInfo:null,
  localStorage:{getItem:key=>stored.get(key)||null,setItem:(key,value)=>stored.set(key,value)},
  refreshPlayerLabels:async()=>{},save(){stored.set('draft',JSON.stringify(c.state));},showActionError:(_,e)=>assert.fail(e),
  api:async url=>{if(url.endsWith('board-clubs'))return {id:'save',own:1,opponent:null,clubs:[{uid:1,name:'Club'}]};reads++;return team([3,4]);}});
 vm.runInContext(fragment('desktop-workspace.js','let boardRosterSource'),c);
 await c.initializeBoardRoster();await c.initializeBoardRoster();
 assert.deepEqual(c.state.teams[0],initial);assert.equal(reads,0);assert.equal(stored.has('draft'),false);
});

test('loading a different save clears the loaded teams UID overrides',()=>{
 const own=team([1,2],'old-save'),other=team([9,10],'old-save');
 own.opposition.by_player_uid={'999':{press:2,mark:0,tackle:0,foot:0,personal:true}};
 const c=context({state:{teams:[own,other]}});
 vm.runInContext(fragment('desktop-workspace.js','let boardRosterSource'),c);
 const loaded=structuredClone(own);loaded.roster_source.id='new-save';
 c.replaceBoardRoster(c.state,0,loaded);
 assert.equal(c.state.teams[0].opposition.by_player_uid,undefined);
 assert.equal(c.state.teams[0].opposition.positions.GK.press,2);
});

test('same-save roster reload preserves explicit UID overrides',()=>{
 const own=team([1,2]),other=team([9,10]);
 own.opposition.by_player_uid={'999':{press:2,mark:0,tackle:0,foot:0,personal:true}};
 const c=context({state:{teams:[own,other]}});
 vm.runInContext(fragment('desktop-workspace.js','let boardRosterSource'),c);
 c.replaceBoardRoster(c.state,0,structuredClone(own));
 assert.equal(c.state.teams[0].opposition.by_player_uid['999'].press,2);
});
