'use strict';
// Find best tactic for the ticked tactics of the list: what each of them may change, and how far they are.
const seriesMost=8,seriesFinal={2500:500,5000:1000,10000:2000},seriesKey='fm27-best-series';
const seriesPitchLines='<div class="pitch-lines"><div class="halfway"></div><div class="centre-circle"></div><div class="box top"></div><div class="box bottom"></div><div class="six-yard top"></div><div class="six-yard bottom"></div></div>';
let seriesShared={budget:5000,qualities:['even'],both:true,final:true};
try{seriesShared={...seriesShared,...JSON.parse(localStorage.getItem(seriesKey)||'{}')};}catch(_){}
// What each tactic may change, by its row in the list; kept while the page is open.
const seriesChoices=new Map();
function seriesChoice(row){
 const mark=tacticSignature(row.tactic),kept=seriesChoices.get(row.id);
 if(kept?.mark===mark)return kept;
 const fresh={mark,phases:[0,1],kinds:['role'],players:new Set(Array.from({length:11},(_,slot)=>slot)),places:[new Map(),new Map()]};
 seriesChoices.set(row.id,fresh);
 return fresh;
}
const seriesMovers=choice=>[...choice.players].filter(Boolean).sort((a,b)=>a-b);
// A place is free, or held by a teammate who may move away.
function seriesAllowed(row,choice,phase,slot,id){
 const held=row.tactic.phases[phase].findIndex(cell=>cell.position===id);
 return id!=='GK'&&held!==slot&&(held<0||choice.players.has(held));
}
// Ticks that are no longer possible stay remembered, but are neither shown nor sent.
const seriesTicked=(row,choice,phase,slot)=>[...choice.places[phase].get(slot)||[]].filter(id=>seriesAllowed(row,choice,phase,slot,id));
const seriesPlaces=(row,choice)=>choice.phases.reduce((sum,phase)=>sum+seriesMovers(choice).reduce((count,slot)=>count+seriesTicked(row,choice,phase,slot).length,0),0);
const seriesPerPlayer=choice=>choice.kinds.some(kind=>kind!=='team');
// The same choice for another tactic, by position and not by shirt number. Players at a position the first tactic does not have keep theirs.
function seriesCopy(from,to){
 const source=seriesChoice(from),target=seriesChoice(to),lead=source.phases[0];
 target.phases=[...source.phases];target.kinds=[...source.kinds];
 const slotAt=(row,phase,id)=>row.tactic.phases[phase].findIndex(cell=>cell.position===id);
 to.tactic.phases[lead].forEach((cell,slot)=>{
  const same=slotAt(from,lead,cell.position);
  if(same>=0)source.players.has(same)?target.players.add(slot):target.players.delete(slot);
 });
 for(const phase of source.phases)to.tactic.phases[phase].forEach((cell,slot)=>{
  const same=slotAt(from,phase,cell.position);
  if(same>=0)target.places[phase].set(slot,new Set(source.places[phase].get(same)||[]));
 });
}
function seriesSelection(row){
 const choice=seriesChoice(row),moves=choice.kinds.includes('position');
 return {kinds:choice.kinds,phases:choice.phases,experimental:choice.kinds.some(kind=>kind!=='role'),
  slots:seriesPerPlayer(choice)?[...choice.players].sort((a,b)=>a-b):[],
  positions:moves?Object.fromEntries(choice.phases.map(phase=>[phase,Object.fromEntries(seriesMovers(choice).map(slot=>[slot,seriesTicked(row,choice,phase,slot)]).filter(([,ids])=>ids.length))])):{}};
}
function seriesProblem(row){
 const choice=seriesChoice(row);
 return !choice.kinds.length?'请选择可以改动的内容':seriesPerPlayer(choice)&&!choice.players.size?'请至少选择一名球员':
  choice.kinds.includes('position')&&!seriesPlaces(row,choice)?'请为至少一名球员选择可以改踢的位置':'';
}
// One short line: what may change in this tactic.
function seriesSummary(row){
 const choice=seriesChoice(row),parts=bestKinds.filter(([kind])=>choice.kinds.includes(kind)).map(([,label])=>label);
 if(seriesPerPlayer(choice))parts.push(`${choice.players.size} 名球员`);
 if(choice.kinds.includes('position'))parts.push(`${seriesPlaces(row,choice)} 个位置`);
 if(choice.phases.length===1)parts.push(bestPhases[choice.phases[0]]);
 return parts.map(part=>`<span>${part}</span>`).join(' · ');
}
function seriesBase(opponents){
 const scenario=clone(state);
 scenario.away_tactic_pool={...poolData(),enabled:true,entries:opponents.map(tacticEntry)};
 return {scenario,opponents:'pool',budget:seriesShared.budget,home_away:seriesShared.both,players:seriesShared.qualities.length?'automatic':'edited',
  matchups:seriesShared.qualities,seed_mode:$('#seed-mode').value,first_seed:Number($('#seed').value),workers:Number($('#workers').value)};
}
function seriesWearing(scenario,row){
 const team={...scenario.teams[0],...clone(row.tactic),tactic_name:row.name};
 if(!row.tactic.native_source_plan)delete team.native_source_plan;
 return {...scenario,teams:[team,scenario.teams[1]]};
}
// Matches a minute in the latest experiment of some size; null before there is one.
function matchSpeed(){
 const job=history.filter(job=>job.elapsed_seconds>0&&job.completed>=50&&job.experiment_type!=='setpiece_episode')
  .sort((a,b)=>(b.finished??b.created)-(a.finished??a.created))[0];
 return job?job.completed/job.elapsed_seconds*60:null;
}
const seriesMinutes=(matches,speed)=>speed?` · <span>约 ${compareCount(Math.max(1,Math.round(matches/speed)))} 分钟</span>`:'';

function openBestSeries(say=toast){
 if(saveMode==='save'){say('存档模式下不能比较列表中的战术，请切换到自由模式');return;}
 const rows=tacticsTaking('test'),opponents=tacticsTaking('opponent');
 if(!rows.length||rows.length>seriesMost||!opponents.length){say(!opponents.length?'请勾选至少一个对手':`请勾选 1–${seriesMost} 套测试战术`);return;}
 const dialog=document.createElement('dialog');
 dialog.className='save-dialog series-dialog';dialog.setAttribute('aria-labelledby','series-title');
 dialog.innerHTML=`<div class="series-head"><h2 id="series-title">寻找最佳战术</h2><button type="button" class="button small" data-series-close>关闭</button></div>
 <div class="series-body"><div class="series-list" role="group" aria-label="战术"></div>
 <div class="series-editor"><div class="series-tools"><label>阶段 ${select([{id:'both',label:'有球与无球'},{id:'0',label:'有球阶段'},{id:'1',label:'无球阶段'}],'both','data-series-phase')}</label>
 <label><input type="checkbox" data-series-kind="role">角色</label><span class="tiny muted">实验性</span>
 ${bestWide.map(([kind,label])=>`<label><input type="checkbox" data-series-kind="${kind}">${label}</label>`).join('')}
 <button type="button" class="button small" data-series-same ${rows.length<2?'hidden':''} title="按位置复制，不按球衣号码">所有战术相同</button></div>
 <div class="series-chips"></div><p class="tiny muted" data-series-hint role="status"></p><div class="best-phases"></div></div></div>
 <form class="tactic-experiment"><label>每套战术 <select data-series-budget>${bestDepths.map(budget=>`<option value="${budget}">${compareCount(budget)} 场</option>`).join('')}</select></label>
 <fieldset><legend>球队实力</legend>${catalog.lab_matchups.map(row=>`<label title="${labMatchupLabel(row)}"><input type="checkbox" data-series-quality="${row.id}">${labMatchupNames[row.id]}</label>`).join('')}</fieldset>
 <label><input type="checkbox" data-series-both>主客场各测</label>
 <label ${rows.length<2?'hidden':''}><input type="checkbox" data-series-final>最后一轮：原版与新版对阵相同对手 <span data-series-final-cost></span></label>
 <button type="submit" class="button primary" disabled>开始寻找</button><p class="tiny" data-series-estimate role="status"></p></form>`;
 const get=name=>dialog.querySelector(`[data-series-${name}]`),all=name=>[...dialog.querySelectorAll(`[data-series-${name}]`)],submit=dialog.querySelector('[type=submit]');
 const players=state.teams[0],name=slot=>displayName(players.players[players.lineup[slot]]);
 // mover: null while the players who may change are clicked, otherwise the player whose places are.
 let current=rows[0],mover=null,timer,number=0,starting=false;
 const sizes=new Map(),sizeKey=row=>JSON.stringify([row.id,seriesSelection(row),seriesShared.budget,seriesShared.qualities,seriesShared.both]);
 function drawList(){
  dialog.querySelector('.series-list').innerHTML=rows.map(row=>{
   const problem=seriesProblem(row)||sizes.get(sizeKey(row))?.problem;
   return `<button type="button" id="series-row-${row.id}" data-series-row="${row.id}" aria-pressed="${row===current}"><b translate="no">${esc(row.name)}</b><small>${seriesSummary(row)}</small>${problem?`<small class="over">${esc(problem)}</small>`:''}</button>`;}).join('');
  all('row').forEach(button=>button.onclick=()=>{current=rows.find(row=>row.id===button.dataset.seriesRow);mover=null;draw();});
 }
 function drawPitches(){
  const choice=seriesChoice(current),moving=choice.kinds.includes('position');
  if(!moving||mover!==null&&!choice.players.has(mover))mover=null;
  const chips=moving?seriesMovers(choice):[],cells=current.tactic.phases,lead=choice.phases[0];
  dialog.querySelector('.series-chips').innerHTML=!seriesPerPlayer(choice)?'':`<button type="button" class="button small" id="series-chip-players" data-series-chip="" aria-pressed="${mover===null}">可以改动的球员（${choice.players.size}）</button>`+
   (mover===null?'<button type="button" class="button small" data-series-all="1">全选</button><button type="button" class="button small" data-series-all="">全不选</button>':'')+
   (chips.length?'<span class="tiny muted">可以改踢的位置：</span>':'')+chips.map(slot=>{
    const count=choice.phases.reduce((sum,phase)=>sum+seriesTicked(current,choice,phase,slot).length,0);
    return `<button type="button" class="button small" id="series-chip-${slot}" data-series-chip="${slot}" aria-pressed="${slot===mover}" translate="no" title="${esc(name(slot))}"><b>${cells[lead][slot].position}</b>${count?` <i>${count}</i>`:''}</button>`;}).join('');
  get('hint').innerHTML=!seriesPerPlayer(choice)?'只改动球队指令与心态。':mover===null?'<span>点击球员：紫色的可以改动。</span>'+(moving?' <span>再点击上方的球员，选择他可以改踢的位置。</span>':''):
   `<b>${cells[lead][mover].position} <span translate="no">${esc(name(mover))}</span></b> <span>点击他可以改踢的位置。</span>`;
  const button=(phase,id,place,body,extra)=>{const at=catalog.positions.find(row=>row.id===place);
   return `<button type="button" class="lab-position" id="series-${phase}-${id}" style="left:${at.x}%;top:${at.y}%" title="${esc(desktopPositionNames[place])}" ${extra}><b>${place}</b>${body}</button>`;};
  const named=slot=>`<small><span translate="no">${esc(name(slot))}</span></small>`;
  dialog.querySelector('.best-phases').innerHTML=!seriesPerPlayer(choice)?'':choice.phases.map(phase=>{
   const held=new Map(cells[phase].map((cell,slot)=>[cell.position,slot]));
   const pitch=mover===null?cells[phase].map((cell,slot)=>button(phase,'p'+slot,cell.position,named(slot),`data-series-player="${slot}" aria-pressed="${choice.players.has(slot)}"`)).join('')
    :catalog.positions.map(place=>{
     const slot=held.get(place.id),here=slot===mover,body=(slot===undefined?'':named(slot))+(here?'<small>当前位置</small>':'');
     const html=button(phase,place.id,place.id,body,`data-series-place="${phase} ${place.id}" ${here?'aria-current="true" disabled':`aria-pressed="${seriesTicked(current,choice,phase,mover).includes(place.id)}" ${seriesAllowed(current,choice,phase,mover,place.id)?'':'disabled'}`}`);
     return here?html.replace('class="lab-position"','class="lab-position lab-current"'):html;}).join('');
   return `<section><div class="best-phase-head"><h4>${bestPhases[phase]}</h4>${mover!==null&&choice.phases.length>1?`<button type="button" class="button small" data-series-across="${phase}" ${seriesTicked(current,choice,phase,mover).length?'':'disabled'}>复制到另一阶段</button>`:''}</div><div class="pitch lab-pitch">${seriesPitchLines}${pitch}</div></section>`;
  }).join('');
  all('chip').forEach(button=>button.onclick=()=>{mover=button.dataset.seriesChip===''?null:Number(button.dataset.seriesChip);draw();});
  all('all').forEach(button=>button.onclick=()=>{choice.players.clear();if(button.dataset.seriesAll)for(let slot=0;slot<11;slot++)choice.players.add(slot);draw();});
  all('player').forEach(button=>button.onclick=()=>{const slot=Number(button.dataset.seriesPlayer);if(!choice.players.delete(slot))choice.players.add(slot);draw();});
  all('place').forEach(button=>button.onclick=()=>{
   const [phase,id]=button.dataset.seriesPlace.split(' '),places=choice.places[phase];
   if(!places.has(mover))places.set(mover,new Set());
   if(!places.get(mover).delete(id))places.get(mover).add(id);
   draw();});
  // Adds to what is ticked in the other phase.
  all('across').forEach(button=>button.onclick=()=>{
   const from=Number(button.dataset.seriesAcross),to=1-from,fit=seriesTicked(current,choice,from,mover).filter(id=>seriesAllowed(current,choice,to,mover,id));
   choice.places[to].set(mover,new Set([...choice.places[to].get(mover)||[],...fit]));draw();});
 }
 function draw(){
  const choice=seriesChoice(current),focused=dialog.contains(document.activeElement)?document.activeElement.id:'';
  get('phase').value=choice.phases.length>1?'both':String(choice.phases[0]);
  all('kind').forEach(box=>{box.checked=choice.kinds.includes(box.dataset.seriesKind);});
  drawList();drawPitches();
  // The buttons were drawn anew: keep the keyboard where it was.
  if(focused)dialog.querySelector('#'+CSS.escape(focused))?.focus({preventScroll:true});
  estimate();
 }
 function estimate(){
  clearTimeout(timer);
  const turn=++number,speed=matchSpeed(),each=seriesFinal[seriesShared.budget],last=2*rows.length*each;
  get('final-cost').innerHTML=`· <span>最多 ${compareCount(last)} 场</span>${seriesMinutes(last,speed)}`;
  submit.disabled=true;
  const waiting=rows.filter(row=>!seriesProblem(row)&&!sizes.has(sizeKey(row)));
  const say=(...lines)=>{get('estimate').innerHTML=lines.filter(Boolean).map(line=>`<span>${line}</span>`).join(' ');};
  if(waiting.length){
   say('正在计算场次数');
   timer=setTimeout(async()=>{
    try{
     const base=seriesBase(opponents);
     for(const row of waiting){
      const key=sizeKey(row);
      let size;
      try{size=await api('/api/tactical-screen/estimate',{...base,...seriesSelection(row),plan:'best',side:0,scenario:seriesWearing(base.scenario,row)});}
      catch(error){size={problem:error.message};}
      if(turn!==number||!dialog.open)return;
      sizes.set(key,size);
     }
     drawList();estimate();
    }catch(error){if(turn===number&&dialog.open)say(esc(error.message));}
   },250);
   return;
  }
  const found=rows.map(row=>sizes.get(sizeKey(row))),bad=rows.find((row,index)=>seriesProblem(row)||found[index]?.problem);
  const search=rows.length*seriesShared.budget,total=search+(seriesShared.final&&rows.length>1?last:0);
  if(bad){say(`<b class="over" translate="no">${esc(bad.name)}</b> <span class="over">${esc(seriesProblem(bad)||sizes.get(sizeKey(bad)).problem)}</span>`);return;}
  say(`<span>${rows.length} 套战术 × ${compareCount(seriesShared.budget)} 场 = ${compareCount(search)} 场</span>${seriesMinutes(search,speed)}`,
   total!==search&&`<span>连同最后一轮共 ${compareCount(total)} 场</span>${seriesMinutes(total,speed)}`,
   `<span>${opponents.length} 个对手</span>`,
   `每套战术提升的 95% 区间：约 ±${Math.max(...found.map(size=>size.smallest)).toFixed(2)} 净 xG`,
   rows.length>1&&!seriesShared.final&&'没有最后一轮时，每套战术只与自己的原版比较，战术之间没有排名。',
   '所有战术都使用战术板上球队的定位球、主罚人选和对位指令。');
  submit.disabled=starting;
 }
 get('phase').onchange=event=>{seriesChoice(current).phases=event.target.value==='both'?[0,1]:[Number(event.target.value)];draw();};
 all('kind').forEach(box=>box.onchange=()=>{seriesChoice(current).kinds=bestKinds.map(([kind])=>kind).filter(kind=>dialog.querySelector(`[data-series-kind="${kind}"]`).checked);draw();});
 get('same').onclick=()=>{rows.filter(row=>row!==current).forEach(row=>seriesCopy(current,row));draw();get('hint').textContent='已按位置复制到所有战术';};
 const form=dialog.querySelector('form');
 get('budget').value=String(seriesShared.budget);get('both').checked=seriesShared.both;get('final').checked=seriesShared.final;
 all('quality').forEach(box=>{box.checked=seriesShared.qualities.includes(box.dataset.seriesQuality);});
 form.oninput=()=>{
  seriesShared={budget:Number(get('budget').value),both:get('both').checked,final:get('final').checked,qualities:all('quality').filter(box=>box.checked).map(box=>box.dataset.seriesQuality)};
  localStorage.setItem(seriesKey,JSON.stringify(seriesShared));drawList();estimate();
 };
 form.onsubmit=async event=>{
  event.preventDefault();
  if(submit.disabled||starting)return;
  starting=true;submit.disabled=true;get('estimate').textContent='正在准备组合战术';
  try{
   const base=seriesBase(opponents),single=rows.length===1;
   const response=await api(single?'/api/run-tactical-screen':'/api/run-best-series',single?{...base,...seriesSelection(current),plan:'best',side:0,scenario:seriesWearing(base.scenario,current)}
    :{...base,tactics:rows.map(tacticEntry),choices:rows.map(seriesSelection),final:seriesShared.final});
   dialog.close();tacticListDialog?.close();activeJob=response.id;polledJob=selectedJob=null;view='results';await poll();
  }catch(error){starting=false;get('estimate').innerHTML=`<span class="over">${esc(error.message)}</span>`;submit.disabled=false;}
 };
 get('close').onclick=()=>dialog.close();
 dialog.onclose=()=>{clearTimeout(timer);number++;dialog.remove();};
 document.body.append(dialog);dialog.showModal();draw();
}

// The overview above each result of the series.
const seriesViews=new Map();
function seriesState(row){
 const running=['queued','running'].includes(row.status);
 if(row.status==='queued')return '等待中';
 if(row.status==='complete')return '已完成';
 if(!running)return {paused:'已暂停',cancelled:'已停止',interrupted:'已中断',error:'有比赛失败'}[row.status];
 return row.step==='proof'||row.step==='again'?'正在验证':'正在搜索';
}
function seriesRow(row,selected){
 const range=row.result&&`${bestSigned(row.result.gain)} <small>${bestSigned(row.result.low)} ～ ${bestSigned(row.result.high)}</small>`;
 return `<tr ${row.id===selected?'aria-current="true"':''}><th scope="row"><span translate="no">${esc(row.tactic)}</span></th><td>${seriesState(row)} <small>${compareCount(row.completed)} / ${compareCount(Math.max(row.total,row.completed))}</small></td>
 ${row.nothing?'<td colspan="4">没有找到更好的战术</td>':row.result?`<td>${bestSigned(row.result.own)}</td><td>${bestSigned(row.result.new)}</td><td class="${row.result.verdict}">${range}</td><td>${row.changes}</td>`:`<td colspan="4">${['queued','running'].includes(row.status)?'':'没有测得提升的数值'}</td>`}
 <td>${row.id===selected?'<small>显示在下方</small>':`<button type="button" class="button small" data-series-open="${row.id}">打开</button>`} ${row.result?`<button type="button" class="button small" data-best-save="${row.id}">${row.result.verdict==='better'?'保存新战术':'导出试过的战术'}</button>`:''}</td></tr>`;
}
// The final round as the comparison page understands it.
const seriesFinalJob=view=>({id:'series-'+view.id,status:view.last.status==='complete'?'shown':view.last.status,tactical_report:{dropped:[],...view.last.table},tactical_screen:{tactics:view.last.tactics.map(name=>({name}))}});
function seriesRanking(view){
 const model=compareModel(seriesFinalJob(view));
 return {...model,key:'series',rows:model.rows.map(row=>({...row,unfolds:false}))};
}
function seriesCard(id,selected){
 const view=seriesViews.get(id),head=`<section class="card best-series" data-fold-key="best-series" data-series="${id}"><div class="card-head"><h3>${view?`寻找最佳战术：${view.count} 套战术`:'寻找最佳战术'}</h3></div><div class="card-body">`;
 if(!view)return head+'</div></section>';
 const playing=row=>['queued','running'].includes(row.status),jobs=[...view.searches,...view.last?[view.last]:[]],busy=jobs.some(playing)||view.preparing;
 const left=jobs.some(row=>!['complete','queued','running'].includes(row.status)),measured=view.searches.some(row=>row.result);
 const last=view.last,ranked=last?.table?.leader!=null,ranking=ranked&&last.id!==selected;
 // The report of the final round itself starts with the ranking.
 const note=view.problem?`<p class="notice"><span>最后一轮未能开始：</span>${esc(view.problem)}</p>`:!last&&!busy&&!left&&!view.final?'<p class="tiny muted">每套战术只与自己的原版比较过，所以战术之间没有排名。最后一轮让它们对阵相同的对手。</p>':'';
 const button=busy?'':left?'<button type="button" class="button primary" data-series-resume>继续全部</button>':!last?'<button type="button" class="button primary" data-series-resume>进行最后一轮</button>':'';
 return head+(ranking?compareVerdict(seriesFinalJob(view))+tacticTableHtml(seriesRanking(view)):'')+(view.preparing?'<p class="tiny muted">正在准备最后一轮</p>':'')+note+(button?`<div class="best-actions">${button}</div>`:'')+
  `<div class="table-scroll"><table class="series-table"><thead><tr><th>战术</th><th>进度</th><th>原版净 xG</th><th>新版净 xG</th><th>提升 <small>95% 区间</small></th><th>改动</th><th></th></tr></thead><tbody>${view.searches.map(row=>seriesRow(row,selected)).join('')}
  ${last?`<tr ${last.id===selected?'aria-current="true"':''}><th scope="row">最后一轮</th><td>${playing(last)&&last.status==='running'?'比赛进行中':seriesState(last)} <small>${compareCount(last.completed)} / ${compareCount(last.total)}</small></td><td colspan="4"></td><td>${last.id===selected?'<small>显示在下方</small>':`<button type="button" class="button small" data-series-open="${last.id}">打开</button>`}</td></tr>`:''}</tbody></table></div>
  ${ranked?'<p class="tiny muted">最后一轮的对手就是搜索时的对手，排名只对这些对手成立。</p>':''}${measured?'<p class="tiny muted">提升来自新战术与原战术之间的新比赛，不来自搜索。</p>':''}</div></section>`;
}
// The lab searches the tactic on the board; several tactics come from the tactic list.
const openBestTacticPrevious=openBestTactic;
openBestTactic=function(){
 openBestTacticPrevious();
 const dialog=[...document.querySelectorAll('.best-tactic-dialog')].at(-1);
 if(!dialog||saveMode==='save')return;
 const button=document.createElement('button');button.type='button';button.className='button small series-entry';button.textContent='多套战术…';button.title='在战术列表中勾选测试战术和对手';
 button.onclick=()=>{dialog.close();openTacticList();};
 dialog.querySelector('h2').append(button);
};
const seriesReportPrevious=tacticalReport;
tacticalReport=function(job){return (job.series?seriesCard(job.series.id,job.id):'')+seriesReportPrevious(job);};
function seriesRedraw(id){
 const card=$('.best-series');
 if(view!=='results'||card?.dataset.series!==id)return;
 const body=document.createElement('div');body.innerHTML=seriesCard(id,selectedJob.id);
 card.querySelector('h3').textContent=body.querySelector('h3').textContent;
 card.querySelector('.card-body').replaceWith(body.querySelector('.card-body'));
 seriesBind();
}
async function seriesRead(id){
 const found=await api('/api/series?id='+id);
 seriesViews.set(id,found);seriesRedraw(id);
 const known=[...found.searches,...found.last?[found.last]:[]];
 if(known.some(row=>!history.some(job=>job.id===row.id)))history=(await api('/api/jobs?brief=1')).reverse();
 return found;
}
// Goes on to the next search, and waits for the final round while it is being prepared.
async function seriesFollow(id,tries=0){
 const found=await seriesRead(id),jobs=[...found.searches,...found.last?[found.last]:[]];
 const playing=jobs.find(row=>row.status==='running')||jobs.find(row=>row.status==='queued');
 if(playing&&playing.id!==activeJob&&(!activeJob||jobs.some(row=>row.id===activeJob))){
  // A search that still waits gives way to the one being played.
  if(selectedJob?.status==='queued'&&jobs.some(row=>row.id===selectedJob.id))selectedJob=null;
  clearTimeout(pollTimer);activeJob=playing.id;polledJob=null;pollTimer=setTimeout(poll,300);
 }else if(!activeJob&&!playing&&found.final&&!found.last&&!found.problem&&tries<40&&found.searches.every(row=>row.status==='complete'))pollTimer=setTimeout(()=>seriesFollow(id,tries+1).catch(()=>{}),1500);
}
const pollBeforeSeries=poll;
poll=async function(){
 await pollBeforeSeries();
 if(polledJob?.series)try{await seriesFollow(polledJob.series.id);}catch(_){}
};
function seriesBind(){
 const card=$('.best-series');
 if(!card)return;
 const id=card.dataset.series,found=seriesViews.get(id);
 if(!found){seriesRead(id).catch(error=>toast(error.message));return;}
 if(card.querySelector('[data-tactic-table="series"]')){const model=seriesRanking(found);tacticTableBind(model,()=>{compareView(seriesFinalJob(found)).sort=model.sort;seriesRedraw(id);});}
 $$('[data-series-open]').forEach(button=>button.onclick=()=>openJob(button.dataset.seriesOpen));
 $$('.best-series [data-best-save]').forEach(button=>button.onclick=()=>bestSave(button));
 $$('[data-series-resume]').forEach(button=>button.onclick=async()=>{
  button.disabled=true;
  try{activeJob=(await api('/api/series/resume',{id,workers:Number($('#workers').value)})).id;await poll();}
  catch(error){toast(error.message);button.disabled=false;}
 });
}
const seriesBindPrevious=bind;
bind=function(){seriesBindPrevious();if(view==='results')seriesBind();};
