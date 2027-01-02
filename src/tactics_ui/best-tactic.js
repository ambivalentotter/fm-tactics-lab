'use strict';
// Find best tactic: its names and its results. The page itself is best-page.js.
tacticalLabNames.best='寻找最佳战术';
const bestKinds=[['role','角色'],['position','位置'],['player','个人指令'],['team','球队指令与心态']];
const bestPhases=['有球','无球'];
const bestDepths=[2500,5000,10000];
const bestCount=value=>Number(value).toLocaleString('en-US');
const bestSigned=value=>{const text=value.toFixed(2);return Number(text)>0?'+'+text:text.replace('-0.00','0.00');};

// One change is one row. The position a player has stands beside the name, so the cells repeat none but a new one. Two players who swap places are one change of two options.
const bestNew=option=>option.kind==='cell'?(option.position===(option.baseline_position||option.position)?'':desktopPositionNames[option.position]+' · ')+rowText(option,option.option):optionTitle(option,option.kind);
function bestChange(...options){
 const swap=options.length>1,phase=options[0].phase,name=option=>`<span translate="no">${esc(option.player)}</span>`;
 const each=cell=>options.map(option=>swap?`<div>${cell(option)}</div>`:cell(option)).join('');
 return `<tr><td><small>${phase==null?'':phase?'无球':'有球'}</small></td>
 <td>${each(option=>option.player?`${name(option)}<small>${esc(desktopPositionNames[option.baseline_position||option.position])}</small>`:'球队')}</td>
 <td>${swap?'<small>互换位置</small>':''}${each(option=>`${swap?name(option):option.kind==='cell'?`<small>${esc(option.group)}</small>`:''}<b>${esc(bestNew(option))}</b>${option.adjustments.length?`<small>恢复角色预设 · ${option.adjustments.map(esc).join('、')}</small>`:''}`)}</td>
 <td>${each(option=>(swap?name(option)+' ':'')+`<span>${esc(rowText(option,option.baseline_option))}</span>`)}</td></tr>`;
}
// The changes of a tactic as the user reads them; reports saved before there were swaps list options only.
const bestChanges=found=>found.changes??found.options.map(option=>[option]);
// The proof against each opponent, and at each team quality if there are several; home and away count together. The
// server estimates the points of such a row (desktop_best_tactic.proof_look); reports saved before it did have none.
function bestOpponents(blocks,contexts){
 const rows=new Map();
 for(const {context,matches,estimate=null,...figures} of blocks){
  const {opponent,matchup,base}=contexts[context],key=base??JSON.stringify([opponent,matchup]);
  if(!rows.has(key))rows.set(key,{opponent,matchup,estimate,matches:0,own:0,new:0,gain:0});
  const row=rows.get(key),all=row.matches+matches;
  for(const name of ['own','new','gain'])row[name]=all?(row[name]*row.matches+figures[name]*matches)/all:0;
  row.matches=all;
 }
 return [...rows.values()];
}
// What the matches of the search say about its best tactic so far. Shown until the proof has figures.
function bestEstimate(best,settings,running){
 const note=`<p class="tiny muted">${best?.gain<0?'这是搜索的估计，尚未证实。搜索初期，估计可能低于 0。':'这是搜索的估计，尚未证实。'}</p>`;
 if(!best)return running?'<p class="best-verdict unclear best-estimate">目前最佳战术与原战术相比：—</p><p class="tiny muted">第一轮搜索结束后才有估计。</p>':'';
 if(!best.options.length)return '<p class="best-verdict unclear best-estimate">目前最佳战术与原战术相比：—</p><p class="tiny muted">目前没有看起来更好的战术。</p>';
 if(best.gain==null)return '';
 const figures=`${bestSigned(best.gain)}（95% 区间 ${bestSigned(best.low)} ～ ${bestSigned(best.high)}）`;
 return `<p class="best-verdict unclear best-estimate">${settings.measure==='points'?`目前最佳战术与原战术相比，每场估计积分 ${figures}`:`目前最佳战术与原战术相比，每场净 xG ${figures}`}</p>${note}`;
}
function bestReport(job){
 const head=text=>`<section class="card match-statistics tactical-lab-results best-tactic-results"><div class="card-head"><div><h3>${tacticalLabNames.best}</h3>${text?`<div class="subtitle">${text}</div>`:''}</div></div><div class="card-body">`;
 const earlier=job.earlier_version,shown=job.tactical_report?.best&&job.tactical_screen?.plan?.rounds&&job.tactical_screen.options;
 // A result saved by an earlier version is shown as it was saved; it cannot be continued.
 if(earlier&&!shown)return head('')+'<p class="notice">由早期版本生成，此版本无法显示。</p></div></section>';
 const settings=job.tactical_screen,table=job.tactical_report&&!Array.isArray(job.tactical_report)?job.tactical_report:{stage:'search',round:1,rounds:settings.plan.rounds.length};
 const running=['queued','running'].includes(job.status),best=table.best;
 // A second proof is judged alone: once it has a figure it decides, and the first is shown below it. The two are never combined.
 const first=table.proof,again=table.again,second=again?.gain!=null,proof=second?again:first,measured=proof?.gain!=null;
 const done=table.stage==='done',none=done&&table.result?.verdict==='none',offer=!earlier&&job.status==='complete'&&done?table.result?.offer:null;
 const rest=['rest','again_rest'].includes(offer?.kind);
 const more=offer?`<button type="button" class="button" data-starts="more" data-best-more="${offer.kind}" data-best-job="${job.id}" data-best-search="${offer.search}" data-best-proof="${offer.proof}" data-best-smallest="${offer.smallest}" title="${rest?'用于更准确地了解差异有多大。打满后以最后的区间为准，结论也可能改变。':'每次验证各有自己的 95% 区间。如果所有改动都毫无作用，按模拟，一次验证约有 3% 至 4% 的机会误判为更好，两次验证约有 4% 至 5%；保守估计最多约 7% 和 11%。用同一战术重新开始实验，每次都会增加误判为更好的机会。'}">${rest?`打满验证：再赛 ${bestCount(offer.matches)} 场`:offer.kind==='proof'?`进一步验证：最多再赛 ${bestCount(offer.matches)} 场`:`继续搜索：再赛 ${bestCount(offer.search)} 场，找到战术后再用最多 ${bestCount(offer.proof)} 场验证`}</button>`:'';
 // Matches of this proof are still to come, also where the rest of an ended one is played: no final words yet.
 const live=abPlaying(job)&&(!done||/rest$/.test(settings.more?.at(-1))),proven=proof?.verdict==='better'&&!live;
 const checking=table.stage==='again'?again:proof;
 // A finished table on a run that is queued or running: matches were added and the finished ones are being checked again.
 const progress=resumeNote(job)||(done&&running?'正在核对已完成的比赛，然后继续':done?'分析完成':table.stage==='search'?`第 1 步，共 2 步 · 搜索 · 第 ${table.round}/${table.rounds} 轮`:table.stage==='again'?`追加验证 · 第 ${Math.min(checking.look+1,checking.looks)}/${checking.looks} 次检查`:`第 2 步，共 2 步 · 验证 · 第 ${Math.min(proof.look+1,proof.looks)}/${proof.looks} 次检查`);
 const firstLine=again&&first.won?`<p class="tiny muted">第一次验证没有得出结论：估计积分差 ${bestSigned(first.gain)}（95% 区间 ${bestSigned(first.low)} ～ ${bestSigned(first.high)}），各 ${bestCount(first.matches.own)} 场。只有追加的验证决定结果，两次验证不合并。</p>`:'';
 let verdict='';
 // Nothing found: no figures, only the offer to search further.
 if(none)verdict=`<p class="best-verdict unclear">这次搜索没有找到更好的战术。这并不说明原战术已经最好。</p>
 <p>没有进行验证比赛，因此没有测得提升的数值。</p>
 <p>已进行 ${bestCount(table.matches)} 场比赛；有 ${bestCount(Math.max(0,settings.plan.total-table.matches))} 场没有使用（计划 ${bestCount(settings.plan.total)} 场）。</p>${more?`<div class="best-actions">${more}</div>`:''}`;
 else if(again&&!second)verdict=`<p class="best-verdict unclear">${running?'追加的验证正在进行，还没有结果。':job.status==='paused'?'追加的验证已暂停，还没有结果。':'追加的验证在得出结果前停止。'}</p>${firstLine}`;
 else if(measured){
  const played=proof.matches.own+proof.matches.new,matches=bestCount(played);
  // Why the range is wider than that of a full proof.
  const over=bestCount(played+(proof.unusable||0)),full=bestCount(proof.total),early=!done||live||!proof.early||!proof.won?'':`<p>${proof.early==='clear'?`验证提前结束：已赛 ${over} / ${full} 场，结果已经明确。因此区间较宽，真实差异可能小于估计。`:`验证提前结束：已赛 ${over} / ${full} 场，新战术没有领先。因此区间较宽。`}</p>`;
  // Only a proven gain is a recommendation. Until the proof ends, the page gives the state so far.
  // Versions up to 18 judged by xG: their verdict stands, without figures in points.
  verdict=(!proof.won?`<p class="best-verdict ${proof.verdict}">${{better:'早期版本按净 xG 判断：已证实更好。',worse:'早期版本按净 xG 判断：已证实更差。',unclear:'早期版本按净 xG 判断：未能证实。'}[proof.verdict]}</p>`
   :live?`<p class="best-verdict ${proof.verdict}" title="还会变化：验证结束后才有最终结论。"><span>${{better:'目前估计积分：新战术领先',worse:'目前估计积分：新战术落后',unclear:'目前估计积分没有明确差别：'}[proof.verdict]}</span> <span>每场约 ${bestSigned(proof.gain)}（95% 区间 ${bestSigned(proof.low)} ～ ${bestSigned(proof.high)}）</span></p>`
   :proof.verdict==='better'&&(table.result||table.stopped)?.small?`<p class="best-verdict better">已证实更好，但提升可能很小：每场估计积分 ${bestSigned(proof.low)} 至 ${bestSigned(proof.high)}（95% 区间，估计值 ${bestSigned(proof.gain)}）。</p>`
   :proof.verdict==='better'?`<p class="best-verdict better">已证实更好：新战术每场估计积分比原战术高 ${bestSigned(proof.gain)}（95% 区间 ${bestSigned(proof.low)} ～ ${bestSigned(proof.high)}），共 ${matches} 场新比赛。</p>`
   :`<p class="best-verdict ${proof.verdict}">${proof.verdict==='worse'?`已证实更差：请保留原战术。估计积分差 ${bestSigned(proof.gain)}（95% 区间 ${bestSigned(proof.low)} ～ ${bestSigned(proof.high)}）。`:`未能证实：请保留原战术。估计积分差 ${bestSigned(proof.gain)}（95% 区间 ${bestSigned(proof.low)} ～ ${bestSigned(proof.high)}）。`}</p>`)
   +(proof.won?.against&&!running&&!live?'<p class="notice">实得积分与这个估计相悖，相差超出运气范围。</p>':'')
   +(proof.won?`<p class="tiny muted">每场，原战术 → 新战术：实得积分 ${proof.won.own.toFixed(2)} → ${proof.won.new.toFixed(2)} · 净 xG ${bestSigned(proof.own)} → ${bestSigned(proof.new)} · 各 ${bestCount(proof.matches.own)} 场</p>`
    :`<p class="tiny muted">原战术净 xG ${bestSigned(proof.own)} · 新战术净 xG ${bestSigned(proof.new)} · 各 ${bestCount(proof.matches.own)} 场</p>`)
   +early+(done&&proof.earlier==='better'&&proof.verdict!=='better'?'<p>较早的一次检查曾证实它更好；完整的验证没有证实。</p>':'')+(second?firstLine:'')+(more?`<div class="best-actions">${more}</div>`:'')
   +(done?'':running?'':job.status==='error'&&!earlier?'<p class="notice">有比赛失败，验证提前停止。继续实验可重试这些比赛。</p>':`<p class="tiny muted">${job.status==='paused'?'已暂停。':'已提前停止。'}</p>`);
 }else if(!running&&!done)verdict=`<p class="notice">${job.status==='paused'?'已暂停，还没有结果。':'已在验证得出结果前停止，因此没有测得提升的数值。'}</p>`;
 if(!measured&&!done&&!again)verdict=bestEstimate(best,settings,running)+verdict;
 // Nothing but home matches: the gaps above are smaller over a season.
 if((measured||best?.options.length)&&!none&&settings.contexts.every(context=>!context.side))verdict+='<p class="tiny muted">只测了主场：这是每个主场的差距，不是赛季中每场的差距。</p>';
 const playing=running&&['proof','again'].includes(table.stage)?'<p>正在进行新的比赛：新战术对原战术。</p>':'';
 // A tactic that was not proven better can still be exported, but is not put forward.
 const tried=measured&&proof.verdict!=='better'&&!running&&!live;
 // While a second proof runs, the tactic is still one that was tried, not a proven one.
 const unproven=tried||!!again&&!(done&&second&&proven);
 const changes=best?.options.length?`<h4>${table.stage==='search'?'目前最佳战术的改动':unproven?'试过的改动':'新战术的改动'}（${bestChanges(best).length}）</h4>
 <p class="tiny muted">一起测试，没有逐项测试。</p>
 <div class="table-scroll"><table class="best-changes"><thead><tr><th>阶段</th><th>球员</th><th>改为</th><th>原战术</th></tr></thead>
 <tbody>${bestChanges(best).map(change=>bestChange(...change.map(index=>settings.options[index]))).join('')}</tbody></table></div>`:'';
 const buttons=[best?.options.length?`<button type="button" class="button${proven?' primary':''}" data-best-save="${job.id}">${proven?'保存新战术':unproven?'导出试过的战术':'导出此战术'}</button>`:'',
  running&&measured&&(!again||second)?`<button type="button" class="button" data-best-stop="${job.id}">停止并保留此结果</button>`:''].join('');
 const against=measured?bestOpponents(proof.blocks,settings.contexts):[],several=new Set(against.map(row=>row.matchup)).size>1,estimated=against.some(row=>row.estimate);
 const blocks=against.length>1?`<details data-fold-key="best-blocks"><summary>各对手的结果</summary><div class="table-scroll"><table><thead><tr><th>对手</th>${several?'<th>球队实力</th>':''}${estimated?'<th title="估计积分需要每套至少 100 场">估计积分差</th><th>95% 区间</th>':''}<th>净 xG 差</th><th>原战术净 xG</th><th>新战术净 xG</th><th>每套场数</th></tr></thead>
 <tbody>${against.map(row=>`<tr><td>${row.opponent==='当前对手'?row.opponent:`<span translate="no">${esc(row.opponent??'')}</span>`}</td>${several?`<td>${labMatchupNames[row.matchup]}</td>`:''}${!estimated?'':row.estimate?`<td>${bestSigned(row.estimate[0])}</td><td>${bestSigned(row.estimate[1])} ～ ${bestSigned(row.estimate[2])}</td>`:'<td>—</td><td>—</td>'}<td>${bestSigned(row.gain)}</td><td>${bestSigned(row.own)}</td><td>${bestSigned(row.new)}</td><td>${bestCount(row.matches/2)}</td></tr>`).join('')}</tbody></table></div></details>`:'';
 const history=table.history?.length?`<details data-fold-key="best-history"><summary>搜索过程</summary><div class="table-scroll"><table><thead><tr><th>轮次</th><th>搜索场数</th><th>改动数</th></tr></thead>
 <tbody>${table.history.map(row=>`<tr><td>${row.round}</td><td>${bestCount(row.matches)}</td><td>${bestChanges(row).length}</td></tr>`).join('')}</tbody></table></div></details>`:'';
 // Only the matches of a further search or a second proof are added ones; the rest of a proof belongs to the plan.
 const plan=settings.plan,options=bestCount(settings.options.length),open=!done&&!earlier&&table.open_total!==false,all=bestCount(Math.max(table.total??0,job.completed??0));
 const size=settings.more?.some(kind=>['search','proof'].includes(kind))?(open?`${options} 项可搜索的改动 · 含追加的比赛最多 ${all} 场`:`${options} 项可搜索的改动 · 含追加的比赛共 ${all} 场`)
  :none?`${options} 项可搜索的改动`:done&&proof?.early?`${options} 项可搜索的改动 · 已赛 ${bestCount(table.matches)} 场：搜索 ${bestCount(plan.search)} 场，验证 ${bestCount(table.matches-plan.search)} 场`
  :open?`${options} 项可搜索的改动 · 最多 ${bestCount(plan.total)} 场：搜索 ${bestCount(plan.search)} 场，验证最多 ${bestCount(plan.proof)} 场`
  :`${options} 项可搜索的改动 · 共 ${bestCount(plan.total)} 场：搜索 ${bestCount(plan.search)} 场，验证 ${bestCount(plan.proof)} 场`;
 // A search by points cannot learn from a match without goals or shots. It is part of the matches above, and named here.
 const left=table.unusable?`<p class="tiny muted">未计入搜索的比赛：${bestCount(table.unusable)} 场，没有进球、射门或射正数据。</p>`:'',
  unproved=proof?.unusable?`<p class="tiny muted">未计入验证的比赛：${bestCount(proof.unusable)} 场，没有进球、射门或射正数据，或双方种子不同。</p>`:'';
 // The verdict leads; what was searched and under which conditions follows the changes.
 const found=`${buttons?`<div class="best-actions">${buttons}</div>`:''}${changes}`;
 const start=job.started_from||job.series?.tactic||Object.values(job.variant_names||{})[0];
 return head(progress)+`${start?`<p class="best-start"><span>原战术：</span><b translate="no">${esc(start)}</b></p>`:''}${earlier?'<p class="notice">由早期版本生成，此版本无法继续。</p>':''}${verdict}${playing}${tried&&found?`<details data-fold-key="best-tried"><summary>试过的战术</summary>${found}</details>`:found}
 <p>${size}</p>${left}${unproved}
 ${labConditionsSummary(settings)}${blocks}${history}</div></section>`;
}

const bestReportPrevious=tacticalReport;
tacticalReport=function(job){return job.tactical_screen.best!=null?bestReport(job):bestReportPrevious(job);};
async function bestSave(button){
 const label=button.textContent;
 try{button.disabled=true;button.textContent='写入并核验…';downloadBinary(await api('/api/jobs/best-tactic',{id:button.dataset.bestSave}));}
 catch(error){toast(error.message);}
 finally{button.disabled=false;button.textContent=label;}
}
const bestBindPrevious=bind;
bind=function(){
 bestBindPrevious();
 $$('[data-best-save]').forEach(button=>button.onclick=()=>bestSave(button));
 // Never automatic: the user is told what the added matches can and cannot show, and agrees first.
 $$('[data-best-more]').forEach(button=>button.onclick=async()=>{
  const data=button.dataset,count=value=>bestCount(Number(value));
  const question=['rest','again_rest'].includes(data.bestMore)?`将进行这次验证剩下的 ${count(data.bestProof)} 场比赛。之后以最后的区间为准，结论也可能改变。现在开始吗？`
   :data.bestMore==='proof'?`进一步验证最多再进行 ${count(data.bestProof)} 场新比赛，并单独判断：只有这次验证决定结果。估计每场提升低于 ${Number(data.bestSmallest).toFixed(2)} 分时通常仍然没有结论。现在开始吗？`
   :`继续搜索会再进行 ${count(data.bestSearch)} 场比赛。找到的战术还需要最多 ${count(data.bestProof)} 场自己的验证，才能说明它更好。现在开始吗？`;
  if(!confirm(question))return;
  try{button.disabled=true;const response=await api('/api/jobs/best-more',{id:data.bestJob,kind:data.bestMore,workers:Number($('#workers').value)});await startedExperiment(response.id,false);}
  catch(error){toast(error.message);}finally{button.disabled=false;}
 });
 $$('[data-best-stop]').forEach(button=>button.onclick=async()=>{
  try{button.disabled=true;await api('/api/cancel',{id:button.dataset.bestStop,only:true});toast('已请求停止当前任务');}
  catch(error){toast(error.message);button.disabled=false;}
 });
};
