// Results page: every section has the fold control, and the experiment's name and the
// Batch simulation panel come first, for each result type.
// The pages below are the outlines of what the page's own code renders for made-up
// jobs (taken from the running app before the panel is moved): tags, classes, headings.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const ui=path.join(__dirname,'../src/tactics_ui');

// A small stand-in for the page: enough of the DOM for fold.js.
class Element{
 constructor(tag){this.tagName=tag.toUpperCase();this.children=[];this.parent=null;this.attributes={};this.dataset={};this.text='';this.hidden=false;this.open=false;
  const list=()=>(this.attributes.class||'').split(/\s+/).filter(Boolean),set=names=>this.attributes.class=names.join(' ');
  this.classList={contains:name=>list().includes(name),add:(...names)=>set([...new Set([...list(),...names])]),
   toggle:(name,on)=>set(on?[...new Set([...list(),name])]:list().filter(item=>item!==name)),[Symbol.iterator]:()=>list()[Symbol.iterator]()};}
 get className(){return this.attributes.class||'';}
 set className(value){this.attributes.class=value;}
 get textContent(){return this.text+this.children.map(child=>child.textContent).join('');}
 set textContent(value){this.text=value;this.children=[];}
 set innerHTML(value){this.children=[];for(const child of parse(value))this.append(child);}
 get childNodes(){return this.children;}
 get parentElement(){return this.parent;}
 setAttribute(name,value){this.attributes[name]=value;}
 getAttribute(name){return this.attributes[name]??null;}
 detach(){if(this.parent)this.parent.children=this.parent.children.filter(child=>child!==this);this.parent=null;}
 append(...nodes){for(const node of nodes){node.detach();node.parent=this;this.children.push(node);}}
 prepend(node){node.detach();node.parent=this;this.children.unshift(node);}
 remove(){this.detach();}
 replaceWith(node){const parent=this.parent,at=parent.children.indexOf(this);node.detach();parent.children[at]=node;node.parent=parent;this.parent=null;}
 matches(selector){return selector.split(',').some(part=>{
  const [,tag,rest]=part.trim().match(/^([a-z0-9]*)(.*)$/i),not=rest.match(/:not\(\.([\w-]+)\)/);
  return (!tag||tag.toUpperCase()===this.tagName)&&[...rest.matchAll(/(?<!\()\.([\w-]+)/g)].every(match=>this.classList.contains(match[1]))
   &&(!/\[data-fold-key\]/.test(rest)||'foldKey' in this.dataset)&&!(not&&this.classList.contains(not[1]));});}
 all(){return this.children.flatMap(child=>[child,...child.all()]);}
 querySelector(selector){return this.all().find(element=>element.matches(selector))||null;}
 querySelectorAll(selector){return this.all().filter(element=>element.matches(selector));}
}
function parse(html){
 const root=new Element('root');let at=root;
 for(const [,close,tag,attributes,text] of html.matchAll(/<(\/?)([a-z0-9]+)([^>]*)>([^<]*)/g)){
  if(close){at=at.parent;at.text+=text;continue;}
  const element=new Element(tag);
  for(const [,name,,value] of attributes.matchAll(/([\w-]+)(="([^"]*)")?/g)){
   if(name==='hidden')element.hidden=true;
   else if(name.startsWith('data-'))element.dataset[name.slice(5).replace(/-(\w)/g,(_,letter)=>letter.toUpperCase())]=value;
   else element.attributes[name]=value??'';
  }
  element.text=text;at.append(element);at=element;
 }
 return root.children;
}
const store={};
const context={document:{createElement:tag=>new Element(tag),addEventListener(){},body:null,activeElement:null},
 localStorage:{getItem:key=>store[key]??null,setItem:(key,value)=>store[key]=value},view:'results',$:()=>null,$$:()=>[],bind(){},resultsView:()=>''};
vm.createContext(context);
vm.runInContext(fs.readFileSync(path.join(ui,'fold.js'),'utf8')+';globalThis.FM27Fold=FM27Fold',context);
const fold=context.FM27Fold;

// Outlines of the rendered pages.
const card=(title,body='card-body',tag='div',cls='')=>`<${tag} class="card${cls&&' '+cls}"><div class="card-head"><h3>${title}</h3></div><div class="${body}"></div></${tag}>`;
const name=text=>`<div class="card experiment-heading"><h2>${text}</h2></div>`;
const batch='<div class="card batch-status"><div class="run-state" data-state="complete"><strong>实验已完成</strong><details class="batch-about" data-fold-key="batch-about"><summary>关于本次运行</summary></details></div><details class="batch-active" data-fold-key="batch-active"><summary>进行中的比赛（8）</summary><div></div></details></div>';
const conditions='<p class="experiment-conditions tiny muted"></p>',note='<p class="small-note"></p>';
const head='<!--result-head-->',oldHead=text=>`<div class="result-head"><div><h2>${text}</h2></div></div>`;
const matches=`<details class="card ab-more match-list" data-fold-key="match-list"><summary>每场比赛</summary><div class="result-layout">${card('每场比赛','table-scroll')}${card('比分变化')}</div></details>`;
const overview='<div class="metric-grid"><div class="card metric"></div><div class="card metric"></div></div><div class="tactic-snapshots"><div class="tactic-snapshot"><strong>test</strong></div></div><div class="history-compare"></div>';
const lab=(running=true)=>name('Lab')+conditions+batch+`<section class="card match-statistics tactical-lab-results"><div class="card-head"><div><h3>球队指令实验室</h3><div class="subtitle"></div></div></div><div class="card-body"></div></section>`
 +head+'<div class="notice"></div>'+matches+note;
const pages={
 single:name('Single')+overview+conditions+batch+head+card('战术 B · 场均比赛数据','card-body','section','match-statistics')+matches+note,
 ab:name('AB with mix')+'<section class="card ab-report"><div class="card-head"><h3>两套战术对比</h3><strong class="ab-verdict">没有明确差别</strong></div><div class="table-scroll"></div></section>'
  +`<details class="card ab-more" data-ab-details="more"><summary>更多统计</summary><div class="table-scroll"></div>${card('多套对手战术','table-scroll','div','pool-summary')}</details>`
  +`<details class="card ab-more" data-ab-details="history"><summary>B 的胜率与历史对照</summary>${overview}</details>`+conditions
  +'<details class="card save-mode-panel" data-fold-key="save-mode-panel"><summary>战术执行力实验</summary><div class="table-scroll"></div></details>'+batch+head+matches+note,
 'lab with a screen':lab(),'lab without a screen':lab(),'earlier version':lab(false),
 attribute:card('关键属性总览','card-body','section','match-statistics')+name('Attributes')+conditions+batch+head+'<div class="notice"></div>'+matches+note,
 'set piece':name('Set piece')+'<div class="tactic-snapshots"></div>'+conditions+oldHead('定位球片段测试 · 已完成')+'<p class="notice"></p>'
  +['战术 A','战术 B','逐次片段','片段内事件'].map(title=>card(title,'card-body','section')).join(''),
 'save match':name('Save match')+overview+conditions+card('各对手的结果','table-scroll','section')+batch+head+matches+note
  +card('整批球员进球与助攻','card-body','section','event-distribution save-leaderboards'),
 season:name('Season')+conditions+batch+card('赛季模拟','card-body','section','season-summary').replace('"card-body">','"card-body"><details data-fold-key="season-settings"><summary>赛季设置</summary></details>')
  +card('各赛季','table-scroll','section','season-seasons')+card('逐轮赛果','table-scroll','section','season-rounds')+head+matches+note,
 'detailed analysis':name('A/B')+batch+card('A/B 对比','table-scroll','section','ab-report')+head+matches+note
  +'<details class="card ab-more" data-ab-details="analysis"><summary>详细分析</summary><div id="detailed-analysis" class="analysis"></div></details>',
};
const plain=['result-head','experiment-heading','batch-status','notice','results-error','empty','fold-bar','small-note'];
const controlled=element=>element.classList.contains('fold')&&(element.tagName==='DETAILS'?!!element.querySelector('summary'):element.querySelectorAll('.fold-toggle').length>=1);
let closedByDefault=0;
for(const [type,raw] of Object.entries(pages)){
 const html=fold.batchFirst(raw);
 // Nothing is lost or added, and the name then the panel lead the page.
 const joined=raw.includes('batch-status');
 assert.equal(html.length,raw.length-(joined?'card '.length:0),type);
 assert.ok(html.startsWith('<div class="card experiment-heading">'),type);
 if(joined)assert.match(html,/^<div class="card experiment-heading">(?:(?!<\/div>)[^])*<div class="batch-status">/,type);
 const root=new Element('div');root.innerHTML=html;
 const found=fold.apply(root);
 assert.ok(found.length>=3,type);
 // Every block on the page is a plain line, a layout of sections, or a section with the control.
 const walk=parent=>{for(const element of parent.children){
  if(plain.some(item=>element.classList.contains(item)))continue;
  if(element.classList.contains('result-layout')){walk(element);continue;}
  assert.ok(controlled(element),`${type}: ${element.tagName} ${element.className}`);
  assert.ok(element.dataset.foldKey,type);
 }};
 walk(root);
 assert.ok(root.children[0].classList.contains('fold-bar'),type);
 assert.equal(root.children[0].querySelectorAll('button').length,2,type);
 // Open unless the page already had it closed, as the match list; inner folds start closed.
 for(const element of found)assert.equal(element.tagName==='DETAILS'?element.open:!element.classList.contains('fold-closed'),element.tagName!=='DETAILS',type);
 closedByDefault+=found.filter(element=>element.tagName==='DETAILS').length;
 for(const inner of root.all().filter(element=>element.dataset.foldKey?.startsWith('batch-')))assert.ok(inner.classList.contains('fold')&&!inner.open,type);
 // Applying twice adds nothing.
 const before=root.all().length;fold.apply(root);assert.equal(root.all().length,before,type);
}
assert.equal(closedByDefault,4+Object.values(pages).filter(html=>html.includes('match-list')).length);
// A lab's report comes before the conditions it was measured under; the other pages keep their order.
for(const type of ['lab with a screen','lab without a screen','earlier version']){
 const html=fold.batchFirst(pages[type]),at=text=>html.indexOf(text);
 assert.ok(at('batch-status')<at('tactical-lab-results')&&at('tactical-lab-results')<at('experiment-conditions')&&at('experiment-conditions')<at('result-head'),type);
}
assert.ok(fold.batchFirst(pages.single).indexOf('experiment-conditions')<fold.batchFirst(pages.single).indexOf('match-statistics'));

// A choice is kept per kind of section and survives a redraw; the redrawn section has current content.
// The tabs stand above everything on every result type.
for(const html of Object.values(pages)){
 const plain=fold.batchFirst(html),tabs='<div class="result-tabs" role="tablist"><button>x</button></div>';
 assert.equal(fold.batchFirst(html+tabs),tabs+plain);
}
const draw=()=>{const root=new Element('div');root.innerHTML=fold.batchFirst(pages.single);return [root,fold.apply(root)];};
let [root,found]=draw();
const panel=found.find(element=>element.classList.contains('match-statistics'));
assert.equal(panel.querySelector('.fold-toggle').getAttribute('aria-expanded'),'true');
fold.set(panel,false);fold.save();
assert.ok(panel.classList.contains('fold-closed'));
assert.equal(panel.querySelector('.fold-toggle').getAttribute('aria-expanded'),'false');
assert.deepEqual(JSON.parse(store['fm27-fold']),{'match-statistics':false});
[root,found]=draw();
assert.ok(found.find(element=>element.classList.contains('match-statistics')).classList.contains('fold-closed'));
assert.equal(found.filter(element=>element.classList.contains('fold-closed')).length,1);
// Sections without a heading of their own get one above them and keep their own layout.
const grid=found.find(element=>element.dataset.foldKey==='metric-grid');
assert.ok(grid.children[0].classList.contains('fold-head')&&grid.children[1].classList.contains('metric-grid'));
assert.equal(grid.children[1].children.length,2);
// Keys do not depend on names or counts in a heading.
assert.deepEqual(Array.from(found,element=>element.dataset.foldKey),['metric-grid','tactic-snapshots','history-compare','experiment-conditions','match-statistics','match-list']);

// Match rows name the tactic that played at home and the one that played away; the tested one is tagged on its side.
const app=fs.readFileSync(path.join(ui,'app.js'),'utf8'),batchSource=fs.readFileSync(path.join(ui,'batch.js'),'utf8'),labs=fs.readFileSync(path.join(ui,'tactical-analysis.js'),'utf8');
const compare=fs.readFileSync(path.join(ui,'compare-results.js'),'utf8');
const page=vm.createContext({esc:String,barJob:null,stopping:null,pausing:null,resumeNote:()=>'',runSpeed:()=>'',isTacticComparison:()=>false,FM27I18n:{label:value=>value},comparedName:(job,group)=>group==='A'?'战术 A':'战术 B',isComparison:()=>true,selectedJob:null,resultsView:()=>'<p>rest</p>',bind(){}});
vm.runInContext(app.slice(app.indexOf('// A match\'s scenario'),app.indexOf('function toolbar'))+compare.slice(compare.indexOf('function compareMatch('),compare.indexOf('const compareReportPrevious'))+labs.slice(labs.indexOf('function jobProgress'),labs.indexOf('function automaticReport'))
+app.slice(app.indexOf('const unknownDuty='),app.indexOf('function fallbackRole('))
 +batchSource.slice(0,batchSource.indexOf('bind=function(){'))+';globalThis.show=job=>{selectedJob=job;return resultsView();}',page);
const text=html=>html.replace(/<[^>]*>/g,' ').replace(/\s+/g,' ').trim();
const schedule=Object.fromEntries(['A_0_H','A_0_A','B_0_H','B_0_A'].map(label=>[label,{group:label[0],venue:label.at(-1),tested_side:+(label.at(-1)==='A'),opponent:null}]));
const job={id:'x',status:'running',batch_schema:1,workers:8,completed:1274,total:1600,mode:'comparison',schedule,tactic_pool:{enabled:true},
 tactic_snapshots:{A:{name:'Old'},B:{name:'New'}},active:[{variant:'B_0_A',seed:7,attempt:1},{variant:'A_0_H',seed:3,attempt:2}]};
const entry={name:'Press',probability:.5};
assert.deepEqual(Array.from(page.matchTactics(job,'B_0_H',entry),text),['New 被测','Press']);
assert.deepEqual(Array.from(page.matchTactics(job,'B_0_A',entry),text),['Press','New 被测']);
assert.deepEqual(Array.from(page.matchTactics(job,'A_0_A',entry),text),['Press','Old 被测']);
assert.deepEqual(Array.from(page.matchTactics(job,'A_0_H'),text),['Old 被测','多套对手战术']);
const compared={tactical_screen:{compare:1,tactics:[{name:'One'},{name:'Two'}],contexts:[{reverse:0,opponent:'Rovers'},{reverse:1,opponent:'Rovers'}]}};
assert.deepEqual(Array.from(page.matchTactics(compared,'M1-0'),text),['Two 被测','Rovers']);assert.deepEqual(Array.from(page.matchTactics(compared,'M0-1'),text),['Rovers','One 被测']);
assert.deepEqual(Array.from(page.matchTactics({},'B'),text),['战术 B 被测','对手']);
// Find best tactic: the tactic played against the opponent of its context, home side first.
const bestJob={tactical_screen:{best:1,contexts:[{opponent:'Rovers',reverse:0},{opponent:'Rovers',reverse:1}]}};
assert.deepEqual(Array.from(page.matchTactics(bestJob,'S0-1f'),text),['候选战术 被测','Rovers']);
assert.deepEqual(Array.from(page.matchTactics(bestJob,'T1-1f'),text),['Rovers','新战术 被测']);
assert.deepEqual(Array.from(page.matchTactics(bestJob,'T1-0'),text),['Rovers','原战术 被测']);
assert.deepEqual([page.scenarioLabel('S0-1f',bestJob),page.scenarioLabel('T1-0',bestJob)],['搜索阶段','验证阶段']);
// An automatic lab run: the option on test (or the user's own tactic) against the opponent of its context, home side first.
const labJob={screen_matches:{'P00007':[3,1]},tactical_screen:{automatic:7,kind:'team',plan:{mode:'pooled'},options:[{option:'Lower'},{option:'Higher'}],
 contexts:[{opponent:'Rovers',reverse:0},{opponent:'Rovers',reverse:1}]}};
assert.deepEqual(Array.from(page.matchTactics(labJob,'C001x000'),text),['Higher 被测','Rovers']);
assert.deepEqual(Array.from(page.matchTactics(labJob,'C000-001x001'),text),['Rovers','Lower + Higher 被测']);
assert.deepEqual(Array.from(page.matchTactics(labJob,'Cx001'),text),['Rovers','原战术 被测']);
assert.deepEqual(Array.from(page.matchTactics(labJob,'P00007'),text),['Rovers','3 项选项的组合 被测']);
assert.deepEqual(['C001x000','Cx001','P00007'].map(label=>page.scenarioLabel(label,labJob)),['复测','复测','组合初筛']);
// A screening match the job has not described yet is read as before.
assert.deepEqual(Array.from(page.matchTactics(labJob,'P00008'),text),['战术 B 被测','—']);
// An unnamed opponent is shown in the user's language; a real tactic name is kept as written.
{
 const unnamed={tactical_screen:{best:1,contexts:[{opponent:'当前对手',reverse:0}]}};
 assert.doesNotMatch(page.matchTactics(unnamed,'S0-1f')[1],/translate="no"/);assert.equal(page.matchTactics(unnamed,'S0-1f')[1],'当前对手');
 assert.match(page.matchTactics(bestJob,'S0-1f')[1],/<span translate="no">Rovers<\/span>/);
 assert.equal(page.matchTactics({...labJob,tactical_screen:{...labJob.tactical_screen,contexts:[{opponent:'当前对手',reverse:0}]}},'C001x000')[1],'当前对手');
}
// Other jobs are read as before, whatever their labels look like.
assert.deepEqual(Array.from(page.matchTactics({tactical_screen:{automatic:2,contexts:[{}]}},'S0-1f'),text),['战术 B 被测','—']);
assert.equal(page.scenarioLabel('A_0_A',job),'战术 A');
assert.match(app,/<th>种子 \/ 方案<\/th><th>主队战术<\/th><th>客队战术<\/th><th>比分<\/th>/);
// The panel: counts with separators, matches in play as one row each in a box of fixed height, the note folded away.
const panelHtml=page.show(job);
assert.match(text(panelHtml),/正在比赛 1,274 \/ 1,600 场/);
assert.match(text(panelHtml),/进行中的比赛（2） # 种子 \/ 方案 主队战术 客队战术 1 3 · 战术 A · 重试 Old 被测 多套对手战术 2 7 · 战术 B 多套对手战术 New 被测/);
assert.match(panelHtml,/batch-active-rows" style="height:243px"/);
assert.doesNotMatch(panelHtml,/运行中：/);
assert.equal(page.show({...job,active:[{variant:'B_0_H',seed:1}]}).match(/height:(\d+)px/)[1],'243');
assert.doesNotMatch(page.show({...job,status:'complete',active:[]}),/batch-active/);
assert.equal(page.jobProgress({completed:2,total:6}),'2 / 6');
// Folding wraps what the other parts add, so its script comes after theirs. The queue and the game's button add nothing to the results.
{
 const scripts=[...fs.readFileSync(path.join(ui,'index.html'),'utf8').matchAll(/<script src="\/([^"]+)"/g)].map(found=>found[1]);
 assert.deepEqual(scripts.slice(-5),['fold.js','calm.js','queue.js','game-start.js','menu-hold.js']);
 // A season's tables and the analysis are folded one by one, and stay so after a redraw.
 const again=()=>{const root=new Element('div');root.innerHTML=fold.batchFirst(pages.season);return fold.apply(root);};
 const rounds=again().find(element=>element.dataset.foldKey==='season-rounds');
 fold.set(rounds,false);fold.save();
 assert.deepEqual(Array.from(again().filter(element=>element.classList.contains('fold-closed')),element=>element.dataset.foldKey),['season-rounds']);
 fold.set(rounds,true);
}
console.log('Results page folds and the batch panel position verified for every result type');
