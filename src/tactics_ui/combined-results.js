'use strict';

// Results page, second tab: the record of one tactic. Choose a tactic, then the experiments it was in;
// one row for each tactic it played against, with the circumstances under a row. The server finds the
// matches and works out every figure and range (desktop_combined_results.py).
const combined={shown:false,tactics:null,left:{},search:'',above:200,variants:false,
 tactic:'',without:new Set(),changed:false,minimum:0,where:{},open:new Set(),record:null,
 sort:{key:'n',direction:-1},limit:200,ready:0,progress:null,error:'',turn:0};
const combinedListed=100;
// The tab, the tactic, its experiments and the filters stay when the page is loaded again.
const combinedKept=['shown','tactic','above','variants','changed','minimum','where'];
try{
 const {without=[],...kept}=JSON.parse(sessionStorage.getItem('fm27-tactic-record')||'{}');
 for(const key of combinedKept)if(key in kept)combined[key]=kept[key];
 combined.without=new Set(without);
}catch(_){}
function combinedKeep(){
 try{sessionStorage.setItem('fm27-tactic-record',JSON.stringify({...Object.fromEntries(combinedKept.map(key=>[key,combined[key]])),without:[...combined.without]}));}catch(_){}
}
const combinedParts={mentality:'心态',team:'球队指令',positions:'位置与角色',player:'球员指令',opposition:'针对对手'};
const combinedAbout={players:'球员或首发',rival_players:'对手的球员或首发',setpieces:'定位球与队长',rival_setpieces:'对手的定位球与队长',engine:'引擎或比赛设置'};
const combinedLeft={record:'没有引擎记录',inputs:'保存的比赛输入缺失或已改变',version:'此版本无法还原当时发给引擎的输入',
 unverified:'未通过校验',noxg:'没有 xG 记录',unreadable:'实验无法读取'};
const combinedFields={quality:'球队实力',venue:'场地',familiarity:'战术熟悉度',importance:'比赛重要性',setup:'球员、定位球或引擎',experiment:'实验'};
const combinedColumns=[['n','场数'],['won','胜'],['drawn','平'],['lost','负'],['points','场均实得积分'],['points_range','95% 区间'],
 ['net','场均净 xG'],['net_range','95% 区间'],['xg','xG'],['xga','对手 xG']];
const combinedGroups=new Set(['n','points','net','xg']);

const combinedJob=id=>{const job=history.find(item=>item.id===id);return job?FM27I18n.label(job.name)||job.id:id;};
const combinedDate=id=>{const job=history.find(item=>item.id===id);
 return job?new Date(job.created*1000).toLocaleString(FM27I18n.language,{dateStyle:'short',timeStyle:'short'}):'';};
const combinedLabel=item=>(item.name?FM27I18n.label(item.name):FM27I18n.translate('未命名战术'))+(item.variant?` #${item.variant}`:'');
const combinedJobs=ids=>ids.slice(0,2).map(combinedJob).join(', ')+(ids.length>2?` +${ids.length-2}`:'');
// What tells a tactic from others with its name.
function combinedNotes(item){
 const notes=[];
 if(item.differs.length)notes.push(`与同名第一套不同：${item.differs.map(part=>FM27I18n.translate(combinedParts[part])).join(', ')}`);
 if(item.also.length)notes.push(`另用名称：<span translate="no">${item.also.map(esc).join(', ')}</span>`);
 if(item.jobs)notes.push(`出自：<span translate="no">${esc(combinedJobs(item.jobs))}</span>`);
 if(!item.whole)notes.push('只作为修改版出现过');
 return notes.map(note=>`<small class="tactic-note">${note}</small>`).join('');
}

// Choosing -------------------------------------------------------------------------

function combinedFound(){
 const words=combined.search.toLocaleLowerCase().split(/\s+/).filter(Boolean);
 return (combined.tactics||[]).filter(item=>{
  const text=[combinedLabel(item),item.name,...item.also].join(' ').toLocaleLowerCase();
  return words.every(word=>text.includes(word));
 });
}
function combinedListHtml(){
 const named=combinedFound(),found=named.filter(item=>item.matches>combined.above);
 return found.slice(0,combinedListed).map(item=>`<label${item.id===combined.tactic?' class="chosen"':''}><input type="radio" name="combined-tactic" data-combined-tactic="${esc(item.id)}"${item.id===combined.tactic?' checked':''}>
  <span><b translate="no">${esc(combinedLabel(item))}</b>${combinedNotes(item)}</span><small>${item.matches} 场</small><small>${item.experiments} 个实验</small></label>`).join('')
  +(found.length>combinedListed?`<p class="tiny muted">另有 ${found.length-combinedListed} 套，请输入名称缩小范围</p>`:'')
  ||`<p class="tiny muted">${combined.progress||!combined.tactics?'正在读取…':named.length?`没有超过 ${combined.above} 场的战术`:combined.tactics?.length?'没有符合的战术':'还没有已结束的比赛'}</p>`;
}
function combinedTactics(){
 const left=Object.entries(combined.left).map(([reason,count])=>`<li><span>${combinedLeft[reason]??esc(reason)}</span> <span>${count} 场</span></li>`).join('');
 return `<section class="card combined-tactics" data-fold-key="combined-tactics"><div class="card-head"><h3>选择战术</h3></div><div class="card-body">
  <div class="combined-tools"><input type="search" id="combined-search" aria-label="查找战术" placeholder="按名称搜索" value="${esc(combined.search)}">
   <label><span>多于</span> <input type="number" id="combined-above" min="0" step="1" value="${combined.above}" aria-label="只列出多于此场数的战术"> <span>场</span></label></div>
  <div class="combined-list" id="combined-tactic-list">${combinedListHtml()}</div>
  <label class="combined-option"><input type="checkbox" id="combined-variants" ${combined.variants?'checked':''}> 也显示搜索只试过的版本</label>
  ${left?`<details class="combined-left tiny muted"><summary>未计入的比赛</summary><ul>${left}</ul></details>`:''}</div></section>`;
}
function combinedExperiments(){
 const jobs=[...(combined.record?.experiments||[])].reverse(),ticked=jobs.filter(job=>!combined.without.has(job.id)).length;
 return `<section class="card combined-jobs" data-fold-key="combined-jobs"><div class="card-head"><h3>选择实验</h3>${jobs.length?`<span class="tiny muted">已选 ${ticked} / ${jobs.length}</span>
   <button type="button" class="button small" data-combined-pick="all">全选</button><button type="button" class="button small" data-combined-pick="none">全不选</button>`:''}</div><div class="card-body">
  ${jobs.length?`<div class="combined-list">${jobs.map(job=>`<label><input type="checkbox" data-combined-job="${esc(job.id)}"${combined.without.has(job.id)?'':' checked'}>
   <span translate="no">${esc(combinedJob(job.id))}</span><small>${esc(combinedDate(job.id))}</small><small>${job.n} 场</small>${!combined.changed&&job.changed?`<small>${job.n-job.changed} 场计入</small>`:''}</label>`).join('')}</div>`
   :'<p class="tiny muted">请先选择战术。</p>'}</div></section>`;
}

// The record -----------------------------------------------------------------------

function combinedValue(field,value,setups){
 if(field==='quality')return labMatchupNames[value]??'按编辑内容';
 if(field==='venue')return value==='home'?'在主场':'在客场';
 if(field==='familiarity')return value?`本方 ${esc(value.split(':')[0])}，对手 ${esc(value.split(':')[1])}`:'未设置';
 if(field==='importance')return value?esc(value):'由引擎计算';
 if(field==='experiment')return `<span translate="no">${esc(combinedJob(value))}</span>`;
 // Under a row also what tells it from the first, and the experiments with A or B where only one of the two played it.
 const {differs,experiments}=setups?.[value]??{differs:[],experiments:[]};
 return (+value>20?'其他组合':`组合 ${value}`)
  +(differs.length?`<small class="tactic-note">与组合 1 不同：${differs.map(part=>FM27I18n.translate(combinedAbout[part])).join(', ')}</small>`:'')
  +(experiments.length?`<small class="tactic-note" translate="no">${esc(experiments.slice(0,2).map(([id,group])=>combinedJob(id)+(group&&` · ${group}`)).join(', ')+(experiments.length>2?` +${experiments.length-2}`:''))}</small>`:'');
}
const combinedSetups=()=>combined.record.circumstances.find(item=>item.field==='setup')?.setups;
function combinedCells(item){
 const tone=abTone(item.net_range),bounds=(range,show)=>range?`${show(range[0])} ～ ${show(range[1])}`:'—';
 return `<td class="ab-first">${item.n}</td><td>${item.won}</td><td>${item.drawn}</td><td>${item.lost}</td>
  <td class="ab-first">${abNumber(item.points)}</td><td>${bounds(item.points_range,abNumber)}</td>
  <td class="ab-first ab-delta ${tone}">${abSigned(item.net)}</td><td>${bounds(item.net_range,abSigned)}</td>
  <td class="ab-first">${abNumber(item.xg)}</td><td>${abNumber(item.xga)}</td>`;
}
function combinedLines(lines){
 const setups=combinedSetups();
 return Object.entries(lines).filter(([,items])=>items.length).map(([field,items])=>
  `<tr class="ab-sub tactic-heading"><th scope="row">${combinedFields[field]}</th><td colspan="${combinedColumns.length}"></td></tr>`
  +items.map(item=>`<tr class="ab-sub"><th scope="row">${combinedValue(field,item.value,setups)}</th>${combinedCells(item)}</tr>`).join('')).join('');
}
function combinedRow(id,title,notes,item,total=false){
 const open=combined.open.has(id);
 return `<tr${total?' class="combined-total"':''}><th scope="row"><button type="button" class="ab-toggle" data-combined-open="${esc(id)}" aria-expanded="${open}"><i aria-hidden="true">${open?'▾':'▸'}</i>${title}</button>${notes}</th>${combinedCells(item)}</tr>`
  +(open&&item.lines?combinedLines(item.lines):'');
}
function combinedSorted(){
 const {key,direction}=combined.sort,read=row=>key==='name'?combinedLabel(row):key.endsWith('_range')?row[key]?.[0]:row[key];
 return [...combined.record.rows].sort((x,y)=>{
  const a=read(x),b=read(y);
  if(a==null||b==null)return (a==null)-(b==null);
  return direction*(key==='name'?a.localeCompare(b,FM27I18n.language):a-b);
 });
}
// How the total is made up: it depends on how many matches of each kind were played.
const combinedMix=total=>total.mix.filter(item=>item.values.length>1).map(({field,values})=>{
 const shares=values.map(({value,n})=>`<span>${combinedValue(field,value)}</span> ${pct(n/total.n)}`).join(' · ');
 return `<small class="tactic-note">${combinedFields[field]}： ${shares}</small>`;
}).join('');
function combinedFilters(){
 const {circumstances,changed}=combined.record;
 return `<div class="combined-tools combined-filters">${circumstances.map(({field,values})=>`<label>${combinedFields[field]}
   <select data-combined-where="${field}"><option value="*">全部</option>${values.map(({value})=>
   `<option value="${esc(value)}"${combined.record.where[field]===value?' selected':''}>${combinedValue(field,value)}</option>`).join('')}</select></label>`).join('')}
  <label>每个对手的最少场数 <input type="number" id="combined-minimum" min="0" step="1" value="${combined.minimum||''}" placeholder="0"></label>
  ${changed?`<label class="combined-option"><input type="checkbox" id="combined-changed"${combined.changed?' checked':''}> 也计入对搜索只试过的版本的 ${changed} 场比赛</label>`:''}</div>`;
}
function combinedRecord(){
 const record=combined.record;
 if(!record)return '';
 const {rows,total,hidden}=record,sorted=combinedSorted();
 const notes=[
  hidden.tactics?`已隐藏 ${hidden.tactics} 套少于 ${combined.minimum} 场的对手战术（${hidden.matches} 场），合计不含它们。`:'',
  record.duplicates?`${record.duplicates} 场在多个实验中重复，只计一次。`:'',
  record.conflicts?`${record.conflicts} 份记录属于同一场比赛但结果不同，全部不计。`:''].filter(Boolean);
 const header=([key,label])=>sortHeader(key,label,combinedGroups.has(key)?'class="ab-first"':'',combined.sort,'combined-sort');
 return `<section class="card ab-report combined-result" data-fold-key="combined-result"><div class="card-head"><h3><span translate="no">${esc(combinedLabel(record))}</span></h3><span class="tag">对每套战术的战绩</span><button type="button" class="button small" id="combined-export"${rows.length?'':' disabled'}>导出表格 CSV</button></div>
  ${combinedFilters()}
  ${total?`<div class="table-scroll"><table class="ab-table tactic-table combined-table"><thead><tr>${header(['name','对手战术'])}${combinedColumns.map(header).join('')}</tr></thead><tbody>
   ${sorted.slice(0,combined.limit).map(row=>combinedRow(row.id,`<span translate="no">${esc(combinedLabel(row))}</span>${row.itself?' <span class="tag">同一战术</span>':''}`,combinedNotes(row),row)).join('')}
   ${combinedRow('total',`合计：表中 ${rows.length} 套战术`,combinedMix(total),total,true)}</tbody></table></div>
   ${rows.length>combined.limit?`<p class="ab-note"><button type="button" class="button small" id="combined-more">再显示 ${Math.min(200,rows.length-combined.limit)} 套</button></p>`:''}`
   :`<p class="tiny muted ab-note">${record.chosen.length?'没有符合筛选条件的比赛':'没有勾选实验'}</p>`}
  ${notes.map(note=>`<p class="tiny muted ab-note">${note}</p>`).join('')}</section>`;
}
function combinedStatus(){
 if(combined.error)return `<div class="results-error" role="alert">${esc(combined.error)}</div>`;
 const progress=combined.progress;
 return progress?`<div class="notice" role="status"><span>正在读取实验：${Math.min(progress.done+1,progress.total)} / ${progress.total}</span>${progress.match?` · <span>${Math.floor(100*progress.match/progress.matches)}%</span>`:''}</div>`:'';
}
const combinedView=()=>`<div id="combined-view" class="combined-view">${combinedStatus()}${combinedTactics()}${combinedExperiments()}${combinedRecord()}</div>`;

// Drawing and asking ---------------------------------------------------------------

// Redraws this tab only, keeping the scroll positions and the keyboard where they were.
function combinedDraw(focus){
 const root=$('#combined-view');
 if(!root)return;
 // A redraw that nobody asked for keeps the field that is being typed in.
 const typing=!focus&&root.contains(document.activeElement)&&document.activeElement.id?document.activeElement:null;
 const place=typing?.type==='search'?typing.selectionStart:null;
 const places=()=>['#combined-tactic-list','.combined-jobs .combined-list','.table-scroll'].map(name=>$(`#combined-view ${name}`));
 const scroll=places().map(box=>box&&[box.scrollLeft,box.scrollTop]);
 root.outerHTML=combinedView();
 places().forEach((box,index)=>{if(box&&scroll[index])[box.scrollLeft,box.scrollTop]=scroll[index];});
 combinedBind();
 if(typeof FM27Fold!=='undefined')FM27Fold.apply($('#workspace'));
 const target=$(focus||(typing?`#${typing.id}`:null)||'#combined-view');
 if(focus||typing)target?.focus({preventScroll:true});
 if(place!=null)target?.setSelectionRange(place,place);
}
// To the experiment itself: a run that was started, or the one asked for elsewhere.
function showExperiment(){view='results';combined.shown=false;combinedKeep();}
// Asks for the record, and for the list of tactics where that can have changed. While the server is
// still reading experiments, asks again.
async function combinedLoad(focus,{list=false,have}={}){
 combinedKeep();
 const turn=++combined.turn,jobs=combined.record?.id===combined.tactic?combined.record.experiments:null;
 combined.error='';
 try{
  const data=await api('/api/combined',{list,variants:combined.variants,have,tactic:combined.tactic||null,
   ids:combined.without.size?(jobs??history).map(job=>job.id).filter(id=>!combined.without.has(id)):null,
   changed:combined.changed,minimum:combined.minimum,where:combined.where,open:[...combined.open]});
  if(turn!==combined.turn)return;
  if(data.tactics){combined.tactics=data.tactics;combined.left=data.left;}
  if(data.ready!=null){combined.ready=data.ready;combined.record=data.record??null;combined.where=data.record?.where??{};}
  // The filters of the other tab learn the names of what has just been read.
  if(combined.progress&&!data.preparing)resultFilters.key=null;
  combined.progress=data.preparing??null;
  if(data.preparing)setTimeout(()=>{if(turn===combined.turn&&combined.shown&&view==='results')combinedLoad('',{list:true,have:combined.ready});},700);
 }catch(error){
  if(turn!==combined.turn)return;
  combined.progress=null;combined.error=error.message;
 }
 combinedDraw(focus);
}
function combinedCsv(){
 const quote=value=>'"'+String(value??'').replaceAll('"','""')+'"',{rows,total}=combined.record;
 const header=['对手战术','场数','胜','平','负','场均实得积分','95% 下限','95% 上限','场均净 xG','95% 下限','95% 上限','xG','对手 xG'].map(text=>FM27I18n.translate(text));
 const line=(name,item)=>[name,item.n,item.won,item.drawn,item.lost,item.points,...item.points_range??['',''],item.net,...item.net_range??['',''],item.xg,item.xga];
 return '\ufeff'+[header,...combinedSorted().map(row=>line(combinedLabel(row),row)),line(FM27I18n.translate(`合计：表中 ${rows.length} 套战术`),total)]
  .map(row=>row.map(quote).join(',')).join('\r\n');
}
function combinedChoose(){
 $$('[data-combined-tactic]').forEach(box=>box.onchange=()=>{
  // Another tactic has other experiments and other circumstances.
  combined.tactic=box.dataset.combinedTactic;
  combined.without.clear();combined.where={};combined.open.clear();combined.limit=200;combined.record=null;
  combinedLoad(`[data-combined-tactic="${combined.tactic}"]`);
 });
}
function combinedBind(){
 $$('[data-results-tab]').forEach(button=>button.onclick=()=>{
  combined.shown=button.dataset.resultsTab==='combined';render();
  $(`[data-results-tab="${button.dataset.resultsTab}"]`)?.focus({preventScroll:true});
  combinedKeep();
  if(combined.shown)combinedLoad('',{list:true});
 });
 if(!$('#combined-view'))return;
 if(!combined.tactics&&!combined.turn)combinedLoad('',{list:true});
 combinedChoose();
 const narrow=(name,set)=>$(name).oninput=event=>{
  set(event.target.value);combinedKeep();
  $('#combined-tactic-list').innerHTML=combinedListHtml();combinedChoose();
 };
 narrow('#combined-search',value=>combined.search=value);
 narrow('#combined-above',value=>combined.above=Math.max(0,Math.floor(+value||0)));
 $('#combined-variants').onchange=event=>{combined.variants=event.target.checked;combinedLoad('#combined-variants',{list:true});};
 $$('[data-combined-pick]').forEach(button=>button.onclick=()=>{
  combined.without=new Set(button.dataset.combinedPick==='all'?[]:combined.record.experiments.map(job=>job.id));
  combinedLoad(`[data-combined-pick="${button.dataset.combinedPick}"]`);
 });
 $$('[data-combined-job]').forEach(box=>box.onchange=()=>{
  box.checked?combined.without.delete(box.dataset.combinedJob):combined.without.add(box.dataset.combinedJob);
  combinedLoad(`[data-combined-job="${box.dataset.combinedJob}"]`);
 });
 $$('[data-combined-where]').forEach(select=>select.onchange=()=>{
  const field=select.dataset.combinedWhere;
  select.value==='*'?delete combined.where[field]:combined.where[field]=select.value;
  combinedLoad(`[data-combined-where="${field}"]`);
 });
 $$('[data-combined-sort]').forEach(button=>button.onclick=()=>{
  const key=button.dataset.combinedSort,first=key==='name'?1:-1;
  combined.sort={key,direction:combined.sort.key===key?-combined.sort.direction:first};
  combinedDraw(`[data-combined-sort="${key}"]`);
 });
 // The lines of a row are worked out by the server when it is opened.
 $$('[data-combined-open]').forEach(button=>button.onclick=()=>{
  const id=button.dataset.combinedOpen,focus=`[data-combined-open="${id}"]`;
  combined.open.delete(id)?combinedDraw(focus):(combined.open.add(id),combinedLoad(focus));
 });
 const on=(name,event,run)=>{const element=$(name);if(element)element[event]=run;};
 on('#combined-minimum','onchange',event=>{combined.minimum=Math.max(0,Math.floor(+event.target.value||0));combinedLoad('#combined-minimum');});
 on('#combined-changed','onchange',event=>{combined.changed=event.target.checked;combined.limit=200;combinedLoad('#combined-changed');});
 on('#combined-more','onclick',()=>{combined.limit+=200;combinedDraw(combined.record.rows.length>combined.limit?'#combined-more':'');});
 on('#combined-export','onclick',()=>downloadFile('fm27-tactic-record.csv',combinedCsv(),'text/csv;charset=utf-8'));
}

const combinedResultsPrevious=resultsView;
resultsView=function(){
 const tabs=[['one','单个实验',!combined.shown],['combined','战术战绩',combined.shown]].map(([key,label,on])=>
  `<button type="button" role="tab" data-results-tab="${key}" aria-selected="${on}">${label}</button>`).join('');
 return `<div class="result-tabs"><div role="tablist">${tabs}</div></div>`+(combined.shown?combinedView():combinedResultsPrevious());
};
const combinedBindPrevious=bind;
bind=function(){
 combinedBindPrevious();
 if(view==='results')combinedBind();
};
