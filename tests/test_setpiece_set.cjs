// All set pieces from one file: a summary first, then one step, one undo, and nothing changed after a failure.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../src/tactics_ui/setpieces.js'),'utf8');
const types=Array.from({length:10},(_,id)=>({id,label:'Type '+id}));
const team=name=>({name,takers:{corners:[4]},setpieces:{throw_styles:[1,0,1],role_priorities:{4:[2]},routines:Object.fromEntries(types.map(t=>[t.id,[{name:name+' '+t.id}]]))}});
const plain=value=>JSON.parse(JSON.stringify(value));
function board(answer){
 const shown={toasts:[],saved:0,drawn:0,dialogs:[],downloads:[]},calls=[];
 const makeDialog=()=>{
  const dialog={open:false,returnValue:'',buttons:[],attributes:{},setAttribute(k,v){this.attributes[k]=v;},remove(){this.removed=true;},
   set innerHTML(html){this.html=html;this.buttons=[...html.matchAll(/<button[^>]*value="(\w+)"/g)].map(m=>({value:m[1]}));},
   querySelectorAll(){return this.buttons;},showModal(){this.open=true;},close(value){if(!this.open)return;this.open=false;if(value!==undefined)this.returnValue=value;this.onclose();},
   press(value){this.buttons.find(b=>b.value===value).onclick();}};
  shown.dialogs.push(dialog);return dialog;
 };
 const context=vm.createContext({state:{teams:[team('Home'),team('Away')]},side:1,view:'setpieces',catalog:{setpieces:{types,categories:[],allowed:{}}},defaults:{},window:{FM27I18n:{translate:text=>text+' (en)'}},
  clone:structuredClone,btoa,esc:text=>String(text).replaceAll('<','&lt;'),$:()=>null,$$:()=>[],bind(){},setPiecesView:()=>'',toolbar:()=>'',
  document:{createElement:makeDialog,body:{append(){}}},toast:text=>shown.toasts.push(text),save:()=>shown.saved++,render:()=>shown.drawn++,
  downloadBinary:result=>shown.downloads.push(result),api:async(url,data)=>{calls.push([url,plain(data)]);const value=await answer(data,context);if(value instanceof Error)throw value;return value;}});
 vm.runInContext('const team=()=>state.teams[side];'+source,context);
 const run=code=>vm.runInContext(code,context),file=(size=3)=>({name:'set.fmf',size,arrayBuffer:async()=>new ArrayBuffer(size)});
 const start=async(size)=>{const done=run('importSetPieceSet')(file(size));for(let i=0;i<20;i++)await null;await new Promise(setImmediate);return {done,dialog:shown.dialogs.at(-1)};};
 return {context,shown,calls,run,start,teams:()=>plain(context.state.teams)};
}
const result=()=>({routines:{5:[{name:'Near'},{name:'<b>Far</b>'}],9:[{name:'Long'}]},missing:[0,1,2,3,4,6,7],
 types:[{type:5,before:['Away 5'],after:['Near','<b>Far</b>'],same:false},{type:8,before:['Away 8'],after:['Away 8'],same:true},{type:9,before:['Away 9'],after:['Long'],same:false}]});
(async()=>{
 let page=board(result),before=page.teams(),{done,dialog}=await page.start();
 // The summary comes first: what is replaced, what is the same and what the file does not have.
 assert.deepEqual(page.calls.map(c=>[c[0],c[1].side,c[1].file_base64]),[['/api/setpieces/read',1,'AAAA']]);
 assert.deepEqual(page.teams(),before);assert.equal(page.shown.saved,0);
 assert.match(dialog.html,/Type 5<\/td><td>Away 5<\/td><td>Near<br>&lt;b>Far/);
 assert.match(dialog.html,/与当前相同：Type 8</);
 assert.match(dialog.html,/文件中没有，保持不变：Type 0、Type 1、Type 2、Type 3、Type 4、Type 6、Type 7</);
 dialog.press('apply');await done;
 const expected=structuredClone(before);Object.assign(expected[1].setpieces.routines,result().routines);
 assert.deepEqual(page.teams(),expected);assert.equal(page.shown.saved,1);assert.equal(dialog.removed,true);
 // One step brings everything back, for this team only.
 page.run('side=0');assert.doesNotMatch(page.run('spSetActions()'),/sp-set-undo/);page.run('undoSetPieceSet()');assert.deepEqual(page.teams(),expected);
 page.run('side=1');assert.match(page.run('spSetActions()'),/sp-set-undo/);
 page.run('undoSetPieceSet()');assert.deepEqual(page.teams(),before);
 assert.doesNotMatch(page.run('spSetActions()'),/sp-set-undo/);page.run('undoSetPieceSet()');assert.equal(page.shown.saved,2);
 // Another team in the same place is not given the old routines.
 ({done,dialog}=await page.start());dialog.press('apply');await done;
 page.context.state.teams[1]=team('Other');assert.doesNotMatch(page.run('spSetActions()'),/sp-set-undo/);
 // No, a closed window and a failure change nothing.
 for(const [answer,act,text] of [[result,d=>d.press('cancel'),/全部替换/],[result,d=>d.close(),/全部替换/],[()=>Error('file is <damaged>'),d=>d.press('cancel'),/未导入.*file is &lt;damaged>/]]){
  page=board(answer);before=page.teams();({done,dialog}=await page.start());assert.match(dialog.html,text);
  act(dialog);await done;assert.deepEqual(page.teams(),before);assert.equal(page.shown.saved,0);
 }
 page=board(result);({done,dialog}=await page.start(5*1024*1024));assert.match(dialog.html,/套路文件过大/);assert.equal(page.calls.length,0);dialog.press('cancel');await done;
 // Cancelled while the game still reads: the late answer does nothing.
 let release;page=board(()=>new Promise(resolve=>release=()=>resolve(result())));before=page.teams();
 ({done,dialog}=await page.start());assert.match(dialog.html,/正在读取文件/);dialog.press('cancel');release();await done;
 assert.deepEqual(page.teams(),before);assert.equal(page.shown.dialogs.length,1);
 // A team that changed in the meantime is left alone.
 page=board(result);({done,dialog}=await page.start());page.context.state.teams[1]=team('Other');before=page.teams();
 dialog.press('apply');await done;assert.deepEqual(page.teams(),before);assert.match(page.shown.toasts[0],/已变化/);
 // The same file again has nothing to replace.
 page=board(()=>({routines:{},missing:[],types:types.map(t=>({type:t.id,before:['a'],after:['a'],same:true}))}));
 ({done,dialog}=await page.start());assert.match(dialog.html,/无需更改/);assert.deepEqual(dialog.buttons.map(b=>b.value),['cancel']);dialog.press('cancel');await done;
 // Export.
 const button={};page=board(()=>({filename:'x.fmf',report:{notice:'ok'}}));await page.run('exportSetPieceSet')(button);
 assert.equal(page.calls[0][0],'/api/setpieces/export');assert.equal(page.calls[0][1].name,'Away (en)');assert.equal(page.shown.downloads[0].filename,'x.fmf');assert.equal(button.disabled,false);
 console.log('OK');
})().catch(error=>{console.error(error);process.exit(1);});
