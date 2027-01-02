'use strict';

const historyBaselines=new Map();

function completedMatchResult(job){
 return job?.status==='complete'&&Number.isFinite(job.metrics?.B?.win_rate)&&job.metrics.B.n>0;
}

function historyBaseline(job, jobs, choice){
 // Compared only with the experiment the user picks.
 if(!completedMatchResult(job)||!choice)return null;
 const candidates=jobs.filter(other=>other.id!==job.id&&completedMatchResult(other)
  &&(other.experiment_type||'match')===(job.experiment_type||'match'));
 if(choice!=='auto')return candidates.find(other=>other.id===choice)||null;
 if(!job.comparison_context)return null;
 return candidates.filter(other=>other.created<job.created
  &&other.comparison_context?.settings===job.comparison_context.settings)
  .sort((a,b)=>b.created-a.created)[0]||null;
}

function resultDelta(value, base, digits, suffix='', lowerIsBetter=false, comparable=true){
 if(!Number.isFinite(value)||!Number.isFinite(base))return '';
 const delta=Number((value-base).toFixed(digits));
 const tone=!comparable||!delta?'neutral':(delta>0)!==lowerIsBetter?'up':'down';
 return `<small class="metric-delta ${tone}">${delta>0?'+':''}${delta.toFixed(digits)}${suffix}</small>`;
}

function tacticSnapshotLabel(job, group){
 const snapshot=job.tactic_snapshots?.[group];
 const legacy=job.experiment_type==='save_opponents'?null:job.variant_names?.[group];
 const name=snapshot?.name||legacy;
 const label=!isComparison(job)?'':comparedName(job,group);
 const title=name?`<strong translate="no">${tacticNameHtml(name,tacticLabelOf(job,group))}</strong>`:
  `<strong>${snapshot?'手动战术':'旧记录无战术名称'}</strong>`;
 return `<div class="tactic-snapshot">${label?`<small>${label}</small>`:''}${title}${
  snapshot?.team?`<span translate="no">${esc(snapshot.team)}</span>`:''
 }${snapshot?.opponent?`<span>对手 <span translate="no">${esc(snapshot.opponent.name||snapshot.opponent.team||'')}</span></span>`:''}</div>`;
}

// A/B comparison: one summary, then one row per opponent tactic.
const abT95=[12.706,4.303,3.182,2.776,2.571,2.447,2.365,2.306,2.262,2.228];
function abCritical(freedom){
 const n=Math.floor(freedom),z=1.959964;
 if(n<=10)return abT95[n-1];
 return z+(z**3+z)/(4*n)+(5*z**5+16*z**3+3*z)/(96*n**2)+(3*z**7+19*z**5+17*z**3-15*z)/(384*n**3);
}
const abMean=values=>values.length?values.reduce((sum,value)=>sum+value,0)/values.length:null;
function abRange(delta,error,freedom){
 const width=error?abCritical(freedom)*error:0;
 return [delta-width,delta+width];
}
// Matches from the tested team's side. With two rounds, only the latest one.
function abMatches(job){
 const rounds=job.test_rounds||[],runs=job.runs||[];
 const stage=[...rounds].reverse().find(round=>runs.some(run=>round.seeds.includes(run.seed)));
 const seeds=stage&&new Set(stage.seeds);
 const matches=[],qualities=job.run_conditions?.matchups?.length||1;
 for(const run of runs){
  if(seeds&&!seeds.has(run.seed))continue;
  const game=job.schedule?.[run.variant],group=game?.group??run.variant;
  if(group!=='A'&&group!=='B')continue;
  const side=game?.tested_side??0,entry=run.tactic_pool_entry,stats=run.statistics?.teams;
  matches.push({run,group,seed:run.played_seed??run.seed,venue:game?.venue??'H',quality:game?.matchup,qualities,
   key:String(entry?.index??game?.opponent_key??'current'),
   opponent:entry?.name??game?.opponent??job.tactic_snapshots?.[group]?.opponent?.name??'',share:entry?.probability,
   gf:run.result.score[side],ga:run.result.score[1-side],xg:stats?.[side]?.xg,xga:stats?.[1-side]?.xg,own:stats?.[side],other:stats?.[1-side]});
 }
 return {matches,stage};
}
// Team qualities count equally, however many matches of each are finished. With one quality every weight is 1.
function abQualities(matches){
 const parts=new Map();
 for(const match of matches){
  if(!parts.has(match.quality))parts.set(match.quality,[]);
  parts.get(match.quality).push(match);
 }
 return parts;
}
function abTotal(matches,read){
 const parts=abQualities(matches);
 return matches.reduce((sum,match)=>sum+matches.length/(parts.size*parts.get(match.quality).length)*read(match),0);
}
const abLevel=(matches,read)=>matches.length?abTotal(matches,read)/matches.length:null;
// The error of abLevel. Qualities are fixed, so only the spread within each one counts. They share
// their seeds, so matches with the same seed, opponent and venue are one block: its deviations are
// added up before squaring. With one quality this is the ordinary error of a mean.
function abError(matches,read){
 const parts=abQualities(matches),blocks=new Map();
 if(parts.size<(matches[0]?.qualities??1)||[...parts.values()].some(part=>part.length<2))return null;
 for(const part of parts.values()){
  const mean=abMean(part.map(read));
  for(const match of part){
   const key=JSON.stringify([match.key,match.venue,match.seed]);
   blocks.set(key,(blocks.get(key)??0)+(read(match)-mean)/(parts.size*part.length));
  }
 }
 // The quality with the fewest matches decides how well its spread, and so the whole error, is known.
 const n=Math.min(...[...parts.values()].map(part=>part.length));
 return {variance:n/(n-1)*[...blocks.values()].reduce((sum,value)=>sum+value**2,0),freedom:n-1};
}
const abNet=match=>match.xg-match.xga,abMeasured=match=>Number.isFinite(match.xg)&&Number.isFinite(match.xga);
const abPoints=match=>match.gf>match.ga?3:match.gf===match.ga?1:0;
// The 95% range of abLevel.
function abLevelRange(matches,read){
 const error=abError(matches,read);
 return error?abRange(abLevel(matches,read),Math.sqrt(error.variance),error.freedom):null;
}
// Points take three values only: a few matches that all ended alike say nothing about their spread, so they get no range.
const abPointsRange=range=>range&&range[1]>range[0]?range:null;
function abTactic(matches){
 const measured=matches.filter(abMeasured),count=test=>matches.filter(test).length;
 // A match gives 0 to 3 points, and so does the average.
 const points=abPointsRange(abLevelRange(matches,abPoints));
 return {n:matches.length,xg:abLevel(measured,m=>m.xg),xga:abLevel(measured,m=>m.xga),xgd:abLevel(measured,abNet),
  range:abLevelRange(measured,abNet),
  gf:abLevel(matches,m=>m.gf),ga:abLevel(matches,m=>m.ga),gd:abLevel(matches,m=>m.gf-m.ga),points:abLevel(matches,abPoints),
  pointsRange:points&&[Math.max(0,points[0]),Math.min(3,points[1])],
  wins:count(m=>m.gf>m.ga),draws:count(m=>m.gf===m.ga),losses:count(m=>m.gf<m.ga)};
}
// B minus A: per pair when both played the same quality, opponent, venue and seed, otherwise between the two averages.
function abDifference(matches){
 const pairs=new Map();
 for(const match of matches){
  const key=JSON.stringify([match.quality,match.key,match.venue,match.seed]);
  if(!pairs.has(key))pairs.set(key,{});
  pairs.get(key)[match.group]=match;
 }
 const complete=[...pairs.values()].filter(pair=>pair.A&&pair.B),paired=complete.length>0;
 const side=group=>paired?complete.map(pair=>pair[group]):matches.filter(match=>match.group===group);
 const a=abTactic(side('A')),b=abTactic(side('B')),result={paired,n:paired?complete.length:null,range:null,xgd:null,pointsRange:null};
 for(const key of ['xg','xga','gd','points','wins','draws','losses'])result[key]=a.n&&b.n?b[key]-a[key]:null;
 if(paired){
  const deltas=(pairs,read)=>pairs.map(pair=>({...pair.B,delta:read(pair.B)-read(pair.A)})),change=pair=>pair.delta;
  const net=deltas(complete.filter(pair=>abMeasured(pair.A)&&abMeasured(pair.B)),abNet);
  result.xgd=abLevel(net,change);result.range=abLevelRange(net,change);
  result.pointsRange=abPointsRange(abLevelRange(deltas(complete,abPoints),change));
  return result;
 }
 if(a.xgd!=null&&b.xgd!=null)result.xgd=b.xgd-a.xgd;
 const welch=(delta,test,read)=>{
  const [x,y]=['A','B'].map(group=>abError(side(group).filter(test),read));
  if(!x||!y)return null;
  const p=x.variance,q=y.variance;
  return abRange(delta,Math.sqrt(p+q),p+q?(p+q)**2/(p*p/x.freedom+q*q/y.freedom):1);
 };
 result.range=welch(result.xgd,abMeasured,abNet);
 result.pointsRange=abPointsRange(welch(result.points,()=>true,abPoints));
 return result;
}
function abRow(matches){
 return {a:abTactic(matches.filter(m=>m.group==='A')),b:abTactic(matches.filter(m=>m.group==='B')),d:abDifference(matches)};
}
function abOpponents(matches){
 const groups=new Map();
 for(const match of matches){
  if(!groups.has(match.key))groups.set(match.key,[]);
  groups.get(match.key).push(match);
 }
 return [...groups].map(([key,part])=>({key,name:part[0].opponent,share:part[0].share,part,...abRow(part)}));
}
// What the filter above the tables of two tactics leaves, per experiment; everything until something is chosen.
const abFilters=new Map();
const abFilter=job=>isComparison(job)&&abFilters.get(job.id)||splitAll();
function abFiltered(job,matches){
 const {quality}=abFilter(job);
 return quality?matches.filter(match=>match.quality===quality).map(match=>({...match,qualities:1})):matches;
}
// One row per team quality, when more than one was played.
function abQualityRows(job,matches){
 const only=abFilter(job).quality;
 return (job.run_conditions?.matchups||[]).filter(({id})=>!only||id===only).map(quality=>{
  const part=matches.filter(match=>match.quality===quality.id).map(match=>({...match,qualities:1}));
  return {key:'quality-'+quality.id,quality,part,...abRow(part)};
 });
}
const abQualityName=({quality})=>`${labMatchupNames[quality.id]} <small>CA ${quality.tested_ca} 对 ${quality.opponent_ca}</small>`;
// Kept outside the page so they survive refreshes during a run.
let abSort=null;
const abOpen=new Set();
const abNumber=value=>value==null?'—':fmt(Math.abs(value)<.005?0:value);
const abSigned=value=>value==null?'—':(value>=.005?'+':'')+abNumber(value);
const abWhole=value=>value==null?'—':(value>0?'+':'')+value;
const abBounds=range=>range?`${abSigned(range[0])} ～ ${abSigned(range[1])}`:'—';
const abTone=range=>!range?'':range[0]>0?'up':range[1]<0?'down':'';
// The filter above the tables of a result: its team quality, where the run played more than one.
// ``chosen`` is {quality}, '' for all of them. What the tables show under a filter is up to the result.
const splitAll=()=>({quality:''});
// A filter as the server reads it; empty when it leaves everything.
const splitQuery=filter=>Object.entries(filter).filter(([,value])=>value).map(([name,value])=>`${name}=${encodeURIComponent(value)}`).join('&');
function splitFilter(qualities,chosen){
 return qualities.length<2?'':`<label>球队实力 ${select([{id:'',label:'全部'},...qualities.map(id=>({id,label:labMatchupNames[id]}))],chosen.quality,'data-split="quality"')}</label>`;
}
// An estimated points gap with its range; that of a run with home matches only is named so.
const abEstimate=([gap,...bounds],matches)=>
 `<span>${matches.length&&matches.every(match=>match.venue==='H')?'每个主场':'每场'}约 ${abSigned(gap)}（95% 区间 ${abBounds(bounds)}）</span>`;
// Matches are still to come: what those played so far say is shown as the state so far, the verdict comes with the last.
const abPlaying=({status})=>['queued','running','paused'].includes(status);
// The estimated points gap decides where the server could work it out (desktop_points.py); otherwise the net xG does.
function abVerdict(job,{range,n,xgd},matches){
 const estimate=job.points_gap,playing=abPlaying(job);
 if(estimate){
  const [gap,...bounds]=estimate,tone=abTone(bounds);
  const verdict=playing?tone==='up'?'目前估计积分：B 领先':tone?'目前估计积分：B 落后':'目前估计积分没有明确差别：'
   :tone==='up'?'估计积分：B 更好':tone?'估计积分：B 更差':'估计积分没有明确差别：';
  return [tone,`<span>${verdict}</span> ${abEstimate(estimate,matches)}`];
 }
 // The server never stored an estimate for what was finished before version 19; null is too few matches or no shots.
 const note=estimate===undefined&&!playing?'按净 xG 判断：此实验早于版本 19':estimate===null&&n<catalog.points.least?`估计积分需要每套至少 ${catalog.points.least} 场`:'';
 const gap=playing&&range?' '+abEstimate([xgd,...range],matches):'';
 return [abTone(range),`<span>${abNetVerdict(range,playing)}</span>${gap}${note?` <small>${note}</small>`:''}`];
}
function abNetVerdict(range,playing){
 if(!range)return '比赛太少，还不能给出 95% 区间';
 if(range[0]>0)return playing?'目前净 xG：B 领先':'净 xG：B 更好';
 if(range[1]<0)return playing?'目前净 xG：B 落后':'净 xG：B 更差';
 return playing?'目前净 xG 没有明确差别：':'净 xG 没有明确差别';
}
function abSorted(rows){
 if(!abSort)return rows;
 const [part,field]=abSort.key.split('.'),value=row=>field?row[part][field]:row.name;
 return [...rows].sort((x,y)=>{
  const a=value(x),b=value(y);
  if(a==null||b==null)return (a==null)-(b==null);
  return abSort.direction*(field?a-b:a.localeCompare(b,FM27I18n.language));
 });
}
const abBoundsPlain=range=>range?`${abNumber(range[0])} ～ ${abNumber(range[1])}`:'—';
const abColumns=[['n','场数'],['points','实得积分'],['xgd','净 xG'],['xg','xG'],['xga','对手 xG']];
// unfold gives the lines under an open row, as [label, row]. They are only worked out for open rows.
// estimate gives the estimated points of a row, [gap, low, high], where the server worked them out.
function abBreakdown(matches,rows,title,name,sortable,unfold,estimate){
 const help='每场 B 减 A。';
 const header=(key,label,first='')=>sortable?sortHeader(key,label,first,abSort,'ab-sort'):`<th ${first}>${label}</th>`;
 const estimated=row=>{const gap=estimate(row),[value,...bounds]=gap||[];return `<td class="ab-first ab-estimate ab-delta ${gap?abTone(bounds):''}">${gap?`${abSigned(value)}<small>${abBounds(bounds)}</small>`:'—'}</td>`;},first=estimate?'':'class="ab-first"';
 const cells=row=>`${estimate?estimated(row):''}<td ${first}>${abSigned(row.d.points)}</td><td>${abBounds(row.d.pointsRange)}</td><td class="ab-delta ${abTone(row.d.range)}">${abSigned(row.d.xgd)}</td><td>${abBounds(row.d.range)}</td>`
  +['a','b'].map(group=>abColumns.map(([key],index)=>`<td${index?'':' class="ab-first"'}>${key==='n'?row[group].n.toLocaleString('en-US'):key==='xgd'?abSigned(row[group][key]):abNumber(row[group][key])}</td>`).join('')).join('');
 const line=(row,label,lines)=>{
  const open=Boolean(lines)&&abOpen.has(row.key);
  return `<tr><th scope="row">${lines?`<button type="button" class="ab-toggle" data-ab-open="${esc(row.key)}" aria-expanded="${open}"><i aria-hidden="true">${open?'▾':'▸'}</i>${label}</button>`:label}</th>${cells(row)}</tr>`
   +(open?lines(row).map(([label,part])=>`<tr class="ab-sub"><th scope="row">${label}</th>${cells(part)}</tr>`).join(''):'');
 };
 const total={key:'total',part:matches,...abRow(matches)};
 return `<div class="table-scroll"><table class="ab-table${estimate?' ab-estimated':''}"><thead><tr><th rowspan="2" ${sortable&&abSort?.key==='name'?`aria-sort="${abSort.direction>0?'ascending':'descending'}"`:''}>${header('name',title).replace(/^<th[^>]*>|<\/th>$/g,'')}</th><th colspan="${estimate?5:4}" class="ab-first" title="${help}">B − A</th><th colspan="${abColumns.length}" class="ab-first">A</th><th colspan="${abColumns.length}" class="ab-first">B</th></tr>
  <tr>${estimate?`<th class="ab-first" title="${help}">估计积分</th>`:''}${header('d.points','实得积分',`${first} title="${help}"`)}<th title="${help}">95% 区间</th>${header('d.xgd','净 xG',`title="${help}"`)}<th title="${help}">95% 区间</th>${['a','b'].map(group=>abColumns.map(([key,label],index)=>header(`${group}.${key}`,label,index?'':'class="ab-first"')).join('')).join('')}</tr></thead>
  <tbody>${(sortable?abSorted(rows):rows).map(row=>line(row,name(row),row.part.length?unfold:null)).join('')}</tbody>${rows.length>1?`<tfoot>${line(total,'合计')}</tfoot>`:''}</table></div>`;
}
const abOpponentName=row=>`<span translate="no">${esc(row.name||FM27I18n.translate('当前对手'))}</span>${row.share==null?'':` <small>${pct(row.share)}</small>`}`;
// An opponent unfolds to its result at each team quality, when more than one was played.
function abOpponentTable(job,matches){
 const lines=job.run_conditions?.matchups?.length>1&&!abFilter(job).quality?row=>abQualityRows(job,row.part).map(part=>[abQualityName(part),part]):null;
 return abBreakdown(matches,abOpponents(matches),'对手战术',abOpponentName,true,lines);
}
// One tactic per line: points and xG difference with their ranges first, then what they are made of.
const abLineHead=first=>`<thead><tr><th>${first}</th><th>场数</th><th>场均实得积分</th><th>95% 区间</th><th>场均净 xG</th><th>95% 区间</th><th>xG</th><th>对手 xG</th><th>场均净胜球</th><th>胜 / 平 / 负</th></tr></thead>`;
const abLine=(t,label)=>`<tr><th scope="row">${label}</th><td>${t.n.toLocaleString('en-US')}</td><td>${abNumber(t.points)}</td><td>${abBoundsPlain(t.pointsRange)}</td><td>${abSigned(t.xgd)}</td><td>${abBounds(t.range)}</td><td>${abNumber(t.xg)}</td><td>${abNumber(t.xga)}</td><td>${abSigned(t.gd)}</td><td>${t.wins} / ${t.draws} / ${t.losses}</td></tr>`;
// The same for a run of one tactic: its result against each quality, and against each opponent of a mix.
function qualityReport(job){
 const {matches}=abMatches(job),qualities=matches.length?abQualityRows(job,matches):[],opponents=abOpponents(matches);
 const table=(title,first,rows,name)=>`<section class="card ab-report"><div class="card-head"><h3>${title}</h3></div><div class="table-scroll"><table class="ab-table">${abLineHead(first)}
  <tbody>${rows.map(row=>abLine(row.b,name(row))).join('')}</tbody><tfoot>${abLine(abTactic(matches),'合计')}</tfoot></table></div></section>`;
 return (qualities.length?table('各球队实力的结果','球队实力',qualities,abQualityName):'')
  +(opponents.length>1?table('各对手战术的结果','对手战术',opponents,abOpponentName):'');
}
function abReport(job){
 const {matches:all,stage}=abMatches(job);
 if(!all.length)return '';
 // The verdict rests on all matches, the tables on those the filter leaves.
 const matches=abFiltered(job,all),total=abRow(matches),d=total.d;
 const qualities=abQualityRows(job,matches),opponents=new Set(all.map(match=>match.key)).size>1;
 const filter=splitFilter((job.run_conditions?.matchups||[]).map(({id})=>id),abFilter(job));
 // A team quality unfolds to its result against each opponent, sorted like the opponent table.
 const against=opponents?row=>abSorted(abOpponents(row.part)).map(part=>[abOpponentName(part),part]):null;
 const gaps=job.points_gaps||{},chosen=splitQuery(abFilter(job)),estimate=row=>row.key==='total'?gaps[chosen]:row.quality&&gaps['quality='+row.quality.id];
 const tables=qualities.length?abBreakdown(matches,qualities,'球队实力',abQualityName,false,against,qualities.some(estimate)?estimate:null):'';
 const name=group=>job.tactic_snapshots?.[group]?.name;
 const row=(group,label)=>abLine(total[group],label+(name(group.toUpperCase())?' '+tacticNameHtml(name(group.toUpperCase()),tacticLabelOf(job,group.toUpperCase())):''));
 const [tone,verdict]=abVerdict(job,abDifference(all),all),part=chosen&&gaps[chosen];
 // What the verdict rests on, and why these matches have no estimate of their own.
 const partNote=!chosen?'':' <span>结论按全部比赛得出，不随筛选改变。</span>'+(job.points_gap&&!part&&Math.min(total.a.n,total.b.n)<catalog.points.least?` <span>按此筛选每套不足 ${catalog.points.least} 场：没有估计积分。</span>`:'');
 return `<section class="card ab-report"><div class="card-head"><h3>${job.setups?'两套方案对比（A/B）':'两套战术对比'}</h3>${stage?`<span class="tag">${esc(stage.name)}</span>`:''}<strong class="ab-verdict ${tone}" role="status"${abPlaying(job)?' title="还会变化：全部比赛完成后才有最终结论。"':''}>${verdict}</strong></div>
  ${filter?`<div class="combined-tools ab-filter">${filter}${part?`<span class="tiny"><span>所选比赛的估计积分，B − A：</span> ${abEstimate(part,matches)}</span>`:''}${partNote&&`<span class="tiny muted">${partNote}</span>`}</div>`:''}
  <div class="table-scroll"><table class="ab-table ab-summary">${abLineHead(job.setups?'所用方案':'战术')}<tbody>
  ${row('a',comparedName(job,'A'))}${row('b',comparedName(job,'B'))}<tr class="ab-difference"><th scope="row">B − A</th><td>${d.n==null?'—':`${d.n.toLocaleString('en-US')} 对`}</td><td>${abSigned(d.points)}</td><td>${abBounds(d.pointsRange)}</td><td class="ab-delta ${abTone(d.range)}">${abSigned(d.xgd)}</td><td>${abBounds(d.range)}</td><td>${abSigned(d.xg)}</td><td>${abSigned(d.xga)}</td><td>${abSigned(d.gd)}</td><td>${abWhole(d.wins)} / ${abWhole(d.draws)} / ${abWhole(d.losses)}</td></tr></tbody></table></div>${job.setups?setupReport(job):''}
  ${tables}${opponents?abOpponentTable(job,matches):''}</section>`;
}
// Every figure comes from what the engine reports for a team in every mode: score, xG, shots, shots on
// target, passes, completed passes and possession. Ratios are ratios of totals. A figure is read for one
// team from its own side of the match, so the same line serves both teams.
const statMean=read=>matches=>{const total=abTotal(matches,read);return Number.isFinite(total)?total/matches.length:null;};
const statRatio=(read,base)=>matches=>{const total=abTotal(matches,base);return total?abTotal(matches,read)/total:null;};
const statAttack=[
 ['进球',statMean(m=>m.gf)],
 ['xG',statMean(m=>m.own.xg)],
 ['射门次数',statMean(m=>m.own.shots)],
 ['射正',statMean(m=>m.own.shots_on_target)],
 ['射正率',statRatio(m=>m.own.shots_on_target,m=>m.own.shots),'percent'],
 ['每次射门 xG',statRatio(m=>m.own.xg,m=>m.own.shots),'small'],
];
const statCleanSheets=['零封率',statMean(m=>+(m.ga===0)),'percent'];
const statDefence=[
 ['失球',statMean(m=>m.ga)],
 ['对手 xG',statMean(m=>m.other.xg)],
 statCleanSheets,
 ['被射门次数',statMean(m=>m.other.shots)],
 ['被射正',statMean(m=>m.other.shots_on_target)],
 ['每次被射门 xG',statRatio(m=>m.other.xg,m=>m.other.shots),'small'],
];
const statBall=[
 ['控球率',statMean(m=>m.own.possession),'percent'],
 ['传球次数',statMean(m=>m.own.passes)],
 ['成功传球',statMean(m=>m.own.completed_passes)],
 ['传球成功率',statRatio(m=>m.own.completed_passes,m=>m.own.passes),'percent'],
];
const statOther=match=>({...match,gf:match.ga,ga:match.gf,own:match.other,other:match.own});
function statText(value,kind,signed=false){
 if(value==null)return '—';
 const text=kind==='percent'?pct(value):kind==='small'?value.toFixed(3):fmt(value);
 if(!signed)return text;
 // A difference between two percentages is in percentage points.
 const change=text.replace('%',' pp');
 return Number.parseFloat(text)===0?change.replace('-',''):(value>0?'+':'')+change;
}
// The team quality whose figures are shown, per experiment of one tactic; all of them together until one is chosen.
// Two tactics have one filter for all their tables (abFilter).
const statQuality=new Map();
function matchStatistics(job){
 const compare=isComparison(job),played=abFiltered(job,abMatches(job).matches).filter(match=>match.own&&match.other);
 if(!played.length)return '<p class="tiny muted ab-note">没有球队统计</p>';
 const qualities=compare?[]:(job.run_conditions?.matchups||[]).filter(({id})=>played.some(match=>match.quality===id)),chosen=qualities.length&&statQuality.get(job.id)||'';
 const matches=chosen?played.filter(match=>match.quality===chosen):played;
 // The two teams on the board are both of interest; otherwise the opponent is only what the tactic allows.
 const both=!compare&&!job.tactic_pool?.enabled&&job.experiment_type!=='save_opponents';
 const teams=both?[matches,matches.map(statOther)]:[matches],groups=compare?['A','B']:['B'];
 const row=([label,read,kind])=>`<tr><th scope="row">${label}</th>${teams.map(part=>{
  const values=groups.map(group=>{const own=part.filter(match=>match.group===group);return own.length?read(own):null;});
  const delta=compare&&values[0]!=null&&values[1]!=null?values[1]-values[0]:null;
  return values.map(value=>`<td>${statText(value,kind)}</td>`).join('')+(compare?`<td>${statText(delta,kind,true)}</td>`:'');
 }).join('')}</tr>`;
 const columns=compare?['A','B','B − A']:both?['己方','对手']:['己方'];
 const head=`<tr><th>场均</th>${columns.map(name=>`<th>${name}</th>`).join('')}</tr>`;
 const rows=both?[...statAttack,statCleanSheets,...statBall].map(row).join(''):[['进攻端',statAttack],['防守端',statDefence],['球权',statBall]]
  .map(([title,part])=>`<tr class="stat-group"><th scope="colgroup" colspan="${columns.length+1}">${title}</th></tr>${part.map(row).join('')}`).join('');
 const choice=qualities.length>1?`<label class="stat-quality">球队实力 ${select([{id:'',label:'合计'},...qualities.map(({id})=>({id,label:labMatchupNames[id]}))],chosen,'data-stat-quality')}</label>`:'';
 return `<div class="stat-compact">${choice}<div class="table-scroll"><table class="ab-table"><thead>${head}</thead><tbody>${rows}</tbody></table></div></div>`;
}
const detailsShown=new Map();
function abDetails(key,label,body){
 return `<details class="card ab-more" data-ab-details="${key}" ${detailsShown.get(key)?'open':''}><summary>${label}</summary>${body}</details>`;
}

function experimentOverview(job){
 if(job.attribute_screen||job.tactical_screen)return '';
 const compare=isComparison(job),a=job.tactic_snapshots?.A,b=job.tactic_snapshots?.B;
 const sameName=compare&&a?.strategy&&b?.strategy&&a.name===b.name;
 const snapshotNote=sameName&&!job.setups?`<p class="tiny muted tactic-snapshot-note">${a.strategy===b.strategy?
  'A、B 的战术设置相同':'A、B 同名，战术设置有改动'}</p>`:'';
 const snapshots=`<div class="tactic-snapshots">${compare?tacticSnapshotLabel(job,'A'):''}
  ${tacticSnapshotLabel(job,'B')}</div>${snapshotNote}`;
 if(job.experiment_type==='setpiece_episode'||!job.metrics?.B)return snapshots;
 const choice=historyBaselines.get(job.id);
 const baseline=historyBaseline(job,history,choice);
 const current=job.metrics.B, previous=baseline?.metrics.B;
 const settings=job.comparison_context?.settings;
 const comparable=!!settings&&baseline?.comparison_context?.settings===settings;
 const sameSample=comparable&&baseline.comparison_context.sample===job.comparison_context.sample;
 const difference=(value,base,digits,suffix='',lowerIsBetter=false)=>previous?
  resultDelta(value,base,digits,suffix,lowerIsBetter,comparable):'';
 const side=job.schedule?'己方胜率':'主队胜率';
 const scope=careerResultScope(job);
 const mode=baseline?(sameSample?'相同种子及对手安排':comparable?'不同种子或对手安排':
  '比赛设置不同或旧记录缺少校验信息'):'';
 const details=baseline?`<span>历史对照 <b translate="no">${esc(FM27I18n.label(baseline.name)||baseline.id)}</b>
  · 本次 ${current.n} 场／历史 ${previous.n} 场 · ${mode}</span>`:'';
 const controls=completedMatchResult(job)?`<div class="history-compare">${details}
  <button type="button" class="button small" id="choose-history-baseline">选择历史对照</button></div>`:'';
 // The A/B report above already gives both tactics' figures with their ranges.
 const figures=compare?null:abTactic(abMatches(job).matches);
 const range=text=>`<div class="sub">${text==='—'?'比赛太少，还不能给出 95% 区间':`95% 区间 ${text}`}</div>`;
 const points=figures?.points??current.points;
 const goals=(scored,conceded)=>`${fmt(scored)}${difference(scored,previous?.goals_for,2)}
    <span class="muted">/ ${fmt(conceded)}</span>${difference(conceded,previous?.goals_against,2,'',true)}`;
 const lead=`<div class="card metric"><small>场均实得积分</small><strong>${fmt(points)}${difference(points,previous?.points,2)}</strong>
    ${figures?range(abBoundsPlain(figures.pointsRange)):'<div class="sub">胜 3 分 · 平 1 分</div>'}</div>`+(figures?.xgd==null?'':`
   <div class="card metric"><small>场均净 xG</small><strong>${abSigned(figures.xgd)}</strong>
    ${range(abBounds(figures.range))}</div>
   <div class="card metric"><small>场均 xG / 对手 xG</small><strong>${abNumber(figures.xg)} <span class="muted">/ ${abNumber(figures.xga)}</span></strong>
    <div class="sub">进球 / 失球 ${goals(figures.gf,figures.ga)}</div></div>`);
 const overview=`${!scope?'':`<h3 class="result-round-scope">${scope==='复测'&&!compare?`只计第二轮：${current.n} / ${job.runs?.length||job.completed} 场`:`主统计 · ${scope}`}</h3>`}
  <div class="metric-grid">
   ${lead}<div class="card metric"><small>${side}</small><strong>${pct(current.win_rate)}${difference(current.win_rate*100,previous?.win_rate*100,1,' 个百分点')}</strong>
    <div class="sub">95% 区间 ${pct(current.win_interval[0])} ～ ${pct(current.win_interval[1])}</div></div>
   <div class="card metric"><small>胜 / 平 / 负</small><strong>${current.wins} <span class="muted">/ ${current.draws} / ${current.losses}</span></strong>
    <div class="sub">${current.n.toLocaleString('en-US')} 场有效完整比赛</div></div>
   ${figures?.xgd==null?`<div class="card metric"><small>场均进球 / 失球</small><strong>${goals(current.goals_for,current.goals_against)}</strong></div>`:''}
  </div>${snapshots}${controls}`;
 if(!compare)return overview+qualityReport(job)+(job.runs?.length?abDetails('statistics','更多统计',matchStatistics(job)):'');
 const more=job.runs?.length?abDetails('more','更多统计',matchStatistics(job)+(job.tactic_pool?.enabled?poolCard(job.tactic_pool):'')
  +(job.experiment_type==='save_opponents'?careerOpponentTable(job,careerOpponentMetrics(job)):'')):'';
 return abReport(job)+more+abDetails('history','B 的胜率与历史对照',overview);
}

// When an experiment was made: the day in words where it is near, and the time to the minute.
function historyTime(created,now=new Date()){
 const made=new Date(created*1000),language=window.FM27I18n.language,midnight=date=>new Date(date.getFullYear(),date.getMonth(),date.getDate());
 const days=Math.round((midnight(now)-midnight(made))/864e5),time=made.toLocaleTimeString(language,{hour:'2-digit',minute:'2-digit'});
 return `${days===0?FM27I18n.translate('今天'):days===1?FM27I18n.translate('昨天'):made.toLocaleDateString(language,made.getFullYear()===now.getFullYear()?{day:'numeric',month:'short'}:{day:'numeric',month:'short',year:'numeric'})} ${time}`;
}
const historyState={complete:'已完成',cancelled:'已取消',interrupted:'已中断',paused:'已暂停',error:'有比赛失败',queued:'等待中',running:'进行中'};
function openExperimentPicker(baseline){
 const id=selectedJob.id;
 const jobs=baseline?history.filter(job=>historyBaseline(selectedJob,[job],job.id)):history;
 const choice=historyBaselines.get(id);
 const dialog=document.createElement('dialog');
 dialog.className='experiment-picker';
 dialog.innerHTML=`<h2>${baseline?'选择历史对照':'历史实验'}</h2>
  <input type="search" aria-label="查找实验" placeholder="按名称搜索" data-filter>
  ${baseline?`<div class="experiment-picker-options">
   <button type="button" class="button small ${choice==='auto'?'active':''}" data-baseline="auto">自动选最近的同设置实验</button>
   <button type="button" class="button small ${choice?'':'active'}" data-baseline="off">关闭历史对照</button></div>`:''}
  ${baseline?'':'<div data-result-filters></div>'}<div class="experiment-picker-list">${jobs.map(job=>`<button type="button" class="button ${job.id===(baseline?choice:id)?'active':''}" data-experiment="${esc(job.id)}" data-old-name="${esc(job.old_name||'')}">
   <span translate="no">${esc(FM27I18n.label(job.name)||job.id)}</span><small>${job.status==='complete'||!historyState[job.status]?'':`<b>${historyState[job.status]}</b> · `}${esc(FM27I18n.translate(jobProgress(job)))} · ${[historyTime(job.created),...runConditionsText(job).map(part=>esc(FM27I18n.translate(part)))].join(' · ')}</small></button>`).join('')||'<p>没有可选择的实验</p>'}<p class="muted" data-no-match hidden>没有符合的实验</p></div>
  <div class="dialog-actions"><button type="button" class="button" data-close>关闭</button></div>`;
 const entries=[...dialog.querySelectorAll('[data-experiment]')];let search='';
 dialog.querySelector('[data-filter]').oninput=event=>{
  search=event.target.value.trim().toLocaleLowerCase();narrow();
 };
 const narrow=()=>{
  entries.forEach((button,index)=>button.hidden=!(button.textContent+' '+(button.dataset.oldName||'')).toLocaleLowerCase().includes(search)||!baseline&&!resultExperimentShown(jobs[index]));
  dialog.querySelector('[data-no-match]').hidden=!entries.length||entries.some(button=>!button.hidden);
 };
 if(!baseline)resultFilterBind(dialog.querySelector('[data-result-filters]'),narrow);
 const applyChoice=value=>{
  if(value===undefined)historyBaselines.delete(id);else historyBaselines.set(id,value);
  dialog.close();
  render();
 };
 for(const button of dialog.querySelectorAll('[data-baseline]')){
  button.onclick=()=>applyChoice(button.dataset.baseline==='auto'?'auto':undefined);
 }
 for(const button of entries)button.onclick=async()=>{
  if(baseline)return applyChoice(button.dataset.experiment);
  dialog.close();
  window.scrollTo(0,0);
  await openJob(button.dataset.experiment);
 };
 dialog.querySelector('[data-close]').onclick=()=>dialog.close();
 dialog.onclose=()=>dialog.remove();
 document.body.append(dialog);
 dialog.showModal();
}

const historyPickerBind=bind;
bind=function(){
 historyPickerBind();
 const button=$('#open-experiment-history');
 if(button)button.onclick=()=>openExperimentPicker(false);
 const baseline=$('#choose-history-baseline');
 if(baseline)baseline.onclick=()=>openExperimentPicker(true);
};

document.addEventListener('click',event=>{
 const sort=event.target.closest?.('[data-ab-sort]'),toggle=event.target.closest?.('[data-ab-open]');
 if(!sort&&!toggle)return;
 const section=event.target.closest('.ab-report'),scroll=()=>$$('.ab-report .table-scroll'),left=scroll().map(box=>box.scrollLeft);
 let focus;
 if(sort){
  const key=sort.dataset.abSort,first=key==='name'?1:-1;
  abSort=abSort?.key!==key?{key,direction:first}:abSort.direction===first?{key,direction:-first}:null;
  focus=`[data-ab-sort="${key}"]`;
 }else{
  const key=toggle.dataset.abOpen;
  abOpen.has(key)?abOpen.delete(key):abOpen.add(key);
  focus=`[data-ab-open="${key}"]`;
 }
 section.outerHTML=abReport(selectedJob);
 scroll().forEach((box,index)=>box.scrollLeft=left[index]);
 $(focus).focus({preventScroll:true});
});
document.addEventListener('change',event=>{
 const menu=event.target;
 if(!menu.dataset?.split||!menu.closest('.ab-filter'))return;
 const left=$$('.ab-report .table-scroll').map(box=>box.scrollLeft);
 abFilters.set(selectedJob.id,{...abFilter(selectedJob),[menu.dataset.split]:menu.value});
 render(); // also the tables further down
 $$('.ab-report .table-scroll').forEach((box,index)=>{box.scrollLeft=left[index]??0;});
 $(`.ab-filter [data-split="${menu.dataset.split}"]`).focus({preventScroll:true});
});
document.addEventListener('change',event=>{
 if(!event.target.matches?.('[data-stat-quality]'))return;
 statQuality.set(selectedJob.id,event.target.value);
 event.target.closest('.stat-compact').outerHTML=matchStatistics(selectedJob);
 $('[data-stat-quality]').focus();
});
document.addEventListener('toggle',event=>{
 const key=event.target.dataset?.abDetails;
 if(key)detailsShown.set(key,event.target.open);
},true);
