'use strict';
// What Run plays. With the two teams on the board chosen (run-choice.js) they meet each other, and a kept setup
// can play as A. From the tactic list: no tactic ticked as tested: the home team on the board. One: that tactic.
// Two: both on the same seeds. Three or more: a comparison of all of them. Without a ticked opponent every one
// of them meets the away team on the board.
const tacticTestKey='fm27-tactic-experiment';
let tacticTest={drop:false};
try{tacticTest={...tacticTest,...JSON.parse(localStorage.getItem(tacticTestKey)||'{}')};}catch(_){}
const tacticEntry=row=>({name:row.name,weight:1,tactic:row.tactic});
// The team on the board with the tactic of a row.
function wearingTactic(scenario,row){
 const team={...scenario.teams[0],...clone(row.tactic),tactic_name:row.name};
 if(!row.tactic.native_source_plan)delete team.native_source_plan;
 return {...scenario,teams:[team,scenario.teams[1]]};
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
 const each=!opponents.length?[many?Math.max(2,count):count]:many?opponents.map(()=>Math.max(2,Math.round(count/opponents.length))):poolAllocate(opponents.map(row=>row.weight||1),count);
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
// The foot of the list: what the ticks and the bar come to.
function drawTacticRun(size){
 const dialog=tacticListDialog;if(!dialog)return;
 const {tests,opponents,many,against,matches,total,known,compares}=size,lines=[],idle=against.filter(value=>!value).length;
 const qualities=runQualities(),range=tests.length>1||compares?(known?.result?.range??1.96*1.35*Math.sqrt(2/Math.max(1,matches))):null;
 if(!playsList()){
  const each=saveMode==='save'?'':`<span>球队实力：${qualities.length?qualities.map(id=>labMatchupNames[id]).join(' + '):'不变'} · ${$('#run-venues').value?'主场和客场':'主场'}</span> <span>（在底部“选项”中更改）</span>`;
  const all=saveMode==='save'?runMatchCount.textContent:compares?`2 套方案 · 每套 ${compareCount(matches)} 场 · 共 ${compareCount(total)} 场`:`共 ${compareCount(total)} 场`;
  lines.push(all?`<b>${all}</b>`:'',each,compares&&saveMode!=='save'?`两套方案之差的 95% 区间：约 ±${range.toFixed(2)} 净 xG`:'');
  dialog.querySelector('[data-tactic-run]').innerHTML=lines.filter(Boolean).map(line=>`<span>${line}</span>`).join(' ');
  dialog.querySelector('[data-tactic-early]').hidden=true;
  return;
 }
 lines.push(!tests.length&&!opponents.length?`<b>共 ${compareCount(total)} 场</b>`:`<b>${Math.max(1,tests.length)} 套测试战术 × ${Math.max(1,opponents.length)} 个对手 · 每套 ${compareCount(matches)} 场 · 共 ${compareCount(total)} 场</b>`);
 if(!tests.length)lines.push('没有勾选测试战术：由战术板上的主队出场。');
 if(!opponents.length)lines.push('没有勾选对手：对手是战术板上的客队。');
 lines.push(`<span>球队实力：${qualities.length?qualities.map(id=>labMatchupNames[id]).join(' + '):'不变'} · ${$('#run-venues').value?'主场和客场':'主场'}</span> <span>（在底部“选项”中更改）</span>`);
 if(range)lines.push(`两套战术之差的 95% 区间：约 ±${range.toFixed(2)} 净 xG`);
 if(tests.length)lines.push('所有战术都使用战术板上球队的定位球、主罚人选和对位指令。');
 if(many&&!$('#quick-score-mode').checked)lines.push('三套或更多战术总是以快速模式进行。');
 if(many&&!qualities.length)lines.push('使用编辑后的球队，并修正位置熟练度。');
 if(known?.result?.shared)lines.push('两套测试战术之间的比赛只进行一次，双方都计入。');
 if(idle&&!many)lines.push(`<span class="over">场数太少：${idle} 个对手没有比赛</span>`);
 if(known?.problem)lines.push(`<span class="over">${esc(known.problem)}</span>`);
 dialog.querySelector('[data-tactic-run]').innerHTML=lines.map(line=>`<span>${line}</span>`).join(' ');
 dialog.querySelector('[data-tactic-early]').hidden=!many;
}
function bindTacticRun(dialog){
 const early=dialog.querySelector('[data-tactic-early] input');
 early.checked=tacticTest.drop;
 early.onchange=()=>{tacticTest.drop=early.checked;localStorage.setItem(tacticTestKey,JSON.stringify(tacticTest));estimateTacticRun();drawTacticList();};
}
// The bar's matches, team quality and venues are part of the same run. After the bar's own handlers.
for(const type of ['input','change'])$('.runbar').addEventListener(type,()=>setTimeout(()=>{if(state){estimateTacticRun();drawTacticList();}}));
