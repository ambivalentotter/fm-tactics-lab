// Stored tactics and plan files that the rules make the app correct: every change is named, and nothing happens unseen.
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const ui=path.join(__dirname,'../src/tactics_ui'),read=file=>fs.readFileSync(path.join(ui,file),'utf8');
const part=(file,start,end)=>{const text=read(file),at=text.indexOf(start);assert.ok(at>=0,start);return text.slice(at,text.indexOf(end,at));};
const plan=(name,bad=true)=>({bad,teams:[{tactic_name:name,phases:[[{duty:'1'}],[]]},{}]});
const change=name=>[`主队的战术“${name}”`,'有球阶段，右中卫：角色“A”改为“B”'];
function page(stored={},answer='yes'){
 const store=new Map(Object.entries(stored).map(([key,value])=>[key,JSON.stringify(value)])),nodes={},calls=[],dialogs=[];
 const node=()=>({hidden:true,scrollIntoView(){}});
 function dialog(){
  const text={},buttons=['no','yes'].map(value=>({value}));
  return {text,querySelector:()=>text,querySelectorAll:()=>buttons,close(){},remove(){},showModal(){dialogs.push(this.innerHTML+text.textContent);buttons.find(b=>b.value===answer).onclick()}};
 }
 const c=vm.createContext({clone:structuredClone,localStorage:{getItem:key=>store.get(key)??null,setItem:(key,value)=>store.set(key,value),removeItem:key=>store.delete(key)},
  activeJob:null,saveTimer:0,side:0,slot:0,player:0,clearTimeout(){},toast(){},render(){},drawSaveMode(){},pollSave(){},initializeBoardRoster:async()=>{},
  $:id=>nodes[id]??=node(),document:{createElement:dialog,body:{append(){}}},save(){calls.push('save')},
  editorRequest:async(url,data)=>{
   calls.push(url);
   if(data.broken)throw Error('格式无效');
   if(url==='/api/validate'&&data.bad)throw Error('战术不符合游戏规则');
   return {scenario:{...data,bad:false},...(url==='/api/repair'?{changes:data.bad?change(data.teams[0].tactic_name):[]}:{}),mix_findings:data.mix||[],own_findings:data.own||[]};
  }});
 vm.runInContext('let state=null,saveMode="free",saveLoaded=null;'+part('app.js','async function api(','function save()')
  +part('app.js','function clearActionError','async function run(')+part('save-mode.js','async function careerOriginal','function updateRunContext')
  +part('run-choice.js','let keptSetups','let setupSaid')+part('run-choice.js','function storeKeptSetup','function dropKeptSetup')+part('tactic-list.js','const tacticSignatures','// ')
  +part('save-mode.js','function saveModeDraft','function rememberCareerContext')+part('save-mode.js','async function setSaveMode','function storedTacticChoice'),c);
 return {store,nodes,calls,dialogs,run:code=>vm.runInContext(code,c)};
}
const text=p=>p.nodes['#correction-notice-text'].textContent;
test('the board and the kept setup A are corrected at start-up, each with its own changes',async()=>{
 const p=page({'fm27-lab-state-v1':plan('Mine'),'fm27-mode-reference-free':plan('Other')});
 await p.run("storedScenario('fm27-lab-state-v1').then(restoreScenario).then(value=>{state=value})");
 await p.run('readKeptSetups()');
 assert.deepEqual(text(p).split('\n'),['已修正当前战术板，使其符合游戏规则',...change('Mine'),'已修正已保存的方案 A，使其符合游戏规则',...change('Other')]);
 assert.equal(p.nodes['#correction-notice'].hidden,false);
 // Nothing that clears an error takes the list away, and it is still there after another start.
 p.run('clearActionError()');assert.equal(p.nodes['#correction-notice'].hidden,false);
 assert.deepEqual(Object.keys(JSON.parse(p.store.get('fm27-corrections')).free),['board','reference']);
 p.nodes['#dismiss-correction-notice'].onclick();
 assert.equal(p.nodes['#correction-notice'].hidden,true);assert.deepEqual(JSON.parse(p.store.get('fm27-corrections')),{free:{},save:{}});
 assert.ok(p.calls.includes('save'));assert.equal(JSON.parse(p.store.get('fm27-mode-reference-free')).bad,false);
});
const starts=['/api/run','/api/save/run','/api/run-episodes','/api/run-attribute-screen','/api/run-tactical-screen','/api/run-best-series','/api/season/run'];
test('every start asks until the corrections are confirmed',async()=>{
 const start=url=>`api('${url}',${JSON.stringify(plan('Mine',false))})`;
 let p=page();for(const url of starts)await p.run(start(url));assert.equal(p.dialogs.length,0);
 p=page({},'no');await p.run(`restoreScenario(${JSON.stringify(plan('Mine'))})`);p.calls.length=0;
 for(const url of [...starts,...starts])await assert.rejects(p.run(start(url)),/请先确认/);
 assert.equal(p.dialogs.length,2*starts.length);assert.match(p.dialogs.at(-1),/角色“A”改为“B”/);
 assert.deepEqual(p.calls,[]);assert.equal(p.nodes['#correction-notice'].hidden,false);
 await p.run(start('/api/tactical-screen/estimate'));assert.equal(p.dialogs.length,2*starts.length); // an estimate starts nothing
 p=page();await p.run(`restoreScenario(${JSON.stringify(plan('Mine'))})`);
 for(const url of starts)await p.run(start(url));
 assert.equal(p.dialogs.length,1);assert.equal(p.nodes['#correction-notice'].hidden,true);
 // What was not confirmed is asked about after another start of the program too.
 p=page({'fm27-corrections':{free:{board:['Mine']},save:{}}},'no');await assert.rejects(p.run(start(starts[0])),/请先确认/);assert.match(p.dialogs[0],/Mine/);
 assert.match(part('app.js','async function boot()','storedScenario('),/showCorrections\(\)/);
});
test('no page starts an experiment from the board without the question',()=>{
 const found=new Set();
 for(const file of fs.readdirSync(ui).filter(name=>name.endsWith('.js')))
  for(const [,url] of read(file).matchAll(/'(\/api\/(?:[\w-]+\/)?run[\w-]*)'/g))found.add(url);
 assert.deepEqual([...found].sort(),[...starts].sort());
 for(const file of fs.readdirSync(ui).filter(name=>name.endsWith('.js')))assert.doesNotMatch(read(file),/editorRequest\('\/api\/(season\/|save\/)?run/,file);
});
test('each mode keeps its own unconfirmed list',async()=>{
 const old=name=>{const value=plan(name);value.teams[0].phases[0][0].duty='0';return value;};
 const p=page({'fm27-mode-draft-save':old('Career'),'fm27-career-original':old('Import').teams[0]});
 await p.run(`restoreScenario(${JSON.stringify(plan('Mine'))}).then(value=>{state=value})`);
 const mine=text(p);assert.match(mine,/Mine/);
 await p.run("setSaveMode('save')");assert.match(text(p),/Career/);assert.doesNotMatch(text(p),/Mine/);
 await p.run("setSaveMode('free')");assert.equal(text(p),mine);assert.equal(p.nodes['#correction-notice'].hidden,false);
 p.nodes['#dismiss-correction-notice'].onclick();assert.equal(p.nodes['#correction-notice'].hidden,true);
 await p.run("setSaveMode('save')");assert.match(text(p),/Career/);assert.equal(p.nodes['#correction-notice'].hidden,false);
});
test('an own tactic that a run would refuse is named when it is opened',async()=>{
 const p=page();await p.run(`openPlan(${JSON.stringify({...plan('Mine',false),own:['有球阶段，中锋：未知']})})`);
 assert.equal(p.nodes['#action-error-title'].textContent,'己方战术不符合游戏规则，无法运行');
 assert.equal(p.nodes['#action-error-detail'].textContent,'有球阶段，中锋：未知');assert.equal(p.nodes['#action-error'].hidden,false);
});
test('a plan file is opened with corrections only after they were seen',async()=>{
 let p=page();assert.equal((await p.run(`openPlan(${JSON.stringify(plan('Good',false))})`)).bad,false);assert.equal(p.dialogs.length,0);
 assert.equal((await p.run(`openPlan(${JSON.stringify(plan('File'))})`)).bad,false);
 for(const line of change('File'))assert.ok(p.dialogs[0].includes(line));
 assert.notEqual(p.nodes['#correction-notice']?.hidden,false);
 p=page({},'no');assert.equal(await p.run(`openPlan(${JSON.stringify(plan('File'))})`),null);
 await assert.rejects(p.run('openPlan({broken:true})'),/格式无效/);assert.equal(p.dialogs.length,1);
 assert.match(part('app.js',"$('#import-file').onchange",'};'),/const opened=await openPlan\(.*if\(!opened\)return;state=opened;/);
});
test('opponents of a plan that break the rules are remembered',async()=>{
 const p=page(),entries=['One','Two'].map(name=>({name,weight:1,tactic:{tactic_name:name,mentality:name.length+name.charCodeAt(0),instructions:{},phases:[]}})),value={...plan('Mine',false),away_tactic_pool:{entries}};
 await p.run(`api('/api/validate',${JSON.stringify({...value,mix:[{entry:1,findings:['有球阶段，中锋：未知']}]})})`);
 assert.equal(p.run(`entryFindings(${JSON.stringify(entries[0])}).length`),0);
 assert.deepEqual([...p.run(`entryFindings(${JSON.stringify({...entries[1],weight:5})})`)],['有球阶段，中锋：未知']);
 // A tactic that fits again loses its mark.
 await p.run(`api('/api/validate',${JSON.stringify(value)})`);assert.equal(p.run(`entryFindings(${JSON.stringify(entries[1])}).length`),0);
});
test('every new text has an English one',async()=>{
 const c=vm.createContext({window:{},navigator:{language:'en'},document:{documentElement:{nodeType:1,childNodes:[],matches:()=>false,hasAttribute:()=>false}},
  fetch:async()=>({ok:true,json:async()=>({language:'en'})}),MutationObserver:class{observe(){}disconnect(){}}});
 for(const file of ['desktop-transport.js','i18n-messages.js','i18n-en.js','i18n.js'])vm.runInContext(read(file),c);
 await c.window.FM27I18n.ready;
 const english=[...Object.values({a:'已修正当前战术板，使其符合游戏规则',b:'启动时修正了已保存的战术',c:'此方案不符合游戏规则，可修正后打开',d:'知道了',e:'确认并运行',f:'修正并打开',
  g:'方案中有对手战术不符合游戏规则，运行前请在战术列表中取消勾选或移除',h:'游戏只在其他位置提供此选项',i:'主队的战术“Plan”',j:'有球阶段，右中卫（Smith）：角色“X”改为“Y”',k:'有球阶段，右中卫（Smith）：职责值改为角色“X”的职责值',
  l:'有球阶段，右中卫（Smith）：个人指令“X”的“Y”恢复为角色预设',m:'球队指令“X”由“Y”改为“Z”',n:'有球阶段，右中卫（Smith）：游戏只在其他位置提供个人指令“X”的“Y”',
  q:'未开始：请先确认对已保存战术的修正',r:'己方战术不符合游戏规则，无法运行',
  o:'有球阶段，右中卫（Smith）：职责值“8388608”不属于角色“X”',p:'对手“Rovers”的战术由游戏制定，照常比赛；本工具的规则不允许以下内容'})].map(line=>c.window.FM27I18n.translate(line));
 for(const line of english){assert.doesNotMatch(line,/[\u3400-\u9fff]|\{\}/,line);}
 assert.equal(english[9],'In-possession phase, right centre-back (Smith): role “X” changed to “Y”');
});
test('the corrections are asked about before every start from the board',()=>{
 const server=fs.readFileSync(path.join(__dirname,'../src/fm27_tactics_server.py'),'utf8');
 const starts=new Set([...server.matchAll(/'(\/api\/(?:[a-z-]+\/)*(?:run[a-z-]*|resume|retest|best-more))'/g)].map(found=>found[1]));
 const saved=['/api/resume','/api/series/resume','/api/jobs/retest','/api/jobs/best-more','/api/game/resume']; // they play the tactics of a saved experiment
 assert.deepEqual([...page().run('boardStarts'),...saved].sort(),[...starts].sort());
});
