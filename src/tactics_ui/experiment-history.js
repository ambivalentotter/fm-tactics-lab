'use strict';

// Results page, tab "Experiment history": every experiment on one line, by day, the newest first; the searches
// and the final round of one "Find best tactic" for several tactics are one line that unfolds. Filters, ticks,
// open lines and the place in the list stay while an experiment is looked at.
const historyList={shown:false,search:'',kind:'',state:'',ticked:new Set(),hidden:new Set(),open:new Set(),folded:new Set(),last:'',anchor:'',scroll:0,days:new Map()};
const historyKinds={single:'单套战术',ab:'两套战术',compare:'战术比较',best:'寻找最佳战术',lab:'实验室',opponents:'存档对手',season:'赛季模拟',setpiece:'定位球'};
const historyStates={playing:'进行中',complete:'已完成',paused:'已暂停',ended:'未完成',error:'失败',hidden:'已隐藏'};
try{
 const {hidden=[],open=[]}=JSON.parse(localStorage.getItem('fm27-hidden-experiments')||'{}');
 historyList.hidden=new Set(hidden);historyList.open=new Set(open);
 Object.assign(historyList,JSON.parse(sessionStorage.getItem('fm27-history')||'{}'));
 historyList.shown=sessionStorage.getItem('fm27-results-tab')==='history';
}catch(_){}
function historyKeep(){
 try{
  const {search,kind,state,last}=historyList;
  sessionStorage.setItem('fm27-history',JSON.stringify({search,kind,state,last}));
  // Experiments that are gone are forgotten here as well.
  localStorage.setItem('fm27-hidden-experiments',JSON.stringify({hidden:[...historyList.hidden].filter(id=>history.some(job=>job.id===id)),
   open:[...historyList.open].filter(id=>history.some(job=>id==='series '+job.series?.id))}));
 }catch(_){}
}
function historyKind(job){
 const screen=job.tactical_screen?.kind;
 return {season:'season',setpiece_episode:'setpiece',save_opponents:'opponents',attribute_screen:'lab',tactical_screen:['best','compare'].includes(screen)?screen:'lab'}[job.experiment_type]
  ??(isComparison(job)?'ab':'single');
}
const historyBusy=job=>['queued','running'].includes(job.status);
const historyState=job=>historyBusy(job)?'playing':{complete:'complete',paused:'paused',error:'error'}[job.status]??'ended';
const historyPlain=job=>!historyBusy(job)&&job.status!=='paused';

// The result in a few words: [text, 'up' | 'down' | '']. Estimated points wherever the experiment has them.
function historyResult(job){
 const state={queued:'等待中',running:'正在比赛',paused:'已暂停',cancelled:'已取消',interrupted:'已中断',error:'失败'}[job.status];
 if(state)return [state,job.status==='error'?'down':''];
 const table=job.tactical_report,kind=historyKind(job);
 if(kind==='ab'){
  if(job.points_gap){
   const [value,low,high]=job.points_gap,tone=abTone([low,high]);
   return [`${{up:'B 更好',down:'B 更差'}[tone]??'没有明确差别'} ${abSigned(value)} 分`,tone];
  }
  const {A,B}=job.metrics||{};
  return [A&&B?`实得积分 A ${abNumber(A.points)}，B ${abNumber(B.points)}`:'',''];
 }
 // The name of the leading tactic is not a text of the app: historyResultHtml adds it.
 if(kind==='compare')return [table?.leader==null?'':'第一：',''];
 if(kind==='best'){
  const proof=table?.again?.gain!=null?table.again:table?.proof;
  if(table?.result?.verdict==='none')return ['没有找到更好的战术',''];
  // A verdict by xG of an earlier version has no figure in points.
  if(proof?.gain!=null)return [`${{better:'更好',worse:'更差',unclear:'未能证实'}[proof.verdict]}${proof.won?` ${abSigned(proof.gain)} 分`:''}`,{better:'up',worse:'down'}[proof.verdict]??''];
  return ['',''];
 }
 if(kind==='season'){const points=job.season_report?.kinds?.S?.points;return [points?`平均每赛季 ${points.mean.toFixed(1)} 分`:'',''];}
 if(kind==='lab'){
  const found=table?.options?.filter(option=>option.retest?.state==='real').length;
  return [found==null?'':found?`${found} / ${job.tactical_screen.options.length} 项有真实作用`:'没有证实任何选项',''];
 }
 if(kind==='setpiece')return [job.metrics?.B?.goals_per_100!=null?`每 100 次进 ${job.metrics.B.goals_per_100.toFixed(1)} 球`:'',''];
 const known=resultFilters.index?.[job.id];
 if(known?.xp!=null)return [`估计积分 ${abNumber(known.xp)}${known.net==null?'':` · 净 xG ${abSigned(known.net)}`}`,''];
 // Against stronger or weaker teams there is no estimate.
 return [job.metrics?.B?`实得积分 ${abNumber(job.metrics.B.points)}${known?.net==null?'':` · 净 xG ${abSigned(known.net)}`}`:'',''];
}
function historyTactics(job){
 const names=job.series?.tactic?[job.series.tactic]:job.tactical_screen?.compare!=null?job.tactical_screen.tactics.map(tactic=>tactic.name)
  :Object.values(job.tactic_snapshots||{}).map(snapshot=>snapshot.name);
 return [...new Set(names.filter(Boolean))];
}
const historyName=job=>FM27I18n.label(job.name)||job.id;
// The tactics, where the name of the experiment does not say them.
function historyDetail(job){
 const name=historyName(job),names=historyTactics(job).map(tactic=>FM27I18n.label(tactic)).filter(tactic=>!name.includes(tactic.slice(0,40).trim()));
 return names.slice(0,3).join(', ')+(names.length>3?` +${names.length-3}`:'');
}
function historyText(job){
 const known=resultFilters.index?.[job.id];
 return [job.name,job.old_name,historyName(job),job.id,...historyTactics(job),...(known?.tactics||[]).map(([,name])=>name),...known?.opponents||[]].join(' ').toLocaleLowerCase();
}
function historyFound(){
 const words=historyList.search.toLocaleLowerCase().split(/\s+/).filter(Boolean);
 return history.filter(job=>{
  if((historyList.state==='hidden')!==historyList.hidden.has(job.id)||historyList.kind&&historyKind(job)!==historyList.kind
   ||historyList.state&&historyList.state!=='hidden'&&historyState(job)!==historyList.state||!resultExperimentShown(job))return false;
  if(!words.length)return true;
  const text=historyText(job);
  return words.every(word=>text.includes(word));
 });
}
// Days from the newest, each with its lines: one experiment, or a series with its experiments in playing order.
function historyDays(found){
 const days=new Map(),series=new Map();
 for(const job of [...found].sort((a,b)=>b.created-a.created)){
  const id=job.series?.id;
  if(id&&series.has(id)){series.get(id).jobs.unshift(job);continue;}
  const line={id:id?'series '+id:job.id,jobs:[job],series:!!id};
  if(id)series.set(id,line);
  const day=new Date(job.created*1000).toDateString();
  if(!days.has(day))days.set(day,[]);
  days.get(day).push(line);
 }
 return days;
}

// Drawing. The texts are translated here, each once: the page's own translation would go through every line.
const historyWords=new Map();
function historyWord(text){
 if(FM27I18n.language!=='en'||!text)return text;
 if(!historyWords.has(text))historyWords.set(text,FM27I18n.translate(text));
 return historyWords.get(text);
}
const historyTime=job=>new Date(job.created*1000).toLocaleTimeString(FM27I18n.language,{hour:'2-digit',minute:'2-digit'});
const historyCount=value=>value.toLocaleString('en-US');
function historyResultHtml(job){
 const [text,tone]=historyResult(job),leads=job.status==='complete'&&historyKind(job)==='compare'&&text;
 const shown=historyWord(text)+(leads?(FM27I18n.language==='en'?' ':'')+FM27I18n.label(job.tactical_screen.tactics[job.tactical_report.leader].name):'');
 return `<span class="history-result ${tone}" title="${esc(shown)}">${esc(shown)}</span>`;
}
function historyRow(job,under=false){
 const name=historyName(job),detail=historyDetail(job);
 return `<div class="history-row${under?' under':''}${job.id===historyList.last?' last':''}"><input type="checkbox" data-history-tick="${esc(job.id)}"${historyList.ticked.has(job.id)?' checked':''} aria-label="${esc(name)}">
  <button type="button" class="history-name" data-history-open="${esc(job.id)}" title="${esc([name,detail].filter(Boolean).join(' · '))}"><b>${esc(name)}</b>${detail?` <small>${esc(detail)}</small>`:''}</button>
  <span class="history-kind">${historyWord(historyKinds[historyKind(job)])}</span>${historyResultHtml(job)}
  <span class="history-count">${job.status==='complete'?historyCount(job.completed):esc(historyWord(jobProgress(job)))}</span><time>${historyTime(job)}</time></div>`;
}
// While something is searched for, series are open, and what is folded then is forgotten with the search.
const historyUnfolded=id=>historyList.search?!historyList.folded.has(id):historyList.open.has(id);
function historyUnfold(id,open){
 const [set,into]=historyList.search?[historyList.folded,!open]:[historyList.open,open];
 into?set.add(id):set.delete(id);
 historyKeep();historyDraw();
}
function historySeries({id,jobs}){
 const open=historyUnfolded(id);
 const searches=jobs.filter(job=>!job.series.last),last=jobs.find(job=>job.series.last),playing=jobs.find(historyBusy);
 const better=searches.filter(job=>historyResult(job)[1]==='up').length;
 const result=playing?historyResultHtml(playing):last?.status==='complete'?historyResultHtml(last)
  :`<span class="history-result">${historyWord(`${better} / ${searches.length} 套已改进`)}</span>`;
 const names=searches.map(job=>FM27I18n.label(job.series.tactic)).join(', ');
 return `<div class="history-row"><input type="checkbox" data-history-tick="${esc(id)}"${jobs.every(job=>historyList.ticked.has(job.id))?' checked':''} aria-label="${esc(names)}">
  <button type="button" class="history-name" data-history-unfold="${esc(id)}" aria-expanded="${open}" title="${esc(names)}">${combinedArrow(open)}<b>${historyWord(`寻找最佳战术：${jobs[0].series.count} 套战术`)}</b> <small>${esc(names)}</small></button>
  <span class="history-kind">${historyWord(historyKinds.best)}</span>${result}<span class="history-count">${historyCount(jobs.reduce((sum,job)=>sum+job.completed,0))}</span><time>${historyTime(jobs.at(-1))}</time></div>`
  +(open?jobs.map(job=>historyRow(job,true)).join(''):'');
}
function historyDayName(day){
 const date=new Date(day),today=new Date(),ago=Math.round((new Date(today.toDateString())-date)/864e5);
 const text=date.toLocaleDateString(FM27I18n.language,{weekday:'long',day:'numeric',month:'long',...(date.getFullYear()===today.getFullYear()?{}:{year:'numeric'})});
 return ago===0||ago===1?`${historyWord(ago?'昨天':'今天')} · ${text}`:text;
}
function historyDay(day,lines){
 const jobs=lines.flatMap(line=>line.jobs),name=esc(historyDayName(day));
 return `<div class="history-day"><input type="checkbox" data-history-tick="day ${esc(day)}"${jobs.every(job=>historyList.ticked.has(job.id))?' checked':''} aria-label="${name}"><h3>${name}</h3></div>`
  +lines.map(line=>line.series?historySeries(line):historyRow(line.jobs[0])).join('');
}
// Two finished experiments of one tactic each can be set against each other on the later one's page.
function historyPair(ticked){
 if(ticked.length!==2||ticked.some(isComparison))return null;
 const [later,earlier]=[...ticked].sort((a,b)=>b.created-a.created);
 return historyBaseline(later,[earlier],earlier.id)?[later,earlier]:null;
}
const historyNarrowed=()=>!!(historyList.search||historyList.kind||historyList.state)||resultFiltering();
function historyBar(found){
 const ticked=history.filter(job=>historyList.ticked.has(job.id));
 if(!ticked.length)return `<span>${historyNarrowed()?`找到 ${found.length} / ${history.length} 个实验`:`${found.length} 个实验`}</span>${historyNarrowed()?'<button type="button" class="button small" data-history-clear>清除筛选</button>':''}`;
 const matches=historyCount(ticked.reduce((sum,job)=>sum+job.completed,0));
 return `<b>已选 ${ticked.length} 个实验 · ${matches} 场</b>
  ${historyPair(ticked)?'<button type="button" class="button small" data-history-act="compare">对照这两个实验</button>':''}
  <button type="button" class="button small" data-history-act="hide">${ticked.every(job=>historyList.hidden.has(job.id))?'重新显示在列表中':'从列表中隐藏'}</button>
  <button type="button" class="button small" data-history-act="delete"${ticked.some(historyPlain)?'':' disabled'}>删除…</button>
  <button type="button" class="button small" data-history-act="none">取消选择</button>`;
}
function historyMenus(){
 const menu=(name,title,all,labels,read)=>{
  const counts={};
  for(const job of history){const key=read(job);counts[key]=(counts[key]||0)+1;}
  return `<select data-history-menu="${name}" aria-label="${title}"><option value="">${all}</option>${Object.entries(labels).filter(([key])=>counts[key]||historyList[name]===key)
   .map(([key,label])=>`<option value="${key}"${historyList[name]===key?' selected':''}>${label} (${counts[key]||0})</option>`).join('')}</select>`;
 };
 return menu('kind','实验类型','全部类型',historyKinds,historyKind)+menu('state','状态','全部状态',historyStates,job=>historyList.hidden.has(job.id)?'hidden':historyState(job));
}
function historyView(){
 if(!history.length)return '<div class="empty"><div class="symbol">↗</div><h2>还没有实验</h2><p>在底部选择场数，然后运行比赛。</p></div>';
 return `<section id="history-view" class="history-view"><div class="history-filters"><input type="search" id="history-search" aria-label="查找实验" placeholder="按名称、战术或对手搜索" value="${esc(historyList.search)}"><span id="history-menus">${historyMenus()}</span><div data-result-filters></div></div>
  <div class="history-bar" id="history-bar" role="status"></div><div class="history-list card" id="history-list" translate="no"></div></section>`;
}
// Draws the days that changed since the last time and leaves the others, so that a running experiment or a tick costs little.
function historyDraw(){
 const list=$('#history-list');
 if(!list)return;
 const found=historyFound(),days=historyDays(found),focus=list.contains(document.activeElement)?{...document.activeElement.dataset}:null;
 for(const element of [...list.children])if(!days.has(element.dataset.day))element.remove();
 let place=list.firstElementChild;
 for(const [day,lines] of days){
  const html=historyDay(day,lines);
  let element=place;
  if(element?.dataset.day===day)place=place.nextElementSibling;
  else{
   element=document.createElement('div');element.dataset.day=day;element.className='history-block';
   list.insertBefore(element,place);historyList.days.delete(day);
  }
  if(historyList.days.get(day)===html)continue;
  element.innerHTML=html;historyList.days.set(day,html);
  element.style.containIntrinsicBlockSize=`auto ${element.childElementCount*33+10}px`;
  for(const line of lines)if(line.series){
   const some=line.jobs.filter(job=>historyList.ticked.has(job.id)).length;
   if(some&&some<line.jobs.length)[...element.querySelectorAll('input')].find(box=>box.dataset.historyTick===line.id).indeterminate=true;
  }
 }
 if(!days.size)list.innerHTML=`<p>${esc(historyWord('没有符合的实验'))}</p>`;
 const bar=historyBar(found),element=$('#history-bar');
 if(historyList.bar!==bar||!element.childElementCount){element.innerHTML=bar;historyList.bar=bar;}
 if(focus&&!list.contains(document.activeElement))for(const name of ['historyTick','historyOpen','historyUnfold'])
  if(focus[name])[...list.querySelectorAll('input,button')].find(item=>item.dataset[name]===focus[name])?.focus({preventScroll:true});
}
function historyRefresh(){if(historyList.shown&&view==='results')historyDraw();}
const historyLeave=()=>{historyList.scroll=window.scrollY;};
const historyReturn=()=>window.scrollTo(0,historyList.scroll);

async function historyOpen(id){
 historyList.last=id;historyKeep();
 showResultsTab('one');
 window.scrollTo(0,0);
 await openJob(id);
}
// The experiments a tick stands for: one, a series or a day, as far as they are listed.
function historyMeant(key){
 const days=historyDays(historyFound());
 if(key.startsWith('day '))return days.get(key.slice(4)).flatMap(line=>line.jobs);
 return [...days.values()].flat().flatMap(line=>line.id===key?line.jobs:line.jobs.filter(job=>job.id===key));
}
// With Shift, every line from the last tick to this one.
function historyTick(key,on,range){
 const order=[...$('#history-list').querySelectorAll('[data-history-tick]')].map(box=>box.dataset.historyTick).filter(item=>!item.startsWith('day '));
 const from=order.indexOf(historyList.anchor),to=order.indexOf(key);
 const keys=range&&from>=0&&to>=0?order.slice(Math.min(from,to),Math.max(from,to)+1):[key];
 for(const job of keys.flatMap(historyMeant))on?historyList.ticked.add(job.id):historyList.ticked.delete(job.id);
 historyList.anchor=key;historyDraw();
}
function historyChanged(){historyKeep();$('#history-menus').innerHTML=historyMenus();historyDraw();}
async function historyDelete(jobs,button){
 const matches=historyCount(jobs.reduce((sum,job)=>sum+job.completed,0));
 if(!confirm(jobs.length===1?`永久删除「${historyName(jobs[0])}」及其本地结果和日志？`:`永久删除 ${jobs.length} 个实验（${matches} 场比赛）及其本地结果和日志？`))return;
 $('#history-bar').querySelectorAll('button').forEach(item=>item.disabled=true);
 const gone=[];let problem='';
 for(const job of jobs){
  button.textContent=`正在删除 ${gone.length+1} / ${jobs.length}`;
  try{await api('/api/jobs/delete',{id:job.id});gone.push(job.id);}catch(error){problem=error.message;break;}
 }
 for(const id of gone){historyList.ticked.delete(id);historyList.hidden.delete(id);}
 experimentsGone(gone);
 historyList.bar='';render();
 toast(problem||(gone.length===1?'实验已删除':`已删除 ${gone.length} 个实验`));
}
function historyAct(act,button){
 const ticked=history.filter(job=>historyList.ticked.has(job.id));
 if(act==='compare'){const [later,earlier]=historyPair(ticked);historyBaselines.set(later.id,earlier.id);return historyOpen(later.id);}
 // One that is playing, waiting or paused is left out: it has to be ended first.
 if(act==='delete')return historyDelete(ticked.filter(historyPlain),button);
 if(act==='hide'){
  const back=ticked.every(job=>historyList.hidden.has(job.id));
  for(const {id} of ticked)back?historyList.hidden.delete(id):historyList.hidden.add(id);
  toast(back?'实验已重新显示在列表中':'实验已隐藏，比赛仍计入战术战绩');
 }
 historyList.ticked.clear();historyChanged();
}
function historyBind(){
 const list=$('#history-list');
 if(!list)return;
 historyList.days.clear();historyList.bar='';historyDraw();
 const changed=()=>{historyList.anchor='';historyKeep();historyDraw();};
 $('#history-search').oninput=event=>{historyList.search=event.target.value.trim();historyList.folded.clear();changed();};
 $('#history-search').onkeydown=event=>{if(event.key==='ArrowDown'){event.preventDefault();list.querySelector('.history-name')?.focus();}};
 $('#history-menus').onchange=event=>{historyList[event.target.dataset.historyMenu]=event.target.value;changed();};
 resultFilterBind($('#history-view [data-result-filters]'),changed);
 $('#history-bar').onclick=event=>{
  const act=event.target.closest('[data-history-act]');
  if(act)return historyAct(act.dataset.historyAct,act);
  if(!event.target.closest('[data-history-clear]'))return;
  Object.assign(historyList,{search:'',kind:'',state:''});resultFilters.tactics=[];resultFilters.opponents=[];
  historyKeep();render();$('#history-search').focus();
 };
 list.onclick=event=>{
  const part=event.target.closest('button,input')?.dataset;
  if(part?.historyTick)historyTick(part.historyTick,event.target.checked,event.shiftKey);
  else if(part?.historyOpen)historyOpen(part.historyOpen);
  else if(part?.historyUnfold)historyUnfold(part.historyUnfold,!historyUnfolded(part.historyUnfold));
 };
 // Up and down go from name to name, left and right fold and unfold a series, Enter opens.
 list.onkeydown=event=>{
  const step={ArrowDown:1,ArrowUp:-1}[event.key],names=[...list.querySelectorAll('.history-name')],at=names.indexOf(document.activeElement);
  if(['ArrowLeft','ArrowRight'].includes(event.key)&&at>=0){
   const open=event.key==='ArrowRight';
   let head=at;
   // From an experiment of a series, left folds the series and goes to its line.
   if(!open&&names[at].closest('.under'))while(!names[head].dataset.historyUnfold)head--;
   const id=names[head].dataset.historyUnfold;
   if(!id)return;
   event.preventDefault();names[head].focus({preventScroll:true});
   if(historyUnfolded(id)!==open)historyUnfold(id,open);
   return;
  }
  if(!step||at<0)return;
  event.preventDefault();
  at+step<0?$('#history-search').focus():names[at+step]?.focus();
 };
}
const historyBindPrevious=bind;
bind=function(){historyBindPrevious();if(view==='results'&&historyList.shown)historyBind();};
