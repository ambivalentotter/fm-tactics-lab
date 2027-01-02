'use strict';
// The queue: one line above the bottom bar, there while it holds something, that unfolds to the experiments playing, waiting and paused.
// What plays is asked for here. The results page changes only when its own experiment does, or when the owner opens another.
let queueState={at_once:1,held:false,experiments:[]},queueTimer,queueDrawn='',queueDragged=null,queueChoice=localStorage.getItem('fm27-queue'),queueReads=0;
const queueRows=state=>queueState.experiments.filter(row=>row.state===state);
const queueName=row=>FM27I18n.label(row.name)||row.id;

// Each part is a text of its own, so that each is translated whole.
function queueSummary(){
 const count=state=>queueRows(state).length,parts=[];
 if(count('playing'))parts.push(`正在进行 ${count('playing')} 项`);
 if(count('waiting'))parts.push(queueState.held?`等待 ${count('waiting')} 项（队列已停止）`:`等待 ${count('waiting')} 项`);
 if(count('paused'))parts.push(`已暂停 ${count('paused')} 项`);
 return parts;
}
// A single experiment is in the bar already, so the list unfolds by itself only when there is more to see and room for it.
function queueOpen(){
 const rows=queueState.experiments;
 if(!rows.length||queueChoice==='folded')return false;
 return queueChoice==='open'||window.innerHeight>=800&&(rows.length>1||rows[0].state==='waiting');
}
function queueFigures(row){
 const resumes=row.stopping?'':resumeNote(row);if(resumes)return [jobProgress(row),resumes];
 if(row.state==='waiting')return [row.preparing?'正在准备对手':row.completed?jobProgress(row):`${row.open_total?'最多 ':''}${Number(row.total).toLocaleString('en-US')} 场`,[row.completed?'等待继续':'',row.alone?'单独运行':''].filter(Boolean).join(' · ')];
 if(row.state==='paused')return [jobProgress(row),'已暂停'];
 if(row.stopping)return [jobProgress(row),'正在停止…'];
 if(row.idle&&row.stage)return [jobProgress(row),row.stage];
 return [jobProgress(row),[runSpeed(row),queueRows('playing').length>1?`使用 ${row.workers_now} 个并行`:''].filter(Boolean).join(' · ')||row.stage||''];
}
function queueRow(row,index,rows){
 const button=(act,label,more='')=>`<button type="button" class="button small" data-queue-act="${act}" ${more}>${label}</button>`;
 const waiting=rows.filter(other=>other.state==='waiting').length;
 const buttons=row.state==='waiting'
  ?button('up','↑',`title="上移" aria-label="上移" ${row.place?'':'disabled'}`)+button('down','↓',`title="下移" aria-label="下移" ${row.place<waiting-1?'':'disabled'}`)+button('cancel','移除')
  :row.state==='paused'?button('resume','继续')+button('cancel','取消')
  :button('pause','暂停',row.pausable&&!row.stopping?'':'disabled')+button('cancel','取消');
 return `<li data-queue-id="${esc(row.id)}" data-state="${row.state}" ${row.state==='waiting'?'draggable="true"':''}><span class="queue-place">${row.state==='waiting'?row.place+1:row.state==='playing'?'▸':'Ⅱ'}</span><button type="button" class="queue-name" data-queue-act="open" translate="no" title="${esc(queueName(row))}">${esc(queueName(row))}</button><span class="queue-progress" data-queue-progress></span><span class="queue-detail" data-queue-detail></span><span class="queue-buttons">${buttons}</span></li>`;
}
// The workers of everything that plays, and early leaving of one comparison: the one shown, or else the first. Changes stay until they are applied.
let queueWorkersTyped=false,queueDropTicked=null;
const queueDropRow=()=>{const rows=queueState.experiments.filter(row=>row.drop);return rows.find(row=>row.id===selectedJob?.id)||rows[0];};
function drawDrop(put){
 const row=queueDropRow(),box=$('#queue-drop');
 if(!row){queueDropTicked=null;return $('#queue-drop-part').hidden=true;}
 if(queueDropTicked&&(queueDropTicked.id!==row.id||queueDropTicked.on===row.drop.on||row.drop.refusal))queueDropTicked=null;
 $('#queue-drop-part').hidden=false;
 box.checked=queueDropTicked?.on??row.drop.on;box.disabled=!!row.drop.refusal;
 box.title=row.drop.refusal||'';$('#queue-drop-part').title=row.drop.refusal?'':$('#queue-drop-part').dataset.tip;
 $('#queue-drop-note').hidden=row.drop.planned;
 put($('#queue-drop-name'),queueState.experiments.length>1?queueName(row):'');
 return false;
}
function drawWorkers(put){
 const workers=queueState.workers,field=$('#queue-workers');
 const none=drawDrop(put);
 $('#queue-workers-label').hidden=!workers?.resizable;$('#queue-workers-part').hidden=none&&!workers?.resizable;
 if(!workers?.resizable){queueWorkersTyped=false;$('#queue-workers-apply').disabled=!queueDropTicked;put($('#queue-workers-now'),'');return;}
 field.min=queueRows('playing').length;if(workerLimits)field.max=workerLimits.maximum;
 if(!queueWorkersTyped)field.value=workers.number;
 $('#queue-workers-apply').disabled=Number(field.value)===workers.number&&!queueDropTicked;
 put($('#queue-workers-now'),workers.changing?`现在 ${workers.now} 个`:'');
}
async function applyChanges(){
 const field=$('#queue-workers'),workers=Number(field.value),resize=queueState.workers?.resizable&&workers!==queueState.workers.number,drop=queueDropTicked;
 if(resize&&(!field.value||!field.checkValidity())){field.reportValidity();return;}
 if(!resize&&!drop)return;
 $('#queue-workers-apply').disabled=true;
 if(resize)try{await api('/api/queue/workers',{workers});queueWorkersTyped=false;warnOfWorkers(workers);}catch(error){toast(error.message);}
 if(drop)try{await api('/api/queue/drop',drop);}catch(error){toast(error.message);}
 queueDropTicked=null;
 await readQueue();
 if(drop&&selectedJob?.id===drop.id&&activeJob!==drop.id)await openJob(drop.id);
}
function drawQueue(){
 const rows=queueState.experiments,open=queueOpen(),list=$('#queue-list');
 const put=(element,text)=>{if(element&&element.dataset.text!==text){element.dataset.text=text;element.textContent=text;}};
 $('#queue').hidden=!rows.length;
 const summary=queueSummary().map(text=>`<span>${text}</span>`).join(' · ');
 if($('#queue-summary').dataset.text!==summary)$('#queue-summary').dataset.text=$('#queue-summary').innerHTML=summary;
 $('#queue-toggle').setAttribute('aria-expanded',String(open));
 list.hidden=!open;
 $('#queue-hold').hidden=!queueRows('waiting').length;put($('#queue-hold'),queueState.held?'开始队列':'停止队列');
 $('#queue-hold').classList.toggle('primary',queueState.held);
 if(document.activeElement!==$('#queue-at-once'))$('#queue-at-once').value=queueState.at_once;
 drawWorkers(put);
 // Rebuilt only when rows or buttons change; figures are written into the rows, so focus and scroll position stay.
 const html=rows.map(queueRow).join('');
 if(html!==queueDrawn&&!queueDragged){
  const focus=document.activeElement?.closest?.('#queue-list')&&[document.activeElement.closest('[data-queue-id]').dataset.queueId,document.activeElement.dataset.queueAct];
  queueDrawn=list.innerHTML=html;
  if(focus)list.querySelector(`[data-queue-id="${CSS.escape(focus[0])}"] [data-queue-act="${focus[1]}"]`)?.focus({preventScroll:true});
 }
 for(const row of rows){
  const line=list.querySelector(`[data-queue-id="${CSS.escape(row.id)}"]`);if(!line)continue;
  const [progress,detail]=queueFigures(row);
  put(line.querySelector('[data-queue-progress]'),progress);put(line.querySelector('[data-queue-detail]'),detail);
 }
}

// Every button that starts an experiment carries data-starts and says what it will do now.
// With data-starts="more" its own text says how many matches it adds, so that stays.
function labelStarts(root=document){
 const busy=queueRows('playing').length>0;
 for(const button of root.querySelectorAll('[data-starts]')){
  const prefix=button.querySelector('.queue-prefix');
  if(button.dataset.starts==='more'){
   if(!busy)prefix?.remove();
   else if(!prefix){const text=document.createElement('span');text.className='queue-prefix';text.innerHTML='<span>加入队列</span> · ';button.prepend(text);}
   continue;
  }
  if(busy&&!button.dataset.starts){button.dataset.starts=button.innerHTML;button.textContent='加入队列';}
  else if(!busy&&button.dataset.starts){button.innerHTML=button.dataset.starts;button.dataset.starts='';}
 }
}
const queueBindPrevious=bind;
bind=function(){queueBindPrevious();labelStarts();};
new MutationObserver(()=>labelStarts()).observe(document.body,{childList:true}); // dialogs

// The experiment the page keeps reading: the one shown if it plays or waits, otherwise the first one playing.
// With none shown yet, the one already being read is about to be.
function followedExperiment(){
 const listed=queueState.experiments.filter(row=>row.state!=='paused');
 return (listed.find(row=>row.id===(selectedJob?selectedJob.id:activeJob))||queueRows('playing')[0])?.id??null;
}
async function readQueue(){
 clearTimeout(queueTimer);const number=++queueReads;
 try{
  const next=await api('/api/queue');
  if(number!==queueReads)return;
  const before=queueState;queueState=next;
  const known=state=>state.experiments.map(row=>row.id+row.state).join(),changed=known(before)!==known(next);
  if(changed||next.experiments.some(row=>!history.some(job=>job.id===row.id)))await readHistory(before);
  if(number!==queueReads)return;
  for(const row of next.experiments){
   const job=history.find(job=>job.id===row.id);
   if(job)for(const key of ['status','completed','total','open_total','projected','stage'])if(key in row)job[key]=row[key];
  }
  for(const row of next.ended||[])experimentUnkept(row);
  labelStarts();drawQueue();if(typeof historyRefresh==='function')historyRefresh();
  // An experiment that has just ended is read once more by poll, which then lets go of it.
  const active=next.experiments.find(row=>row.id===activeJob&&row.state!=='paused'),wanted=followedExperiment();
  if(wanted&&wanted!==activeJob&&(!activeJob||active)){activeJob=wanted;void poll();}
  else showRunbar(polledJob);
 }catch(error){/* poll says that the connection is lost */}
 const moving=queueRows('playing').length||queueState.experiments.some(row=>row.preparing)||queueRows('waiting').length&&!queueState.held;
 if(number===queueReads&&(moving||activeJob))queueTimer=setTimeout(readQueue,1200);
}
async function readHistory(before){
 const rows=(await api('/api/jobs?brief=1')).reverse();
 history=rows;
 // The shown experiment tells of its own end.
 for(const old of before.experiments.filter(row=>row.state==='playing'&&row.id!==activeJob)){
  const job=rows.find(job=>job.id===old.id);
  if(job&&!queueState.experiments.some(row=>row.id===job.id)&&job.status!=='cancelled')toast(job.status==='complete'?`实验“${queueName(job)}”已完成`:`实验“${queueName(job)}”失败：${job.error||''}`);
 }
}
// Started with nothing else playing, an experiment is shown. Otherwise the owner stays where they are.
const startedAlone=startedExperiment;
startedExperiment=async function(id,show){
 await readQueue();
 const row=queueState.experiments.find(row=>row.id===id);
 if(!row||!queueRows('playing').some(other=>other.id!==id))return startedAlone(id,show);
 if(view==='lab')render(); // the lab closed itself at the start
 toast(row.state==='playing'?'已开始，与其他实验同时运行':queueState.held?'已加入队列。队列已停止，点击“开始队列”后继续':`已加入队列，第 ${row.place+1} 位`);
};

const showRunbarOne=showRunbar;
showRunbar=function(job){
 const playing=queueRows('playing'),own=queueState.experiments.find(row=>row.id===job?.id);
 if(playing.length<2){
  if(playing.length&&playing[0].id!==job?.id)job={...history.find(item=>item.id===playing[0].id),...playing[0]};
  else if(own?.state==='waiting'&&!own.preparing)job=undefined;
  return showRunbarOne(job);
 }
 // Several play: the bar sums them up; Pause and Cancel of each are in the list.
 const sum=key=>playing.reduce((total,row)=>total+(row[key]||0),0),total=playing.reduce((n,row)=>n+(row.projected??row.total),0),speed=sum('matches_per_minute');
 // "At most" holds for the sum only while no total in it is a guess.
 const open_total=playing.some(row=>row.open_total)&&!playing.some(row=>row.tactical_screen?.automatic);
 showRunbarOne(undefined);barJob=null;
 $('#pause').hidden=$('#cancel').hidden=true;$('.runbar').dataset.state='running';
 $('#run-label').textContent=`${playing.length} 项实验正在进行 ${sum('completed').toLocaleString('en-US')} / ${open_total?'最多 ':''}${total.toLocaleString('en-US')}`;
 $('#run-speed').textContent=runSpeed({open_total,matches_per_minute:speed,eta_seconds:speed?Math.max(0,total-sum('completed'))*60/speed:null});
 $('#run-detail').textContent=playing.map(queueName).join(' · ');
 $('#run-progress').style.width=(total?100*sum('completed')/total:0)+'%';
};

async function queueAct(id,act,button){
 const row=queueState.experiments.find(row=>row.id===id);if(!row)return;
 if(act==='open'){showExperiment();return openJob(id);}
 if(act==='resume')return resumeExperiment(id,button);
 button.disabled=true;
 try{
  if(act==='up'||act==='down')await api('/api/queue/move',{id,place:row.place+(act==='up'?-1:1)});
  else if(act==='pause'){if((await api('/api/pause',{id})).accepted)toast('正在暂停…');}
  else if(act==='cancel')await api('/api/cancel',{id});
 }catch(error){toast(error.message);button.disabled=false;}
 await readQueue();
 if(selectedJob?.id===id&&activeJob!==id&&!queueState.experiments.some(row=>row.id===id))await openJob(id);
}
{
 const section=document.createElement('section');section.id='queue';section.className='queue';section.hidden=true;section.setAttribute('aria-labelledby','queue-title');
 section.innerHTML=`<div class="queue-head"><button type="button" id="queue-toggle" aria-expanded="false" aria-controls="queue-list"><i aria-hidden="true"></i><strong id="queue-title">队列</strong><span id="queue-summary" role="status"></span></button><button type="button" id="queue-hold" class="button small" hidden>停止队列</button><span id="queue-workers-part" hidden><label id="queue-drop-part" data-tip="在四分之一和一半的比赛后检验，但不早于每套 100 场。已完成的比赛都算数，之后不能追加比赛。"><input id="queue-drop" type="checkbox"><span>提前淘汰落后的战术</span><span id="queue-drop-name" translate="no"></span><small id="queue-drop-note">明显落后的战术停止，余下的比赛不再进行。</small></label><label id="queue-workers-label" title="进行中的实验平分这些并行；减少时，多出的引擎先打完手上的比赛。">进行中的并行数<input id="queue-workers" type="number" step="1" aria-label="进行中的实验的并行数"></label><button type="button" id="queue-workers-apply" class="button small" disabled>应用</button><span id="queue-workers-now" role="status"></span></span><label title="同时进行的实验平分并行数，各自变慢，总速度大致不变。">同时运行<input id="queue-at-once" type="number" min="1" max="32" step="1" value="1"></label></div><ol id="queue-list" hidden></ol>`;
 $('.runbar').prepend(section);
 const list=$('#queue-list'),rowOf=event=>event.target.closest?.('[data-queue-id]');
 $('#queue-toggle').onclick=()=>{queueChoice=queueOpen()?'folded':'open';localStorage.setItem('fm27-queue',queueChoice);drawQueue();};
 $('#queue-hold').onclick=async()=>{try{await api(queueState.held?'/api/queue/start':'/api/queue/stop',{now:true});}catch(error){toast(error.message);}await readQueue();};
 $('#queue-at-once').onchange=async event=>{
  const input=event.target;if(!input.value||!input.checkValidity()){input.reportValidity();return;}
  try{await api('/api/queue/settings',{at_once:Number(input.value)});}catch(error){toast(error.message);}
  input.blur();await readQueue();
 };
 $('#queue-workers').oninput=()=>{queueWorkersTyped=true;drawQueue();};
 $('#queue-workers').onkeydown=event=>{if(event.key==='Enter'){event.preventDefault();void applyChanges();}};
 $('#queue-drop').onchange=event=>{const row=queueDropRow();queueDropTicked=row&&{id:row.id,on:event.target.checked};drawQueue();};
 $('#queue-workers-apply').onclick=()=>void applyChanges();
 list.onclick=event=>{const button=event.target.closest('[data-queue-act]');if(button)void queueAct(rowOf(event).dataset.queueId,button.dataset.queueAct,button);};
 list.ondragstart=event=>{queueDragged=rowOf(event)?.dataset.queueId||null;event.dataTransfer.effectAllowed='move';event.dataTransfer.setData('text/plain','');};
 list.ondragover=event=>{
  const row=rowOf(event);list.querySelectorAll('.queue-over').forEach(other=>other.classList.remove('queue-over'));
  if(queueDragged&&row?.dataset.state==='waiting'){event.preventDefault();row.classList.add('queue-over');}
 };
 list.ondrop=async event=>{
  const id=queueDragged,target=queueState.experiments.find(row=>row.id===rowOf(event)?.dataset.queueId);queueDragged=null;event.preventDefault();
  if(id&&target?.state==='waiting'&&target.id!==id)try{await api('/api/queue/move',{id,place:target.place});}catch(error){toast(error.message);}
  await readQueue();
 };
 list.ondragend=()=>{queueDragged=null;queueDrawn='';drawQueue();};
}
// The buttons of the bar and the results page change the queue too.
const apiBeforeQueue=api;
api=async function(url,data){
 const reply=await apiBeforeQueue(url,data);
 if(data&&['/api/cancel','/api/pause','/api/jobs/delete','/api/jobs/rename'].includes(url)){clearTimeout(queueTimer);queueTimer=setTimeout(readQueue,100);}
 return reply;
};
window.addEventListener('resize',drawQueue);
// The list is shown at once; an experiment is followed after boot, which reads the catalogue and the saved ones first.
const bootBeforeQueue=boot;
boot=async function(){
 api('/api/queue').then(state=>{if(!queueReads){queueState=state;labelStarts();drawQueue();}},()=>{});
 await bootBeforeQueue();await readQueue();
};
