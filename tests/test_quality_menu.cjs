// The team quality checklist of the run bar: choices, request, summary, total and its English.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const ui=path.join(__dirname,'../src/tactics_ui'),read=name=>fs.readFileSync(path.join(ui,name),'utf8').replaceAll('\r\n','\n');
const source=read('save-mode.js'),pool=read('tactic-pool.js'),runs=read('tactic-experiment.js');
const cut=(text,from,to)=>{const a=text.indexOf(from),b=text.indexOf(to,a);assert.ok(a>=0&&b>a,from);return text.slice(a,b);};
const inputs=['','underdog','even','favourite'].map(value=>({value,checked:!value}));
const nodes={'#run-matchup-list':{querySelectorAll:q=>inputs.filter(input=>!q.includes(':checked')||input.checked),addEventListener(){},matches:()=>false},
 '#run-matchup-text':{},'#run-venues':{value:''},'#count':{value:'100',checkValidity:()=>true}};
const ticked={test:[],opponent:[]};
const c=vm.createContext({state:{},compareCount:value=>value.toLocaleString('en-US'),tacticRunKnown:{},tacticRunKey:()=>'',tacticsTaking:box=>ticked[box],compares:false,drawRunBoard(){},runPlan:()=>({tests:ticked.test,opponents:ticked.opponent,compares:c.compares}),$:id=>nodes[id],window:{addEventListener(){}},saveMode:'free',saveChosen:new Set([1,2]),careerTwoRounds:false,tacticTest:{drop:false},runMatchCount:{set innerHTML(html){this.textContent=html.replace(/<[^>]*>/g,'');}},
 catalog:{lab_matchups:[['underdog',169],['even',138],['favourite',119]].map(([id,opponent_ca])=>({id,tested_ca:138,opponent_ca}))}});
vm.runInContext(cut(pool,'const labMatchupNames','function labConditions')+cut(source,'const qualityList','const familiarityInputs')+cut(source,'function updateSaveTotal',"$('#count').addEventListener")
 +cut(source,'function runConditionsText','function historicalConditions')+cut(pool,'function poolAllocate','// ')+cut(runs,'function tacticRunSize','async function tacticRun('),c);
const plain=value=>JSON.parse(JSON.stringify(value)),text=()=>nodes['#run-matchup-text'].textContent;
const tick=(value,checked=true)=>{const target=inputs.find(input=>input.value===value);target.checked=checked;nodes['#run-matchup-list'].onchange({target});};
c.updateSaveTotal();assert.equal(c.runMatchCount.textContent,'100 场');assert.deepEqual(plain(c.runConditions()),{});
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
tick('');assert.equal(text(),'不变');assert.deepEqual(inputs.map(input=>input.checked),[true,false,false,false]);
tick('',false);assert.equal(inputs[0].checked,true);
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
  ['100 × 2 个场地 × 3 种实力 = 600 场','100 × 2 venues × 3 qualities = 600 matches'],[longest,'100 × 2 tactics × 2 venues × 3 qualities = 1200 matches'],['各球队实力的结果','Results by team quality']])assert.equal(t(zh),en);
 // Under the tactic list: every choice of qualities and venues reads in English, piece by piece as the page translates it.
 const lines=vm.createContext({tacticListDialog:{querySelector:q=>lines[q]??={}},labMatchupNames:null,runQualities:null,$:id=>nodes[id],playsList:()=>true,saveMode:'free',compareCount:String,runMatchCount:{textContent:''}});
 vm.runInContext(cut(pool,'const labMatchupNames','const labMatchupLabel').replace('const ','')+cut(runs,'function drawTacticRun','const early=')+'}',lines);
 for(const ids of [[],['underdog'],['underdog','even'],['underdog','favourite'],['even','favourite'],['underdog','even','favourite']])for(const venues of ['','both']){
  nodes['#run-venues'].value=venues;lines.runQualities=()=>ids;
  lines.drawTacticRun({tests:[{}],opponents:[{}],against:[1],matches:100,total:100});
  const html=lines['[data-tactic-run]'].innerHTML,shown=html.split(/<[^>]*>/).filter(piece=>piece.trim()).map(t).join('');
  assert.doesNotMatch(shown,/[\u3400-\u9fff]/,shown);
  const names=ids.map(id=>({underdog:'Underdog',even:'Evenly matched',favourite:'Favourite'})[id]).join(' + ')||'as on the board';
  assert.ok(shown.toLowerCase().includes(`team quality: ${names} · ${venues?'home and away':'home'}`.toLowerCase()),shown);
 }
 assert.match(t('比赛引擎未能启动：引擎两次都没有在 5 分钟内回应。已完成的比赛已保留，可继续此实验'),/^The match engine could not start: The engine did not answer within 5 minutes, twice\./);
 console.log('Team quality checklist verified');
})().catch(error=>{console.error(error);process.exit(1);});
