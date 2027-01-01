// A game tactic file on the board: with a save open, both steps succeed or nothing changes.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../src/tactics_ui/desktop-workspace.js'),'utf8');
const script=source.slice(0,source.indexOf('// Document leases survive'));
const team=(name,tactic_name,player)=>({name,tactic_name,players:[{name:player}]});
function board(change={},answers={}){
 const calls=[],store={},shown={toasts:[],errors:[],notes:[],saved:0,drafts:0,drawn:0,compared:0};
 const input={},context=vm.createContext({
  state:{teams:[team('Board club','Old','Board player'),team('Visitors','Theirs','Visitor')]},reference:'before',side:1,slot:0,view:'tactics',
  saveMode:'save',saveInfo:{id:'save',status:'complete'},saveClub:7,saveLoaded:null,
  saveRoster:{picks:[1,2],bench:[3],manualSelection:true,tacticChoice:'0'},
  toolbar:()=>'',bind(){},render(){},clearActionError(){},clone:structuredClone,btoa,esc:String,$$:()=>[],$:()=>input,
  toast:text=>shown.toasts.push(text),showRuleNotes:(name,notes)=>shown.notes.push([name,notes]),showActionError:(title,text)=>shown.errors.push(text),
  save:()=>shown.saved++,saveModeDraft:()=>shown.drafts++,drawSaveMode:()=>shown.drawn++,storeComparisonReference:()=>shown.compared++,
  localStorage:{setItem:(key,value)=>store[key]=value},
  api:async(url,data)=>{
   calls.push([url,structuredClone(data)]);
   await answers.during?.(url,context);
   const answer=answers[url];
   if(answer instanceof Error)throw answer;
   if(answer)return answer;
   const scenario=structuredClone(data.scenario);
   if(url==='/api/import-fmf'){scenario.teams[data.side].tactic_name='New';return {scenario,report:{native_roundtrip_verified:true}};}
   scenario.teams[0].players=[{name:'Save player'}];
   return {scenario,source:{save_id:data.id,club_uid:data.club_uid,tactic_name:'x',notice:'from the save'}};
  },...change});
 vm.runInContext(script,context);
 const read=name=>vm.runInContext(name,context);
 const open=async(target=0,name='tactic.fmf',size=4)=>{
  vm.runInContext('matchImportSide='+target,context);
  await input.onchange({target:{files:[{name,size,arrayBuffer:async()=>new ArrayBuffer(size)}],value:'x'}});
  assert.equal(read('matchImportBusy'),false);
 };
 return {context,calls,store,shown,read,open};
}
const before=JSON.stringify(board().context.state);
(async()=>{
 // The selected team is not on the board yet: its squad comes with the tactic.
 let page=board();
 await page.open();
 assert.deepEqual(page.calls.map(([url])=>url),['/api/import-fmf','/api/save/load']);
 const sent=page.calls[1][1];
 assert.deepEqual([sent.id,sent.club_uid,sent.tactic_index,sent.lineup,sent.bench,sent.scenario.teams[0].tactic_name],['save',7,'board',[1,2],[3],'New']);
 assert.deepEqual([page.context.state.teams[0].tactic_name,page.context.state.teams[0].players[0].name,page.context.side],['New','Save player',0]);
 assert.deepEqual([page.context.saveLoaded.tactic_index,page.context.saveLoaded.tactic_name,page.context.saveRoster.tacticChoice],['board','New','board']);
 assert.equal(page.context.reference.teams[0].players[0].name,'Save player');
 assert.ok(page.store['fm27-career-original'].includes('Save player'));
 assert.deepEqual([page.shown.saved,page.shown.drafts,page.shown.drawn,page.shown.compared,page.shown.errors.length],[1,1,1,1,0]);

 // Either step fails, or the save, the club or the mode changes in between: the board stays as it was.
 const untouched=(page,reason)=>{
  assert.equal(JSON.stringify(page.context.state),before);
  assert.deepEqual([page.context.reference,page.context.side,page.context.saveLoaded,page.context.saveRoster?.tacticChoice??'0',page.shown.saved,page.shown.drafts],['before',1,null,'0',0,0]);
  assert.equal(Object.keys(page.store).length,0);
  assert.equal(page.shown.toasts.length,0);
  assert.equal(page.shown.errors.length,1);
  assert.match(page.shown.errors[0],reason);
 };
 for(const url of ['/api/import-fmf','/api/save/load']){
  page=board({},{[url]:Error('not possible')});
  await page.open();
  untouched(page,/^tactic\.fmf · not possible$/);
  for(const change of [context=>context.saveClub=8,context=>context.saveInfo={id:'other',status:'complete'},context=>context.saveMode='free']){
   page=board({},{during:(called,context)=>{if(called===url)change(context);}});
   await page.open();
   untouched(page,/存档或球队已更换，战术未导入/);
  }
 }

 // A team that is loaded already keeps its players; the away team and free mode only take the tactic.
 page=board({saveLoaded:{save_id:'save',club_uid:7,tactic_index:0,tactic_name:'Old'}});
 await page.open();
 assert.deepEqual(page.calls.map(([url])=>url),['/api/import-fmf']);
 assert.deepEqual([page.context.state.teams[0].players[0].name,page.context.saveLoaded.tactic_name,page.context.saveLoaded.tactic_index,page.shown.drafts],['Board player','New','board',1]);
 for(const [change,target] of [[{},1],[{saveMode:'free'},0],[{saveInfo:null},0],[{saveClub:null},0]]){
  page=board(change);
  await page.open(target);
  assert.deepEqual([page.calls.length,page.context.state.teams[target].tactic_name,page.context.saveLoaded,page.shown.saved,page.shown.drawn],[1,'New',null,1,0]);
 }

 // A tactic without a name is called by its file, and the server is told so.
 for(const change of [{},{saveMode:'free'}]){
  const nameless=JSON.parse(before);nameless.teams[0].tactic_name='';
  page=board(change,{'/api/import-fmf':{scenario:nameless,report:{}}});
  await page.open(0,'Counter 4231.FMF');
  assert.equal(page.calls.at(-1)[1].scenario.teams[0].tactic_name,change.saveMode?'Old':'Counter 4231');
  assert.equal(page.context.state.teams[0].tactic_name,'Counter 4231');
  assert.match(page.shown.toasts[0],/：Counter 4231$/);
 }

 // What the game keeps without offering it is shown, and the tactic is loaded.
 page=board({saveMode:'free'},{'/api/import-fmf':{scenario:JSON.parse(before),report:{notes:['one','two']}}});
 await page.open();
 assert.deepEqual([structuredClone(page.shown.notes),page.shown.errors,page.shown.saved],[[['Old',['one','two']]],[],1]);

 // Files that cannot be a tactic are not sent, and a file read without the engine says so.
 for(const [name,size,reason] of [['tactic.json',4,/请选择比赛战术 FMF 文件/],['tactic.fmf',4*1024*1024+1,/超过 4 MB/]]){
  page=board();
  await page.open(0,name,size);
  assert.equal(page.calls.length,0);
  untouched(page,reason);
 }
 page=board({saveMode:'free'},{'/api/import-fmf':{scenario:JSON.parse(before),report:{native_roundtrip_verified:false}}});
 await page.open();
 assert.match(page.shown.toasts[0],/未使用比赛引擎读取此文件/);

 // Without the engine a tactic cannot be exported: the button is off and says what is missing.
 {
  const button={dataset:{matchExport:'0'}};
  let rendered=0;
  page=board({$$:selector=>selector==='[data-match-export]'?[button]:[],render:()=>rendered++,
   editableTeamSides:()=>[0],bindBoardRosterControls(){},bindRosterFiles(){},boardRosterControls:()=>'',rosterFileButton:()=>''});
  page.read('bind()');
  assert.equal(button.disabled,false);
  page.read('updateMatchExportAvailability(true)');
  assert.equal(rendered,0);
  page.read('updateMatchExportAvailability(false)');
  page.read('bind()');
  assert.deepEqual([button.disabled,rendered],[true,1]);
  assert.match(page.read('toolbar()'),/<p class="tiny muted">导出需要比赛引擎，请先设置游戏目录<\/p>/);
 }
 // The header's import button keeps its name after use.
 const app=fs.readFileSync(path.join(__dirname,'../src/tactics_ui/app.js'),'utf8'),html=fs.readFileSync(path.join(__dirname,'../src/tactics_ui/index.html'),'utf8');
 assert.equal(app.match(/button\.disabled=false;button\.textContent='([^']+)'/)[1],html.match(/<button id="import"[^>]*>([^<]+)</)[1]);
 console.log('Tactic import keeps the board whole');
})().catch(error=>{console.error(error);process.exitCode=1;});
