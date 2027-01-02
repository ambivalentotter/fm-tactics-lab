'use strict';
const tacticalLabNames={role:'角色实验室',team:'球队指令实验室',player:'个人指令实验室',position:'位置与角色实验室'};

const automaticPromise=(confidence=.95,risk=Math.round(100-confidence*100))=>`多次实验平均，误报至多占得到确认的选项的 ${risk}%（没有确认任何选项的实验按 0% 计）。如果所测试的选项都毫无作用，至多 ${risk}% 的实验会确认某一项。其中已计入比赛的运气和估计积分本身的误差，但不包括没有测试过的对手。`;
function automaticEstimate(plan){
 const count=value=>value.toLocaleString('en-US');
 return `<span class="lab-estimate-line" title="最多 ${count(plan.maximum)} 场（波动为 ${plan.spread} 时）"><span>${plan.candidates} 个候选 · 通常约 ${count(plan.typical)} 场</span>${labMinutes(plan.typical)}</span>`;
}
// How long this many matches take at the speed of the latest experiment.
const labMinutes=matches=>{const speed=matchSpeed();return speed?` · <span>约 ${bestMinutes(matches/speed)}</span>`:'';};
// The labs of one change take their tactic from the board, not from the ticks of the list.
const labTests=side=>`<span>${saveMode==='save'?'测试：战术板上您的球队':side?'测试：战术板上的客队':'测试：战术板上的主队'}</span>${state.teams[side].tactic_name?` · <span translate="no">${esc(state.teams[side].tactic_name)}</span>`:''}`;

// The Lab page: one row of tabs, Find best tactic first, and the chosen lab below it. A lab is an element with what
// its code uses of a dialog: open, showModal(), close() and the close event. It is drawn anew with the page, and
// labMemory brings its choices back.
const labTabNames={best:'寻找最佳战术',role:'角色',position:'位置与角色',player:'个人指令',team:'球队指令',attribute:'属性'};
let labKind='best',labPaneNow=null;
function labPane(name){
 const pane=document.createElement('section');
 pane.className='lab-pane '+name;pane.open=false;
 pane.showModal=()=>{labPaneNow=pane;pane.open=true;labSteps(pane);$('#lab-pane').replaceChildren(pane);};
 pane.close=()=>{
  if(!pane.open)return;
  pane.open=false;if(labPaneNow===pane)labPaneNow=null;
  pane.dispatchEvent(new Event('close'));
 };
 return pane;
}
function labTabs(active){
 const button=kind=>`<button type="button" data-lab-kind="${kind}" aria-pressed="${kind===active}"${kind===active?' class="active"':''}>${labTabNames[kind]}</button>`;
 const [best,...single]=Object.keys(labTabNames);
 return `<div class="lab-tabs"><div class="segmented">${button(best)}</div><span class="tiny muted" id="lab-tabs-single">一次测试一项改动：</span><div class="segmented" role="group" aria-labelledby="lab-tabs-single">${single.map(button).join('')}</div><div id="lab-latest"></div></div>`;
}
// A lab's form in two steps like Find best tactic: what is tested, and next to it the opponents, matches and start.
function labSteps(pane){
 const form=pane.querySelector('form:not(.best-form)');if(!form||form.querySelector('.lab-step'))return;
 const last=':is([data-lab-conditions],[data-screen-conditions],.tactical-lab-toggles,[data-lab-estimate],[data-screen-estimate],[data-screen-status],.dialog-actions)';
 const parts=[...form.children],steps=['测试什么','对手、场数与开始'].map((title,index)=>{
  const step=document.createElement('section');step.className='lab-step card';step.innerHTML=`<h2><i>${index+1}</i>${title}</h2>`;
  step.append(...parts.filter(part=>part.matches(last)===!!index));
  return step;
 });
 form.classList.add('lab-form');form.append(...steps);
}
// change(kind) returns true when this lab shows that kind itself; otherwise the other lab takes its place.
function bindLabTabs(pane,change){pane.change=change;}
function markLabTab(pane,kind){
 labKind=kind;
 $$('.lab-tabs [data-lab-kind]').forEach(button=>{
  const on=button.dataset.labKind===kind;
  button.classList.toggle('active',on);button.setAttribute('aria-pressed',String(on));
 });
 showTacticsButton();
}

// Choices made in the labs, kept until the app is closed: each lab's own under its name,
// and under "shared" the team, opponents and team quality that every lab asks for.
const labChoices={};
const labBoard=()=>JSON.stringify(state.teams.map(team=>[team.name,team.lineup,team.phases.map(cells=>cells.map(cell=>cell.position))]));
// prefix names the lab's fields (data-<prefix>-...). extra saves and loads what is not a field; its load gets
// stale=true when the line-up, shape or tested team is no longer the one saved, so that places on the pitch are dropped.
function labMemory(key,dialog,prefix,{conditions,career,opponents,extra={save:()=>({}),load(){}},skip=[]}){
 const marker=`data-${prefix}-`,get=name=>dialog.querySelector(`[${marker}${name}]`);
 const fields=()=>[...dialog.querySelectorAll('select,input')].map(element=>{
  const name=[...element.attributes].find(attribute=>attribute.name.startsWith(marker))?.name.slice(marker.length);
  return name&&element.type!=='file'&&!skip.includes(name)&&!['side','both'].includes(name)?[name+'='+element.getAttribute(marker+name),element]:null;
 }).filter(Boolean);
 const read=element=>element.type==='checkbox'?element.checked:element.value;
 const write=(element,value)=>{
  if(element.type==='checkbox')element.checked=value;
  else if(element.tagName!=='SELECT'||[...element.options].some(option=>option.value===value&&!option.disabled))element.value=value;
 };
 let keep=true;
 // The venue is remembered with that of Find best tactic.
 get('both').addEventListener('change',()=>keepSearchAway(get('both').checked));
 const memory={
  restore(){
   get('both').checked=seriesShared.away;
   const own=labChoices[key],shared=labChoices.shared;
   if(shared){
    write(get('side'),shared.side);conditions.restore(shared.conditions);
    if(career&&shared.opponents?.id===career)opponents.set(shared.opponents.rows);
   }
   if(!own)return;
   for(const [name,element] of fields())if(Object.hasOwn(own.fields,name))write(element,own.fields[name]);
   extra.load(own.extra,own.board!==labBoard()||own.side!==get('side').value);
  },
  // Runs once, as the lab closes.
  save(){
   if(!keep)return;
   keep=false;
   labChoices[key]={board:labBoard(),side:get('side').value,fields:Object.fromEntries(fields().map(([name,element])=>[name,read(element)])),extra:extra.save()};
   const kept=career?{id:career,rows:opponents.get()}:labChoices.shared?.opponents;
   labChoices.shared={side:get('side').value,conditions:conditions.choices(),...(kept?{opponents:kept}:{})};
  },
  // Back to the defaults: forgets this lab's choices and the shared ones, then opens it again.
  reset(open){keep=false;delete labChoices[key];delete labChoices.shared;keepSearchAway(false);dialog.close();open();}
 };
 // Saved before it closes, so that the lab opened next already finds the choices.
 const close=dialog.close;
 dialog.close=()=>{memory.save();close();};
 return memory;
}

// The closed sampling block names its current choices: every field of it, or only those marked for it.
function samplingLine(dialog){
 const block=dialog.querySelector('[data-sampling]'),marked=block.querySelectorAll('label[data-summary]');
 const show=()=>{
  const labels=[...(marked.length?marked:block.querySelectorAll('label'))].filter(label=>!label.closest('[hidden]'));
  block.querySelector('[data-sampling-line]').innerHTML=labels.map(label=>{
   const input=label.querySelector('input,select');
   if(input.type==='checkbox')return input.checked?label.textContent.trim():'';
   const value=input.tagName==='SELECT'?input.selectedOptions[0]?.textContent||'':input.value;
   // A figure needs its name; a choice in words speaks for itself.
   return /^[\d.%]+$/.test(value)?label.firstChild.textContent.trim()+' '+value:value;
  }).filter(Boolean).map(text=>`<span>${esc(text)}</span>`).join(' · ');
 };
 // After the page has reacted to the change itself.
 const later=()=>setTimeout(show);
 for(const type of ['input','change'])dialog.addEventListener(type,later);
 later();
 return later;
}

function openTacticalLab(initial=labChoices.lab?.extra.kind||'role'){
 const dialog=labPane('tactical-lab-dialog card');
 const career=saveMode==='save',saveId=saveInfo?.id,clubId=saveClub;
 if(career&&(!saveLoaded||saveLoaded.save_id!==saveId||saveLoaded.club_uid!==clubId)){
  toast('请先将所选球队载入战术板');return;
 }
 let snapshot=clone(state);const sides=editableTeamSides();
 let selected=career?saveOpponents.filter(row=>saveChosen.has(row.key)&&row.available):[];
 dialog.innerHTML=`<p class="lab-tests" data-lab-about></p>
 <form><div class="attribute-options">
 <label>分析球队 ${select(sides.map(id=>({id,label:snapshot.teams[id].name})),sides.includes(side)?side:sides[0],'data-lab-side')}</label>
 <label>阶段 ${select([{id:'0',label:'有球阶段'},{id:'1',label:'无球阶段'},{id:'both',label:'有球与无球'}],String(phase),'data-lab-phase')}</label>
 <label data-lab-slot-wrap>首发位置 <select data-lab-slot></select></label>
 <label data-lab-group-wrap>指令范围 <select data-lab-group></select></label>
 <label data-lab-mark-wrap>指定盯防位置 ${select([{id:0,label:'无需指定'},...catalog.positions.map(p=>({id:p.mask,label:desktopPositionNames[p.id]}))],0,'data-lab-mark')}</label>
 <label data-lab-player-wrap>指定盯防球员 <select data-lab-player></select></label>
 </div>
 <fieldset class="attribute-slot-picker" data-lab-positions hidden><legend>要测试的位置</legend><div class="pitch lab-pitch" data-lab-pitch></div>
 <label>每个位置测试的角色 ${select([{id:'one',label:'一个角色（场次最少）'},{id:'all',label:'全部角色'}],'one','data-lab-roles')}</label>
 <p class="tiny muted" data-lab-roles-note></p><div class="lab-place-roles" data-lab-role-list></div></fieldset>
 ${career?`<button type="button" class="button" data-lab-pick>选择存档对手</button> <span data-lab-opponent-count></span><p class="tiny muted" data-lab-opponent-names translate="no"></p>`:''}
 <div data-lab-conditions></div>
 <details class="attribute-advanced" data-sampling><summary>高级设置 <span class="muted" data-sampling-line></span></summary>
 <div class="attribute-options">
 <label data-summary>抽样方式 ${select([{id:'automatic',label:'自动（推荐）'},{id:'manual',label:'手动设定场数'}],'automatic','data-lab-plan')}</label>
 </div>
 <div data-lab-automatic><div class="attribute-options">
 <label>按此差异规划场数（每场估计积分） ${select(catalog.lab_targets.targets.map(value=>({id:value,label:value.toFixed(2)})),catalog.lab_targets.target,'data-lab-target')}<small class="lab-estimate-line over" data-lab-target-problem hidden></small></label>
 <label>可信度 ${select(catalog.lab_targets.confidences.map(value=>({id:value,label:Math.round(value*100)+'%'})),catalog.lab_targets.confidence,'data-lab-confidence')}</label>
 <label>寻找 ${select([{id:'improve',label:'仅提升'},{id:'all',label:'提升与下降'}],'improve','data-lab-direction')}</label>
 <label>两项组合效应 ${select([{id:'flag',label:'顺带标记（不加场次）'},{id:'size',label:'按目标差异寻找（更多场次）'}],'flag','data-lab-interactions')}</label>
 </div><p class="tiny muted" data-lab-promise></p></div>
 <div data-lab-manual hidden><div class="attribute-options">
 <label data-summary>探索种子数 <input type="number" data-lab-discovery min="4" max="100" value="8" required><small class="lab-estimate-line over" data-lab-discovery-range hidden>请输入 4–100 的整数</small></label>
 <label data-summary>复测种子数 <input type="number" data-lab-verification min="2" max="200" value="32" required><small class="lab-estimate-line over" data-lab-verification-range hidden>请输入 2–200 的整数</small></label>
 </div>
 <label class="tactical-lab-toggles"><input type="checkbox" data-lab-all>复测全部候选</label>
 <p class="tiny muted">默认每组最多复测两个候选。原战术和候选使用同一组对手、主客场及种子。</p></div></details>
 <div class="tactical-lab-toggles"><label><input type="checkbox" data-lab-both>主客场各测</label>
 <label><input type="checkbox" data-lab-events>记录红黄牌（红黄牌上限需要）</label></div>
 <p data-lab-estimate role="status"></p>
 <p data-lab-by-hand><button type="button" class="button small">手动设定场数</button></p>
 <div class="dialog-actions"><button type="button" class="button" data-lab-reset>重置</button>
 <button type="submit" class="button primary" data-starts disabled>开始</button></div></form>`;
 const get=name=>dialog.querySelector('[data-lab-'+name+']'),form=dialog.querySelector('form');
 const submit=form.querySelector('[type=submit]');
 const chosenPositions=new Set(),chosenRoles=new Map(); // place -> the role the user picked instead of the suggested one
 // A career opponent on the board is not the one being played.
 const experimentTeams=()=>career?[snapshot.teams[0]]:snapshot.teams;
 let kind=initial,estimateTimer,requestNumber=0,starting=false;
 const phases=()=>get('phase').value==='both'?[0,1]:[Number(get('phase').value)];
 function payload(){
  const selectedSlot=get('slot').value;
  return {scenario:snapshot,kind,side:Number(get('side').value),phases:phases(),
   slots:kind==='team'?[0]:selectedSlot==='all'?Array.from({length:11},(_,i)=>i):[Number(selectedSlot)],
   groups:!['team','player'].includes(kind)||get('group').value==='all'?[]:[Number(get('group').value)],
   ...(kind==='position'?{positions:[...chosenPositions],place_roles:get('roles').value==='all'?'all':Object.fromEntries([...chosenRoles].filter(([id])=>chosenPositions.has(id)))}:{}),mark_position:Number(get('mark').value),
   ...(!get('player-wrap').hidden&&get('player').value!==''?{mark_player:Number(get('player').value)}:{}),
   ...(career?{save_id:saveId,club_uid:clubId,opponents:selected.map(row=>row.key)}:{}),...conditions.payload(),
   seed_mode:$('#seed-mode').value,first_seed:Number($('#seed').value),workers:Number($('#workers').value),
   ...(get('manual').hidden?{}:{exploration_count:Number(get('discovery').value),validation_count:Number(get('verification').value)}),
   home_away:get('both').checked,validate_all:get('all').checked,plan:get('plan').value,
   target:Number(get('target').value),confidence:Number(get('confidence').value),direction:get('direction').value,interactions:get('interactions').value,
   event_details:get('events').checked};
 }
 function estimate(){
  get('by-hand').hidden=get('plan').value==='manual';
  get('promise').textContent=automaticPromise(Number(get('confidence').value));
  clearTimeout(estimateTimer);
  const current=++requestNumber;
  submit.disabled=true;get('target-problem').hidden=true;
  if(!dialog.open||starting)return;
  // Match counts that are not used cannot stop the start; one outside its limits has no estimate.
  for(const name of ['discovery','verification']){
   const field=get(name);field.disabled=get('manual').hidden;
   get(name+'-range').hidden=field.disabled||field.checkValidity();
   // A lab opens with its last entries and these settings folded: the reason must be in sight.
   if(!get(name+'-range').hidden)dialog.querySelector('[data-sampling]').open=true;
  }
  if(!form.checkValidity()){get('estimate').textContent='';return;}
  const problem=career&&!selected.length?'请选择存档对手':conditions.problem()||(kind==='position'&&!chosenPositions.size?'请在球场上选择至少一个位置':'');
  if(problem){get('estimate').textContent=problem;return;}
  get('estimate').textContent='正在计算场次数';
  estimateTimer=setTimeout(async()=>{
   try{
    const result=await api('/api/tactical-screen/estimate',payload());
    if(current!==requestNumber||!dialog.open)return;
    drawRoles(result.place_roles||[]);
    const line=(text,more='')=>`<span class="lab-estimate-line${more}">${text}</span>`;
    // A difference this experiment cannot find: said beside it, and below, because the settings can be closed.
    get('target-problem').hidden=!result.problem;get('target-problem').textContent=result.problem||'';
    get('estimate').innerHTML=(result.problem?line(result.problem,' over'):result.mode?automaticEstimate(result):line(`${result.candidates} 个候选 · 探索 ${result.exploration} 场 · 复测最多 ${result.validation} 场`))
     +(squadNote=>squadNote?line(squadNote):'')(conditions.squadNote(experimentTeams(),get('both').checked))
     +result.left_out.map(row=>line(leftOutPosition(row))).join('');
    submit.disabled=!!result.problem;
   }catch(error){
    if(current===requestNumber&&dialog.open)get('estimate').textContent=error.message;
   }
  },160);
 }
 function redraw(){
  get('automatic').hidden=get('plan').value!=='automatic';
  get('manual').hidden=!get('automatic').hidden;
  const s=Number(get('side').value),team=snapshot.teams[s],p=phases()[0];
  const previous=get('slot').value||String(slot);
  const moving=kind==='position';
  get('slot').innerHTML=(moving?'':`<option value="all">全队 11 个位置</option>`)+team.phases[p].map((cell,i)=>moving&&i===0?'':
   `<option value="${i}">${esc(desktopPositionNames[cell.position])} · ${esc(displayName(team.players[team.lineup[i]]))}</option>`).join('');
  get('slot').value=moving&&['all','0'].includes(previous)?String(slot||1):previous;
  drawPitch(team.phases[p],team);
  get('slot-wrap').hidden=kind==='team';
  get('group-wrap').hidden=!['team','player'].includes(kind);
  const group=get('group').value;
  const groups=kind==='team'?catalog.team_instructions:catalog.player_instructions;
  get('group').innerHTML='<option value="all">全部指令</option>'+groups.filter(g=>phases().includes(kind==='team'?g.possession_phase:g.phase))
   .map(g=>`<option value="${g.id}">${esc(g.label)}</option>`).join('');
  if([...get('group').options].some(o=>o.value===group))get('group').value=group;
  get('mark-wrap').hidden=kind!=='player'||!phases().includes(1);
  get('player-wrap').hidden=get('mark-wrap').hidden||career||String(conditions.payload().opponents)!=='current';
  const opponent=snapshot.teams[1-s],player=get('player').value;
  // Each starter listed after the kept squad takes the place of the last kept substitute.
  const size=conditions.squadSize(snapshot.teams,1-s,get('both').checked);
  const bench=opponent.players.slice(0,size).map((_,i)=>i).filter(i=>!opponent.lineup.includes(i)).slice(0,size-opponent.lineup.length);
  const order=opponent.lineup.concat(bench);
  get('player').innerHTML='<option value="">无需指定</option>'+order.map((index,i)=>`<option value="${i}">${esc(displayName(opponent.players[index]))}</option>`).join('');
  if([...get('player').options].some(o=>o.value===player))get('player').value=player;
  markLabTab(dialog,kind);get('about').innerHTML=labTests(Number(get('side').value));
  estimate();
 }
 // One line per place: the role that will be tested there, and where the suggestion comes from.
 function drawRoles(rows){
  const html=rows.map(row=>`<label><span>${esc(desktopPositionNames[row.position])}</span> ${select(row.roles,row.role,`data-role-for="${row.position}"`)} <small class="muted">${row.role===row.guess?'建议：'+row.reason:'自选'}</small></label>`).join('');
  const list=get('role-list');
  if(list.dataset.shown===html)return; // keeps the keyboard on the menu just used
  const focused=list.contains(document.activeElement)?document.activeElement.dataset.roleFor:null;
  list.dataset.shown=html;list.innerHTML=html;
  list.querySelectorAll('[data-role-for]').forEach(menu=>{
   if(menu.dataset.roleFor===focused)menu.focus();
   menu.oninput=()=>{const row=rows.find(row=>row.position===menu.dataset.roleFor);if(menu.value===row.guess)chosenRoles.delete(row.position);else chosenRoles.set(row.position,menu.value);};
  });
 }
 function drawPitch(cells,team){
  get('positions').hidden=kind!=='position';
  if(kind!=='position')return;
  const one=get('roles').value==='one';
  get('roles-note').textContent=one?'先用一个角色找出合适的位置，再对表现好的位置测试全部角色。建议的角色只是起点，并未证明优于其他角色。当前位置仍测试全部角色。':'每个所选位置都会测试全部角色。';
  if(!one||!chosenPositions.size)drawRoles([]);
  const moved=Number(get('slot').value),holder=new Map(cells.map((cell,i)=>[cell.position,i]));
  for(const id of [...chosenPositions])if(holder.has(id)&&holder.get(id)!==moved)chosenPositions.delete(id);
  get('pitch').innerHTML=`<div class="pitch-lines"><div class="halfway"></div><div class="centre-circle"></div><div class="box top"></div><div class="box bottom"></div><div class="six-yard top"></div><div class="six-yard bottom"></div></div>`+catalog.positions.map(p=>{
   const i=holder.get(p.id),taken=i!==undefined&&i!==moved,name=taken?displayName(team.players[team.lineup[i]]):'',label=desktopPositionNames[p.id];
   return `<button type="button" class="lab-position" data-lab-position="${p.id}" style="left:${p.x}%;top:${p.y}%" aria-pressed="${chosenPositions.has(p.id)}" ${taken||p.id==='GK'?'disabled':''} title="${esc(taken?`${label}：由 ${name} 占用`:label)}"><b>${p.id}</b><small>${taken?`<span translate="no">${esc(name)}</span>`:i===moved?'当前位置':''}</small></button>`;
  }).join('');
  get('pitch').querySelectorAll('[data-lab-position]').forEach(button=>button.onclick=()=>{
   const id=button.dataset.labPosition,on=!chosenPositions.delete(id);
   if(on)chosenPositions.add(id);
   if(!chosenPositions.size)drawRoles([]);
   button.setAttribute('aria-pressed',String(on));estimate();
  });
 }
 const conditions=labConditions(get('conditions'),{career,side:()=>Number(get('side').value),onChange:()=>redraw(),onEdit:()=>{snapshot=clone(state);chosenRoles.clear();}});
 // The conditions block reports its own changes.
 form.oninput=event=>{if(get('conditions').contains(event.target))return;if(event.target===get('side'))conditions.redraw();if([get('side'),get('phase'),get('slot')].includes(event.target))chosenRoles.clear();if([get('side'),get('phase'),get('slot'),get('plan'),get('both'),get('roles')].includes(event.target))redraw();else estimate();};

 function limitPhases(){
  const both=get('phase').querySelector('[value=both]');both.disabled=kind==='position';
  if(both.disabled&&get('phase').value==='both')get('phase').value='0';
 }
 bindLabTabs(dialog,next=>{
  if(['attribute','best'].includes(next))return false;
  kind=next;limitPhases();redraw();return true;
 });
 const showCount=()=>{get('opponent-count').textContent=`已选 ${selected.length} 队`;get('opponent-names').textContent=selected.map(row=>row.name).join('、');};
 if(career){
  showCount();
  get('pick').onclick=async()=>{
   try{
    get('pick').disabled=true;
    let report;
    do{
     report=await api('/api/save/opponents',{id:saveId,club_uid:clubId});
     if(!dialog.open||saveInfo?.id!==saveId||saveClub!==clubId)return;
     if(report.status==='error')throw Error(report.stage);
     if(report.status==='reading'){
      get('estimate').textContent=report.stage||'正在读取存档对手';
      await new Promise(resolve=>setTimeout(resolve,1200));
     }
    }while(report.status==='reading');
    showSaveOpponents(report,{initial:new Set(selected.map(row=>row.key)),scope:'all',onAccept:keys=>{
     selected=report.opponents.filter(row=>row.available&&keys.has(row.key));showCount();estimate();
    }});
   }catch(error){get('estimate').textContent=error.message;}
   finally{get('pick').disabled=false;}
  };
 }
 form.onsubmit=async event=>{
  event.preventDefault();
  if(submit.disabled||career&&(saveInfo?.id!==saveId||saveClub!==clubId))return;
  starting=true;submit.disabled=true;
  try{
   const response=await api('/api/run-tactical-screen',payload());
   dialog.close();await startedExperiment(response.id);
  }catch(error){get('estimate').textContent=error.message;submit.disabled=false;starting=false;}
 };
 const memory=labMemory('lab',dialog,'lab',{conditions,career:career&&saveId+'/'+clubId,opponents:{get:()=>selected,set:rows=>{selected=rows;showCount();}},
  extra:{save:()=>({kind,positions:[...chosenPositions],roles:[...chosenRoles]}),load:(saved,stale)=>{
   chosenPositions.clear();chosenRoles.clear();if(stale)return;
   saved.positions.forEach(id=>chosenPositions.add(id));saved.roles.forEach(([id,role])=>chosenRoles.set(id,role));}}});
 get('reset').onclick=()=>memory.reset(()=>openTacticalLab(kind));
 get('by-hand').onclick=event=>{
  if(!event.target.closest('button'))return;
  get('plan').value='manual';dialog.querySelector('[data-sampling]').open=true;
  get('plan').dispatchEvent(new Event('input',{bubbles:true}));get('discovery').focus();
 };
 dialog.onclose=()=>{clearTimeout(estimateTimer);dialog.remove();};
 dialog.showModal();
 // Twice: the first pass sets the fields that decide what the other menus offer.
 for(let pass=0;pass<2;pass++){memory.restore();limitPhases();redraw();}
 samplingLine(dialog);
}

const leftOutPosition=row=>`未测试 ${desktopPositionNames[row.position]}：${esc(row.player)} 的角色 ${esc(row.role)} 在新阵型中不可用`;
const labLeftOut=settings=>settings.left_out?.length?`<p class="notice">${settings.left_out.map(row=>`<span class="lab-estimate-line">${leftOutPosition(row)}</span>`).join('')}</p>`:'';
// One column per matchup, only when there is more than one to tell apart.
const splitMatchups=settings=>settings.matchups?.length>1?settings.matchups:[];
const matchupGroup=settings=>splitMatchups(settings).length?`<th colspan="${settings.matchups.length}">按对阵</th>`:'';
const matchupHeaders=settings=>splitMatchups(settings).map(row=>`<th>${labMatchupNames[row.id]}<small>CA ${row.tested_ca} 对 ${row.opponent_ca}</small></th>`).join('');
function matchupCells(row,settings){
 const number=value=>labSigned(value,2);
 return splitMatchups(settings).map(({id})=>{
  const value=row.matchups?.[id];
  const [low,high]=value?abRange(value.delta,value.error,value.df):[];
  return value?`<td class="lab-matchup">${number(value.delta)}<small>95% 区间 ${number(low)} ～ ${number(high)}</small><small>${{screen:'初筛',retest:'复测',exploration:'探索',validation:'复测'}[value.stage]}</small><small>${value.seeds?value.seeds+' 个种子':value.matches.toLocaleString('en-US')+' 场'}</small></td>`:'<td class="lab-matchup">—</td>';
 }).join('');
}
// The position lab's options differ in both position and role.
// Instruction rows name their group and options in the source language; English goes by the catalogue's ids.
const rowText=(row,option)=>FM27I18n.instruction(row.slot===null?'team':'player',row.group,option);
const optionTitle=(row,kind)=>kind==='position'?`${desktopPositionNames[row.position]} · ${row.option}`:(row.slot===null||kind==='player'?rowText(row)+' · ':'')+rowText(row,row.option);
const baselineTitle=row=>(row.baseline_position?desktopPositionNames[row.baseline_position]+' · ':'')+rowText(row,row.baseline_option);

// Limits and weights are a way to look at the results table, the same for every lab experiment. The
// experiment knows nothing of them: its matches, its retests and its verdicts stay as they are.
const LAB_LIMITS='fm27-lab-limits';
// Figure, label, factor and decimals of the number shown, highest limit and step of the arrows.
const labFigures=[['conceded','场均失球',1,2,10,.1],['draws','平局（%）',100,1,100,1],['yellow','每场黄牌',1,2,20,.1],['red','38 场红牌',38,1,100,.5]];
// Change from the unchanged tactic, label, and whether more of it is better.
const labWeights=[['points','积分',1],['xg','净 xG',1],['yellow','黄牌',-1],['conceded','失球',-1],['draws','平局',-1]];
const labPresets={balanced:{points:1,xg:.35,yellow:.25,conceded:.25,draws:.2},defensive:{points:1,xg:.25,yellow:.2,conceded:.6,draws:0}};
// Estimated points already contain the xG, so there the presets leave it out.
const labPreset=(name,settings)=>({...labPresets[name],...(settings&&labEstimated(settings)?{xg:0}:{})});
const labWeightsFor=settings=>Object.hasOwn(labPresets,labView.preset)?labPreset(labView.preset,settings):labView.weights;
const labView=(()=>{
 let saved={};
 try{saved=JSON.parse(localStorage.getItem(LAB_LIMITS))||{};}catch{}
 const numbers=(names,values,highest)=>Object.fromEntries(names.filter(name=>typeof values?.[name]==='number'&&values[name]>=0&&values[name]<=highest(name)).map(name=>[name,values[name]]));
 return {limits:numbers(labFigures.map(row=>row[0]),saved.limits,name=>labFigures.find(row=>row[0]===name)[4]),
  preset:Object.hasOwn(labPresets,saved.preset)||saved.preset==='custom'?saved.preset:'none',
  weights:numbers(labWeights.map(row=>row[0]),labPresets[saved.preset]||saved.weights||{points:1,xg:0},()=>100),columns:saved.columns===true};
})();
let labPanel=null,labPanelPoints; // the panel on the page, kept while the page around it is redrawn, and whether it is for estimated points
function labWeighted(){return labView.preset!=='none'&&Object.values(labView.weights).some(weight=>weight>0);}
const labLimited=()=>Object.keys(labView.limits).length>0;
const labSortKey=key=>key==='score'||key.startsWith('shown.');
function labLimitsPanel(settings){
 const weights=labWeightsFor(settings),off=labView.preset==='none'?' hidden':'',field=(kind,name,label,value,highest,step,more='')=>`<label${more}>${label}<input type="number" min="0" max="${highest}" step="${step}" value="${value??''}" data-${kind}="${name}"></label>`;
 return `<details class="lab-limits" data-fold-key="lab-limits"><summary>上限与权重 <span class="tag" data-lab-limits-on${labLimited()||labWeighted()?'':' hidden'}>已启用</span></summary>
 <p class="tiny muted">只改变下表的显示和顺序。比赛、复测和结论都不受影响。留空表示没有上限。</p>
 <div class="lab-limits-grid">${labFigures.map(([name,label,,,highest,step])=>field('limit',name,`<span>${label}</span><small>上限</small>`,labView.limits[name],highest,step)).join('')}</div>
 <div class="lab-limits-grid"><label><span>评分</span><small>权重方案</small><select data-weight-preset>${Object.entries({none:'不评分',balanced:'均衡',defensive:'重视防守',custom:'自定义'}).map(([id,label])=>`<option value="${id}"${id===labView.preset?' selected':''}>${label}</option>`).join('')}</select></label>
 ${labWeights.map(([name,label])=>field('weight',name,`<span>${label}</span><small>权重</small>`,weights[name]??0,100,.05,' data-weight-field'+off)).join('')}</div>
 <p class="tiny muted" data-weight-field${off}><span>分数是与原战术相比的每场变化乘以权重：积分和净 xG 加分，黄牌、失球和平局减分。</span> <span>${settings&&labEstimated(settings)?'估计积分已经包含净 xG、平局和失球的影响。':'积分已经包含平局和失球的影响。'}</span></p>
 <label class="lab-limits-columns"><input type="checkbox" data-lab-columns${labView.columns?' checked':''}>显示失球、平局和红黄牌列</label></details>`;
}
// Takes over what was changed in the panel. A weight that is changed makes the choice of weights the user's own.
function labReadLimits(panel,changed){
 const number=input=>{const value=input.value===''?NaN:Number(input.value);return value>=Number(input.min)&&value<=Number(input.max)?value:null;};
 const preset=panel.querySelector('[data-weight-preset]'),weights=[...panel.querySelectorAll('[data-weight]')],before=labWeighted();
 if(changed===preset){
  const chosen=Object.hasOwn(labPresets,preset.value)&&labPreset(preset.value,selectedJob?.tactical_screen);
  if(chosen)for(const input of weights)input.value=chosen[input.dataset.weight];
  labView.preset=preset.value;
 }else if(changed.dataset.weight!==undefined)labView.preset=preset.value='custom';
 const read=(inputs,key)=>Object.fromEntries(inputs.map(input=>[input.dataset[key],number(input)]).filter(([,value])=>value!==null));
 labView.limits=read([...panel.querySelectorAll('[data-limit]')],'limit');
 labView.weights=read(weights,'weight');
 labView.columns=panel.querySelector('[data-lab-columns]').checked;
 panel.querySelectorAll('[data-weight-field]').forEach(element=>element.hidden=labView.preset==='none');
 panel.querySelector('[data-lab-limits-on]').hidden=!labLimited()&&!labWeighted();
 if(labWeighted()&&!before)tacticalSort={key:'score',direction:-1};
 if(tacticalSort&&(tacticalSort.key==='score'&&!labWeighted()||tacticalSort.key.startsWith('shown.')&&!labView.columns))tacticalSort=null;
 try{localStorage.setItem(LAB_LIMITS,JSON.stringify(labView));}catch{}
}
// Over a limit only when the whole 95% range of the average is above it.
function labLimitState(figure,limit,factor){
 const above=value=>value*factor>limit+1e-9;
 if(!above(figure.value))return 'within';
 return figure.error&&above(abRange(figure.value,figure.error,figure.df)[0])?'over':'above';
}
// Rows in the chosen order with their score and limits, those over a limit last. basis(row) names the one stage
// they rest on: the retest, or without one the matches before it.
function labRows(rows,job,basis){
 const weights=labWeightsFor(job.tactical_screen);
 rows=rows.map(row=>{
  const {retested,stage,figures,changes}=basis(row),change=name=>changes[name]??figures?.[name]?.delta;
  const cards=name=>['yellow','red'].includes(name)&&(job.event_details===false||figures?.conceded);
  const missing=name=>cards(name)?'没有红黄牌数据':job.tactical_screen.automatic?'没有复测数据':'还没有比赛';
  const used=labWeights.filter(([name])=>weights[name]>0),lacking=used.find(([name])=>change(name)==null);
  const limits=labFigures.filter(([name])=>labView.limits[name]!==undefined).map(([name,label,factor,digits])=>{
   const figure=figures?.[name],limit=labView.limits[name];
   return figure?{state:labLimitState(figure,limit,factor),label,limit,value:(figure.value*factor).toFixed(digits)}:{state:'unknown',label,missing:missing(name)};
  });
  return {...row,retested,stage,figures,limits,missing,over:limits.some(limit=>limit.state==='over'),
   score:labWeighted()&&!lacking?used.reduce((sum,[name,,sign])=>sum+sign*weights[name]*change(name),0):null,lacking:lacking&&missing(lacking[0]),
   shown:Object.fromEntries(labFigures.map(([name])=>[name,figures?.[name]?.value]))};
 });
 rows=sortTacticalRows(rows);
 return [...rows.filter(row=>!row.over),...rows.filter(row=>row.over)];
}
const labRowClass=row=>row.over?' class="lab-over"':'';
const labLimitLines=row=>row.limits.map(({state,label,value,limit,missing})=>`<small class="lab-limit ${state}">${
 {over:`${label}：${value}，超出上限 ${limit}`,above:`${label}：${value}，高于上限 ${limit}，但不确定`,within:`${label}：${value}，在上限 ${limit} 以内`,unknown:`${label}：${missing}`}[state]}</small>`).join('');
// A figure with its sign; one that rounds to 0 has none.
const labSigned=(value,digits)=>{const text=value.toFixed(digits),shown=Number(text);return shown>0?'+'+text:shown?text:text.replace('-','');};
const labScoreHeader=(attributes='')=>labWeighted()?tacticalHeader('score','分数',`class="lab-score" ${attributes}`):'';
const labScoreCell=row=>labWeighted()?`<td class="lab-score">${row.score==null?`—<small>${row.lacking}</small>`:`${labSigned(row.score,2)}<small>${row.stage}</small>`}</td>`:'';
const labFigureHeaders=(attributes='')=>labView.columns?labFigures.map(([name,label])=>tacticalHeader('shown.'+name,label,attributes)).join(''):'';
const labFigureCells=row=>labView.columns?labFigures.map(([name,,factor,digits])=>{
 const figure=row.figures?.[name];
 if(!figure)return `<td class="lab-figures">—<small>${row.missing(name)}</small></td>`;
 const shown=value=>(value*factor).toFixed(digits),[low,high]=abRange(figure.value,figure.error,figure.df);
 return `<td class="lab-figures">${shown(figure.value)}${figure.error?`<small>95% 区间 ${shown(Math.max(0,low))} ～ ${shown(name==='draws'?Math.min(1,high):high)}</small>`:''}<small>与原战术相比 ${labSigned(figure.delta*factor,digits)}</small><small>${row.stage}</small><small>${figure.n.toLocaleString('en-US')} 场</small></td>`;
}).join(''):'';
const labNotice=job=>job.event_details===false&&(labView.columns||['yellow','red'].some(name=>labView.limits[name]!==undefined)||labWeighted()&&labView.weights.yellow>0)
 ?'<p class="notice">此实验没有记录红黄牌。需要红黄牌数据时，请在开始实验前勾选“记录红黄牌”。</p>':'';
const labOrderNote=()=>labLimited()||labWeighted()?'<p class="tiny muted">顺序按你自己的上限和权重排列。这不说明差异已得到证实。</p>':'';

// Kept outside the table so the order survives refreshes during a run.
// Weights that are on sort by their score until another heading is chosen.
let tacticalSort=labWeighted()?{key:'score',direction:-1}:null;
// Experiments made since labs are judged by estimated points say so; older ones are judged by the xG difference.
const labEstimated=settings=>settings.measure==='points';
// What a lab is judged by comes first, with its chance from luck.
const tacticalColumns=settings=>[...(labEstimated(settings)?[['estimated_delta','估计积分变化'],['estimated_p','偶然概率'],['xg_delta','净 xG 变化']]:[['xg_delta','净 xG 变化'],['xg_p','偶然概率']]),['points','场均实得积分'],['win_rate','胜率'],['win_delta','胜率变化']];
const luckHelp='若该选项毫无作用，偶然出现这么大变化的概率。小字：按同时测试多个选项校正。';
function nextTacticalSort(key){
 // Numbers start with the highest value; names with A and luck with the least likely. A third click restores the default order.
 const first=key==='option'||key==='verdict'||/\.(estimated_p|xg_p|p|adjusted)$/.test(key)?1:-1;
 if(tacticalSort?.key!==key)return {key,direction:first};
 return tacticalSort.direction===first?{key,direction:-first}:null;
}
function sortTacticalRows(rows){
 if(!tacticalSort)return rows;
 const {key,direction}=tacticalSort,[sample,field]=key.split('.');
 const name=row=>FM27I18n.translate(row.baseline_position?desktopPositionNames[row.position]:rowText(row))+' '+FM27I18n.translate(rowText(row,row.option));
 const value=row=>key==='option'?name(row):field?row[sample]?.[field]:row[sample];
 // A retest and what came before it are different matches, so their order together would be partly luck.
 const apart=labSortKey(key);
 return rows.map(row=>({row,value:value(row)})).sort((a,b)=>{
  if(apart&&a.row.retested!==b.row.retested)return b.row.retested-a.row.retested;
  // Options without a result stay last in both directions.
  if(a.value==null||b.value==null)return (a.value==null)-(b.value==null);
  return direction*(key==='option'?a.value.localeCompare(b.value,FM27I18n.language):a.value-b.value);
 }).map(entry=>entry.row);
}
function tacticalHeader(key,label,attributes=''){return sortHeader(key,label,attributes,tacticalSort,'tactical-sort');}
function sortHeader(key,label,attributes,sort,name){
 const direction=sort?.key===key?sort.direction:0;
 return `<th ${attributes} aria-sort="${direction?direction>0?'ascending':'descending':'none'}"><button type="button" class="sort-header" data-${name}="${key}">${label}<span aria-hidden="true">${direction?direction>0?'▲':'▼':'↕'}</span></button></th>`;
}

const automaticHelp={
 'screen.delta':'其他设置也在变化时，该选项的平均作用。',
 'screen.p':'若该选项毫无作用，偶然出现这种初筛结果的概率。未按选项数量校正。若存在真实的组合效应，其两个选项的数值会偏小。',
 'retest.delta':'全新比赛中，只改这一项与原战术相比的净 xG 变化。区间始终是 95% 区间，与所选可信度无关；结论见“结论”一列。',
 'retest.adjusted':'仍会把该选项判为真实信号的最小误报占比。越低，证据越强。'};
const checkLuckHelp='若该选项毫无作用，到最近一次检查为止，偶然出现这么强证据的概率。';
const estimatedHelp={...automaticHelp,'retest.delta':'全新比赛中，只改这一项与原战术相比的每场估计积分变化。区间始终是 95% 区间，与所选可信度无关。初筛偏向被估计高估的选项，新的比赛也不能消除这种偏差：在模拟中，毫无作用的选项复测后，约 94% 的区间包含 0。结论见“结论”一列。'};
const automaticColumns=settings=>{const change=labEstimated(settings)?'估计积分变化':'净 xG 变化';return [['verdict','结论'],['screen.delta',change],['screen.p','偶然概率（未校正）'],['retest.delta',change],['retest.adjusted','允许的误报占比']];};
// Matches done against the total. An unfinished automatic experiment's total is the best
// current guess, which moves as options stop.
function jobProgress(job){
 const count=value=>Number(value).toLocaleString('en-US');
 // The proof of a tactic search can end before the last match of the plan.
 if(job.open_total&&job.status!=='complete')return `${count(job.completed)} / 最多 ${count(job.total)}`;
 if(!job.tactical_screen?.automatic||job.earlier_version||job.status==='complete'||job.projected==null)return `${count(job.completed)} / ${count(job.total)}`;
 // Two figures are as much as the guess is worth.
 const step=10**Math.max(0,Math.floor(Math.log10(Math.max(1,job.projected)))-1);
 const projected=Math.min(job.total,Math.max(job.completed,Math.round(job.projected/step)*step));
 return `${count(job.completed)} / 约 ${count(projected)}`;
}
// What was found, in a sentence above the table. Nothing while the retests go on.
function labHeadline(settings,state){
 const found=settings.options.map((option,index)=>({option,...state.options[index]?.retest})).filter(row=>row.delta>0).sort((a,b)=>b.delta-a.delta);
 const real=found.filter(row=>row.state==='real'),best=real[0]||found[0];
 if(state.stage!=='done'&&!real.length)return '';
 const named=row=>`<b>${esc(optionTitle(row.option,settings.kind))}</b> <span>${labEstimated(settings)?'估计积分变化':'净 xG 变化'}</span> ${labSigned(row.delta,2)}`;
 if(real.length)return `<p class="best-verdict better"><span>已证实优于原战术：</span>${named(best)}${real.length>1?` <span>另有 ${real.length-1} 项</span>`:''}</p>`;
 return `<p class="best-verdict unclear"><span>没有选项被证实优于原战术。</span>${best?` <span>最接近的是</span> ${named(best)}`:''}</p>`;
}
function automaticReport(job){
 if(job.earlier_version)return `<section class="card match-statistics tactical-lab-results"><div class="card-head"><h3>${tacticalLabNames[job.tactical_screen.kind]}</h3></div><div class="card-body"><p class="notice">由早期版本生成，此版本无法显示。</p></div></section>`;
 const settings=job.tactical_screen,plan=settings.plan,state=job.tactical_report&&!Array.isArray(job.tactical_report)?job.tactical_report:{stage:'screen',options:[],pairs:[]};
 const number=value=>labSigned(value,2),count=value=>value.toLocaleString('en-US');
 const chance=value=>value<.001?'&lt;0.1%':(value*100).toFixed(1)+'%';
 // A plan without a screen shows nothing about screening.
 const pooled=plan.mode==='pooled',estimated=labEstimated(settings),help=estimated?estimatedHelp:automaticHelp,columns=automaticColumns(settings).filter(([key])=>pooled||!key.startsWith('screen.'));
 const range=value=>value?.range?`<small>95% 区间 ${number(value.range[0])} ～ ${number(value.range[1])}</small>`:'';
 const verdicts={real:['真实信号',0],running:['复测中',1],spare:['有希望，未复测',2],unproven:['未证实',3],waiting:['等待初筛',4],out:['初筛未入选',5]};
 const judge=entry=>entry.retest?entry.retest.state:entry.spare?'spare':entry.out?'out':'waiting';
 const cells=entry=>{
  const s=entry.screen,r=entry.retest,verdict=judge(entry),live=r?.live;
  const skipped={weak:'初筛结果不足以达到目标差异',limit:'超出复测上限'}[r?null:s?.skipped];
  // Before its first check an option has no figure yet, only matches played towards that check.
  const waiting=r?.state==='running'&&r.delta==null&&!live&&r.check_at!=null;
  return `<td class="lab-verdict ${verdict}">${verdicts[verdict][0]}${skipped?`<small>${skipped}</small>`:''}</td>${pooled?`<td>${s?number(s.delta):'—'}<small>${s?count(s.matches)+' 场':''}</small></td><td>${s?chance(s.p):'—'}</td>`:''}
  <td class="lab-figures${live?' lab-running':''}">${live?number(live.delta):r?.delta!=null?number(r.delta):waiting?`<small>等待第一次检查（${count(r.matches)} / ${count(r.check_at)} 场）</small>`:'—'}${live?'<small>进行中的估计，不是结论</small>':''}${range(live||r)}<small>${r?.matches&&!waiting?count(r.matches)+' 场':''}</small>${r?.spread_problem?'<small class="lab-spread-problem">波动异常：请检查这些比赛</small>':''}${r?.goals!=null?`<small>净胜球 ${number(r.goals)} · 实得积分 ${number(r.points)}</small>${estimated?`<small>净 xG ${number(r.xg)}</small>`:''}`:''}</td>
  <td class="lab-figures">${r?.delta!=null?`${chance(r.adjusted)}<small title="${checkLuckHelp}">检查时的偶然概率 ${chance(r.p)}</small>`:'—'}</td>`;
 };
 const title=option=>`<small>${option.phase?'无球':'有球'}${option.position&&settings.kind!=='position'?' · '+esc(desktopPositionNames[option.position]):''}
 ${option.player?` · <span translate="no">${esc(option.player)}</span>`:''}</small><b>${esc(optionTitle(option,settings.kind))}</b>
 ${option.baseline_option?`<small>原方案 · ${esc(baselineTitle(option))}</small>`:''}
 ${option.adjustments.length?`<small>恢复角色预设 · ${option.adjustments.map(esc).join('、')}</small>`:''}`;
 let rows=settings.options.map((option,index)=>{const entry=state.options[index]||{},r=entry.retest;return {...option,...entry,entry,...(r?{retest:{...r,delta:r.live?r.live.delta:r.delta,adjusted:r.delta!=null?r.adjusted:null}}:{}),verdict:verdicts[judge(entry)][1]};});
 if(!tacticalSort||labSortKey(tacticalSort.key))rows.sort((a,b)=>a.verdict-b.verdict||(a.retest?.adjusted??2)-(b.retest?.adjusted??2)||(a.screen?.p??2)-(b.screen?.p??2));
 rows=labRows(rows,job,row=>row.retest?{retested:true,stage:'复测',figures:row.retest.figures,changes:estimated?{points:row.retest.delta,xg:row.retest.xg}:{points:row.retest.points,xg:row.retest.delta}}:{retested:false,stage:'初筛',changes:{[estimated?'points':'xg']:row.screen?.delta}});
 const header=([key,label])=>tacticalHeader(key,label,help[key]?`title="${help[key]}"`:'');
 const tall=column=>header(column).replace('<th','<th rowspan="2"');
 const rounds=state.screen_rounds||[],round=rounds[rounds.length-1],progress={screen:round?`第 1 步，共 2 步 · 组合初筛 · 第 ${rounds.length} 轮（最多 ${state.rounds_limit} 轮）· 本轮 ${count(round.matches)} 场，${round.options} 个选项`:'第 1 步，共 2 步 · 组合初筛',retest:`${pooled?'第 2 步，共 2 步 · ':''}独立复测 · 第 ${state.look+1}/${state.retest_sizes?.looks??5} 次检查`,done:'分析完成'}[state.stage];
 // The most this run can still come to, with the condition that figure rests on: the spread
 // measured by the screen or by a check, or the assumed one until there is a measurement.
 const measured=pooled||[...state.options,...state.pairs].some(entry=>entry.retest?.spread!=null);
 const limit=job.status==='complete'||state.stage==='done'||job.total==null?'':state.stage==='retest'&&job.completed&&measured?`<span class="lab-estimate-line">最多 ${count(job.total)} 场（波动保持在当前值的 25% 以内时）</span>`:`<span class="lab-estimate-line">最多 ${count(job.total)} 场（波动为 ${settings.sd} 时）</span>`;
 const pairs=state.pairs.length?`<h4>两项组合效应</h4><p class="tiny muted">两项一起使用时的额外作用。</p><div class="table-scroll"><table class="lab-pairs"><thead><tr><th>组合</th>${columns.map(([key,label])=>`<th${help[key]?` title="${help[key]}"`:''}>${label}</th>`).join('')}</tr></thead>
 <tbody>${state.pairs.map(pair=>`<tr><td>${title(settings.options[pair.a])}<div>＋</div>${title(settings.options[pair.b])}</td>${cells(pair)}</tr>`).join('')}</tbody></table></div>`:
  pooled&&state.stage!=='screen'?`<p class="tiny muted">没有发现两项组合效应。</p>`:'';
 return `<section class="card match-statistics tactical-lab-results"><div class="card-head"><div><h3>${tacticalLabNames[settings.kind]}</h3>
 <div class="subtitle">${progress}</div></div></div>
 <div class="card-body">${labHeadline(settings,state)}<p>${estimated?`目标估计积分差 ${settings.target.toFixed(2)}`:`目标净 xG 差异 ${settings.target.toFixed(2)}`} · 可信度 ${Math.round((settings.confidence??.95)*100)}% · ${settings.direction==='improve'?'仅提升':'提升与下降'}${state.baseline_matches?` · 原战术 ${count(state.baseline_matches)} 场`:''}${limit}</p>
 ${labLimitsPanel(settings)}
 <div data-lab-table>${labNotice(job)}<div class="table-scroll"><table><thead>${pooled?`<tr>${tacticalHeader('option','位置与选项','rowspan="2"')}${labScoreHeader('rowspan="2"')}${tall(columns[0])}<th colspan="2">组合初筛</th><th colspan="2">独立复测</th>${matchupGroup(settings)}${labFigureHeaders('rowspan="2"')}</tr>
 <tr>${columns.slice(1).map(header).join('')}${matchupHeaders(settings)}</tr>`:
 // One group needs no group header; the columns span the matchup rows when there are any.
 matchupGroup(settings)?`<tr>${tacticalHeader('option','位置与选项','rowspan="2"')}${labScoreHeader('rowspan="2"')}${columns.map(tall).join('')}${matchupGroup(settings)}${labFigureHeaders('rowspan="2"')}</tr><tr>${matchupHeaders(settings)}</tr>`:
 `<tr>${tacticalHeader('option','位置与选项')}${labScoreHeader()}${columns.map(header).join('')}${labFigureHeaders()}</tr>`}</thead>
 <tbody>${rows.map(row=>`<tr${labRowClass(row)}><td>${title(row)}${labLimitLines(row)}</td>${labScoreCell(row)}${cells(row.entry)}${matchupCells(row.entry,settings)}${labFigureCells(row)}</tr>`).join('')}</tbody></table></div>${labOrderNote()}${pairs}</div>${labConditionsSummary(settings)}${labLeftOut(settings)}</div></section>`;
}

function tacticalReport(job){
 if(job.tactical_screen.automatic)return automaticReport(job);
 const format=(value,decimals=2)=>value==null?'—':value.toFixed(decimals);
 const percent=value=>value==null?'—':format(value*100,1)+'%';
 const estimated=labEstimated(job.tactical_screen),columns=tacticalColumns(job.tactical_screen);
 const delta=(value,scale=1)=>value==null?'—':(value>0?'+':'')+format(value*scale,scale===100?1:2);
 const first=estimated?'estimated_delta':'xg_delta',best=row=>row.validation[first]??row.exploration[first]??-Infinity;
 const rows=labRows((job.tactical_report||[]).slice().sort((a,b)=>
  a.phase-b.phase||(a.slot??-1)-(b.slot??-1)||a.group.localeCompare(b.group)||
  (b.validation.pairs>0)-(a.validation.pairs>0)||best(b)-best(a)||0),job,row=>{
  const retested=row.validation.pairs>0,sample=retested?row.validation:row.exploration;
  return {retested,stage:retested?'复测':'探索',figures:sample.figures,changes:{points:estimated?sample.estimated_delta:sample.points_delta,xg:sample.xg_delta}};
 });
 const chance=value=>value<.001?'&lt;0.1%':percent(value);
 const cells=(row,sample)=>{
  const total=job.tactical_screen[sample+'_seeds'].length;
  const metric=row[sample];
  const chanceOf=metric[estimated?'estimated_p':'xg_p'],corrected=metric[estimated?'estimated_q':'xg_q'];
  const uncertain=metric.win_error==null||Math.abs(metric.win_delta)<=metric.win_error;
  const played=`<small>${metric.pairs?metric.pairs+' 对 · '+metric.seeds+'/'+total+' 种子':''}</small>`;
  const luck=`<td title="${luckHelp}">${chanceOf==null?'—':chance(chanceOf)}<small>${corrected==null?'':'校正后 '+chance(corrected)}</small></td>`,xg=delta(metric.xg_delta);
  return `${estimated?`<td>${delta(metric.estimated_delta)}${played}</td>${luck}<td>${xg}</td>`:`<td>${xg}${played}</td>${luck}`}<td>${format(metric.points)}</td><td>${metric.pairs?percent(metric.win_rate):'—'}</td>
  <td>${delta(metric.win_delta,100)}${metric.win_delta==null?'':' pp'}<small>${metric.pairs?'原方案 '+percent(metric.baseline_win_rate):''}</small><small>${metric.pairs&&uncertain?'差异未明':''}</small></td>`;
 };
 return `<section class="card match-statistics tactical-lab-results"><div class="card-head"><h3>${tacticalLabNames[job.tactical_screen.kind]}</h3></div>
 <div class="card-body"><p>${job.completed} / ${job.total} 场</p>${labLimitsPanel(job.tactical_screen)}<div data-lab-table>${labNotice(job)}<div class="table-scroll"><table>
 <thead><tr>${tacticalHeader('option','位置与选项','rowspan="2"')}${labScoreHeader('rowspan="2"')}<th colspan="${columns.length}">探索</th><th colspan="${columns.length}">独立复测</th>${matchupGroup(job.tactical_screen)}${labFigureHeaders('rowspan="2"')}</tr>
 <tr>${['exploration','validation'].map(sample=>columns.map(([field,label])=>tacticalHeader(sample+'.'+field,label,/_p$/.test(field)?`title="${luckHelp}"`:'')).join('')).join('')}${matchupHeaders(job.tactical_screen)}</tr></thead>
 <tbody>${rows.map(row=>`<tr${labRowClass(row)}><td><small>${row.phase?'无球':'有球'}${row.position&&job.tactical_screen.kind!=='position'?' · '+esc(desktopPositionNames[row.position]):''}
 ${row.player?` · <span translate="no">${esc(row.player)}</span>`:''}</small><b>${esc(optionTitle(row,job.tactical_screen.kind))}</b>
 ${row.baseline_option?`<small>原方案 · ${esc(baselineTitle(row))}</small>`:''}
 ${row.adjustments.length?`<small>恢复角色预设 · ${row.adjustments.map(esc).join('、')}</small>`:''}${labLimitLines(row)}</td>
 ${labScoreCell(row)}${cells(row,'exploration')}${cells(row,'validation')}${matchupCells(row,job.tactical_screen)}${labFigureCells(row)}</tr>`).join('')}</tbody></table></div>${labOrderNote()}</div>${labConditionsSummary(job.tactical_screen)}${labLeftOut(job.tactical_screen)}</div></section>`;
}

document.addEventListener('click',event=>{
 const button=event.target.closest?.('[data-tactical-sort]');
 if(!button||!selectedJob?.tactical_screen)return;
 const key=button.dataset.tacticalSort;
 tacticalSort=nextTacticalSort(key);
 redrawLabTable();
 $(`[data-tactical-sort="${key}"]`).focus({preventScroll:true});
});

// Only the table is written again: the section stays folded or open, and the field in use keeps the keyboard.
function redrawLabTable(){
 const table=$('.tactical-lab-results [data-lab-table]'),left=table.querySelector('.table-scroll').scrollLeft,fresh=document.createElement('template');
 fresh.innerHTML=tacticalReport(selectedJob);
 table.replaceChildren(...fresh.content.querySelector('[data-lab-table]').childNodes);
 table.querySelector('.table-scroll').scrollLeft=left;
}
document.addEventListener('input',event=>{
 const panel=event.target.closest?.('.lab-limits');
 if(!panel||!selectedJob?.tactical_screen)return;
 labReadLimits(panel,event.target);
 redrawLabTable();
});

// A live update writes the page again. The panel in use outlives it, with half-typed numbers, its open state
// and the keyboard on its field; the table stays scrolled to the same place.
let labKept={};
const labScroll=()=>$('.tactical-lab-results .table-scroll');
const tacticalResultsPrevious=resultsView;
resultsView=function(){
 const active=document.activeElement;
 labKept={left:labKept.job===selectedJob?.id?labScroll()?.scrollLeft:0,field:labPanel?.contains(active)?active:null};
 const html=tacticalResultsPrevious();
 if(!selectedJob?.tactical_screen)return html;
 // Settings and progress come first, then the results table.
 const report=tacticalReport(selectedJob),marker='<!--after-batch-status-->';
 return html.includes(marker)?html.replace(marker,()=>report):report+html;
};
function openLab(kind){
 labPaneNow?.close();
 markLabTab(null,kind);
 if(saveMode==='save'&&(!saveLoaded||saveLoaded.save_id!==saveInfo?.id||saveLoaded.club_uid!==saveClub)){
  $('#lab-pane').innerHTML='<div class="empty"><h2>请先将所选球队载入战术板</h2></div>';return;
 }
 if(kind==='attribute')openAttributeScreen();else if(kind==='best')openBestTactic();else openTacticalLab(kind);
}
function labPage(){return `${labTabs(labKind)}<div id="lab-pane"></div>`;}
const tacticalBindPrevious=bind;
bind=function(){
 tacticalBindPrevious();
 const panel=$('.tactical-lab-results .lab-limits'),box=labScroll();
 // A preset weighs differently by points than by the xG difference, so a panel is only kept for experiments of its kind.
 const points=Boolean(panel)&&labEstimated(selectedJob.tactical_screen);
 if(panel&&labPanel&&labPanelPoints===points)panel.replaceWith(labPanel);else if(panel){labPanel=panel;labPanelPoints=points;}
 if(panel)labKept.field?.focus({preventScroll:true});
 if(box&&labKept.left)box.scrollLeft=labKept.left;
 labKept={job:selectedJob?.id};
 // The page was drawn anew: a lab that was open saves its choices and is drawn again with what is on the board now.
 labPaneNow?.close();
 if(view!=='lab')return;
 $$('.lab-tabs [data-lab-kind]').forEach(button=>button.onclick=()=>{
  const kind=button.dataset.labKind;
  if(kind!==labKind&&!labPaneNow?.change?.(kind))openLab(kind);
 });
 openLab(labKind);
};
