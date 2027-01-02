// The bottom bar and the results page of an experiment that can be paused and resumed.
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const ui=path.join(__dirname,'../src/tactics_ui'),read=file=>fs.readFileSync(path.join(ui,file),'utf8'),app=read('app.js');
const part=(text,start,end)=>text.slice(text.indexOf(start),text.indexOf(end,text.indexOf(start)));
const messages=vm.createContext({window:{}});for(const file of ['i18n-messages.js','i18n-en.js'])vm.runInContext(read(file),messages);
function page(jobs=[]){
 const elements={},calls=[],toasts=[],replies={};
 const $=id=>elements[id]??={hidden:false,disabled:false,textContent:'',style:{},dataset:{},value:'6'};
 const c=vm.createContext({$,calls,toasts,replies,setTimeout:()=>1,clearTimeout(){},toast:text=>toasts.push(text),render(){},drawQueue(){},showActionError(){},
  FM27I18n:{label:name=>name},variantLabel:v=>v,jobProgress:j=>`${j.completed} / ${j.total}`,
  api:async(url,data)=>{calls.push([url,data&&{...data}]);const reply=replies[url.split('?')[0]];if(reply instanceof Error)throw reply;return structuredClone(reply)}});
 vm.runInContext(`let view='tactics',activeJob=null,selectedJob={id:'other'},history=${JSON.stringify(jobs)},pollTimer,polledJob,loadingJob=null;`
  +part(app,'async function startedExperiment','// Large experiments')+part(app,'// The bottom bar shows','async function boot')+part(app,"$('#run').onclick","$('#export').onclick"),Object.assign(c,{run(){}}));
 const bar=()=>({state:$('.runbar').dataset.state,label:$('#run-label').textContent,pause:!$('#pause').hidden&&$('#pause').style.visibility!=='hidden'?$('#pause').textContent:null,
  ready:!$('#pause').disabled,cancel:!$('#cancel').hidden,run:!$('#run').disabled});
 return {$,calls,toasts,replies,bar,run:code=>vm.runInContext(code,c)};
}
const job=(id,status,more={})=>({id,name:'Name '+id,status,completed:60,total:400,finished:1,runs:[],...more});

test('pause is offered while matches are played, and the same button resumes',async()=>{
 const p=page();p.run("activeJob='a'");
 p.replies['/api/jobs/a']=job('a','queued');await p.run('poll()');
 assert.deepEqual(p.bar(),{state:'queued',label:'正在模拟 60 / 400',pause:null,ready:true,cancel:true,run:true});
 assert.equal(p.$('#pause').hidden,false); // its place is kept
 p.replies['/api/jobs/a']=job('a','running',{pausable:true});await p.run('poll()');
 assert.equal(p.bar().pause,'暂停');
 p.replies['/api/pause']={accepted:true};await p.$('#pause').onclick();
 assert.deepEqual([p.bar().ready,p.bar().label],[false,'正在暂停…']); // at once, before the run has paused
 await p.run('poll()');assert.deepEqual([p.bar().ready,p.bar().cancel],[false,true]); // still stopping; cancel stays possible
 p.replies['/api/jobs/a']=job('a','paused',{pausable:true});await p.run('poll()');
 assert.deepEqual(p.bar(),{state:'paused',label:'已暂停 60 / 400',pause:'继续',ready:true,cancel:true,run:true});
 assert.equal(p.run('activeJob'),null);assert.equal(p.run('selectedJob.id'),'other');
 p.replies['/api/resume']={id:'a'};p.replies['/api/jobs/a']=job('a','running',{pausable:true});await p.$('#pause').onclick();
 assert.equal(JSON.stringify(p.calls.find(call=>call[0]==='/api/resume')[1]),'{"id":"a","workers":6}');
 assert.deepEqual([p.bar().state,p.bar().pause,p.bar().ready],['running','暂停',true]);
});
test('a kind that cannot be resumed offers no pause',async()=>{
 const p=page();p.run("activeJob='a'");p.replies['/api/jobs/a']=job('a','running',{pausable:false});await p.run('poll()');
 assert.deepEqual([p.$('#pause').hidden,p.bar().cancel],[true,true]);
});
test('after a restart the experiment paused last is offered, and another run does not lose it',async()=>{
 const p=page([job('new','complete',{finished:9}),job('b','paused',{finished:5}),job('a','paused',{finished:7})]);
 p.run('showRunbar()');
 assert.deepEqual([p.bar().label,p.bar().pause,p.$('#run-label').title],['已暂停 60 / 400','继续','Name a']);
 p.replies['/api/resume']=Error('已有比赛运行中');await p.$('#pause').onclick();
 assert.deepEqual([p.toasts.at(-1),p.bar().ready],['已有比赛运行中',true]);
 p.run("activeJob='c'");p.replies['/api/jobs/c']=job('c','running',{pausable:true,completed:3});await p.run('poll()');
 assert.deepEqual([p.bar().label,p.bar().pause],['正在模拟 3 / 400','暂停']);
 p.replies['/api/jobs/c']=job('c','complete',{completed:400});await p.run('poll()');
 assert.deepEqual([p.bar().label,p.bar().pause],['已暂停 60 / 400','继续']);
 // Cancelled for good, the one paused before it is offered.
 p.replies['/api/cancel']={accepted:true};p.replies['/api/jobs/a']=job('a','cancelled');await p.$('#cancel').onclick();
 assert.deepEqual([p.$('#run-label').title,p.toasts.at(-1)],['Name b','实验已取消']);
 p.replies['/api/jobs/b']=job('b','cancelled');await p.$('#cancel').onclick();
 assert.deepEqual(p.bar(),{state:'cancelled',label:'实验已取消',pause:null,ready:true,cancel:false,run:true});
});
test('cancel says at once that the run is stopping',async()=>{
 const p=page();p.run("activeJob='a'");p.replies['/api/jobs/a']=job('a','running',{pausable:true});await p.run('poll()');
 p.replies['/api/cancel']={accepted:true};const asked=p.$('#cancel').onclick();
 assert.equal(p.bar().label,'正在停止…');await asked;
 assert.deepEqual([p.bar().label,p.$('#run-speed').textContent,p.$('#cancel').disabled,p.bar().ready],['正在停止…','',true,false]);
 p.replies['/api/jobs/a']=job('a','cancelled');await p.run('poll()');
 assert.deepEqual([p.bar().label,p.$('#cancel').disabled],['实验已取消',false]);
});
test('nothing paused leaves the bar ready',()=>{
 const p=page([job('a','complete')]);p.run('showRunbar()');
 assert.deepEqual(p.bar(),{state:'',label:'就绪',pause:null,ready:true,cancel:false,run:true});
});
test('resuming shows from the click on, then how far the check is, until matches are played again',async()=>{
 const p=page([job('a','paused')]);p.run('showRunbar()');
 let answer;p.run('const real=api;api=async(url,data)=>url==="/api/resume"?new Promise((done,fail)=>globalThis.answer={done,fail}):real(url,data)');
 const clicked=p.$('#pause').onclick();
 assert.deepEqual([p.bar().label,p.bar().ready],['正在继续：正在读取已完成的比赛',false]);
 p.replies['/api/jobs/a']=job('a','queued',{resuming:{done:200,total:3860}});p.run('answer.done({id:"a"})');await clicked;
 assert.equal(p.bar().label,'正在核对已完成比赛：200 / 3,860');
 // What the run does before its first match is said as well.
 p.replies['/api/jobs/a']=job('a','running',{resuming:null,active:[],stage:'正在选择下一轮的战术',pausable:true});await p.run('poll()');
 assert.deepEqual([p.bar().label,p.$('#run-detail').textContent],['正在模拟 60 / 400','正在选择下一轮的战术']);
 p.replies['/api/jobs/a']=job('a','running',{resuming:null,active:[{seed:1}],stage:'x',pausable:true});await p.run('poll()');
 assert.equal(p.$('#run-detail').textContent,'');
 // Refused: the reason is said and the button works again.
 p.replies['/api/jobs/a']=job('a','paused');await p.run('poll()');
 const again=p.$('#pause').onclick();p.run('answer.fail(Error("changed"))');await again;
 assert.deepEqual([p.bar().label,p.bar().ready,p.toasts.at(-1)],['已暂停 60 / 400',true,'changed']);
});
test('the results page says paused and offers to resume, also when only the check is left',()=>{
 const c=vm.createContext({barJob:null,stopping:null,pausing:null,resumeNote:()=>'',runSpeed:()=>'',isTacticComparison:()=>false,resultsView:()=>'',bind(){},isComparison:()=>false,jobProgress:()=>'',unknownDuty:()=>'',scenarioLabel:String,matchTactics:()=>[],esc:String});
 vm.runInContext('let selectedJob;'+part(read('batch.js'),'const formatDuration','bind=function'),c);
 const view=j=>vm.runInContext(`selectedJob=${JSON.stringify({batch_schema:1,elapsed_seconds:5,...j})};resultsView()`,c);
 for(const completed of [60,400])assert.match(view(job('a','paused',{completed})),/实验已暂停.*id="batch-resume"/s);
 assert.doesNotMatch(view(job('a','cancelled',{completed:400})),/batch-resume/);
 // The bar offers it for the experiment paused last, and so does not need it twice.
 c.barJob={id:'a'};assert.doesNotMatch(view(job('a','paused')),/batch-resume/);
 // Asked to stop, it no longer says that it is running.
 c.stopping='a';assert.match(view(job('a','running')),/正在停止…/);
});
test('the results page names what resuming is busy with',()=>{
 const c=vm.createContext({barJob:null,stopping:null,pausing:null,resumeNote:j=>j.resuming?'NOTE':'',runSpeed:()=>'',isTacticComparison:()=>false,resultsView:()=>'',bind(){},isComparison:()=>false,jobProgress:()=>'',unknownDuty:()=>'',scenarioLabel:String,matchTactics:()=>[],esc:String});
 vm.runInContext('let selectedJob;'+part(read('batch.js'),'const formatDuration','bind=function'),c);
 const view=j=>vm.runInContext(`selectedJob=${JSON.stringify({batch_schema:1,elapsed_seconds:5,tactical_report:{},...j})};resultsView()`,c);
 assert.match(view(job('a','paused',{resuming:{}})),/正在继续<.*data-starts disabled>.*NOTE/s);
 assert.match(view(job('a','running',{stage:'正在选择下一轮的战术'})),/正在比赛<.*notice">正在选择下一轮的战术/s);
 assert.doesNotMatch(view(job('a','running',{stage:'正在选择下一轮的战术',active:[{seed:1,variant:'B'}]})),/正在选择/);
});
test('the English texts',()=>{
 const {FM27EnglishMessages:whole,FM27English:words}=messages.window;
 const text=key=>whole[key]??Object.values(messages.window).find(table=>table?.[key])?.[key];
 assert.deepEqual(['暂停','继续','已暂停','实验已暂停','正在暂停…','已暂停 {} / 约 {}'].map(text),['Pause','Resume','Paused','Experiment paused','Pausing…','Paused {} of about {}']);
});
test('the bar shows the speed and the time left while matches are played',async()=>{
 const p=page(),speed=()=>p.$('#run-speed').textContent;p.run("activeJob='a'");
 const show=async(status,more)=>{p.replies['/api/jobs/a']=job('a',status,more);await p.run("activeJob='a';poll()");return speed()};
 assert.equal(await show('running',{matches_per_minute:0,eta_seconds:null}),'');
 assert.equal(await show('running',{matches_per_minute:182.6,eta_seconds:1985}),'183 场/分钟 · 预计剩余 34 分钟');
 assert.equal(await show('running',{matches_per_minute:1300,eta_seconds:8000}),'1,300 场/分钟 · 预计剩余 2 小时 14 分钟');
 assert.equal(await show('running',{matches_per_minute:300,eta_seconds:3600}),'300 场/分钟 · 预计剩余 1 小时 0 分钟');
 // The proof of a tactic search may end before the last match: the time is the most it can take.
 assert.equal(await show('running',{matches_per_minute:300,eta_seconds:600,open_total:true}),'300 场/分钟 · 最多还剩 10 分钟');
 assert.equal(await show('running',{matches_per_minute:300,eta_seconds:8000,open_total:true}),'300 场/分钟 · 最多还剩 2 小时 14 分钟');
 assert.equal(await show('running',{matches_per_minute:300,preparing:true}),'');
 for(const status of ['paused','complete'])assert.equal(await show(status,{matches_per_minute:300,eta_seconds:60}),'');
 for(const text of ['{} 场/分钟 · 预计剩余 {} 分钟','{} 场/分钟 · 预计剩余 {} 小时 {} 分钟','{} 场/分钟 · 最多还剩 {} 分钟','{} 场/分钟 · 最多还剩 {} 小时 {} 分钟'])assert.ok(read('i18n-messages.js').includes(JSON.stringify(text)+': "'));
});
