// The queue above the bottom bar, the start buttons, and a page that stays where its reader is.
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const ui=path.join(__dirname,'../src/tactics_ui'),read=file=>fs.readFileSync(path.join(ui,file),'utf8'),app=read('app.js');
const part=(text,start,end)=>text.slice(text.indexOf(start),text.indexOf(end,text.indexOf(start)));
const settle=async()=>{for(let i=0;i<30;i++)await new Promise(setImmediate);};
class Button{
 constructor(text,starts){this.dataset={starts};this.html=text;this.prefix=null;}
 get innerHTML(){return this.html;}set innerHTML(value){this.html=value;}set textContent(value){this.html=value;}get textContent(){return this.html;}
 querySelector(){return this.prefix;}prepend(node){this.prefix=node;node.remove=()=>{this.prefix=null;};}
}
function page({jobs=[],shown=null,view='results'}={}){
 const elements={},calls=[],toasts=[],renders=[],server={at_once:1,held:false,jobs,rows:[]},errors=[];
 const classes=()=>({toggle(){},remove(){},add(){}});
 const $=id=>elements[id]??={hidden:false,disabled:false,textContent:'',style:{},dataset:{},value:'6',classList:classes(),attributes:{},
  setAttribute(key,value){this.attributes[key]=value;},prepend(){},writes:0,set innerHTML(value){this.html=value;this.writes++;},get innerHTML(){return this.html;},
  querySelector:()=>null,querySelectorAll:()=>[]};
 const starts={run:new Button('运行比赛','')};
 const c=vm.createContext({$,workerLimits:{maximum:256,logical_processors:32},warnOfWorkers(value){if(value>32)toasts.push('warning');},toast:text=>toasts.push(text),render(){renders.push(vm.runInContext('selectedJob?.id',c));},showActionError:(...text)=>errors.push(text),bind(){},esc:String,window:{innerHeight:900,addEventListener(){}},
  setTimeout:()=>1,clearTimeout(){},CSS:{escape:String},FM27I18n:{label:name=>name,translate:text=>text},variantLabel:v=>v,jobProgress:j=>`${j.completed} / ${j.projected??j.total}`,
  localStorage:{values:{},getItem(key){return this.values[key]??null;},setItem(key,value){this.values[key]=value;}},MutationObserver:class{observe(){}},
  document:{body:{},activeElement:null,createElement:()=>({setAttribute(){}}),querySelectorAll:()=>Object.values(starts)},
  api:async(url,data)=>{
   calls.push(data?[url,{...data}]:[url]);
   if(url==='/api/queue')return structuredClone({at_once:server.at_once,held:server.held,workers:server.workers,experiments:server.rows,ended:server.ended});
   if(url==='/api/jobs?brief=1')return structuredClone([...server.jobs]).reverse();
   if(url.startsWith('/api/jobs/')&&!data)return structuredClone({runs:[],...server.jobs.find(job=>job.id===url.slice(10).split('?')[0])});
   if(url==='/api/resume')return {id:data.id};
   return {accepted:true};
  }});
 vm.runInContext(`let view='${view}',activeJob=null,selectedJob=${JSON.stringify(shown)},history=${JSON.stringify(jobs)},pollTimer,polledJob=null,loadingJob=null;`
  +part(app,'async function startedExperiment','async function boot')+'function showExperiment(){view="results";}let started;async function boot(){await new Promise(done=>started=done);}\n'+part(app,"$('#run').onclick","$('#export').onclick"),Object.assign(c,{run(){}}));
 vm.runInContext(read('queue.js'),c);
 const run=code=>vm.runInContext(code,c);
 // What the server plays, holds and keeps, in the order of its list.
 server.set=(...rows)=>{
  server.rows=rows.map(row=>({name:'Name '+row.id,status:row.state==='playing'?'running':row.state==='paused'?'paused':'queued',completed:0,total:100,...row}));
  let place=0;for(const row of server.rows){if(row.state==='waiting')row.place=place++;const old=server.jobs.find(job=>job.id===row.id);if(old)Object.assign(old,row);else server.jobs.unshift({...row});}
 };
 server.end=(id,status='complete',more={})=>{server.rows=server.rows.filter(row=>row.id!==id);Object.assign(server.jobs.find(job=>job.id===id),{status,finished:5,...more});};
 return {$,calls,toasts,renders,errors,server,starts,run,list:$('#queue-list')};
}
const summary=p=>p.$('#queue-summary').innerHTML.replace(/<.?span>/g,'');
const playing=(id,more)=>({id,state:'playing',pausable:true,workers_now:3,...more}),waiting=(id,more)=>({id,state:'waiting',...more}),paused=(id,more)=>({id,state:'paused',...more});

test('the start buttons say that they add to the queue while something plays',async()=>{
 const p=page(),more=p.starts.more=new Button('进一步验证：再赛 400 场','more');
 await p.run('readQueue()');assert.equal(p.starts.run.innerHTML,'运行比赛');
 p.server.set(playing('a'));await p.run('readQueue()');
 assert.equal(p.starts.run.innerHTML,'加入队列');assert.ok(more.prefix);assert.equal(more.innerHTML,'进一步验证：再赛 400 场');
 await p.run('readQueue();');
 p.server.end('a');await p.run('readQueue()');
 assert.equal(p.starts.run.innerHTML,'运行比赛');assert.equal(more.prefix,null);
 // Every starter on the page is marked.
 const count=(file,text)=>read(file).split(text).length-1;
 for(const [file,text] of [['index.html','id="run" class="button primary" data-starts'],['attribute-analysis.js','data-starts>开始<'],['tactical-analysis.js','data-starts disabled>开始<'],
  ['best-page.js','data-starts disabled>开始<'],['compare-results.js','data-starts="more" data-compare-more'],['best-series.js','data-starts="more" data-series-resume>继续全部'],['best-series.js','data-starts="more" data-series-resume>进行最后一轮'],['best-tactic.js','data-starts="more" data-best-more'],['setpieces.js','id="sp-test" data-starts'],['save-mode.js','data-start data-starts'],
  ['batch.js','id="batch-resume" class="button primary small" data-starts'],['batch.js',"button.dataset.starts??=''"],['match-events.js','id="batch-resume" data-starts']])assert.equal(count(file,text),1,file+' '+text);
 for(const file of fs.readdirSync(ui).filter(name=>name.endsWith('.js')&&!['app.js','queue.js','best-series.js'].includes(name)))assert.doesNotMatch(read(file),/activeJob *=|\(!*activeJob\)|!!activeJob/,file); // only these follow an experiment (a series from one to the next), and none refuses while one plays
});
test('started with nothing playing it is shown; added to others the page stays',async()=>{
 const p=page({view:'tactics'});p.server.set(playing('a'));
 await p.run("startedExperiment('a')");
 assert.deepEqual([p.run('view'),p.run('selectedJob.id'),p.run('activeJob')],['results','a','a']);
 p.run("view='tactics'");const renders=p.renders.length;
 p.server.set(playing('a'),waiting('b'),waiting('c'));await p.run("startedExperiment('c')");await settle();
 assert.deepEqual([p.run('view'),p.run('selectedJob.id'),p.run('activeJob'),p.renders.length],['tactics','a','a',renders]);
 assert.equal(p.toasts.at(-1),'已加入队列，第 2 位');
 p.server.held=true;await p.run("startedExperiment('c')");assert.match(p.toasts.at(-1),/队列已停止/);
 p.server.held=false;p.server.set(playing('a'),playing('b'));await p.run("startedExperiment('b')");
 assert.deepEqual([p.toasts.at(-1),p.run('selectedJob.id')],['已开始，与其他实验同时运行','a']);
});
test('the start, progress and end of another experiment neither change the results page nor draw it again',async()=>{
 const old={id:'old',name:'Old',status:'complete',completed:9,total:9,finished:1};
 const p=page({jobs:[old],shown:{...old,runs:[]}});
 p.server.set(playing('a'),waiting('b'));await p.run('readQueue()');await settle();
 assert.equal(p.run('activeJob'),'a');
 for(const completed of [3,50]){p.server.set(playing('a',{completed}),waiting('b'));await p.run('poll()');await p.run('readQueue()');}
 p.server.end('a','error',{error:'gone'});p.server.set(playing('b'));await p.run('poll()');await p.run('readQueue()');await settle();
 assert.equal(p.run('activeJob'),'b');
 assert.deepEqual([p.renders,p.run('selectedJob.id'),p.errors],[[],'old',[]]);
 assert.ok(p.toasts.includes('实验“Name a”失败：gone'));
 p.server.end('b');await p.run('poll()');assert.equal(p.toasts.at(-1),'实验“Name b”已完成');assert.deepEqual(p.renders,[]);
});
test('an experiment being opened is not replaced by the one that plays',async()=>{
 const old={id:'old',name:'Old',status:'complete',completed:9,total:9,finished:1},p=page({jobs:[old],shown:{id:'x'}});
 p.server.set(playing('a'));const opening=p.run("activeJob='a';openJob('old')");await p.run('poll()');await opening;
 assert.equal(p.run('selectedJob.id'),'old');
});
test('the experiment on the results page is the one followed, also while it waits',async()=>{
 const p=page();p.server.set(playing('a'),playing('b'),waiting('c'));
 await p.run('readQueue()');assert.equal(p.run('activeJob'),'a');await settle();
 await p.run("openJob('b')");await p.run('readQueue()');await settle();assert.equal(p.run('activeJob'),'b');
 await p.run("openJob('c')");await p.run('readQueue()');await settle();assert.equal(p.run('activeJob'),'c');
 p.server.end('b');p.server.set(playing('a'),playing('c',{completed:4}));await p.run('poll()');
 assert.equal(p.run('selectedJob.completed'),4);
});
test('while a series passes from one search to the next, the page does not turn to another experiment',async()=>{
 const p=page();p.server.set(playing('other'),playing('search'));
 p.run("selectedJob=null;activeJob='search'");await p.run('readQueue()');await settle(); // as best-series.js leaves it
 assert.equal(p.run('activeJob'),'search');await p.run('poll()');assert.equal(p.run('selectedJob.id'),'search');
});
test('the bar shows the one that plays; with several it sums them up and leaves Pause and Cancel to the list',async()=>{
 const p=page();p.server.set(playing('a',{completed:10,matches_per_minute:60,eta_seconds:90}),waiting('w'));
 await p.run('readQueue()');await settle();
 await p.run("openJob('w')");await p.run('readQueue()');await settle();assert.equal(p.run('activeJob'),'w');
 assert.deepEqual([p.$('#run-label').textContent,p.$('#cancel').hidden],['10 / 100',false]);
 await p.$('#cancel').onclick();assert.deepEqual(p.calls.filter(call=>call[0]==='/api/cancel'),[['/api/cancel',{id:'a'}]]); // what the bar names, not what is followed
 await p.$('#pause').onclick();assert.deepEqual(p.calls.filter(call=>call[0]==='/api/pause'),[['/api/pause',{id:'a'}]]);
 p.server.set(playing('a',{completed:10,matches_per_minute:60}),playing('b',{completed:30,matches_per_minute:40,total:200,projected:150}));await p.run('readQueue()');await settle();
 assert.equal(p.$('#run-label').textContent,'2 项实验正在进行 40 / 250');
 assert.equal(p.$('#run-speed').textContent,'100 场/分钟 · 预计剩余 3 分钟');
 assert.deepEqual([p.$('#pause').hidden,p.$('#cancel').hidden],[true,true]);
 // A search whose proof may end early makes the sum "at most"; a lab's total is a guess, so then it is not.
 const search={completed:30,matches_per_minute:40,total:150,projected:150,open_total:true},bar=()=>[p.$('#run-label').textContent,p.$('#run-speed').textContent];
 p.server.set(playing('a',{completed:10,matches_per_minute:60}),playing('b',search));await p.run('readQueue()');await settle();
 assert.deepEqual(bar(),['2 项实验正在进行 40 / 最多 250','100 场/分钟 · 最多还剩 3 分钟']);
 p.server.set(playing('a',{completed:10,matches_per_minute:60,tactical_screen:{automatic:true}}),playing('b',search));await p.run('readQueue()');await settle();
 assert.deepEqual(bar(),['2 项实验正在进行 40 / 250','100 场/分钟 · 预计剩余 3 分钟']);
 p.server.end('b');await p.run('readQueue()');await settle();assert.equal(p.$('#cancel').hidden,false);
});
test('one line when folded; the list is drawn again only when its rows change',async()=>{
 const p=page();await p.run('readQueue()');
 assert.deepEqual([p.$('#queue').hidden,p.list.hidden],[true,true]);
 p.server.set(playing('a'));await p.run('readQueue()');assert.deepEqual([p.$('#queue').hidden,p.list.hidden],[false,true]);
 p.server.set(playing('a'),waiting('b'),waiting('c'),paused('d'));await p.run('readQueue()');
 assert.deepEqual([summary(p),p.list.hidden],['正在进行 1 项 · 等待 2 项 · 已暂停 1 项',false]);
 const writes=p.list.writes;
 p.server.set(playing('a',{completed:44}),waiting('b'),waiting('c'),paused('d'));await p.run('readQueue()');assert.equal(p.list.writes,writes);
 p.server.set(playing('a'),waiting('c'),waiting('b'),paused('d'));await p.run('readQueue()');assert.equal(p.list.writes,writes+1);
 const row=id=>p.list.innerHTML.split('<li ').find(text=>text.startsWith(`data-queue-id="${id}"`));
 assert.match(row('c'),/data-queue-act="up"[^>]*disabled/);assert.doesNotMatch(row('c'),/data-queue-act="down"[^>]*disabled/);
 assert.match(row('b'),/data-queue-act="down"[^>]*disabled/);assert.match(row('b'),/移除/);assert.match(row('a'),/暂停.*取消/);assert.match(row('d'),/继续.*取消/);
 p.$('#queue-toggle').onclick();assert.equal(p.list.hidden,true);await p.run('readQueue()');assert.equal(p.list.hidden,true);
 // On a low window it stays folded until it is opened.
 const low=page();low.run('window.innerHeight=700');low.server.set(playing('a'),waiting('b'));await low.run('readQueue()');assert.equal(low.list.hidden,true);
 low.$('#queue-toggle').onclick();assert.equal(low.list.hidden,false);
});
test('moving, dragging, resuming, the number at once and starting a stopped queue',async()=>{
 const p=page(),sent=()=>p.calls.filter(call=>call[1]&&call[0]!=='/api/queue').at(-1);
 p.server.held=true;p.server.set(waiting('a'),waiting('b'),waiting('c'),paused('d'));await p.run('readQueue()');
 assert.deepEqual([p.$('#queue-hold').hidden,p.$('#queue-hold').textContent],[false,'开始队列']);assert.match(summary(p),/队列已停止/);
 assert.equal(p.run('activeJob'),null); // nothing plays, nothing is followed
 await p.$('#queue-hold').onclick();assert.deepEqual(sent(),['/api/queue/start',{now:true}]);
 p.server.held=false;await p.run('readQueue()');await p.$('#queue-hold').onclick();assert.deepEqual(sent(),['/api/queue/stop',{now:true}]);
 await p.run("queueAct('c','up',{})");assert.deepEqual(sent(),['/api/queue/move',{id:'c',place:1}]);
 await p.run("queueAct('a','down',{})");assert.deepEqual(sent(),['/api/queue/move',{id:'a',place:1}]);
 await p.run("queueAct('b','cancel',{})");assert.deepEqual(sent(),['/api/cancel',{id:'b'}]);
 const on=id=>({target:{closest:()=>({dataset:{queueId:id,state:'waiting'},classList:{add(){}}})},preventDefault(){},dataTransfer:{setData(){}}});
 p.list.ondragstart(on('c'));p.list.ondragover(on('a'));await p.list.ondrop(on('a'));assert.deepEqual(sent(),['/api/queue/move',{id:'c',place:0}]);
 await p.run("queueAct('d','resume',{})");assert.deepEqual(sent(),['/api/resume',{id:'d',workers:6}]);
 const field={value:'3',checkValidity:()=>true,reportValidity(){},blur(){}};await p.$('#queue-at-once').onchange({target:field});assert.deepEqual(sent(),['/api/queue/settings',{at_once:3}]);
 const before=p.calls.length;await p.$('#queue-at-once').onchange({target:{...field,value:'0',checkValidity:()=>false}});assert.equal(p.calls.length,before);
});
test('the workers of what plays: a number of their own, applied by a button or Enter',async()=>{
 const p=page(),part=p.$('#queue-workers-part'),field=p.$('#queue-workers'),apply=p.$('#queue-workers-apply'),sent=()=>p.calls.filter(call=>call[0]==='/api/queue/workers').map(call=>call[1].workers);
 Object.assign(field,{checkValidity:()=>Number(field.value)>=Number(field.min),reportValidity(){field.told=true;}});
 p.server.set(playing('a'));p.server.workers={number:8,now:8,changing:false,resizable:false};await p.run('readQueue()');assert.equal(part.hidden,true); // a kind that cannot do it
 p.server.workers.resizable=true;await p.run('readQueue()');
 assert.deepEqual([part.hidden,field.value,field.min,field.max,apply.disabled,p.$('#queue-workers-now').textContent],[false,8,1,256,true,'']);
 // What is typed stays while the figures come in, and nothing is sent before it is applied.
 field.value='4';field.oninput();await p.run('readQueue()');assert.deepEqual([field.value,apply.disabled,sent()],['4',false,[]]);
 p.server.workers={number:4,now:7,changing:true,resizable:true};apply.onclick();await settle();
 assert.deepEqual([sent(),field.value,apply.disabled,p.$('#queue-workers-now').textContent],[[4],4,true,'现在 7 个']);
 p.server.workers.changing=false;await p.run('readQueue()');assert.equal(p.$('#queue-workers-now').textContent,'');
 // More than the computer's processors: the same warning as for a new experiment.
 field.value='40';field.oninput();field.onkeydown({key:'Enter',preventDefault(){}});await settle();assert.deepEqual([sent(),p.toasts.at(-1)],[[4,40],'warning']);
 // At least one for each experiment that plays.
 p.server.set(playing('a'),playing('b'));await p.run('readQueue()');field.value='1';field.oninput();apply.onclick();await settle();assert.deepEqual([field.told,sent()],[true,[4,40]]);
 p.server.rows=[];p.server.workers={number:0,now:0,changing:false,resizable:false};await p.run('readQueue()');assert.equal(part.hidden,true);
});
test('an experiment that ended without a match leaves the history and says once what went wrong',async()=>{
 const p=page({jobs:[{id:'b',name:'B',status:'running'},{id:'a',name:'A',status:'complete',completed:5}],shown:{id:'b',name:'B',status:'running'}});
 p.$('#action-error').hidden=true;p.server.set(playing('b'));await p.run('readQueue()');
 p.server.set();p.server.jobs=p.server.jobs.filter(job=>job.id!=='b');
 p.server.ended=[{id:'b',name:'B',status:'error',error:'engine is gone',unkept:true}];
 await p.run('readQueue()');await settle();
 assert.deepEqual(p.run('history.map(job=>job.id)'),['a']);assert.equal(p.run('selectedJob?.id'),'a');
 assert.equal(p.errors.length,1);assert.match(p.errors[0].join('\n'),/engine is gone/);assert.match(p.errors[0].join('\n'),/没有完成的比赛，因此没有保留此实验。/);
 await p.run('readQueue()');assert.equal(p.errors.length,1);
 // One that was cancelled needs no alarm.
 p.server.ended.push({id:'c',name:'C',status:'cancelled',unkept:true});await p.run('readQueue()');await p.run('readQueue()');
 assert.equal(p.errors.length,1);assert.equal(p.toasts.filter(text=>text==='实验“C”已取消。没有完成的比赛，因此没有保留。').length,1);
});
test('the queue says what an experiment being continued is busy with',()=>{
 const p=page(),figures=row=>p.run(`queueFigures(${JSON.stringify({completed:60,total:400,...row})})`).slice(1).join();
 assert.equal(figures(paused('a')),'已暂停');assert.equal(figures(paused('a',{resuming:{done:0,total:null}})),'正在继续：正在读取已完成的比赛');
 assert.equal(figures(playing('a',{resuming:{done:200,total:3860},idle:true,stage:'x'})),'正在核对已完成比赛：200 / 3,860');
 assert.equal(figures(playing('a',{idle:true,stage:'正在选择下一轮的战术',matches_per_minute:50})),'正在选择下一轮的战术');
 assert.match(figures(playing('a',{stage:'x',matches_per_minute:50})),/50 场/);
 assert.equal(figures(waiting('a')),'等待继续');assert.equal(figures(waiting('a',{completed:0})),'');
});
test('the workers field reads right with one worker too',()=>{
 assert.match(read('queue.js'),/<label id="queue-workers-label"[^>]*>进行中的并行数<input id="queue-workers"[^>]*><\/label>/);assert.match(read('i18n-messages.js'),/"进行中的并行数": "Running workers"/);
});
test('a greyed-out button of the queue does not light up under the mouse',()=>assert.match(read('queue.css'),/\.queue \.button:disabled \{ pointer-events: none; \}/));
test('early leaving: one box for the comparison shown, applied with the workers, grey with its reason',async()=>{
 const p=page({jobs:[{id:'b',name:'B'}]}),part=p.$('#queue-workers-part'),box=p.$('#queue-drop'),label=p.$('#queue-drop-part'),apply=p.$('#queue-workers-apply'),field=p.$('#queue-workers'),note=p.$('#queue-drop-note');
 const sent=()=>p.calls.filter(call=>['/api/queue/drop','/api/queue/workers'].includes(call[0])).map(call=>[call[0].split('/').pop(),call[1]]),drop=(on,refusal=null,planned=false)=>({drop:{on,refusal,planned}});
 label.dataset.tip='why';Object.assign(field,{checkValidity:()=>true});
 const tick=async on=>{box.checked=on;box.onchange({target:box});await settle();};
 p.server.set(playing('a',drop(false)),waiting('b',drop(false,'too few')));p.server.workers={number:4,now:4,changing:false,resizable:true};await p.run('readQueue()');
 assert.deepEqual([part.hidden,label.hidden,box.checked,box.disabled,label.title,box.title,p.$('#queue-drop-name').textContent,apply.disabled],[false,false,false,false,'why','','Name a',true]);
 // Ticked, it waits for Apply while the figures come in; the workers go along only if they were changed too.
 await tick(true);await p.run('readQueue()');assert.deepEqual([box.checked,apply.disabled,sent()],[true,false,[]]);
 p.server.rows[0].drop.on=true;apply.onclick();await settle();assert.deepEqual([sent(),box.checked,apply.disabled],[[['drop',{id:'a',on:true}]],true,true]);
 await tick(false);field.value='2';field.oninput();p.server.rows[0].drop.on=false;p.server.workers.number=2;apply.onclick();await settle();
 assert.deepEqual(sent().slice(1),[['workers',{workers:2}],['drop',{id:'a',on:false}]]);
 // Ticked and ticked back: nothing to apply.
 await tick(true);await tick(false);assert.equal(apply.disabled,true);
 // The comparison on the results page is the one meant; its reason is on the box alone.
 p.run("selectedJob={id:'b'}");await p.run('readQueue()');assert.deepEqual([box.disabled,box.title,label.title,p.$('#queue-drop-name').textContent],[true,'too few','','Name b']);
 // Nothing plays: no workers, but a paused comparison can still be switched. One alone needs no name.
 p.server.set(paused('a',drop(false)));p.server.workers={number:0,now:0,changing:false,resizable:false};await p.run('readQueue()');
 assert.deepEqual([part.hidden,p.$('#queue-workers-label').hidden,label.hidden,p.$('#queue-drop-name').textContent,apply.disabled],[false,true,false,'',true]);
 await tick(true);assert.equal(apply.disabled,false);apply.onclick();await settle();assert.deepEqual(sent().at(-1),['drop',{id:'a',on:true}]);
 // What switching does is said only where early leaving was not chosen from the start.
 assert.equal(note.hidden,false);p.server.set(playing('a',drop(true,'chosen at the start',true)));await p.run('readQueue()');assert.deepEqual([note.hidden,box.checked,box.disabled],[true,true,true]);
 // Other experiments have no such box; beside one, the comparison is the one meant.
 p.server.set(playing('a'),waiting('b',drop(false)));p.run("selectedJob={id:'a'}");await p.run('readQueue()');assert.deepEqual([label.hidden,p.$('#queue-drop-name').textContent],[false,'Name b']);
 p.server.set(playing('a'));p.server.workers={number:4,now:4,changing:false,resizable:true};await p.run('readQueue()');assert.deepEqual([part.hidden,label.hidden],[false,true]);
 p.server.rows=[];p.server.workers={number:0,now:0,changing:false,resizable:false};await p.run('readQueue()');assert.equal(part.hidden,true);
});
test('after opening, the queue shows before the rest is loaded and follows nothing until then',async()=>{
 const p=page();p.server.held=true;p.server.set(waiting('a'),paused('b'));
 // Opened as the page itself does it.
 p.run('window.addEventListener=(event,call)=>{window.opened=call}');p.run(app.slice(app.lastIndexOf('window.addEventListener')));const boot=p.run('window.opened()');await settle();
 assert.equal(summary(p),'等待 1 项（队列已停止） · 已暂停 1 项');assert.equal(p.$('#queue-hold').textContent,'开始队列');
 assert.deepEqual(p.calls.map(call=>call[0]),['/api/queue']);
 p.run('started()');await boot;await settle();assert.equal(p.run('activeJob'),null);assert.ok(!p.calls.some(call=>call[1])); // and starts nothing
});
