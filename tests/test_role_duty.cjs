const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const ui=path.join(__dirname,'../src/tactics_ui');
const read=file=>fs.readFileSync(path.join(ui,file),'utf8');
function fragment(file,start,end){const text=read(file);return text.slice(text.indexOf(start),text.indexOf(end,text.indexOf(start)));}
if(!fs.existsSync(path.join(ui,'catalog.json'))){console.log('Skipped: needs the private inputs, see docs/DEVELOPMENT.md');process.exit(0);}
const catalog=JSON.parse(read('catalog.json'));
catalog.role_duties=Object.fromEntries(Object.entries(JSON.parse(read('role_duties.json'))).map(([role,row])=>[role,row.duty]));
catalog.pi_policy_version='1b000000';
function page(){
 const cell={position:'DMC',role:'DefensiveMidfielder',duty:'2097152',instructions:Object.fromEntries(catalog.player_instructions.map(g=>[g.id,0]))};
 const c=vm.createContext({catalog,esc:String,phase:0,slot:5,side:0,view:'tactics',saves:0,render(){},save(){},bind(){},
  state:{rules:'game',teams:[{phases:[[cell],[]]}]},positions:()=>Object.fromEntries(catalog.positions.map(p=>[p.id,p])),
  current:()=>cell,defaults:{},$$:()=>[],controls:{},document:{createElement:()=>({})}});
 c.$=id=>c.controls[id];
 vm.runInContext(fragment('app.js','function giveRole','const POS_ATTR'),c);
 vm.runInContext(fragment('advanced.js','const PI_GROUPS','function harmonizeAll'),c);
 vm.runInContext(fragment('advanced.js','function policyControls','const lineup=').replace(/\n[^\n]*$/,'')+'\n}',c);
 return {c,cell};
}
test('choosing a role sets its own duty before its instructions are checked',()=>{
 const {c,cell}=page(),label={html:'',insertAdjacentHTML(_,html){this.html+=html}};
 const selector=c.controls['#slot-role']={closest:()=>label};
 const wrong=catalog.pi_policies['0:DMC:DeepLyingPlaymaker:0']['1b000000'],right=catalog.pi_policies['0:DMC:DeepLyingPlaymaker:4194304']['1b000000'];
 const value=[...right].findIndex((x,i)=>x==='3'&&wrong[i]==='0');
 assert.equal(catalog.player_instructions.find(g=>g.options.some(o=>o.id===value)).id,8);
 cell.instructions[8]=value;
 c.policyControls();
 selector.onchange({target:{value:'DeepLyingPlaymaker'}});
 assert.equal(cell.role,'DeepLyingPlaymaker');assert.equal(cell.duty,'4194304');
 assert.equal(cell.instructions[8],0);
 assert.equal(label.html,'');
});
test('a role the new place does not offer is replaced together with its duty',()=>{
 const {c,cell}=page();cell.position='AMC';
 c.harmonizeCell(cell,0,5,0);
 assert.equal(cell.role,'AttackingMidfielder');assert.equal(cell.duty,'8388608');
});
test('a role that stays keeps its stored duty',()=>{
 const {c,cell}=page();cell.duty='33554432';
 c.giveRole(cell,'DefensiveMidfielder');assert.equal(cell.duty,'33554432');
});
test('a role with no known duty keeps 0 and is named on the page',t=>{
 const own=catalog.role_duties.HalfBack;assert.equal(own,'2097152');delete catalog.role_duties.HalfBack;t.after(()=>{catalog.role_duties.HalfBack=own});
 const {c,cell}=page(),label={html:'',insertAdjacentHTML(_,html){this.html+=html}};
 c.controls['#slot-role']={closest:()=>label};
 c.giveRole(cell,'HalfBack');assert.equal(cell.duty,'0');
 c.policyControls();
 assert.match(label.html,/职责值未知，按应用一贯的方式测试/);
});
test('no page code writes a role without its duty',()=>{
 for(const file of fs.readdirSync(ui).filter(name=>name.endsWith('.js')))
  assert.doesNotMatch(read(file).replace(/function giveRole.*/,''),/\.duty='0'|\.role=(?!=)/,file);
});
// The page keeps what the server's check of the rules keeps, see src/desktop_legality.py.
const places=['GK','DR','DCR','DCL','DL','DMC','MCR','MCL','AMR','AML','ST'];
function instruction(wanted){
 const {c}=page(),version=catalog.pi_policy_version;
 for(const key of Object.keys(catalog.pi_policies)){
  const [p,position,role,duty]=key.split(':'),row=catalog.pi_policies[key][version];
  if(p!=='0'||!places.includes(position)||catalog.role_duties[role]!==duty||!catalog.role_eligibility_context['0:1'][position][0].includes(role))continue;
  const cell={position,role,duty};
  for(const g of catalog.player_instructions)if(g.phase===0)for(const o of g.options)if(o.id&&wanted(row[o.id],c.keptInstruction(cell,0,o.id)))return {cell,group:g.id,value:o.id};
 }
}
function put({cell,group,value}){
 const made=page(),cells=places.map(position=>({...made.cell,instructions:{...made.cell.instructions},position}));
 const own=cells[places.indexOf(cell.position)];
 Object.assign(own,cell);own.instructions[group]=value;
 made.c.state.teams[0].phases[0]=cells;made.c.current=()=>own;
 return {...made,own,cells};
}
test('an imported tactic keeps what the role fixes and what the game offers only at another place',()=>{
 for(const [wanted,kept] of [[s=>s==='3',true],[(s,k)=>'12'.includes(s)&&k,true],[(s,k)=>'12'.includes(s)&&!k,false]]){
  const found=instruction(wanted);assert.ok(found);
  const {c,own,cells}=put(found);
  c.harmonizeCell(own,0,cells.indexOf(own),0);
  assert.equal(own.instructions[found.group],kept?found.value:0);
  // The player gets another place or role: only what the game offers there stays.
  own.instructions[found.group]=found.value;
  c.harmonizeCell(own,0,cells.indexOf(own),0,cells,true);
  assert.equal(own.instructions[found.group],0);
 }
});
test('an instruction that is only kept is marked, and can be taken away',()=>{
 const found=instruction((s,k)=>'12'.includes(s)&&k),{c}=put(found),notes=[];
 const group=catalog.player_instructions.find(g=>g.id===found.group);
 const control={dataset:{pi:String(group.id)},options:group.options.map(o=>({value:String(o.id)})),closest:()=>({append:note=>notes.push(note.textContent)})};
 c.$$=selector=>selector==='[data-pi]'?[control]:[];
 c.policyControls();
 assert.deepEqual([control.disabled,notes],[false,['游戏在此不提供，但会保留']]);
 assert.equal(control.options.find(o=>o.value==='0').disabled,false);
});
test('a role that the line-up rules out is replaced, unless the rules only note it',t=>{
 const back={cell:{position:'DCR',role:'WideCentreBack',duty:catalog.role_duties.WideCentreBack},group:1,value:0};
 let {c,own,cells}=put(back);
 c.harmonizeCell(own,0,2,0);assert.notEqual(own.role,'WideCentreBack');
 catalog.lost_role='note';t.after(()=>delete catalog.lost_role);
 ({c,own,cells}=put(back));
 c.harmonizeCell(own,0,2,0);assert.equal(own.role,'WideCentreBack');
});
test('a stored tactic that had to be corrected says why',async()=>{
 const shown=[],c=vm.createContext({showActionError:(...text)=>shown.push(text),
  api:async url=>{if(url==='/api/validate')throw Error('reason one\nreason two');return {scenario:'corrected'};}});
 vm.runInContext(fragment('app.js','async function restoreScenario','function save('),c);
 assert.equal(await c.restoreScenario({}),'corrected');
 assert.deepEqual(shown,[['已保留旧方案数据，并修正不适用的角色／指令','reason one\nreason two']]);
});
