'use strict';
const poolDefaults=()=>({profile:'away-tactic-pool-v1',enabled:false,entries:[]});
function poolData(){
 const pool=state.away_tactic_pool??=poolDefaults();
 pool.entries??=[];delete pool.uniform;
 return pool;
}
// Same rule as allocate() on the server: largest remainder, ties to the earlier tactic.
function poolAllocate(weights,total){
 const whole=weights.reduce((sum,weight)=>sum+weight,0);
 const counts=weights.map(weight=>Math.floor(weight*total/whole));
 const order=weights.map((_,index)=>index).sort((a,b)=>weights[b]*total%whole-weights[a]*total%whole||a-b);
 order.slice(0,total-counts.reduce((sum,count)=>sum+count,0)).forEach(index=>counts[index]++);
 return counts;
}
// Opponents and team quality, shared by the labs.
const labMatchupNames={underdog:'劣势',even:'势均力敌',favourite:'优势'};
const labMatchupLabel=row=>`${labMatchupNames[row.id]}：CA ${row.tested_ca} 对 ${row.opponent_ca}`;
// How strong a team on the board is, as the server works it out for the results: see strength() in desktop_lab_conditions.py.
function teamStrength(team){
 const values=team.lineup.flatMap((player,slot)=>catalog.strength[slot?'field':'keeper'].map(id=>team.players[player].attributes[id]));
 return Math.round(values.reduce((sum,value)=>sum+value,0)/values.length);
}
// Which teams play when no quality is chosen, and how strong they are; the tested team first, A before B where the two differ.
function boardTeamsText({own,other,standard}){
 const uneven=own.some(value=>value!==other),ours=own.length>1?`A ${own[0]} / B ${own[1]}`:own[0];
 return {uneven,teams:standard?'被测球队与战术板相同，对手为标准球员':'两队与战术板相同',
  strength:uneven?`两队实力不同：首发平均属性 ${ours} 对 ${other}`:`首发平均属性 ${ours} 对 ${other}`,
  short:uneven?`实力不同 ${ours} 对 ${other}`:''};
}
const boardTeamsHtml=teams=>{const text=boardTeamsText(teams);return `<span>${text.teams}</span> · <b${text.uneven?' class="over"':''}>${text.strength}</b>`;};
// A lab without a quality. Opponents from a save are not on the board, and a CA that is missing is not guessed.
function editedPlayersNote(side,career){
 if(!career)return boardTeamsHtml({own:[teamStrength(state.teams[side])],other:teamStrength(state.teams[1-side])});
 const team=state.teams[side],all=team.lineup.map(slot=>team.players[slot]?.native_profile?.current_ability??0);
 return `<span>使用战术板上的球员。</span> <b>${all.every(ca=>ca>0)?`首发平均 CA ${Math.round(all.reduce((sum,ca)=>sum+ca,0)/all.length)}。`:'CA 未知。'}</b>`;
}
// The opponents are those ticked in the tactic list; without any it is the other team on the board.
function labConditions(root,{career,side:testedSide,onChange,onEdit=()=>{}}){
 root.innerHTML=`${career?'':`<fieldset class="attribute-slot-picker lab-opponents"><legend>对手战术</legend>
 <div class="lab-against" data-cond-list></div></fieldset>`}
 <fieldset class="attribute-slot-picker lab-teams"><legend>球队实力</legend>
 <label class="attribute-slot-all"><input type="checkbox" data-cond-teams ${career?'':'checked'}>自动设置双方球队</label>
 <p class="tiny muted">双方都使用标准球员。</p>
 <div class="lab-matchups" role="group" aria-label="实力对阵（被测球队在前）">${catalog.lab_matchups.map(row=>`<label class="attribute-slot-option"><input type="checkbox" data-cond-matchup="${row.id}" ${row.id==='even'?'checked':''}><span>${labMatchupLabel(row)}</span></label>`).join('')}</div>
 <p class="tiny muted" data-cond-note></p></fieldset>`;
 const get=name=>root.querySelector(`[data-cond-${name}]`),matchups=()=>[...root.querySelectorAll('[data-cond-matchup]:checked')].map(input=>input.dataset.condMatchup);
 const entries=()=>state.away_tactic_pool?.entries||[];
 function drawOpponents(){
  drawNote();
  if(career)return;
  get('list').innerHTML=labAgainst(entries().length?entries().map(entry=>entry.name):[boardTactic(1-testedSide()).name]);
  get('list').querySelector('button').onclick=()=>openTacticList();
 }
 function drawTeams(){
  const automatic=get('teams').checked;
  root.querySelectorAll('[data-cond-matchup]').forEach(input=>input.disabled=!automatic);
  drawNote();
 }
 function drawNote(){get('note').innerHTML=`${get('teams').checked?'被测球队在前。':editedPlayersNote(testedSide(),career)} <span>${familiarityText(get('teams').checked)}</span>`;}
 get('teams').onchange=()=>{drawTeams();onChange();};
 root.querySelectorAll('[data-cond-matchup]').forEach(input=>input.onchange=()=>onChange());
 drawOpponents();drawTeams();
 // The list can be changed while the lab is open.
 const pane=root.closest('.lab-pane');
 if(pane)pane.refresh=()=>{onEdit();drawOpponents();onChange();};
 return {redraw:drawOpponents,
  // What was chosen here, to put back when a lab opens again. Team quality is not carried between career and free play.
  choices:()=>({career,automatic:get('teams').checked,matchups:matchups()}),
  restore(saved){
   if(saved.career===career){
    get('teams').checked=saved.automatic;
    root.querySelectorAll('[data-cond-matchup]').forEach(input=>input.checked=saved.matchups.includes(input.dataset.condMatchup));
   }
   drawOpponents();drawTeams();
  },
  payload:()=>({players:get('teams').checked?'automatic':'edited',matchups:matchups(),...(career?{}:{opponents:entries().length?'pool':['current']})}),
  // Players each team keeps in the experiment, starters always among them.
  squadSize:(teams,s,both)=>{
   const sizes=teams.map(t=>t.roster_size||t.players.length);
   return get('teams').checked?Math.min(...sizes):both?Math.min(sizes[s],catalog.lab_venue_squad):sizes[s];
  },
  squadNote:(teams,both)=>!get('teams').checked&&both&&teams.some(t=>(t.roster_size||t.players.length)>catalog.lab_venue_squad)?`主客场各测：每队 ${catalog.lab_venue_squad} 人`:'',
  matchupCount:()=>get('teams').checked?matchups().length:1,opponentCount:()=>entries().length||1,
  problem:()=>get('teams').checked&&!matchups().length?'请至少选择一种实力对阵':''};
}
// The opponents of a lab on one line, and the way to change them.
const labAgainst=names=>`<span class="lab-against-names" title="${esc(names.join('\n'))}"><b>${names.length} 个对手</b> <span translate="no">${esc(names.join(', '))}</span></span> <button type="button" class="button small" data-lab-opponents>更改…</button>`;
const labOpponentName=name=>name==='当前对手'?name:`<span translate="no">${esc(name)}</span>`;
function labConditionsSummary(settings){
 const separator=window.FM27I18n.language==='en'?', ':'、';
 const names=settings.opponent_names||[...new Set((settings.contexts||settings.cases.flatMap(row=>row.entries||[])).map(row=>row.opponent))];
 const lines=[`<b>对手（${names.length}）：</b> ${names.map(labOpponentName).join(separator)}`];
 if(settings.matchups?.length)lines.push(`<b>对阵：</b> ${settings.matchups.map(row=>`<span>${labMatchupLabel(row)}</span>`).join(separator)}`);
 if(settings.players)lines.push(settings.players==='automatic'?'自动设置双方球队':'使用编辑后的球队');
 if(settings.home_away!=null)lines.push(settings.home_away?'主客场各测':'只测一个场地');
 return `<ul class="lab-conditions-summary">${lines.map(line=>`<li>${line}</li>`).join('')}</ul>`;
}
const updateRunbarHeight=()=>document.documentElement.style.setProperty('--runbar-height',$('.runbar').getBoundingClientRect().height+'px');
new ResizeObserver(updateRunbarHeight).observe($('.runbar'));
updateRunbarHeight();
