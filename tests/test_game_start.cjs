// "Start Football Manager" in the bottom left corner: one place for every page, one short line for each step.
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const {Element}=require('./page_stub.cjs');
const ui=path.join(__dirname,'../src/tactics_ui'),source=fs.readFileSync(path.join(ui,'game-start.js'),'utf8');
const settle=async()=>{for(let i=0;i<20;i++)await new Promise(setImmediate);};
const idle={available:true,step:null,message:'',busy:false,offer:false};
async function page(state=idle,width=1280){
 const body=new Element('body');body.innerHTML='<aside class="rail"><nav></nav><div class="rail-bottom">native</div></aside><div class="run-main"></div>';
 body.querySelector('.run-main').after=node=>body.append(node);
 const calls=[],toasts=[],timers=[],server={state};let booted=0,queue=0;
 const c=vm.createContext({$:selector=>body.querySelector(selector),document:{createElement:tag=>new Element(tag)},window:{innerWidth:width},toast:text=>toasts.push(text),readQueue(){queue++;},
  setTimeout:(run,ms)=>timers.push({run,ms}),clearTimeout:id=>{if(id)timers[id-1].run=()=>{};},
  api:async url=>{calls.push(url);if(server.state instanceof Error)throw server.state;return structuredClone(server.state);},started(){booted++;}});
 vm.runInContext('async function boot(){started();}\n'+source,c);await vm.runInContext('boot()',c);await settle();
 return {$:selector=>body.querySelector(selector),calls,toasts,timers,server,booted:()=>booted,queue:()=>queue,next:async()=>{timers.at(-1).run();await settle();}};
}

test('the button stands below the side menu and the page starts as before',async()=>{
 const p=await page();
 assert.deepEqual(p.$('.rail').children.map(child=>child.className||child.tagName),['NAV','rail-foot']);
 assert.equal(p.$('.rail-foot').children.at(-1).id,'game-start-part');
 assert.equal(p.booted(),1);assert.deepEqual(p.calls,['/api/game']);
 assert.equal(p.$('#game-start-part').hidden,false);assert.equal(p.$('#game-hint').hidden,false);
 assert.equal(p.$('#game-start-line').hidden,true);assert.equal(p.$('#game-resume').hidden,true);
 assert.equal(p.timers.at(-1).ms,10000);
});

test('without the Steam engine there is neither a button nor a hint',async()=>{
 const p=await page({...idle,available:false});
 assert.equal(p.$('#game-start-part').hidden,true);assert.equal(p.$('#game-hint').hidden,true);
});

test('each step is said in one line, and the last one goes away',async()=>{
 const p=await page();
 p.server.state={...idle,step:'pausing',message:'one',busy:true};
 p.$('#game-start').click();await settle();
 assert.deepEqual(p.calls.slice(1),['/api/game/start']);
 assert.equal(p.$('#game-start-line').textContent,'one');assert.equal(p.$('#game-start').disabled,true);assert.equal(p.timers.at(-1).ms,700);
 p.server.state={...idle,step:'blocked',message:'two',busy:true,offer:true};await p.next();
 assert.equal(p.$('#game-start-line').textContent,'two');assert.equal(p.$('#game-resume').hidden,false);
 p.server.state={...idle,message:'three'};p.$('#game-resume').click();await settle();
 assert.equal(p.calls.at(-1),'/api/game/resume');
 assert.equal(p.$('#game-start-line').textContent,'three');assert.equal(p.$('#game-start').disabled,false);assert.equal(p.$('#game-resume').hidden,true);
 assert.equal(p.queue(),3);
 p.timers.find(timer=>timer.ms===20000).run();assert.equal(p.$('#game-start-line').hidden,true);
});

test('a page opened later does not repeat how the last start ended',async()=>{
 const p=await page({...idle,message:'old'});
 assert.equal(p.$('#game-start-line').hidden,true);
});

test('a narrow window shows the line as a passing message',async()=>{
 const p=await page(idle,800);
 p.server.state={...idle,message:'running'};p.$('#game-start').click();await settle();
 assert.deepEqual(p.toasts,['running']);
});

test('a refused request is shown and leaves the button usable',async()=>{
 const p=await page();
 p.server.state=new Error('refused');p.$('#game-start').click();await settle();
 assert.deepEqual(p.toasts,['refused']);assert.equal(p.$('#game-start').disabled,false);
});
