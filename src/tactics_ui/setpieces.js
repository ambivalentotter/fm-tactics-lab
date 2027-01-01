'use strict';
const SP=()=>catalog.setpieces,spTeam=()=>team().setpieces;
let spTab='routines',spType=5,spVariant=0,spRole=4;
const spCurrent=()=>spTeam().routines[spType][spVariant];
// A routine kept to compare with: the same test also plays it, on the same seeds. Kept while the page is open.
let spKeptRoutine=null;
const spKept=()=>spKeptRoutine&&spKeptRoutine.side===side&&spKeptRoutine.type===spType?spKeptRoutine:null;
function spKeptScenario(scenario,kept){
 const reference=clone(scenario);reference.teams[side].setpieces.routines[spType][spVariant]=clone(kept.routine);
 return reference;
}
function spKeptControl(){
 const kept=spKept();
 return `<button class="button small" id="sp-keep" title="之后的测试可以与它对照">记住本套用于对照</button>${kept?`<label class="tiny"><input type="checkbox" id="sp-compare" ${kept.compare?'checked':''}>同时测试：<span translate="no">${esc(kept.routine.name)}</span></label>`:''}`;
}
const spDefinition=()=>SP().types.find(t=>t.id===spType);
function spStrategyOptions(def,value){
 const options=SP()[def.strategy_kind];
 return options.some(o=>o.id===value)?options:[...options,{id:value,label:`存档原始策略（${value}）`}];
}
const spLabel=g=>SP().categories.find(c=>c.id===g).label;
const spOptions=g=>SP()[g<4?'defend':'attack'].filter(o=>SP().allowed[g].includes(o.id));
function spNavigation(){return `<div class="sp-navigation segmented">${[['routines','套路与球员任务'],['priorities','角色球员优先级'],['throws','界外球策略'],['takers','主罚人和队长']].map(([id,label])=>`<button data-sp-tab="${id}" class="${spTab===id?'active':''}">${label}</button>`).join('')}</div>`}
function spRoutines(){
 const r=spCurrent(),def=spDefinition(),list=spTeam().routines[spType],count=r.groups.reduce((n,g)=>n+g.length,0),needed=spType<5?10:9;
 return `<div class="card"><div class="card-head"><div><h2>${side===0?'主队':'客队'} · ${esc(team().name)} · ${esc(def.label)}</h2><div class="subtitle">当前套路：${esc(r.name)} · 导入只替换此球队、此情形下的本套定位球</div></div><span class="tag">${count} / ${needed} 项任务</span></div><div class="card-body"><div class="sp-selector">${field('比赛情形',select(SP().types,spType,'id="sp-type"'))}${field('当前套路',select(list.map((x,i)=>({id:i,label:x.name})),spVariant,'id="sp-variant"'))}<div class="sp-actions"><button class="button small" id="sp-copy" ${list.length===3?'disabled':''}>复制为新套路</button><button class="button small ghost" id="sp-delete" ${list.length===1?'disabled':''}>删除本套</button><button class="button small ghost" id="sp-reset">恢复此情形样本</button></div></div><div class="sp-selector">${field('套路名称',`<input id="sp-name" maxlength="64" value="${esc(FM27I18n.label(r.name))}">`)}${field('使用频率',select(SP().frequencies,r.frequency,'id="sp-frequency"'))}${def.strategy_kind?field(def.strategy_kind==='corner_target'?'发球目标':def.strategy_kind==='defensive_line'?'防守线策略':'进攻投入',select(spStrategyOptions(def,r.strategy),r.strategy,'id="sp-strategy"')):''}${def.swing?field('旋转方向',select(SP().swing,r.swing,'id="sp-swing"')):''}</div><p class="notice">每种情形最多三套，按原生权重2／5／8抽取；它们不是固定百分比。下方顺序决定角色分配的先后，球员再执行该组中的任务。${count!==needed?`<strong> 当前少分配${needed-count}项，补足后才能运行。</strong>`:''}</p></div></div>${r.priority.map((g,rank)=>`<div class="card"><div class="card-head"><div><h2>${rank+1}. ${esc(spLabel(g))}</h2><div class="subtitle">${r.groups[g].length} 名球员 · ${g<4?'防守':'进攻'}定位球角色</div></div><div><button class="button small" data-sp-priority="${rank}" data-delta="-1" ${rank?'':'disabled'}>↑</button><button class="button small" data-sp-priority="${rank}" data-delta="1" ${rank===r.priority.length-1?'disabled':''}>↓</button></div></div><div class="card-body">${r.groups[g].map((task,j)=>`<div class="sp-task"><span class="sp-task-number">${j+1}</span>${field('主要任务',select(spOptions(g),task,`data-sp-task="${j}" data-group="${g}"`))}${field('备用任务',select([{id:0,label:'无备用任务'},...SP()[g<4?'defend':'attack'].filter(o=>o.id)],r.backups[g][j],`data-sp-backup="${j}" data-group="${g}"`))}${field('改派至角色',select(r.priority.map(id=>({id,label:spLabel(id)})),g,`data-sp-transfer="${j}" data-group="${g}"`))}<div class="sp-actions"><button class="button small" data-sp-move="${j}" data-group="${g}" data-delta="-1" ${j?'':'disabled'}>↑</button><button class="button small" data-sp-move="${j}" data-group="${g}" data-delta="1" ${j===r.groups[g].length-1?'disabled':''}>↓</button><button class="button small ghost" data-sp-remove="${j}" data-group="${g}">移除</button></div></div>`).join('')||'<p class="muted">此组暂无任务</p>'}<div class="sp-add">${select([{id:'',label:'添加任务…'},...spOptions(g)],'',`data-sp-add="${g}" ${count>=needed?'disabled':''}`)}<span class="muted tiny">调整角色人数时先移除旧任务，再添加到目标组</span></div></div></div>`).join('')}`;
}
function spPriorityView(){
 const t=team(),list=spTeam().role_priorities[spRole];
 return `<div class="card"><div class="card-head"><div><h2>定位球角色球员优先级</h2><div class="subtitle">任务分给哪名球员，由该类候选顺序与原生可用性判断决定</div></div></div><div class="card-body">${field('角色类别',select(SP().categories,spRole,'id="sp-role"'))}<p class="notice">空名单使用原生能力评分。原生分配仍会排除不在场、已承担前序角色或正在主罚的球员。</p>${list.map((p,i)=>`<div class="captain-row"><span>${i+1}</span><strong>${esc(displayName(t.players[p]))}</strong><span class="muted tiny">${t.lineup.includes(p)?'首发':'替补'}</span><button class="button small" data-sp-player-move="${i}" data-delta="-1" ${i?'':'disabled'}>↑</button><button class="button small" data-sp-player-move="${i}" data-delta="1" ${i===list.length-1?'disabled':''}>↓</button><button class="button small ghost" data-sp-player-remove="${i}">移除</button></div>`).join('')||'<p class="muted">按原生能力评分自动分配</p>'}<div class="captain-add">${select([{id:'',label:'加入候选球员…'},...t.players.map((p,i)=>({id:i,label:displayName(p)})).filter(p=>!list.includes(p.id))],'','id="sp-player-add"')}<button class="button small ghost" id="sp-player-clear">恢复自动分配</button></div></div></div>`;
}
function spThrows(){return `<div class="card"><div class="card-head"><h2>界外球策略</h2></div><div class="card-body"><div class="sp-selector">${['后场','中场','前场'].map((label,i)=>field(label,select(i===2?[{id:0,label:'短距离界外球'},{id:1,label:'长距离界外球'}]:[{id:0,label:'保持球权'},{id:1,label:'沿边线推进'}],spTeam().throw_styles[i],`data-sp-throw="${i}"`))).join('')}</div><p class="notice">前场界外球的接应和进攻跑动在“进攻界外球”套路中编辑。这里改变原生策略，实际掷球仍受主罚人能力、场上空间和比赛状态影响。</p></div></div>`}
// All set pieces of a team in one file, as the game's set piece screen saves them.
const spSetUndo=[null,null];
const spSetUndoable=()=>{const kept=spSetUndo[side];return kept?.team===team().name&&JSON.stringify(spTeam().routines)!==kept.routines;};
function spSetActions(){return `<div class="sp-actions">${spSetUndoable()?'<button class="button small ghost" id="sp-set-undo">撤销导入</button>':''}<button class="button small" id="sp-set-export">导出全部定位球</button><button class="button primary small" id="sp-set-import">导入全部定位球</button><input id="sp-set-file" type="file" accept=".fmf" hidden></div>`;}
function spSetSummary(result,name){
 const label=type=>esc(SP().types.find(t=>t.id===type).label),names=list=>list.map(esc).join('<br>');
 const changed=result.types.filter(t=>!t.same),same=result.types.filter(t=>t.same);
 return `<h2>导入全部定位球 · ${esc(name)}</h2>${changed.length?`<div class="sp-set-table"><table><thead><tr><th>比赛情形</th><th>当前套路</th><th>换成文件中的</th></tr></thead><tbody>${changed.map(t=>`<tr><td>${label(t.type)}</td><td>${names(t.before)}</td><td>${names(t.after)}</td></tr>`).join('')}</tbody></table></div>`:'<p>文件中的套路与当前相同，无需更改。</p>'}
  ${changed.length&&same.length?`<p>与当前相同：${same.map(t=>label(t.type)).join('、')}</p>`:''}${result.missing.length?`<p class="sp-set-missing">文件中没有，保持不变：${result.missing.map(label).join('、')}</p>`:''}
  <p class="tiny muted">主罚人、队长、角色球员优先级和界外球策略保持不变。</p>
  <div class="dialog-actions"><button type="button" class="button" value="cancel">${changed.length?'取消':'关闭'}</button>${changed.length?'<button type="button" class="button primary" value="apply">全部替换</button>':''}</div>`;
}
async function importSetPieceSet(file){
 // The open dialog keeps the board from being edited until the answer is used or dropped.
 const target=side,t=team(),before=JSON.stringify(t.setpieces.routines),dialog=document.createElement('dialog');
 dialog.className='save-dialog sp-set-dialog';dialog.setAttribute('aria-label','导入全部定位球');
 const show=html=>{dialog.innerHTML=html;dialog.querySelectorAll('button').forEach(b=>b.onclick=()=>dialog.close(b.value));};
 const closed=new Promise(resolve=>dialog.onclose=()=>{dialog.remove();resolve(dialog.returnValue);});
 const close='<div class="dialog-actions"><button type="button" class="button" value="cancel">关闭</button></div>';
 show(`<h2>导入全部定位球 · ${esc(t.name)}</h2><p>正在读取文件…</p><div class="dialog-actions"><button type="button" class="button" value="cancel">取消</button></div>`);
 document.body.append(dialog);dialog.showModal();
 let result;
 try{
  if(file.size>4*1024*1024)throw Error('套路文件过大');
  const bytes=new Uint8Array(await file.arrayBuffer());let binary='';
  for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));
  result=await api('/api/setpieces/read',{side:target,scenario:state,file_base64:btoa(binary)});
  if(dialog.open)show(spSetSummary(result,t.name));
 }catch(error){if(dialog.open)show(`<h2>未导入</h2><p>${esc(error.message)}</p>${close}`);}
 if(await closed!=='apply')return;
 const now=state.teams[target];
 if(now.name!==t.name||JSON.stringify(now.setpieces.routines)!==before){toast('球队或定位球在此期间已变化，未导入。请重新导入。');return;}
 spSetUndo[target]={team:now.name,routines:before};
 Object.assign(now.setpieces.routines,result.routines);
 save();render();toast('已导入全部定位球，可用“撤销导入”恢复。');
}
function undoSetPieceSet(){
 if(!spSetUndoable())return;
 spTeam().routines=JSON.parse(spSetUndo[side].routines);spSetUndo[side]=null;
 save();render();toast('已恢复导入前的定位球套路');
}
async function exportSetPieceSet(button){
 try{button.disabled=true;button.textContent='写入并核验…';const name=team().tactic_name||window.FM27I18n.translate(team().name),result=await api('/api/setpieces/export',{side,scenario:state,name});downloadBinary(result);toast(result.report.notice);}
 catch(error){toast('定位球导出失败：'+error.message);}finally{button.disabled=false;button.textContent='导出全部定位球';}
}
const spOldView=setPiecesView;setPiecesView=function(){
 spVariant=Math.min(spVariant,spTeam().routines[spType].length-1);
 if(spTab==='takers')return spOldView().replace('<div class="card">',spNavigation()+'<div class="card">').replace(/<p class="notice">本场使用样本原版定位球套路。[\s\S]*?<\/p>/,'');
 const content=spTab==='routines'?spRoutines().replace('<div class="sp-actions">','<div class="sp-actions"><button class="button small" id="sp-export-fmf">导出本套 FMF</button><button class="button small" id="sp-export">保存 JSON</button><button class="button small" id="sp-import">导入本定位球 FMF / JSON</button><button class="button primary small" id="sp-test" data-starts>单独测试本套</button>'+spKeptControl()+'<label class="tiny">发球后窗口 <select id="sp-window"><option value="15">15 秒</option><option value="30" selected>30 秒</option><option value="60">60 秒</option></select></label><input id="sp-file" type="file" accept=".fmf,.json,application/json" hidden>'):spTab==='priorities'?spPriorityView():spThrows();
 return `${toolbar()}${spTab==='routines'?`<div class="sp-top">${spNavigation()}${spSetActions()}</div>`:spNavigation()}${content}`;
};
const spOldBind=bind;bind=function(){spOldBind();if(view!=='setpieces')return;
 const done=()=>{save();render()};
 $$('[data-sp-tab]').forEach(b=>b.onclick=()=>{spTab=b.dataset.spTab;render()});
 if($('#sp-type'))$('#sp-type').onchange=e=>{spType=+e.target.value;spVariant=0;render()};
 if($('#sp-variant'))$('#sp-variant').onchange=e=>{spVariant=+e.target.value;render()};
 if($('#sp-copy'))$('#sp-copy').onclick=()=>{const list=spTeam().routines[spType];if(list.length<3){const copy=clone(spCurrent());copy.name+=' 副本';list.push(copy);spVariant=list.length-1;done()}};
 if($('#sp-delete'))$('#sp-delete').onclick=()=>{const list=spTeam().routines[spType];if(list.length>1){list.splice(spVariant,1);spVariant=Math.min(spVariant,list.length-1);done()}};
 if($('#sp-reset'))$('#sp-reset').onclick=()=>{spTeam().routines[spType]=clone(defaults.teams[side].setpieces.routines[spType]);spVariant=0;done()};
 if($('#sp-export'))$('#sp-export').onclick=()=>download(`fm27-routine-${spType}.json`,{schema:'fm27-setpiece-routine-v1',type:spType,routine:spCurrent()});
 if($('#sp-test'))$('#sp-test').onclick=runSetpieceEpisode;
 if($('#sp-keep'))$('#sp-keep').onclick=()=>{spKeptRoutine={side,type:spType,routine:clone(spCurrent()),compare:true};render();toast('已记住。现在可以修改本套或选择另一套，再进行测试');};
 if($('#sp-compare'))$('#sp-compare').onchange=event=>{spKeptRoutine.compare=event.target.checked;};
 if($('#sp-export-fmf'))$('#sp-export-fmf').onclick=async()=>{const button=$('#sp-export-fmf');try{button.disabled=true;button.textContent='写入并核验…';const result=await api('/api/export-setpiece',{side,scenario:state,type:spType,variant:spVariant});downloadBinary(result);toast(result.report.notice);}catch(e){toast('定位球导出失败：'+e.message)}finally{button.disabled=false;button.textContent='导出本套 FMF';}};
 if($('#sp-set-import')){
  $('#sp-set-import').onclick=()=>$('#sp-set-file').click();
  $('#sp-set-file').onchange=e=>{const file=e.target.files[0];e.target.value='';if(file)return importSetPieceSet(file);};
  $('#sp-set-export').onclick=e=>exportSetPieceSet(e.currentTarget);
 }
 if($('#sp-set-undo'))$('#sp-set-undo').onclick=undoSetPieceSet;
 if($('#sp-import'))$('#sp-import').onclick=()=>$('#sp-file').click();
 if($('#sp-file'))$('#sp-file').onchange=async e=>{try{
  const file=e.target.files[0];if(!file)return;if(file.size>4*1024*1024)throw Error('套路文件过大');if(/\.fmf$/i.test(file.name)){const bytes=new Uint8Array(await file.arrayBuffer());let binary='';for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));const result=await api('/api/import-fmf',{side,scenario:state,setpiece_target:{type:spType,variant:spVariant},file_base64:btoa(binary)});state=result.scenario;done();toast(result.report.notice);return;}const data=JSON.parse(await file.text());
  if(data.schema!=='fm27-setpiece-routine-v1'||data.type!==spType)throw Error('请选择与当前比赛情形一致的本工具套路JSON');
  const candidate=clone(state);candidate.teams[side].setpieces.routines[spType][spVariant]=data.routine;
  state=(await api('/api/validate',candidate)).scenario;done();toast('套路已导入并通过校验');
 }catch(err){toast('导入失败：'+err.message)}finally{e.target.value=''}};
 for(const key of ['name','frequency','strategy','swing'])if($(`#sp-${key}`))$(`#sp-${key}`).onchange=e=>{spCurrent()[key]=key==='name'?e.target.value:+e.target.value;done()};
 $$('[data-sp-task]').forEach(e=>e.onchange=()=>{const g=+e.dataset.group,j=+e.dataset.spTask,r=spCurrent();r.groups[g][j]=+e.value;if(+e.value===15&&!r.backups[g][j])r.backups[g][j]=2;done()});
 $$('[data-sp-backup]').forEach(e=>e.onchange=()=>{spCurrent().backups[e.dataset.group][e.dataset.spBackup]=+e.value;done()});
 $$('[data-sp-transfer]').forEach(e=>e.onchange=()=>{
  const from=+e.dataset.group,to=+e.value,j=+e.dataset.spTransfer,r=spCurrent();if(from===to)return;
  const original=r.groups[from][j],fallback=[1,2,6,5,6,2,10,5][to],task=SP().allowed[to].includes(original)?original:fallback;
  const backup=task===original?r.backups[from][j]:task===15?2:0;
  r.groups[from].splice(j,1);r.backups[from].splice(j,1);r.groups[to].push(task);r.backups[to].push(backup);done();
 });
 $$('[data-sp-add]').forEach(e=>e.onchange=()=>{if(e.value==='')return;const g=+e.dataset.spAdd,r=spCurrent();r.groups[g].push(+e.value);r.backups[g].push(+e.value===15?2:0);done()});
 $$('[data-sp-remove]').forEach(e=>e.onclick=()=>{const g=+e.dataset.group,j=+e.dataset.spRemove,r=spCurrent();r.groups[g].splice(j,1);r.backups[g].splice(j,1);done()});
 $$('[data-sp-move]').forEach(e=>e.onclick=()=>{const g=+e.dataset.group,j=+e.dataset.spMove,k=j+(+e.dataset.delta),r=spCurrent();for(const list of [r.groups[g],r.backups[g]])[list[j],list[k]]=[list[k],list[j]];done()});
 $$('[data-sp-priority]').forEach(e=>e.onclick=()=>{const a=spCurrent().priority,i=+e.dataset.spPriority,j=i+(+e.dataset.delta);[a[i],a[j]]=[a[j],a[i]];done()});
 if($('#sp-role'))$('#sp-role').onchange=e=>{spRole=+e.target.value;render()};
 if($('#sp-player-add'))$('#sp-player-add').onchange=e=>{if(e.target.value!==''){spTeam().role_priorities[spRole].push(+e.target.value);done()}};
 if($('#sp-player-clear'))$('#sp-player-clear').onclick=()=>{spTeam().role_priorities[spRole]=[];done()};
 $$('[data-sp-player-remove]').forEach(e=>e.onclick=()=>{spTeam().role_priorities[spRole].splice(+e.dataset.spPlayerRemove,1);done()});
 $$('[data-sp-player-move]').forEach(e=>e.onclick=()=>{const a=spTeam().role_priorities[spRole],i=+e.dataset.spPlayerMove,j=i+(+e.dataset.delta);[a[i],a[j]]=[a[j],a[i]];done()});
 $$('[data-sp-throw]').forEach(e=>e.onchange=()=>{spTeam().throw_styles[e.dataset.spThrow]=+e.value;done()});
};
