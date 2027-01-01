'use strict';
// The tactic list: one list with a line across it, for the user's order. Two boxes on every row say what the
// tactic takes part as: tested, opponent, both or neither. Only the boxes decide what is played.
// It is kept in the data folder (/api/tactic-list). The ticked opponents are also the entries of the opponent mix on the board
// (state.away_tactic_pool), so everything that plays against the mix uses them.
// A row: {id, name, below, test, opponent, weight, tactic}; while its file is read, tactic is null.
const tacticBoxes=['test','opponent'];
let tacticRows=[],tacticPoolWritten=null,tacticListDialog=null;
const tacticListView={selected:new Set(),anchor:null,focus:null,search:'',status:'',renaming:null};

// Tactics -------------------------------------------------------------------
const tacticSignatures=new WeakMap();
function tacticSignature(tactic){
 if(!tacticSignatures.has(tactic)){
  const sorted=table=>Object.entries(table).sort(([a],[b])=>Number(a)-Number(b));
  tacticSignatures.set(tactic,JSON.stringify([tactic.mentality,sorted(tactic.instructions),tactic.native_extra_team_bits,
   tactic.phases.map(cells=>cells.map(cell=>[cell.position,cell.role,cell.duty,sorted(cell.instructions),cell.target_player??255,cell.target_position??0]))]));
 }
 return tacticSignatures.get(tactic);
}
// Players per line from the back, wing-backs with the defence: 4-2-3-1.
function tacticShape(cells){
 const line=position=>/^(D[LCR]|WB|SW)/.test(position)?0:/^DM/.test(position)?1:/^M/.test(position)?2:/^AM/.test(position)?3:/^ST/.test(position)?4:null;
 const counts=[0,0,0,0,0];
 for(const cell of cells)if(line(cell.position)!==null)counts[line(cell.position)]++;
 return counts.filter(Boolean).join('-');
}
const tacticOfTeam=team=>structuredClone({tactic_name:team.tactic_name||'',mentality:team.mentality,instructions:team.instructions,
 native_extra_team_bits:team.native_extra_team_bits,phases:team.phases,...(team.native_source_plan?{native_source_plan:team.native_source_plan}:{})});
const tacticName=text=>[...String(text)].filter(c=>c>=' ').join('').trim().slice(0,80)||FM27I18n.translate('未命名战术');

// The list ------------------------------------------------------------------
const tacticsTaking=box=>{const seen=new Set();return tacticRows.filter(row=>{
 // The same tactic under two names plays once.
 if(!row[box]||!row.tactic||seen.has(tacticSignature(row.tactic)))return false;
 seen.add(tacticSignature(row.tactic));return true;});};
const tacticsShown=()=>{const text=tacticListView.search.trim().toLocaleLowerCase();return tacticRows.filter(row=>!text||row.name.toLocaleLowerCase().includes(text));};
const tacticId=()=>crypto.randomUUID?.()??String(Math.random()).slice(2);
function tacticTwin(row){return row.tactic&&tacticRows.find(other=>other!==row&&other.tactic&&tacticSignature(other.tactic)===tacticSignature(row.tactic));}
// Puts rows before another row, or at the end of a side. Crossing the line ticks the box of the new side
// and unticks the other one; a row with both keeps both.
function placeTactics(rows,below,before=null){
 const moved=new Set(rows);
 while(before&&moved.has(before))before=tacticRows[tacticRows.indexOf(before)+1]??null;
 if(before&&before.below!==below)before=null;
 for(const row of rows){
  if(row.below!==below&&!(row.test&&row.opponent)){row.test=!below;row.opponent=below;}
  row.below=below;
 }
 const rest=tacticRows.filter(row=>!moved.has(row)),end=below?rest.length:rest.filter(row=>!row.below).length;
 rest.splice(before?rest.indexOf(before):end,0,...rows);
 tacticRows=rest;
}
const topOfTactics=below=>tacticRows.find(row=>row.below===below)??null;
const newTactic=(name,tactic,below=false)=>({id:tacticId(),name:tacticName(name),below,test:!below,opponent:below,weight:1,tactic});
function addTactic(name,tactic,below=false){
 const row=newTactic(name,tactic,below),twin=tacticTwin(row);
 if(twin&&twin.name===row.name){twin[below?'opponent':'test']=true;return {row:twin,added:false};}
 placeTactics([row],below,topOfTactics(below));
 return {row,added:true};
}

// Keeping -------------------------------------------------------------------
// One save at a time, always of the latest list. Nothing is saved before the stored list has been read.
let tacticListState='reading',tacticListSaving=null,tacticListUnsaved=false;
const usableTactics=rows=>(Array.isArray(rows)?rows:[]).filter(row=>row?.id&&row.tactic?.phases?.length===2);
function storeTactics(){
 if(tacticListState==='reading'||tacticListState==='failed')return tacticListSaving;
 tacticListUnsaved=true;
 tacticListSaving??=(async()=>{
  try{
   while(tacticListUnsaved){
    tacticListUnsaved=false;
    await api('/api/tactic-list',{rows:tacticRows.filter(row=>row.tactic).map(({file,...row})=>row)});
   }
   localStorage.removeItem('fm27-tactic-list-v2');
  }catch(error){toast(`战术列表没有保存：${error.message}`);}
  tacticListSaving=null;
 })();
 return tacticListSaving;
}
async function loadTactics(){
 try{
  const stored=await api('/api/tactic-list');
  // A list from before there was a file is still in the browser's storage.
  const rows=stored.rows??JSON.parse(localStorage.getItem('fm27-tactic-list-v2')||'[]');
  // What was added while the list was being read stays on top.
  tacticRows=[...tacticRows,...usableTactics(rows)];
  tacticListState='read';
  if(stored.damaged)toast('保存的战术列表已损坏，已另存为 tactic-list.damaged.json');
 }catch(error){tacticListState='failed';toast(`无法读取战术列表：${error.message}`);return;}
 readTacticPool();
}
const poolMark=entries=>JSON.stringify(entries.map(entry=>[entry.name,entry.weight||1,tacticSignature(entry.tactic)]));
// The ticked opponents become the opponent mix.
function writeTacticPool(){
 const pool=poolData(),entries=tacticsTaking('opponent').map(row=>({name:row.name,weight:row.weight||1,tactic:row.tactic}));
 pool.entries=structuredClone(entries);
 if(!entries.length)pool.enabled=false;
 tacticPoolWritten=poolMark(pool.entries);
 save();
}
// Opponents that arrived another way (a saved scenario, the library, the mix menu) are ticked or join the list
// below the line; those no longer in the mix lose the tick and stay. At the start the stored list's ticks count,
// and only opponents it does not know are added.
function readTacticPool(){
 if(!state||tacticListState==='reading')return;
 const entries=poolData().entries,mark=poolMark(entries),starting=tacticListState==='read';
 if(mark===tacticPoolWritten)return;
 const wanted=new Map(entries.map(entry=>[tacticSignature(entry.tactic),entry]));
 for(const row of tacticRows.filter(row=>row.tactic)){
  const entry=wanted.get(tacticSignature(row.tactic));
  if(!starting)row.opponent=Boolean(entry);
  if(entry){row.weight=entry.weight||1;wanted.delete(tacticSignature(row.tactic));}
 }
 placeTactics([...wanted.values()].map(entry=>({...newTactic(entry.name,structuredClone(entry.tactic),true),weight:entry.weight||1})),true);
 tacticPoolWritten=mark;
 if(starting){tacticListState='kept';writeTacticPool();}
 storeTactics();
}

function tacticListChanged(){
 storeTactics();writeTacticPool();drawTacticList();showTacticListButtons();
 tacticListDialog?.changed?.();
}

// Files ---------------------------------------------------------------------
// New tactics stand at the top of the list, in the order of the files, are tested and stay selected. Up to four
// files are read at once; each keeps its place and shows as soon as it is read.
async function importTactics(files){
 const rows=files.map(file=>({...newTactic(file.name.replace(/\.fmf$/i,''),null),file}));
 const failures=[],again=[];let done=0,next=0;
 placeTactics(rows,false,topOfTactics(false));
 tacticListView.search='';
 const tell=()=>{
  const parts=[done<rows.length?`正在读取 ${done} / ${rows.length}`:`已读取 ${rows.length-failures.length-again.length} 套战术`];
  if(again.length)parts.push(`已在列表中：${again.join('、')}`);
  tacticListView.status=parts.map(text=>`<span>${esc(text)}</span>`).join('')
   +failures.map(({name,problem})=>`<span><span translate="no">${esc(name)}</span>: <span>${esc(problem)}</span></span>`).join('');
 };
 const read=async row=>{
  const {file}=row;
  try{
   if(!/\.fmf$/i.test(file.name))throw Error('请选择战术 FMF 文件');
   if(file.size>4*1024*1024)throw Error('文件超过 4 MB');
   const bytes=new Uint8Array(await file.arrayBuffer());let binary='';
   for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));
   row.tactic=(await api('/api/tactics/read',{file_base64:btoa(binary),name:row.name})).entry.tactic;
   // The same tactic under the same name is kept once: the one already in the list, in its place, or the earlier file.
   const twin=tacticTwin(row);
   if(twin&&twin.name===row.name){
    const [kept,extra]=rows.indexOf(twin)>rows.indexOf(row)?[row,twin]:[twin,row];
    tacticRows=tacticRows.filter(other=>other!==extra);tacticListView.selected.add(kept.id);again.push(row.name);
   }
  }catch(error){tacticRows=tacticRows.filter(other=>other!==row);failures.push({name:file.name,problem:error.message});}
  delete row.file;done++;tell();
  tacticListChanged();
 };
 tell();
 tacticListView.selected=new Set(rows.map(row=>row.id));tacticListView.anchor=tacticListView.focus=rows[0]?.id??null;
 drawTacticList();
 tacticListDialog?.querySelector('[data-tactic-rows]').scrollTo(0,0);
 await Promise.all(Array.from({length:Math.min(4,rows.length)},async()=>{while(next<rows.length)await read(rows[next++]);}));
}

// Page ----------------------------------------------------------------------
const tacticMentality=value=>catalog.mentalities.find(item=>item.id===value)?.label??value;
const chosenTactics=()=>tacticRows.filter(row=>tacticListView.selected.has(row.id));
const tacticBoxNames={test:'测试',opponent:'对手'};
function tacticRowHtml(row){
 const {selected,focus,renaming}=tacticListView,twin=tacticTwin(row),name=esc(row.name);
 const title=renaming===row.id?`<input class="tactic-rename" data-tactic-rename maxlength="80" value="${name}" aria-label="战术名称">`
  :`<span class="tactic-title"><span translate="no" title="${name}">${name}</span>${twin?`<small class="tactic-twin" title="与“${esc(twin.name)}”战术相同">与“<span translate="no">${esc(twin.name)}</span>”相同</small>`:''}</span>`;
 const facts=row.tactic?`<span class="tactic-shape">${tacticShape(row.tactic.phases[0])}</span><span class="tactic-shape">${tacticShape(row.tactic.phases[1])}</span><span class="tactic-mentality">${esc(tacticMentality(row.tactic.mentality))}</span>`
  :'<span class="tactic-reading" role="status">正在读取…</span>';
 return `<div class="tactic-row${row.test||row.opponent?'':' resting'}" role="row" tabindex="${focus===row.id?0:-1}" data-tactic-row="${row.id}" aria-selected="${selected.has(row.id)}">
  <i class="tactic-grip" aria-hidden="true">⠿</i>${tacticBoxes.map(box=>`<label class="tactic-box"><input type="checkbox" data-tactic-box="${box}" tabindex="-1" ${row[box]?'checked':''} aria-label="${tacticBoxNames[box]}"></label>`).join('')}${title}${facts}
  <span class="tactic-tools"><button type="button" data-tactic-name tabindex="-1" title="改名" aria-label="改名">✎</button><button type="button" data-tactic-drop tabindex="-1" title="移除" aria-label="移除">✕</button></span></div>`;
}
function drawTacticList(){
 const dialog=tacticListDialog;if(!dialog)return;
 const view=tacticListView,chosen=chosenTactics(),shown=tacticsShown(),get=name=>dialog.querySelector(`[data-tactic-${name}]`);
 view.selected=new Set(chosen.map(row=>row.id));
 if(!shown.some(row=>row.id===view.focus))view.focus=shown[0]?.id??null;
 const focused=dialog.contains(document.activeElement)&&document.activeElement.closest('[data-tactic-row]');
 const list=get('rows'),scroll=list.scrollTop,side=below=>shown.filter(row=>row.below===below).map(row=>tacticRowHtml(row)).join('');
 const empty=!tacticRows.length?'列表是空的。导入 FMF 文件，或把文件拖到这里。':!shown.length?'没有符合搜索的战术':'';
 get('above').innerHTML=side(false)||(empty?`<p class="tactic-empty">${empty}</p>`:'');
 get('below').innerHTML=side(true)||(tacticRows.length&&!tacticRows.some(row=>row.below)?'<p class="tactic-empty">把战术拖到线下，作为对手</p>':'');
 list.scrollTop=scroll;
 for(const box of tacticBoxes){
  const all=dialog.querySelector(`[data-tactic-all="${box}"]`),ticked=shown.filter(row=>row[box]).length;
  all.checked=ticked>0&&ticked===shown.length;all.indeterminate=ticked>0&&ticked<shown.length;all.disabled=!shown.length;
  dialog.querySelector(`[data-tactic-count="${box}"]`).textContent=tacticRows.filter(row=>row[box]).length;
 }
 if(get('search').value!==view.search)get('search').value=view.search;
 get('chosen').hidden=!chosen.length;
 get('selected').textContent=`已选 ${chosen.length} 套`;
 dialog.querySelector('[data-tactic-do="up"]').disabled=!chosen.some(row=>row.below);
 dialog.querySelector('[data-tactic-do="down"]').disabled=!chosen.some(row=>!row.below);
 dialog.querySelector('[data-tactic-do="reference"]').hidden=!reference;
 get('status').innerHTML=view.status;
 const rename=get('rename');
 if(rename){rename.focus();rename.select();}
 else if(focused)dialog.querySelector(`[data-tactic-row="${view.focus}"]`)?.focus({preventScroll:true});
}
function focusTactic(row){
 tacticListView.focus=row.id;
 const element=tacticListDialog.querySelector(`[data-tactic-row="${row.id}"]`);
 element?.focus({preventScroll:true});element?.scrollIntoView({block:'nearest'});
}
// As in a file manager: click, Ctrl and Shift.
function selectTactic(row,{ctrlKey,metaKey,shiftKey}={}){
 const view=tacticListView,shown=tacticsShown(),anchor=shown.find(other=>other.id===view.anchor);
 if(shiftKey&&anchor){
  const [from,to]=[shown.indexOf(anchor),shown.indexOf(row)].sort((a,b)=>a-b);
  if(!ctrlKey&&!metaKey)view.selected.clear();
  shown.slice(from,to+1).forEach(other=>view.selected.add(other.id));
 }else if(ctrlKey||metaKey){view.selected.delete(row.id)||view.selected.add(row.id);view.anchor=row.id;}
 else{view.selected=new Set([row.id]);view.anchor=row.id;}
 view.focus=row.id;
}
// Dragging over rows selects from the anchor to the row reached; with Ctrl what was selected before stays.
function sweepTactics(row,kept=[]){
 const view=tacticListView,shown=tacticsShown(),at=Math.max(0,shown.findIndex(other=>other.id===view.anchor));
 const [from,to]=[at,shown.indexOf(row)].sort((a,b)=>a-b);
 view.selected=new Set([...kept,...shown.slice(from,to+1).map(other=>other.id)]);view.focus=row.id;
}
function moveChosen(below,before=null){
 placeTactics(chosenTactics(),below,before);
 tacticListChanged();
 const row=tacticRows.find(row=>row.id===tacticListView.focus);if(row)focusTactic(row);
}
// A box on a selected row counts for the whole selection.
function tickTactic(row,box,value=!row[box]){
 for(const other of tacticListView.selected.has(row.id)?chosenTactics():[row])other[box]=value;
 tacticListChanged();
}
function removeTactics(rows){
 const gone=new Set(rows),at=tacticsShown().indexOf(rows[0]);
 if(rows.length>1&&!confirm(`从列表中移除 ${rows.length} 套战术？FMF 文件不受影响。`))return;
 tacticRows=tacticRows.filter(row=>!gone.has(row));
 const next=tacticsShown()[at]??tacticsShown().at(-1);
 if(next)tacticListView.focus=next.id;
 tacticListView.status=`<span>已移除 ${rows.length} 套</span>`;
 tacticListChanged();
 if(next)focusTactic(next);
}
function tacticListKeys(event,row){
 const view=tacticListView,shown=tacticsShown(),step={ArrowDown:1,ArrowUp:-1}[event.key],key=event.key.toLowerCase();
 if(step&&event.altKey){
  // Alt moves the selected tactics one place; the line counts as a place.
  if(!view.selected.has(row.id))selectTactic(row);
  const rows=chosenTactics(),edge=step>0?rows.at(-1):rows[0],side=shown.filter(other=>other.below===edge.below),next=side.indexOf(edge)+step;
  if(next>=0&&next<side.length)placeTactics(rows,edge.below,step>0?side[next+1]??null:side[next]);
  else if(edge.below!==step>0)placeTactics(rows,step>0,step>0?tacticRows.find(other=>other.below):null);
  tacticListChanged();focusTactic(row);
 }else if(step){
  const next=shown[shown.indexOf(row)+step];
  if(next){
   if(event.ctrlKey)view.focus=next.id;else selectTactic(next,event);
   drawTacticList();focusTactic(next);
  }
 }else if(key===' '){selectTactic(row,{ctrlKey:true});drawTacticList();}
 else if(key==='a'&&event.ctrlKey){shown.forEach(other=>view.selected.add(other.id));drawTacticList();}
 else if(event.ctrlKey||event.altKey||event.metaKey)return;
 else if(key==='t')tickTactic(row,'test');
 else if(key==='o')tickTactic(row,'opponent');
 else if(key==='delete'){if(!view.selected.has(row.id))selectTactic(row);removeTactics(chosenTactics());}
 else if(key==='f2'){view.renaming=row.id;drawTacticList();}
 else return;
 event.preventDefault();
}
// The handle moves the selected tactics; dragging anywhere else on the rows selects them.
// Both use pointer events: the desktop window takes the browser's own drag and drop for files.
function tacticListDrag(dialog){
 let drag=null,frame=0,last={};
 const list=dialog.querySelector('[data-tactic-rows]'),line=dialog.querySelector('.tactic-line');
 const clear=()=>dialog.querySelectorAll('.drop-before,.drop-after,.drop-here').forEach(element=>element.classList.remove('drop-before','drop-after','drop-here'));
 const rowOf=element=>tacticRows.find(row=>row.id===element.dataset.tacticRow);
 function aim(){
  clear();
  const at=line.getBoundingClientRect(),near=6;
  // On the line the tactics go to the side they do not come from.
  if(drag.y>=at.top-near&&drag.y<=at.bottom+near){
   const below=!drag.row.below;
   line.classList.add('drop-here');drag.target={below,before:below?tacticRows.find(row=>row.below)??null:null};
   return;
  }
  const below=drag.y>at.bottom,box=list.getBoundingClientRect();
  const elements=[...list.querySelectorAll(`[data-tactic-${below?'below':'above'}] [data-tactic-row]`)];
  const inView=elements.filter(element=>{const r=element.getBoundingClientRect();return r.bottom>box.top&&r.top<box.bottom;});
  const before=inView.find(element=>{const r=element.getBoundingClientRect();return drag.y<(r.top+r.bottom)/2;});
  if(before){before.classList.add('drop-before');drag.target={below,before:rowOf(before)};return;}
  const last=inView.at(-1),next=last&&elements[elements.indexOf(last)+1];
  (last??line).classList.add(last?'drop-after':'drop-here');
  drag.target={below,before:next?rowOf(next):null};
 }
 // The row at the pointer, or the nearest one in view.
 function sweep(){
  const box=list.getBoundingClientRect(),top=box.top+dialog.querySelector('.tactic-columns').offsetHeight;
  const y=Math.min(Math.max(drag.y,top+1),box.bottom-1);let nearest=null,least=Infinity;
  for(const element of list.querySelectorAll('[data-tactic-row]')){
   const r=element.getBoundingClientRect(),away=Math.max(r.top-y,y-r.bottom,0);
   if(away<least){nearest=element;least=away;}
  }
  const row=nearest&&rowOf(nearest);
  if(!row||row===drag.reached)return;
  drag.reached=row;sweepTactics(row,drag.kept);drawTacticList();
 }
 const follow=()=>drag.grip?aim():sweep();
 // Near an edge of the list its rows roll by.
 function roll(){
  frame=0;if(!drag?.moved)return;
  const box=list.getBoundingClientRect(),edge=26,before=list.scrollTop;
  const top=box.top+dialog.querySelector('.tactic-columns').offsetHeight;
  list.scrollTop+=drag.y<top+edge?-8:drag.y>box.bottom-edge?8:0;
  if(list.scrollTop!==before)follow();
  frame=requestAnimationFrame(roll);
 }
 function end(drop){
  const ended=drag;drag=null;
  cancelAnimationFrame(frame);frame=0;clear();ended.ghost?.remove();dialog.classList.remove('dragging');
  if(ended.grip&&ended.moved&&drop&&ended.target)moveChosen(ended.target.below,ended.target.before);
  return ended;
 }
 dialog.addEventListener('pointerdown',event=>{
  const element=event.target.closest('[data-tactic-row]');
  if(event.button||!element||event.target.closest('button,[data-tactic-rename]'))return;
  const row=rowOf(element),grip=!!event.target.closest('.tactic-grip'),ctrl=event.ctrlKey||event.metaKey;
  const on=grip&&tacticListView.selected.has(row.id),kept=ctrl?[...tacticListView.selected]:[];
  drag={row,grip,kept,x:event.clientX,y:event.clientY,pointer:event.pointerId,moved:false};
  // A box is ticked by a click and leaves the selection alone; dragging from it selects.
  if(event.target.closest('label')){drag.box=true;return;}
  // On the handle a selected row keeps the selection until the button is released: it may be the start of a move.
  if(!on||event.shiftKey){selectTactic(row,event);drawTacticList();}
  const again=last.row===row&&event.timeStamp-last.time<400&&!ctrl&&!event.shiftKey&&event.target.closest('.tactic-title');
  last={row,time:event.timeStamp};
  Object.assign(drag,{again,release:on&&!event.shiftKey?{ctrlKey:ctrl}:null});
  focusTactic(row);event.preventDefault();
 });
 dialog.addEventListener('pointermove',event=>{
  if(!drag||event.pointerId!==drag.pointer)return;
  if(!drag.moved){
   if(Math.hypot(event.clientX-drag.x,event.clientY-drag.y)<5)return;
   drag.moved=true;
   try{dialog.setPointerCapture(event.pointerId);}catch(_){}
   if(drag.grip){
    drag.ghost=document.createElement('div');drag.ghost.className='tactic-ghost';drag.ghost.textContent=`移动 ${chosenTactics().length} 套战术`;
    dialog.append(drag.ghost);dialog.classList.add('dragging');
   }else if(drag.box)tacticListView.anchor=drag.row.id;
  }
  drag.y=event.clientY;
  if(drag.ghost){
   const box=dialog.getBoundingClientRect();
   drag.ghost.style.left=`${event.clientX-box.left+14}px`;drag.ghost.style.top=`${event.clientY-box.top+10}px`;
  }
  follow();
  frame||=requestAnimationFrame(roll);
 });
 dialog.addEventListener('pointerup',event=>{
  if(!drag||event.pointerId!==drag.pointer)return;
  const ended=end(true);
  if(ended.moved&&!ended.grip){last={};dialog.querySelector(`[data-tactic-row="${tacticListView.focus}"]`)?.focus({preventScroll:true});}
  // Each click redraws the rows, so the browser sends no double click of its own.
  if(!ended.moved&&ended.again){last={};tacticListView.renaming=ended.row.id;drawTacticList();}
  else if(!ended.moved&&ended.release){selectTactic(ended.row,ended.release);drawTacticList();focusTactic(ended.row);}
 });
 dialog.addEventListener('pointercancel',()=>{if(drag)end(false);});
 // Esc gives up the drag and leaves the list open.
 dialog.addEventListener('cancel',event=>{if(drag?.moved||tacticListView.renaming)event.preventDefault();if(drag?.moved)end(false);});
 dialog.addEventListener('keydown',event=>{if(event.key==='Escape'&&drag?.moved){event.preventDefault();end(false);}});
}

function openTacticList({changed}={}){
 if(tacticListDialog)return tacticListDialog;
 readTacticPool();
 const dialog=document.createElement('dialog');tacticListDialog=dialog;
 dialog.className='save-dialog tactic-list-dialog';dialog.setAttribute('aria-labelledby','tactic-list-title');
 dialog.innerHTML=`<div class="tactic-list-top"><h2 id="tactic-list-title">战术列表</h2>
  <input type="search" data-tactic-search placeholder="按名称搜索" aria-label="按名称搜索">
  <span class="tactic-chosen" data-tactic-chosen hidden><span class="tiny" data-tactic-selected role="status"></span><button type="button" class="button small" data-tactic-do="up" title="Alt + ↑">↑ 移到线上</button><button type="button" class="button small" data-tactic-do="down" title="Alt + ↓">↓ 移到线下</button><button type="button" class="button small" data-tactic-do="remove" title="Delete">移除</button></span>
  <span class="tactic-add"><button type="button" class="button small primary" data-tactic-do="import">导入 FMF</button><input type="file" accept=".fmf" multiple hidden data-tactic-files>
  <button type="button" class="button small" data-tactic-do="board">加入主队战术</button><button type="button" class="button small" data-tactic-do="reference">加入对照 A</button><button type="button" class="button small" data-tactic-do="close">关闭</button></span></div>
  <div class="tactic-rows" role="grid" aria-multiselectable="true" aria-labelledby="tactic-list-title" data-tactic-rows>
   <div class="tactic-columns"><span></span>${tacticBoxes.map(box=>`<label title="${box==='test'?'T':'O'}"><input type="checkbox" data-tactic-all="${box}"><span>${tacticBoxNames[box]}</span><b data-tactic-count="${box}"></b></label>`).join('')}<span>战术</span><span>有球</span><span>无球</span><span>比赛心态</span><span></span></div>
   <div data-tactic-above></div><div class="tactic-line"></div><div data-tactic-below></div></div>
  <p class="tactic-status tiny" data-tactic-status role="status"></p>`;
 const file=dialog.querySelector('[data-tactic-files]');
 const added=({row,added},yes,no)=>{
  tacticListView.selected=new Set([row.id]);tacticListView.focus=tacticListView.anchor=row.id;
  tacticListView.search='';tacticListView.status=`<span>${added?yes:no}</span>`;tacticListChanged();focusTactic(row);
 };
 const actions={
  import:()=>file.click(),
  board:()=>{const team=state.teams[0];added(addTactic(team.tactic_name||FM27I18n.label(team.name),tacticOfTeam(team)),'已加入主队战术','主队战术已在列表中');},
  reference:()=>{const team=reference.teams[0];added(addTactic(team.tactic_name||FM27I18n.translate('对照 A'),tacticOfTeam(team)),'已加入对照 A','对照 A 已在列表中');},
  up:()=>moveChosen(false),down:()=>moveChosen(true,tacticRows.find(row=>row.below&&!tacticListView.selected.has(row.id))),
  remove:()=>removeTactics(chosenTactics()),
  close:()=>dialog.close(),
 };
 const rowAt=element=>tacticRows.find(row=>row.id===element.closest('[data-tactic-row]')?.dataset.tacticRow);
 dialog.onclick=event=>{
  const button=event.target.closest('button'),row=button&&rowAt(button);
  if(button?.dataset.tacticDo)actions[button.dataset.tacticDo]();
  else if(row&&'tacticDrop' in button.dataset)removeTactics([row]);
  else if(row&&'tacticName' in button.dataset){tacticListView.renaming=row.id;drawTacticList();}
 };
 dialog.oninput=event=>{if(event.target.matches('[data-tactic-search]')){tacticListView.search=event.target.value;drawTacticList();}};
 dialog.onchange=event=>{
  const {tacticBox:box,tacticAll:all}=event.target.dataset;
  if(event.target===file){const files=[...file.files];file.value='';if(files.length)importTactics(files);}
  else if(box)tickTactic(rowAt(event.target),box,event.target.checked);
  else if(all){const rows=tacticsShown(),value=!rows.every(row=>row[all]);rows.forEach(row=>{row[all]=value;});tacticListChanged();}
 };
 const renamed=(event,keep)=>{
  const row=tacticRows.find(row=>row.id===tacticListView.renaming);if(!row)return;
  tacticListView.renaming=null;
  if(keep&&event.target.value.trim())row.name=tacticName(event.target.value);
  tacticListChanged();
 };
 dialog.addEventListener('focusout',event=>{if(event.target.matches?.('[data-tactic-rename]'))renamed(event,true);});
 dialog.addEventListener('keydown',event=>{
  if(event.target.matches('[data-tactic-rename]')){
   if(event.key!=='Enter'&&event.key!=='Escape')return;
   event.preventDefault();event.stopPropagation();
   const row=tacticRows.find(row=>row.id===tacticListView.renaming);renamed(event,event.key==='Enter');if(row)focusTactic(row);
   return;
  }
  const row=event.target.matches('[data-tactic-row],[data-tactic-box]')&&rowAt(event.target);
  if(row&&!(event.key===' '&&event.target.matches('input')))tacticListKeys(event,row);
 });
 dialog.ondragover=event=>{if(event.dataTransfer?.types.includes('Files')){event.preventDefault();dialog.classList.add('files-over');}};
 dialog.ondragleave=event=>{if(!dialog.contains(event.relatedTarget))dialog.classList.remove('files-over');};
 dialog.ondrop=event=>{event.preventDefault();dialog.classList.remove('files-over');if(event.dataTransfer?.files.length)importTactics([...event.dataTransfer.files]);};
 tacticListDrag(dialog);
 dialog.changed=changed;
 dialog.onclose=()=>{dialog.remove();tacticListDialog=null;tacticListView.status='';if(view==='tactics')render();};
 document.body.append(dialog);dialog.showModal();
 drawTacticList();
 return dialog;
}

// Ways in -------------------------------------------------------------------
const tacticListOpen=document.createElement('button');
tacticListOpen.type='button';tacticListOpen.className='button small';tacticListOpen.id='tactic-list-open';
tacticListOpen.onclick=()=>openTacticList();
$('.run-groups .run-group-body').prepend(tacticListOpen);
function showTacticListButtons(){
 tacticListOpen.textContent=`战术列表（${tacticsTaking('test').length} 套测试 · ${tacticsTaking('opponent').length} 个对手）`;
}
const tacticListBindPrevious=bind;
bind=function(){tacticListBindPrevious();if(state)readTacticPool();showTacticListButtons();$$('[data-open-tactic-list]').forEach(button=>button.onclick=()=>openTacticList());};
const tacticListToolbarPrevious=toolbar;
toolbar=function(){return tacticListToolbarPrevious().replace('<div class="toolbar-right">','<div class="toolbar-right"><button type="button" class="button small" data-open-tactic-list>战术列表</button>');};
showTacticListButtons();
loadTactics().then(()=>{drawTacticList();showTacticListButtons();});
