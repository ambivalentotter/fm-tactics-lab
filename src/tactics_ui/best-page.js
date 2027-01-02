'use strict';
// Find best tactic, the first tab of the Lab page: which tactics, what may change in them, how many matches, start.
// One tactic or eight, from the ticks of the tactic list; without a tick the tactic on the board is searched.
// What each tactic may change is kept in seriesChoices (best-series.js), everything else here.
const bestView={shown:null,mode:'players',picked:new Set(),side:0,career:{id:'',rows:null,qualities:[]}};
let bestTogether=new Set(); // the tactics last shown together; one that joins them takes over their choice
const bestNear=20; // positions this far apart on the pitch are next to each other

// A player of one of these midfield lines can also be put wide in it.
const bestWide=[[['DML','DMC','DMR'],['WBL','WBR']],[['MCL','MC','MCR'],['ML','MR']]];

// Free places next to a player's own, and the wide ones of his line.
function nearbyPlaces(row,phase,slot){
 const cells=row.tactic.phases[phase],held=new Set(cells.map(cell=>cell.position)),at=id=>catalog.positions.find(place=>place.id===id),own=at(cells[slot].position),wide=bestWide.find(([line])=>line.includes(own.id))?.[1]??[];
 return catalog.positions.filter(place=>place.id!=='GK'&&!held.has(place.id)&&(wide.includes(place.id)||Math.hypot(place.x-own.x,place.y-own.y)<=bestNear)).map(place=>place.id);
}
// The players of another tactic who stand where the given ones stand in the shown tactic.
function sameSlots(shown,row,phase,slots){
 return row===shown?slots:slots.map(slot=>row.tactic.phases[phase].findIndex(cell=>cell.position===shown.tactic.phases[phase][slot].position)).filter(slot=>slot>=0);
}

function openBestTactic(){
 const pane=labPane('best-page'),career=saveMode==='save',careerKey=career?saveInfo.id+'/'+saveClub:'';
 if(career&&bestView.career.id!==careerKey)bestView.career={id:careerKey,rows:null,qualities:[]};
 let rows=[],shown,timer,turn=0,starting=false,sizes=new Map();
 const against=()=>bestView.career.rows??=saveOpponents.filter(row=>saveChosen.has(row.key)&&row.available);
 const qualities=()=>career?bestView.career.qualities:seriesShared.qualities;
 const names=slot=>{const team=state.teams[shown.board?shown.side:0];return displayName(team.players[team.lineup[slot]]);};
 // On the pitch a sample player is a number and a long name is cut to its last word; the tooltip has all of it.
 const short=slot=>{const own=names(slot),number=/^(?:主队球员|客队球员)\s*(\d+)$/.exec(own)?.[1],name=number??FM27I18n.label(own);return name.length>11?name.split(' ').at(-1):name;};
 const ticked=()=>!career&&tacticsTaking('test').length>0;
 // The rows of the list; the board's tactic stands in when none is ticked.
 function readRows(){
  const side=career?0:bestView.side;
  rows=ticked()?tacticsTaking('test'):[{id:'board-'+side,side,board:true,...boardTactic(side)}];
  shown=rows.find(row=>row.id===bestView.shown)??rows[0];
 }
 readRows();
 pane.innerHTML=`<form class="best-form">
 <section class="card best-step best-tactics"><h2><i>1</i>哪些战术</h2>
  <div class="best-list" role="group" aria-label="战术" data-best-list></div><div data-best-source></div>
  <h3>对阵谁</h3><div class="best-against" data-best-against></div></section>
 <section class="card best-step best-what"><h2><i>2</i>可以改动的内容 <label class="best-same" title="按位置复制，不按球衣号码"><input type="checkbox" data-best-same>所有战术相同</label></h2>
  <div class="best-kinds">${bestKinds.map(([kind,label],index)=>`${index===1?'<small>实验性：</small>':''}<label><input type="checkbox" data-best-kind="${kind}"><span>${label}</span></label>`).join('')}</div>
  <div class="best-tools" data-best-tools></div><p class="best-hint" data-best-hint role="status"></p>
  <div class="best-phases" data-best-phases></div></section>
 <section class="card best-step best-start"><h2><i>3</i>场数与开始</h2>
  <div class="best-depths" role="radiogroup" aria-label="每套战术的场数" data-best-depths></div>
  <label class="best-final" title="全部对阵相同的对手" data-best-final-line><input type="checkbox" data-best-final><span>最后一轮：为原版与新版排名</span><small data-best-final-cost></small></label>
  <fieldset class="best-conditions"><legend>球队实力（被测球队在前）</legend>
   ${catalog.lab_matchups.map(row=>`<label><input type="checkbox" data-best-quality="${row.id}"><span>${labMatchupNames[row.id]}</span><span>CA ${row.tested_ca} 对 ${row.opponent_ca}</span></label>`).join('')}
   <p class="tiny muted" data-best-players></p>
   <label><input type="checkbox" data-best-both>主客场各测</label></fieldset>
  <div class="best-estimate" data-best-estimate role="status"></div>
  <button type="submit" class="button primary" data-starts disabled>开始</button></section></form>`;
 const get=name=>pane.querySelector(`[data-best-${name}]`),all=name=>[...pane.querySelectorAll(`[data-best-${name}]`)],submit=pane.querySelector('[type=submit]');
 const edited=()=>seriesShared.same?rows:[shown];
 const keep=()=>localStorage.setItem(seriesKey,JSON.stringify(seriesShared));

 // What the choices become. Every edit goes to all tactics, or to the shown one alone.
 function letPlayers(slots,on){
  const lead=seriesChoice(shown).phases[0];
  for(const row of edited())for(const slot of sameSlots(shown,row,lead,slots))seriesChoice(row).players[on?'add':'delete'](slot);
 }
 function letPlaces(phase,slots,ids,on){
  for(const row of edited())for(const slot of sameSlots(shown,row,phase,slots)){
   const places=seriesChoice(row).places[phase];
   if(!places.has(slot))places.set(slot,new Set());
   for(const id of ids)places.get(slot)[on?'add':'delete'](id);
  }
 }
 // Each tactic has its own free places next to a player.
 function nearby(slots=null){
  for(const row of edited())for(const phase of [0,1])for(const slot of slots?sameSlots(shown,row,phase,slots):seriesMovers(seriesChoice(row)))
   if(slot)seriesChoice(row).places[phase].set(slot,new Set(nearbyPlaces(row,phase,slot)));
 }

 function drawRows(){
  get('list').innerHTML=rows.map(row=>{
   const problem=seriesProblem(row)||sizes.get(sizeKey(row))?.problem;
   return `<button type="button" id="best-row-${row.id}" data-best-row="${row.id}" aria-pressed="${row===shown}"><b translate="no">${esc(row.name)}</b><small>${seriesSummary(row,seriesShared.same&&rows.length>1)}</small>${problem?`<small class="over">${esc(problem)}</small>`:''}</button>`;}).join('');
  all('row').forEach(button=>button.onclick=()=>{shown=rows.find(row=>row.id===button.dataset.bestRow);bestView.shown=shown.id;bestView.picked.clear();draw();});
  get('source').innerHTML=career?'':ticked()?`<button type="button" class="button small" data-best-list-open>更改战术…</button>${rows.length>seriesMost?`<p class="tiny over">最多 ${seriesMost} 套测试战术</p>`:''}`
   :`<div class="segmented">${[0,1].map(side=>`<button type="button" data-best-side="${side}" aria-pressed="${side===bestView.side}" class="${side===bestView.side?'active':''}">${side?'客队':'主队'}</button>`).join('')}</div> <button type="button" class="button small" data-best-list-open>选择其他战术…</button>`;
  if(get('list-open'))get('list-open').onclick=()=>openTacticList();
  all('side').forEach(button=>button.onclick=()=>{bestView.side=Number(button.dataset.bestSide);bestView.picked.clear();refresh();});
  if(career){
   get('against').innerHTML=`<span><b>${against().length} 支球队</b> <span translate="no">${esc(against().map(row=>row.name).join(', '))}</span></span> <button type="button" class="button small" data-best-pick>选择存档对手</button>`;
   get('pick').onclick=pickOpponents;
   return;
  }
  const opponents=tacticsTaking('opponent');
  get('against').innerHTML=labAgainst(opponents.length?opponents.map(row=>row.name):[boardTactic(ticked()?1:1-bestView.side).name]);
  pane.querySelector('[data-lab-opponents]').onclick=()=>openTacticList();
 }
 async function pickOpponents(event){
  const button=event.currentTarget,[id,club]=[saveInfo.id,saveClub];
  button.disabled=true;
  try{
   let report;
   while((report=await api('/api/save/opponents',{id,club_uid:club})).status==='reading'){
    if(!pane.open)return;
    say(esc(report.stage||'正在读取存档对手'));
    await new Promise(resolve=>setTimeout(resolve,1200));
   }
   if(!pane.open||saveInfo?.id!==id||saveClub!==club)return;
   if(report.status==='error')throw Error(report.stage);
   showSaveOpponents(report,{initial:new Set(against().map(row=>row.key)),scope:'all',onAccept:keys=>{
    bestView.career.rows=report.opponents.filter(row=>row.available&&keys.has(row.key));if(pane.open)refresh();}});
   estimate();
  }catch(error){say(`<span class="over">${esc(error.message)}</span>`);}
  finally{button.disabled=false;}
 }

 // The pitches: first who may change, then, when positions may change, where the chosen players may play.
 function drawPitches(){
  const choice=seriesChoice(shown),perPlayer=seriesPerPlayer(choice),moving=choice.kinds.includes('position'),picked=bestView.picked;
  if(!moving)bestView.mode='players';
  const placing=bestView.mode==='places',movers=seriesMovers(choice);
  for(const slot of [...picked])if(!placing||!movers.includes(slot))picked.delete(slot);
  const slots=[...picked],scope=slots.length?slots:movers;
  get('tools').innerHTML=!perPlayer?'':`${moving?`<div class="segmented" role="group" aria-label="在球场上选择"><button type="button" id="best-mode-players" data-best-mode="players" aria-pressed="${!placing}" class="${placing?'':'active'}">谁可以改动（${choice.players.size}）</button><button type="button" id="best-mode-places" data-best-mode="places" aria-pressed="${placing}" class="${placing?'active':''}">可以改踢哪里（${seriesPlaces(shown,choice)}）</button></div>`:''}
   ${placing?`<button type="button" class="button small" data-best-do="pick">${slots.length===movers.length?'全不选':'全选'}</button><button type="button" class="button small" data-best-do="near" title="${slots.length?'为选中的球员勾选身边的空位':'为每名球员勾选身边的空位'}">相邻空位</button><button type="button" class="button small" data-best-do="clear" title="${slots.length?'清除选中球员的位置':'清除全部位置'}">清除</button>`
   :'<button type="button" class="button small" data-best-do="all">全选</button><button type="button" class="button small" data-best-do="none">全不选</button>'}`;
  get('hint').innerHTML=!perPlayer?'只改动球队指令与心态，球员保持不变。':!placing?'<span>紫色的球员可以改动。点击一名球员即可选中或取消，也可拖出一个框一次选择多名。</span>':
   !slots.length?'<span>点击一名球员，或拖出一个框选中多名，再点击他们可以改踢的位置。</span>':
   `<b>${slots.length>3?`已选 ${slots.length} 名球员`:slots.map(slot=>`<span translate="no">${esc(names(slot))}</span>`).join(', ')}</b> · <span>点击可以改踢的位置，⇄ 为与队友换位</span>`;
  const at=id=>catalog.positions.find(place=>place.id===id),where=id=>{const place=at(id);return `left:${place.x}%;top:${place.y}%`;};
  get('phases').innerHTML=bestPhases.map((label,phase)=>{
   const on=choice.phases.includes(phase),cells=shown.tactic.phases[phase],held=new Set(cells.map(cell=>cell.position)),dead=!on||!perPlayer?'disabled':'';
   const own=slot=>seriesTicked(shown,choice,phase,slot);
   const players=cells.map((cell,slot)=>{
    const may=choice.players.has(slot),count=moving?own(slot).length:0,selected=placing&&picked.has(slot);
    const state=placing?`aria-pressed="${selected}" ${slot&&may?'':'disabled'}`:`aria-pressed="${may}"`;
    const player=`<button type="button" class="lab-position best-player${placing?' placing':''}" id="best-${phase}-player-${slot}" data-best-player="${slot}" style="${where(cell.position)}" title="${esc(names(slot))} · ${esc(desktopPositionNames[cell.position])}" ${state} ${dead}><b>${cell.position}</b><small><span translate="no">${esc(short(slot))}</span></small>${count?`<i title="可以改踢的位置数">${count}</i>`:''}</button>`;
    // A teammate's place: the two change places.
    const swap=placing&&slots.length&&slot&&may&&slots.some(other=>other!==slot);
    return player+(swap?`<button type="button" class="best-swap" id="best-${phase}-swap-${slot}" data-best-place="${phase} ${cell.position}" style="${where(cell.position)}" aria-pressed="${slots.filter(other=>other!==slot).every(other=>own(other).includes(cell.position))}" title="与队友换位" aria-label="与队友换位" ${dead}>⇄</button>`:'');}).join('');
   const places=!placing?'':catalog.positions.filter(place=>!held.has(place.id)&&place.id!=='GK').map(place=>{
    const able=(slots.length?slots:movers).filter(slot=>own(slot).includes(place.id)),full=slots.length&&able.length===slots.length;
    return `<button type="button" class="best-place${able.length&&!full?' some':''}" id="best-${phase}-place-${place.id}" data-best-place="${phase} ${place.id}" style="${where(place.id)}" aria-pressed="${!!full}" title="${esc(desktopPositionNames[place.id])}" ${slots.length?'':'disabled'} ${dead}>${place.id}</button>`;}).join('');
   return `<div class="best-phase${on?'':' off'}"><div class="best-phase-head"><label><input type="checkbox" data-best-phase="${phase}" ${on?'checked':''}>${label}</label>
    ${placing&&on&&choice.phases.length>1?`<button type="button" class="button small" data-best-across="${phase}" title="把可以改踢的位置也加到另一个阶段">${phase?'← 复制':'复制 →'}</button>`:''}</div>
    <div class="pitch lab-pitch" data-best-pitch="${phase}">${seriesPitchLines}${places}${players}</div></div>`;
  }).join('');
  const press=(name,act)=>all(name).forEach(button=>button.onclick=()=>act(button));
  press('mode',button=>{bestView.mode=button.dataset.bestMode;draw();});
  const actions={
   all:()=>letPlayers([...Array(11).keys()],true),none:()=>letPlayers([...Array(11).keys()],false),
   pick:()=>{if(slots.length===movers.length)picked.clear();else movers.forEach(slot=>picked.add(slot));},
   near:()=>nearby(slots.length?slots:null),
   clear:()=>{for(const row of edited())for(const phase of [0,1])for(const slot of slots.length?sameSlots(shown,row,phase,slots):[...seriesChoice(row).places[phase].keys()])seriesChoice(row).places[phase].delete(slot);},
  };
  press('do',button=>{actions[button.dataset.bestDo]();draw();});
  press('player',button=>{
   const slot=Number(button.dataset.bestPlayer);
   if(!placing)letPlayers([slot],!choice.players.has(slot));
   else if(pressed.ctrl)picked.delete(slot)||picked.add(slot);
   else{const only=slots.length===1&&slots[0]===slot;picked.clear();if(!only)picked.add(slot);}
   draw();});
  press('place',button=>{
   const [phase,id]=[Number(button.dataset.bestPlace.split(' ')[0]),button.dataset.bestPlace.split(' ')[1]];
   letPlaces(phase,slots.filter(slot=>shown.tactic.phases[phase][slot].position!==id),[id],button.getAttribute('aria-pressed')!=='true');draw();});
  // Adds to what is ticked on the other pitch.
  press('across',button=>{
   const from=Number(button.dataset.bestAcross);
   for(const slot of scope)letPlaces(1-from,[slot],seriesTicked(shown,choice,from,slot).filter(id=>seriesAllowed(shown,choice,1-from,slot,id)),true);
   draw();});
  all('phase').forEach(box=>box.onchange=()=>{
   const phase=Number(box.dataset.bestPhase),phases=[0,1].filter(other=>other===phase?box.checked:choice.phases.includes(other));
   for(const row of edited())seriesChoice(row).phases=phases.length?[...phases]:[1-phase];
   draw();});
  all('pitch').forEach(pitch=>dragBox(pitch,(hit,ctrl)=>{
   const found=hit.map(button=>Number(button.dataset.bestPlayer));
   if(!placing)letPlayers(found,!found.every(slot=>choice.players.has(slot)));
   else{if(!ctrl)picked.clear();found.forEach(slot=>picked.add(slot));}
   draw();}));
 }
 // A box drawn on a pitch takes every player in it. A short press stays a click.
 const pressed={ctrl:false,x:0,y:0};
 function dragBox(pitch,take){
  let start=null,frame=null;
  const box=event=>{
   const area=pitch.getBoundingClientRect(),x=Math.min(Math.max(event.clientX,area.left),area.right),y=Math.min(Math.max(event.clientY,area.top),area.bottom);
   return {left:Math.min(start.x,x),right:Math.max(start.x,x),top:Math.min(start.y,y),bottom:Math.max(start.y,y),area};
  };
  const end=()=>{start=null;frame?.remove();frame=null;};
  pitch.onpointerdown=event=>{pressed.ctrl=event.ctrlKey||event.metaKey||event.shiftKey;if(!event.button)start={x:event.clientX,y:event.clientY,id:event.pointerId};};
  pitch.onpointermove=event=>{
   if(!start||event.pointerId!==start.id)return;
   if(!frame){
    if(Math.hypot(event.clientX-start.x,event.clientY-start.y)<6)return;
    frame=document.createElement('div');frame.className='best-box';pitch.append(frame);
    try{pitch.setPointerCapture(event.pointerId);}catch(_){}
   }
   const {left,right,top,bottom,area}=box(event);
   Object.assign(frame.style,{left:left-area.left-pitch.clientLeft+'px',top:top-area.top-pitch.clientTop+'px',width:right-left+'px',height:bottom-top+'px'});
  };
  pitch.onpointerup=event=>{
   if(!start||event.pointerId!==start.id)return;
   if(!frame){start=null;return;}
   const {left,right,top,bottom}=box(event);end();
   const hit=[...pitch.querySelectorAll('[data-best-player]:not(:disabled)')].filter(button=>{const r=button.getBoundingClientRect(),x=(r.left+r.right)/2,y=(r.top+r.bottom)/2;return x>=left&&x<=right&&y>=top&&y<=bottom;});
   if(hit.length)take(hit,event.ctrlKey||event.metaKey||event.shiftKey);
  };
  pitch.onpointercancel=end;
 }

 // Matches and start ----------------------------------------------------------
 const sizeKey=row=>JSON.stringify([row.id,seriesSelection(row),qualities(),seriesShared.both,seriesShared.budget,familiarityText(true)]);
 const say=(...lines)=>{get('estimate').innerHTML=lines.filter(Boolean).map(line=>`<span class="lab-estimate-line">${line}</span>`).join('');};
 function request(row){
  const scenario=ticked()?wearingTactic(withOpponents(clone(state)),row):career?clone(state):withOpponents(clone(state));
  return {...shared(scenario),...seriesSelection(row),plan:'best',side:row.board?row.side:0};
 }
 const shared=scenario=>({scenario,...(career?{save_id:saveInfo.id,club_uid:saveClub,opponents:against().map(row=>row.key)}:{opponents:chosenOpponents()}),budget:seriesShared.budget,home_away:seriesShared.both,
  players:qualities().length?'automatic':'edited',matchups:qualities(),seed_mode:$('#seed-mode').value,first_seed:Number($('#seed').value),workers:Number($('#workers').value)});
 // Every search of this depth, and the final round where one is played.
 const searchTotal=budget=>rows.length*(budget+(rows.length>1&&seriesShared.final?2*seriesFinal[budget]:0));
 function drawDepths(found){
  const speed=matchSpeed(),several=rows.length>1;
  get('depths').innerHTML=bestDepths.map((budget,index)=>{
   // A depth too small for what one of the tactics may change cannot be chosen.
   const small=found.some(size=>size?.depths?.find(row=>row.budget===budget)?.available===false);
   return `<label class="${small?'small':''}"><input type="radio" name="best-depth" value="${budget}" data-best-depth ${budget===seriesShared.budget?'checked':''} ${small?'disabled':''}><b>${['快速','标准','彻底'][index]}</b><small><span>${several?'每套 ':''}${compareCount(budget)} 场</span>${small?'<span>对此选择过少</span>':speed?`<span>约 ${bestMinutes(searchTotal(budget)/speed)}${several?`（${rows.length} 套合计）`:''}</span>`:''}</small></label>`;}).join('');
  all('depth').forEach(box=>box.onchange=()=>{seriesShared.budget=Number(box.value);keep();estimate();});
 }
 function estimate(){
  clearTimeout(timer);
  const current=++turn,speed=matchSpeed(),several=rows.length>1;
  const found=rows.map(row=>sizes.get(sizeKey(row)));
  submit.disabled=true;
  drawDepths(found);
  get('final-line').hidden=!several;
  const last=2*rows.length*seriesFinal[seriesShared.budget];
  get('final-cost').textContent=`最多 ${compareCount(last)} 场`;
  get('players').innerHTML=`${qualities().length?'双方都使用标准球员。':editedPlayersNote(shown.board?shown.side:0,career)} <span>${familiarityText(qualities().length>0)}</span>`;
  const problem=rows.length>seriesMost?`最多 ${seriesMost} 套测试战术`:career&&!against().length?'请选择存档对手':'',bad=rows.find(row=>seriesProblem(row));
  if(problem||bad){drawRows();say(`<span class="over">${bad&&!problem&&several?`<b translate="no">${esc(bad.name)}</b> `:''}<span>${problem||seriesProblem(bad)}</span></span>`);return;}
  const waiting=rows.filter(row=>!sizes.has(sizeKey(row)));
  if(waiting.length){
   say('正在计算场次数');
   timer=setTimeout(async()=>{
    for(const row of waiting){
     const key=sizeKey(row);let size;
     try{size=await api('/api/tactical-screen/estimate',request(row));}catch(error){size={problem:error.message};}
     if(current!==turn||!pane.open)return;
     sizes.set(key,size);
    }
    drawRows();estimate();
   },220);
   return;
  }
  drawRows();
  // The depth chosen before may be too small for the present choice: the next one is taken.
  const possible=bestDepths.filter(budget=>found.every(size=>size.depths?.find(row=>row.budget===budget)?.available!==false));
  if(found.some(size=>size.depths)&&possible.length&&!possible.includes(seriesShared.budget)){seriesShared.budget=possible.find(budget=>budget>seriesShared.budget)??possible.at(-1);estimate();return;}
  const wrong=rows.find((row,index)=>found[index].problem);
  if(wrong){say(`<span class="over">${several?`<b translate="no">${esc(wrong.name)}</b> `:''}<span>${esc(sizes.get(sizeKey(wrong)).problem)}</span></span>`);return;}
   const total=searchTotal(seriesShared.budget);
  say(`<b>最多共 ${compareCount(total)} 场${speed?` · 约 ${bestMinutes(total/speed)}`:''}</b>`,
   !several&&`搜索 ${compareCount(found[0].search)} 场，再用最多 ${compareCount(found[0].proof)} 场新比赛验证；结果明确时提前结束`,
   `打满验证时的 95% 区间：约 ±${Math.max(...found.map(size=>size.smallest)).toFixed(2)} 估计积分`,
   several&&!seriesShared.final&&'没有最后一轮时，战术之间没有排名。');
  submit.disabled=starting;
 }
 function draw(){
  const choice=seriesChoice(shown),focused=pane.contains(document.activeElement)?document.activeElement.id:'';
  all('kind').forEach(box=>{box.checked=choice.kinds.includes(box.dataset.bestKind);});
  get('same').checked=seriesShared.same;get('same').closest('label').hidden=rows.length<2;
  drawRows();drawPitches();
  // The buttons were drawn anew: keep the keyboard where it was.
  if(focused)pane.querySelector('#'+CSS.escape(focused))?.focus({preventScroll:true});
  estimate();
 }
 function refresh(){
  sizes=new Map();readRows();
  if(seriesShared.same)rows.filter(row=>row!==shown&&!bestTogether.has(row.id)).forEach(row=>seriesCopy(shown,row));
  bestTogether=new Set(rows.map(row=>row.id));
  draw();
 }
 pane.refresh=refresh;
 all('kind').forEach(box=>box.onchange=()=>{
  const kinds=bestKinds.map(([kind])=>kind).filter(kind=>pane.querySelector(`[data-best-kind="${kind}"]`).checked),first=box.dataset.bestKind==='position'&&box.checked;
  for(const row of edited()){
   const choice=seriesChoice(row);choice.kinds=[...kinds];
   // Starts with the free places next to each player, so that there is something to search.
   if(first&&!seriesPlaces(row,choice))for(const phase of [0,1])for(const slot of seriesMovers(choice))choice.places[phase].set(slot,new Set(nearbyPlaces(row,phase,slot)));
  }
  if(first)bestView.mode='places';
  draw();});
 get('same').onchange=()=>{seriesShared.same=get('same').checked;keep();if(seriesShared.same)rows.filter(row=>row!==shown).forEach(row=>seriesCopy(shown,row));draw();};
 get('final').checked=seriesShared.final;get('final').onchange=()=>{seriesShared.final=get('final').checked;keep();estimate();};
 get('both').checked=seriesShared.both;get('both').onchange=()=>{seriesShared.both=get('both').checked;keep();estimate();};
 all('quality').forEach(box=>{box.checked=qualities().includes(box.dataset.bestQuality);box.onchange=()=>{
  const chosen=all('quality').filter(box=>box.checked).map(box=>box.dataset.bestQuality);
  if(career)bestView.career.qualities=chosen;else{seriesShared.qualities=chosen;keep();}
  estimate();};});
 pane.querySelector('form').onsubmit=async event=>{
  event.preventDefault();
  if(submit.disabled||starting)return;
  starting=true;submit.disabled=true;say('正在准备组合战术');
  try{
   const response=rows.length===1?await api('/api/run-tactical-screen',request(rows[0]))
    :await api('/api/run-best-series',{...shared(withOpponents(clone(state))),tactics:rows.map(tacticEntry),choices:rows.map(seriesSelection),final:seriesShared.final});
   tacticListDialog?.close();pane.close();await startedExperiment(response.id);
  }catch(error){starting=false;say(`<span class="over">${esc(error.message)}</span>`);submit.disabled=false;}
 };
 pane.addEventListener('close',()=>{clearTimeout(timer);turn++;});
 pane.showModal();refresh();
}
const bestMinutes=minutes=>minutes<60?`${Math.max(1,Math.round(minutes))} 分钟`:`${Math.floor(minutes/60)} 小时 ${Math.round(minutes%60)} 分钟`;

// The way to the latest experiment, on the line of the tabs.
function drawLabLatest(){
 const place=$('#lab-latest');if(!place)return;
 const playing=history.find(job=>['queued','running'].includes(job.status)&&job.id===activeJob);
 const job=playing??[...history].sort((a,b)=>(b.finished??b.created??0)-(a.finished??a.created??0))[0];
 place.innerHTML=job?`<span class="tiny muted">${playing?'正在进行：':'最近的实验：'}</span><span class="tiny lab-latest-name" title="${esc(FM27I18n.label(job.name)||job.id)}">${esc(FM27I18n.label(job.name)||job.id)}</span> <button type="button" class="button small">${playing?'查看进度':'打开结果'}</button>`:'';
 if(job)place.querySelector('button').onclick=()=>{showExperiment();openJob(job.id);render();};
}
const bestPageBindPrevious=bind;
bind=function(){bestPageBindPrevious();drawLabLatest();};
const bestPageRunbarPrevious=showRunbar;
showRunbar=function(job){bestPageRunbarPrevious(job);drawLabLatest();};
