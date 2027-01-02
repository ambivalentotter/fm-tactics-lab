'use strict';
// Detailed analysis of a finished experiment: team figures by opponent strength and league,
// goals by 15 minutes and the tested team's players. Nothing is worked out before the card is opened.
// The team figures use the functions of the A/B card (experiment-results.js), so both always agree;
// the rest needs the match inputs and comes from desktop_enhanced_analytics.py.
const detailedAnalysis=(()=>{
 const SEASON=38;
 const mean=read=>matches=>matches.length?statMean(read)(matches):null;
 const ratio=(read,base)=>matches=>matches.length?statRatio(read,base)(matches):null;
 // [id, label, format, matches it needs, value]
 const TEAM=[
  ['n','场数','count','all',matches=>matches.length],
  ['points','38 场实得积分','points','all',matches=>matches.length?SEASON*abLevel(matches,abPoints):null],
  ['win','胜率','percent','all',mean(m=>+(m.gf>m.ga))],
  ['draw','平局比例','percent','all',mean(m=>+(m.gf===m.ga))],
  ['loss','失利比例','percent','all',mean(m=>+(m.gf<m.ga))],
  ['gf','场均进球','two','all',mean(m=>m.gf)],
  ['ga','场均失球','two','all',mean(m=>m.ga)],
  ['gd','场均净胜球','signed','all',mean(m=>m.gf-m.ga)],
  ['xg','xG','two','xg',mean(m=>m.xg)],
  ['xga','对手 xG','two','xg',mean(m=>m.xga)],
  ['xgd','净 xG','signed','xg',matches=>abLevel(matches,abNet)],
  ['finishing','进球减 xG','signed','xg',mean(m=>m.gf-m.xg)],
  ['shots','射门次数','two','stats',mean(m=>m.own.shots)],
  ['target','射正','two','stats',mean(m=>m.own.shots_on_target)],
  ['accuracy','射正率','percent','stats',ratio(m=>m.own.shots_on_target,m=>m.own.shots)],
  ['conversion','射门转化率','percent','stats',ratio(m=>m.gf,m=>m.own.shots)],
  ['faced','被射门次数','two','stats',mean(m=>m.other.shots)],
  ['facedTarget','被射正次数','two','stats',mean(m=>m.other.shots_on_target)],
  ['clean','零封率','percent','all',mean(m=>+(m.ga===0))],
  ['possession','控球率','percent','stats',mean(m=>m.own.possession)],
  ['passes','传球成功率','percent','stats',ratio(m=>m.own.completed_passes,m=>m.own.passes)],
  ['yellow','每场黄牌','two','cards',mean(m=>m.cards.yellow)],
  ['red','38 场红牌','two','cards',mean(m=>SEASON*m.cards.red)],
  ['otherYellow','对手每场黄牌','two','cards',mean(m=>m.cards.otherYellow)],
 ];
 const PLAYER=[
  ['matches','出场次数','count'],['minutes','出场分钟','count'],['goals','进球','count'],['assists','助攻数','count'],['both','进球加助攻','count'],
  ['goals_90','每 90 分钟进球','two'],['assists_90','每 90 分钟助攻','two'],['both_90','每 90 分钟进球加助攻','two'],
  ['yellow','黄牌','count'],['yellow_90','每 90 分钟黄牌','two'],['red','红牌','count'],['red_90','每 90 分钟红牌','two'],
  ['own_goals','乌龙球','count'],['condition','终场体能','condition'],
 ];
 const PRESETS={
  overview:['总览',['n','points','win','draw','gf','ga','xgd','yellow'],['matches','minutes','goals','assists','both_90','yellow_90']],
  attack:['进攻与终结',['n','gf','xg','finishing','shots','target','accuracy','conversion','possession','passes'],['matches','minutes','goals','assists','goals_90','assists_90','both_90']],
  defence:['防守与零封',['n','ga','xga','clean','faced','facedTarget','draw','loss'],['matches','minutes','yellow','yellow_90','red_90','condition']],
  discipline:['纪律与体能',['n','points','yellow','red','otherYellow','ga','draw'],['matches','minutes','yellow','yellow_90','red','red_90','condition']],
  all:['全部指标',TEAM.map(([id])=>id),PLAYER.map(([id])=>id)],
 };
 const PLACES=[['ALL','全部位置'],['GK','门将'],['DEF','后卫'],['DM','后腰'],['MID','中场'],['AM','前腰'],['WING','边锋'],['FWD','前锋']];
 const STRENGTH={top:'最强的三分之一',middle:'中间的三分之一',bottom:'最弱的三分之一',stronger:'较强的对手',weaker:'较弱的对手'};
 // The names of the results page: the two sides of a comparison, or the one tactic played.
 const groupName=(job,group)=>isComparison(job)?comparedName(job,group):'本次战术';

 const STORE='fm27-analysis',ids=(columns,chosen,preset)=>Array.isArray(chosen)?columns.map(([id])=>id).filter(id=>chosen.includes(id)):preset;
 let choice={};
 try{choice=JSON.parse(localStorage.getItem(STORE))||{};}catch{choice={};}
 choice={preset:choice.preset in PRESETS?choice.preset:Array.isArray(choice.team)?null:'overview',team:ids(TEAM,choice.team,PRESETS.overview[1]),player:ids(PLAYER,choice.player,PRESETS.overview[2]),
  place:PLACES.some(([id])=>id===choice.place)?choice.place:'ALL',sort:PLAYER.some(([id])=>id===choice.sort?.key)?choice.sort:{key:'both',direction:-1},group:choice.group==='A'?'A':'B'};

 // Team figures ------------------------------------------------------------
 // A range over 38 matches says how well the mean is known. When all results are the same, their spread says nothing.
 function range(matches,read,scale=1){
  const error=matches.length?abError(matches,read):null;
  return error?.variance?abRange(abLevel(matches,read),Math.sqrt(error.variance),error.freedom).map(value=>value*scale):null;
 }
 function teamRow(matches){
  const sets={all:matches,xg:matches.filter(abMeasured),stats:matches.filter(m=>m.own&&m.other),cards:matches.filter(m=>m.cards)};
  return {values:Object.fromEntries(TEAM.map(([id,,,needs,value])=>[id,value(sets[needs])])),
   ranges:{points:range(matches,abPoints,SEASON)?.map(value=>Math.min(3*SEASON,Math.max(0,value))),xgd:range(sets.xg,abNet)}};
 }
 function cards(job,{run}){
  const events=run.events,side=job.schedule?.[run.variant]?.tested_side??0;
  if(!events?.collected||events.cards_verified_against_native_totals===false)return null;
  const count=(own,...kinds)=>events.cards.filter(card=>(card.player.side===side)===own&&kinds.includes(card.card)).length;
  return {yellow:count(true,'yellow','second_yellow'),red:count(true,'red','second_yellow'),otherYellow:count(false,'yellow','second_yellow')};
 }
 function teamSections(job,strength,group,all){
  const matches=all.filter(match=>match.group===group),league=match=>job.schedule?.[match.run.variant];
  const pick=(label,test,name=false)=>({label,name,matches:matches.filter(test)});
  const leagues=new Map(matches.map(league).filter(game=>game?.league_name).map(game=>[game.league_key??game.league_name,game.league_name]));
  return [
   ['对手实力',strength.map(part=>pick(STRENGTH[part.id],match=>part.keys.includes(match.key)))],
   ['联赛',[...leagues].map(([key,name])=>pick(name,match=>(league(match)?.league_key??league(match)?.league_name)===key,true))],
  ].map(([title,rows])=>({title,rows:rows.filter(row=>row.matches.length).map(row=>({label:row.label,name:row.name,...teamRow(row.matches)}))}))
   .filter(section=>section.rows.length>1);
 }
 function teamTables(job,{groups:played,strength}){
  const all=abFiltered(job,abMatches(job).matches).map(match=>({...match,cards:cards(job,match)}));
  const groups=['A','B'].filter(group=>played[group]&&all.some(match=>match.group===group));
  const sections={};
  return {groups,totals:Object.fromEntries(groups.map(group=>[group,teamRow(all.filter(match=>match.group===group))])),
   sections:group=>sections[group]??=teamSections(job,strength,group,all)};
 }

 // The card -----------------------------------------------------------------
 const show={count:value=>String(value),points:value=>value.toFixed(1),two:abNumber,signed:abSigned,percent:pct,condition:value=>value.toFixed(1)+'%'};
 const text=(format,value)=>value==null?'—':show[format](value);
 const button=(name,label,active)=>`<button type="button" class="button small ${active?'active':''}" data-analysis="${name}" aria-pressed="${active}">${label}</button>`;
 function teamTable(job,{totals,groups},sections,group){
  const columns=TEAM.filter(([id])=>choice.team.includes(id));
  const cell=(row,[id,,format])=>{
   const bounds=row.ranges[id],limits=id==='points'?bounds?.map(show.points).join(' ～ '):bounds&&abBounds(bounds);
   return `<td>${text(format,row.values[id])}${id in row.ranges?` <small>${limits||'—'}</small>`:''}</td>`;
  };
  const line=(row,label,name)=>`<tr><th scope="row"${name?' translate="no"':''}>${label}</th>${columns.map(column=>cell(row,column)).join('')}</tr>`;
  const title=label=>`<tr class="stat-group"><th scope="rowgroup" colspan="${columns.length+1}">${label}</th></tr>`;
  return `<div class="table-scroll" data-analysis-scroll="team"><table class="ab-table"><thead><tr><th>分组</th>${columns.map(([,label])=>`<th>${label}</th>`).join('')}</tr></thead>
   <tbody>${groups.map(key=>line(totals[key],groupName(job,key))).join('')}</tbody>
   ${sections.map(section=>`<tbody>${title(`${groupName(job,group)} · ${section.title}`)}${section.rows.map(row=>line(row,row.name?esc(row.label):row.label,row.name)).join('')}</tbody>`).join('')}</table></div>`;
 }
 function goalTimes(bands,total){
  if(!bands.matches)return '<p class="tiny muted">这些比赛没有可用的进球时间。</p>';
  const most=Math.max(...bands.rows.flatMap(row=>[row.scored_38,row.conceded_38]),.1),bar=(kind,value)=>`<i class="${kind}" style="height:${Math.round(value/most*46)}px"></i>`;
  return `<div class="analysis-bands">${bands.rows.map(row=>`<div><b>${row.band==='extra'?'加时赛':row.band}</b><span class="analysis-bars" aria-hidden="true">${bar('scored',row.scored_38)}${bar('conceded',row.conceded_38)}</span>
   <span>进 ${row.scored_38.toFixed(1)} 球</span><span>失 ${row.conceded_38.toFixed(1)} 球</span></div>`).join('')}</div>
   <p class="tiny muted">每 38 场的进球与失球，绿色为进球。补时进球计入所在半场的最后一段。</p>
   ${bands.matches<total?`<p class="tiny muted">依据 ${bands.matches} / ${total} 场，其余场次的进球时间与比分不符。</p>`:''}
   ${bands.unknown?`<p class="tiny muted">${bands.unknown} 个进球无法确定时段，未列入。</p>`:''}`;
 }
 function playerTable(job,data){
  if(!data.events)return '<p class="notice">本实验没有记录球员事件，因此没有红黄牌和球员数据。关闭“快速模式”后运行的比赛会记录。</p>';
  const columns=PLAYER.filter(([id])=>choice.player.includes(id)),{key,direction}=choice.sort;
  const sum=(a,b)=>a==null||b==null?null:a+b;
  const rows=data.players.map(row=>({...row,both:row.goals+row.assists,both_90:sum(row.goals_90,row.assists_90)}))
   .filter(row=>choice.place==='ALL'||row.position_group===choice.place)
   .sort((a,b)=>a[key]==null||b[key]==null?(a[key]==null)-(b[key]==null):direction*(a[key]-b[key]));
  const head=([id,label])=>sortHeader('sort:'+id,label,'',{key:'sort:'+key,direction},'analysis');
  const partial=data.events<data.matches||data.goals_used<data.events||data.cards_used<data.events;
  return `<div class="analysis-choices">${PLACES.map(([id,label])=>button('place:'+id,label,choice.place===id)).join('')}</div>
   ${rows.length?`<div class="table-scroll" data-analysis-scroll="players"><table class="ab-table"><thead><tr><th>球员</th><th>位置</th>${columns.map(head).join('')}</tr></thead><tbody>${rows.map(row=>`<tr><th scope="row" translate="no">${esc(resultPlayerName(row,row.variant,job)||'#'+row.native_id)}</th><td>${row.position?esc(eventPosition(row.position)):'—'}</td>${columns.map(([id,,format])=>`<td>${text(format,row[id])}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`:'<p class="tiny muted">这个位置没有球员出场。</p>'}
   ${partial?`<p class="tiny muted">进球和助攻来自 ${data.goals_used} / ${data.matches} 场，红黄牌来自 ${data.cards_used} / ${data.matches} 场。其余场次没有记录或未通过核对。</p>`:''}
   ${data.players.some(row=>row.matches&&row.minutes==null)?'<p class="tiny muted">这些比赛没有出场时间：只计首发，不算每 90 分钟数据。</p>':''}`;
 }
 function view(job,{data,tables}){
  if(!tables.groups.length)return '<p class="tiny muted">没有可分析的比赛。</p>';
  const group=tables.groups.includes(choice.group)?choice.group:tables.groups[0],part=data.groups[group],compare=tables.groups.length>1;
  const picker=(kind,title,columns)=>`<fieldset><legend>${title}</legend>${columns.map(([id,label])=>`<label><input type="checkbox" data-analysis="${kind}:${id}" ${choice[kind].includes(id)?'checked':''}>${label}</label>`).join('')}</fieldset>`;
  const sections=tables.sections(group);
  return `<div class="analysis-choices">${compare?tables.groups.map(key=>button('group:'+key,groupName(job,key),key===group)).join('')+'<i></i>':''}${Object.entries(PRESETS).map(([id,[label]])=>button('preset:'+id,label,choice.preset===id)).join('')}</div>
   <details data-fold-key="analysis columns"><summary>选择显示的列</summary>${picker('team','球队数据',TEAM)}${picker('player','球员数据',PLAYER)}</details>
   ${teamTable(job,tables,sections,group)}
   ${compare?'<p class="tiny muted">这些行描述已进行的比赛。A 与 B 是否有差别，由上方的对比表检验。</p>':''}
   <p class="tiny muted">小字为 95% 区间。${sections.length?'同时比较多行，出现个别突出的行是正常的。':''}</p>
   ${data.strength.length?`<details data-fold-key="analysis opponents"><summary>按实力分组的对手</summary>${data.strength.map(row=>`<p class="tiny"><b>${STRENGTH[row.id]}</b> <span translate="no">${row.names.map(esc).join(' · ')}</span></p>`).join('')}<p class="tiny muted">实力为首发十一人全部属性的平均值。</p></details>`:''}
   <h4>${groupName(job,group)} · 进球时段</h4>${goalTimes(part.bands,part.matches)}
   <h4>${groupName(job,group)} · 己方球员</h4>${playerTable(job,part)}`;
 }

 // Loading and redrawing -----------------------------------------------------
 const known=new Map(),keyOf=job=>[job.id,job.completed,job.status,splitQuery(abFilter(job))].join(':'),running=job=>['queued','running'].includes(job.status);
 const offered=job=>Boolean(job?.completed)&&!job.tactical_screen&&!job.attribute_screen&&!['setpiece_episode','season'].includes(job.experiment_type);
 function content(job){
  if(running(job))return '<p class="tiny muted">比赛结束后可以查看。</p>';
  const entry=known.get(keyOf(job));
  if(entry?.error)return `<p>${esc(entry.error)} <button type="button" class="button small" data-analysis="retry:1">重试</button></p>`;
  return entry?.tables?view(job,entry):'<p role="status">正在分析比赛…</p>';
 }
 function load(){
  const job=selectedJob;
  if(!offered(job)||running(job)||known.has(keyOf(job)))return;
  const entry={},query=splitQuery(abFilter(job));
  known.clear(); // only the experiment on the page is kept here; the server keeps its part
  known.set(keyOf(job),entry);
  api('/api/jobs/'+encodeURIComponent(job.id)+'/analytics'+(query&&'?'+query)).then(data=>{entry.tables=teamTables(job,data);entry.data=data;})
   .catch(error=>{entry.error=error.message;}).finally(draw);
 }
 const scrolled={};
 let focused=null,restoring=false;
 // What a redraw loses: the tables' own scroll position and the focused control.
 const remember=()=>{if(!restoring)for(const box of $$('[data-analysis-scroll]'))scrolled[box.dataset.analysisScroll]=box.scrollLeft;};
 function restore(){
  const put=()=>{
   restoring=false;
   for(const box of $$('[data-analysis-scroll]'))box.scrollLeft=scrolled[box.dataset.analysisScroll]||0;
   if(focused&&document.activeElement===document.body)$(`[data-analysis="${focused}"]`)?.focus({preventScroll:true});
  };
  put();
  // Again a moment later: fold.js has then opened the folds, and the English headings, which can be wider, are in.
  restoring=true;setTimeout(put);
 }
 function draw(){
  const box=$('#detailed-analysis');
  if(!box||!offered(selectedJob))return;
  remember();
  box.innerHTML=content(selectedJob);
  if(typeof FM27Fold!=='undefined')FM27Fold.apply($('#workspace'));
  restore();
 }
 function choose(name,on){
  const at=name.indexOf(':'),kind=name.slice(0,at),id=name.slice(at+1);
  if(kind==='retry')known.delete(keyOf(selectedJob));
  else if(kind==='preset')Object.assign(choice,{preset:id,team:PRESETS[id][1],player:PRESETS[id][2]});
  else if(kind==='sort')choice.sort={key:id,direction:choice.sort.key===id?-choice.sort.direction:-1};
  else if(kind==='team'||kind==='player')Object.assign(choice,{preset:null,[kind]:on?[...choice[kind],id]:choice[kind].filter(item=>item!==id)});
  else choice[kind]=id;
  try{localStorage.setItem(STORE,JSON.stringify(choice));}catch{}
  focused=name;
  if(kind==='retry')load();
  draw();
 }
 return {offered,content,load,draw,remember,restore,choose,teamRow,teamTables,focus:name=>{focused=name;}};
})();

{
 const previousResults=resultsView,previousBind=bind;
 const card=()=>view==='results'?$('[data-ab-details="analysis"]'):null;
 resultsView=function(){
  const html=previousResults();
  if(!detailedAnalysis.offered(selectedJob))return html;
  detailedAnalysis.remember(); // the old tables are still on the page
  // Strength groups need several opponents.
  const opponents=new Set(Object.values(selectedJob.schedule||{}).map(game=>game.opponent_key)).size;
  return html+abDetails('analysis',opponents>1?'详细分析：对手实力、进球时段与球员':'详细分析：进球时段与球员',`<div id="detailed-analysis" class="analysis">${detailsShown.get('analysis')?detailedAnalysis.content(selectedJob):''}</div>`);
 };
 bind=function(){
  previousBind();
  if(!card()?.open)return;
  detailedAnalysis.restore();
  detailedAnalysis.load();
 };
 document.addEventListener('toggle',event=>{
  if(event.target.dataset?.abDetails==='analysis'&&event.target.open&&card()){detailedAnalysis.load();if(!$('#detailed-analysis').innerHTML)detailedAnalysis.draw();}
 },true);
 document.addEventListener('click',event=>{
  const control=event.target.closest?.('button[data-analysis]');
  if(control)detailedAnalysis.choose(control.dataset.analysis);
 });
 document.addEventListener('change',event=>{
  if(event.target.matches?.('input[data-analysis]'))detailedAnalysis.choose(event.target.dataset.analysis,event.target.checked);
 });
 document.addEventListener('focusin',event=>detailedAnalysis.focus(event.target.closest?.('[data-analysis]')?.dataset.analysis??null));
}
