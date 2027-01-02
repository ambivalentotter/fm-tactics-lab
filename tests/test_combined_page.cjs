// The record of a tactic: choosing, rows, total, circumstances, filters, sorting, export and English, on made-up figures.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const ui=path.join(__dirname,'../src/tactics_ui'),read=name=>fs.readFileSync(path.join(ui,name),'utf8');
const results=read('experiment-results.js'),labs=read('tactical-analysis.js');
const jobs=['a','b'].map(id=>({id,name:`Test ${id}`,created:0,completed:10,status:'complete'}));
const asked=[],elements={},kept={};
let answer={};
const c=vm.createContext({history:jobs,view:'results',resultFilters:{key:'old'},esc:String,fmt:x=>Number(x).toFixed(2),pct:x=>(x*100).toFixed(1)+'%',
 FM27I18n:{language:'en',translate:x=>x,label:x=>x},labMatchupNames:{underdog:'劣势',even:'势均力敌',favourite:'优势'},
 localStorage:{getItem:name=>kept[name]??null,setItem:(name,value)=>{kept[name]=value;}},sessionStorage:{getItem:()=>null,setItem(){}},
 historyList:{shown:false},historyView:()=>'<div>history</div>',historyLeave(){},historyReturn(){},
 resultsView:()=>'<div>one</div>',bind:()=>{},render:()=>{},document:{},setTimeout:()=>{},api:async(url,data)=>{asked.push([url,JSON.parse(JSON.stringify(data))]);return answer;},
 $:name=>elements[name]??null,$$:()=>[]});
vm.runInContext(labs.slice(labs.indexOf('function sortHeader'),labs.indexOf('const automaticHelp'))
 +results.slice(results.indexOf('const abNumber'),results.indexOf('function abVerdict'))+read('combined-results.js')
 +';Object.assign(globalThis,{state:combined,load:combinedLoad,csv:combinedCsv,rowsOf:combinedRows,key:combinedKey,foldAll:combinedFoldAll})',c);
const {state}=c;
const figures=(n,won,drawn,net,more={})=>({n,won,drawn,lost:n-won-drawn,points:(3*won+drawn)/n,points_range:[1,2],xp:(3*won+drawn)/n-.1,xp_range:[1,2],xg:1+net,xga:1,net,net_range:[net-.2,net+.2],...more});
const named=(id,name,more={})=>({id,name,also:[],variant:0,differs:[],whole:true,...more});
const clean=html=>assert.doesNotMatch(html,/NaN|undefined|null|\[object/);

// The tab: nothing is asked for before it is opened.
assert.match(c.resultsView(),/data-results-tab="combined"[^>]*>战术战绩<\/button><\/div><\/div><div>one<\/div>/);
assert.equal(asked.length,0);
state.shown=true;
let html=c.resultsView();
assert.match(html,/正在读取…/);assert.doesNotMatch(html,/combined-result/);clean(html);
state.progress={done:1,total:3,name:'Test b'};
assert.match(c.resultsView(),/正在读取实验：2 \/ 3/);state.progress=null;

// The list: equal names are numbered and say what differs and where they were played.
state.tactics=[{...named('x','Press',{also:['Press v2']}),matches:40,experiments:2},
 {...named('y','Block',{variant:1}),matches:30,experiments:1,jobs:['a']},
 {...named('z','Block',{variant:2,differs:['team'],whole:false}),matches:3,experiments:3,jobs:['a','b','gone']}];
state.left={version:4};
// Only tactics with at least 200 matches are listed until the limit is lowered; the others are counted.
assert.match(c.resultsView(),/id="combined-above"[^>]*value="200"/);assert.match(c.resultsView(),/没有至少 200 场的战术[^]*另有 3 套战术场数较少/);
state.tactics[0].matches=200;assert.equal(c.resultsView().match(/data-combined-tactic=/g).length,1);state.tactics[0].matches=199;
assert.doesNotMatch(c.resultsView(),/data-combined-tactic=/);state.tactics[0].matches=40;
state.above=40;assert.equal(c.resultsView().match(/data-combined-tactic=/g).length,1);state.above=0;
state.folds={'own Block':true};html=c.resultsView();state.folds={};
assert.match(html,/Press<\/b>[\s\S]*另用名称：<span translate="no">Press v2[\s\S]*<span>40<\/span>/);
assert.match(html,/Block #2<\/b>[\s\S]*与同名第一套不同：球队指令[\s\S]*Test a, Test b \+1[\s\S]*只作为修改版出现过/);
assert.match(html,/未计入[\s\S]*此版本无法还原[^]*4 场/);clean(html);
for(const [search,want] of [['press',1],['v2 pre',1],['block',2],['nothing',0]]){
 state.search=search;assert.equal((c.resultsView().match(/data-combined-tactic=/g)||[]).length,want,search);
}
assert.match(c.resultsView(),/没有符合的战术/);state.search='';
const long=state.tactics;
state.tactics=Array.from({length:230},(_,index)=>({...named(`t${index}`,`T${index}`),matches:1,experiments:1}));
html=c.resultsView();assert.equal(html.match(/data-combined-tactic=/g).length,200);assert.match(html,/显示更多战术/);
// A search goes by formation too. Estimated points, their range and the last day are beside the name.
state.tactics=[{...named('a','Alpha'),matches:900,xp:1.2,xp_range:[1.1,1.3],last:1,shape:['4-2-3-1','3-2-5'],tested:900},
 {...named('b','Beta'),matches:50,xp:null,xp_range:null,last:3,shape:['4-4-2','4-2-4'],tested:50},
 ...[1,2,3,4,5,6].map(n=>({...named('c'+n,'Gamma'),matches:100*n,xp:1+n/10,xp_range:[1,2],last:2,shape:null,tested:5})),
 {...named('d','Found by a search'),matches:10,xp:null,xp_range:null,last:9,shape:null,tested:10,origin:'a'},
 {...named('o','Opponent'),matches:9999,xp:1.9,xp_range:[1.8,2],last:9,shape:['4-4-2','4-2-4'],tested:0}];
html=c.resultsView();clean(html);
assert.match(html,/Alpha<\/b>[^]*?4-2-3-1 \/ 3-2-5[^]*?<b>1\.20<\/b>[^]*?1\.10 ～ 1\.30/);
const field={value:'',setAttribute(){},removeAttribute(){},focus(){}};
Object.assign(elements,{'#combined-tactic-list':{},'#combined-search':field,'#combined-fold-all':{}});c.document.getElementById=()=>null;
const listed=()=>c.rowsOf().lines.map(line=>line.item?(line.under?'+':'')+line.item.id+(line.group?line.group.open?'-':`(${line.group.items.length})`:''):'rivals').join();
// Versions of one origin are one line, that of the first of them, with their number; opponents come last.
assert.equal(listed(),'a(2),c6(6),b,rivals,o');
assert.match(html,/aria-expanded="false" id="pick-a"[^]*?▸[^]*?Alpha<\/b> <small class="pick-versions"><span>2 个版本<\/span><\/small>[^]*?<span>900<\/span>/);
state.order='last';assert.equal(listed(),'d(2),b,c6(6),rivals,o');
// The line names whose figures it shows, and the tactic the versions come from.
assert.match(c.resultsView(),/Found by a search<\/b> <small class="pick-versions"><span>2 个版本，原版：<\/span> <span translate="no">Alpha<\/span>[^]*?<span>10<\/span>/);
state.order='xp';assert.equal(listed(),'c6(6),a(2),b,rivals,o');
state.order='name';assert.match(listed(),/^a\(2\),b,c/);state.order='matches';
// The group of the chosen tactic is open.
state.tactic='c1';assert.equal(listed(),'a(2),c6-,+c5,+c4,+c3,+c2,+c1,b,rivals,o');state.tactic='';
// What a search hits is unfolded; folding meanwhile is forgotten with the search.
state.search='gamma';assert.equal(listed(),'c6-,+c5,+c4,+c3,+c2,+c1');
state.search='found';assert.equal(listed(),'d');
// As favourite or underdog: points won and the xG difference of those matches, and only tactics that played such.
state.search='';
{const before=state.tactics,level=(counted,points,net)=>({counted,points,net,xp:null});
 assert.doesNotMatch(c.resultsView(),/id="combined-level"/);
 state.tactics=[{...named('a','Alpha'),matches:1500,xp:1.2,xp_range:[1.1,1.3],xp_matches:900,last:1,shape:null,tested:1,levels:{even:level(900,1.3,.1),favourite:level(600,2.04,.91)}},
  {...named('b','Beta'),matches:700,xp:null,xp_range:null,xp_matches:0,last:1,shape:null,tested:1,levels:{favourite:level(650,2.3,1.25),underdog:level(50,.5,-.8)}}];
 assert.match(c.resultsView(),/id="combined-level"[^]*优势[^]*劣势/);
 assert.match(c.resultsView(),/<span>1,500<\/span>\s*<span title="势均力敌的比赛：900 场"><b>1\.20<[^]*?<span>700<\/span>\s*<span><b>—</);
 state.level='favourite';html=c.resultsView();assert.equal(listed(),'b,a');
 assert.match(html,/场均实得积分<[^]*场均净 xG[^]*<span>600<\/span>\s*<span><b>2\.04<\/b><\/span><span class="muted">\+0\.91/);assert.doesNotMatch(html.split('combined-result')[0],/场均估计积分|1\.20/);clean(html);
 state.level='underdog';assert.equal(listed(),'b');state.above=51;assert.equal(listed(),'');
 state.above=0;state.level='';state.tactics=before;}
// An optimizer's names belong to the original, also shortened ones and those made from another optimizer's tactic.
{const before=state.tactics,found=(id,name,matches)=>({...named(id,name),matches,xp:1,xp_range:[1,1],last:1,shape:null,tested:1});
 state.search='';
 state.tactics=[found('t','Turtle Harmonia v2',500),found('u','Optimizer-Turtle Harmonia v2-01',400),found('v','Optimizer-Turtle Harm…-12',300),
  found('w','Optimizer-Optimizer-Turtle Harmonia v2-01-03',200),found('y','Optimizer-Gone-01',90),found('z','Optimizer-Gone-02',80),{...found('q','Other',70),origin:'u'},{...found('r','Loop',60),origin:'s'},{...found('s','Loop',50),origin:'r'}];
 state.folds={};c.foldAll();assert.equal(listed(),'t-,+u,+v,+w,+q,y-,+z,r-,+s');c.foldAll();assert.equal(listed(),'t(5),y(2),r(2)');
 state.tactics=before;state.folds={};}
state.search='4-4-2';assert.equal(listed(),'b,rivals,o');
// The keyboard: down and up through the lines, Enter takes one, the first hit if none is marked.
const press=key=>c.key({key,target:field,preventDefault(){}});
press('ArrowDown');assert.equal(state.active,'b');press('ArrowDown');press('ArrowDown');assert.equal(state.active,'o');press('ArrowUp');assert.equal(state.active,'b');
// Left and right fold and unfold; from a version, left goes back to the line of its group. While a text is typed they move in it.
state.search='';state.active='c6';press('ArrowRight');assert.equal(listed(),'a(2),c6-,+c5,+c4,+c3,+c2,+c1,b,rivals,o');
assert.deepEqual(JSON.parse(kept['fm27-tactic-record']).folds,{'own Gamma':true});
state.active='c3';press('ArrowLeft');assert.equal(state.active,'c6');assert.equal(listed(),'a(2),c6(6),b,rivals,o');
state.search='gamma';state.active='c6';state.walked=false;press('ArrowLeft');assert.match(listed(),/^c6-/);
state.walked=true;press('ArrowLeft');assert.equal(listed(),'c6(6)');state.search='';state.searchFolds={};state.folds={};state.active='b';
press('Enter');assert.equal(state.tactic,'b');assert.equal(asked.at(-1)[1].tactic,'b');assert.equal(state.search,'');
assert.equal(JSON.parse(kept['fm27-tactic-record']).tactic,'b');
// With a tactic chosen the list is closed, until another one is asked for.
assert.doesNotMatch(c.resultsView(),/combined-tactic-list/);state.choosing=true;assert.match(c.resultsView(),/combined-tactic-list[^]*aria-selected="true"/);
state.search='x';press('Escape');assert.ok(state.choosing);assert.equal(state.search,'');press('Escape');assert.ok(!state.choosing);
for(const name of Object.keys(elements))delete elements[name];
state.tactic='';state.active='';asked.length=0;state.tactics=long;

// The record.
const quality={field:'quality',values:[{value:'underdog',n:10},{value:'favourite',n:30}]};
const setup={field:'setup',values:[{value:'1',n:30},{value:'21',n:10}],setups:{1:{differs:[],experiments:[['a','A'],['b','']]},2:{differs:['setpieces','rival_players'],experiments:[['a','B']]},21:{differs:[],experiments:[['b','']]}}};
const record={...named('x','Press'),experiments:[{id:'a',n:30},{id:'b',n:10}],chosen:['a','b'],
 circumstances:[quality,{field:'familiarity',values:[{value:'',n:10},{value:'70:50',n:30}]},{field:'importance',values:[{value:'',n:1},{value:'13',n:39}]},setup],
 where:{},rows:[{...named('y','Block',{variant:1}),itself:false,...figures(30,15,5,.5)},{...named('x','Press'),itself:true,...figures(9,3,3,0)},
  {...named('q',''),itself:false,...figures(1,0,0,-1.5,{xp:null,xp_range:null,net_range:null})}],
 total:{...figures(40,18,8,.3),mix:[quality]},hidden:{tactics:0,matches:0},changed:0,duplicates:0,conflicts:0};
state.tactic='x';state.record=record;
html=c.resultsView();clean(html);
// The total is the last row, whatever the order, and says what it covers and what it is made of.
const body=html.slice(html.indexOf('<tbody>'));
assert.ok(body.indexOf('combined-total')>body.indexOf('未命名战术'));
assert.match(body,/合计：表中 3 套战术[\s\S]*球队实力： <span>劣势<\/span> 25\.0% · <span>优势<\/span> 75\.0%/);
assert.match(body,/Block #1[\s\S]*?<td class="ab-first">30<\/td><td>15<\/td><td>5<\/td><td>10<\/td>\s*<td class="ab-first"><b>1\.57<\/b><\/td><td>1\.00 ～ 2\.00<\/td>\s*<td class="ab-first ab-delta up">\+0\.50<\/td><td>\+0\.30 ～ \+0\.70/);
assert.match(body,/Press<\/span> <span class="tag">同一战术/);assert.match(body,/未命名战术[\s\S]*?<td>—<\/td>/);
assert.match(html,/<option value="70:50">本方 70，对手 50<\/option>/);assert.match(html,/<option value="13">13<\/option>/);assert.match(html,/<option value="1">组合 1<\/option>/);
assert.doesNotMatch(html,/修改版的比赛|已隐藏|只计一次|对比对象|type="radio" name="pick/);
const order=()=>[...c.resultsView().matchAll(/<\/i><span translate="no">([^<]+)/g)].map(row=>row[1]).join();
assert.equal(order(),'Block #1,Press,未命名战术');
for(const [key,direction,want] of [['net',1,'未命名战术,Press,Block #1'],['xp_range',-1,'Block #1,Press,未命名战术'],['name',1,'Block #1,Press,未命名战术'],['won',1,'未命名战术,Press,Block #1']]){
 state.sort={key,direction};assert.equal(order(),want,key);
 assert.equal(c.resultsView().split('combined-total')[1].match(/data-combined-open/g).length,1,key);
}
state.sort={key:'n',direction:-1};
// An open row shows the same figures by circumstances.
state.open.add('y');
record.rows[0].lines={quality:[{value:'underdog',...figures(10,2,2,-.4)},{value:'',...figures(20,13,3,.9)}],
 setup:[{value:'1',...figures(30,15,5,.5)},{value:'2',...figures(3,1,0,1)},{value:'21',...figures(1,1,0,1)}],experiment:[{value:'a',...figures(30,15,5,.5)}]};
html=c.resultsView();clean(html);
assert.match(html,/>劣势<\/th><td class="ab-first">10<\/td><td>2<\/td><td>2<\/td><td>6<\/td>[\s\S]*ab-delta down">-0\.40/);
assert.match(html,/按编辑内容/);assert.match(html,/组合 1<small class="tactic-note" translate="no">Test a · A, Test b</);assert.match(html,/组合 2<small class="tactic-note">与组合 1 不同：定位球与队长, 对手的球员或首发<\/small><small[^>]*>Test a · B</);assert.match(html,/其他组合/);
// What is left out is said, with the total's rule.
record.experiments[0].changed=20;state.jobsShown=true;assert.match(c.resultsView(),/30 场<\/small><small>10 场计入/);
state.minimum=5;state.changed=true;
Object.assign(record,{hidden:{tactics:2,matches:7},changed:95,duplicates:3,conflicts:2,where:{quality:'underdog'}});
html=c.resultsView();
assert.match(html,/已隐藏 2 套少于 5 场的对手战术（7 场），合计不含它们。/);assert.match(html,/版本的 95 场比赛/);assert.match(html,/3 场在多个实验中重复/);assert.match(html,/2 份记录/);
assert.match(html,/<option value="underdog" selected>/);assert.match(html,/id="combined-changed" checked/);
// Long records are drawn in parts; the total still counts every row of the table.
const rows=record.rows;
record.rows=Array.from({length:450},(_,index)=>({...named(`r${index}`,`R${index}`),itself:false,...figures(1,1,0,1)}));
html=c.resultsView();
assert.equal(html.match(/data-combined-open/g).length,201);assert.match(html,/合计：表中 450 套战术/);assert.match(html,/再显示 200 套/);
record.rows=rows;
// The export has the total and every row in the order shown.
const csv=c.csv().split('\r\n');
assert.equal(csv.length,5);assert.match(csv[4],/^"合计：表中 3 套战术","40","18","8","14","1.45"/);assert.match(csv[1],/^"Block #1","30"/);assert.match(csv[3],/"1","0","0","1","","","","-1.5","","","0",/);
// Nothing left by the filters, and no experiment ticked.
record.total=null;assert.match(c.resultsView(),/没有符合筛选条件的比赛/);
record.chosen=[];assert.match(c.resultsView(),/没有勾选实验/);

(async()=>{
 // What is asked: unticked experiments leave the others, and only for the tactic they belong to.
 state.without.add('b');state.where={quality:'underdog'};
 answer={ready:2,record:{...record,where:{}}};
 await c.load('#x');
 const [url,data]=asked.at(-1);
 assert.equal(url,'/api/combined');
 assert.equal(data.tests,true);assert.deepEqual([data.tactic,data.ids,data.changed,data.minimum,data.where,data.open,data.list],['x',['a'],true,5,{quality:'underdog'},['y'],false]);
 assert.deepEqual(Object.keys(state.where),[]);
 state.without.clear();await c.load('');assert.equal(asked.at(-1)[1].ids,null);
 // While experiments are still being read, what there is stays on the page.
 answer={preparing:{done:0,total:1,name:'n'}};await c.load('');
 assert.ok(state.record&&state.progress);
 answer={stamp:'s3',ready:3,tactics:long,left:{},record};await c.load('',{list:true});
 assert.equal(state.progress,null);assert.equal(c.resultFilters.key,null);assert.equal(state.tactics.length,3);assert.equal(state.ready,'s3');
 // A tactic whose experiments are gone is no longer chosen, and the list opens.
 answer={ready:3,tactics:long,left:{},record:null};await c.load('',{list:true});assert.equal(state.tactic,'');state.tactic='x';

 // English: every text of the page has its message.
 const source=vm.createContext({window:{},console});
 for(const name of ['i18n-en.js','i18n-messages.js'])vm.runInContext(read(name),source);
 const messages=source.window.FM27EnglishMessages,words=source.window.FM27English;
 state.record=record;record.total={...figures(40,18,8,.3),mix:[quality]};record.chosen=['a'];state.progress={done:1,total:3,name:'x',matches:9,match:1,unit:'tactics'};
 state.tactics=long;state.left={record:1,inputs:1,version:1,unverified:1,noxg:1,uneven:1,unreadable:1};
 // A tactic that the limit hides stays chosen.
 state.choosing=true;
 state.above=200;assert.match(c.resultsView(),/正在读取…[^]*对每套战术的战绩/);state.progress=null;assert.match(c.resultsView(),/没有至少 200 场的战术[^]*对每套战术的战绩/);
 const limited=c.resultsView();state.above=0;
 const text=(limited+c.resultsView()).replace(/<(\w+)[^>]*translate="no"[^>]*>[^<]*<\/\1>/g,'');
 const patterns=Object.keys(messages).filter(key=>key.includes('{}')).map(key=>RegExp('^'+key.split('{}').map(part=>part.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('.*?')+'$'));
 const pieces=[...text.matchAll(/>([^<]+)</g),...text.matchAll(/(?:placeholder|aria-label|title)="([^"]+)"/g)].map(piece=>piece[1].trim()).filter(piece=>/[\u3400-\u9fff]/.test(piece));
 assert.ok(pieces.length>50);
 for(const piece of pieces)assert.ok(piece in messages||piece in words||piece.replace(/：$/,'') in messages||piece.replace(/：$/,'') in words||patterns.some(pattern=>pattern.test(piece)),`no English for: ${piece}`);
 console.log('Record of a tactic verified');
})().catch(error=>{console.error(error);process.exit(1);});
