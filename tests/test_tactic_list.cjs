// The tactic list: order, the line, the two boxes, twins, the opponents of the scenario and the bar's button. The page itself is tried in a browser.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const {Element,tacticNames}=require('./page_stub.cjs');
const source=fs.readFileSync(path.join(__dirname,'../src/tactics_ui/tactic-list.js'),'utf8');
const logic=tacticNames+source.slice(0,source.indexOf('function tacticListChanged()'))
 +source.slice(source.indexOf('const chosenTactics'),source.indexOf('const tacticBoxNames'))+source.slice(source.indexOf('function selectTactic'),source.indexOf('function moveChosen'))
 +source.slice(source.indexOf('function removeTactics'),source.indexOf('// The tactic of a row for the home team'));
const cells=(...positions)=>positions.map(position=>({position,role:'R',duty:'1',instructions:{1:0,2:0}}));
const shape=['GK','DL','DCL','DCR','DR','DML','DMR','AML','AMC','AMR','STC'];
let number=0;
const tactic=(mentality=++number)=>({tactic_name:'x',mentality,instructions:{1:1,2:2},native_extra_team_bits:'0',phases:[cells(...shape),cells(...shape)]});
// The file in the data folder, as the server keeps it.
const pause=()=>new Promise(resolve=>setTimeout(resolve,5));
async function page(server={rows:null},browser={},pool=[]){
 const c={structuredClone,crypto:{randomUUID:()=>'id'+ ++number},toasts:[],save(){},saveMode:'free',FM27I18n:{translate:text=>text,label:text=>text},
  localStorage:{getItem:key=>browser[key]??null,removeItem:key=>{delete browser[key];}},state:{away_tactic_pool:{enabled:true,entries:pool}},
  api:async(path,data)=>{
   assert.equal(path,'/api/tactic-list');await pause();
   if(server.fails)throw Error('no');
   if(!data)return {rows:server.rows&&structuredClone(server.rows),damaged:server.damaged,findings:server.findings?.(server.rows||[])};
   assert.ok(!server.busy,'one save at a time');server.busy=true;await pause();server.busy=false;
   server.rows=JSON.parse(JSON.stringify(data.rows));server.saves=(server.saves||0)+1;
   return {saved:data.rows.length,findings:server.findings?.(data.rows)};}};
 c.toast=text=>c.toasts.push(text);c.ruleFindings=new Map();c.entryFindings=row=>row.tactic&&c.ruleFindings.get(c.tacticSignature(row.tactic))||[];
 c.poolData=()=>c.state.away_tactic_pool;
 vm.createContext(c);c.esc=String;c.tacticsShown=()=>c.rows();c.tacticListChanged=c.focusTactic=c.drawTacticList=()=>{};
 vm.runInContext(logic+`;this.names=below=>tacticRows.filter(row=>row.below===below).map(row=>row.name).join('');
  this.boxes=name=>{const row=tacticRows.find(row=>row.name===name);return (row.test?'T':'')+(row.opponent?'O':'');};
  this.row=name=>tacticRows.find(row=>row.name===name);this.rows=()=>tacticRows;this.chosen=()=>chosenTactics().map(row=>row.name).join('');this.taking=box=>tacticsTaking(box).map(row=>row.name).join('');`,c);
 await c.loadTactics();await c.storeTactics();
 return c;
}
// The window itself, with the two teams on the board.
async function openWindow(home,away){
 class Dialog extends Element{show(){} scrollIntoView(){} getBoundingClientRect(){return {};}}
 const team=(name,own)=>({name:name+' FC',...own,tactic_name:name}),body=new Dialog('body');
 Element.prototype.scrollIntoView=Element.prototype.scrollTo=()=>{};
 const c=vm.createContext({structuredClone,crypto:{randomUUID:()=>'id'+ ++number},FM27I18n:{translate:text=>text,label:text=>text},localStorage:{getItem:()=>null,removeItem(){}},
  state:{teams:[team('Home',home),team('Away',away)],away_tactic_pool:{enabled:false,entries:[]}},saveMode:'free',view:'tactics',labKind:'role',catalog:{mentalities:[],points:{least:100}},
  api:async()=>({rows:null}),save(){},toast(){},render(){},toolbar:()=>'',bind(){},esc:String,$:()=>null,$$:()=>[],ruleFindings:new Map(),entryFindings:()=>[],
  document:{createElement:tag=>new Dialog(tag),body,activeElement:null,addEventListener(){},removeEventListener(){}},
  playsList:()=>true,runButtonText:()=>'',runNoteText:()=>'',readKeptSetups:async()=>{},showFastMode(){},updateSaveTotal(){},estimateTacticRun(){},labPaneNow:null,
  tacticRunSize:()=>({tests:[],opponents:[],against:[],many:false}),compareCount:String,drawTacticRun(){},drawRunBoard(){},bindTacticRun(){},setupSaid:''});
 c.poolData=()=>c.state.away_tactic_pool;
 vm.runInContext(tacticNames+source+';this.rows=()=>tacticRows;this.seen=tacticListView;this.add=addTactic;this.taking=tacticsTaking;this.openList=openTacticList;',c);
 await pause();
 const dialog=c.openList(),button=name=>dialog.querySelector(`[data-tactic-do="${name}"]`);
 return {c,dialog,button,press:name=>dialog.onclick({target:button(name)}),said:()=>dialog.querySelector('[data-tactic-status]').text,
  list:()=>Array.from(c.rows(),row=>`${row.name}${row.below?' below':''} ${row.test?'T':''}${row.opponent?'O':''}`)};
}
(async()=>{
// Files: what is done to a row while it is read lasts, and a file that cannot be read stays with the reason.
{
 const w=await openWindow(tactic(),tactic()),{c,dialog}=w,answers={},stored=[],waiting=()=>new Promise(resolve=>setTimeout(resolve,20));
 const file=name=>({name:name+'.fmf',size:1,arrayBuffer:async()=>new ArrayBuffer(1)});
 c.btoa=btoa;c.api=(path,data)=>path==='/api/tactics/read'?new Promise((resolve,reject)=>{answers[data.name]={read:found=>resolve({entry:{tactic:found}}),fail:text=>reject(Error(text))};})
  :(stored.push(data.rows.map(row=>row.name)),Promise.resolve({}));
 vm.runInContext('this.load=importTactics;this.move=placeTactics;this.reason=readingProblem;this.size=box=>tacticsTaking(box).length;',c);
 const row=name=>dialog.querySelectorAll('[data-tactic-row]').find(element=>element.text.includes(name)),box=(name,which)=>row(name).querySelector(`[data-tactic-box="${which}"]`);
 const tick=(name,which,checked)=>{const target=box(name,which);target.checked=checked;dialog.onchange({target});},press=(name,which)=>dialog.onclick({target:row(name).querySelector(`[data-tactic-${which}]`)});
 c.load(['One','Two','Three','Four'].map(file));await waiting();
 assert.deepEqual(w.list(),['One T','Two T','Three T','Four T']);assert.match(row('One').text,/正在读取…/);
 c.seen.selected.clear();
 tick('One','test',false);c.move([c.rows()[1]],true);press('Four','drop');
 const [one,two,three]=[tactic(),tactic(),tactic()];
 answers.One.read(one);answers.Two.read(two);answers.Four.read(one);await waiting();
 assert.deepEqual(w.list(),['One ','Three T','Two below O']);
 // Steam is not running: the engine's own words begin like this.
 const steam='比赛引擎未连接到 Steam';const engine=fs.readFileSync(path.join(__dirname,'../src/desktop_engine.py'),'utf8');
 assert.ok(engine.includes(`'no_steam', '${steam}`));
 for(const [,words] of engine.matchAll(/return '(?:no_steam|pending|other)', '([^']*)'/g))assert.match(c.reason(words),/^[^。]*。?$/,words);
 answers.Three.fail(steam+'。请在同一 Windows 用户下启动 Steam，并登录拥有 FM27 的账号。处理后请重试。');await waiting();
 assert.deepEqual(w.list(),['One ','Three ','Two below O']);
 assert.match(row('Three').text,/Steam 未运行，请启动后重试/);assert.doesNotMatch(row('Three').text,/正在读取/);assert.match(w.said(),/1 个文件未能读取/);
 // It takes part as nothing, whatever is ticked, and is not kept.
 assert.equal(box('Three','test').disabled,true);
 dialog.onchange({target:Object.assign(dialog.querySelector('[data-tactic-all="test"]'),{checked:true})});c.move([c.rows()[1]],true);c.move([c.rows().find(other=>other.name==='Three')],false);
 assert.deepEqual([w.list().find(text=>text.startsWith('Three')),c.size('test')],['Three ',2]);
 await c.storeTactics();assert.ok(!stored.at(-1).includes('Three'));
 // Again: it takes the part it had before.
 press('Three','retry');await waiting();assert.match(row('Three').text,/正在读取…/);
 answers.Three.read(three);await waiting();
 assert.deepEqual([w.list().find(text=>text.startsWith('Three')),c.size('test')],['Three T',3]);
 await c.storeTactics();assert.ok(stored.at(-1).includes('Three'));
 // Selected together, they are tried again together; the cross removes one.
 c.load(['Five','Six'].map(file));await waiting();answers.Five.fail('文件损坏');answers.Six.fail('文件损坏');await waiting();
 assert.match(row('Five').text,/文件损坏/);delete answers.Five;delete answers.Six;
 press('Five','retry');await waiting();assert.ok(answers.Five&&answers.Six);
 answers.Five.fail('文件损坏');answers.Six.read(tactic());await waiting();
 press('Five','drop');assert.ok(!w.list().some(text=>text.startsWith('Five')));assert.ok(w.list().includes('Six T'));
}
// One button adds both tactics on the board, the home one above the line and the away one below, each only once.
{
 const mine=tactic(),theirs=tactic(),w=await openWindow(mine,theirs);
 assert.equal(w.button('home'),null);assert.equal(w.button('away'),null);
 w.press('from-board');
 assert.deepEqual([w.list(),w.said(),w.c.seen.selected.size],[['Home T','Away below O'],'已加入主队和客队的战术',2]);
 // Both are there: nothing changes, not even a tick or a name of the user's own.
 w.c.rows()[0].test=false;w.c.rows()[1].name='Renamed';
 w.press('from-board');
 assert.deepEqual([w.list(),w.said()],[['Home ','Renamed below O'],'两套战术都已在列表中']);
 // One of them is new.
 Object.assign(w.c.state.teams[1],tactic(),{tactic_name:'Away 2'});w.press('from-board');
 assert.deepEqual([w.list(),w.said(),w.c.seen.selected.size],[['Home ','Away 2 below O','Renamed below O'],'已加入客队战术',1]);
 Object.assign(w.c.state.teams[0],tactic(),{tactic_name:'Home 2'});w.press('from-board');
 assert.deepEqual([w.list().slice(0,2),w.said()],[['Home 2 T','Home '],'已加入主队战术']);
 // Both teams with one new tactic: it is added once and takes part as both.
 // The stamp that a file of an earlier version may hold does not get into the list, and a listed one changes nothing.
 {
  const stamp={native_source_plan:{value:{},signature:'a'}},plain=tactic(),old=await openWindow({...plain,...stamp},tactic());
  old.press('from-board');
  assert.deepEqual(Array.from(old.c.rows(),row=>'native_source_plan' in row.tactic),[false,false]);
  assert.equal(old.c.tacticSignature({...plain,...stamp}),old.c.tacticSignature(plain));
  for(const name of fs.readdirSync(path.join(__dirname,'../src/tactics_ui')).filter(name=>name.endsWith('.js')))
   assert.ok(!fs.readFileSync(path.join(__dirname,'../src/tactics_ui',name),'utf8').includes('native_source_plan'),name);
 }
 const same=tactic(),twins=await openWindow(same,structuredClone(same));twins.press('from-board');
 assert.deepEqual(twins.list(),['Home TO']);
}
// The window has no way to the Lab page: that page has its own way to the list. Every button left does something.
{
 const w=await openWindow(tactic(),tactic());
 assert.equal(w.button('best'),null);
 const named=w.dialog.querySelectorAll('[data-tactic-do]').map(button=>button.dataset.tacticDo),handled=source.slice(source.indexOf(' const actions={'),source.indexOf(' const rowAt='));
 for(const name of named)assert.ok(handled.includes(`${name}:`)||handled.includes(`'${name}':`),name);
 assert.doesNotMatch(source,/labKind=/);
 const lab=fs.readFileSync(path.join(__dirname,'../src/tactics_ui/best-page.js'),'utf8');
 assert.match(lab,/get\('list-open'\)\.onclick=\(\)=>openTacticList\(\)/);assert.match(lab,/rows=ticked\(\)\?tacticsTaking\('test'\)/);
 // What the Lab page takes: the ticked tactics, each once.
 w.press('from-board');const {row}=w.c.add('Other',tactic());row.test=false;
 assert.deepEqual(Array.from(w.c.taking('test'),row=>row.name),['Home']);
}
// A tactic that the rules refuse is known from the first read, and from the save that follows a change.
{
 const bad=tactic(),server={rows:[{id:'1',name:'Bad',below:false,test:true,opponent:false,weight:1,tactic:bad},{id:'2',name:'Good',below:false,test:true,opponent:false,weight:1,tactic:tactic()}],
  findings:rows=>Object.fromEntries(rows.filter(row=>row.tactic.instructions[1]===9||row.name==='Bad').map(row=>[row.id,['why']]))},c=await page(server);
 assert.deepEqual(['Bad','Good'].map(name=>c.entryFindings(c.row(name)).length),[1,0]);
 const {row}=c.addTactic('New',{...tactic(),instructions:{1:9,2:2}});await c.storeTactics();assert.equal(c.entryFindings(row).length,1);
}
const c=await page();
assert.equal(c.tacticShape(tactic().phases[0]),'4-2-3-1');
assert.equal(c.tacticShape(cells('GK','WBL','DCL','DC','DCR','WBR','MCL','MCR','STL','STC','STR')),'5-2-3');
// A new tactic stands first on its side.
for(const name of 'EDCBA')c.addTactic(name,tactic());
assert.deepEqual([c.names(false),c.names(true),c.taking('test'),c.taking('opponent')],['ABCDE','','ABCDE','']);
// Across the line the box of the new side is ticked and the other one is not; several tactics keep their order.
c.placeTactics([c.row('B'),c.row('D')],true);
assert.deepEqual([c.names(false),c.names(true),c.boxes('B'),c.boxes('D')],['ACE','BD','O','O']);
c.placeTactics([c.row('A'),c.row('E')],true,c.row('D'));assert.deepEqual([c.names(false),c.names(true)],['C','BAED']);
c.placeTactics([c.row('A'),c.row('E')],true,c.row('A'));assert.equal(c.names(true),'BAED');
// A tactic with both boxes keeps both; one with none gets the new side's.
c.row('A').test=true;c.row('E').opponent=false;
c.placeTactics([c.row('A'),c.row('E')],false,c.row('C'));
assert.deepEqual([c.names(false),c.names(true),c.boxes('A'),c.boxes('E')],['AEC','BD','TO','T']);
// Removed tactics come back to their places, with their boxes, also after the list has changed.
{
 const all=[c.names(false),c.names(true),c.boxes('A')];
 c.removeTactics([c.row('A'),c.row('C'),c.row('D')]);assert.deepEqual([c.names(false),c.names(true)],['E','B']);
 c.placeTactics([c.row('E')],true);c.undoRemoval();assert.deepEqual([c.names(false),c.names(true),c.chosen()],['AC','BED','ACD']);
 c.placeTactics([c.row('E')],false,c.row('C'));c.row('E').opponent=false;assert.deepEqual([c.names(false),c.names(true),c.boxes('A')],all);
}
// Order on one side leaves the boxes alone, whatever they say.
c.row('E').test=false;c.placeTactics([c.row('E')],false);assert.deepEqual([c.names(false),c.boxes('E')],['ACE','']);
// The line is a place of its own: the end of one side is not the start of the other.
c.placeTactics([c.row('C')],false,c.row('B'));assert.deepEqual([c.names(false),c.names(true)],['AEC','BD']);
// Dragging over rows selects from the first to the one reached, across the line, forth and back.
c.selectTactic(c.row('E'));c.sweepTactics(c.row('B'));assert.equal(c.chosen(),'ECB');
c.sweepTactics(c.row('A'));assert.equal(c.chosen(),'AE');
c.sweepTactics(c.row('D'),[c.row('A').id]);assert.equal(c.chosen(),'AECBD');
// The same tactic again: once under one name, pointed out under two and played once.
const same=c.row('C').tactic;
assert.equal(c.addTactic('C',structuredClone(same)).added,false);
assert.equal(c.addTactic('Z',{...structuredClone(same),tactic_name:'other'}).added,true);
assert.equal(c.tacticTwin(c.row('Z')).name,'C');assert.equal(c.taking('test'),'ZA');
// The list is there again after the program was closed: order, line, boxes, names and weights.
const server={rows:null},d=await page(server);
for(const name of 'RQP')d.addTactic(name,tactic(),name!=='P');
d.row('P').opponent=true;d.row('Q').opponent=false;d.row('R').weight=3;
// Many changes at once are saved one after the other, the last one last.
server.saves=0;d.storeTactics();d.storeTactics();d.row('Q').name='New';d.storeTactics();await d.storeTactics();
assert.ok(server.saves<=2);d.writeTacticPool();
// The ticked opponents are those of the scenario, wherever they stand.
assert.equal(d.state.away_tactic_pool.entries.map(entry=>entry.name).join(''),'PR');
assert.deepEqual(Object.keys(d.state.away_tactic_pool.entries[0]),['name','weight','tactic']);
const kept=page=>[page.names(false),page.names(true),page.boxes('P'),page.boxes('New'),page.boxes('R'),page.row('R').weight];
const again=await page({rows:server.rows},{},structuredClone(d.state.away_tactic_pool.entries));
assert.deepEqual(kept(again),['P','NewR','TO','','O',3]);
// Even when the browser lost the board and its opponents.
const lost=await page({rows:server.rows});
assert.deepEqual(kept(lost),kept(again));assert.equal(lost.state.away_tactic_pool.entries.length,2);
// An opponent added elsewhere joins below the line; one taken out elsewhere loses the tick.
again.state.away_tactic_pool.entries=[{name:'N',weight:3,tactic:tactic()},again.state.away_tactic_pool.entries[1]];
again.readTacticPool();
assert.deepEqual([again.names(true),again.taking('opponent'),again.boxes('P'),again.row('N').weight],['NewRN','RN','T',3]);
// The first start with a list: the opponents of the stored scenario are in it.
const first=await page({rows:null},{},[{name:'M',weight:1,tactic:tactic()}]);
assert.deepEqual([first.names(true),first.boxes('M')],['M','O']);
// A list still in the browser moves into the file; rows that cannot be used are left out.
const browser={'fm27-tactic-list-v2':JSON.stringify([...server.rows,{id:'1',name:'bad'}])},moved={rows:null};
assert.deepEqual(kept(await page(moved,browser)),kept(lost));
assert.equal(moved.rows.length,3);assert.deepEqual(browser,{});
// When the stored list cannot be read, nothing is written over it.
const broken={rows:server.rows,fails:true},e=await page(broken);
e.addTactic('X',tactic());broken.fails=false;await e.storeTactics();
assert.equal(broken.saves,undefined);assert.equal(e.toasts.length,1);
// Opponents switched off in a scenario come without a tick; save match mode leaves the list alone.
const off=await page();off.state.away_tactic_pool={enabled:false,entries:[{name:'S',weight:1,tactic:tactic()}]};off.readTacticPool();
assert.deepEqual([off.names(true),off.boxes('S')],['S','']);off.writeTacticPool();assert.equal(off.state.away_tactic_pool.enabled,false);
off.saveMode='save';off.state.away_tactic_pool.entries=[{name:'V',weight:1,tactic:tactic()}];off.readTacticPool();assert.equal(off.names(true),'S');
// The bar's button says what the next run plays, and the board says when that is not what it shows.
const button={innerHTML:''},bar=source.slice(source.indexOf('function showTacticsButton'),source.indexOf('// After every change'))+source.slice(source.indexOf('function boardNote'),source.indexOf('function showBoardNote'));
const b=vm.createContext({plays:true,playsList:()=>b.plays&&b.saveMode!=='save',runButtonText:()=>'button',runNoteText:()=>'note',saveMode:'free',view:'tactics',labKind:'best',tacticListDialog:null,tacticsButton:button,ticks:{},tacticsTaking:box=>Array(b_(box))});
function b_(box){return b.ticks[box]||0;}
vm.runInContext(bar,b);
const says=(test,opponent)=>{b.ticks={test,opponent};b.showTacticsButton();return button.innerHTML.replace(/<[^>]*>/g,'');};
assert.deepEqual([says(0,0),says(0,11),says(4,0),says(4,11)],['战术：战术板上的两队','战术：主队，11 个对手','战术：4 套测试，对客队','战术：4 套测试，11 个对手']);
assert.match(b.boardNote(),/勾选的战术和对手，而不是战术板上的战术/);says(0,2);assert.match(b.boardNote(),/代替客队战术/);says(1,0);assert.match(b.boardNote(),/代替主队战术/);says(0,0);assert.equal(b.boardNote(),'');
// With Home v Away chosen the ticks say nothing about the run.
b.plays=false;assert.equal(says(4,11),'button');assert.match(b.boardNote(),/note.*更改/);
// The Lab page has its own ways to the list.
Object.assign(b,{view:'lab',labKind:'role'});says(4,11);assert.equal(button.hidden,true);
b.saveMode='save';b.view='tactics';assert.equal(says(4,11),'button');assert.equal(button.hidden,false);assert.match(b.boardNote(),/note/);
// Dragging from a selected row moves the selection, from another row it selects, and a plain click picks the one row.
{
 const on={},classes=()=>({add(){},remove(){}}),rows=[...'ABCD'].map((id,i)=>({id,below:i>1}));
 const element=(id,i)=>({dataset:{tacticRow:id},classList:classes(),focus(){},closest:selector=>selector==='[data-tactic-row]'?elements[i]:null,
  getBoundingClientRect:()=>({top:i*10+(i>1?10:0),bottom:i*10+10+(i>1?10:0)})});
 const elements=rows.map((row,i)=>element(row.id,i));
 const list={scrollTop:0,getBoundingClientRect:()=>({top:0,bottom:100}),querySelectorAll:selector=>selector.includes('above')?elements.slice(0,2):selector.includes('below')?elements.slice(2):elements};
 const line={classList:classes(),getBoundingClientRect:()=>({top:20,bottom:30})};
 const dialog={classList:classes(),append(){},setPointerCapture(){},querySelectorAll:()=>[],addEventListener:(name,run)=>{on[name]=run;},getBoundingClientRect:()=>({left:0,top:0}),
  querySelector:selector=>selector==='[data-tactic-rows]'?list:selector==='.tactic-line'?line:selector==='.tactic-columns'?{offsetHeight:0}:null};
 const d={tacticRows:rows,tacticListView:{selected:new Set(['A','B']),anchor:'A',focus:'A'},moves:[],cancelAnimationFrame(){},requestAnimationFrame:()=>1,drawTacticList(){},focusTactic(){},
  document:{createElement:()=>({style:{},remove(){}})},tacticsShown:()=>rows,moveChosen:(below,before)=>d.moves.push([d.chosen(),below,before?.id??null])};
 vm.createContext(d);
 vm.runInContext(source.slice(source.indexOf('const chosenTactics'),source.indexOf('const tacticBoxNames'))+source.slice(source.indexOf('function selectTactic'),source.indexOf('function moveChosen'))
  +source.slice(source.indexOf('function tacticListDrag'),source.indexOf('// The list stands above the bar'))+';this.start=tacticListDrag;this.chosen=()=>chosenTactics().map(row=>row.id).join("");',d);
 d.start(dialog);
 const pull=(from,y,keys={})=>{
  const event={button:0,pointerId:1,clientX:5,target:elements[from],timeStamp:from*1000,preventDefault(){},...keys};
  on.pointerdown({...event,clientY:99});if(y!==null)on.pointermove({...event,clientY:y});on.pointerup(event);
 };
 pull(0,42);assert.deepEqual(d.moves,[['AB',true,'D']]);
 pull(0,null);assert.equal(d.chosen(),'A');assert.equal(d.moves.length,1);
 pull(2,45);assert.equal(d.chosen(),'CD');assert.equal(d.moves.length,1,'a row that was not selected starts a selection');
 pull(2,1);assert.deepEqual(d.moves[1],['CD',false,'A']);
}
console.log('Tactic list verified');
})().catch(error=>{console.error(error);process.exit(1);});
