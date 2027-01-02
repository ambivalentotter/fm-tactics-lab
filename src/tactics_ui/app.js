'use strict';
let catalog, defaults, state, side=0, phase=0, slot=0, player=0, view='tactics', teamTab='team', attrMode='ability', raw=false, activeJob=null, selectedJob=null, history=[], pollTimer, polledJob, loadingJob=null;
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)], clone=o=>structuredClone(o);
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pct=x=>(x*100).toFixed(1)+'%', fmt=x=>Number(x).toFixed(2);
const team=()=>state.teams[side], current=()=>team().phases[phase][slot];
const positions=()=>Object.fromEntries(catalog.positions.map(p=>[p.id,p]));
const roles=()=>Object.fromEntries(catalog.roles.map(r=>[r.id,r]));
function toast(s){
 const box=$('#toast');box.textContent=s;
 // An open window lies above the whole page; as a popover opened after it, the message lies above the window.
 if(box.popover)box.popover=null;
 if(document.querySelector('dialog:modal')){box.popover='manual';box.showPopover();}
 box.classList.add('visible');clearTimeout(toast.timer);
 toast.timer=setTimeout(()=>{box.classList.remove('visible');box.popover=null;},4400);
}
async function api(url,data){
 if(boardStarts.has(url)&&!await correctionsSeen())throw Error('未开始：请先确认对已保存战术的修正');
 const result=await editorRequest(url,data);
 if(result?.duty_correction)showDutyCorrection(result.duty_correction);
 if(result?.mix_findings)rememberMixFindings(result);
 if(result?.own_findings?.length)showActionError('己方战术不符合游戏规则，无法运行',result.own_findings.join('\n'));
 return result;
}
// Every start of an experiment with the tactics on the board or from the list. All of them come through api(), so it asks there.
// Resume, retest, more matches for an optimizer and the queue play saved tactics, which the server checks by itself.
const boardStarts=new Set(['/api/run','/api/save/run','/api/run-episodes','/api/run-attribute-screen','/api/run-tactical-screen','/api/run-best-series','/api/season/run']);
// What the rules refuse in the tactics of the list and of a scenario's opponents, as the server found it.
const ruleFindings=new Map();
function rememberMixFindings({scenario,mix_findings}){
 (scenario.away_tactic_pool?.entries||[]).forEach((entry,index)=>ruleFindings.set(tacticSignature(entry.tactic),mix_findings.find(row=>row.entry===index)?.findings||[]));
}
const entryFindings=entry=>entry.tactic&&ruleFindings.get(tacticSignature(entry.tactic))||[];
// Older versions wrote duty 0 on every changed role; the backend corrects it wherever a tactic is loaded.
// The same tactic can be stored more than once, so places are counted, not corrections.
const correctedDuties={roles:new Set(),instructions:new Set()};
function showDutyCorrection(change){
 for(const kind of ['roles','instructions'])change[kind].forEach(place=>correctedDuties[kind].add(place));
 const {roles,instructions}=correctedDuties;
 $('#duty-notice-text').innerHTML=`<span>已修正旧版本保存的 ${roles.size} 个角色的职责。</span>`+(instructions.size?` <span>这些角色不允许的 ${instructions.size} 条个人指令已恢复为角色预设。</span>`:'');
 $('#duty-notice').hidden=false;
}
$('#dismiss-duty-notice').onclick=()=>{$('#duty-notice').hidden=true;correctedDuties.roles.clear();correctedDuties.instructions.clear()};
// What the game offers only at other places than in the tactic just imported. Nothing is blocked.
function showRuleNotes(name,notes=[]){
 $('#rule-notes-text').textContent=[`战术“${name}”已载入，并保留以下内容`,...notes].join('\n');
 $('#rule-notes').hidden=!notes.length;
}
$('#dismiss-rule-notes').onclick=()=>{$('#rule-notes').hidden=true};
// Stored tactics that the rules made the app correct: every change by mode and by what holds the tactic, until the user
// has confirmed it. The tactic as imported belongs to career mode, whichever mode is open.
const correctionTitles={board:'已修正当前战术板，使其符合游戏规则',reference:'已修正已保存的方案 A，使其符合游戏规则',imported:'已修正存档导入时的战术，使其符合游戏规则'};
let corrections={free:{},save:{}};
try{const {free,save}=JSON.parse(localStorage.getItem('fm27-corrections'))||{};corrections={free:free||{},save:save||{}};}catch(_){}
function showCorrections(){
 localStorage.setItem('fm27-corrections',JSON.stringify(corrections));
 $('#correction-notice-text').textContent=correctionText();
 $('#correction-notice').hidden=!Object.keys(corrections[saveMode]).length;
}
function addCorrection(what,changes,mode){
 corrections[what==='imported'?'save':mode][what]=changes;showCorrections();
}
const correctionText=()=>Object.entries(corrections[saveMode]).flatMap(([what,changes])=>[correctionTitles[what],...changes]).join('\n');
// Writes the corrected tactics back, so that the next start finds nothing to correct.
function confirmCorrections(){
 corrections[saveMode]={};showCorrections();
 save();if(keptSetups[saveMode])storeKeptSetup(saveMode,keptSetups[saveMode]);
}
$('#dismiss-correction-notice').onclick=confirmCorrections;
function askChanges(title,text,yes){
 return new Promise(resolve=>{
  const dialog=document.createElement('dialog');dialog.className='save-dialog';
  dialog.innerHTML=`<h2>${title}</h2><p class="change-list"></p><div class="dialog-actions"><button type="button" class="button" value="no">取消</button><button type="button" class="button primary" value="yes">${yes}</button></div>`;
  dialog.querySelector('.change-list').textContent=text;
  const finish=value=>{dialog.close();dialog.remove();resolve(value==='yes');};
  dialog.querySelectorAll('button').forEach(button=>button.onclick=()=>finish(button.value));
  dialog.oncancel=event=>{event.preventDefault();finish('no');};
  document.body.append(dialog);dialog.showModal();
 });
}
// Before a start: corrections nobody has confirmed are shown again, each time until they are.
async function correctionsSeen(){
 if(!Object.keys(corrections[saveMode]).length)return true;
 if(!await askChanges('启动时修正了已保存的战术',correctionText(),'确认并运行'))return false;
 confirmCorrections();return true;
}
// A plan from a file. One that breaks the rules opens only with corrections the user has seen; null if he declines.
async function openPlan(data){
 try{return(await api('/api/validate',data)).scenario}
 catch(error){
  const repaired=await api('/api/repair',data).catch(()=>{throw error});
  if(!repaired.changes.length)throw error;
  return await askChanges('此方案不符合游戏规则，可修正后打开',repaired.changes.join('\n'),'修正并打开')?repaired.scenario:null;
 }
}
function hasOldDuties(scenario){
 const tactics=[...scenario?.teams||[],...(scenario?.away_tactic_pool?.entries||[]).map(entry=>entry.tactic)];
 return tactics.some(tactic=>tactic?.phases?.some(cells=>cells.some(cell=>String(cell.duty)==='0')));
}
// A stored scenario; corrected duties are written back, so they are reported once.
async function storedScenario(key,what,mode){
 const saved=JSON.parse(localStorage.getItem(key));
 if(!hasOldDuties(saved))return saved;
 const corrected=await restoreScenario(saved,what,mode);
 localStorage.setItem(key,JSON.stringify(corrected));
 return corrected;
}
async function restoreScenario(data,what='board',mode=saveMode){
 try{return(await api('/api/validate',data)).scenario}
 catch(e){const repaired=await api('/api/repair',data);addCorrection(what,repaired.changes.length?repaired.changes:[e.message],mode);return repaired.scenario}
}
function save(){localStorage.setItem('fm27-lab-state-v1',JSON.stringify(state));$('#save-status').textContent='已保存 · '+new Date().toLocaleTimeString(window.FM27I18n.language,{hour:'2-digit',minute:'2-digit'});}
function select(options,value,attrs=''){return `<select ${attrs}>${options.map(o=>`<option value="${esc(o.id)}" ${String(o.id)===String(value)?'selected':''}>${esc(o.label||o.id)}</option>`).join('')}</select>`}
function field(label,control){return `<label class="field"><span>${esc(label)}</span>${control}</label>`}
function editableTeamSides(){return [0,1];}
function teamSwitch(){
 const sides=editableTeamSides();
 if(sides.length===1)return `<span class="tag">${esc(state.teams[sides[0]].name||'己方')}</span>`;
 return `<div class="segmented">${sides.map(i=>`<button data-side="${i}" class="${i===side?'active':''}">${esc(state.teams[i].name||['主队','客队'][i])}</button>`).join('')}</div>`;
}
function isComparison(j){return !!j&&(j.mode==='comparison'||(!j.mode&&(!!j.metrics?.A||!!j.paired||j.runs?.some(r=>r.variant==='A')||j.active?.some(r=>r.variant==='A'))));}
// Names of the two sides of an experiment: two tactics, or a kept setup and the one on the board at the start.
const comparedName=(job,group)=>!job?.setups?group==='A'?'战术 A':'战术 B':group==='B'?'B：本次方案':job.setups.kind==='imported'?'A：导入时的战术':'A：已保存的方案';
function variantLabel(variant, job=selectedJob){
 const fixture=job?.schedule?.[variant];
 const group=fixture?.group||variant;
 const label=isComparison(job)?comparedName(job,group):'';
 const saved=job?.tactic_snapshots?.[group]?.name||(!fixture&&job?.variant_names?.[variant]),name=saved&&tacticFullName(saved,tacticLabelOf(job,group));
 return [label,name,fixture?.opponent,fixture?.matchup&&labMatchupNames[fixture.matchup],fixture?(fixture.venue==='H'?'主场':'客场'):null].filter(Boolean).join(' · ')||'本次战术';
}
// A match's scenario without its tactics, and the tactics that played at home and away;
// the tested one is tagged, whichever side it was on.
// A match of Find best tactic: its stage, the tactic played and the opponent and venue it was planned for.
function bestMatch(job,variant){
 const settings=job?.tactical_screen,parts=settings?.best!=null&&/^([ST])(\d+)-(.+)$/.exec(variant),context=parts&&settings.contexts?.[Number(parts[2])];
 return context?{proof:parts[1]==='T',own:parts[3]==='0',context}:null;
}
// A match of an automatic lab run: the options the tested tactic carries, and where it is played.
function labMatch(job,variant){
 const settings=job?.tactical_screen;
 if(!settings?.plan||settings.best!=null)return null;
 const cell=/^C([\d-]*)x(\d+)$/.exec(variant),mix=job.screen_matches?.[variant];
 const context=settings.contexts?.[cell?Number(cell[2]):mix?.[1]];
 if(!context||!cell&&!mix)return null;
 return {context,screen:!cell,count:cell?0:mix[0],options:cell?.[1]?cell[1].split('-').map(Number):[]};
}
function scenarioLabel(variant, job=selectedJob){
 if(compareMatch(job,variant))return '比较';
 const best=bestMatch(job,variant);
 if(best)return best.proof?'验证阶段':'搜索阶段';
 const lab=labMatch(job,variant);
 if(lab)return lab.screen?'组合初筛':'复测';
 const game=job?.schedule?.[variant],group=game?.group||variant;
 return [isComparison(job)?comparedName(job,group):'',!game&&job?.variant_names?.[variant]].filter(Boolean).join(' · ');
}
function matchTactics(job,variant,entry){
 const game=job?.schedule?.[variant],group=game?.group||variant,side=game?.tested_side??0;
 const name=value=>`<span translate="no">${esc(FM27I18n.label(value))}</span>`;
 // An opponent without a tactic name is saved under a placeholder, which is text to translate, not a name to keep.
 const opponent=value=>value==='当前对手'?value:name(value);
 const compared=compareMatch(job,variant);
 if(compared){
  const pair=[`${name(compared.tactic.name)} <span class="tag">被测</span>`,opponent(compared.context.opponent)];
  return compared.context.reverse?pair.reverse():pair;
 }
 const best=bestMatch(job,variant);
 if(best){
  const pair=[`${best.own?'原战术':best.proof?'新战术':'候选战术'} <span class="tag">被测</span>`,best.context.opponent?opponent(best.context.opponent):'对手'];
  return best.context.reverse?pair.reverse():pair;
 }
 const lab=labMatch(job,variant);
 if(lab){
  const settings=job.tactical_screen,title=index=>esc(typeof optionTitle==='function'?optionTitle(settings.options[index],settings.kind):settings.options[index].option);
  const tested=lab.screen?`${lab.count} 项选项的组合`:lab.options.length?lab.options.map(title).join(' + '):'原战术';
  const pair=[`${tested} <span class="tag">被测</span>`,lab.context.opponent?opponent(lab.context.opponent):'对手'];
  return lab.context.reverse?pair.reverse():pair;
 }
 const tested=job?.tactic_snapshots?.[group]?.name,other=entry?.name??game?.opponent??job?.tactic_snapshots?.[group]?.opponent?.name??job?.team_names?.[variant]?.[1-side];
 // With several opponents the opposing tactic is known only once the match has been played.
 const cells=[`${tested?name(tested):!isComparison(job)?'本次战术':comparedName(job,group)} <span class="tag">被测</span>`,!entry&&job?.tactic_pool?.enabled?'多套对手战术':other?name(other):job?.tactical_screen||job?.attribute_screen?'—':'对手'];
 return side?cells.reverse():cells;
}
function toolbar(){return `<div class="toolbar"><div class="toolbar-left">${view==='tactics'?'':teamSwitch()}</div><div class="toolbar-right"><button id="reset" class="button small ghost">恢复样本</button></div></div>`}
function render(){const titles={tactics:'战术板',players:'球员属性',library:'存档战术',lab:'实验室',results:'实验结果',guide:'使用说明'};$('#page-title').textContent=titles[view];window.history.replaceState(null,'','#'+view);$$('[data-view]').forEach(b=>b.classList.toggle('active',b.dataset.view===view));$('#workspace').innerHTML=view==='tactics'?tacticsView():view==='players'?playersView():view==='library'?libraryView():view==='lab'?labPage():view==='results'?resultsView():guideView();bind();}
function phaseControls(){return `<div class="segmented"><button data-phase="0" class="${phase===0?'active':''}">有球</button><button data-phase="1" class="${phase===1?'active':''}">无球</button></div>`}
function tacticsView(){const t=team(),ps=positions(),rs=roles();return `${toolbar()}<div class="editor-grid"><section><div class="card"><div class="card-head"><div><h2>阵容与站位</h2><div class="subtitle">两个阶段，共用同一套首发</div></div>${phaseControls()}</div><div class="pitch-wrap"><div class="preset-row">${select([{id:'',label:'选择阵型模板…'},...Object.keys(PRESETS).map(id=>({id,label:id}))],'','id="formation"')}<button id="auto-lineup" class="button small">按位置排阵</button></div><div class="pitch"><div class="pitch-lines"><div class="halfway"></div><div class="centre-circle"></div><div class="box top"></div><div class="box bottom"></div><div class="six-yard top"></div><div class="six-yard bottom"></div></div>${t.phases[phase].map((c,i)=>{const p=ps[c.position],name=t.players[t.lineup[i]].name;return `<button class="pitch-slot ${i===slot?'selected':''}" data-slot="${i}" style="left:${p.x}%;top:${p.y}%" title="${esc(name+' · '+rs[c.role].label)}"><span class="shirt">${i+1}</span><span class="slot-name">${esc(name)}</span><span class="slot-role">${esc(c.position)}</span></button>`}).join('')}</div></div><div class="pitch-legend"><span>点击球衣编辑角色与个人指令</span><span>进攻方向 ↑</span></div>${t.lineup.map((p,i)=>`<div class="lineup-row ${i===slot?'active':''}"><span class="muted">${String(i+1).padStart(2,'0')}</span><button data-slot="${i}">${esc(t.players[p].name)}</button><span>${esc(t.phases[phase][i].position)}</span></div>`).join('')}</div></section><section><div class="segmented editor-tabs"><button data-editor="team" class="${teamTab==='team'?'active':''}">球队指令</button><button data-editor="personal" class="${teamTab==='personal'?'active':''}">角色与个人指令</button></div><div class="card" ${teamTab==='team'?'':'hidden'}><div class="card-head"><div><input id="team-name" class="team-title" value="${esc(FM27I18n.label(t.name))}" aria-label="球队名称"><div class="subtitle">${phase?'无球':'有球'}阶段 · ${catalog.team_instructions.filter(g=>g.possession_phase===phase).length} 组球队指令</div></div><span class="tag">开赛前校验生效</span></div><div class="card-body">${field('比赛心态',select(catalog.mentalities,t.mentality,'id="mentality"'))}${teamInstructions()}</div></div><div class="card inspector" ${teamTab==='personal'?'':'hidden'}><div class="card-head"><div><h2>${esc(t.players[t.lineup[slot]].name)}</h2><div class="subtitle">${phase?'无球':'有球'}阶段 · ${String(slot+1).padStart(2,'0')} 号位置</div></div><button id="edit-player" class="button small">查看属性 ↗</button></div><div class="card-body"><div class="inspector-top">${field('首发球员',select(t.players.map((p,i)=>({id:i,label:`${String(i+1).padStart(2,'0')} · ${p.name}`})),t.lineup[slot],'id="lineup-player"'))}${field('位置',select(catalog.positions.map(p=>({id:p.id,label:p.id})),current().position,'id="slot-position"'))}${field('角色',select(catalog.roles.filter(r=>r.phase===phase),current().role,'id="slot-role"'))}</div><div class="group-heading"><h3>个人指令</h3><span class="tiny muted">全部 17 组</span></div><div class="instruction-grid">${catalog.player_instructions.map(g=>field(g.label,select(g.options,current().instructions[g.id],`data-pi="${g.id}"`))).join('')}</div><div id="mark-target">${markTarget()}</div><p class="instructions-note">角色改变时保留样本中的职责位；个人指令是角色覆盖项。这里允许实验组合，不按游戏界面的角色锁定规则禁用选项。</p></div></div></section></div>`}
const DEFENSIVE=new Set([8,9,10,11,12,15,22,23,25]);
function teamInstructions(){const groups=catalog.team_instructions.filter(g=>g.possession_phase===phase);return `<div class="section-label">${phase?'无球阶段 · 防守与丢球转换':'有球阶段 · 组织、进攻与得球转换'}</div><div class="instruction-grid">${groups.map(g=>field(g.label,select(g.options,team().instructions[g.id],`data-ti="${g.id}"`))).join('')}</div>`}
function markTarget(){const v=current().instructions['14'];if(v===34){const opponent=state.teams[1-side],order=[...opponent.lineup,...opponent.players.map((_,i)=>i).filter(i=>!opponent.lineup.includes(i))];return `<div class="section-label">指定盯防对象</div>${field('对方比赛名单序号',select([{id:255,label:'请选择…'},...order.map((p,i)=>({id:i,label:`${i<11?'首发':'替补'} ${i+1} · ${displayName(opponent.players[p])}`}))],current().target_player,'id="mark-player"'))}`}if(v===35)return `<div class="section-label">指定盯防位置</div>${field('对方位置',select([{id:0,label:'请选择…'},...catalog.positions.map(p=>({id:p.mask,label:desktopPositionNames[p.id]??p.id}))],current().target_position,'id="mark-position"'))}`;return ''}
const GROUP_NAMES={technical:'技术',mental:'精神',physical:'身体',goalkeeping:'门将',hidden:'其他／隐藏',position:'位置熟练度'};
const TECH=new Set([15,16,17,18,19,20,22,23,24,37,38,42,45,50]),MENTAL=new Set([21,25,32,33,35,41,43,44,55,58,60,66,67,68]),PHYS=new Set([49,51,52,53,54,57,61,65]),GK=new Set([26,27,28,29,30,31,34,36,46,47,48]);
function attrGroup(a){return a<15?'position':TECH.has(a)?'technical':MENTAL.has(a)?'mental':PHYS.has(a)?'physical':GK.has(a)?'goalkeeping':'hidden'}
function strongestPosition(p){const entries=catalog.attributes.filter(a=>a.position&&a.id!==1),max=Math.max(...entries.map(a=>p.attributes[a.id]));return max>0?entries.filter(a=>p.attributes[a.id]===max).map(a=>a.label).join('／'):'未设置'}
function playerPositionLabel(index){const t=team(),i=t.lineup.indexOf(index);return i>=0?`首发 · 有球 ${t.phases[0][i].position} ／ 无球 ${t.phases[1][i].position}`:`替补 · 熟练位置 ${strongestPosition(t.players[index])}`;}
const attributeBulkRow=()=>`<div class="attribute-actions attribute-bulk">${field('批量修改属性',select(catalog.attributes.filter(a=>!a.position),49,'id="bulk-attribute"'))}${field('显示值 1–20','<input id="bulk-value" type="number" value="20" min="1" max="20" step="0.2">')}${field('应用范围',select([{id:'starters',label:'本队首发'},{id:'all',label:'本队全部球员'},{id:'player',label:'当前球员'}],'starters','id="bulk-scope"'))}<button id="bulk-apply" class="button small">应用修改</button></div>`;
function playersView(){const t=team(),p=t.players[player],groups=attrMode==='position'?['position']:attrMode==='all'?['technical','mental','physical','goalkeeping','hidden','position']:['technical','mental','physical','goalkeeping','hidden'];return `${toolbar()}<div class="player-layout"><aside class="card player-list">${t.players.map((p,i)=>`<button data-player="${i}" class="player-item ${i===player?'active':''}"><span class="number">${kitNumber(p,i)}</span><span>${esc(displayName(p))}<small>${esc(playerPositionLabel(i))}</small></span></button>`).join('')}</aside><section><div class="card"><div class="player-summary"><div class="avatar">${kitNumber(p,player)}</div><div><input id="player-name" value="${esc(FM27I18n.label(displayName(p)))}" aria-label="球员名称"><div class="tiny muted">${esc(playerPositionLabel(player))}</div></div></div><div class="card-head"><div class="segmented">${[['ability','比赛属性'],['position','位置熟练度'],['all','全部 69 项']].map(([id,label])=>`<button data-attrmode="${id}" class="${attrMode===id?'active':''}">${label}</button>`).join('')}</div><label class="raw-toggle"><input id="raw" type="checkbox" ${raw?'checked':''}>内部原值</label></div><div class="attributes">${groups.map(group=>`<div class="attribute-group"><h3>${GROUP_NAMES[group]}</h3>${catalog.attributes.filter(a=>attrGroup(a.id)===group).map(a=>{let value=p.attributes[a.id],display=a.position||raw?value:Math.max(1,value/5);return `<div class="attribute-row"><label for="attr-${a.id}" title="${esc(a.name)} · 内部值 ${value}">${esc(a.label)}</label><input type="number" id="attr-${a.id}" data-attr="${a.id}" value="${display}" min="${a.position?0:1}" max="${a.position||!raw?20:100}" step="${a.position||raw?1:0.2}" class="${value!==defaults.teams[side].players[player].attributes[a.id]?'changed':''}" aria-label="${esc(a.label)}"></div>`}).join('')}</div>`).join('')}</div><div class="attribute-actions"><button id="player-reset" class="button small ghost">恢复本球员属性</button></div></div><p class="small-note">属性按 1–20 显示（内部值 ÷ 5），位置熟练度为 0–20。修改属性不会重新分配 CA。</p></section></div>`}

function poolDrawCount(pool,index){return pool.draws?.counts?.[String(index)]??0}
function poolCard(pool){
 const entries=pool.entries||[];
 return `<div class="card pool-summary"><div class="card-head"><h3>对手战术</h3><span class="tag">${entries.length} 套</span></div><div class="table-scroll"><table><thead><tr><th>战术</th><th>比例</th><th>实际占比</th><th>${pool.matches?'已完成／计划场数':'种子数'}</th></tr></thead><tbody>${entries.map((e,i)=>`<tr><td>${tacticNameHtml(e.name,tacticLabelOf(selectedJob,'o'+(e.index??i)))}</td><td>${e.weight}</td><td>${pct(e.probability??0)}</td><td>${pool.matches?`${pool.matches.played[i]} / ${pool.matches.planned[i]}`:poolDrawCount(pool,e.index??i)}</td></tr>`).join('')}</tbody></table></div></div>`;
}

// Every listed match passed its checks; only the scorers and cards of one can still fail theirs.
const unverifiedEvents=run=>run.events?.scorers_verified_against_native_totals===false||run.events?.cards_verified_against_native_totals===false;
function resultsView(){const j=selectedJob;if(!j&&loadingJob)return '<div class="loading" role="status">正在加载实验…</div>';if(!j)return `<div class="empty"><div class="symbol">↗</div><h2>还没有实验</h2><p>在底部选择场数，然后运行比赛。</p><button class="button" data-goto="tactics">打开战术板</button></div>`;const pool=j.tactic_pool?.enabled?j.tactic_pool:null;return `${j.batch_schema?'<!--result-head-->':`<div class="result-head"><div><h2>${jobState(j)}</h2><p class="tiny muted">${jobProgress(j)} 场 · 实验 ${esc(j.id)}</p></div><button id="export-results" class="button">导出实验结果 ↗</button></div>${jobNotice(j)}`}${pool&&!isComparison(j)?poolCard(pool):''}<details class="card ab-more match-list" data-fold-key="match-list"><summary>每场比赛 <span class="tag">${j.runs.length.toLocaleString('en-US')} 场</span></summary><div class="result-layout"><div class="card"><div class="card-head"><span class="tiny muted">第 ${Math.min((j.page??0)+1,Math.max(1,Math.ceil(j.runs.length/50)))} / ${Math.max(1,Math.ceil(j.runs.length/50))} 页</span><button class="button small" data-results-page="${Math.max(0,(j.page??0)-1)}" ${(j.page??0)===0?'disabled':''}>上一页</button><button class="button small" data-results-page="${(j.page??0)+1}" ${((j.page??0)+1)*50>=j.runs.length?'disabled':''}>下一页</button></div><div class="table-scroll"><table><thead><tr><th>种子 / 方案</th><th>主队战术</th><th>客队战术</th><th>比分</th><th>日志</th></tr></thead><tbody>${j.runs.slice((j.page??0)*50,((j.page??0)+1)*50).map((r,local)=>{const i=(j.page??0)*50+local;return `<tr><td><button data-run-detail="${i}">${r.seed}${scenarioLabel(r.variant,j)?` <span class="tag">${esc(scenarioLabel(r.variant,j))}</span>`:''}</button>${unverifiedEvents(r)?' <span class="tag unverified">事件明细未通过核对</span>':''}</td>${matchTactics(j,r.variant,r.tactic_pool_entry).map(cell=>`<td class="tiny">${cell}</td>`).join('')}<td class="score">${r.result.score.join(' : ')}</td><td>${j.experiment_type==='save_opponents'?'<button type="button" class="button small" data-retest="'+i+'">换种子复测</button> ':''}<a href="/api/jobs/${j.id}/logs/${r.log}" target="_blank" rel="noopener">比赛日志 ↗</a>${telemetryLink(j.id,r)}</td></tr>`}).join('')}</tbody></table></div></div><div class="card"><div class="card-head"><h3>比分变化</h3><span class="tiny muted">点击场次查看</span></div><div class="card-body" id="score-events">${eventsView(j.runs[j.detailIndex??Math.max(0,j.runs.length-1)])}</div></div></div></details>${j.batch_schema?'':`<p class="small-note"><span>保存位置：</span><span translate="no">${esc(j.output_dir)}</span></p>`}`}
function eventsView(r){if(!r)return '<p class="muted tiny">等待第一场比赛完成…</p>';return `<div class="tiny muted" style="margin-bottom:15px">种子 ${r.played_seed??r.seed} · ${esc(variantLabel(r.variant))}</div>${r.score_changes.length?r.score_changes.map(e=>`<div class="event-row"><span class="muted">引擎计时 ${e.tick}</span><strong>${e.score.join(' : ')}</strong></div>`).join(''):'<p class="tiny muted">本场没有比分变化</p>'}<div class="event-row"><span>自然结束</span><strong>${r.result.score.join(' : ')}</strong></div><p class="tiny muted">总计时步数 ${r.result.tick} · 原生时钟 ${r.result.clock}</p>`}
function guideView(){return `<div class="guide"><div class="card"><h2>快速开始</h2><ol><li>在主队或客队一行导入战术 FMF，或拖动球衣设置有球和无球阵型，再调整角色和指令。</li><li>在球员页修改属性，设置场数后点击“运行比赛”。场数按每套战术、每种球队实力和每种场地计算。“选项”里有球队实力、场地、种子等设置；场地保持不变时只有主场比赛。左侧“实验室”可寻找最佳战术，或逐项测试改动。</li><li>底栏“场数”旁的按钮显示下一次运行的内容，点击可更改：战术板上的主队对客队，或战术列表。在列表中导入 FMF 或加入战术板上的战术，再勾选要测试的战术和对手；勾选两套或更多测试战术，即可比较它们。</li><li>要比较整套方案（战术、球员、属性、定位球和针对性指令），在同一窗口选择主队对客队，将当前方案保存为 A，修改战术板，再运行 A/B 对比。</li><li>比较两套或更多战术时，结果页先按估计积分给出结论；单套战术显示场均实得积分和净 xG 及其 95% 区间。表格上方可按球队实力筛选。关闭快速模式后，点击场次可查看射手、助攻和红黄牌。</li><li>结果页的“战术战绩”显示一套战术在所有实验中对每套对手战术的成绩。球员或定位球不同仍算同一战术，展开一行可分别查看。</li></ol></div><div class="card"><h2>估计积分</h2><p>估计积分表示在相同条件下，一套战术每场比另一套多得多少分。+0.10 约等于 38 场多 4 分。它不是球队在存档中会得到的积分。</p><p>赛季由积分决定，但单场积分大部分是运气；净 xG 较稳定，却没有包含赢得积分的全部因素。因此每场比赛取三个数字，都以积分计：实得积分、由进球推算的积分，以及由 xG、射门和射正推算的积分。估计积分是两套战术在这三个数字上差距的加权平均。</p><p>权重只取决于场数。每套 ${catalog.points.least} 场时只用由机会推算的积分，因为它的运气成分最小；约 ${catalog.points.half.toLocaleString('en-US')} 场时它与由进球推算的积分各占一半；超过约 ${catalog.points.joined.toLocaleString('en-US')} 场后加入实得积分。</p><p>每套战术至少需要 ${catalog.points.least} 场，筛选后也是如此；不足时以净 xG 判断。两套战术的对手、场地和球队实力必须相同。只测主场时，数字是每个主场的差距。</p><p>95% 区间不包含 0 时，判定一套战术更好；包含 0 时尚无明确差别。双方势均力敌时，区间在每套 100 场时约为 ±${usualRange(100,['even'])}，200 场时 ±${usualRange(200,['even'])}，500 场时 ±${usualRange(500,['even'])}，1,000 场时 ±${usualRange(1000,['even'])}。区间不包括没有测试过的对手，也不包括存档中的体能、士气和伤病。</p><p>公式、算例和实测误差见项目的使用说明。</p></div><div class="card"><h2>保存与运行</h2><p>导入 FMF 会更换战术，保留球员、定位球和主罚名单。导出 FMF 会保存当前球队的双阶段阵型、角色、指令和心态，不包含定位球及球员属性。JSON 保存完整方案。</p><p>每套战术都按游戏自己的规则检查。不符合规则时会列出全部问题；游戏只在其他位置提供的指令只作提示。</p><p>定位球页可导入、导出一套或全部定位球，也可单独测试一套。存档战术页可读取存档，导出任意已载入联赛中对手的主、次偏好预设，或作为对手加入战术列表。</p><p>比赛进行期间，开始按钮会把实验加入底部栏上方的队列。等待中的实验可调整顺序或移除，也可让多项实验同时运行。进行中的并行数可在队列行更改，结果不受影响。</p><p>载入存档球队后，点击存档区的“赛季”可逐轮模拟整个联赛赛季。</p><p>使用本机安装的原版 FM27 引擎，在后台运行。关闭全部工具页面后自动退出，也可通过系统托盘退出。结果保存在本机。</p><button id="guide-reset" class="button small">恢复样本</button></div></div>`}
const PRESETS={
 '4-3-3 后腰':['GK','DR','DCR','DCL','DL','DMC','MCR','MCL','AMR','AML','ST'],
 '4-2-3-1':['GK','DR','DCR','DCL','DL','DMR','DML','AMR','AMC','AML','ST'],
 '4-4-2':['GK','DR','DCR','DCL','DL','MR','MCR','MCL','ML','STR','STL'],
 '4-4-2 菱形':['GK','DR','DCR','DCL','DL','DMC','MCR','MCL','AMC','STR','STL'],
 '4-1-4-1':['GK','DR','DCR','DCL','DL','DMC','MR','MCR','MCL','ML','ST'],
 '4-3-1-2':['GK','DR','DCR','DCL','DL','MCR','MC','MCL','AMC','STR','STL'],
 '4-2-4':['GK','DR','DCR','DCL','DL','MCR','MCL','AMR','AML','STR','STL'],
 '3-4-3':['GK','DCR','DC','DCL','MR','MCR','MCL','ML','AMR','AML','ST'],
 '3-4-2-1':['GK','DCR','DC','DCL','WBR','MCR','MCL','WBL','AMCR','AMCL','ST'],
 '3-5-2':['GK','DCR','DC','DCL','WBR','MCR','MC','MCL','WBL','STR','STL'],
 '5-2-3':['GK','DCR','DC','DCL','WBR','WBL','MCR','MCL','AMR','AML','ST'],
 '5-4-1':['GK','DR','DCR','DC','DCL','DL','MR','MCR','MCL','ML','ST']};
// A changed role gets its own duty, as the game writes it; a role that stays keeps its stored duty (desktop_role_duty.py does the same).
function giveRole(cell,role){if(role!==cell.role){cell.role=role;cell.duty=catalog.role_duties[role]||'0'}}
const unknownDuty=roles=>roles.length?`<p class="notice">${roles.map(role=>`<span class="lab-estimate-line">${esc(catalog.roles.find(r=>r.id===role)?.label||role)}：职责值未知，按应用一贯的方式测试</span>`).join('')}</p>`:'';
function fallbackRole(pos,op){if(pos==='GK')return op?'OPGoalkeeper':'Goalkeeper';if(pos.startsWith('DC'))return op?'OPCentreBack':'CentreBack';if(['DL','DR'].includes(pos))return op?'OPFullBack':'FullBack';if(pos.startsWith('WB'))return op?'OPWingBack':'WingBack';if(pos.startsWith('DM'))return op?'OPDefensiveMidfielder':'DefensiveMidfielder';if(['MR','ML'].includes(pos))return op?'OPWideMidfielder':'WideMidfielder';if(['AMR','AML'].includes(pos))return op?'OPWinger':'Winger';if(pos.startsWith('MC'))return op?'OPCentralMidfielder':'CentralMidfielder';if(pos.startsWith('AMC'))return op?'OPAttackingMidfielder':'AttackingMidfielder';return op?'OPCentreForward':'CentreForward'}
const POS_ATTR={GK:0,DL:2,DR:4,DCR:3,DC:3,DCL:3,WBL:13,WBR:14,DMC:5,DMR:5,DML:5,ML:6,MCL:7,MC:7,MCR:7,MR:8,AML:9,AMC:10,AMCR:10,AMCL:10,AMR:11,ST:12,STR:12,STL:12};
function autoLineup(){const chosen=team(),before=[...chosen.lineup],used=new Set();const order=team().phases[0].map((c,i)=>({c,i})).sort((a,b)=>a.i===0?-1:b.i===0?1:0);for(const {c,i}of order){let best=-1,score=-Infinity;team().players.forEach((p,j)=>{if(used.has(j)||j>=(team().roster_size??team().players.length))return;const value=p.attributes[POS_ATTR[c.position]];if(value>score){best=j;score=value}});team().lineup[i]=best;used.add(best)}save();render();toast('已按位置熟练度选择首发；同熟练度时保留名单顺序');
 const undo=document.createElement('button');undo.type='button';undo.className='button small';undo.textContent='撤销';
 undo.onclick=()=>{chosen.lineup=before;save();render();toast('已恢复原来的首发');};$('#toast').append(' ',undo);}
function bind(){
 $$('[data-editor]').forEach(b=>b.onclick=()=>{teamTab=b.dataset.editor;render()});
 $$('[data-side]').forEach(b=>b.onclick=()=>{side=+b.dataset.side;slot=0;player=0;render()});
 $$('[data-phase]').forEach(b=>b.onclick=()=>{phase=+b.dataset.phase;render()});
 $$('[data-slot]').forEach(b=>b.onclick=()=>{slot=+b.dataset.slot;teamTab='personal';render()});
 $$('[data-player]').forEach(b=>b.onclick=()=>{player=+b.dataset.player;render()});
 $$('[data-goto]').forEach(b=>b.onclick=()=>{view=b.dataset.goto;render();$('#workspace').scrollIntoView({block:'start'});});
 $$('[data-attrmode]').forEach(b=>b.onclick=()=>{attrMode=b.dataset.attrmode;render()});
 $$('[data-ti]').forEach(e=>e.onchange=()=>{team().instructions[e.dataset.ti]=+e.value;save()});
 $$('[data-pi]').forEach(e=>e.onchange=()=>{current().instructions[e.dataset.pi]=+e.value;save();$('#mark-target').innerHTML=markTarget();bindMarking()});
 $$('[data-attr]').forEach(e=>e.onchange=()=>{const id=+e.dataset.attr,v=Number(e.value),max=id<15||!raw?20:100;if(!Number.isFinite(v)||v<(id<15?0:1)||v>max){toast('请输入有效属性范围');render();return}team().players[player].attributes[id]=Math.round(id<15||raw?v:v*5);save();e.classList.toggle('changed',team().players[player].attributes[id]!==defaults.teams[side].players[player].attributes[id])});
 const on=(id,fn,event='onclick')=>{if($(id))$(id)[event]=fn};
 on('#reset',()=>$('#confirm-reset').showModal());on('#guide-reset',()=>$('#confirm-reset').showModal());
 on('#team-name',e=>{team().name=e.target.value.slice(0,40);save()},'onchange');
 on('#player-name',e=>{team().players[player].name=e.target.value.slice(0,48);save();render()},'onchange');
 on('#mentality',e=>{team().mentality=+e.target.value;save()},'onchange');
 on('#slot-position',e=>{const other=team().phases[phase].findIndex((c,i)=>i!==slot&&c.position===e.target.value);if((slot===0&&e.target.value!=='GK')||(slot!==0&&e.target.value==='GK')){toast('0 号位置保留给门将');render();return}if(other>=0)team().phases[phase][other].position=current().position;current().position=e.target.value;save();render()},'onchange');
 on('#slot-role',e=>{giveRole(current(),e.target.value);save()},'onchange');
 on('#lineup-player',e=>{const p=+e.target.value,other=team().lineup.indexOf(p);if(other>=0)team().lineup[other]=team().lineup[slot];team().lineup[slot]=p;save();render()},'onchange');
 on('#edit-player',()=>{player=team().lineup[slot];view='players';render();window.scrollTo(0,0)});
 on('#raw',e=>{raw=e.target.checked;render()},'onchange');
 on('#formation',e=>{if(!PRESETS[e.target.value])return;const cells=team().phases[phase];PRESETS[e.target.value].forEach((pos,i)=>{cells[i].position=pos;giveRole(cells[i],fallbackRole(pos,phase))});save();render();toast('已应用编辑器阵型模板；另一阶段保持当前配置')},'onchange');
 on('#auto-lineup',autoLineup);
 on('#bulk-apply',()=>{const id=+$('#bulk-attribute').value,v=Number($('#bulk-value').value);if(!Number.isFinite(v)||v<1||v>20){toast('属性显示值必须在1–20之间');return}const scope=$('#bulk-scope').value,targets=scope==='player'?[player]:scope==='starters'?team().lineup:team().players.map((_,i)=>i);targets.forEach(i=>team().players[i].attributes[id]=Math.round(v*5));save();render();toast(`已修改 ${targets.length} 名球员`)});
 on('#player-reset',()=>{team().players[player].attributes=clone(defaults.teams[side].players[player].attributes);save();render();toast('已恢复当前球员全部属性')});
 on('#export-results',async()=>download(`fm27-result-${selectedJob.id}.json`,await api('/api/jobs/'+selectedJob.id+'/export')));

 if(desktopInvoke) $$('a[href^="/api/jobs/"]').forEach(link=>link.onclick=async event=>{
  event.preventDefault();
  try {
   const target=link.getAttribute('href');
   downloadFile(link.getAttribute('download')||target.split('/').pop(),await editorRequest(target,undefined,true),'application/x-ndjson');
  } catch(error) { toast(error.message || String(error)); }
 });
 $$('[data-results-page]').forEach(e=>e.onclick=()=>{selectedJob.page=+e.dataset.resultsPage;render()});
 $$('[data-run-detail]').forEach(e=>e.onclick=()=>{selectedJob.detailIndex=+e.dataset.runDetail;$('#score-events').innerHTML=eventsView(selectedJob.runs[selectedJob.detailIndex])});
 bindMarking();
}
function bindMarking(){if($('#mark-player'))$('#mark-player').onchange=e=>{current().target_player=+e.target.value;save()};if($('#mark-position'))$('#mark-position').onchange=e=>{current().target_position=+e.target.value;save()}}
function telemetryLink(jobId,run){
 if(!run.event_telemetry)return '';
 const log=encodeURIComponent(run.log),filename=esc(run.event_telemetry.filename.replace(/\.gz$/,''));
 return ` · <a href="/api/jobs/${encodeURIComponent(jobId)}/events/${log}" download="${filename}">逐事件 JSONL</a>`;
}
// The launcher returns the saved path, or nothing on cancel (older launchers return nothing either way).
function savedToast(path){
 if(typeof path!=='string'||!path)return;
 toast('已保存到 ');
 const name=document.createElement('span');name.translate=false;name.setAttribute('translate','no');name.textContent=path;
 $('#toast').append(name);
}
function downloadFile(name,content,type){
 const blob=new Blob([content],{type});
 if(desktopInvoke){
  const reader=new FileReader();
  reader.onload=()=>desktopInvoke('editor_save_file',{name,contents:reader.result.split(',')[1]})
    .then(savedToast).catch(error=>toast(error?.message||String(error)));
  reader.onerror=()=>toast(reader.error?.message||'无法读取导出数据');
  reader.readAsDataURL(blob);
  return;
 }
 const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function downloadBinary(result){const bytes=Uint8Array.from(atob(result.file_base64),c=>c.charCodeAt(0));downloadFile(result.filename,bytes,'application/octet-stream');}
function download(name,obj){downloadFile(name,JSON.stringify(obj,null,2),'application/json');}
const seedModeInput = $('#seed-mode');
const firstSeedInput = $('#seed');
function syncSeedMode() {
 const random = seedModeInput.value === 'random';
 firstSeedInput.disabled = random;
 firstSeedInput.closest('label').hidden = random;
}
// The page shown and the number of matches stay as they are when the page is loaded again.
{
 const count=$('#count'),kept=localStorage.getItem('fm27-count');
 if(kept){count.value=kept;if(!count.checkValidity())count.value=count.defaultValue;}
 count.addEventListener('change',()=>{if(count.value&&count.checkValidity())localStorage.setItem('fm27-count',count.value);});
}
seedModeInput.value = localStorage.getItem('fm27-seed-mode') === 'random' ? 'random' : 'fixed';
seedModeInput.addEventListener('change', () => {
 localStorage.setItem('fm27-seed-mode', seedModeInput.value);
 syncSeedMode();
});
syncSeedMode();
function seedRequest(countOverride) {
 const countInput = $('#count');
 if (countOverride===undefined&&(countInput.value === '' || !countInput.checkValidity())) throw Error('场数超出有效范围');
 const request = {seed_mode:seedModeInput.value, count:countOverride??Number(countInput.value)};
 if (request.seed_mode === 'fixed') {
  if (firstSeedInput.value === '' || !firstSeedInput.checkValidity()) throw Error('种子超出范围');
  request.first_seed = Number(firstSeedInput.value);
 }
 return request;
}
function clearActionError(){
 $('#action-error').hidden=true;unkeptShown=false;
}
let unkeptShown=false; // the message shown is about an experiment that is not kept
function showActionError(title,detail){
 unkeptShown=false;
 $('#action-error-title').textContent=title;
 $('#action-error-detail').textContent=detail;
 $('#action-error').hidden=false;
 $('#action-error').scrollIntoView({block:'nearest'});
}
$('#dismiss-action-error').onclick=clearActionError;
async function run(options={}){
 clearActionError();
 try{
  const request=seedRequest(options.count);
  const career=saveMode==='save';
  const count=request.count;
  if(career&&(count<2||count%2))throw Error('主客场各半时，每队场数必须为偶数');
  const workers=$('#workers');
  if(!workers.value||!workers.checkValidity())throw Error('请输入有效的并行数');
  const conditions=career?{}:runConditions();
  if(!conditions.matchups&&!await confirmKeeperFamiliarity())return;
  const data={workers:Number(workers.value),scenario:clone(state),...request,...conditions};
  if(options.leagueRun)data.leagueRun=options.leagueRun;
  const [url,body]=career?['/api/run',await addSetupA(data)]:await tacticRun(data);
  $('#run').disabled=true;
  $('#run-label').textContent='正在提交比赛';
  $('#run-detail').textContent='正在检查比赛配置';
  const result=await api(url,body);
  tacticListDialog?.close();
  await startedExperiment(result.id);
 }catch(e){
  tacticListDialog?.close(); // it would cover the message
  showActionError('未能开始比赛',e.message);
  $('#run-label').textContent='未能开始比赛';
  $('#run-detail').textContent=e.message;
 }finally{$('#run').disabled=false;}
}
// Follow an experiment that was just started, and show it.
async function startedExperiment(id,show=true){
 activeJob=id;
 if(show){polledJob=selectedJob=loadingJob=null;showExperiment();}
 await poll();
}
// Large experiments take a moment to read, so the page says so and stays usable meanwhile.
// A run started meanwhile is shown instead.
async function openJob(id){
 const previous=selectedJob;
 loadingJob=id;selectedJob=null;
 if(view==='results')render();
 try{
  const job=await api('/api/jobs/'+id);
  if(job.unkept)return experimentUnkept(job);
  if(loadingJob===id)selectedJob=job;
 }catch(e){
  if(loadingJob===id){selectedJob=previous;toast(e.message);}
 }
 if(loadingJob!==id)return;
 loadingJob=null;
 if(view==='results')render();
}
// The bottom bar shows the experiment being played or, when none is, the one paused last.
let barJob=null,pausing=null,stopping=null; // the runs that have been asked to pause or to stop
// Average speed since this run began, as on the results page. Empty until the first match is finished.
function runSpeed(j){
 const rounded=Math.round(j.matches_per_minute||0),speed=rounded.toLocaleString('en-US'),minutes=Math.ceil((j.eta_seconds||0)/60),hours=Math.floor(minutes/60);
 if(!rounded)return '';
 if(j.eta_seconds==null)return `${speed} 场/分钟`;
 // The time for every match of the plan, which the proof of a tactic search may not need.
 if(j.open_total)return hours?`${speed} 场/分钟 · 最多还剩 ${hours} 小时 ${minutes%60} 分钟`:`${speed} 场/分钟 · 最多还剩 ${minutes} 分钟`;
 return hours?`${speed} 场/分钟 · 预计剩余 ${hours} 小时 ${minutes%60} 分钟`:`${speed} 场/分钟 · 预计剩余 ${minutes} 分钟`;
}
// The runs that the user has just asked to continue, until the server has answered.
const resumeAsked=new Set();
// What continuing an experiment is busy with, from the click on, until its matches go on. Empty otherwise.
function resumeNote(j){
 const step=j?.resuming;
 if(step?.total)return `正在核对已完成比赛：${Number(step.done).toLocaleString('en-US')} / ${Number(step.total).toLocaleString('en-US')}`;
 return step||resumeAsked.has(j?.id)?'正在继续：正在读取已完成的比赛':'';
}
function resumeShown(ids,asked){
 for(const id of ids)asked?resumeAsked.add(id):resumeAsked.delete(id);
 showRunbar(barJob??polledJob);drawQueue();if(view==='results')render();
}
function showRunbar(job){
 const busy=['queued','running'].includes(job?.status),pause=$('#pause');
 const j=barJob=busy||job?.status==='paused'?job:history.filter(h=>h.status==='paused').sort((a,b)=>b.finished-a.finished)[0]||job,paused=j?.status==='paused';
 if(!busy)pausing=stopping=null;
 const resumes=resumeNote(j),ending=busy&&stopping===j.id?'正在停止…':busy&&pausing===j.id?'正在暂停…':'';
 $('#cancel').disabled=busy&&stopping===j.id;
 $('#cancel').hidden=!busy&&!paused;$('.runbar').dataset.state=j?.status||'';
 // A queued experiment cannot be paused yet; the button's place is kept so the bar does not move when it can.
 pause.hidden=!paused&&!(busy&&(j.pausable||j.status==='queued'));pause.style.visibility=busy&&!j.pausable?'hidden':'';
 pause.disabled=!!ending||paused&&!!resumes;pause.textContent=paused?'继续':'暂停';
 $('#run-label').textContent=!j?'就绪':ending||resumes||(busy?(j.preparing?'正在准备对手':`${runSpeed(j)?'':'正在模拟 '}${jobProgress(j)}`):paused?`已暂停 ${jobProgress(j)}`:j.status==='complete'?'实验完成':j.status==='error'?'实验失败':'实验已取消');
 $('#run-label').title=busy&&!ending?'正在模拟':paused?FM27I18n.label(j.name)||j.id:'';
 $('#run-speed').textContent=busy&&!ending&&!resumes&&!j.preparing?runSpeed(j):'';
 $('#run-detail').textContent=j?.status==='error'||busy&&!ending&&!resumes&&j.completed&&!j.active?.length?j.stage||'':'';
 $('#run-progress').style.width=((j?.projected??j?.total)?100*j.completed/(j.projected??j.total):0)+'%';
}
async function resumeExperiment(id,button){
 button.disabled=true;resumeShown([id],true);
 try{const response=await api('/api/resume',{id,workers:Number($('#workers').value)});await startedExperiment(response.id,false)}catch(e){toast(e.message)}finally{resumeShown([id],false);button.disabled=false}
}
// An experiment other than the one shown has ended: only a short note, the page stays as it is.
const experimentEnd=j=>j.status==='error'?`实验“${FM27I18n.label(j.name)||j.id}”失败：${j.error||''}`:`实验“${FM27I18n.label(j.name)||j.id}”已完成`;
// An experiment that ended without one finished match is gone. What went wrong is said on the page, once and also after the page is loaded again.
const unkeptTold='fm27-unkept';
function experimentUnkept(j){
 const told=JSON.parse(localStorage.getItem(unkeptTold)||'[]'),shown=selectedJob?.id===j.id||loadingJob===j.id||!selectedJob&&activeJob===j.id;
 history=history.filter(job=>job.id!==j.id);
 if(activeJob===j.id){clearTimeout(pollTimer);activeJob=null;}
 if(polledJob?.id===j.id)polledJob=null;
 if(pausing===j.id)pausing=null;
 if(stopping===j.id)stopping=null;
 if(shown){selectedJob=loadingJob=null;if(history.length)void openJob(history[0].id);else if(view==='results')render();}
 if(shown||barJob?.id===j.id)showRunbar();
 if(told.includes(j.id))return;
 if(j.series)seriesRead(j.series.id).catch(()=>seriesViews.delete(j.series.id));
 localStorage.setItem(unkeptTold,JSON.stringify([...told,j.id].slice(-100)));
 const name=FM27I18n.label(j.name)||j.id;
 if(j.status==='cancelled')return toast(`实验“${name}”已取消。没有完成的比赛，因此没有保留。`);
 const detail=[name,...[j.error||j.stage||'','没有完成的比赛，因此没有保留此实验。'].filter(Boolean).map(line=>FM27I18n.translate(line))].join('\n');
 // Several may fail one after another: none of the messages is lost.
 showActionError('实验失败',$('#action-error').hidden||!unkeptShown?detail:`${$('#action-error-detail').textContent}\n\n${detail}`);
 unkeptShown=true;
}
let pollNumber=0;
async function poll(){clearTimeout(pollTimer);const number=++pollNumber;if(!activeJob)return;try{const previous=polledJob?.id===activeJob?polledJob:null,j=await api('/api/jobs/'+activeJob+(previous?'?progress='+previous.completed:''));if(number!==pollNumber)return;if(j.unkept)return experimentUnkept(j);if(j.runs_unchanged)j.runs=previous.runs;else if(j.runs_delta){j.runs=[...(previous?.runs||[]),...j.runs_delta].sort((a,b)=>a.seed-b.seed||a.variant.localeCompare(b.variant));delete j.runs_delta;}polledJob=j;if(loadingJob===j.id)loadingJob=null;
 const selected=!loadingJob&&(!selectedJob||selectedJob.id===j.id),changed=!previous||previous.completed!==j.completed||previous.status!==j.status||previous.stage!==j.stage||previous.active?.length!==j.active?.length||previous.failures?.length!==j.failures?.length;if(selected){const detailIndex=selectedJob?.detailIndex,page=selectedJob?.page;selectedJob={...j,detailIndex,page};}const summary={...j};delete summary.runs;const n=history.findIndex(h=>h.id===j.id);if(n<0)history.unshift(summary);else history[n]=summary;const busy=['queued','running'].includes(j.status);showRunbar(j);if(view==='results'&&selected&&changed)render();if(busy)pollTimer=setTimeout(poll,1200);else{activeJob=null;if(!selected){if(['complete','error'].includes(j.status))toast(experimentEnd(j));}else if(j.status==='error')showActionError('实验失败',j.error||j.stage||'请查看实验结果');else if(j.status==='complete')toast(j.experiment_type==='setpiece_episode'?'定位球片段测试已结束，结果已保存':`已完成：${j.completed} 场`)}}catch(e){if(number!==pollNumber)return;$('#run-label').textContent='正在重新连接';$('#run-detail').textContent=e.message;pollTimer=setTimeout(poll,2500)}}
async function boot(){await window.FM27I18n.ready;const bootView=location.hash.replace('#','').replace(/^pool$/,'tactics');if(['tactics','players','library','lab','results','guide'].includes(bootView))view=bootView;try{[catalog,defaults]=await Promise.all([api('/api/catalog'),api('/api/defaults')]);catalog=window.FM27I18n.catalogue(catalog);state=clone(defaults);showCorrections();try{const saved=await storedScenario('fm27-lab-state-v1');if(saved)state=await restoreScenario(saved)}catch(e){if(localStorage.getItem('fm27-lab-state-v1'))toast('本地方案与当前样本不兼容，已加载原生样本')}history=(await api('/api/jobs?brief=1')).reverse();const running=history.find(j=>j.status==='running');if(running){activeJob=running.id;poll()}else showRunbar();if(history.length&&history[0].id!==running?.id)openJob(history[0].id);render();await initializeBoardRoster();render()}catch(e){$('#workspace').innerHTML=`<div class="results-error">加载失败：${esc(e.message)}。请通过本地启动脚本打开。</div>`}}
$$('[data-view]').forEach(b=>b.onclick=()=>{view=b.dataset.view;render();window.scrollTo(0,0)});
$('#run').onclick=run;$('#cancel').onclick=async()=>{const id=barJob?.id||activeJob;if(!id)return;const button=$('#cancel'),running=barJob?.status!=='paused';button.disabled=true;if(running)endingRun(()=>{stopping=id;});try{await api('/api/cancel',{id});activeJob=id;await poll();if(!running)toast('实验已取消')}catch(e){endingRun(()=>{stopping=null;});toast(e.message)}finally{button.disabled=stopping!==null&&stopping===barJob?.id}};
// Shown at once, in the bar and on the results page; the server's answer follows.
function endingRun(change){change();showRunbar(barJob??polledJob);if(view==='results')render();}
$('#pause').onclick=async()=>{
 const button=$('#pause'),id=barJob?.id||activeJob;if(!id)return;
 if(barJob?.status==='paused')return resumeExperiment(id,button);
 endingRun(()=>{pausing=id;});
 try{if((await api('/api/pause',{id})).accepted)await poll();else endingRun(()=>{pausing=null;});}catch(e){endingRun(()=>{pausing=null;});toast(e.message)}
};
$('#export').onclick=async()=>{try{download('fm27-tactics.json',(await api('/api/phase-plan',state)).scenario)}catch(e){toast(e.message)}};$('#import').onclick=()=>$('#import-file').click();$('#import-file').onchange=async e=>{
 const button=$('#import');try{const file=e.target.files[0];if(!file)return;clearActionError();button.disabled=true;if(/\.fmf$/i.test(file.name))throw Error('比赛战术请在战术板的主队或客队一行导入，定位球请到定位球页导入');if(file.size>1500000)throw Error('方案文件过大');const opened=await openPlan(JSON.parse(await file.text()));if(!opened)return;state=opened;save();render();toast('已打开完整方案');
  const marked=(state.away_tactic_pool?.entries||[]).filter(entry=>entryFindings(entry).length);
  if(marked.length)showActionError('方案中有对手战术不符合游戏规则，运行前请在战术列表中取消勾选或移除',marked.flatMap(entry=>[`战术“${entry.name}”`,...entryFindings(entry)]).join('\n'));
 }catch(err){showActionError('完整方案打开失败',err.message)}finally{e.target.value='';button.disabled=false;button.textContent='打开完整方案 JSON';}
};
$('#reset-no').onclick=()=>$('#confirm-reset').close();$('#reset-yes').onclick=()=>{state=clone(defaults);side=phase=slot=player=0;save();$('#confirm-reset').close();render();toast('已恢复原生样本输入')};
window.addEventListener('DOMContentLoaded',()=>boot(),{once:true}); // later files add to boot
