// The results page's tactic and opponent filters, on a made-up index.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../src/tactics_ui/result-filters.js'),'utf8');
const c=vm.createContext({history:[{id:'a'},{id:'b'},{id:'c'}],view:'results',combined:{shown:false},esc:String,FM27I18n:{label:x=>x,translate:x=>x},bind:()=>{},resultsView:()=>'<div>page</div>',$$:()=>[],$:()=>null});
vm.runInContext(source+';globalThis.state=resultFilters',c);
c.state.index={a:{tactics:[['one','Press']],opponents:['United']},b:{tactics:[['two','Press'],['','Block']],opponents:['City']}};
const shown=()=>c.history.filter(c.resultExperimentShown).map(job=>job.id).join();
assert.equal(shown(),'a,b,c');
assert.match(c.resultsView(),/<div>page<\/div>/);assert.doesNotMatch(c.resultsView(),/清除筛选/);
// One name for two different tactics is numbered.
const labels=c.resultFilterChoices().tactics.map(item=>item.label).join();
assert.equal(labels,'Block,Press #1,Press #2');
c.state.tactics=[{id:'one',name:'Press',label:'Press #1'}];assert.equal(shown(),'a');
c.state.tactics=[{id:'',name:'Block',label:'Block'}];assert.equal(shown(),'b');
c.state.tactics=[{id:'one',name:'Press',label:'Press #1'},{id:'two',name:'Press',label:'Press #2'}];assert.equal(shown(),'a,b');
c.state.opponents=[{name:'City',label:'City'}];assert.equal(shown(),'b');
assert.match(c.resultsView(),/已隐藏 2 个实验/);assert.match(c.resultsView(),/清除筛选/);
assert.doesNotMatch(c.resultsView(),/NaN|undefined|null/);
// The record of a tactic has choices of its own.
c.combined.shown=true;assert.equal(c.resultsView(),'<div>page</div>');
console.log('Result filters verified');
