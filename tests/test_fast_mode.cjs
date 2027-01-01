// Three or more tactics always play in fast mode: the greyed-out box alone says why, and the own choice comes back.
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const ui=path.join(__dirname,'../src/tactics_ui'),read=name=>fs.readFileSync(path.join(ui,name),'utf8'),form=read('tactic-experiment.js');
test('the reason is a tooltip of the box, not of its name or the bar',()=>{
 const label={title:'只保存比分与球队统计'},box={checked:false,disabled:false,title:'',closest:()=>label,dispatchEvent(){}};let tests=2;
 const c=vm.createContext({$:()=>box,Event,playsList:()=>true,tacticsTaking:()=>Array(tests)});
 vm.runInContext(form.slice(form.indexOf('let fastModeOwn'),form.indexOf('// The ticked opponents in the scenario')),c);
 const now=()=>{c.showFastMode();return [box.checked,box.disabled,box.title,label.title];},own='只保存比分与球队统计';
 assert.deepEqual(now(),[false,false,'',own]);
 tests=3;assert.deepEqual(now(),[true,true,'三套或更多战术总是使用快速模式','']);
 tests=2;assert.deepEqual(now(),[false,false,'',own]);
 assert.match(read('i18n-messages.js'),/"三套或更多战术总是使用快速模式": "Three or more tactics always play in fast mode"/);
 assert.equal(fs.readdirSync(ui).filter(name=>name.endsWith('.js')&&name!=='i18n-messages.js'&&read(name).includes('三套或更多战术')).join(),'tactic-experiment.js');
});
