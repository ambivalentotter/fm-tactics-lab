// The tactic and opponent filters in the list of experiments, on a made-up index.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),{tacticNames}=require('./page_stub.cjs');
const source=fs.readFileSync(path.join(__dirname,'../src/tactics_ui/result-filters.js'),'utf8');
const c=vm.createContext({history:[{id:'a'},{id:'b'},{id:'c'}],view:'results',combined:{shown:false},esc:String,FM27I18n:{language:'en',label:x=>x,translate:x=>x},bind:()=>{}});
vm.runInContext(tacticNames+source+';globalThis.state=resultFilters;globalThis.labelled=labels=>tacticNames.labels=labels',c);
c.state.index={a:{tactics:[['one','Press']],opponents:['United']},b:{tactics:[['two','Press'],['','Block']],opponents:['City']}};
const shown=()=>c.history.filter(c.resultExperimentShown).map(job=>job.id).join();
assert.equal(shown(),'a,b,c');
assert.doesNotMatch(c.resultFilterBar(),/清除筛选/);
// One name for two different tactics is numbered until the words that tell them apart are read.
const labels=c.resultFilterChoices().tactics.map(item=>item.label).join();
assert.equal(labels,'Block,Press #1,Press #2');
c.labelled({one:{name:'Press',en:''},two:{name:'Press',en:'much wider'}});
assert.equal(c.resultFilterChoices().tactics.map(item=>item.label).join(),'Block,Press · 最早的版本,Press · much wider');
c.labelled({});
c.state.tactics=[{id:'one',name:'Press',label:'Press #1'}];assert.equal(shown(),'a');
c.state.tactics=[{id:'',name:'Block',label:'Block'}];assert.equal(shown(),'b');
c.state.tactics=[{id:'one',name:'Press',label:'Press #1'},{id:'two',name:'Press',label:'Press #2'}];assert.equal(shown(),'a,b');
c.state.opponents=[{name:'City',label:'City'}];assert.equal(shown(),'b');
assert.match(c.resultFilterBar(),/已隐藏 2 个实验/);assert.match(c.resultFilterBar(),/清除筛选/);
assert.doesNotMatch(c.resultFilterBar(),/NaN|undefined|null/);
console.log('Result filters verified');
