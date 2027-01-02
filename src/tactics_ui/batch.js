'use strict';
const formatDuration=s=>s<60?`${Math.round(s)} 秒`:`${Math.floor(s/60)} 分 ${Math.round(s%60)} 秒`;
const jobState=j=>j.status==='complete'?'实验已完成':j.status==='error'?'实验未完成':j.status==='cancelled'?'实验已取消':j.status==='interrupted'?'实验已中断':j.status==='paused'&&!resumeNote(j)?'实验已暂停':stopping===j.id?'正在停止…':pausing===j.id?'正在暂停…':resumeNote(j)?'正在继续':j.preparing?'正在准备同联赛对手':j.stage==='在队列中等待'?'等待中':'正在比赛';
// What went wrong, or what a run without figures yet is doing; a lab's report says that itself.
const jobNotice=j=>(!j.error?'':unreadableLog(j.error)?`<div class="results-error" title="${esc(j.error)}">有一场比赛的日志无法读取。已完成的场次已保留。</div>`:`<div class="results-error">${esc(j.error)}</div>`)
 +(j.resume_refusal&&j.resume_refusal!==j.error&&!j.earlier_version&&j.completed<j.total?`<div class="notice">${esc(j.resume_refusal)}</div>`:'')+(resumeNote(j)?`<div class="notice" role="status">${resumeNote(j)}</div>`:['queued','running'].includes(j.status)&&j.completed&&j.stage&&!j.active?.length?`<div class="notice">${esc(j.stage)}</div>`:j.metrics?.B||j.tactical_report||j.status==='complete'||j.status==='error'&&j.error||!j.stage&&!['queued','running'].includes(j.status)?'':`<div class="notice">${esc(j.stage||'正在准备')}</div>`);
// Python's own words for a log line it could not read, as experiments of earlier versions stored them.
const unreadableLog=text=>/^(Expecting|Invalid|Unterminated|Extra data).*\(char \d+\)$/.test(text);
// What a run of one tactic, of several, or of changes to one was played for.
const runPurpose=j=>isTacticComparison(j)?`${j.tactical_screen.tactics.length} 套战术对相同的对手`:j.tactical_screen?'测试对一套战术的改动':j.attribute_screen?'测试球员属性的改动':'一套战术的比赛';
// What went wrong and was put right without anyone's help.
const repaired=j=>[j.start_retries&&`重试启动 ${j.start_retries} 次`,j.engine_restarts&&`重新启动引擎 ${j.engine_restarts} 次`,j.replayed_matches&&`重赛 ${j.replayed_matches} 场`,
 j.set_aside_matches&&`${j.set_aside_matches} 场换用其他种子`];
const batchResultsView=resultsView,batchBind=bind;
resultsView=function(){
 const html=batchResultsView(),j=selectedJob;if(!j?.batch_schema)return html;
 const resumable=(j.status==='paused'||['cancelled','error','interrupted'].includes(j.status)&&j.completed<j.total)&&!j.earlier_version&&!j.resume_refusal
  // The bar offers the same for the experiment paused last.
  &&!(j.status==='paused'&&barJob?.id===j.id);
 const busy=['queued','running'].includes(j.status),active=[...(j.active||[])].sort((a,b)=>a.seed-b.seed||a.variant.localeCompare(b.variant));
 // One row per match in play, in a box whose height depends only on the worker count, so the page does not move as matches change.
 const rows=active.map((a,index)=>`<tr><td>${index+1}</td><td>${[a.seed,esc(scenarioLabel(a.variant,j)),a.attempt>1?'重试':''].filter(Boolean).join(' · ')}</td>${matchTactics(j,a.variant,a.tactic_pool_entry).map(cell=>`<td>${cell}</td>`).join('')}</tr>`).join('');
 const playing=active.length?`<details class="batch-active" data-fold-key="batch-active"><summary>进行中的比赛（${active.length}）</summary><div class="batch-active-rows" style="height:${27*(Math.min(Math.max(j.workers||1,active.length),8)+1)}px"><table><thead><tr><th class="batch-row">#</th><th>种子 / 方案</th><th>主队战术</th><th>客队战术</th></tr></thead><tbody>${rows}</tbody></table></div></details>`:'';
 const about=`${j.experiment_type==='season'?'每场比赛的阵容由之前的比赛决定，各赛季同时逐轮进行':isComparison(j)?'两套战术使用同一组种子':runPurpose(j)}${['reused_native_worker','reused_execution_worker','reused_pool_execution_worker'].includes(j.runtime_mode)?'':j.experiment_type==='setpiece_episode'?'；定位球片段使用独立宿主':'；该记录使用逐场宿主'}。`;
 const duties=unknownDuty(j.duty_unknown||[])+(j.duty_missing?'<p class="notice">此实验改变的角色在比赛中没有职责值，结果不适用于职责正确的同一战术。</p>':'')
  +(j.rule_notes||[]).map(row=>`<div class="notice"><p>对手“${esc(row.name)}”的战术由游戏制定，照常比赛；本工具的规则不允许以下内容</p><ul>${row.notes.map(text=>`<li>${esc(text)}</li>`).join('')}</ul></div>`).join('');
 const failed=j.failures?.length||0,check=busy&&j.resume_check?.done<j.resume_check?.total?` · 正在核对已完成比赛：${Number(j.resume_check.done).toLocaleString('en-US')} / ${Number(j.resume_check.total).toLocaleString('en-US')}`:'';
 const time=[j.elapsed_seconds==null?'':`用时 ${formatDuration(j.elapsed_seconds)}`,runSpeed(busy?j:{...j,eta_seconds:null}),...repaired(j)].filter(Boolean).map(part=>`<span>${part}</span>`).join(' · ')+check;
 // One line says how the run stands; what it was run with is under "about".
 return duties+`<div class="card batch-status"><div class="run-state" data-state="${j.status}"><span class="status-dot"></span><strong>${jobState(j)}</strong><span>${jobProgress(j)} 场</span><span${failed?' class="run-failed"':''}>失败 ${failed} 场</span><span class="muted">${time}</span><details class="batch-about" data-fold-key="batch-about"><summary>关于本次运行</summary><p>${j.workers} 路并行 · ${j.event_details===false?'快速模式':'完整模式'} · 实验 ${esc(j.id)}</p>${about}${j.output_dir?`<p><span>保存位置：</span><span translate="no">${esc(j.output_dir)}</span></p>`:''}</details>${playing}<span class="run-state-actions">${resumable?'<button id="batch-resume" class="button primary small" data-starts'+(resumeNote(j)?' disabled':'')+'>继续未完成场次</button>':''}<details class="menu" data-menu="export"><summary class="button small">导出</summary><div class="menu-items">${isTacticComparison(j)&&j.tactical_report?.tactics?'<button type="button" data-compare-export>导出排名 CSV</button>':''}<button type="button" id="batch-csv">导出逐场 CSV</button><button type="button" id="export-results">导出实验结果 ↗</button></div></details></span></div>${jobNotice(j)}</div><!--after-batch-status-->${html}`;
};
bind=function(){
 batchBind();
 if($('#batch-resume'))$('#batch-resume').onclick=event=>resumeExperiment(selectedJob.id,event.currentTarget);
 $$('[data-retest]').forEach(button=>{
  button.dataset.starts??='';
  button.onclick=async()=>{
   const job=selectedJob,run=job.runs[Number(button.dataset.retest)],fixture=job.schedule[run.variant];
   const input=prompt(fixture.opponent+' · '+(fixture.venue==='H'?'主场':'客场')+' · 复测场数（1–100）','10');
   if(input===null)return;
   const count=Number(input);
   if(!Number.isInteger(count)||count<1||count>100)return toast('请输入有效的复测场数');
   button.disabled=true;
   try{
    const result=await api('/api/jobs/retest',{id:job.id,variant:run.variant,count,workers:Number($('#workers').value)});
    button.disabled=false;await startedExperiment(result.id);
   }catch(e){button.disabled=false;showActionError('复测失败',e.message);}
  };
 });
 if($('#batch-csv'))$('#batch-csv').onclick=()=>{
  const header=['模式','方案','种子','主队进球','客队进球','耗时秒','尝试次数','日志'],rows=selectedJob.runs.map(r=>[selectedJob.event_details===false?'快速（仅比分/统计）':'完整',variantLabel(r.variant),r.played_seed??r.seed,...r.result.score,r.elapsed_seconds??'',r.attempts??1,r.log]);
  const csv='\ufeff'+[header,...rows].map(row=>row.map(v=>'"'+FM27I18n.translate(String(v)).replaceAll('"','""')+'"').join(',')).join('\r\n');
  const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'})),a=document.createElement('a');a.href=url;a.download=`FM27-${selectedJob.id}.csv`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 };
};
let workerLimits=null;
api('/api/status').then(status=>{
 const limits=workerLimits=status.batch,element=$('#workers'),saved=Number(localStorage.getItem('fm27-workers'));
 const kept=Number.isInteger(saved)&&saved>=1&&saved<=limits.maximum;
 element.max=limits.maximum;element.value=kept?saved:limits.recommended;
 // The recommendation follows the free memory, so a number it gave once is kept as well.
 if(!kept)localStorage.setItem('fm27-workers',element.value);
 element.title=`建议 ${limits.recommended} 路；可自行设置 1–${limits.maximum} 路，高并行会增加内存和处理器占用`;
 element.onchange=()=>{
  if(!element.checkValidity()){element.reportValidity();return}
  const value=Number(element.value);localStorage.setItem('fm27-workers',String(value));
  warnOfWorkers(value);
 };
}).catch(e=>toast(e.message));
function warnOfWorkers(value){
 if(value>workerLimits?.logical_processors)toast(`并行数超过本机的 ${workerLimits.logical_processors} 个逻辑处理器，请留意内存和处理器占用`);
}

const workerMode=$('#worker-mode'),workerBudget=$('#worker-budget');
workerMode.value=localStorage.getItem('fm27-worker-mode')==='auto'?'auto':'manual';
workerBudget.value=localStorage.getItem('fm27-worker-budget')||'';
function showWorkerMode(){
 const auto=workerMode.value==='auto';
 $('#worker-count-label').hidden=auto;
 $('#workers').disabled=auto;
 $('#worker-budget-label').hidden=!auto;
 workerBudget.disabled=!auto;
}
workerMode.onchange=()=>{
 localStorage.setItem('fm27-worker-mode',workerMode.value);
 showWorkerMode();
};
workerBudget.onchange=()=>{
 if(workerBudget.checkValidity())localStorage.setItem('fm27-worker-budget',workerBudget.value);
};
showWorkerMode();

function workerOptions(){
 if(workerMode.value!=='auto')return {worker_mode:'manual'};
 if(!workerBudget.checkValidity())throw Error('并行内存预算须为 1–1024 GiB 的整数');
 return {worker_mode:'auto',worker_memory_limit_gib:workerBudget.value?Number(workerBudget.value):null};
}
const apiBeforeWorkers=api;
const workerEndpoints=new Set(['/api/run','/api/save/run','/api/run-episodes',
 '/api/run-attribute-screen','/api/run-tactical-screen','/api/run-best-series','/api/series/resume','/api/resume','/api/jobs/retest','/api/jobs/best-more','/api/season/run']);
api=async function(url,data){
 if(data&&workerEndpoints.has(url))data={...data,...workerOptions()};
 return apiBeforeWorkers(url,data);
};

const quickModeLabel=document.createElement('label');quickModeLabel.className='compare-toggle';
quickModeLabel.title='整场比赛仅采集比分和球队统计；不采集或校验射手、助攻、红黄牌明细。定位球片段仍使用完整模式。仅影响新任务。';
quickModeLabel.innerHTML='<input id="quick-score-mode" type="checkbox">快速模式';quickModeLabel.title='只保存比分与球队统计';
$('#run').before(quickModeLabel);
const telemetryLabel=document.createElement('label');
telemetryLabel.className='compare-toggle';
telemetryLabel.hidden=true;
telemetryLabel.innerHTML='<input id="event-telemetry" type="checkbox">导出逐事件日志<span class="muted" hidden>（需关闭快速模式）</span>';
$('#run').before(telemetryLabel);
const telemetryToggle=$('#event-telemetry');
function updateTelemetryAvailability(available){
 telemetryLabel.hidden=!available;
 telemetryToggle.disabled=!available||$('#quick-score-mode').checked;
 telemetryLabel.querySelector('span').hidden=!$('#quick-score-mode').checked;
}
$('#quick-score-mode').addEventListener('change',()=>updateTelemetryAvailability(!telemetryLabel.hidden));
const apiBeforeQuickMode=api;
api=async function(url,data){
 if((url==='/api/run'||url==='/api/save/run')&&data){
  const complete=!$('#quick-score-mode').checked;
  data={...data,event_details:complete,event_telemetry:complete&&!telemetryToggle.disabled&&telemetryToggle.checked};
 }
 return apiBeforeQuickMode(url,data);
};
window.addEventListener('DOMContentLoaded',()=>{
 const detailedEventsView=eventsView;
 eventsView=function(run){return run?.events?.disabled?'<p class="tiny muted">快速模式：本场未采集射手、助攻及红黄牌明细，比分与球队统计已核对。</p>':detailedEventsView(run);};
});
