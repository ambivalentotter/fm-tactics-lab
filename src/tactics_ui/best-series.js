'use strict';
// Find best tactic for the ticked tactics of the list: what each of them may change, and how far they are.
const seriesMost=8,seriesFinal={2500:500,5000:1000,10000:2000},seriesKey='fm27-best-series';
const seriesPitchLines='<div class="pitch-lines"><div class="halfway"></div><div class="centre-circle"></div><div class="box top"></div><div class="box bottom"></div><div class="six-yard top"></div><div class="six-yard bottom"></div></div>';
// Searches and labs play at home only unless chosen otherwise: fewer matches show an effect. away is the one choice for
// all of them, apart from the venue of the runs and comparisons.
let seriesShared={budget:5000,qualities:['even'],away:false,final:true,same:true};
try{seriesShared={...seriesShared,...JSON.parse(localStorage.getItem(seriesKey)||'{}')};}catch(_){}
const keepSeriesShared=()=>localStorage.setItem(seriesKey,JSON.stringify(seriesShared));
function keepSearchAway(away){seriesShared.away=away;keepSeriesShared();}
// What each tactic may change, by its row in the list; kept while the page is open.
const seriesChoices=new Map();
function seriesChoice(row){
 const mark=tacticSignature(row.tactic),kept=seriesChoices.get(row.id);
 if(kept?.mark===mark)return kept;
 const fresh={mark,phases:[0,1],kinds:['role'],players:new Set(Array.from({length:11},(_,slot)=>slot)),places:[new Map(),new Map()]};
 seriesChoices.set(row.id,fresh);
 return fresh;
}
const seriesMovers=choice=>[...choice.players].filter(Boolean).sort((a,b)=>a-b);
// A place is free, or held by a teammate who may move away.
function seriesAllowed(row,choice,phase,slot,id){
 const held=row.tactic.phases[phase].findIndex(cell=>cell.position===id);
 return id!=='GK'&&held!==slot&&(held<0||choice.players.has(held));
}
// Ticks that are no longer possible stay remembered, but are neither shown nor sent.
const seriesTicked=(row,choice,phase,slot)=>[...choice.places[phase].get(slot)||[]].filter(id=>seriesAllowed(row,choice,phase,slot,id));
const seriesPlaces=(row,choice)=>choice.phases.reduce((sum,phase)=>sum+seriesMovers(choice).reduce((count,slot)=>count+seriesTicked(row,choice,phase,slot).length,0),0);
const seriesPerPlayer=choice=>choice.kinds.some(kind=>kind!=='team');
// The same choice for another tactic, by position and not by shirt number. Players at a position the first tactic does not have keep theirs.
function seriesCopy(from,to){
 const source=seriesChoice(from),target=seriesChoice(to),lead=source.phases[0];
 target.phases=[...source.phases];target.kinds=[...source.kinds];
 const slotAt=(row,phase,id)=>row.tactic.phases[phase].findIndex(cell=>cell.position===id);
 to.tactic.phases[lead].forEach((cell,slot)=>{
  const same=slotAt(from,lead,cell.position);
  if(same>=0)source.players.has(same)?target.players.add(slot):target.players.delete(slot);
 });
 for(const phase of source.phases)to.tactic.phases[phase].forEach((cell,slot)=>{
  const same=slotAt(from,phase,cell.position);
  if(same>=0)target.places[phase].set(slot,new Set(source.places[phase].get(same)||[]));
 });
}
function seriesSelection(row){
 const choice=seriesChoice(row),moves=choice.kinds.includes('position');
 return {kinds:choice.kinds,phases:choice.phases,experimental:choice.kinds.some(kind=>kind!=='role'),
  slots:seriesPerPlayer(choice)?[...choice.players].sort((a,b)=>a-b):[],
  positions:moves?Object.fromEntries(choice.phases.map(phase=>[phase,Object.fromEntries(seriesMovers(choice).map(slot=>[slot,seriesTicked(row,choice,phase,slot)]).filter(([,ids])=>ids.length))])):{}};
}
function seriesProblem(row){
 const choice=seriesChoice(row);
 return !choice.kinds.length?'请选择可以改动的内容':seriesPerPlayer(choice)&&!choice.players.size?'请至少选择一名球员':
  choice.kinds.includes('position')&&!seriesPlaces(row,choice)?'请为至少一名球员选择可以改踢的位置':'';
}
// One short line: what may change in this tactic. Brief: without the kinds, where they are the same for all.
function seriesSummary(row,brief=false){
 const choice=seriesChoice(row),parts=brief&&seriesPerPlayer(choice)?[]:bestKinds.filter(([kind])=>choice.kinds.includes(kind)).map(([,label])=>label);
 if(seriesPerPlayer(choice))parts.push(`${choice.players.size} 名球员`);
 if(choice.kinds.includes('position'))parts.push(`${seriesPlaces(row,choice)} 个位置`);
 if(choice.phases.length===1)parts.push(bestPhases[choice.phases[0]]);
 return parts.map(part=>`<span>${part}</span>`).join(' · ');
}
// Matches a minute in the latest experiment of some size; null before there is one.
function matchSpeed(){
 const job=history.filter(job=>job.elapsed_seconds>0&&job.completed>=50&&job.experiment_type!=='setpiece_episode')
  .sort((a,b)=>(b.finished??b.created)-(a.finished??a.created))[0];
 return job?job.completed/job.elapsed_seconds*60:null;
}

// The overview above each result of the series.
const seriesViews=new Map();
function seriesState(row){
 const running=['queued','running'].includes(row.status),resumes=resumeNote(row);
 if(resumes)return resumes;
 if(row.status==='queued')return row.completed?'等待继续':'等待中';
 if(row.status==='complete')return '已完成';
 if(!running)return {paused:'已暂停',cancelled:'已停止',interrupted:'已中断',error:'有比赛失败'}[row.status];
 if(row.stage&&row.completed)return esc(row.stage);
 return row.step==='proof'||row.step==='again'?'正在验证':'正在搜索';
}
function seriesRow(row,selected){
 // A gain that an earlier version measured in xG is not shown as points.
 const range=!row.result?.won?'—':`${bestSigned(row.result.gain)} <small>${bestSigned(row.result.low)} ～ ${bestSigned(row.result.high)}</small>${row.result.won.against&&!['queued','running'].includes(row.status)?' <small>与实得积分相悖</small>':''}`;
 const estimate=row.estimate,found=estimate&&`${bestSigned(estimate.gain)}${estimate.measure==='points'?'':' <small>净 xG</small>'} <small>${bestSigned(estimate.low)} ～ ${bestSigned(estimate.high)}</small> <small>搜索估计，尚未证实</small>`;
 return `<tr ${row.id===selected?'aria-current="true"':''}><th scope="row"><span translate="no">${esc(row.tactic)}</span></th><td>${seriesState(row)} <small>${compareCount(row.completed)} / ${row.open_total&&row.status!=='complete'?'最多 ':''}${compareCount(Math.max(row.total,row.completed))}</small></td>
 ${row.nothing?'<td colspan="4">没有找到更好的战术</td>':row.result?`<td>${bestSigned(row.result.own)}</td><td>${bestSigned(row.result.new)}</td><td class="${row.result.verdict}">${range}</td><td>${row.changes}</td>`:estimate?`<td>—</td><td>—</td><td>${found}</td><td>${row.changes}</td>`:`<td colspan="4">${['queued','running'].includes(row.status)||!row.completed?'':'没有测得提升的数值'}</td>`}
 <td>${row.id===selected?'<small>显示在下方</small>':`<button type="button" class="button small" data-series-open="${row.id}">打开</button>`} ${row.result?`<button type="button" class="button small" data-best-save="${row.id}">${row.result.verdict==='better'?'保存新战术':'导出试过的战术'}</button>`:''}</td></tr>`;
}
// The final round as the comparison page understands it.
const seriesFinalJob=view=>({id:'series-'+view.id,status:view.last.status==='complete'?'shown':view.last.status,tactical_report:{dropped:[],...view.last.table},tactical_screen:{contexts:view.last.home?[{reverse:0}]:[],tactics:view.last.tactics.map(name=>({name}))}});
function seriesRanking(view){
 const model=compareModel(seriesFinalJob(view));
 return {...model,key:'series',rows:model.rows.map(row=>({...row,unfolds:false}))};
}
function seriesCard(id,selected){
 const view=seriesViews.get(id),head=`<section class="card best-series" data-fold-key="best-series" data-series="${id}"><div class="card-head"><h3>${view?`寻找最佳战术：${view.count} 套战术`:'寻找最佳战术'}</h3></div><div class="card-body">`;
 if(!view)return head+'</div></section>';
 const playing=row=>['queued','running'].includes(row.status),jobs=[...view.searches,...view.last?[view.last]:[]],busy=jobs.some(row=>playing(row)||resumeNote(row))||view.preparing;
 const left=jobs.some(row=>!['complete','queued','running'].includes(row.status));
 const last=view.last,ranked=last?.table?.leader!=null,ranking=ranked&&last.id!==selected;
 // The report of the final round itself starts with the ranking, which so always stands below the searches.
 const note=view.problem?`<p class="notice"><span>最后一轮未能开始：</span>${esc(view.problem)}</p>`:!last&&!busy&&!left&&!view.final?'<p class="tiny muted">战术之间还没有排名：请进行最后一轮。</p>':'';
 const button=busy?'':left?'<button type="button" class="button primary" data-starts="more" data-series-resume>继续全部</button>':!last?'<button type="button" class="button primary" data-starts="more" data-series-resume>进行最后一轮</button>':'';
 return head+(view.preparing?'<p class="tiny muted">正在准备最后一轮</p>':'')+note+(button?`<div class="best-actions">${button}</div>`:'')+
  `<div class="table-scroll"><table class="series-table"><thead><tr><th>战术</th><th>进度</th><th>原版净 xG</th><th>新版净 xG</th><th>估计积分提升 <small>95% 区间</small></th><th>改动</th><th></th></tr></thead><tbody>${view.searches.map(row=>seriesRow(row,selected)).join('')}
  ${last?`<tr ${last.id===selected?'aria-current="true"':''}><th scope="row">最后一轮</th><td>${playing(last)&&last.status==='running'&&!resumeNote(last)?'比赛进行中':seriesState(last)} <small>${compareCount(last.completed)} / ${compareCount(last.total)}</small></td><td colspan="4"></td><td>${last.id===selected?'<small>显示在下方</small>':`<button type="button" class="button small" data-series-open="${last.id}">打开</button>`}</td></tr>`:''}</tbody></table></div>
  ${ranking?`<h4>最后一轮</h4>${compareVerdict(seriesFinalJob(view))}${tacticTableHtml(seriesRanking(view))}`:''}</div></section>`;
}
const seriesReportPrevious=tacticalReport;
tacticalReport=function(job){return (job.series?seriesCard(job.series.id,job.id):'')+seriesReportPrevious(job);};
function seriesRedraw(id){
 const card=$('.best-series');
 if(view!=='results'||card?.dataset.series!==id)return;
 const body=document.createElement('div');body.innerHTML=seriesCard(id,selectedJob.id);
 card.querySelector('h3').textContent=body.querySelector('h3').textContent;
 card.querySelector('.card-body').replaceWith(body.querySelector('.card-body'));
 seriesBind();
}
async function seriesRead(id){
 const found=await api('/api/series?id='+id);
 seriesViews.set(id,found);seriesRedraw(id);
 const known=[...found.searches,...found.last?[found.last]:[]];
 if(known.some(row=>!history.some(job=>job.id===row.id)))history=(await api('/api/jobs?brief=1')).reverse();
 return found;
}
// Goes on to the next search, and waits for the final round while it is being prepared.
async function seriesFollow(id,tries=0){
 const found=await seriesRead(id),jobs=[...found.searches,...found.last?[found.last]:[]];
 const playing=jobs.find(row=>row.status==='running')||jobs.find(row=>row.status==='queued');
 if(playing&&playing.id!==activeJob&&(!activeJob||jobs.some(row=>row.id===activeJob&&row.status!=='running'))){
  // A search that still waits gives way to the one being played.
  if(selectedJob?.status==='queued'&&jobs.some(row=>row.id===selectedJob.id))selectedJob=null;
  clearTimeout(pollTimer);activeJob=playing.id;polledJob=null;pollTimer=setTimeout(poll,300);void readQueue();
 }else if(!activeJob&&!playing&&found.final&&!found.last&&!found.problem&&tries<40&&found.searches.every(row=>row.status==='complete'))pollTimer=setTimeout(()=>seriesFollow(id,tries+1).catch(()=>{}),1500);
}
const pollBeforeSeries=poll;
poll=async function(){
 await pollBeforeSeries();
 if(polledJob?.series)try{await seriesFollow(polledJob.series.id);}catch(_){}
};
function seriesBind(){
 const card=$('.best-series');
 if(!card)return;
 const id=card.dataset.series,found=seriesViews.get(id);
 if(!found){seriesRead(id).catch(error=>toast(error.message));return;}
 if(card.querySelector('[data-tactic-table="series"]')){const model=seriesRanking(found);tacticTableBind(model,()=>{compareView(seriesFinalJob(found)).sort=model.sort;seriesRedraw(id);});}
 $$('[data-series-open]').forEach(button=>button.onclick=()=>openJob(button.dataset.seriesOpen));
 $$('.best-series [data-best-save]').forEach(button=>button.onclick=()=>bestSave(button));
 $$('[data-series-resume]').forEach(button=>button.onclick=async()=>{
  const going=[...found.searches,...found.last?[found.last]:[]].filter(row=>!['complete','queued','running'].includes(row.status)).map(row=>row.id);
  button.disabled=true;resumeShown(going,true);
  try{await startedExperiment((await api('/api/series/resume',{id,workers:Number($('#workers').value)})).id,false);}
  catch(error){toast(error.message);}
  finally{resumeShown(going,false);}
 });
}
const seriesBindPrevious=bind;
bind=function(){seriesBindPrevious();if(view==='results')seriesBind();};
