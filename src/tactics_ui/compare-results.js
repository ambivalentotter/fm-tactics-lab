'use strict';
// Several tactics against the same opponents: ranking, grid by opponent, and more matches for some of them.
const compareViews=new Map();
const compareCount=value=>Number(value).toLocaleString('en-US');
const isTacticComparison=job=>job?.tactical_screen?.compare!=null;
// What the user has chosen on a job's results: the reference, the sort, the open rows and the ticked tactics.
function compareView(job){
 if(!compareViews.has(job.id))compareViews.set(job.id,{reference:'',sort:null,open:new Set(),ticked:null});
 return compareViews.get(job.id);
}
const compareFigures=(table,values)=>values&&Object.fromEntries(table.columns.map((name,index)=>[name,values[index]]));
const compareName=(settings,tactic)=>`<span translate="no">${esc(settings.tactics[tactic].name)}</span>`;
// Who is behind is judged when the matches are done; looking again and again while they are played would mislead.
const compareBehind=table=>table.stage==='done'?table.behind||[]:[];
const compareNet=(table,tactic)=>compareFigures(table,table.tactics[tactic].figures)?.net;
// Tactics from the highest net xG down; those without figures keep their order at the end.
const compareOrder=table=>table.tactics.map((_,tactic)=>tactic).sort((a,b)=>(compareNet(table,b)??-Infinity)-(compareNet(table,a)??-Infinity)||a-b);
function compareDifference(table,tactic,reference){
 if(reference==null||tactic===reference||!table.pairs)return null;
 const [variance,freedom]=table.pairs[Math.max(tactic,reference)][Math.min(tactic,reference)];
 return {value:compareNet(table,tactic)-compareNet(table,reference),variance,freedom,critical:reference===table.leader?table.critical?.[tactic]:null};
}
const compareOpponent=(settings,index)=>{const name=settings.opponent_names[index];return name==='当前对手'?name:`<span translate="no">${esc(name)}</span>`;};
function compareLines(settings,table,tactic){
 const values=key=>[...new Set(settings.contexts.map(row=>row[key]))];
 const line=(name,title,label)=>({title,items:(table.groups?.[name]?.[tactic]||[]).map((row,index)=>{
  const figures=compareFigures(table,row);return {label:label(index),figures,difference:null,matches:figures?.matches};})});
 return [line('matchups','球队实力',index=>labMatchupNames[values('matchup')[index]]),
  line('venues','场地',index=>values('reverse')[index]?'客场':'主场'),
  line('opponents','对手',index=>compareOpponent(settings,index))];
}
function compareModel(job){
 const settings=job.tactical_screen,table=job.tactical_report,view=compareView(job);
 const reference=view.reference===''?table.leader:Number(view.reference),more=job.status==='complete'&&table.stage==='done';
 if(more)view.ticked??=new Set(compareOrder(table).filter(tactic=>!compareBehind(table).includes(tactic)));
 return {key:'compare',counts:[['matches','场数']],compared:reference!=null,shared:false,sort:view.sort,open:view.open,
  rows:compareOrder(table).map(tactic=>{
   const figures=compareFigures(table,table.tactics[tactic].figures),dropped=table.dropped?.[tactic];
   return {id:String(tactic),name:settings.tactics[tactic].name,figures,matches:figures?.matches,difference:compareDifference(table,tactic,reference),
    mark:tactic===table.leader?'第一':dropped?`第 ${dropped} 轮后淘汰`:compareBehind(table).includes(tactic)?'落后':'',
    lead:more?`<input type="checkbox" data-compare-tick="${tactic}" ${view.ticked.has(tactic)?'checked':''} aria-label="继续比赛">`:'',
    unfolds:!!figures,lines:view.open.has(String(tactic))?compareLines(settings,table,tactic):null};
  })};
}
// Each tactic against each opponent; the colour follows the net xG.
function compareGrid(job){
 const settings=job.tactical_screen,table=job.tactical_report;
 const cell=(tactic,opponent)=>{
  const figures=compareFigures(table,table.groups.opponents[tactic][opponent]);
  if(!figures)return '<td>—</td>';
  const tone=figures.net>0?'88,201,138':'224,122,108',range=tacticRange(figures,'net');
  const mirror=settings.opponent_tactics[opponent]===tactic&&!figures.variance;
  return `<td style="background:rgba(${tone},${Math.min(.55,Math.abs(figures.net)*.4).toFixed(2)})" title="${mirror?'同一套战术':`95% 区间 ${abBounds(range)} · ${compareCount(figures.matches)} 场`}">${abSigned(figures.net)}</td>`;
 };
 return `<div class="table-scroll compare-grid"><table><thead><tr><th>战术</th>${settings.opponent_names.map((name,index)=>`<th title="${esc(name)}"><span>${compareOpponent(settings,index)}</span></th>`).join('')}</tr></thead>
 <tbody>${compareOrder(table).map(tactic=>`<tr><th scope="row">${compareName(settings,tactic)}</th>${settings.opponent_names.map((_,opponent)=>cell(tactic,opponent)).join('')}</tr>`).join('')}</tbody></table></div>`;
}
function compareVerdict(job){
 const settings=job.tactical_screen,table=job.tactical_report,separator=FM27I18n.language==='en'?', ':'、';
 if(table.leader==null)return '<p class="notice">每套战术在每种情境都有比赛后，这里会显示排名。</p>';
 const view=compareView(job),chosen=view.reference!==''&&Number(view.reference)!==table.leader;
 const level=compareOrder(table).filter(tactic=>tactic!==table.leader&&!compareBehind(table).includes(tactic));
 if(table.stage!=='done')return `<div class="best-verdict unclear"><span>目前净 xG 最高：</span> <b>${compareName(settings,table.leader)}</b></div>
  <p class="tiny muted">${['queued','running'].includes(job.status)?'比赛仍在进行，数字还会变化。':'比赛没有全部完成，数字只供参考。'}</p>`;
 return `<div class="best-verdict ${level.length?'unclear':'better'}"><b>${compareName(settings,table.leader)}</b> <span>净 xG 最高。</span>
 ${level.length?`<span>与它无法区分（${level.length} 套）：</span> ${level.map(tactic=>compareName(settings,tactic)).join(separator)}`:'<span>其他战术都明显落后。</span>'}</div>
 <p class="tiny muted">${chosen?'<span>真正最好的战术被误判为落后的机会不超过 5%，已考虑战术数量。</span> <span>差值区间只针对单独两套战术。</span>':'<span>真正最好的战术被误判为落后的机会不超过 5%，已考虑战术数量，差值区间也一样。</span>'}
 <span>第一名自己的净 xG 多半略偏高，因为它正是因最高而排在第一。</span>${settings.more?.length?' <span>追加比赛后，区间是近似值。</span>':''}</p>`;
}
function compareReport(job){
 const settings=job.tactical_screen,table=job.tactical_report&&!Array.isArray(job.tactical_report)?job.tactical_report:null,view=compareView(job);
 const progress=!table?'':table.stage==='done'?'分析完成':table.rounds>1?`第 ${table.round}/${table.rounds} 轮`:'';
 const head=`<section class="card match-statistics tactical-lab-results compare-results"><div class="card-head"><div><h3>战术比较</h3>${progress?`<div class="subtitle">${progress}</div>`:''}</div></div><div class="card-body">`;
 const plan=`<p>${settings.tactics.length} 套战术 · ${settings.opponent_names.length} 个对手 · 每套 ${compareCount(settings.plan.each*settings.contexts.length)} 场${settings.drop?' · 提前淘汰':''}</p>`;
 if(job.earlier_version)return head+'<p class="notice">由早期版本生成，此版本无法显示。</p></div></section>';
 if(!table?.tactics)return head+plan+labConditionsSummary(settings)+'</div></section>';
 const model=compareModel(job),more=job.status==='complete'&&table.stage==='done';
 const reference=`<label>对照 <select data-compare-reference><option value="">排名第一</option>${settings.tactics.map((row,index)=>`<option value="${index}" translate="no" ${view.reference===String(index)?'selected':''}>${esc(row.name)}</option>`).join('')}</select></label>`;
 return head+compareVerdict(job)+`<div class="combined-tools">${reference}<button type="button" class="button small" data-compare-export>导出 CSV</button></div>${tacticTableHtml(model)}
 ${more?`<div class="combined-tools compare-more"><label>每套再赛 <input type="number" min="1" max="100000" step="1" value="${settings.plan.each*settings.contexts.length}" data-compare-matches> 场</label>
 <button type="button" class="button small" data-compare-more ${view.ticked.size?'':'disabled'}>勾选的战术继续比赛（${view.ticked.size}）</button></div>`:''}
 <h4>各对手净 xG</h4>${compareGrid(job)}${plan}${settings.shared?'<p class="tiny muted">两套测试战术之间的比赛只进行一次，双方都计入。</p>':''}${labConditionsSummary(settings)}</div></section>`;
}
function compareCsv(job){
 const settings=job.tactical_screen,table=job.tactical_report,quote=value=>'"'+String(value??'').replaceAll('"','""')+'"';
 const rows=[['战术','对手','场数','xG','对手 xG','净 xG','95% 下限','95% 上限','进球','失球','积分'].map(text=>FM27I18n.translate(text))];
 for(const tactic of compareOrder(table))settings.opponent_names.forEach((name,opponent)=>{
  const figures=compareFigures(table,table.groups.opponents[tactic][opponent])||{},range=figures.variance==null?null:tacticRange(figures,'net');
  rows.push([settings.tactics[tactic].name,FM27I18n.label(name),figures.matches,figures.xg,figures.xga,figures.net,range?.[0],range?.[1],figures.gf,figures.ga,figures.points]);
 });
 return tacticTableCsv(compareModel(job))+'\r\n\r\n'+rows.map(row=>row.map(quote).join(',')).join('\r\n');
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
 $$('.compare-results .table-scroll').forEach((element,index)=>{element.scrollLeft=scrolled[index]??0;});
 if(focus)$(focus)?.focus({preventScroll:true});
}
function compareBind(){
 const job=selectedJob;
 if(view!=='results'||!isTacticComparison(job)||!$('.compare-results [data-compare-reference]'))return;
 const shown=compareView(job),model=compareModel(job);
 tacticTableBind(model,focus=>{shown.sort=model.sort;compareRedraw(focus);});
 $('[data-compare-reference]').onchange=event=>{shown.reference=event.target.value;compareRedraw('[data-compare-reference]');};
 $('[data-compare-export]').onclick=()=>downloadFile(`fm27-${job.id}.csv`,compareCsv(job),'text/csv');
 $$('[data-compare-tick]').forEach(box=>box.onchange=()=>{
  const tactic=Number(box.dataset.compareTick);
  box.checked?shown.ticked.add(tactic):shown.ticked.delete(tactic);
  const button=$('[data-compare-more]');button.disabled=!shown.ticked.size;button.textContent=`勾选的战术继续比赛（${shown.ticked.size}）`;
 });
 const button=$('[data-compare-more]');
 if(button)button.onclick=async()=>{
  const data={id:job.id,kind:'compare',tactics:[...shown.ticked].sort((a,b)=>a-b),matches:Number($('[data-compare-matches]').value),workers:Number($('#workers').value)};
  try{
   button.disabled=true;
   const {total}=await api('/api/jobs/best-more',{...data,estimate:true});
   if(!confirm(`${data.tactics.length} 套战术继续比赛，共 ${compareCount(total)} 场。现在开始吗？`)){button.disabled=false;return;}
   const response=await api('/api/jobs/best-more',data);shown.ticked=null;activeJob=response.id;await poll();
  }catch(error){toast(error.message);button.disabled=false;}
 };
}
const compareBindPrevious=bind;
bind=function(){compareBindPrevious();compareBind();};
