'use strict';
/* Season simulation: the dialog that starts it, and its tables on the results page. */
(function(){
 const STORE='fm27-season';
 const RULES={auto:'自动（按存档联赛）',premier_league:'英超规则',la_liga:'西甲规则',serie_a:'意甲规则',bundesliga:'德甲规则',ligue_1:'法甲规则',custom:'自定义规则'};
 const SWITCHES=[['off','不切换，全程使用战术 A'],['away_only','所有客场'],['top_n','对阵强队'],['away_top_n','客场对阵强队'],['strength_delta','对手实力更强']];
 const signed=(value,digits=1)=>`${value>0?'+':''}${value.toFixed(digits)}`;
 const busy=job=>['queued','running'].includes(job?.status);
 const seasonJobs=()=>(typeof history==='undefined'||!Array.isArray(history)?[]:history).filter(job=>job.experiment_type==='season');
 const nameOnly=text=>`<span translate="no">${esc(text??'—')}</span>`;

 // The dialog -------------------------------------------------------------
 function show(id){view='results';openJob(id);}

 function lastSeason(job){
  const points=job.season_report?.kinds?.S?.points;
  const result=points?`<span>平均每赛季 ${points.mean.toFixed(1)} 分</span>`:`<span>已完成 ${job.completed} / ${job.total} 场</span>`;
  return `<p class="season-last"><span>上次模拟的赛季</span> <b translate="no">${esc(FM27I18n.label(job.name)||job.id)}</b> ${result} <button type="button" class="button small" data-season-last>查看结果</button></p>`;
 }

 // The club's saved tactics and the opponent tactic mix. A file adds one more choice.
 function tacticChoices(){
  const saved=(saveRoster?.tactics||[]).filter(row=>row.available&&Number.isInteger(row.index)).map(row=>({label:row.name,request:{tactic_b_index:row.index}}));
  const mix=(state.away_tactic_pool?.entries||[]).map(entry=>({label:entry.name,request:{tactic_b:entry.tactic}}));
  return {saved,mix,file:[]};
 }

 async function fileTactic(file){
  if(!/\.fmf$/i.test(file.name))throw Error('请选择比赛战术 FMF 文件');
  if(file.size>4*1024*1024)throw Error('FMF 文件超过 4 MB');
  const bytes=new Uint8Array(await file.arrayBuffer());
  let binary='';
  for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));
  const team=(await api('/api/import-fmf',{side:0,scenario:clone(state),file_base64:btoa(binary)})).scenario.teams[0];
  const tactic=Object.fromEntries(['tactic_name','mentality','instructions','native_extra_team_bits','phases','native_source_plan'].filter(key=>key in team).map(key=>[key,team[key]]));
  return {label:tactic.tactic_name||file.name,request:{tactic_b:tactic}};
 }

 const number=(name,label,min,max,value,more='')=>`<label ${more}>${label}<input type="number" name="${name}" min="${min}" max="${max}" value="${value}" required></label>`;
 const tick=(name,label,on=true,more='')=>`<label ${more}><input type="checkbox" name="${name}" ${on?'checked':''}>${label}</label>`;
 const choice=(name,label,rows)=>`<label>${label}<select name="${name}">${rows.map(([id,text])=>`<option value="${id}">${text}</option>`).join('')}</select></label>`;

 function dialogBody(info){
  const rows=info.rounds/2;
  return `<form>
   <div class="season-grid">
    ${number('seasons','赛季数',1,info.max_seasons,10)}
    ${choice('schedule','赛程',[...(info.schedule?[['save','存档赛程']]:[]),['made_up','虚构赛程']])}
    ${number('rest_days','比赛间隔天数',3,14,5,'data-made-up')}
   </div>
   <p class="tiny muted" data-made-up>${info.schedule?'虚构赛程：对手顺序随机，每个赛季不同。':'存档中没有完整赛程，改用虚构赛程：对手顺序随机，每个赛季不同。'}</p>
   <fieldset><legend>停赛、体能与士气</legend>
    <div class="tactical-lab-toggles">${tick('suspensions','黄红牌停赛')}${tick('fatigue','体能消耗与恢复')}${tick('rotation','轮换疲劳球员')}${tick('injuries','受伤球员缺阵')}</div>
    <div class="season-grid">
     ${choice('rule','停赛规则',['auto',...info.rules.map(rule=>rule.id),'custom'].map(id=>[id,RULES[id]]))}
     ${number('rule_every','每几张黄牌停赛 1 场',2,15,5,'data-custom')}
     <label data-red>直接红牌停赛场数<input type="number" name="rule_red" min="1" max="6" placeholder="按停赛规则"></label>
     ${number('rotation_limit','体能低于此值时轮换（%）',60,95,82,'data-rotation')}
     ${number('injury_days','受伤缺阵天数',1,200,14,'data-injuries')}
     ${choice('morale','士气',[['result_delta','随比赛结果变化'],['fixed','固定为最高']])}
    </div>
    <p class="tiny muted" data-rule-text></p>
   </fieldset>
   <fieldset><legend>第二套战术</legend>
    <div class="season-grid">
     ${choice('mode','何时使用战术 B',SWITCHES)}
     ${number('top_n','强队数量',1,rows,Math.min(6,rows),'data-top')}
     <label data-delta>对手首发平均属性至少高出<input type="number" name="strength_delta" min="-20" max="20" step="0.5" value="1.5" required></label>
     <label data-second>战术 B<select name="tactic" translate="no"></select></label>
     <div data-second class="season-file"><button type="button" class="button small" data-season-file>从文件导入战术 B</button><input type="file" accept=".fmf" hidden></div>
    </div>
    <div class="tactical-lab-toggles" data-second>${tick('plain','每个赛季再只用战术 A 踢一遍，以比较积分（场次加倍）',false)}</div>
   </fieldset>
   <p class="season-total" data-season-total></p>
   <p class="results-error" data-season-error role="alert" hidden></p>
   <div class="dialog-actions"><button type="button" class="button" data-season-close>取消</button><button class="button primary" data-season-start>开始模拟</button></div>
  </form>`;
 }

 function remembered(form){
  let saved={};
  try{saved=JSON.parse(localStorage.getItem(STORE))||{};}catch{}
  for(const field of form.elements){
   if(!field.name||field.name==='tactic'||!(field.name in saved))continue;
   if(field.type==='checkbox')field.checked=saved[field.name]===true;
   else if(field.tagName!=='SELECT'||[...field.options].some(option=>option.value===saved[field.name]))field.value=saved[field.name];
  }
 }
 function remember(form){
  const values={};
  for(const field of form.elements)if(field.name&&field.name!=='tactic')values[field.name]=field.type==='checkbox'?field.checked:field.value;
  try{localStorage.setItem(STORE,JSON.stringify(values));}catch{}
 }

 function requestOf(form,tactic){
  const field=form.elements,on=name=>field[name].checked,mode=field.mode.value;
  // A field that is not in use is left out, whatever was typed into it.
  const counts=(...names)=>Object.fromEntries(names.filter(name=>!field[name].disabled&&field[name].value!=='').map(name=>[name,Number(field[name].value)]));
  return {...counts('seasons','rest_days','rotation_limit','injury_days','rule_every','rule_red'),schedule:field.schedule.value,
   suspensions:on('suspensions'),fatigue:on('fatigue'),rotation:on('rotation'),injuries:on('injuries'),
   rule:field.suspensions.checked?field.rule.value:'auto',morale:field.morale.value,switch:{mode,...counts('top_n','strength_delta')},
   plain:mode!=='off'&&on('plain'),...(mode==='off'?{}:tactic?.request)};
 }

 async function openSeasonDialog(){
  const running=seasonJobs().find(busy);
  if(running){show(running.id);return;}
  const last=seasonJobs()[0];
  const ready=saveMode==='save'&&saveInfo?.id&&saveClub!=null&&saveLoaded?.save_id===saveInfo.id&&saveLoaded.club_uid===saveClub;
  const saveId=saveInfo?.id,clubId=saveClub;
  let info=null,problem='请先在“存档对战”中读取存档，并把球队载入战术板';
  if(ready)try{info=await api('/api/season/options',{save_id:saveId,club_uid:clubId});}catch(error){problem=error.message;}
  if(!info&&!last){toast(problem);return;}
  const dialog=document.createElement('dialog');
  dialog.className='save-dialog season-dialog';
  dialog.setAttribute('aria-labelledby','season-title');
  dialog.innerHTML=`<h2 id="season-title">赛季模拟</h2>${last?lastSeason(last):''}
   <p class="tiny muted">逐轮模拟本队的整个联赛赛季。每场的红黄牌、伤病、体能和士气决定下一场的阵容。</p>
   ${info?dialogBody(info):`<p class="notice">${esc(problem)}</p><div class="dialog-actions"><button type="button" class="button" data-season-close>关闭</button></div>`}`;
  const get=name=>dialog.querySelector(`[data-season-${name}]`);
  get('close').onclick=()=>dialog.close();
  if(last)get('last').onclick=()=>{dialog.close();show(last.id);};
  dialog.onclose=()=>dialog.remove();
  document.body.append(dialog);
  if(info)bindForm(dialog,info,{save_id:saveId,club_uid:clubId});
  dialog.showModal();
 }

 function bindForm(dialog,info,club){
  const form=dialog.querySelector('form'),field=form.elements,get=name=>dialog.querySelector(`[data-season-${name}]`);
  const choices=tacticChoices(),file=dialog.querySelector('input[type=file]');
  const tactics=()=>[...choices.file,...choices.saved,...choices.mix];
  const fail=error=>{get('error').textContent=error||'';get('error').hidden=!error;};
  // A hidden field is also switched off, so that its value cannot hold up the form.
  const shown=(name,on)=>dialog.querySelectorAll(`[data-${name}]`).forEach(part=>{part.hidden=!on;part.querySelectorAll('input:not([type=file]),select').forEach(input=>{input.disabled=!on;});});
  function fillTactics(){
   let place=0;
   const group=(label,rows)=>rows.length?`<optgroup label="${esc(FM27I18n.translate(label))}">${rows.map(row=>`<option value="${place++}">${esc(row.label)}</option>`).join('')}</optgroup>`:'';
   field.tactic.innerHTML=group('导入的文件',choices.file)+group('存档战术',choices.saved)+group('对手战术组合',choices.mix)||`<option value="">${esc(FM27I18n.translate('请先导入文件'))}</option>`;
  }
  function draw(){
   const mode=field.mode.value,rule=field.rule.value,second=mode!=='off';
   const custom=rule==='custom'&&field.suspensions.checked;
   shown('made-up',field.schedule.value==='made_up');
   shown('custom',custom);shown('red',field.suspensions.checked);field.rule_red.required=custom;shown('injuries',field.injuries.checked);
   field.rotation.disabled=!field.fatigue.checked;
   shown('rotation',field.fatigue.checked&&field.rotation.checked);
   shown('top',mode==='top_n'||mode==='away_top_n');shown('delta',mode==='strength_delta');shown('second',second);
   field.rule.disabled=!field.suspensions.checked;
   const text=dialog.querySelector('[data-rule-text]');
   text.hidden=!field.suspensions.checked||custom;
   text.textContent=rule==='auto'?info.rule:info.rules.find(row=>row.id===rule)?.label||'';
   const seasons=Number(field.seasons.value),plain=second&&field.plain.checked;
   get('total').textContent=!field.seasons.checkValidity()?'':plain?`${seasons} 个赛季 × ${info.rounds} 轮 × 2 = ${seasons*info.rounds*2} 场`:`${seasons} 个赛季 × ${info.rounds} 轮 = ${seasons*info.rounds} 场`;
  }
  fillTactics();remembered(form);draw();
  form.oninput=event=>{
   if(event.target===field.rule&&field.rule.value==='custom'&&!field.rule_red.value)field.rule_red.value='1';
   fail();draw();
  };
  get('file').onclick=()=>file.click();
  file.onchange=async()=>{
   const picked=file.files[0];file.value='';
   if(!picked)return;
   get('file').disabled=true;fail();
   try{choices.file.unshift(await fileTactic(picked));fillTactics();field.tactic.value='0';}
   catch(error){fail(error.message);}
   finally{get('file').disabled=false;}
  };
  form.onsubmit=async event=>{
   event.preventDefault();fail();
   const tactic=tactics()[Number(field.tactic.value||-1)];
   if(field.mode.value!=='off'&&!tactic){fail('请先选择战术 B，或关闭战术切换');return;}
   const data={...requestOf(form,tactic),...club,scenario:clone(state),name:$('#experiment-name')?.value.trim()||undefined,
    seed_mode:$('#seed-mode').value,first_seed:Number($('#seed').value),workers:Number($('#workers').value)};
   delete data.scenario.away_tactic_pool;
   get('start').disabled=true;
   try{
    const job=await api('/api/season/run',data);
    remember(form);dialog.close();
    activeJob=job.id;polledJob=null;selectedJob=null;view='results';render();await poll();
   }catch(error){
    if(dialog.open){fail(error.message);get('start').disabled=false;}else toast(error.message);
   }
  };
 }

 // The results ------------------------------------------------------------
 const chosenSeason=new Map();
 const notesOf=(job,variant)=>job.runs?.find(run=>run.variant===variant)?.season||job.season_now?.[variant];
 const opponentOf=(job,notes)=>job.season?.opponents?.[notes?.opponent];

 function matchLabel(variant,job){
  const [,kind,season,round]=/^([SP])(\d+)_(\d+)$/.exec(variant)||[],notes=notesOf(job,variant);
  return [`第 ${season} 赛季第 ${Number(round)} 轮`,kind==='P'?'只用战术 A':null,opponentOf(job,notes)?.name,notes?(notes.home?'主场':'客场'):null].filter(Boolean).join(' · ');
 }

 function switchText(rule){
  return {off:'全程使用战术 A',away_only:'所有客场使用战术 B',top_n:`对阵实力前 ${rule.top_n} 的对手时使用战术 B`,
   away_top_n:`客场对阵实力前 ${rule.top_n} 的对手时使用战术 B`,strength_delta:`对手首发平均属性至少高出 ${rule.strength_delta} 时使用战术 B`}[rule.mode];
 }
 function settingsList(settings){
  const lines=[switchText(settings.switch),settings.suspensions?settings.rule.label:'不计停赛',
   ...(settings.suspensions&&settings.rule.own_red?[`直接红牌改为停赛 ${settings.rule.straight_red_games} 场`]:[]),
   settings.schedule.kind==='save'?'存档赛程，按比赛日期计算休息':`虚构赛程，每 ${settings.rest_days} 天一场`,
   !settings.fatigue?'不计体能消耗':settings.rotation?`开赛体能低于 ${settings.rotation}% 时轮换`:'计体能消耗，不轮换',
   settings.injuries?`受伤球员缺阵 ${settings.injury_days} 天`:'不计伤病',settings.morale==='fixed'?'士气固定为最高':'士气随比赛结果变化'];
  return `<details data-fold-key="season-settings"><summary>赛季设置</summary><ul class="season-settings">${lines.map(line=>`<li>${esc(line)}</li>`).join('')}</ul></details>`;
 }

 function verdict(difference){
  const {mean,low,high,verdict:kind,n}=difference;
  if(!kind)return '<p class="best-verdict">只有一个完整赛季，无法判断战术 B 的作用</p>';
  const text={better:'使用战术 B 的赛季积分更高',worse:'使用战术 B 的赛季积分更低',none:'未显示出差别'}[kind];
  return `<p class="best-verdict ${kind==='none'?'':kind}">${text}</p><p class="tiny"><span>与只用战术 A 相比，每赛季 ${signed(mean)} 分</span> · <span>95% 区间 ${signed(low)} ～ ${signed(high)}</span> · <span>${n} 对赛季，赛程和种子相同</span></p>`;
 }

 function summary(job){
  const settings=job.season,table=job.season_report,main=table?.kinds.S;
  const whole=main?.seasons.filter(season=>season.played===table.rounds)||[],points=main?.points;
  const mean=key=>whole.reduce((sum,season)=>sum+season[key],0)/whole.length,digits=whole.length>1?1:0;
  const figure=(label,value,small='')=>`<div class="season-kpi"><small>${label}</small><strong>${value}</strong>${small}</div>`;
  const figures=points?`<div class="season-kpi-row">
   ${figure(points.n>1?'平均每赛季积分':'赛季积分',points.mean.toFixed(digits),points.low==null?'':`<small>95% 区间 ${points.low.toFixed(1)} ～ ${points.high.toFixed(1)}</small>`)}
   ${points.n>1?figure('最低 / 最高赛季',`${main.lowest} / ${main.highest}`):''}
   ${figure('胜 / 平 / 负',['won','drawn','lost'].map(key=>mean(key).toFixed(digits)).join(' / '))}
   ${figure('进球 / 失球',['scored','conceded'].map(key=>mean(key).toFixed(digits)).join(' / '))}
   ${figure('黄牌 / 红牌',['yellow','red'].map(key=>mean(key).toFixed(digits)).join(' / '))}
   ${figure('停赛缺阵人次',mean('suspended').toFixed(digits))}
   ${figure('轮换人次',mean('rotated').toFixed(digits))}
  </div>`:'<p class="muted">第一个完整赛季结束后显示积分</p>';
  const split=table?.split||{};
  const compared=split.B?`<h4>两套战术的比赛</h4><div class="table-scroll"><table class="season-split"><thead><tr><th>战术</th><th>场次</th><th>胜 / 平 / 负</th><th>进球 / 失球</th><th>xG / 对手 xG</th></tr></thead><tbody>${['A','B'].filter(name=>split[name]).map(name=>{const row=split[name];
   return `<tr><td>${name} · ${nameOnly(settings.tactics[name])}</td><td>${row.played}</td><td>${row.won} / ${row.drawn} / ${row.lost}</td><td>${row.scored} / ${row.conceded}</td><td>${fmt(row.xg/row.played)} / ${fmt(row.xga/row.played)}</td></tr>`;}).join('')}</tbody></table></div>
   <p class="tiny muted">两行的对手和主客场不同，不能用来比较战术。${settings.plain?'':'要比较，请在开始时选择每个赛季再只用战术 A 踢一遍。'}</p>`:'';
  return `<section class="card season-summary"><div class="card-head"><h3>赛季模拟</h3><span class="tag">${main?.complete||0} / ${settings.seasons} 个完整赛季</span></div><div class="card-body">
   ${figures}${table?.difference?verdict(table.difference):''}${compared}
   <p class="tiny muted">这是本队在模拟赛季中的积分，不是联赛排名。对手每场都以满体能、无停赛的阵容出场。</p>${settingsList(settings)}</div></section>`;
 }

 function seasonsTable(job){
  const table=job.season_report,main=table?.kinds.S?.seasons||[],plain=new Map((table?.kinds.P?.seasons||[]).map(row=>[row.season,row]));
  if(job.season.seasons<2&&!job.season.plain||!main.length)return '';
  const paired=job.season.plain;
  return `<section class="card season-seasons"><div class="card-head"><h3>各赛季</h3></div><div class="table-scroll"><table><thead><tr><th>赛季编号</th><th>已赛</th><th>积分</th>${paired?'<th>只用战术 A 的积分</th>':''}<th>胜 / 平 / 负</th><th>进球 / 失球</th><th>黄牌 / 红牌</th><th>停赛缺阵</th><th>伤病缺阵</th><th>轮换</th></tr></thead><tbody>${main.map(row=>`<tr><td>${row.season+1}</td><td>${row.played} / ${table.rounds}</td><td><b>${row.points}</b></td>${paired?`<td>${plain.get(row.season)?.points??'—'}</td>`:''}<td>${row.won} / ${row.drawn} / ${row.lost}</td><td>${row.scored} / ${row.conceded}</td><td>${row.yellow} / ${row.red}</td><td>${row.suspended}</td><td>${row.injured}</td><td>${row.rotated}</td></tr>`).join('')}</tbody></table></div></section>`;
 }

 function roundsTable(job){
  const settings=job.season,players=settings.players||{},runs=job.runs||[];
  if(!runs.length)return '';
  const kinds=settings.plain?['S','P']:['S'],seasons=Array.from({length:settings.seasons},(_,season)=>kinds.map(kind=>[kind+season,kind,season])).flat();
  const wanted=chosenSeason.get(job.id)||'S0';
  const rows=runs.map((run,index)=>({run,index,notes:run.season})).filter(({notes})=>notes&&notes.kind+notes.season===wanted).sort((a,b)=>a.notes.round-b.notes.round);
  const names=uids=>nameOnly(uids.map(uid=>players[uid]||uid).join('、'));
  const total=(cards,key)=>cards.reduce((sum,card)=>sum+card[key],0);
  const cell=({run,index,notes})=>{
   const side=notes.home?0:1,score=run.result.score,teams=run.statistics?.teams||[],row=opponentOf(job,notes),bans=notes.cards.filter(card=>card.new_ban);
   const absent=[notes.suspended.length&&`<span>停赛：</span>${names(notes.suspended)}`,notes.injured.length&&`<span>伤病：</span>${names(notes.injured)}`,
    bans.length&&`<span>新停赛：</span>${names(bans.map(card=>card.uid))}`,notes.injuries.length&&`<span>新伤病：</span>${names(notes.injuries.map(entry=>entry.uid??entry))}`].filter(Boolean);
   return `<tr><td>${notes.round+1}${settings.schedule.kind==='save'?`<small>${notes.day}</small>`:''}</td><td>${nameOnly(row?.name)}<small>实力第 ${row?.rank}</small></td><td>${notes.home?'主场':'客场'}</td><td>${notes.tactic}</td><td><button type="button" data-run-detail="${index}" data-season-match><b>${score[side]} : ${score[1-side]}</b></button></td><td>${teams.length?`${fmt(teams[side].xg)} / ${fmt(teams[1-side].xg)}`:'—'}</td><td>${total(notes.cards,'yellow')} / ${total(notes.cards,'red')}</td><td>${notes.condition}%</td><td>${notes.rotated.length}</td><td class="season-absent">${absent.map(part=>`<div>${part}</div>`).join('')||'—'}</td></tr>`;
  };
  const picker=seasons.length>1?`<select data-season-pick aria-label="选择赛季">${seasons.map(([id,kind,season])=>`<option value="${id}" ${id===wanted?'selected':''}>${kind==='P'?`第 ${season+1} 赛季 · 只用战术 A`:`第 ${season+1} 赛季`}</option>`).join('')}</select>`:'';
  return `<section class="card season-rounds"><div class="card-head"><h3>逐轮赛果</h3>${picker}</div><div class="table-scroll"><table><thead><tr><th>轮次</th><th>对手</th><th>场地</th><th>战术</th><th>比分（本队在前）</th><th>xG / 对手 xG</th><th>黄牌 / 红牌</th><th>首发开赛体能</th><th>轮换</th><th>缺阵</th></tr></thead><tbody>${rows.map(cell).join('')||'<tr><td colspan="10" class="muted">还没有比赛</td></tr>'}</tbody></table></div></section>`;
 }

 const isSeason=job=>job?.experiment_type==='season'&&!!job.season;
 const report=job=>job.season.opponents?summary(job)+seasonsTable(job)+roundsTable(job):'';

 const variantLabelPrevious=variantLabel;
 variantLabel=function(variant,job=selectedJob){return isSeason(job)?matchLabel(variant,job):variantLabelPrevious(variant,job);};
 const scenarioLabelPrevious=scenarioLabel;
 scenarioLabel=function(variant,job=selectedJob){return isSeason(job)?matchLabel(variant,job):scenarioLabelPrevious(variant,job);};
 const matchTacticsPrevious=matchTactics;
 matchTactics=function(job,variant,entry){
  if(!isSeason(job))return matchTacticsPrevious(job,variant,entry);
  const notes=notesOf(job,variant);
  if(!notes)return ['—','—'];
  const pair=[`${nameOnly(job.season.tactics[notes.tactic])} <span class="tag">${notes.tactic}</span>`,nameOnly(opponentOf(job,notes)?.name)];
  return notes.home?pair:pair.reverse();
 };
 // Its own tables take the place of the tactic cards of other experiments.
 const experimentOverviewPrevious=experimentOverview;
 experimentOverview=function(job){return isSeason(job)?'':experimentOverviewPrevious(job);};

 let kept={};
 const resultsPrevious=resultsView;
 resultsView=function(){
  const job=selectedJob;
  if(!isSeason(job))return resultsPrevious();
  job.team_names??=Object.fromEntries((job.runs||[]).map(run=>{const pair=[job.season.club,opponentOf(job,run.season)?.name];return [run.variant,run.season.home?pair:pair.reverse()];}));
  // What a redraw loses: the wide table's scroll position and the focus on the choice of season.
  const table=$('.season-rounds .table-scroll');
  kept={job:job.id,left:table?.scrollLeft||0,picker:document.activeElement?.matches?.('[data-season-pick]')||false};
  const html=resultsPrevious(),marker='<!--after-batch-status-->';
  return html.includes(marker)?html.replace(marker,()=>report(job)):report(job)+html;
 };

 const bindPrevious=bind;
 bind=function(){
  bindPrevious();
  if(view!=='results'||!isSeason(selectedJob))return;
  const picker=$('[data-season-pick]'),table=$('.season-rounds .table-scroll');
  if(kept.job===selectedJob.id){
   if(table&&kept.left)table.scrollLeft=kept.left;
   if(kept.picker)picker?.focus({preventScroll:true});
  }
  if(picker)picker.onchange=()=>{chosenSeason.set(selectedJob.id,picker.value);render();};
  $$('[data-season-match]').forEach(button=>button.addEventListener('click',()=>$('#score-events')?.scrollIntoView({block:'nearest'})));
 };
 window.openSeasonDialog=openSeasonDialog;
})();
