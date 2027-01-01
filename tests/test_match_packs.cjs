// The card that compresses the logs of finished experiments: progress, stop, result, and what was left alone.
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const read=file=>fs.readFileSync(path.join(__dirname,'../src/tactics_ui',file),'utf8');
async function page(answers){
 const calls=[],elements={},timers=[];let ready;
 const element=tag=>({tag,textContent:'',hidden:false,disabled:false,setAttribute(){},children:[],
  appendChild(child){this.children.push(child);setTimeout(()=>child.id&&(elements[child.id]=child));return child;}});
 const card=element('details');
 const context={document:{querySelector:selector=>selector==='#data-settings details'?card:null,createElement:element},
  window:{addEventListener:(name,run)=>ready=run},setTimeout:run=>{timers.push(run);return timers.length;},clearTimeout(){},
  editorRequest:async(target,data)=>{calls.push([target,data]);const answer=answers.shift();if(answer instanceof Error)throw answer;return {report:answer};}};
 vm.runInNewContext(read('match-packs.js'),context);
 ready();
 const settle=()=>new Promise(resolve=>setTimeout(resolve,5));
 await settle();
 return {calls,elements,settle,next:async()=>{timers.pop()();await settle();}};
}
const report=(more={})=>({active:true,done:1,total:3,files:10,saved:12345678,problems:[],...more});

test('starting, following and stopping',async()=>{
 const {calls,elements,settle,next}=await page([null,report({done:0,saved:0}),report(),report({waiting:true}),report({active:false,cancelled:true}),report({active:false,cancelled:true})]);
 const start=elements['pack-logs'],stop=elements['pack-logs-stop'],status=elements['pack-logs-status'];
 assert.equal(start.disabled,false);assert.equal(stop.hidden,true);assert.equal(status.textContent,'');
 start.onclick();await settle();
 assert.equal(JSON.stringify(calls.slice(1)),JSON.stringify([['/api/match-packs/start',{}],['/api/match-packs',undefined]]));
 assert.equal(start.disabled,true);assert.equal(stop.hidden,false);
 assert.equal(status.textContent,'正在压缩：已处理 1 / 3 个实验，节省 12.3 MB');
 await next();assert.equal(status.textContent,'等待比赛结束后继续压缩');
 stop.onclick();await settle();
 assert.equal(JSON.stringify(calls.at(-2)),JSON.stringify(['/api/match-packs/cancel',{}]));
 assert.equal(start.disabled,false);assert.equal(stop.hidden,true);
 assert.equal(status.textContent,'已压缩 10 个文件，节省 12.3 MB');
});

test('what was left alone is said, and an error lets the user try again',async()=>{
 let {elements}=await page([report({active:false,problems:['a','b']})]);
 assert.match(elements['pack-logs-status'].textContent,/^已压缩 10 个文件，节省 12\.3 MB；2 个文件或实验未能压缩，已保持原样/);
 ({elements}=await page([report({active:false,files:0,saved:0})]));
 assert.equal(elements['pack-logs-status'].textContent,'没有需要压缩的日志');
 ({elements}=await page([new Error('no answer')]));
 assert.equal(elements['pack-logs-status'].textContent,'no answer');assert.equal(elements['pack-logs'].disabled,false);
});

test('every text has an English message',()=>{
 const context=vm.createContext({window:{}});vm.runInContext(read('i18n-messages.js'),context);
 const messages=context.window.FM27EnglishMessages;
 for(const [,text] of read('match-packs.js').matchAll(/['`]([^'`]*[\u3400-\u9fff][^'`]*)['`]/g)){
  const key=text.replace(/\$\{[^}]*\}/g,'{}');assert.ok(Object.hasOwn(messages,key),key);
 }
});
