// What Run plays: Home v Away or the list, a kept setup A in either mode, one from an earlier version, and the names in the results.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const {Element}=require('./page_stub.cjs');
const ui=path.join(__dirname,'../src/tactics_ui'),read=name=>fs.readFileSync(path.join(ui,name),'utf8');
const part=(text,from,to)=>{const a=text.indexOf(from),b=text.indexOf(to,a);assert.ok(a>=0&&b>a,from);return text.slice(a,b);};
const plain=value=>JSON.parse(JSON.stringify(value));
const team=(name,tactic_name,more={})=>({name,tactic_name,mentality:4,phases:[[],[]],players:[{name:name+' 1'}],lineup:[0],setpieces:{},...more});
const scenario=(home,away)=>({schema:3,rules:'lab',teams:[home,away],away_tactic_pool:{enabled:true,entries:[{name:'Listed'}]}});
function page(stored={},saveMode='free'){
 const store=new Map(Object.entries(stored).map(([key,value])=>[key,typeof value==='string'?value:JSON.stringify(value)]));
 const fields={'#count':{value:'100',checkValidity:()=>true},'#run-venues':{value:''},'.runbar':{addEventListener(){}}};
 const c=vm.createContext({store,saveMode,ticked:{test:[],opponent:[]},toasts:[],asked:[],structuredClone,clone:value=>structuredClone(value),esc:String,confirm:()=>true,
  localStorage:{getItem:key=>store.get(key)??null,setItem:(key,value)=>{if(c.full)throw Error('full');store.set(key,String(value));},removeItem:key=>store.delete(key)},
  window:{FM27I18n:{language:'en'}},FM27I18n:{language:'en',label:x=>x,translate:x=>x},toast:text=>c.toasts.push(text),$:key=>fields[key]??null,$$:()=>[],
  state:scenario(team('Home','4-4-2',{roster_source:{id:'s',club_uid:1}}),team('Away','3-5-2')),saveChosen:new Set([1,2]),runMatchCount:{textContent:''},
  runQualities:()=>c.qualities,qualities:[],labMatchupNames:{even:'Even'},compareCount:String,poolAllocate:(shares,count)=>shares.map(()=>count/shares.length),poolDefaults:()=>({}),
  tacticShape:()=>'4-4-2',tacticMentality:String,select:(options,value,attributes)=>`<select ${attributes}>${options.map(option=>`<option value="${option.id}">${option.label}</option>`).join('')}</select>`,
  updateSaveTotal(){},drawTacticList(){},tacticsChanged(){},labPaneNow:null,tacticListDialog:null,view:'tactics',catalog:{strength:{standard:63}},teamStrength:team=>team.strength,boardTeamsHtml:JSON.stringify,save(){},render(){},
  restoreScenario:async value=>value,storedScenario:async key=>JSON.parse(store.get(key)??'null'),careerOriginal:async()=>JSON.parse(store.get('fm27-career-original')),
  api:async(url,data)=>{c.asked.push([url,data]);return {differences:c.differences??[]};}});
 c.tacticsTaking=box=>c.ticked[box];
 vm.runInContext(read('run-choice.js')+read('tactic-experiment.js')+part(read('app.js'),'const comparedName','function variantLabel')
  +';Object.assign(globalThis,{runTeams,comparesSetups,playsList,runPlan,comparedName,kept:()=>keptSetups,choice:()=>runChoice});',c);
 return c;
}
(async()=>{
const request=c=>({scenario:structuredClone(c.state),count:100,seed_mode:'fixed',first_seed:42});
// Home v Away with ticks in the list: both teams as they are, without the list. The ticks stay, and the list plays again when chosen.
let c=page();const rows=[{name:'One',tactic:{tactic_name:'x',phases:[[],[]]}},{name:'Two',tactic:{tactic_name:'x',phases:[[],[]]}}];
assert.equal(c.playsList(),false);c.ticked={test:rows,opponent:rows};assert.equal(c.playsList(),true);
c.chooseRun({plays:'board'});
let [url,sent]=await c.tacticRun(request(c));
assert.deepEqual([url,plain(sent.scenario.teams),sent.reference,sent.scenario.away_tactic_pool,sent.setups],['/api/run',plain(c.state.teams),undefined,undefined,undefined]);
assert.deepEqual([c.tacticRunSize().total,c.runButtonText(),c.ticked.test.length],[100,'对阵：主队对客队',2]);assert.equal(c.runNoteText(),'');
c.chooseRun({plays:'list'});[url,sent]=await c.tacticRun(request(c));
assert.deepEqual([sent.reference.teams[0].tactic_name,sent.scenario.teams[0].tactic_name,sent.scenario.away_tactic_pool.enabled],['One','Two',true]);

// A/B: everything the home team had when it was saved plays as A against today's opponent, on the same seeds.
c=page();c.keepSetup();
assert.deepEqual([c.comparesSetups(),c.tacticRunSize().total,c.runButtonText()],[true,200,'对阵：A/B，对已保存的 A']);assert.match(c.runNoteText(),/A 为已保存的方案，B 为战术板/);
assert.equal(JSON.parse(c.store.get('fm27-mode-reference-free')).away_tactic_pool,undefined);
Object.assign(c.state.teams[0],{tactic_name:'Changed',players:[{name:'New'}],setpieces:{new:1}});c.state.teams[1].tactic_name='Other away';
[url,sent]=await c.tacticRun(request(c));
assert.deepEqual([url,sent.reference.teams[0].tactic_name,plain(sent.reference.teams[0].players),sent.reference.teams[1].tactic_name],['/api/run','4-4-2',[{name:'Home 1'}],'Other away']);
assert.deepEqual([sent.scenario.teams[0].tactic_name,sent.setups.kind,typeof sent.setups.saved_at,sent.first_seed,sent.scenario.away_tactic_pool],['Changed','saved','number',42,undefined]);
// Both against the ticked opponents, when asked for.
c.ticked={test:[],opponent:rows};c.chooseRun({plays:'board',against:'list'});[,sent]=await c.tacticRun(request(c));
assert.equal(sent.scenario.away_tactic_pool.enabled,true);assert.deepEqual(plain(c.tacticRunSize().against),[50,50]);assert.match(c.runNoteText(),/列表中勾选的对手/);
// The list plays without A; off and removed it is gone.
c.chooseRun({plays:'list'});assert.equal(c.comparesSetups(),false);c.chooseRun({plays:'board'});assert.equal(c.comparesSetups(),true);
c.dropKeptSetup();assert.deepEqual([c.comparesSetups(),c.store.has('fm27-mode-reference-free'),c.kept().free],[false,false,null]);
// No room in the browser: said, and the earlier A stays.
c.full=true;c.keepSetup();assert.equal(c.kept().free,null);assert.match(c.toasts.at(-1),/没有保存/);

// An A kept by an earlier version appears here, without a time, and waits for the tick.
c=page({'fm27-lab-reference-v1':scenario(team('Home','Old A'),team('Away','Old'))});await c.readKeptSetups();
assert.deepEqual([c.kept().free.scenario.teams[0].tactic_name,c.kept().free.saved_at,c.comparesSetups()],['Old A',null,false]);
c.chooseRun({ab:{free:true,save:false}});assert.equal(c.comparesSetups(),true);
// The newer key goes before the older one, and the time comes back with it.
c=page({'fm27-lab-reference-v1':scenario(team('H','Older'),team('A','x')),'fm27-mode-reference-free':scenario(team('H','Newer'),team('A','x')),'fm27-reference-times':{free:5}});await c.readKeptSetups();
assert.deepEqual([c.kept().free.scenario.teams[0].tactic_name,c.kept().free.saved_at],['Newer',5]);
c.dropKeptSetup();await c.readKeptSetups();assert.equal(c.kept().free,null);

// Save match mode: A is the tactic as imported or a setup of the user's own, from the same club.
const original=team('Home','Imported',{roster_source:{id:'s',club_uid:1}});
c=page({'fm27-career-original':original},'save');c.chooseRun({ab:{free:false,save:true}});
sent=await c.addSetupA(request(c));assert.deepEqual([sent.reference.teams[0].tactic_name,sent.setups.kind,sent.setups.saved_at,c.runButtonText()],['Imported','imported',null,'对阵：A/B，对导入时的战术']);
c.state.teams[0].tactic_name='Mine';c.keepSetup();c.state.teams[0].tactic_name='Later';
sent=await c.addSetupA(request(c));assert.deepEqual([sent.reference.teams[0].tactic_name,sent.scenario.teams[0].tactic_name,sent.setups.kind],['Mine','Later','saved']);
c.state.teams[0].roster_source={id:'s',club_uid:2};await assert.rejects(c.addSetupA(request(c)),/其他存档或球队/);
// What an earlier version kept there by itself is the imported tactic, not a setup of the user's.
c=page({'fm27-career-original':original,'fm27-mode-reference-save':scenario(original,team('A','x'))},'save');await c.readKeptSetups();assert.equal(c.kept().save,null);
// Without an imported tactic or a kept one nothing is compared.
c=page({},'save');c.chooseRun({ab:{free:false,save:true}});assert.equal(c.comparesSetups(),false);assert.equal((await c.addSetupA(request(c))).reference,undefined);

// The window: the choice, the two teams, A with its buttons, and the differences as the server gives them.
c=page();const dialog=new Element('dialog');dialog.openedOn='tactics';c.tacticListDialog=dialog;
dialog.innerHTML='<h2></h2><span data-run-choice><button data-run-plays="board"></button><button data-run-plays="list"></button></span><div data-run-board hidden></div>';
c.drawRunBoard();const get=selector=>dialog.querySelector(selector);
assert.deepEqual([dialog.dataset.shows,get('[data-run-board]').hidden,get('[data-setup-on]').disabled,!!get('[data-setup=view]')],['board',false,true,false]);
c.differences=[{key:'positions',count:2,names:[]},{key:'attributes',count:5,names:['P1','P2','P3']},{key:'unknown'}];
get('[data-setup=keep]').click();c.drawRunBoard();await new Promise(resolve=>setTimeout(resolve));
assert.deepEqual([get('[data-setup-on]').checked,!!get('[data-setup=view]'),c.asked.at(-1)[0]],[true,true,'/api/setup-differences']);
assert.match(get('[data-setup-differences]').text,/站位：2 处球员属性：5 名球员 P1, P2, P3 …/);
c.qualities=['even'];c.drawRunBoard();await new Promise(resolve=>setTimeout(resolve));assert.match(get('[data-setup-differences]').text,/球员的改动不计入/);
c.chooseRun({plays:'list'});c.drawRunBoard();assert.deepEqual([dialog.dataset.shows,get('[data-run-board]').hidden],['list',true]);
// Without a quality the teams of the board are named, A and B apart where they differ. One or two tactics meet ticked
// opponents with standard players, three or more those of the board.
c=page();c.state.teams.forEach((item,side)=>{item.strength=side?54:75;});assert.deepEqual(plain(c.runTeams()),{own:[75],other:54,standard:false});
c.keepSetup();c.state.teams[0].strength=70;assert.deepEqual(plain(c.runTeams()).own,[75,70]);
for(const [tests,opponents,other,standard] of [[2,1,63,true],[2,0,54,false],[3,1,54,false]]){
 c.ticked={test:Array(tests).fill(rows[0]),opponent:Array(opponents).fill(rows[1])};c.chooseRun({plays:'list'});assert.deepEqual(plain(c.runTeams()),{own:[70],other,standard});}
c.chooseRun({plays:'board'});dialog.openedOn='tactics';c.tacticListDialog=dialog;
c.drawRunBoard();assert.match(get('[data-run-board]').text,/"own":\[75,70\],"other":54/);c.qualities=['even'];c.drawRunBoard();assert.doesNotMatch(get('[data-run-board]').text,/"own"/);
// The labs use the window for their list only.
dialog.openedOn='lab';c.chooseRun({plays:'board'});c.drawRunBoard();assert.deepEqual([dialog.dataset.shows,get('[data-run-choice]').hidden],['list',true]);

// In the results A and B are setups, or the two tactics they were.
const job={setups:{kind:'saved',saved_at:5,differences:[{key:'setpieces'}]}};
assert.deepEqual([c.comparedName(job,'A'),c.comparedName(job,'B'),c.comparedName({},'A'),c.comparedName({setups:{kind:'imported'}},'A')],['A：已保存的方案','B：本次方案','战术 A','A：导入时的战术']);
assert.match(c.setupReport(job),/B 的改动[^]*定位球[^]*方案 A 保存于/);assert.match(c.setupReport({setups:{differences:[]}}),/完全相同/);
console.log('Run choice verified');
})().catch(error=>{console.error(error);process.exit(1);});
