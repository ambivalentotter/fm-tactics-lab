'use strict';

// Results page, tab "Tactic record": the record of one tactic. Choose a tactic; one row for each tactic it
// played against, with the circumstances under a row. The server finds the matches and works out every
// figure and range (desktop_combined_results.py).
const combined={shown:false,choosing:false,tactics:null,left:{},search:'',order:'matches',level:'',above:200,variants:false,tests:true,folds:{},searchFolds:{},
 active:'',walked:false,tactic:'',jobsShown:false,without:new Set(),changed:false,minimum:0,where:{},open:new Set(),record:null,
 sort:{key:'n',direction:-1},limit:200,listed:200,ready:0,progress:null,error:'',turn:0};
// The tab stays when the page is loaded again; the tactic, the open groups, its experiments and the filters also in the next session.
const combinedKept=['tactic','folds','order','level','above','variants','tests','changed','minimum','where'];
try{
 const {without=[],...kept}=JSON.parse(localStorage.getItem('fm27-tactic-record')||'{}');
 for(const key of combinedKept)if(key in kept)combined[key]=kept[key];
 combined.without=new Set(without);combined.shown=sessionStorage.getItem('fm27-results-tab')==='combined';
}catch(_){}
function combinedKeep(){
 try{
  localStorage.setItem('fm27-tactic-record',JSON.stringify({...Object.fromEntries(combinedKept.map(key=>[key,combined[key]])),without:[...combined.without]}));
  sessionStorage.setItem('fm27-results-tab',historyList.shown?'history':combined.shown?'combined':'one');
 }catch(_){}
}
const combinedParts={mentality:'心态',team:'球队指令',positions:'位置与角色',player:'球员指令',opposition:'针对对手'};
const combinedAbout={players:'球员或首发',rival_players:'对手的球员或首发',setpieces:'定位球与队长',rival_setpieces:'对手的定位球与队长',engine:'引擎或比赛设置'};
const combinedLeft={record:'没有引擎记录',inputs:'保存的比赛输入缺失或已改变',version:'此版本无法还原当时发给引擎的输入',
 unverified:'未通过校验',noxg:'没有 xG 记录',uneven:'一方球队更强，但未选择球队实力',unreadable:'实验无法读取'};
const combinedFields={quality:'球队实力',familiarity:'战术熟悉度',importance:'比赛重要性',setup:'球员、定位球或引擎',source:'比赛来源',experiment:'实验'};
const combinedColumns=[['n','场数'],['won','胜'],['drawn','平'],['lost','负'],['xp','场均估计积分'],['xp_range','95% 区间'],
 ['net','场均净 xG'],['net_range','95% 区间'],['points','场均实得积分'],['xg','xG'],['xga','对手 xG']];
const combinedGroups=new Set(['n','xp','net','points']);

// Test matches are not in the page's history: the record brings the names and dates of its experiments.
const combinedFind=id=>combined.record?.experiments.find(item=>item.id===id&&item.name)??history.find(item=>item.id===id);
const combinedJob=id=>{const job=combinedFind(id);return job?FM27I18n.label(job.name)||job.id:id;};
const combinedDay=seconds=>new Date(seconds*1000).toLocaleDateString(FM27I18n.language,{dateStyle:'medium'});
const combinedDate=id=>{const job=combinedFind(id);
 return job?new Date(job.created*1000).toLocaleString(FM27I18n.language,{dateStyle:'short',timeStyle:'short'}):'';};
// Equal names get the addition of tactic-names.js, or a number while there is none.
const combinedAddition=item=>typeof tacticLabel==='function'?tacticLabel(item.id):null;
const combinedName=item=>item.name?FM27I18n.label(item.name):FM27I18n.translate('未命名战术');
const combinedLabel=item=>{const label=combinedAddition(item);return label?tacticFullName(combinedName(item),label):combinedName(item)+(item.variant?` #${item.variant}`:'');};
const combinedLabelHtml=item=>{const label=combinedAddition(item);return label?tacticNameHtml(combinedName(item),label):esc(combinedLabel(item));};
const combinedJobs=ids=>ids.slice(0,2).map(combinedJob).join(', ')+(ids.length>2?` +${ids.length-2}`:'');
// What tells a tactic from others with its name.
function combinedNotes(item){
 const notes=[];
 const named=!!combinedAddition(item);
 if(!named&&item.differs.length)notes.push(`与同名第一套不同：${item.differs.map(part=>FM27I18n.translate(combinedParts[part])).join(', ')}`);
 if(item.also.length)notes.push(`另用名称：<span translate="no">${item.also.map(esc).join(', ')}</span>`);
 if(!named&&item.jobs)notes.push(`出自：<span translate="no">${esc(combinedJobs(item.jobs))}</span>`);
 if(!item.whole)notes.push('只作为修改版出现过');
 return notes.map(note=>`<small class="tactic-note">${note}</small>`).join('');
}

// Choosing -------------------------------------------------------------------------

// Estimated points come from matches between even teams. As favourite or underdog a tactic has figures of its own,
// without an estimate: points won and the xG difference.
const combinedLevels=['favourite','underdog'];
const combinedAt=item=>{
 const level=combined.level&&item.levels?.[combined.level];
 return level?{matches:level.counted,points:level.points,net:level.net}:{matches:combined.level?0:item.matches,points:item.xp};
};
// The tactics that fit the search, those of one origin together. A family stands where its first member would.
// Tactics that were never tested, only played against, come after the others.
function combinedFound(){
 const words=combined.search.toLocaleLowerCase().split(/\s+/).filter(Boolean);
 return (combined.tactics||[]).filter(item=>{
  if(combined.level&&!combinedAt(item).matches)return false;
  const text=[combinedLabel(item),item.name,...item.also,...item.shape||[]].join(' ').toLocaleLowerCase();
  return words.every(word=>text.includes(word));
 });
}
const combinedOrders={matches:item=>combinedAt(item).matches,xp:item=>combinedAt(item).points??-1,last:item=>item.last??0,name:null};
function combinedOrdered(items){
 const read=combinedOrders[combined.order];
 return [...items].sort((a,b)=>read?read(b)-read(a)||combinedAt(b).matches-combinedAt(a).matches:combinedLabel(a).localeCompare(combinedLabel(b),FM27I18n.language));
}
// The name of the tactic that one comes from: through its originals, else through the name an optimizer gave it
// ("Optimizer-<original, perhaps shortened>-<number>"). Equal names are versions of one tactic.
function combinedRoots(){
 const all=combined.tactics||[],known=new Map(all.map(item=>[item.id,item])),bases=new Map();
 const based=name=>{
  const base=name.match(/^Optimizer-(.+)-\d+$/)?.[1].replace(/(…|\.\.\.)$/,'').trim();
  if(!base)return null;
  if(!bases.has(base)){
   const others=all.filter(item=>item.name&&!item.name.startsWith('Optimizer-'));
   bases.set(base,(others.find(item=>item.name===base||combinedLabel(item)===base)??others.find(item=>combinedLabel(item).startsWith(base)))?.name??base);
  }
  return bases.get(base);
 };
 return item=>{
  const seen=new Set([item.id]);
  while(known.has(item.origin)&&!seen.has(item.origin)){item=known.get(item.origin);seen.add(item.id);}
  let name=item.name||item.id;
  for(let next;(next=based(name))&&next!==name;)name=next;
  return name;
 };
}
function combinedFamilies(found){
 const root=combinedRoots(),families=new Map();
 for(const item of combinedOrdered(found)){
  const name=root(item),key=`${item.tested===0?'rival':'own'} ${name}`;
  if(!families.has(key))families.set(key,{key,name,items:[],rival:item.tested===0});
  families.get(key).items.push(item);
 }
 return [...families.values()].sort((a,b)=>a.rival-b.rival);
}
// Groups are folded, but for the one of the chosen tactic, until folded or unfolded by hand. While something is
// searched for they are open, and what is folded then is forgotten with the search.
const combinedFolds=()=>combined.search?combined.searchFolds:combined.folds;
const combinedUnfolded=({key,items})=>combinedFolds()[key]??(!!combined.search||items.some(item=>item.id===combined.tactic));
// What is listed, line by line: the keyboard goes through the same lines. The first version of a group stands for it.
function combinedRows(){
 const named=combinedFound(),enough=named.filter(item=>combinedAt(item).matches>=combined.above),lines=[];
 let rivals=false,groups=0,folded=0;
 for(const family of combinedFamilies(enough)){
  const {items,rival,key}=family,group=items.length>1?{...family,open:combinedUnfolded(family)}:null;
  if(rival&&!rivals){rivals=true;lines.push({heading:'只作为对手出现过'});}
  if(group){groups++;folded+=!group.open;}
  lines.push({item:items[0],group,key});
  if(group?.open)for(const item of items.slice(1))lines.push({item,under:true,key});
 }
 return {lines:lines.slice(0,combined.listed),cut:lines.length>combined.listed,few:named.length-enough.length,named:named.length,groups,folded};
}
function combinedFold(key,open){combinedFolds()[key]=open;combinedKeep();combinedListDraw();}
// All groups: open if any is folded, else folded, the one of the chosen tactic too.
function combinedFoldAll(){
 const open=combinedRows().folded>0,folds=combinedFolds();
 for(const key of Object.keys(folds))delete folds[key];
 for(const family of combinedFamilies(combinedFound()))if(family.items.length>1&&combinedUnfolded(family)!==open)folds[family.key]=open;
 combinedKeep();combinedListDraw();
}
const combinedArrow=open=>`<i class="group-arrow" aria-hidden="true">${open?'▾':'▸'}</i>`;
function combinedListHtml(){
 const {lines,cut,few,named}=combinedRows(),number=value=>value.toLocaleString('en-US');
 // The figures are those of the version named; where its name is another, the group's follows.
 const items=group=>`${group.items.length} 个版本${group.name===group.items[0].name?'':'，原版：'}`;
 const rows=lines.map(({heading,group,item,under})=>{
  if(heading)return `<div class="pick-heading">${heading}</div>`;
  const chosen=item.id===combined.tactic,shape=(item.shape||[]).join(' / '),at=combinedAt(item);
  const beside=combined.level?abSigned(at.net):item.xp_range?`${abNumber(item.xp_range[0])} ～ ${abNumber(item.xp_range[1])}`:'';
  const from=!combined.level&&item.xp!=null&&item.xp_matches<item.matches?` title="势均力敌的比赛：${number(item.xp_matches)} 场"`:'';
  return `<div class="pick-row${under?' under':''}${item.id===combined.active?' active':''}" role="treeitem" aria-level="${under?2:1}"${group?` aria-expanded="${group.open}"`:''} id="pick-${esc(item.id)}" data-combined-tactic="${esc(item.id)}" aria-selected="${chosen}">
   <span class="pick-name">${group?`<button type="button" tabindex="-1" aria-hidden="true" data-combined-fold="${esc(group.key)}">${combinedArrow(group.open)}</button>`:''}<b translate="no">${combinedLabelHtml(item)}</b>${group?` <small class="pick-versions"><span>${items(group)}</span>${group.name===item.name?'':` <span translate="no">${esc(FM27I18n.label(group.name))}</span>`}</small>`:''}${combinedNotes(item)}</span><span class="pick-shape">${esc(shape)}</span><span>${number(at.matches)}</span>
   <span${from}><b>${abNumber(at.points)}</b></span><span class="muted">${beside}</span><span translate="no">${item.last?combinedDay(item.last):''}</span></div>`;
 }).join('');
 const empty=rows?'':`<p>${combined.progress||!combined.tactics?'正在读取…':named?`没有至少 ${combined.above} 场的战术`:combined.tactics.length?'没有符合的战术':'还没有已结束的比赛'}</p>`;
 return rows+empty+(cut?'<button type="button" class="pick-more" id="combined-listed" tabindex="-1">显示更多战术</button>':'')
  +(few?`<button type="button" class="pick-more" id="combined-few" tabindex="-1">${few===1?'另有 1 套战术场数较少：显示':`另有 ${few} 套战术场数较少：显示`}</button>`:'');
}
// One arrow above the list for all groups of it.
function combinedFoldButton(){
 const {groups,folded}=combinedRows(),text=folded?'展开所有版本':'折叠所有版本';
 return `<button type="button" id="combined-fold-all" aria-expanded="${!folded}" aria-label="${text}" title="${text}"${groups?'':' hidden'}>${combinedArrow(!folded)}</button>`;
}
const combinedChoosing=()=>combined.choosing||!combined.tactic;
function combinedTactics(){
 const left=Object.entries(combined.left).map(([reason,count])=>`<li><span>${combinedLeft[reason]??esc(reason)}</span> <span>${count} 场</span></li>`).join('');
 const order=(key,label)=>`<button type="button" class="sort-button" data-combined-order="${key}" aria-pressed="${combined.order===key}">${label}${combined.order===key?' <i aria-hidden="true">▾</i>':''}</button>`;
 return `<section class="card combined-tactics" data-fold-key="combined-tactics"><div class="card-head"><h3>选择战术</h3>${combined.tactic?'<button type="button" class="button small" id="combined-close">关闭</button>':''}</div><div class="card-body">
  <input type="search" id="combined-search" role="combobox" aria-expanded="true" aria-haspopup="tree" aria-controls="combined-tactic-list" aria-autocomplete="list" aria-label="查找战术" placeholder="按名称或阵型搜索" autocomplete="off" value="${esc(combined.search)}">
  <div class="pick-columns"><span>${combinedFoldButton()}${order('name','战术')}</span><span>阵型</span>${order('matches','场数')}${order('xp',combined.level?'场均实得积分':'场均估计积分')}<span>${combined.level?'场均净 xG':'95% 区间'}</span>${order('last','最近一次')}</div>
  <div class="pick-list" id="combined-tactic-list" role="tree" aria-label="战术">${combinedListHtml()}</div>
  <div class="combined-tools"><label><span>至少</span> <input type="number" id="combined-above" min="0" step="50" value="${combined.above}" aria-label="只列出至少有此场数的战术"> <span>场</span></label>
   ${combined.level||combined.tactics?.some(item=>combinedLevels.some(level=>item.levels?.[level]?.counted))?`<label><span>${combinedFields.quality}</span> <select id="combined-level"><option value="">全部</option>${combinedLevels.map(level=>`<option value="${level}"${combined.level===level?' selected':''}>${labMatchupNames[level]}</option>`).join('')}</select></label>`:''}
   <label class="combined-option"><input type="checkbox" id="combined-variants" ${combined.variants?'checked':''}> 也显示搜索只试过的版本</label>
   ${left?`<details class="combined-left tiny muted"><summary>未计入的比赛</summary><ul>${left}</ul></details>`:''}</div></div></section>`;
}
function combinedExperiments(){
 const jobs=[...combined.record.experiments].sort((a,b)=>(combinedFind(b.id)?.created??0)-(combinedFind(a.id)?.created??0));
 return `<div class="combined-jobs"><div class="combined-tools"><button type="button" class="button small" data-combined-pick="all">全选</button><button type="button" class="button small" data-combined-pick="none">全不选</button></div>
  <div class="combined-list">${jobs.map(job=>`<label><input type="checkbox" data-combined-job="${esc(job.id)}"${combined.without.has(job.id)?'':' checked'}>
   <span translate="no">${esc(combinedJob(job.id))}</span>${job.source==='test'?'<small class="tag">测试</small>':''}<small>${esc(combinedDate(job.id))}</small><small>${job.n} 场</small>${!combined.changed&&job.changed?`<small>${job.n-job.changed} 场计入</small>`:''}</label>`).join('')}</div></div>`;
}

// The record -----------------------------------------------------------------------

function combinedValue(field,value,setups){
 if(field==='quality')return labMatchupNames[value]??'按编辑内容';
 if(field==='familiarity')return value?`本方 ${esc(value.split(':')[0])}，对手 ${esc(value.split(':')[1])}`:'未设置';
 if(field==='importance')return value?esc(value):'由引擎计算';
 if(field==='source')return value==='test'?'测试比赛':'自己的实验';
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
  <td class="ab-first"><b>${abNumber(item.xp)}</b></td><td>${bounds(item.xp_range,abNumber)}</td>
  <td class="ab-first ab-delta ${tone}">${abSigned(item.net)}</td><td>${bounds(item.net_range,abSigned)}</td>
  <td class="ab-first">${abNumber(item.points)}</td><td>${abNumber(item.xg)}</td><td>${abNumber(item.xga)}</td>`;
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
 const jobs=combined.record.experiments,ticked=jobs.filter(job=>!combined.without.has(job.id)).length;
 return `<div class="combined-tools combined-filters"><button type="button" class="button small" id="combined-jobs" aria-expanded="${combined.jobsShown}">已计入的实验：${ticked} / ${jobs.length} <i aria-hidden="true">${combined.jobsShown?'▴':'▾'}</i></button>${circumstances.map(({field,values})=>`<label>${combinedFields[field]}
   <select data-combined-where="${field}"><option value="*">全部</option>${values.map(({value})=>
   `<option value="${esc(value)}"${combined.record.where[field]===value?' selected':''}>${combinedValue(field,value)}</option>`).join('')}</select></label>`).join('')}
  <label>每个对手的最少场数 <input type="number" id="combined-minimum" min="0" step="1" value="${combined.minimum||''}" placeholder="0"></label>
  ${changed?`<label class="combined-option"><input type="checkbox" id="combined-changed"${combined.changed?' checked':''}> 也计入对搜索只试过的版本的 ${changed} 场比赛</label>`:''}
  <label class="combined-option"><input type="checkbox" id="combined-tests"${combined.tests?' checked':''}> 计入测试比赛</label></div>${combined.jobsShown?combinedExperiments():''}`;
}
function combinedRecord(){
 const record=combined.record;
 // Until the server has answered, the card already names the tactic.
 if(!record)return combined.tactic&&!combined.error?`<section class="card combined-result" data-fold-key="combined-result"><div class="card-head"><h3><span translate="no">${combinedLabelHtml(combined.tactics?.find(item=>item.id===combined.tactic)??{id:'',name:'…'})}</span></h3></div><p class="tiny muted ab-note">正在读取…</p></section>`:'';
 const {rows,total,hidden}=record,sorted=combinedSorted();
 const notes=[
  total?.mix.some(({field,values})=>field==='quality'&&values.some(({value})=>value!=='even'))?'估计积分只来自势均力敌的比赛。展开合计可查看优势和劣势时的数据。':'',
  hidden.tactics?`已隐藏 ${hidden.tactics} 套少于 ${combined.minimum} 场的对手战术（${hidden.matches} 场），合计不含它们。`:'',
  record.duplicates?`${record.duplicates} 场在多个实验中重复，只计一次。`:'',
  record.conflicts?`${record.conflicts} 份记录属于同一场比赛但结果不同，全部不计。`:''].filter(Boolean);
 const header=([key,label])=>sortHeader(key,label,combinedGroups.has(key)?'class="ab-first"':'',combined.sort,'combined-sort');
 return `<section class="card ab-report combined-result" data-fold-key="combined-result"><div class="card-head"><h3><span translate="no">${combinedLabelHtml(record)}</span></h3>${combinedChoosing()?'':'<button type="button" class="button small" id="combined-choose">换一套战术</button>'}<span class="tiny muted">对每套战术的战绩</span><button type="button" class="button small" id="combined-export"${rows.length?'':' disabled'}>导出表格 CSV</button></div>
  ${combinedFilters()}
  ${total?`<div class="table-scroll"><table class="ab-table tactic-table combined-table"><thead><tr>${header(['name','对手战术'])}${combinedColumns.map(header).join('')}</tr></thead><tbody>
   ${sorted.slice(0,combined.limit).map(row=>combinedRow(row.id,`<span translate="no">${combinedLabelHtml(row)}</span>${row.itself?' <span class="tag">同一战术</span>':''}`,combinedNotes(row),row)).join('')}
   ${combinedRow('total',`合计：表中 ${rows.length} 套战术`,combinedMix(total),total,true)}</tbody></table></div>
   ${rows.length>combined.limit?`<p class="ab-note"><button type="button" class="button small" id="combined-more">再显示 ${Math.min(200,rows.length-combined.limit)} 套</button></p>`:''}`
   :`<p class="tiny muted ab-note">${record.chosen.length?'没有符合筛选条件的比赛':'没有勾选实验'}</p>`}
  ${notes.map(note=>`<p class="tiny muted ab-note">${note}</p>`).join('')}</section>`;
}
function combinedStatus(){
 if(combined.error)return `<div class="results-error" role="alert">${esc(combined.error)}</div>`;
 const progress=combined.progress;
 return progress?`<div class="notice" role="status"><span>${progress.unit==='ranges'?'正在计算 95% 区间':`正在读取实验：${Math.min(progress.done+1,progress.total)} / ${progress.total}`}</span>${progress.match?` · <span>${Math.floor(100*progress.match/progress.matches)}%</span>`:''}</div>`:'';
}
const combinedView=()=>`<div id="combined-view" class="combined-view">${combinedStatus()}${combinedChoosing()?combinedTactics():''}${combinedRecord()}</div>`;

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
function showExperiment(){if(view==='results'&&historyList.shown)historyLeave();view='results';combined.shown=historyList.shown=false;combinedKeep();}
// Asks for the record, and for the list of tactics where that can have changed. While the server is
// still reading experiments, asks again.
async function combinedLoad(focus,{list=false,have}={}){
 combinedKeep();
 const turn=++combined.turn,jobs=combined.record?.id===combined.tactic?combined.record.experiments:null;
 combined.error='';
 try{
  const data=await api('/api/combined',{list,variants:combined.variants,tests:combined.tests,have,tactic:combined.tactic||null,
   ids:combined.without.size?(jobs??history).map(job=>job.id).filter(id=>!combined.without.has(id)):null,
   changed:combined.changed,minimum:combined.minimum,where:combined.where,open:[...combined.open]});
  if(turn!==combined.turn)return;
  if(data.tactics){
   combined.tactics=data.tactics;combined.left=data.left;
   // The tactic of the last session can be gone with its experiments.
   if(!data.preparing&&!data.record)combined.tactic='';
  }
  if(data.ready!=null){combined.ready=data.stamp??data.ready;combined.record=data.record??null;combined.where=data.record?.where??{};}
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
 const header=['对手战术','场数','胜','平','负','场均估计积分','95% 下限','95% 上限','场均净 xG','95% 下限','95% 上限','场均实得积分','95% 下限','95% 上限','xG','对手 xG'].map(text=>FM27I18n.translate(text));
 const line=(name,item)=>[name,item.n,item.won,item.drawn,item.lost,item.xp,...item.xp_range??['',''],item.net,...item.net_range??['',''],item.points,...item.points_range??['',''],item.xg,item.xga];
 return '\ufeff'+[header,...combinedSorted().map(row=>line(combinedLabel(row),row)),line(FM27I18n.translate(`合计：表中 ${rows.length} 套战术`),total)]
  .map(row=>row.map(quote).join(',')).join('\r\n');
}
function combinedPick(id){
 combined.choosing=false;combined.active='';combined.search='';
 if(id===combined.tactic)return combinedDraw('#combined-choose');
 // Another tactic has other experiments and other circumstances.
 combined.tactic=id;combined.without.clear();combined.where={};combined.open.clear();combined.limit=200;combined.record=null;
 combinedDraw();combinedLoad('#combined-choose');
}
// Redraws the list alone: the field above it keeps the keyboard.
function combinedListDraw(){
 const list=$('#combined-tactic-list');
 list.innerHTML=combinedListHtml();
 $('#combined-fold-all').outerHTML=combinedFoldButton();$('#combined-fold-all').onclick=combinedFoldAll;
 const active=combined.active?document.getElementById('pick-'+combined.active):null;
 active?$('#combined-search').setAttribute('aria-activedescendant',active.id):$('#combined-search').removeAttribute('aria-activedescendant');
 active?.scrollIntoView({block:'nearest'});
}
function combinedKey(event){
 const lines=combinedRows().lines.filter(line=>line.item),rows=lines.map(line=>line.item.id),at=rows.indexOf(combined.active);
 // Left and right belong to the text while it is being typed, to the list once up or down was pressed.
 if(['ArrowLeft','ArrowRight'].includes(event.key)&&at>=0&&(combined.walked||!combined.search)){
  const open=event.key==='ArrowRight',{key,group,under}=lines[at];
  if(!group&&!under)return;
  event.preventDefault();
  if(under&&open||group?.open===open)return;
  // From a version, left folds its group and goes to the line that stands for it.
  if(under)combined.active=lines.find(line=>line.key===key).item.id;
  return combinedFold(key,open);
 }
 const to={ArrowDown:at+1,ArrowUp:at<0?rows.length-1:at-1,PageDown:at+8,PageUp:at-8}[event.key];
 if(to!==undefined&&rows.length){event.preventDefault();combined.walked=true;combined.active=rows[Math.max(0,Math.min(rows.length-1,to))];combinedListDraw();}
 else if(event.key==='Enter'&&rows.length){event.preventDefault();combinedPick(at<0?rows[0]:combined.active);}
 else if(event.key==='Escape'&&(combined.search||combined.tactic)){
  event.preventDefault();
  if(combined.search){combined.search=event.target.value='';combined.searchFolds={};combined.active='';combinedListDraw();}
  else combinedClose();
 }
}
function combinedClose(){combined.choosing=false;combined.active='';combinedDraw('#combined-choose');}
function combinedChooseBind(){
 const on=(name,event,run)=>{const element=$(name);if(element)element[event]=run;};
 on('#combined-choose','onclick',()=>{combined.choosing=true;combined.walked=false;
  // Where its group is folded, the line that stands for it.
  const {lines}=combinedRows(),family=combinedFamilies(combinedFound()).find(({items})=>items.some(item=>item.id===combined.tactic));
  combined.active=(lines.find(line=>line.item?.id===combined.tactic)??lines.find(line=>line.item&&line.key===family?.key))?.item.id??'';combinedDraw('#combined-search');combinedListDraw();});
 if(!$('#combined-tactic-list'))return;
 const narrow=(name,set)=>$(name).oninput=event=>{set(event.target.value);combined.listed=200;combinedKeep();combinedListDraw();};
 // The first hit is the one Enter takes.
 narrow('#combined-search',value=>{combined.search=value;combined.searchFolds={};combined.walked=false;combined.active=value&&combinedRows().lines.find(line=>line.item)?.item.id||'';});
 narrow('#combined-above',value=>combined.above=Math.max(0,Math.floor(+value||0)));
 $('#combined-search').onkeydown=combinedKey;
 on('#combined-close','onclick',combinedClose);on('#combined-fold-all','onclick',combinedFoldAll);
 on('#combined-level','onchange',event=>{combined.level=event.target.value;combined.active='';combinedKeep();combinedDraw('#combined-level');});
 $('#combined-variants').onchange=event=>{combined.variants=event.target.checked;combinedLoad('#combined-variants',{list:true});};
 $$('[data-combined-order]').forEach(button=>button.onclick=()=>{combined.order=button.dataset.combinedOrder;combinedKeep();$('#combined-tactic-list').scrollTop=0;combinedDraw(`[data-combined-order="${combined.order}"]`);});
 $('#combined-tactic-list').onclick=event=>{
  const row=event.target.closest('[data-combined-tactic]'),fold=event.target.closest('[data-combined-fold],.pick-versions');
  if(fold)combinedFold(row.querySelector('[data-combined-fold]').dataset.combinedFold,row.getAttribute('aria-expanded')!=='true');
  else if(row)return combinedPick(row.dataset.combinedTactic);
  else if(event.target.closest('#combined-few')){combined.above=0;$('#combined-above').value=0;combinedKeep();}
  else if(event.target.closest('#combined-listed'))combined.listed+=200;
  else return;
  combinedListDraw();$('#combined-search').focus({preventScroll:true});
 };
}
function combinedBind(){
 $$('[data-results-tab]').forEach(button=>button.onclick=()=>showResultsTab(button.dataset.resultsTab));
 if(!$('#combined-view'))return;
 if(!combined.tactics&&!combined.turn)combinedLoad('',{list:true});
 combinedChooseBind();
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
 on('#combined-jobs','onclick',()=>{combined.jobsShown=!combined.jobsShown;combinedDraw('#combined-jobs');});
 on('#combined-tests','onchange',event=>{combined.tests=event.target.checked;combinedLoad('#combined-tests',{list:true});});
 on('#combined-minimum','onchange',event=>{combined.minimum=Math.max(0,Math.floor(+event.target.value||0));combinedLoad('#combined-minimum');});
 on('#combined-changed','onchange',event=>{combined.changed=event.target.checked;combined.limit=200;combinedLoad('#combined-changed');});
 on('#combined-more','onclick',()=>{combined.limit+=200;combinedDraw(combined.record.rows.length>combined.limit?'#combined-more':'');});
 on('#combined-export','onclick',()=>downloadFile('fm27-tactic-record.csv',combinedCsv(),'text/csv;charset=utf-8'));
}

// One tab of the results page is shown; each keeps its own state.
function showResultsTab(tab){
 const from=historyList.shown;
 combined.shown=tab==='combined';historyList.shown=tab==='history';
 if(from&&!historyList.shown)historyLeave();
 render();
 $(`[data-results-tab="${tab}"]`)?.focus({preventScroll:true});
 combinedKeep();
 if(combined.shown)combinedLoad('',{list:true});
 if(historyList.shown)historyReturn();
}
const combinedResultsPrevious=resultsView;
resultsView=function(){
 const tabs=[['history','历史实验',historyList.shown],['one','单个实验',!combined.shown&&!historyList.shown],['combined','战术战绩',combined.shown]].map(([key,label,on])=>
  `<button type="button" role="tab" data-results-tab="${key}" aria-selected="${on}">${label}</button>`).join('');
 return `<div class="result-tabs"><div role="tablist">${tabs}</div></div>`+(historyList.shown?historyView():combined.shown?combinedView():combinedResultsPrevious());
};
const combinedBindPrevious=bind;
bind=function(){
 combinedBindPrevious();
 if(view==='results')combinedBind();
};
