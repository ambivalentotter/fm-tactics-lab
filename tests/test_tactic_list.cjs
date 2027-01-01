// The tactic list: order, the line, the two boxes, twins and the opponent mix. The page itself is tried in a browser.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../src/tactics_ui/tactic-list.js'),'utf8');
const logic=source.slice(0,source.indexOf('function tacticListChanged()'))
 +source.slice(source.indexOf('const chosenTactics'),source.indexOf('const tacticBoxNames'))+source.slice(source.indexOf('function selectTactic'),source.indexOf('function moveChosen'));
const cells=(...positions)=>positions.map(position=>({position,role:'R',duty:'1',instructions:{1:0,2:0}}));
const shape=['GK','DL','DCL','DCR','DR','DML','DMR','AML','AMC','AMR','STC'];
let number=0;
const tactic=(mentality=++number)=>({tactic_name:'x',mentality,instructions:{1:1,2:2},native_extra_team_bits:'0',phases:[cells(...shape),cells(...shape)]});
// The file in the data folder, as the server keeps it.
const pause=()=>new Promise(resolve=>setTimeout(resolve,5));
async function page(server={rows:null},browser={},pool=[]){
 const c={structuredClone,crypto:{randomUUID:()=>'id'+ ++number},toasts:[],save(){},FM27I18n:{translate:text=>text},
  localStorage:{getItem:key=>browser[key]??null,removeItem:key=>{delete browser[key];}},state:{away_tactic_pool:{enabled:true,entries:pool}},
  api:async(path,data)=>{
   assert.equal(path,'/api/tactic-list');await pause();
   if(server.fails)throw Error('no');
   if(!data)return {rows:server.rows&&structuredClone(server.rows),damaged:server.damaged};
   assert.ok(!server.busy,'one save at a time');server.busy=true;await pause();server.busy=false;
   server.rows=JSON.parse(JSON.stringify(data.rows));server.saves=(server.saves||0)+1;}};
 c.toast=text=>c.toasts.push(text);
 c.poolData=()=>c.state.away_tactic_pool;
 vm.createContext(c);
 vm.runInContext(logic+`;this.names=below=>tacticRows.filter(row=>row.below===below).map(row=>row.name).join('');
  this.boxes=name=>{const row=tacticRows.find(row=>row.name===name);return (row.test?'T':'')+(row.opponent?'O':'');};
  this.row=name=>tacticRows.find(row=>row.name===name);this.rows=()=>tacticRows;this.chosen=()=>chosenTactics().map(row=>row.name).join('');this.taking=box=>tacticsTaking(box).map(row=>row.name).join('');`,c);
 await c.loadTactics();await c.storeTactics();
 return c;
}
(async()=>{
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
// The ticked opponents are the opponent mix, wherever they stand.
assert.equal(d.state.away_tactic_pool.entries.map(entry=>entry.name).join(''),'PR');
assert.deepEqual(Object.keys(d.state.away_tactic_pool.entries[0]),['name','weight','tactic']);
const kept=page=>[page.names(false),page.names(true),page.boxes('P'),page.boxes('New'),page.boxes('R'),page.row('R').weight];
const again=await page({rows:server.rows},{},structuredClone(d.state.away_tactic_pool.entries));
assert.deepEqual(kept(again),['P','NewR','TO','','O',3]);
// Even when the browser lost the board and its opponent mix.
const lost=await page({rows:server.rows});
assert.deepEqual(kept(lost),kept(again));assert.equal(lost.state.away_tactic_pool.entries.length,2);
// An opponent added elsewhere joins below the line; one taken out of the mix elsewhere loses the tick.
again.state.away_tactic_pool.entries=[{name:'N',weight:3,tactic:tactic()},again.state.away_tactic_pool.entries[1]];
again.readTacticPool();
assert.deepEqual([again.names(true),again.taking('opponent'),again.boxes('P'),again.row('N').weight],['NewRN','RN','T',3]);
// The first start with a list: the opponents of the mix on the board are in it.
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
console.log('Tactic list verified');
})().catch(error=>{console.error(error);process.exit(1);});
