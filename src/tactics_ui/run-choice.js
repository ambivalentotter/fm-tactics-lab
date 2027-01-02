'use strict';
// What Run plays: the two teams on the board against each other, or the tactic list. The first choice can also be
// compared with a setup kept earlier (A/B): A and the team on the board now (B) play on the same seeds against the
// same opponents. In save match mode the opponents are the save's, and A can also be the tactic as it was imported.
// The ticks of the tactic list stay as they are, whatever Run plays.
const runChoiceKey='fm27-run-choice';
// plays: 'board' or 'list'; until the user chooses, a ticked list plays. ab and against: per mode.
let runChoice={plays:null,ab:{free:false,save:false},with:'imported',against:'board'};
try{runChoice={...runChoice,...JSON.parse(localStorage.getItem(runChoiceKey)||'{}')};}catch(_){}
function chooseRun(change){
 runChoice={...runChoice,...change};
 localStorage.setItem(runChoiceKey,JSON.stringify(runChoice));
 tacticsChanged();drawTacticList();
}
const listTicked=()=>tacticsTaking('test').length+tacticsTaking('opponent').length>0;
const playsList=()=>saveMode!=='save'&&(runChoice.plays??(listTicked()?'list':'board'))==='list';

// A, the kept setup ----------------------------------------------------------
// One for each mode: {scenario, saved_at}. saved_at is null for one kept by an earlier version.
let keptSetups={free:null,save:null};
const keptKey=mode=>'fm27-mode-reference-'+mode,keptTimes='fm27-reference-times',keptBefore='fm27-lab-reference-v1';
async function readKeptSetups(){
 let times={};
 try{times=JSON.parse(localStorage.getItem(keptTimes)||'{}')||{};}catch(_){}
 for(const mode of ['free','save']){
  const key=mode==='free'&&localStorage.getItem(keptKey(mode))===null?keptBefore:keptKey(mode);
  try{
   const stored=await storedScenario(key,'reference',mode),scenario=stored&&await restoreScenario(stored,'reference',mode);
   // An earlier version kept the tactic as imported by itself; that one can be chosen anyway.
   const imported=mode==='save'&&scenario&&JSON.stringify(scenario.teams?.[0])===localStorage.getItem('fm27-career-original');
   keptSetups[mode]=scenario?.teams?.length===2&&!imported?{scenario,saved_at:times[mode]??null}:null;
  }catch(_){keptSetups[mode]=null;}
 }
}
let setupSaid=''; // shown in the window until it closes
function keepSetup(){
 const mode=saveMode,kept={scenario:clone(state),saved_at:Date.now()};
 delete kept.scenario.away_tactic_pool;
 try{storeKeptSetup(mode,kept);}catch(_){toast('方案 A 没有保存：浏览器的存储空间已满');return;}
 keptSetups[mode]=kept;setupSaid='已保存为 A。修改战术板，再运行 A/B 对比。';
 chooseRun({ab:{...runChoice.ab,[mode]:true},...(mode==='save'?{with:'saved'}:{})});
}
function storeKeptSetup(mode,kept){
 localStorage.setItem(keptKey(mode),JSON.stringify(kept.scenario));
 let times={};
 try{times=JSON.parse(localStorage.getItem(keptTimes)||'{}')||{};}catch(_){}
 localStorage.setItem(keptTimes,JSON.stringify({...times,[mode]:kept.saved_at}));
 if(mode==='free')localStorage.removeItem(keptBefore);
}
function dropKeptSetup(){
 if(!confirm('移除已保存的方案 A？战术板不受影响。'))return;
 setupSaid='';
 const mode=saveMode;
 keptSetups[mode]=null;localStorage.removeItem(keptKey(mode));
 if(mode==='free')localStorage.removeItem(keptBefore);
 chooseRun({ab:{...runChoice.ab,[mode]:false},...(mode==='save'?{with:'imported'}:{})});
}
const keptName=team=>team.tactic_name||FM27I18n.label(team.name)||FM27I18n.translate('手动战术');
const keptTime=kept=>kept.saved_at?new Date(kept.saved_at).toLocaleString(window.FM27I18n.language,{dateStyle:'medium',timeStyle:'short'}):'';
const usesImported=()=>saveMode==='save'&&runChoice.with!=='saved';
const importedTeam=()=>{try{return JSON.parse(localStorage.getItem('fm27-career-original')||'null');}catch(_){return null;}};
// The home team of A, or null while there is none.
const teamOfA=()=>usesImported()?importedTeam():keptSetups[saveMode]?.scenario.teams[0]??null;
const comparesSetups=()=>!playsList()&&!!runChoice.ab[saveMode]&&!!teamOfA();
// Both setups meet the same opponents: the away team on the board, or the ticked opponents of the list.
const setupOpponents=()=>saveMode!=='save'&&comparesSetups()&&runChoice.against==='list'?tacticsTaking('opponent'):[];

// What a run is made of: the tactics and opponents of the list it uses, and whether A plays too.
function runPlan(){
 return playsList()?{tests:tacticsTaking('test'),opponents:tacticsTaking('opponent'),compares:false}
  :{tests:[],opponents:setupOpponents(),compares:comparesSetups()};
}
// A as the other side of the run. Its home team is the kept one with everything it had; the opponent, and the
// match conditions, are those of B. The save's own opponents replace the away team in save match mode.
async function setupA(scenario){
 if(usesImported())return {...scenario,teams:[await careerOriginal(),clone(scenario.teams[1])]};
 const kept=clone(keptSetups[saveMode].scenario);
 if(saveMode!=='save')return {...scenario,rules:kept.rules,teams:[kept.teams[0],clone(scenario.teams[1])]};
 const own=team=>team.roster_source&&[team.roster_source.id,team.roster_source.club_uid].join();
 if(own(kept.teams[0])!==own(scenario.teams[0]))throw Error('方案 A 来自其他存档或球队，请重新保存');
 return kept;
}
async function addSetupA(data){
 if(!comparesSetups())return data;
 data.reference=await setupA(data.scenario);
 data.setups={kind:usesImported()?'imported':'saved',saved_at:usesImported()?null:keptSetups[saveMode].saved_at};
 return data;
}
// The scenario of a run without the tactic list's opponents.
function withoutOpponents(scenario){const {away_tactic_pool,...rest}=scenario;return rest;}

// Differences ----------------------------------------------------------------
const differenceNames={
 mentality:()=>'比赛心态',positions:n=>`站位：${n} 处`,roles:n=>`角色与职责：${n} 处`,player_instructions:n=>`球员指令：${n} 处`,
 instructions:n=>`球队指令：${n} 项`,lineup:n=>`首发：${n} 个位置`,squad:n=>`比赛名单：${n} 名新球员`,attributes:n=>`球员属性：${n} 名球员`,
 setpieces:()=>'定位球',takers:()=>'主罚人选',captains:()=>'队长人选',opposition:()=>'针对性指令',
};
function differencesHtml(rows){
 return `<ul class="setup-differences">${rows.filter(row=>differenceNames[row.key]).map(row=>`<li><span>${differenceNames[row.key](row.count)}</span>${row.names?.length?` <small translate="no">${esc(row.names.map(name=>FM27I18n.label(name)).join(', '))}${row.count>row.names.length?' …':''}</small>`:''}</li>`).join('')}</ul>`;
}
// On the results page: what B had different from A.
function setupReport(job){
 const {differences,saved_at}=job.setups;
 return `<div class="setup-report"><h4>B 的改动</h4>${differences.length?differencesHtml(differences):'<p class="tiny muted">两套方案完全相同</p>'}${
  saved_at?`<p class="tiny muted"><span>方案 A 保存于</span> <time>${esc(keptTime(job.setups))}</time></p>`:''}</div>`;
}

// The teams of a run without a chosen quality: A and B may have different players, and one or two tactics meet the
// opponents of the list with standard players, three or more with those of the board.
function runTeams(){
 const {tests,opponents,compares}=runPlan(),own=[...(compares?[teamOfA()]:[]),state.teams[0]].map(teamStrength),standard=opponents.length>0&&tests.length<3;
 return {own:own[0]===own.at(-1)?own.slice(0,1):own,other:standard?catalog.strength.standard:teamStrength(state.teams[1]),standard};
}

// The panel above the bar ------------------------------------------------------
const runBoardFacts=team=>`<strong translate="no">${esc(team.name||'')}</strong><span translate="no">${esc(team.tactic_name||'')}</span><small>${team.phases.map(cells=>tacticShape(cells)).join(' / ')}</small>`;
function runBoardHtml(){
 const career=saveMode==='save',kept=keptSetups[saveMode],on=!!runChoice.ab[saveMode]&&!!teamOfA(),opponents=tacticsTaking('opponent').length,qualities=career?[]:runQualities();
 const keptRow=kept?`<span class="setup-kept"><b>A</b> <strong translate="no">${esc(keptName(kept.scenario.teams[0]))}</strong> <small>${kept.saved_at?`<span>保存于</span> <time>${esc(keptTime(kept))}</time>`:'<span>由较早版本保存</span>'}</small></span>
   <button type="button" class="button small" data-setup="view">查看</button><button type="button" class="button small" data-setup="drop">移除</button>`:'<span class="tiny muted">还没有保存方案 A</span>';
 return `<p class="run-teams"><span>${runBoardFacts(state.teams[0])}</span><i translate="no">vs</i><span>${career?`<strong>所选的存档对手</strong><small>${saveChosen.size} 支球队</small>`:runBoardFacts(state.teams[1])}</span></p>
  <p class="tiny muted">${career?'您的球队使用战术板上的战术、球员和定位球。':qualities.length?'双方使用标准球员，其余按战术板。':boardTeamsHtml(runTeams())}</p>
  <fieldset class="setup-compare"><legend>与已保存的方案对比（A/B）</legend>
   ${kept?'':'<p class="tiny muted">先把当前方案保存为 A，再修改任意内容，然后同时运行两者。</p>'}
   ${career?`<div class="setup-row"><label><input type="radio" name="setup-a" value="imported" ${usesImported()?'checked':''} ${importedTeam()?'':'disabled'}>导入时的战术</label><label><input type="radio" name="setup-a" value="saved" ${usesImported()?'':'checked'} ${kept?'':'disabled'}>已保存的方案</label></div>`:''}
   <div class="setup-row">${keptRow}<button type="button" class="button small ${kept?'':'primary'}" data-setup="keep">${kept?'用当前方案替换 A':'将当前方案保存为 A'}</button></div>
   ${setupSaid?`<p class="tiny" role="status">${setupSaid}</p>`:''}
   <label class="setup-on"><input type="checkbox" data-setup-on ${on?'checked':''} ${teamOfA()?'':'disabled'}>运行 A/B 对比</label>
   ${on&&!career&&opponents?`<label class="setup-against">对手 ${select([{id:'board',label:'战术板上的客队'},{id:'list',label:`列表中勾选的 ${opponents} 个对手`}],runChoice.against,'data-setup-against')}</label>`:''}
   <div data-setup-differences></div></fieldset>`;
}
function drawRunBoard(){
 const dialog=tacticListDialog;if(!dialog||!state)return;
 const lab=dialog.openedOn==='lab',list=lab||playsList();
 dialog.dataset.shows=list?'list':'board';
 const choice=dialog.querySelector('[data-run-choice]'),board=dialog.querySelector('[data-run-board]');
 choice.hidden=lab||saveMode==='save';board.hidden=list;
 dialog.querySelector('h2').textContent=lab?'战术列表':'运行什么';
 for(const button of choice.querySelectorAll('button')){
  const active=(button.dataset.runPlays==='list')===playsList();
  button.className=active?'active':'';button.setAttribute('aria-pressed',String(active));
 }
 if(list)return;
 board.innerHTML=runBoardHtml();
 const on=(selector,type,handler)=>{const element=board.querySelector(selector);if(element)element[type]=handler;};
 on('[data-setup=keep]','onclick',()=>{if(!keptSetups[saveMode]||confirm('用当前方案替换已保存的方案 A？'))keepSetup();});
 on('[data-setup=view]','onclick',()=>viewKeptSetup());
 on('[data-setup=drop]','onclick',()=>dropKeptSetup());
 on('[data-setup-on]','onchange',event=>chooseRun({ab:{...runChoice.ab,[saveMode]:event.target.checked}}));
 on('[data-setup-against]','onchange',event=>chooseRun({against:event.target.value}));
 board.querySelectorAll('[name=setup-a]').forEach(input=>input.onchange=()=>chooseRun({with:input.value}));
 drawDifferences(board.querySelector('[data-setup-differences]'));
}
// The server compares the two setups as it would play them.
let differencesAsked=0;
async function drawDifferences(target){
 const asked=++differencesAsked;
 if(!comparesSetups())return;
 let html;
 try{
  const scenario=withoutOpponents(clone(state)),{differences}=await api('/api/setup-differences',{scenario,reference:await setupA(scenario)});
  const quality=saveMode!=='save'&&runQualities().length,away=!usesImported()&&saveMode!=='save'&&!setupOpponents().length&&JSON.stringify(keptSetups.free.scenario.teams[1])!==JSON.stringify(state.teams[1]);
  html=(differences.length?`<h3>B 的改动</h3>${differencesHtml(differences)}`:'<p class="tiny">当前方案与 A 相同。修改战术板后再运行。</p>')
   +(quality&&differences.some(row=>['lineup','squad','attributes'].includes(row.key))?'<p class="tiny over">选择了球队实力，双方使用标准球员：球员的改动不计入。</p>':'')
   +(away?'<p class="tiny muted">保存 A 之后客队有改动。A 和 B 都对阵现在的客队。</p>':'');
 }catch(error){html=`<p class="tiny over">${esc(error.message)}</p>`;}
 if(asked===differencesAsked)target.innerHTML=html;
}
function viewKeptSetup(){
 const kept=keptSetups[saveMode],team=kept.scenario.teams[0],roleNames=roles();
 const cell=(phase,index)=>{const at=team.phases[phase][index];return `<td>${esc(desktopPositionNames[at.position]??at.position)}</td><td>${esc(roleNames[at.role]?.label??at.role)}</td>`;};
 const dialog=document.createElement('dialog');
 dialog.className='save-dialog setup-view';dialog.setAttribute('aria-labelledby','setup-view-title');
 dialog.innerHTML=`<h2 id="setup-view-title"><span>方案 A</span> <span translate="no">${esc(keptName(team))}</span></h2>
  <p class="tiny muted"><span translate="no">${esc(team.name||'')}</span> · <span>${esc(tacticMentality(team.mentality))}</span> · ${team.phases.map(cells=>tacticShape(cells)).join(' / ')}${kept.saved_at?` · <time>${esc(keptTime(kept))}</time>`:''}</p>
  <div class="table-scroll"><table><thead><tr><th>首发</th><th colspan="2">有球</th><th colspan="2">无球</th></tr></thead>
  <tbody>${team.lineup.map((player,index)=>`<tr><th scope="row" translate="no">${esc(displayName(team.players[player]))}</th>${cell(0,index)}${cell(1,index)}</tr>`).join('')}</tbody></table></div>
  <div class="dialog-actions"><button type="button" class="button" data-restore title="主队的战术、球员、属性、定位球和针对性指令">放回战术板</button><button type="button" class="button primary" data-close>关闭</button></div>`;
 dialog.querySelector('[data-close]').onclick=()=>dialog.close();
 dialog.querySelector('[data-restore]').onclick=()=>{
  if(!confirm('用方案 A 替换战术板上的主队？当前的修改会丢失。'))return;
  state.teams[0]=clone(team);state.rules=kept.scenario.rules;dialog.close();save();render();tacticsChanged();
 };
 dialog.onclose=()=>dialog.remove();
 document.body.append(dialog);dialog.showModal();
}

// In words ---------------------------------------------------------------------
// The bar's button names the next run; the board's note only where something other than its two teams plays.
function runButtonText(){
 if(!comparesSetups())return saveMode==='save'?'对阵：您的球队':'对阵：主队对客队';
 return usesImported()?'对阵：A/B，对导入时的战术':'对阵：A/B，对已保存的 A';
}
function runNoteText(){
 if(!comparesSetups())return '';
 return usesImported()?'运行 A/B：A 为导入时的战术，B 为战术板。':setupOpponents().length?'运行 A/B：A 为已保存的方案，B 为战术板，对阵列表中勾选的对手。':'运行 A/B：A 为已保存的方案，B 为战术板。';
}
