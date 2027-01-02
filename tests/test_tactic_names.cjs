// The words that the page adds to the names of tactics: language, tooltip, escaping, and reading them again while the server reads.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../src/tactics_ui/tactic-names.js'),'utf8');
const esc=value=>String(value).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
const answers=[],timers=[],drawn=[];let asked=0;
const c=vm.createContext({esc,FM27I18n:{language:'en'},history:[{id:'j',status:'running'}],view:'results',document:{querySelector:()=>c.dialog??null,activeElement:null},
 render(){drawn.push(1);},setTimeout:run=>timers.push(run),api:async url=>{assert.equal(url,'/api/tactic-names');asked++;return answers.shift();}});
vm.runInContext(source,c);
const settle=()=>new Promise(resolve=>setImmediate(resolve));
const label={name:'Press <1>',en:'much wider +1',zh:'更宽 +1',en_full:'much wider, higher tempo',zh_full:'更宽，更快',also:{Mine:{en:'4-4-2',zh:'4-4-2',en_full:'4-4-2',zh_full:'4-4-2'}}};
const names=(text)=>vm.runInContext(text,Object.assign(c,{label}));
(async()=>{
assert.equal(names("tacticFullName('Press <1>',label)"),'Press <1> · much wider +1');
assert.equal(names("tacticFullName('Mine',label)"),'Mine · 4-4-2');
// Without a label, or under a name that the label does not know, the name stays as it is.
assert.equal(names("tacticFullName('Press',null)"),'Press');assert.equal(names("tacticFullName('Other',label)"),'Other');
const html=names("tacticNameHtml('Press <1>',label)");
assert.match(html,/translate="no"/);assert.match(html,/title="Press &lt;1&gt; · much wider, higher tempo"/);assert.doesNotMatch(html,/<1>/);
c.FM27I18n.language='zh-CN';assert.equal(names("tacticFullName('Press <1>',label,true)"),'Press <1> · 更宽，更快');
// Labels that arrive draw the page once more; while the server still reads, the page asks again; then it is quiet.
answers.push({labels:{k:label},jobs:{j:{A:'k'}},more:true},{labels:{k:label,l:label},jobs:{j:{A:'k'}},more:false});
c.render();await settle();
assert.equal(names("tacticLabelOf({id:'j'},'A')"),label);assert.equal(names("tacticLabelOf({id:'x'},'A')"),null);
assert.equal(drawn.length,2);assert.equal(timers.length,1);
await settle();timers.shift()();await settle();await settle();
assert.equal(drawn.length,3);c.render();await settle();assert.equal(asked,2);
// Never under an open window.
c.history[0].status='complete';c.dialog={};answers.push({labels:{},jobs:{},more:false});
const before=drawn.length;c.render();await settle();assert.equal(drawn.length,before+1);
console.log('Names of tactics on the page verified');
})().catch(error=>{console.error(error);process.exit(1);});
