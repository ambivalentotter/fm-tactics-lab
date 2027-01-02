// A menu stays open while live reports come in; the newest one is drawn once it closes.
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const ui=path.join(__dirname,'../src/tactics_ui'),read=name=>fs.readFileSync(path.join(ui,name),'utf8');
function page(){
 const body={matches:()=>false},timers=[];
 const c=vm.createContext({timers,setTimeout:call=>timers.push(call),CSS:{escape:String},console});
 // Drawing puts new elements in place of the old ones, and the browser then closes the menu.
 const select=()=>({open:false,attributes:[{name:'data-compare-reference',value:''}],matches:query=>query==='#workspace select',focus(){c.document.activeElement=this;}});
 c.select=select;
 c.document={activeElement:body,body,querySelector(query){return query==='#workspace select:open'?(c.menu.open?c.menu:null):query.startsWith('#workspace select[data-compare-reference')?c.menu:null;}};
 vm.runInContext(`var menu=select(),report=0,shown=0,reference='',drawn='';
  function put(name){menu=select();document.activeElement=document.body;shown=report;drawn+=name;}
  function render(){put('p');}function compareRedraw(focus){put('c');if(focus)menu.focus();}function combinedDraw(){put('r');}
  function live(){report++;render();}
  function choose(value){menu.open=false;reference=value;compareRedraw('[data-compare-reference]');}`+read('menu-hold.js'),c);
 return {c,run:code=>vm.runInContext(code,c),open(){c.menu.open=true;c.document.activeElement=c.menu;},tick(){const now=timers.splice(0);now.forEach(call=>call());return now.length;}};
}
test('two reports leave an open menu alone; the choice holds and the newest report shows',()=>{
 const p=page(),menu=p.c.menu;p.open();
 p.run('live();live()');assert.equal(p.c.menu,menu);assert.equal(p.c.shown,0);
 p.tick();assert.equal(p.c.menu,menu,'still open');
 p.run("choose('2')");assert.equal(p.c.reference,'2');assert.equal(p.c.shown,2,'the choice draws at once');
 p.tick();assert.equal(p.c.shown,2);assert.equal(p.c.document.activeElement,p.c.menu,'the keyboard stays on the menu');
 p.run('live()');assert.equal(p.c.shown,3,'the focus alone holds nothing up');assert.equal(p.tick(),0);
});
test('a menu left without a choice lets the newest report in, and later ones at once',()=>{
 const p=page(),menu=p.c.menu;p.open();p.run('live();compareRedraw();live()');assert.equal(p.c.menu,menu);
 menu.open=false;p.tick();assert.equal(p.c.shown,2);assert.equal(p.c.drawn,'p','the page is drawn once');
 p.run('live()');assert.equal(p.c.shown,3);assert.equal(p.tick(),0);
});
test('the comparison and the tactic record wait by themselves too',()=>{
 const p=page(),menu=p.c.menu;p.open();p.run('report++;compareRedraw();combinedDraw()');assert.equal(p.c.menu,menu);
 menu.open=false;p.tick();assert.equal(p.c.drawn,'cr');
});
test('without a menu, and in a browser that cannot tell, drawing goes on as before',()=>{
 const p=page();p.run('live()');assert.equal(p.c.shown,1);
 p.c.document.querySelector=()=>{throw Error('not a valid selector');};p.run('live()');assert.equal(p.c.shown,2);
});
test('it is loaded after everything that draws the results',()=>{
 const files=[...read('index.html').matchAll(/<script[^>]* src="\/([^"]+)"/g)].map(match=>match[1]);
 assert.equal(files.at(-1),'menu-hold.js');
});
