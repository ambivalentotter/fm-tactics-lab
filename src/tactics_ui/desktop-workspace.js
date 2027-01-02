'use strict';
let matchImportSide=0,matchImportBusy=false,matchExportAvailable=true;
// Only the engine writes a file that the game is known to accept.
function updateMatchExportAvailability(available){if(available!==matchExportAvailable){matchExportAvailable=available;render();}}
const workspaceToolbarPrevious=toolbar;
// One row per team on the board. With two teams the row's name also chooses the team being edited.
toolbar=function(){
 const base=workspaceToolbarPrevious();if(view!=='tactics')return base;
 const sides=editableTeamSides(),single=sides.length===1;
 const rows=sides.map(s=>{
  const t=state.teams[s],label=single?'己方':s?'客队':'主队',tactic=t.tactic_name||'手动战术';
  const name=`${t.name===label?'':`<span class="tag">${label}</span>`}<b>${esc(t.name)}</b>`;
  const pick=single?`<span class="team-pick">${name}</span>`:`<button type="button" class="team-pick" data-side="${s}" aria-pressed="${s===side}">${name}</button>`;
  return `<section class="team-row${s===side?' editing':''}" data-loaded-team="${s}">${pick}<span class="team-tactic" title="${esc(tactic)}">${esc(tactic)}</span><div class="team-load-actions"><button class="button small" data-match-import="${s}" title="导入${label}比赛战术 FMF">导入 FMF</button><button class="button small" data-match-export="${s}" title="${matchExportAvailable?'另存战术 FMF':'导出需要比赛引擎，请先设置游戏目录'}">导出 FMF</button>${single?'':`<button class="button small" data-tactic-add="${s}" title="${s?'作为对手加入战术列表':'作为测试战术加入战术列表'}">加入列表</button>`}${single?'':boardRosterControls(s)}${t.players.some(p=>p.source_uid!=null)?rosterFileButton(s):''}</div></section>`;
 });
 return base.replace('<div class="toolbar-left">','<div class="toolbar-left team-rows">'+rows.join(''));
};
const workspaceBindPrevious=bind;
bind=function(){workspaceBindPrevious();
 bindBoardRosterControls();bindRosterFiles();
 $$('[data-match-import]').forEach(b=>{b.disabled=matchImportBusy;b.onclick=()=>{matchImportSide=+b.dataset.matchImport;$('#match-file').click();};});
 $$('[data-match-export]').forEach(b=>{b.disabled=!matchExportAvailable;b.onclick=async()=>{const target=+b.dataset.matchExport;try{b.disabled=true;b.textContent='写入并核验…';const result=await api('/api/export-fmf',{side:target,scenario:state});downloadBinary(result);}catch(e){toast(e.message);}finally{render();}};});
};
// The save and club that the board plays for; null without them.
const savedClub=()=>saveMode==='save'&&saveInfo?.status==='complete'&&saveClub!=null?`${saveInfo.id} ${saveClub}`:null;
async function importMatchTactic(file,target){
 if(!/\.fmf$/i.test(file.name))throw Error('请选择比赛战术 FMF 文件');
 if(file.size>4*1024*1024)throw Error('FMF 文件超过 4 MB');
 const bytes=new Uint8Array(await file.arrayBuffer());
 let binary='';for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));
 const club=savedClub(),ours=target===0&&club!==null,loaded=ours&&`${saveLoaded?.save_id} ${saveLoaded?.club_uid}`===club;
 const result=await api('/api/import-fmf',{side:target,scenario:state,file_base64:btoa(binary)});
 // A tactic without a name is called by its file, also by the server when it adds the squad.
 const tactic=result.scenario.teams[target],name=tactic.tactic_name||=file.name.replace(/\.fmf$/i,'');
 // The selected team is not on the board yet: its players take the place of the board's.
 const bound=ours&&!loaded&&saveRoster&&savedClub()===club?await api('/api/save/load',{id:saveInfo.id,club_uid:saveClub,tactic_index:'board',
  lineup:saveRoster.manualSelection?saveRoster.picks:null,
  bench:(saveRoster.manualSelection||saveRoster.savedBench?.length)?saveRoster.bench:null,scenario:result.scenario}):null;
 if(savedClub()!==club)throw Error('存档或球队已更换，战术未导入');
 // The board changes only now, when nothing can fail any more.
 state=(bound||result).scenario;side=target;
 if(bound){
  saveLoaded={...bound.source,tactic_index:'board',tactic_name:name};
  localStorage.setItem('fm27-career-original',JSON.stringify(state.teams[0]));
 }else if(loaded)saveLoaded={...saveLoaded,tactic_index:'board',tactic_name:name,notice:'已载入外部 .fmf 战术，沿用当前存档球队真实球员名单。'};
 if(bound||loaded){
  if(saveRoster)saveRoster.tacticChoice='board';
  saveModeDraft();drawSaveMode();
 }
 save();toast(`${target?'客队':'主队'}已加载比赛战术：${name}${result.report?.native_roundtrip_verified===false?'。未使用比赛引擎读取此文件。':''}`);
 showRuleNotes(name,result.report?.notes);
}
$('#match-file').onchange=async e=>{
 const file=e.target.files[0];if(!file)return;
 clearActionError();matchImportBusy=true;render();
 try{await importMatchTactic(file,matchImportSide);}
 catch(error){showActionError('比赛战术导入失败',file.name+' · '+error.message);}
 finally{matchImportBusy=false;e.target.value='';render();}
};
// Document leases survive navigation/reload without leaving a separate service window.
if(!desktopInvoke){
 const desktopPage=crypto.randomUUID();
 function desktopPresence(action){const body=JSON.stringify({page:desktopPage,action});if(action==='close')navigator.sendBeacon('/api/desktop-presence',new Blob([body],{type:'application/json'}));else fetch('/api/desktop-presence',{method:'POST',headers:{'Content-Type':'application/json'},body,keepalive:true}).catch(()=>{});}
 window.addEventListener('pageshow',()=>desktopPresence('open'));
 window.addEventListener('pagehide',()=>desktopPresence('close'));
 setInterval(()=>desktopPresence('open'),15000);desktopPresence('open');
}
let boardRosterSource=null;
let boardRosterLoading=null,boardRosterBusy=false;
function sampleNames(team,side){
 const pattern=side?/^客队球员\s*\d+$/:/^主队球员\s*\d+$/;
 return team.lineup.every(i=>!team.players[i].source_uid&&pattern.test(team.players[i].name));
}
function boardRosterControls(side){
 if(!boardRosterSource?.clubs.length)return '<button class="button small" data-open-career>从存档载入球员</button>';
 const clubs=boardRosterSource.clubs;
 const current=state.teams[side].roster_source?.club_uid??clubs.find(c=>c.name===state.teams[side].name)?.uid??
  (side?boardRosterSource.opponent:boardRosterSource.own);
 return '<div class="team-load-actions"><label>存档球队 '+select([{id:'',label:'选择球队'},...clubs.map(c=>({id:c.uid,label:c.name+(c.league_name?' · '+c.league_name:'')}))],current??'','data-roster-club="'+side+'"')+
 '</label><button class="button small" data-load-roster="'+side+'">'+(boardRosterLoading===side?'正在读取…':'载入球员名单')+'</button></div>';
}
async function fetchBoardTeam(source,side,uid,scenario){
 const team=await api('/api/save/board-roster',{id:source.id,club_uid:uid,side,scenario});
 await refreshPlayerLabels(source.id,false,uid);
 return team;
}
function replaceBoardRoster(scenario,side,loaded){
 const previous=scenario.teams[side],markers=scenario.teams[1-side];
 const sameSave=previous.roster_source?.id&&previous.roster_source.id===loaded.roster_source?.id;
 const uid=(t,i)=>i<(t.roster_size??t.players.length)?t.players[i]?.source_uid:null;
 const prior=new Map();
 if(sameSave)previous.players.forEach((p,i)=>{if(uid(previous,i)!=null)prior.set(p.source_uid,i);});
 const settings=markers.opposition.players;
 markers.opposition.players=settings.map((_,i)=>{
  const old=prior.get(uid(loaded,i));
  return old!=null&&settings[old]?{...settings[old]}:{press:0,mark:0,tackle:0,foot:0,personal:false};
 });
 if(!sameSave){
  delete markers.opposition.by_player_uid;
  delete loaded.opposition.by_player_uid;
 }
 const order=t=>t.lineup.concat(t.players.map((_,i)=>i).filter(i=>!t.lineup.includes(i)));
 const before=order(previous),after=order(loaded);
 for(const cell of markers.phases.flat()){
  if(cell.target_player===255)continue;
  const target=sameSave?uid(previous,before[cell.target_player]):null;
  const next=target==null?-1:after.findIndex(i=>uid(loaded,i)===target);
  cell.target_player=next<0?255:next;
  if(next<0&&cell.instructions['14']===34)cell.instructions['14']=0;
 }
 scenario.teams[side]=loaded;
}
async function initializeBoardRoster(){
 if(!state)return;
 const requested=saveMode==='save'?saveInfo?.id:null,managed=saveClub;
 const mode=saveMode;
 const scenario=state;
 try{
  const source=await api('/api/save/board-clubs',mode==='save'&&saveInfo?.id?{id:saveInfo.id,managed:saveClub}:{});
  if(state!==scenario||saveMode!==mode||mode==='save'&&(saveInfo?.id!==requested||saveClub!==managed))return;
  boardRosterSource=source;
  if(source.id)void refreshPlayerLabels(source.id);
  if(!source.clubs.length)return;
  const sides=mode==='save'?[source.own]:[source.own,source.opponent];
  for(const [side,defaultClub] of sides.entries()){
   const existing=scenario.teams[side],binding=existing.roster_source;
   const oldRoster=existing.players.some(p=>p.source_uid!=null);
   // Legacy drafts have no proven save binding. Only an explicit roster load
   // may replace their edited players, lineup and attributes.
   if(oldRoster&&!binding)continue;
   const sameSource=binding?.id===source.id;
   if(sameSource)await refreshPlayerLabels(source.id,false,binding.club_uid);
   if(!sampleNames(existing,side)&&(!oldRoster||sameSource&&(mode==='free'||binding.club_uid===source.own)))continue;
   // Preserve the chosen club when changing seasons if it is available in the new save.
   const previous=mode==='free'&&source.clubs.find(c=>binding?c.uid===binding.club_uid:c.name===existing.name);
   const uid=previous?previous.uid:defaultClub;
   if(uid==null)continue;
   const before=JSON.stringify(scenario.teams[side]);
   const team=await fetchBoardTeam(source,side,uid,scenario);
   if(state!==scenario||saveMode!==mode||boardRosterSource!==source||mode==='save'&&(saveInfo?.id!==requested||saveClub!==managed))return;
   if(JSON.stringify(scenario.teams[side])!==before)continue;
   replaceBoardRoster(scenario,side,team);
   save();
  }
 }catch(e){showActionError('载入存档球员失败',e.message);}
}
function bindBoardRosterControls(){
 $$('[data-open-career]').forEach(button=>button.onclick=()=>setSaveMode('save'));
 $$('[data-load-roster]').forEach(button=>{
  button.disabled=boardRosterBusy;
  button.onclick=async()=>{
   const target=Number(button.dataset.loadRoster);
   const choice=$('[data-roster-club="'+target+'"]').value;
   if(choice==='')return toast('请选择存档球队');
   const source=boardRosterSource,scenario=state,before=JSON.stringify(scenario.teams[target]);
   try{
    boardRosterBusy=true;boardRosterLoading=target;button.disabled=true;button.textContent='正在读取…';
    const loaded=await fetchBoardTeam(source,target,Number(choice),scenario);
    await refreshPlayerLabels(source.id);
    if(state!==scenario||saveMode!=='free'||boardRosterSource!==source||JSON.stringify(scenario.teams[target])!==before)return;
    replaceBoardRoster(scenario,target,loaded);side=target;slot=player=0;save();saveModeDraft();
   }catch(e){showActionError('载入存档球员失败',e.message);}
   finally{boardRosterBusy=false;boardRosterLoading=null;render();}
  };
 });
}
