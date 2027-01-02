// The team quality checklist of the run bar: choices, request, summary, total and its English.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const ui=path.join(__dirname,'../src/tactics_ui'),read=name=>fs.readFileSync(path.join(ui,name),'utf8').replaceAll('\r\n','\n');
const source=read('save-mode.js'),pool=read('tactic-pool.js'),runs=read('tactic-experiment.js');
const cut=(text,from,to)=>{const a=text.indexOf(from),b=text.indexOf(to,a);assert.ok(a>=0&&b>a,from);return text.slice(a,b);};
// The list as the page opens with it: one entry, the others come with the catalogue.
const inputs=[],stored=new Map();
const nodes={'#run-matchup-list':{children:inputs,querySelectorAll:q=>inputs.filter(input=>!q.includes(':checked')||input.checked),querySelector:()=>inputs[0],addEventListener(){},matches:()=>false,
  insertAdjacentHTML:(_,html)=>{for(const [,value,state] of html.matchAll(/value="(\w+)" autocomplete="off" (\w*)/g))inputs.push({value,checked:state==='checked'});}},
 '#run-matchup-text':{},'#run-venues':{value:''},'#count':{value:'100',checkValidity:()=>true}};
const ticked={test:[],opponent:[]};
const c=vm.createContext({state:{},compareCount:value=>value.toLocaleString('en-US'),tacticRunKnown:{},tacticRunKey:()=>'',tacticsTaking:box=>ticked[box],compares:false,drawRunBoard(){},runPlan:()=>({tests:ticked.test,opponents:ticked.opponent,compares:c.compares}),$:id=>nodes[id],window:{addEventListener(){}},saveMode:'free',localStorage:{getItem:key=>stored.get(key)??null,setItem:(key,value)=>stored.set(key,value)},saveChosen:new Set([1,2]),careerTwoRounds:false,tacticTest:{drop:false},runMatchCount:{set innerHTML(html){this.textContent=html.replace(/<[^>]*>/g,'');}},
 catalog:{lab_matchups:[['underdog',169],['even',138],['favourite',119]].map(([id,opponent_ca])=>({id,tested_ca:138,opponent_ca}))}});
vm.runInContext(cut(pool,'const labMatchupNames','function labConditions')+cut(source,'const qualityKey','const familiarityInputs')+cut(source,'function updateSaveTotal',"$('#count').addEventListener")
 +cut(source,'function runConditionsText','function historicalConditions')+cut(pool,'function poolAllocate','// ')+cut(runs,'function tacticRunSize','async function tacticRun('),c);
const plain=value=>JSON.parse(JSON.stringify(value)),text=()=>nodes['#run-matchup-text'].textContent;
const tick=(value,checked=true)=>{const target=inputs.find(input=>input.value===value);target.checked=checked;nodes['#run-matchup-list'].onchange({target});};
// Evenly matched unless the user chose otherwise. The choice, also the teams of the board, is there after a restart.
const restart=()=>{inputs.splice(0,inputs.length,{value:'',checked:false});c.listQualities();return [text(),plain(c.runConditions())];};
assert.deepEqual(restart(),['势均力敌：CA 138 对 138',{matchups:['even']}]);assert.equal(stored.size,0);
tick('');assert.deepEqual(restart(),['两队与战术板相同',{}]);assert.equal(inputs[0].checked,true);
tick('underdog');assert.deepEqual(restart(),['劣势：CA 138 对 169',{matchups:['underdog']}]);
for(const old of ['{','["gone"]','3']){stored.set('fm27-run-quality',old);assert.deepEqual(restart()[1],{matchups:['even']},old);}
// Venue and tactical familiarity too: familiarity comes back when the engine is known to take it.
const opened=()=>{
 const field=extra=>({value:'',handlers:[],addEventListener(type,run){if(type==='change')this.handlers.push(run);},change(){this.onchange?.({target:this});this.handlers.forEach(run=>run());},...extra});
 const execution=[0,1,2,3].map(()=>field({value:'70'})),page={'#run-venues':field(),'#run-familiarity':field({querySelector:()=>({})}),
  '#execution-enabled':field({checked:false,disabled:true}),'#execution-0-understanding':execution[0],'#execution-1-understanding':execution[2],'#execution-inputs':{},'#execution-automatic':{},'#execution-availability':{}};
 const e=vm.createContext({labPaneNow:null,$:id=>page[id],$$:()=>execution,localStorage:c.localStorage,showConditionNote(){},updateSaveTotal(){},updateMatchSettingsSummary(){}});
 vm.runInContext(cut(source,'const familiarityInputs',"$('#match-settings-open').onclick")+cut(source,'function updateExecutionAvailability','// The team as it was imported'),e);
 return {page,says:()=>plain([e.familiarityText(),e.leftToEngine()]),engine:available=>e.updateExecutionAvailability(available),now:()=>[page['#run-venues'].value,page['#execution-enabled'].checked,page['#run-familiarity'].value,execution.map(input=>input.value).join()]};
};
const choose=(id,value)=>{bar.page[id].value=value;bar.page[id].change();},again=()=>{bar=opened();bar.engine(true);return bar.now();};
// Home and away and 70 at first; before the engine is known, and where it takes no values, nothing is sent or said about it.
let bar=opened();assert.deepEqual(bar.says(),['战术熟悉度由引擎计算',{}]);bar.engine(true);
assert.deepEqual(bar.now(),['both',true,'70','70,70,70,70']);assert.deepEqual(bar.says(),['战术熟悉度 70 对 70',{}]);
choose('#run-venues','');assert.deepEqual(again(),['',true,'70','70,70,70,70']);
choose('#run-familiarity','100');assert.deepEqual(again(),['',true,'100','100,70,100,70']);bar.engine(false);bar.engine(true);assert.equal(bar.now()[2],'100');
choose('#run-familiarity','engine');assert.deepEqual(again().slice(0,3),['',false,'engine']);assert.deepEqual(bar.says(),['战术熟悉度由引擎计算',{engine_execution:true}]);
// A venue changed before the engine is known leaves the familiarity alone.
bar=opened();choose('#run-venues','both');assert.deepEqual(again().slice(0,3),['both',false,'engine']);
// What version 19 kept without a choice gives way to these defaults; a figure was chosen there and stays.
for(const [familiarity,shown] of [[null,'70'],[['100','100','70','70'],'custom'],[['100','70','100','70'],'100']]){
 stored.set('fm27-run-conditions',JSON.stringify({venues:'',familiarity}));assert.deepEqual(again().slice(0,3),['both',true,shown]);}
tick('');c.updateSaveTotal();assert.equal(c.runMatchCount.textContent,'100 场');assert.deepEqual(plain(c.runConditions()),{});
tick('favourite');assert.equal(text(),'优势：CA 138 对 119');assert.equal(inputs[0].checked,false);assert.equal(c.runMatchCount.textContent,'100 场');
tick('underdog');assert.equal(text(),'劣势 + 优势');assert.deepEqual(plain(c.runConditions()),{matchups:['underdog','favourite']});
tick('even');assert.equal(text(),'三种全选');assert.deepEqual([c.runMatchCount.textContent,c.runMatchCount.title],['300 场','100 × 3 种实力 = 300 场']);
ticked.test=[{},{}];c.updateSaveTotal();assert.equal(c.runMatchCount.title,'100 × 2 套战术 × 3 种实力 = 600 场');
nodes['#run-venues'].value='both';c.updateSaveTotal();const longest=c.runMatchCount.title;assert.equal(longest,'100 × 2 套战术 × 2 个场地 × 3 种实力 = 1200 场');
assert.deepEqual(plain(c.runConditions()),{matchups:['underdog','even','favourite'],home_away:true});
c.compares=true;c.updateSaveTotal();assert.equal(c.runMatchCount.textContent,'每套 600 场 · 共 1,200 场');c.saveMode='save';c.updateSaveTotal();assert.equal(c.runMatchCount.textContent,'400 场');c.saveMode='free';
// Clearly worse tactics can drop out of a comparison of three: the total is the most it can take.
ticked.test=[{},{},{}];c.updateSaveTotal();const all=c.runMatchCount.textContent;assert.match(all,/^每套 600 场 · 共 [\d,]+ 场$/);
c.tacticTest.drop=true;c.updateSaveTotal();assert.equal(c.runMatchCount.textContent,all.replace('共','最多'));c.tacticTest.drop=false;ticked.test=[{},{}];
tick('');assert.equal(text(),'两队与战术板相同');assert.deepEqual(inputs.map(input=>input.checked),[true,false,false,false]);
tick('',false);assert.equal(inputs[0].checked,true);
// What the page says of the board's teams: who plays, and that they are not equally strong. The tested team comes first.
vm.runInContext('this.boardTeamsHtml=boardTeamsHtml;',c);
c.catalog.strength={field:[1,2],keeper:[3]};
const eleven=(field,keeper)=>({lineup:[2,0,1],players:[[0,field,field+1,99],[0,field,field+1,99],[0,1,1,keeper]].map(attributes=>({attributes}))});
assert.deepEqual([c.teamStrength(eleven(70,80)),c.teamStrength(eleven(50,50))],[72,50]);
const says=teams=>plain(c.boardTeamsText(teams));
assert.deepEqual(says({own:[75],other:66,standard:false}),{uneven:true,teams:'两队与战术板相同',strength:'两队实力不同：首发平均属性 75 对 66',short:'实力不同 75 对 66'});
assert.deepEqual(says({own:[66],other:66}),{uneven:false,teams:'两队与战术板相同',strength:'首发平均属性 66 对 66',short:''});
assert.deepEqual(says({own:[66,70],other:66,standard:true}),{uneven:true,teams:'被测球队与战术板相同，对手为标准球员',strength:'两队实力不同：首发平均属性 A 66 / B 70 对 66',short:'实力不同 A 66 / B 70 对 66'});
const rows=c.catalog.lab_matchups;
assert.deepEqual(plain(c.runConditionsText({run_conditions:{matchup:null,matchups:rows.slice(0,2),home_away:false}})),['球队实力 劣势 + 势均力敌']);
assert.deepEqual(plain(c.runConditionsText({run_conditions:{matchup:rows[0],home_away:true}})),['球队实力 劣势：CA 138 对 169','主客场各测']);
(async()=>{
 const doc={readyState:'complete',documentElement:{},addEventListener(){}};
 const w={},e=vm.createContext({window:w,document:doc,navigator:{language:'en'},Node:{},MutationObserver:class{observe(){}disconnect(){}},editorRequest:async()=>({language:'en'}),NodeFilter:{}});
 doc.documentElement={nodeType:1,matches:()=>true};
 for(const name of ['i18n-messages.js','i18n-en.js','i18n.js'])vm.runInContext(read(name),e);
 await w.FM27I18n.ready;
 const t=x=>w.FM27I18n.translate(x);
 for(const [zh,en] of [['三种全选','All three'],['劣势 + 势均力敌','Underdog + Even'],['劣势 + 优势','Underdog + Favourite'],['势均力敌 + 优势','Even + Favourite'],
  ['球队实力 三种全选','Team quality: All three'],['球队实力 劣势 + 势均力敌','Team quality: Underdog + Even'],['球队实力 势均力敌 + 优势','Team quality: Even + Favourite'],
  ['100 × 3 种实力 = 300 场','100 × 3 qualities = 300 matches'],['100 × 2 套战术 × 3 种实力 = 600 场','100 × 2 tactics × 3 qualities = 600 matches'],
  ['100 × 2 个场地 × 3 种实力 = 600 场','100 × 2 venues × 3 qualities = 600 matches'],[longest,'100 × 2 tactics × 2 venues × 3 qualities = 1200 matches'],['各球队实力的结果','Results by team quality'],
  ['两队实力不同：首发平均属性 75 对 66','Teams not equally strong: average attribute of the starting XI 75 v 66'],['实力不同 75 对 66','Unequal teams 75 v 66'],['两队与战术板相同','Teams as on the board']])assert.equal(t(zh),en);
 // Under the tactic list: every choice of qualities and venues reads in English, piece by piece as the page translates it.
 const lines=vm.createContext({tacticListDialog:{querySelector:q=>lines[q]??={}},labMatchupNames:null,runQualities:null,$:id=>nodes[id],playsList:()=>true,saveMode:'free',compareCount:String,runMatchCount:{textContent:''},boardTeamsHtml:c.boardTeamsHtml,familiarityText:()=>'战术熟悉度 70 对 70',runTeams:()=>({own:[75],other:66})});
 vm.runInContext(cut(pool,'const labMatchupNames','const labMatchupLabel').replace('const ','')+cut(runs,'function drawTacticRun','const early=')+'}',lines);
 for(const ids of [[],['underdog'],['underdog','even'],['underdog','favourite'],['even','favourite'],['underdog','even','favourite']])for(const venues of ['','both']){
  nodes['#run-venues'].value=venues;lines.runQualities=()=>ids;
  lines.drawTacticRun({tests:[{}],opponents:[{}],against:[1],matches:100,total:100});
  const html=lines['[data-tactic-run]'].innerHTML,shown=html.split(/<[^>]*>/).filter(piece=>piece.trim()).map(t).join('');
  assert.doesNotMatch(shown,/[\u3400-\u9fff]/,shown);
  const names=ids.map(id=>({underdog:'Underdog',even:'Evenly matched',favourite:'Favourite'})[id]).join(' + ')||'as on the board';
  assert.ok(shown.toLowerCase().includes(`team quality: ${names} · ${venues?'home and away':'home'}`.toLowerCase()),shown);
  assert.ok(shown.includes('Tactic familiarity: 70 v 70'),shown);
  assert.equal(shown.includes('Teams not equally strong: average attribute of the starting XI 75 v 66'),!ids.length,shown);
 }
 assert.match(t('比赛引擎未能启动：引擎两次都没有在 5 分钟内回应。已完成的比赛已保留，可继续此实验'),/^The match engine could not start: The engine did not answer within 5 minutes, twice\./);
 console.log('Team quality checklist verified');
})().catch(error=>{console.error(error);process.exit(1);});
