'use strict';
// The experiment with the ticked tactics, at the foot of the tactic list. Two tested tactics are an A/B
// comparison as on the board: the first is the reference A. More are compared with one another.
const tacticTestKey='fm27-tactic-experiment';
const tacticTestStart={matches:400,qualities:['even'],both:true,drop:false};
let tacticTest={...tacticTestStart};
try{tacticTest={...tacticTest,...JSON.parse(localStorage.getItem(tacticTestKey)||'{}')};}catch(_){}
const tacticEntry=row=>({name:row.name,weight:1,tactic:row.tactic});
function tacticTestPayload(){
 const {matches,qualities,both,drop}=tacticTest,scenario=clone(state);
 scenario.away_tactic_pool={...poolData(),enabled:true,entries:tacticsTaking('opponent').map(tacticEntry)};
 return {plan:'compare',scenario,tactics:tacticsTaking('test').map(tacticEntry),opponents:'pool',matches,drop,home_away:both,
  players:qualities.length?'automatic':'edited',matchups:qualities,
  seed_mode:$('#seed-mode').value,first_seed:Number($('#seed').value),workers:Number($('#workers').value)};
}
// The same as choosing reference A, tactic B and the opponent mix on the board.
function tacticPairPayload(){
 const {matches,qualities,both}=tacticTest,parts=(qualities.length||1)*(both?2:1),{scenario,seed_mode,first_seed,workers}=tacticTestPayload();
 const wearing=row=>{const team={...scenario.teams[0],...clone(row.tactic),tactic_name:row.name};if(!row.tactic.native_source_plan)delete team.native_source_plan;return {...scenario,teams:[team,scenario.teams[1]]};};
 const [a,b]=tacticsTaking('test').map(wearing);
 return {scenario:b,reference:a,count:Math.max(1,Math.round(matches/parts)),seed_mode,first_seed,workers,
  ...(qualities.length?{matchups:qualities}:{}),...(both?{home_away:true}:{})};
}
function tacticTestForm(dialog){
 const form=document.createElement('form');form.className='tactic-experiment';
 form.innerHTML=`<label>每套战术 <input type="number" min="1" max="100000" step="1" data-test-matches> 场</label>
  <fieldset><legend>球队实力</legend>${catalog.lab_matchups.map(row=>`<label title="${labMatchupLabel(row)}"><input type="checkbox" data-test-quality="${row.id}">${labMatchupNames[row.id]}</label>`).join('')}</fieldset>
  <label><input type="checkbox" data-test-both>主客场各测</label>
  <label title="明显落后的战术在四分之一和一半的比赛后停止，省下的比赛分给其他战术。"><input type="checkbox" data-test-drop>提前淘汰落后的战术</label>
  <button type="button" class="button" data-test-best title="为每套勾选的测试战术分别寻找更好的版本">寻找最佳战术…</button><button type="submit" class="button primary" disabled>开始比较</button>
  <p class="tiny" data-test-estimate role="status"></p>`;
 dialog.querySelector('[data-tactic-status]').before(form);
 const get=name=>form.querySelector(`[data-test-${name}]`),submit=form.querySelector('[type=submit]');
 const boxes=[...form.querySelectorAll('[data-test-quality]')];
 let timer,number=0,starting=false;
 get('matches').value=tacticTest.matches;get('both').checked=tacticTest.both;get('drop').checked=tacticTest.drop;
 boxes.forEach(box=>{box.checked=tacticTest.qualities.includes(box.dataset.testQuality);});
 const say=(...lines)=>{get('estimate').innerHTML=lines.filter(Boolean).map(line=>`<span>${line}</span>`).join(' ');};
 function show(result){
  say(`${result.tactics} 套测试战术 × ${result.opponents} 个对手 · 每套 ${compareCount(result.matches)} 场 · 共 ${compareCount(result.total)} 场`,
   `两套战术之差的 95% 区间：约 ±${result.range.toFixed(2)} 净 xG`,
   result.shared&&'两套测试战术之间的比赛只进行一次，双方都计入。',
   '所有战术都使用战术板上球队的定位球、主罚人选和对位指令。',
   !tacticTest.qualities.length&&'使用编辑后的球队，并修正位置熟练度。',
   result.problem&&`<b class="over">${esc(result.problem)}</b>`);
  submit.disabled=!!result.problem;
 }
 function estimate(wait=300){
  clearTimeout(timer);
  const current=++number,tested=tacticsTaking('test'),opponents=tacticsTaking('opponent');
  submit.disabled=true;
  get('drop').disabled=tested.length<3;
  const problem=saveMode==='save'?'存档模式下不能比较列表中的战术，请切换到自由模式':tested.length<2?'请勾选至少两套测试战术':!opponents.length?'请勾选至少一个对手':
   !form.checkValidity()?'请输入每套战术的有效场数':'';
  if(problem){say(problem);return;}
  if(tested.length===2){
   const {count}=tacticPairPayload(),matches=count*(tacticTest.qualities.length||1)*(tacticTest.both?2:1);
   show({tactics:2,opponents:opponents.length,matches,total:2*matches,range:1.96*1.35*Math.sqrt(2/matches)});
   return;
  }
  timer=setTimeout(async()=>{
   if(get('estimate').textContent==='')say('正在计算场次数');
   try{
    const result=await api('/api/tactical-screen/estimate',tacticTestPayload());
    if(current===number&&dialog.open)show(result);
   }catch(error){if(current===number&&dialog.open)say(esc(error.message));}
  },wait);
 }
 form.oninput=()=>{
  tacticTest={matches:Number(get('matches').value)||tacticTest.matches,both:get('both').checked,drop:get('drop').checked,
   qualities:boxes.filter(box=>box.checked).map(box=>box.dataset.testQuality)};
  localStorage.setItem(tacticTestKey,JSON.stringify(tacticTest));
  estimate();
 };
 get('best').onclick=()=>openBestSeries(text=>{tacticListView.status=`<b>${text}</b>`;drawTacticList();});
 form.onsubmit=async event=>{
  event.preventDefault();
  if(submit.disabled||starting)return;
  starting=true;submit.disabled=true;say('正在准备组合战术');
  try{
   const pair=tacticsTaking('test').length===2;
   const response=await api(pair?'/api/run':'/api/run-tactical-screen',pair?tacticPairPayload():tacticTestPayload());
   dialog.close();activeJob=response.id;polledJob=selectedJob=null;view='results';await poll();
  }catch(error){say(esc(error.message));submit.disabled=false;}
  starting=false;
 };
 estimate(0);
 return estimate;
}
const openTacticListPrevious=openTacticList;
openTacticList=function({changed}={}){
 if(tacticListDialog)return tacticListDialog;
 let redo=()=>{};
 const dialog=openTacticListPrevious({changed:()=>{redo();changed?.();}});
 redo=tacticTestForm(dialog);
 return dialog;
};
