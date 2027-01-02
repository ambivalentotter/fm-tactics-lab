'use strict';
// What Run plays. With the two teams on the board chosen (run-choice.js) they meet each other, and a kept setup
// can play as A. From the tactic list: no tactic ticked as tested: the home team on the board. One: that tactic.
// Two: both on the same seeds. Three or more: a comparison of all of them. Without a ticked opponent every one
// of them meets the away team on the board.
const tacticTestKey='fm27-tactic-experiment';
let tacticTest={drop:false};
try{tacticTest={...tacticTest,...JSON.parse(localStorage.getItem(tacticTestKey)||'{}')};}catch(_){}
// The name in the list goes with the tactic, not the one in its file.
const tacticEntry=row=>({name:row.name,weight:1,tactic:{...row.tactic,tactic_name:row.name}});
// A team on the board, the home team unless told otherwise, with the tactic of a row.
function wearingTactic(scenario,row,to=0){
 const team={...scenario.teams[to],...clone(row.tactic),tactic_name:row.name};
 return {...scenario,teams:scenario.teams.map((other,index)=>index===to?team:other)};
}
// Three or more tactics always play in fast mode: the bar shows it, and gives the own choice back afterwards.
let fastModeOwn=null;
function showFastMode(){
 const box=$('#quick-score-mode'),many=playsList()&&tacticsTaking('test').length>2;
 if(!box||many===(fastModeOwn!==null))return;
 if(many){fastModeOwn=box.checked;box.checked=true;}else{box.checked=fastModeOwn;fastModeOwn=null;}
 box.disabled=many;
 // The reason shows over the box alone, neither over its name nor elsewhere in the bar.
 box.title=many?'三套或更多战术总是使用快速模式':'';box.closest('label').title=many?'':'只保存比分与球队统计';
 box.dispatchEvent(new Event('change',{bubbles:true}));
}
// The ticked opponents in the scenario, with equal shares: where this is used, every opponent plays equally often.
function withOpponents(scenario){
 const entries=tacticsTaking('opponent').map(tacticEntry);
 return {...scenario,away_tactic_pool:{...poolDefaults(),enabled:entries.length>0,entries}};
}
const chosenOpponents=()=>tacticsTaking('opponent').length?'pool':['current'];
// The size of the next run: the matches of each tested tactic, and of each against every opponent.
function tacticRunSize(){
 const {tests,opponents,compares}=runPlan(),many=tests.length>2,count=Number($('#count').value)||0;
 const parts=(runQualities().length||1)*($('#run-venues').value?2:1);
 const each=!opponents.length?[many?Math.max(2,count):count]:many?opponents.map(()=>Math.max(2,Math.ceil(count/opponents.length))):poolAllocate(opponents.map(row=>row.weight||1),count);
 const against=each.map(matches=>matches*parts),matches=against.reduce((sum,value)=>sum+value,0);
 const known=many&&tacticRunKnown.key===tacticRunKey()?tacticRunKnown:null;
 return {tests,opponents,many,against,matches,total:known?.result?.total??matches*(compares?2:Math.max(1,tests.length)),known,compares};
}
async function tacticRun(data){
 const {tests,opponents}=runPlan();
 if(!playsList())return ['/api/run',await addSetupA({...data,scenario:opponents.length?data.scenario:withoutOpponents(data.scenario)})];
 if(tests.length<3){
  const scenario=data.scenario;
  if(tests.length)data.scenario=wearingTactic(scenario,tests.at(-1));
  // The one higher in the list is the one the other is measured against.
  if(tests.length>1)data.reference=wearingTactic(scenario,tests[0]);
  return ['/api/run',data];
 }
 const {scenario,matchups=[],home_away=false,workers,seed_mode,first_seed}=data;
 return ['/api/run-tactical-screen',{plan:'compare',scenario:withOpponents(scenario),tactics:tests.map(tacticEntry),opponents:chosenOpponents(),
  matches:tacticRunSize().matches,drop:tacticTest.drop,home_away,players:matchups.length?'automatic':'edited',matchups,workers,seed_mode,...(first_seed===undefined?{}:{first_seed})}];
}

// For three or more tactics the server knows the size best: matches between two tested tactics can count for both.
let tacticRunKnown={},tacticRunTimer;
function tacticRunKey(){
 return JSON.stringify([tacticsTaking('test').map(row=>row.id),tacticsTaking('opponent').map(row=>row.id),$('#count').value,runQualities(),$('#run-venues').value,tacticTest.drop,
  $('#execution-enabled').checked&&$$('[data-execution-component]').map(input=>input.value)]);
}
function estimateTacticRun(){
 clearTimeout(tacticRunTimer);
 if(!state||!playsList()||tacticsTaking('test').length<3||!$('#count').checkValidity()||tacticRunKnown.key===tacticRunKey())return;
 tacticRunTimer=setTimeout(async()=>{
  const key=tacticRunKey();let known;
  try{
   const [,body]=await tacticRun({scenario:clone(state),seed_mode:'random',workers:1,...runConditions()});
   const result=await api('/api/tactical-screen/estimate',body);known={key,result,problem:result.problem};
  }catch(error){known={key,problem:error.message};}
  if(key!==tacticRunKey())return;
  tacticRunKnown=known;updateSaveTotal();drawTacticList();
 },350);
}
// Half the 95% range to expect between two tactics, in estimated points, or in net xG with too few matches for them.
function usualRange(matches,wanted=runQualities()){
 if(matches<catalog.points.least)return catalog.points.xg[matches].toFixed(2);
 const qualities=wanted.length?wanted:['even'],at=Math.log(matches);
 const squares=qualities.map(quality=>{
  const row=catalog.points.ranges[quality],next=Math.max(1,row.findIndex(([size])=>size>=matches)),[[n,low],[m,high]]=row.slice(next-1,next+1);
  return (low+(high-low)*(at-Math.log(n))/(Math.log(m)-Math.log(n)))**2;
 });
 return Math.sqrt(squares.reduce((sum,value)=>sum+value,0)/squares.length).toFixed(2);
}
// The foot of the list: what the ticks and the bar come to.
function drawTacticRun(size){
 const dialog=tacticListDialog;if(!dialog)return;
 const {tests,opponents,many,against,matches,total,known,compares}=size,lines=[],idle=against.filter(value=>!value).length;
 const qualities=runQualities(),conditions=`<span>球队实力： ${(qualities.length?qualities.map(id=>labMatchupNames[id]):['与战术板相同']).map(name=>`<span>${name}</span>`).join(' + ')} · <span>${$('#run-venues').value?'主场和客场':'主场'}</span> · <span>${familiarityText(qualities.length>0)}</span></span>`;
 if(!playsList()){
  const each=saveMode==='save'?'':`${conditions}`;
  const all=saveMode==='save'?runMatchCount.textContent:compares?`2 套方案 · 每套 ${compareCount(matches)} 场 · 共 ${compareCount(total)} 场`:`共 ${compareCount(total)} 场`;
  lines.push(all?`<b>${all}</b>`:'',each,...compares&&saveMode!=='save'?(matches<catalog.points.least?[`两套方案之差的 95% 区间：约 ±${usualRange(matches)} 净 xG`,`估计积分需要每套至少 ${catalog.points.least} 场`]:[`两套方案之差的 95% 区间：约 ±${usualRange(matches)} 估计积分`]):[]);
  dialog.querySelector('[data-tactic-run]').innerHTML=lines.filter(Boolean).map(line=>`<span>${line}</span>`).join(' ');
  dialog.querySelector('[data-tactic-early]').hidden=true;
  return;
 }
 lines.push(!tests.length&&!opponents.length?`<b>共 ${compareCount(total)} 场</b>`:`<b>${Math.max(1,tests.length)} 套测试战术 × ${Math.max(1,opponents.length)} 个对手 · 每套 ${compareCount(matches)} 场 · 共 ${compareCount(total)} 场</b>`);
 const board=[!tests.length&&'测试：主队',!opponents.length&&'对手：客队'].filter(Boolean);
 if(board.length)lines.push(board.map(text=>`<span>${text}</span>`).join(' · '));
 lines.push(conditions);
 if(!qualities.length)lines.push(boardTeamsHtml(runTeams()));
 if(tests.length>1)lines.push(...matches<catalog.points.least?[`两套战术之差的 95% 区间：约 ±${usualRange(matches)} 净 xG`,`估计积分需要每套至少 ${catalog.points.least} 场`]:[`两套战术之差的 95% 区间：约 ±${usualRange(matches)} 估计积分`]);
 if(tests.length)lines.push(qualities.length?'定位球和针对性指令：与战术板相同':'球员、定位球和针对性指令：与战术板相同');
 if(idle&&!many)lines.push(`<span class="over">场数太少：${idle} 个对手没有比赛</span>`);
 if(known?.problem)lines.push(`<span class="over">${esc(known.problem)}</span>`);
 dialog.querySelector('[data-tactic-run]').innerHTML=lines.map(line=>`<span>${line}</span>`).join(' ');
 dialog.querySelector('[data-tactic-run]').title=known?.result?.shared?'两套测试战术之间的比赛只进行一次，双方都计入。':'';
 dialog.querySelector('[data-tactic-early]').hidden=!many;
}
function bindTacticRun(dialog){
 const early=dialog.querySelector('[data-tactic-early] input');
 early.checked=tacticTest.drop;
 early.onchange=()=>{tacticTest.drop=early.checked;localStorage.setItem(tacticTestKey,JSON.stringify(tacticTest));updateSaveTotal();estimateTacticRun();drawTacticList();};
}
// The bar's matches, team quality and venues are part of the same run. After the bar's own handlers.
for(const type of ['input','change'])$('.runbar').addEventListener(type,()=>setTimeout(()=>{if(state){estimateTacticRun();drawTacticList();}}));
