// Position + Role Lab: one role per place, suggested by the server and open to change.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const {test}=require('node:test');
const ui=path.join(__dirname,'../src/tactics_ui'),read=name=>fs.readFileSync(path.join(ui,name),'utf8');
if(!fs.existsSync(path.join(ui,'catalog.json'))){console.log('Skipped: needs the private inputs, see docs/DEVELOPMENT.md');process.exit(0);}
const catalog=JSON.parse(read('catalog.json'));
catalog.lab_targets={targets:[.05,.11],target:.11,confidences:[.9,.95],confidence:.95};
const attack=['GK','DL','DCL','DCR','DR','MCL','MCR','AML','AMC','AMR','ST'];
const roles={DMC:[{id:'DefensiveMidfielder',label:'D'},{id:'HalfBack',label:'H'}],ML:[{id:'Winger',label:'W'},{id:'WideMidfielder',label:'M'}]};
function open(saved){
 const sent=[],elements=new Map();
 const element=selector=>{
  if(!elements.has(selector))elements.set(selector,{selector,innerHTML:'',textContent:'',hidden:false,disabled:false,value:'',checked:false,options:[],dataset:{},
   contains:()=>false,checkValidity:()=>true,focus(){},querySelector:s=>element(s),
   querySelectorAll(wanted){
    if(this.drawn!==this.innerHTML){this.drawn=this.innerHTML;this.list=[
     ...[...this.innerHTML.matchAll(/data-lab-position="(\w+)"/g)].map(m=>({dataset:{labPosition:m[1]},setAttribute(){}})),
     ...[...this.innerHTML.matchAll(/<select data-role-for="(\w+)" value="(\w+)">/g)].map(m=>({dataset:{roleFor:m[1]},value:m[2]}))];}
    return this.list.filter(item=>wanted==='[data-role-for]'?item.dataset.roleFor:item.dataset.labPosition);}});
  return elements.get(selector);
 };
 const get=name=>element(`[data-lab-${name}]`);
 get('side').value='0';get('phase').value='0';get('slot').value='5';get('group').value='all';get('roles').value='one';get('plan').value='automatic';
 const dialog=Object.assign(element('dialog'),{setAttribute(){},remove(){},dispatchEvent(){},addEventListener(){}});
 const cells=attack.map(position=>({position}));
 const team={name:'A',players:attack.map((_,i)=>({name:'P'+i})),lineup:attack.map((_,i)=>i),phases:[cells,cells]};
 let extra;
 const context=vm.createContext({document:{addEventListener(){},createElement:()=>dialog,body:{append(){}},activeElement:null},
  saveMode:'',saveInfo:null,saveClub:null,saveLoaded:null,side:0,slot:5,phase:0,state:{teams:[team,team]},clone:value=>structuredClone(value),editableTeamSides:()=>[0,1],
  select:(options,value,attributes='')=>`<select ${attributes} value="${value}">`,esc:String,displayName:player=>player.name,catalog,labMatchupNames:{},
  desktopPositionNames:Object.fromEntries(catalog.positions.map(p=>[p.id,'名'+p.id])),$:()=>({value:'1',replaceChildren(){}}),clearTimeout(){},setTimeout:run=>run(),
  matchSpeed:()=>0,automaticPromise:()=>'',automaticEstimate:()=>'',bind(){},
  api:async(url,data)=>{
   sent.push(JSON.parse(JSON.stringify(data)));
   return {mode:data.plan==='automatic'?'direct':undefined,candidates:1,typical:500,maximum:900,...(data.target===.05?{problem:'差异 0.05 约需 120,000 场，超过十万场；最小可用差异为 0.11'}:{}),contexts:2,left_out:[],place_roles:data.place_roles==='all'?[]:data.positions.map(id=>({position:id,role:data.place_roles[id]||roles[id][0].id,guess:roles[id][0].id,reason:'强战术在此位置最常用的角色',roles:roles[id]}))};
  }});
 // The page's own helpers that this test does not look at, replaced after loading.
 context.labConditionsStub=()=>({payload:()=>({opponents:['current']}),problem:()=>'',redraw(){},opponentCount:()=>1,matchupCount:()=>1,squadNote:()=>'',squadSize:()=>11});
 context.labMemoryStub=(key,d,prefix,options)=>{extra=options.extra;return {restore(){if(saved)extra.load(structuredClone(saved),false);},reset(){}};};
 vm.runInContext('var activeJob,polledJob,selectedJob,view;'+read('tactical-analysis.js').split('const leftOutPosition')[0]
  +';labMemory=labMemoryStub;labConditions=labConditionsStub;labTabs=()=>"";bindLabTabs=()=>{};markLabTab=()=>{};openTacticalLab("position");',context);
 const settle=()=>new Promise(resolve=>setImmediate(resolve));
 return {get,sent,settle,settings:element('[data-sampling]'),form:element('form'),submit:element('[type=submit]'),
  tick:async id=>{get('pitch').querySelectorAll('[data-lab-position]').find(button=>button.dataset.labPosition===id).onclick();await settle();},
  menus:()=>get('role-list').querySelectorAll('[data-role-for]'),
  choose:async(id,role)=>{const menu=get('role-list').querySelectorAll('[data-role-for]').find(menu=>menu.dataset.roleFor===id);menu.value=role;menu.oninput();element('form').oninput({target:menu});await settle();},
  change:async(name,value)=>{get(name).value=value;element('form').oninput({target:get(name)});await settle();},
  saved:()=>JSON.parse(JSON.stringify(extra.save()))};
}
test('the suggested role is shown with its reason and can be changed and put back',async()=>{
 const p=open();await p.tick('DMC');
 assert.deepEqual(p.sent.at(-1).place_roles,{});
 assert.match(p.get('role-list').innerHTML,/名DMC.*value="DefensiveMidfielder".*建议：强战术在此位置最常用的角色/);
 await p.choose('DMC','HalfBack');
 assert.deepEqual(p.sent.at(-1).place_roles,{DMC:'HalfBack'});
 assert.match(p.get('role-list').innerHTML,/自选/);
 await p.choose('DMC','DefensiveMidfielder');
 assert.deepEqual(p.sent.at(-1).place_roles,{});
});
test('a match count outside its limits says so and leaves no old number of matches on screen',async()=>{
 const p=open(),valid={discovery:true,verification:true};
 for(const name in valid)p.get(name).checkValidity=()=>p.get(name).disabled||valid[name];
 p.form.checkValidity=()=>Object.keys(valid).every(name=>p.get(name).checkValidity());
 await p.tick('DMC');
 assert.ok(!('exploration_count' in p.sent.at(-1)));
 await p.change('plan','manual');assert.equal(p.submit.disabled,false);
 await p.change('discovery','8');assert.equal(p.sent.at(-1).exploration_count,8);assert.ok(!p.settings.open);
 valid.discovery=false;const asked=p.sent.length;await p.change('discovery','2');
 assert.deepEqual([p.get('discovery-range').hidden,p.get('verification-range').hidden,p.get('estimate').textContent,p.sent.length],[false,true,'',asked]);
 // Start waits for the entry, so the settings with the reason are not left folded.
 assert.equal(p.submit.disabled,true);assert.equal(p.settings.open,true);
 // The automatic plan does not use the entry, so it does not wait for it either.
 await p.change('plan','automatic');
 assert.equal(p.get('discovery-range').hidden,true);assert.equal(p.sent.length,asked+1);assert.ok(!('exploration_count' in p.sent.at(-1)));
});
test('only roles of ticked places are sent, and all roles hides the menus',async()=>{
 const p=open();await p.tick('DMC');await p.tick('ML');await p.choose('ML','WideMidfielder');
 assert.equal(p.menus().length,2);
 await p.tick('ML');
 assert.deepEqual([p.sent.at(-1).positions,p.sent.at(-1).place_roles],[['DMC'],{}]);
 await p.change('roles','all');
 assert.equal(p.sent.at(-1).place_roles,'all');assert.equal(p.menus().length,0);
 assert.equal(p.get('roles-note').textContent,'每个所选位置都会测试全部角色。');
});
test('choices are kept for the next opening and dropped for another player',async()=>{
 const p=open();await p.tick('DMC');await p.choose('DMC','HalfBack');
 const saved=p.saved();assert.deepEqual(saved,{kind:'position',positions:['DMC'],roles:[['DMC','HalfBack']]});
 const again=open(saved);await again.settle();
 assert.deepEqual(again.sent.at(-1).place_roles,{DMC:'HalfBack'});
 await again.change('slot','6');
 assert.deepEqual(again.sent.at(-1).place_roles,{});
});
test('a difference that needs too many matches says so beside itself and cannot be started',async()=>{
 const p=open();await p.change('target','0.11');await p.tick('DMC');
 assert.deepEqual([p.get('target-problem').hidden,p.submit.disabled],[true,false]);
 await p.change('target','0.05');
 assert.equal(p.get('target-problem').hidden,false);assert.match(p.get('target-problem').textContent,/最小可用差异为 0\.11/);
 assert.match(p.get('estimate').innerHTML,/最小可用差异为 0\.11/);assert.equal(p.submit.disabled,true);
 await p.change('target','0.11');
 assert.deepEqual([p.get('target-problem').hidden,p.submit.disabled],[true,false]);
});
