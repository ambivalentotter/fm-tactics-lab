// The line about the game engine: while it is checked, and when the check was not finished.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const ui=path.join(__dirname,'../src/tactics_ui'),source=fs.readFileSync(path.join(ui,'engine-settings.js'),'utf8'),html=fs.readFileSync(path.join(ui,'index.html'),'utf8');
(async()=>{
 const elements={},timers=[],calls=[],catalog={rules:'old'};let start,status={engine_compatibility:{can_simulate:false,reason:'checking',message:'正在检查比赛引擎'}};
 const element=id=>elements[id]??={hidden:true,disabled:false,textContent:'',value:'',scrollIntoView(){}};
 const context=vm.createContext({window:{addEventListener:(_,action)=>start=action,FM27I18n:{catalogue:value=>value}},document:{querySelector:element},localStorage:{},desktopInvoke:null,catalog,
  setTimeout:(action,wait)=>timers.push([action,wait]),api:async(url,body)=>{calls.push([url,body]);return url==='/api/status'||url==='/api/engine/select'?structuredClone(status):url==='/api/catalog'?{rules:'new'}:{path:'D:\\Data'};}});
 vm.runInContext(source,context);await start();
 const shown=()=>({section:!element('#engine-settings').hidden,line:element('#engine-note').hidden?'':element('#engine-note-text').textContent,again:!element('#engine-again').hidden,rest:!element('#engine-details').hidden,folders:!element('#data-settings').hidden});
 const next=async()=>{const [action]=timers.shift();await action();};
 // One line, nothing to do, and the page looks again by itself.
 assert.deepEqual(shown(),{section:true,line:'正在检查比赛引擎',again:false,rest:false,folders:false});
 await next();assert.equal(shown().line,'正在检查比赛引擎');assert.equal(timers.length,1);assert.equal(catalog.rules,'old');
 status={engine_compatibility:{can_simulate:true,compatible:true,message:'ok'}};await next();
 assert.deepEqual(shown(),{section:false,line:'',again:false,rest:true,folders:false});assert.equal(timers.length,0);assert.equal(catalog.rules,'new');
 // Not finished in time: what happened, a button, and the raw text folded away.
 status={engine_compatibility:{can_simulate:false,reason:'check_timed_out',message:'仍未完成',diagnostic_error:'--check-image',selected_game_root:'D:\\Game'}};
 context.showEngineStatus(status);
 assert.deepEqual(shown(),{section:true,line:'仍未完成',again:true,rest:false,folders:false});
 assert.match(html,/<details id="engine-raw"><summary>诊断信息<\/summary><pre id="engine-diagnostics">/);
 status={engine_compatibility:{can_simulate:false,reason:'checking',message:'正在检查比赛引擎'}};
 await element('#engine-again').onclick();
 assert.deepEqual(JSON.parse(JSON.stringify(calls.findLast(call=>call[0]==='/api/engine/select'))),['/api/engine/select',{path:'D:\\Game'}]);assert.deepEqual([shown().line,shown().again,timers.length],['正在检查比赛引擎',false,1]);
 // A real fault looks as before: the folder, the message and the button to choose another one.
 status={engine_compatibility:{can_simulate:false,reason:'missing_resources',message:'缺少'}};await next();
 assert.deepEqual(shown(),{section:true,line:'',again:false,rest:true,folders:true});assert.equal(element('#engine-details').open,true);
 console.log('Engine notice verified');
})().catch(error=>{console.error(error);process.exitCode=1;});
