'use strict';

// Results page, second tab: matches of the same tactic in the same circumstances, pooled across
// experiments. The server pools (desktop_combined_results.py); tactic-table.js draws the rows.
const combined={shown:false,chosen:new Set(),search:'',variants:false,reference:'',data:null,asked:null,progress:null,error:'',turn:0,
 table:{key:'combined',counts:[['matches','场数'],['circumstances','情境'],['tests','实验数']],rows:[],compared:false,sort:null,open:new Set()}};
const combinedParts={mentality:'心态',team:'球队指令',positions:'位置与角色',player:'球员指令',lineup:'首发',opposition:'针对对手',setpieces:'定位球与队长'};
const combinedLeft={setpiece:'定位球片段测试，不是整场比赛',record:'没有引擎记录',inputs:'保存的比赛输入缺失或已改变',
 version:'此版本无法还原当时发给引擎的输入',unverified:'未通过校验',noxg:'没有 xG 记录',unreadable:'实验无法读取',
 duplicate:'同一场比赛的重复记录（只计一次）',conflict:'同一场比赛的两份记录结果不同（全部不计）'};

const combinedExperiments=()=>history.filter(job=>!['queued','running'].includes(job.status)&&job.completed>0
 &&job.experiment_type!=='setpiece_episode'&&resultExperimentShown(job));
const combinedName=job=>FM27I18n.label(job.name)||job.id;
const combinedDate=job=>new Date(job.created*1000).toLocaleString(FM27I18n.language,{dateStyle:'short',timeStyle:'short'});
const combinedMatches=job=>job.name?.toLocaleLowerCase().includes(combined.search.trim().toLocaleLowerCase())
 ||combinedName(job).toLocaleLowerCase().includes(combined.search.trim().toLocaleLowerCase());

function combinedPicker(){
 const jobs=combinedExperiments(),chosen=jobs.filter(job=>combined.chosen.has(job.id));
 return `<section class="card combined-picker" data-fold-key="combined-picker"><div class="card-head"><h3>选择实验</h3><span class="tiny muted">已选 ${chosen.length} / ${jobs.length}</span></div><div class="card-body">
  <div class="combined-tools"><input type="search" id="combined-search" aria-label="查找实验" placeholder="按名称搜索" value="${esc(combined.search)}">
   <button type="button" class="button small" data-combined-pick="all">全选</button><button type="button" class="button small" data-combined-pick="none">全不选</button></div>
  <div class="combined-list">${jobs.map(job=>`<label ${combinedMatches(job)?'':'hidden'}><input type="checkbox" data-combined-job="${esc(job.id)}" ${combined.chosen.has(job.id)?'checked':''}>
   <span translate="no">${esc(combinedName(job))}</span><small>${esc(combinedDate(job))}</small><small>${job.completed} 场</small></label>`).join('')||`<p class="tiny muted">${resultFiltering()?'没有符合筛选条件的实验':'还没有可合并的实验'}</p>`}</div>
  <label class="combined-variants"><input type="checkbox" id="combined-variants" ${combined.variants?'checked':''}> 也列出只作为搜索或初筛的修改版出现过的战术</label>
  <p class="tiny muted">看过结果之后再挑选实验，同样会偏向好看的结果。</p>
  <button type="button" class="button" id="combined-run" ${chosen.length?'':'disabled'}>合并所选实验</button></div></section>`;
}

const combinedExperiment=id=>{const job=history.find(item=>item.id===id);return job?combinedName(job):id;};
const combinedQuality=label=>label==null?'按编辑内容':labMatchupNames[label]??esc(label);
function combinedLines(lines){
 const item=(label,line)=>({label,matches:line.n,figures:line,difference:line.difference});
 return [{title:'球队实力',items:lines.quality.map(line=>item(combinedQuality(line.label),line))},
  {title:'对手',items:lines.opponent.map(line=>item(`<span translate="no">${esc(line.label||FM27I18n.translate('当前对手'))}</span>`,line))},
  {title:'实验',items:lines.experiment.map(line=>({label:`<span translate="no">${esc(combinedExperiment(line.label))}</span>`,matches:line.n,figures:null,difference:null,countsOnly:true}))}];
}
// The server's rows as the shared table takes them.
function combinedModel(data){
 const model=combined.table;
 model.compared=Boolean(data.reference);
 model.rows=data.rows.map(row=>{
  const notes=[];
  if(row.differs.length)notes.push(`与同名第一套不同：${row.differs.map(part=>FM27I18n.translate(combinedParts[part])).join(', ')}`);
  if(row.also.length)notes.push(`另用名称：<span translate="no">${row.also.map(esc).join(', ')}</span>`);
  if(!row.whole)notes.push('只作为修改版出现过');
  // Nothing shared with the reference: say so with a 0.
  const difference=row.difference??(data.reference&&row.id!==data.reference?{shared:0}:null);
  return {...row,difference,mark:row.id===data.reference?'基准':'',notes,unfolds:true,lines:row.lines?combinedLines(row.lines):null};
 });
 return model;
}
function combinedResult(){
 if(combined.error)return `<div class="results-error" role="alert">${esc(combined.error)}</div>`;
 const progress=combined.progress;
 const waiting=progress?`<div class="notice" role="status">正在读取实验 ${Math.min(progress.done+1,progress.total)} / ${progress.total} <span translate="no">${esc(FM27I18n.label(progress.name)||progress.name)}</span>${
  progress.matches?` <span>${progress.unit==='tactics'?`${progress.match} / ${progress.matches} 套战术`:`${progress.match} / ${progress.matches} 场`}</span>`:''}</div>`:'';
 const data=combined.data;
 if(!data)return waiting;
 const left=Object.entries(data.excluded).map(([reason,count])=>`<li><span>${combinedLeft[reason]??esc(reason)}</span> <span>${count} 场</span></li>`).join('');
 const choices=data.rows.map(row=>`<option value="${esc(row.id)}" ${combined.reference===row.id?'selected':''}>${esc(row.name||FM27I18n.translate('手动战术'))}${row.variant?' #'+row.variant:''}</option>`).join('');
 return waiting+`<section class="card ab-report combined-result" data-fold-key="combined-result"><div class="card-head"><h3>合并结果</h3><span class="tag">${data.experiments} 个实验</span><button type="button" class="button small" id="combined-export" ${data.rows.length?'':'disabled'}>导出表格 CSV</button></div>
  <div class="combined-tools"><label>基准战术 <select id="combined-reference"><option value="">不比较</option>${choices}</select></label></div>
  <p class="tiny muted ab-note">${data.reference?'差值只用两套战术都打过的情境（对手、双方阵容、场地等），每种权重相同。'
   :'每行包含该战术打过的全部比赛；要比较两套战术，请选基准战术。'}</p>
  ${data.rows.length?tacticTableHtml(combinedModel(data)):'<p class="tiny muted ab-note">没有可合并的比赛</p>'}
  ${data.hidden?`<p class="tiny muted ab-note">另有 ${data.hidden} 套战术未显示</p>`:''}${data.unlisted?`<p class="tiny muted ab-note">另有 ${data.unlisted} 套只作为修改版出现过的战术未列出</p>`:''}
  <div class="combined-left"><p class="tiny muted">读取 ${data.read} 场，计入 ${data.used} 场。</p>${left?`<ul class="tiny muted">${left}</ul>`:''}</div></section>`;
}
function combinedView(){return `<div id="combined-view" class="combined-view">${combinedPicker()}${combinedResult()}</div>`;}

// Redraws this tab only, keeping the scroll positions and the keyboard where they were.
function combinedDraw(focus){
 const root=$('#combined-view');
 if(!root)return;
 const places=()=>[...$$('#combined-view .table-scroll'),...$$('#combined-view .combined-list')];
 const scroll=places().map(box=>[box.scrollLeft,box.scrollTop]);
 root.outerHTML=combinedView();
 places().forEach((box,index)=>[box.scrollLeft,box.scrollTop]=scroll[index]??[0,0]);
 combinedBind();
 if(typeof FM27Fold!=='undefined')FM27Fold.apply($('#workspace'));
 if(focus)$(focus)?.focus({preventScroll:true});
}
// Asks for the pooled rows; while the server is still reading experiments, asks again.
async function combinedLoad(focus,have){
 const turn=++combined.turn;
 combined.error='';
 try{
  const data=await api('/api/combined',{...combined.asked,reference:combined.reference||null,open:[...combined.table.open],have,
   tactics:resultFilters.tactics,opponents:resultFilters.opponents.map(item=>item.name)});
  if(turn!==combined.turn)return;
  if(data.preparing){
   combined.progress=data.preparing;
   // Experiments already read are shown while the others are read.
   if(data.rows)combined.data=data;
   setTimeout(()=>{if(turn===combined.turn)combinedLoad(focus,combined.data?.experiments);},700);
  }else{
   // The filters learn the names of what has just been read.
   if(combined.progress)resultFilters.key=null;
   combined.progress=null;combined.data=data;
  }
 }catch(error){
  if(turn!==combined.turn)return;
  combined.progress=null;combined.error=error.message;
 }
 combinedDraw(focus);
}
function combinedBind(){
 $$('[data-results-tab]').forEach(button=>button.onclick=()=>{
  combined.shown=button.dataset.resultsTab==='combined';render();
  $(`[data-results-tab="${button.dataset.resultsTab}"]`)?.focus({preventScroll:true});
 });
 if(!$('#combined-view'))return;
 $('#combined-search').oninput=event=>{
  combined.search=event.target.value;
  for(const box of $$('[data-combined-job]'))box.closest('label').hidden=!combinedMatches(history.find(job=>job.id===box.dataset.combinedJob));
 };
 // All and none act on the experiments the search shows.
 $$('[data-combined-pick]').forEach(button=>button.onclick=()=>{
  for(const job of combinedExperiments().filter(combinedMatches))
   button.dataset.combinedPick==='all'?combined.chosen.add(job.id):combined.chosen.delete(job.id);
  combinedDraw(`[data-combined-pick="${button.dataset.combinedPick}"]`);
 });
 $$('[data-combined-job]').forEach(box=>box.onchange=()=>{
  box.checked?combined.chosen.add(box.dataset.combinedJob):combined.chosen.delete(box.dataset.combinedJob);
  combinedDraw(`[data-combined-job="${box.dataset.combinedJob}"]`);
 });
 $('#combined-variants').onchange=event=>{
  combined.variants=event.target.checked;
  if(combined.data){combined.asked.variants=combined.variants;combinedLoad('#combined-variants');}
 };
 $('#combined-run').onclick=()=>{
  const ids=combinedExperiments().map(job=>job.id).filter(id=>combined.chosen.has(id));
  combined.asked={ids,variants:combined.variants};combined.data=null;combined.table.open.clear();combined.reference='';
  combinedLoad('#combined-run');
 };
 const reference=$('#combined-reference');
 if(reference)reference.onchange=()=>{combined.reference=reference.value;combinedLoad('#combined-reference');};
 const exported=$('#combined-export');
 if(exported)exported.onclick=()=>downloadFile('fm27-combined.csv',tacticTableCsv(combinedModel(combined.data)),'text/csv;charset=utf-8');
 // The lines of a row are worked out by the server when it is first opened.
 tacticTableBind(combined.table,(focus,opened)=>{
  opened&&!combined.data.rows.find(row=>row.id===opened).lines?combinedLoad(focus):combinedDraw(focus);
 });
}

const combinedResultsPrevious=resultsView;
resultsView=function(){
 const tabs=[['one','单个实验',!combined.shown],['combined','合并结果',combined.shown]].map(([key,label,on])=>
  `<button type="button" role="tab" data-results-tab="${key}" aria-selected="${on}">${label}</button>`).join('');
 return `<div class="result-tabs" role="tablist">${tabs}</div>`+(combined.shown?combinedView():combinedResultsPrevious());
};
const combinedBindPrevious=bind;
bind=function(){
 combinedBindPrevious();
 if(view==='results')combinedBind();
};
