'use strict';
// Several tactics against the same opponents: ranking, grid by opponent, and more matches for some of them.
const compareViews=new Map();
const compareCount=value=>Number(value).toLocaleString('en-US');
const isTacticComparison=job=>job?.tactical_screen?.compare!=null;
// What the user has chosen on a job's results: the reference, the sort of each table, the open rows, the ticked tactics
// and the filter. ``part`` is the last answer to a filter, as {filter, table}.
function compareView(job){
 if(!compareViews.has(job.id))compareViews.set(job.id,{reference:'',sort:null,gridSort:null,qualitySort:null,open:new Set(),ticked:null,filter:splitAll(),part:null,asked:''});
 return compareViews.get(job.id);
}
const compareReported=job=>job.tactical_report&&!Array.isArray(job.tactical_report)?job.tactical_report:null;
// The table shown and its filter: all matches, or those the filter leaves. The server works that one out
// (desktop_compare.split); until its answer is there the last one stays. Who is first or behind is a matter of all
// matches, so a part has no marks.
function compareShown(job){
 const view=compareView(job);
 return splitQuery(view.filter)&&view.part||{filter:splitAll(),table:job.tactical_report};
}
const compareFigures=(table,values)=>values&&Object.fromEntries(table.columns.map((name,index)=>[name,values[index]]));
const compareName=(job,tactic)=>tacticNameHtml(job.tactical_screen.tactics[tactic].name,tacticLabelOf(job,tactic));
// Who is behind: the verdict when the matches are done, before that the state so far.
const compareBehind=table=>table.behind||[];
const compareNet=(table,tactic)=>compareFigures(table,table.tactics[tactic].figures)?.net;
// What ranks the tactics: their estimated points against the leader, once the server could work them out, otherwise the net xG.
const compareEstimated=table=>table.tactics.every(row=>row.estimate!=null);
const compareValue=(table,tactic)=>compareEstimated(table)?table.tactics[tactic].estimate:compareNet(table,tactic);
// What the differences are in. Points of home matches only are named so: they are not those of a season.
function compareMeasure(job,table){
 if(!compareEstimated(table))return '净 xG，与对照之差';
 const contexts=job.tactical_screen.contexts||[];
 return contexts.length&&contexts.every(row=>!row.reverse)?'主场估计积分，与对照之差':'估计积分，与对照之差';
}
const compareShort=table=>!compareEstimated(table)&&table.tactics.some(row=>(compareFigures(table,row.figures)?.matches??0)<catalog.points.least);
// Tactics from the best down; those without figures keep their order at the end.
const compareOrder=table=>table.tactics.map((_,tactic)=>tactic).sort((a,b)=>(compareValue(table,b)??-Infinity)-(compareValue(table,a)??-Infinity)||a-b);
function compareDifference(table,tactic,reference){
 if(reference==null||tactic===reference||!table.pairs)return null;
 const [variance,freedom]=table.pairs[Math.max(tactic,reference)][Math.min(tactic,reference)];
 return {value:compareValue(table,tactic)-compareValue(table,reference),variance,freedom,critical:reference===table.leader?table.critical?.[tactic]:null};
}
// The team qualities of this experiment, in the order of the report's groups.
const compareQualities=settings=>[...new Set(settings.contexts.map(row=>row.matchup))];
const compareOpponent=(job,index)=>{const name=job.tactical_screen.opponent_names[index];return name==='当前对手'?name:tacticNameHtml(name,tacticLabelOf(job,'o'+index));};
// The titles of the team qualities among the matches shown, where there is more than one.
function compareQualityNames(job){
 const settings=job.tactical_screen,ids=compareShown(job).filter.quality?[]:compareQualities(settings);
 const ca=id=>{const row=settings.matchups?.find(row=>row.id===id);return row?` <small>CA ${row.tested_ca} 对 ${row.opponent_ca}</small>`:'';};
 return ids.length>1?ids.map(id=>labMatchupNames[id]+ca(id)):[];
}
// Older versions dropped tactics by other rules, and early leaving switched on during play uses up the allowed error.
const compareMore=({status,tactical_screen:settings,tactical_report:table})=>status==='complete'&&table.stage==='done'&&!((settings.drop||settings.looks)&&!settings.plan.looks);
function compareLines(job,table,tactic){
 const settings=job.tactical_screen;
 return [['matchups','球队实力',compareQualityNames(job)],['opponents','对手',settings.opponent_names.map((_,index)=>compareOpponent(job,index))]]
  .filter(([,,names])=>names.length).map(([id,title,names])=>({title,items:names.map((label,index)=>{
   const figures=compareFigures(table,table.groups?.[id]?.[tactic]?.[index]);return {label,figures,difference:null,matches:figures?.matches};})}));
}
function compareModel(job,table=compareShown(job).table){
 const settings=job.tactical_screen,view=compareView(job),part=table!==job.tactical_report;
 const reference=view.reference===''?table.leader:Number(view.reference),more=compareMore(job);
 if(more)view.ticked??=new Set(compareOrder(job.tactical_report).filter(tactic=>!compareBehind(job.tactical_report).includes(tactic)));
 return {key:'compare',counts:[['matches','场数']],compared:reference==null?'':compareMeasure(job,table),
  rangeNote:reference===table.leader&&table.critical?.some(Boolean)?'同时比较多套战术，所以比单独比较两套时的区间更宽。':'',shared:false,sort:view.sort,open:view.open,
  rows:compareOrder(table).map(tactic=>{
   const figures=compareFigures(table,table.tactics[tactic].figures),dropped=table.dropped?.[tactic];
   return {id:String(tactic),name:settings.tactics[tactic].name,label:tacticLabelOf(job,tactic),figures,matches:figures?.matches,difference:compareDifference(table,tactic,reference),reference:tactic===reference,
    mark:part?'':tactic===table.leader?'第一':dropped?`明显落后，第 ${dropped} 轮后淘汰`:compareBehind(table).includes(tactic)?table.stage==='done'?'落后':'目前落后':'',
    lead:more?`<input type="checkbox" data-compare-tick="${tactic}" ${view.ticked.has(tactic)?'checked':''} aria-label="继续比赛">`:'',
    unfolds:!!figures,lines:view.open.has(String(tactic))?compareLines(job,table,tactic):null};
  })};
}
// A row for each tactic in the order of the ranking, and the same five figures for every team quality. By quality
// and figure, as "0.net", a row has the value shown there; it sorts by these. With three qualities the numbers of
// matches stand in the heading of each, so that the table fits a narrow window.
const compareQualityColumns=[['matches','场数'],['points','实得积分'],['net','净 xG'],['xg','xG'],['xga','对手 xG']];
function compareQualityModel(job){
 const settings=job.tactical_screen,{table}=compareShown(job);
 return {key:'compare-matchups',sort:compareView(job).qualitySort,open:new Set(),rows:compareOrder(table).map(tactic=>({name:settings.tactics[tactic].name,label:tacticLabelOf(job,tactic),
  ...Object.fromEntries(compareQualityNames(job).flatMap((_,group)=>{
   const figures=compareFigures(table,table.groups?.matchups?.[tactic]?.[group]);
   return compareQualityColumns.map(([key])=>[`${group}.${key}`,figures?.[key]]);
  }))}))};
}
function compareQualityTable(job){
 const names=compareQualityNames(job);
 if(!names.length)return '';
 const model=compareQualityModel(job),header=(key,label,first='')=>sortHeader(key,label,first,model.sort,'table-sort');
 const text=(key,value)=>value==null?'—':key==='matches'?value:key==='net'?abSigned(value):abNumber(value);
 const narrow=names.length>2,figures=compareQualityColumns.filter(([key])=>!narrow||key!=='matches');
 const columns=names.flatMap((_,group)=>figures.map(([key,label],index)=>{
  const id=`${group}.${key}`,values=model.rows.map(row=>row[id]).filter(value=>value!=null);
  // The best of a column: the most, of xG against the least. Where all show the same, none is.
  const best=key==='matches'||new Set(values.map(value=>text(key,value))).size<2?null:text(key,key==='xga'?Math.min(...values):Math.max(...values));
  return {id,key,label,best,first:index?'':'ab-first'};
 }));
 const played=group=>{
  const counts=model.rows.map(row=>row[`${group}.matches`]).filter(value=>value!=null),[least,most]=[Math.min(...counts),Math.max(...counts)];
  return !narrow||!counts.length?'':`<small>${least===most?'':compareCount(least)+'–'}${compareCount(most)} 场</small>`;
 };
 return `<h4>球队实力</h4><div class="table-scroll compare-split${narrow?' narrow':''}" data-tactic-table="${model.key}"><table class="ab-table tactic-table"><thead><tr>${header('name','战术','rowspan="2"')}${names.map((name,group)=>
  `<th colspan="${figures.length}" class="ab-first">${name}${played(group)}</th>`).join('')}</tr><tr>${columns.map(({id,label,first})=>header(id,label,`class="${first}"`)).join('')}</tr></thead>
 <tbody>${tacticTableSorted(model).map(row=>`<tr><th scope="row">${tacticTableName(row)}</th>${columns.map(({id,key,best,first})=>{
  const shown=text(key,row[id]);
  return `<td class="${first}${shown===best?' compare-best':''}">${shown}</td>`;
 }).join('')}</tr>`).join('')}</tbody></table></div>`;
}
// Each opponent against each tactic; the colour follows the net xG. It sorts like the table of tactics: a row has the
// opponent's name and, by the number of each tactic, the value shown in its column.
function compareGridModel(job){
 const settings=job.tactical_screen,{table}=compareShown(job);
 return {key:'compare-grid',sort:compareView(job).gridSort,open:new Set(),rows:settings.opponent_names.map((name,opponent)=>({name,opponent,
  ...Object.fromEntries(table.tactics.map((_,tactic)=>[tactic,compareFigures(table,table.groups.opponents[tactic][opponent])?.net]))}))};
}
function compareGrid(job){
 const settings=job.tactical_screen,{table}=compareShown(job),model=compareGridModel(job),order=compareOrder(table);
 const cell=(tactic,opponent)=>{
  const figures=compareFigures(table,table.groups.opponents[tactic][opponent]);
  if(!figures)return '<td>—</td>';
  const tone=figures.net>0?'88,201,138':'224,122,108',range=tacticRange(figures,'net');
  const mirror=settings.opponent_tactics[opponent]===tactic&&!figures.variance;
  return `<td style="background:rgba(${tone},${Math.min(.55,Math.abs(figures.net)*.4).toFixed(2)})" title="${mirror?'同一套战术':`95% 区间 ${abBounds(range)} · ${compareCount(figures.matches)} 场`}">${abSigned(figures.net)}</td>`;
 };
 const header=(key,label)=>sortHeader(key,label,'',model.sort,'table-sort');
 const name=tactic=>`<span class="compare-name">${compareName(job,tactic)}</span>`;
 return `<div class="table-scroll compare-grid" data-tactic-table="${model.key}"><table><thead><tr>${header('name','对手')}${order.map(tactic=>header(String(tactic),name(tactic))).join('')}</tr></thead>
 <tbody>${tacticTableSorted(model).map(({opponent})=>`<tr><th scope="row">${compareOpponent(job,opponent)}</th>${order.map(tactic=>cell(tactic,opponent)).join('')}</tr>`).join('')}</tbody></table></div>`;
}
function compareVerdict(job){
 const settings=job.tactical_screen,table=job.tactical_report,separator=FM27I18n.language==='en'?', ':'、';
 if(table.leader==null)return '<p class="notice">每套战术在每种情境都有比赛后，这里会显示排名。</p>';
 const view=compareView(job),chosen=view.reference!==''&&Number(view.reference)!==table.leader;
 const level=compareOrder(table).filter(tactic=>tactic!==table.leader&&!compareBehind(table).includes(tactic));
 const rests=splitQuery(compareShown(job).filter)?' <span>结论按全部比赛得出，不随筛选改变。</span>':'';
 const short=compareShort(table)?` <span>估计积分需要每套至少 ${catalog.points.least} 场。</span>`:'';
 if(table.stage!=='done')return `<div class="best-verdict ${level.length?'unclear':'better'}"${abPlaying(job)?' title="还会变化：全部比赛完成后才有最终结论。"':''}><b>${compareName(job,table.leader)}</b> <span>${compareEstimated(table)?'目前估计积分领先。':'目前净 xG 领先。'}</span></div>
  <p class="tiny muted">${['queued','running'].includes(job.status)?'比赛仍在进行，数字还会变化。':'比赛没有全部完成，数字只供参考。'}${rests}${short}</p>`;
 return `<div class="best-verdict ${level.length?'unclear':'better'}"><b>${compareName(job,table.leader)}</b> <span>${compareEstimated(table)?'估计积分最高。':'净 xG 最高。'}</span>
 ${level.length?`<span title="任何战术被误判为落后的机会不超过 5%，已计入所有战术和轮次。">未明显落后（${level.length} 套）：</span> ${level.map(tactic=>compareName(job,tactic)).join(separator)}`:'<span>其他战术都明显落后。</span>'}</div>
 <p class="tiny muted"><span title="它正是因最高而排在第一。">第一名的数值多半略偏高。</span>${chosen?' <span>差值区间只针对单独两套战术。</span>':''}${settings.more?.length?' <span>追加比赛后，区间是近似值。</span>':''}${rests}${short}</p>`;
}
// Early leaving, and when it was switched during play. A match count of 0 is the start.
function compareDrop(settings){
 const changes=settings.drop_changes||[],started=changes.filter(change=>!change.matches).at(-1)?.on??(changes.length?!changes[0].on:settings.drop);
 return [started?'提前淘汰':'',...changes.filter(change=>change.matches).map(change=>change.on?`第 ${compareCount(change.matches)} 场后开启提前淘汰`:`第 ${compareCount(change.matches)} 场后关闭提前淘汰`)].filter(Boolean);
}
// Why a part of the matches is not shown in estimated points, when all of them are.
const comparePartNote=({tactical_report:all},table)=>compareEstimated(all)&&compareShort(table)?`<p class="tiny muted">按此筛选每套不足 ${catalog.points.least} 场：改为显示净 xG 差。</p>`:'';
function compareReport(job){
 const settings=job.tactical_screen,table=compareReported(job),view=compareView(job);
 const progress=!table?'':table.stage==='done'?'分析完成':table.rounds>1?`第 ${table.round}/${table.rounds} 轮`:'';
 const head=`<section class="card match-statistics tactical-lab-results compare-results" aria-busy="${splitQuery(view.filter)!==splitQuery(compareShown(job).filter)}"><div class="card-head"><div><h3>战术比较</h3>${progress?`<div class="subtitle">${progress}</div>`:''}</div></div><div class="card-body">`;
 const plan=`<p><span>${settings.tactics.length} 套战术 · ${settings.opponent_names.length} 个对手 · 每套 ${compareMatches(job,job.tactical_report)} 场</span>${compareDrop(settings).map(text=>` · <span>${text}</span>`).join('')}</p>`;
 if(job.earlier_version)return head+'<p class="notice">由早期版本生成，此版本无法显示。</p></div></section>';
 if(!table?.tactics)return head+plan+labConditionsSummary(settings)+'</div></section>';
 const model=compareModel(job),more=compareMore(job);
 const filter=splitFilter(compareQualities(settings),view.filter);
 const reference=`<label>对照 <select data-compare-reference><option value="">排名第一</option>${settings.tactics.map((row,index)=>`<option value="${index}" translate="no" ${view.reference===String(index)?'selected':''}>${esc(tacticFullName(row.name,tacticLabelOf(job,index)))}</option>`).join('')}</select></label>`;
 return head+compareVerdict(job)+`<div class="combined-tools">${filter}${reference}</div>${comparePartNote(job,compareShown(job).table)}${tacticTableHtml(model)}
 ${more?`<div class="combined-tools compare-more"><label>每套再赛 <input type="number" min="1" max="100000" step="1" value="${settings.plan.each*settings.contexts.length}" data-compare-matches> 场</label>
 <button type="button" class="button small" data-starts="more" data-compare-more ${view.ticked.size?'':'disabled'}><span>勾选的战术继续比赛（${view.ticked.size}）</span></button></div>`:''}
 ${compareQualityTable(job)}${settings.opponent_names.length>1?`<h4>各对手净 xG</h4>${compareGrid(job)}`:''}${plan}${labConditionsSummary(settings)}</div></section>`;
}
function compareCsv(job){
 const settings=job.tactical_screen,table=job.tactical_report,quote=value=>'"'+String(value??'').replaceAll('"','""')+'"';
 const rows=[['战术','对手','场数','xG','对手 xG','净 xG','95% 下限','95% 上限','进球','失球','实得积分'].map(text=>FM27I18n.translate(text))];
 for(const tactic of compareOrder(table))settings.opponent_names.forEach((name,opponent)=>{
  const figures=compareFigures(table,table.groups.opponents[tactic][opponent])||{},range=figures.variance==null?null:tacticRange(figures,'net');
  rows.push([tacticFullName(settings.tactics[tactic].name,tacticLabelOf(job,tactic)),tacticFullName(FM27I18n.label(name),tacticLabelOf(job,'o'+opponent)),figures.matches,figures.xg,figures.xga,figures.net,range?.[0],range?.[1],figures.gf,figures.ga,figures.points]);
 });
 const drop=compareDrop(settings);
 if(drop.length)rows.push([],drop.map(text=>FM27I18n.translate(text)));
 return tacticTableCsv(compareModel(job,table))+'\r\n\r\n'+rows.map(row=>row.map(quote).join(',')).join('\r\n');
}
// Matches of each tactic: as planned while the first plan is played, then as played, "120–160" where they differ.
function compareMatches(job,table){
 const settings=job.tactical_screen,first=['queued','running'].includes(job.status)&&!settings.more?.length;
 const played=first?[]:(table?.tactics||[]).map(row=>compareFigures(table,row.figures)?.matches).filter(Boolean);
 if(!played.length)return compareCount(settings.plan.each*settings.contexts.length);
 return [...new Set([Math.min(...played),Math.max(...played)])].map(compareCount).join('–');
}
// A match of a comparison: the tactic tested and the opponent and venue it was planned for.
function compareMatch(job,variant){
 const settings=job?.tactical_screen,parts=settings?.compare!=null&&/^M(\d+)-(\d+)$/.exec(variant);
 return parts?{tactic:settings.tactics[Number(parts[1])],context:settings.contexts[Number(parts[2])]}:null;
}
const compareReportPrevious=tacticalReport;
tacticalReport=function(job){return isTacticComparison(job)?compareReport(job):compareReportPrevious(job);};
function compareRedraw(focus){
 const scrolled=$$('.compare-results .table-scroll').map(element=>element.scrollLeft);
 $('.compare-results').outerHTML=compareReport(selectedJob);
 compareBind();
 FM27Fold.apply($('#workspace'));
 $$('.compare-results .table-scroll').forEach((element,index)=>{element.scrollLeft=scrolled[index]??0;});
 if(focus)$(focus)?.focus({preventScroll:true});
}
// Asks for the matches the filter leaves, again after each new report.
async function comparePart(job){
 const shown=compareView(job),filter=shown.filter,key=splitQuery(filter),{matches}=job.tactical_report,ask=`${key} ${matches}`;
 if(!key||shown.asked===ask)return;
 shown.asked=ask;
 try{
  const table=await api(`/api/jobs/${encodeURIComponent(job.id)}/split?${key}`);
  if(shown.asked!==ask)return;
  shown.part={filter,table};
 }catch(error){
  if(shown.asked!==ask)return;
  // Back to what the tables still show; it is asked for again with the next report.
  shown.filter=shown.part?.filter||splitAll();shown.asked=`${splitQuery(shown.filter)} ${matches}`;
  toast(error.message);
 }
 if(view==='results'&&selectedJob?.id===job.id&&$('.compare-results [data-compare-reference]'))compareRedraw(compareFocused());
}
// The filter the keyboard is on, to put it back after a redraw that the user did not ask for.
function compareFocused(){
 const {split}=document.activeElement?.dataset||{};
 return split?`.compare-results [data-split="${split}"]`:null;
}
function compareBind(){
 const job=selectedJob;
 if(view!=='results'||!isTacticComparison(job)||!$('.compare-results [data-compare-reference]'))return;
 const shown=compareView(job),model=compareModel(job);
 tacticTableBind(model,focus=>{shown.sort=model.sort;compareRedraw(focus);});
 const grid=compareGridModel(job);
 tacticTableBind(grid,focus=>{shown.gridSort=grid.sort;compareRedraw(focus);});
 $('[data-compare-reference]').onchange=event=>{shown.reference=event.target.value;compareRedraw('[data-compare-reference]');};
 $$('.compare-results [data-split]').forEach(menu=>menu.onchange=()=>{
  shown.filter={...shown.filter,[menu.dataset.split]:menu.value};shown.asked='';
  if(!splitQuery(shown.filter))shown.part=null;
  compareRedraw(`.compare-results [data-split="${menu.dataset.split}"]`);
 });
 const qualities=compareQualityModel(job);
 tacticTableBind(qualities,focus=>{shown.qualitySort=qualities.sort;compareRedraw(focus);});
 comparePart(job);
 if($('[data-compare-export]'))$('[data-compare-export]').onclick=()=>downloadFile(`fm27-${job.id}.csv`,compareCsv(job),'text/csv');
 $$('[data-compare-tick]').forEach(box=>box.onchange=()=>{
  const tactic=Number(box.dataset.compareTick);
  box.checked?shown.ticked.add(tactic):shown.ticked.delete(tactic);
  const button=$('[data-compare-more]');button.disabled=!shown.ticked.size;button.querySelector('span:last-child').textContent=`勾选的战术继续比赛（${shown.ticked.size}）`;
 });
 const button=$('[data-compare-more]');
 if(button)button.onclick=async()=>{
  const data={id:job.id,kind:'compare',tactics:[...shown.ticked].sort((a,b)=>a-b),matches:Number($('[data-compare-matches]').value),workers:Number($('#workers').value)};
  try{
   button.disabled=true;
   const {total}=await api('/api/jobs/best-more',{...data,estimate:true});
   if(!confirm(`${data.tactics.length} 套战术继续比赛，共 ${compareCount(total)} 场。现在开始吗？`)){button.disabled=false;return;}
   const response=await api('/api/jobs/best-more',data);shown.ticked=null;await startedExperiment(response.id,false);
  }catch(error){toast(error.message);button.disabled=false;}
 };
}
const compareBindPrevious=bind;
bind=function(){compareBindPrevious();compareBind();};
