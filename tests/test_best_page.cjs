// Find best tactic on the Lab page: one tactic or several, players and places for many at once, and what is sent.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const {test}=require('node:test'),{Element}=require('./page_stub.cjs');
const ui=path.join(__dirname,'../src/tactics_ui'),read=name=>fs.readFileSync(path.join(ui,name),'utf8');
if(!fs.existsSync(path.join(ui,'catalog.json'))){console.log('Skipped: needs the private inputs, see docs/DEVELOPMENT.md');process.exit(0);}
const catalog=JSON.parse(read('catalog.json'));catalog.lab_matchups=[{id:'even',tested_ca:101,opponent_ca:102},{id:'underdog',tested_ca:101,opponent_ca:103}];catalog.strength={field:[1],keeper:[0]};
const attack=['GK','DL','DCL','DCR','DR','MCL','MCR','AML','AMC','AMR','ST'];
const defend=['GK','DL','DCL','DCR','DR','MCL','MCR','ML','AMC','MR','ST'];
// The same positions on other shirts, without a winger on the right.
const other=['GK','ST','DCL','DCR','DR','MCL','MCR','AML','AMC','DMC','DL'];
const tactic=(...phases)=>({phases:phases.map(list=>list.map(position=>({position})))});
const row=(name,...phases)=>({id:name,name,tactic:tactic(...phases)});
const plain=value=>JSON.parse(JSON.stringify(value)),settle=async()=>{for(let i=0;i<40;i++)await new Promise(resolve=>setImmediate(resolve));};
async function open({tests=[],opponents=[],save=false,small=[],refuse}={}){
 const sent=[],place=new Element('div'),board=tactic(attack,defend),opened=[];
 const team=name=>({name,tactic_name:name,players:attack.map((_,i)=>({name:name+i,attributes:name==='Home'?[75,75]:[50,50]})),lineup:attack.map((_,i)=>i),...structuredClone(board)});
 const c=vm.createContext({catalog,tacticalLabNames:{},compareCount:value=>Number(value).toLocaleString('en-US'),structuredClone,clone:value=>structuredClone(value),esc:String,CSS:{escape:x=>x},Event,setTimeout:run=>setImmediate(run),clearTimeout(){},
  document:{createElement:tag=>new Element(tag),activeElement:null},localStorage:{getItem:()=>null,setItem(){}},bind(){},showRunbar(){},history:[],tacticalReport(){},
  saveMode:save?'save':'free',saveInfo:{id:'s'},saveClub:7,saveOpponents:[{key:'k1',name:'Town',available:true},{key:'k2',name:'City',available:true}],saveChosen:new Set(['k2']),
  state:{teams:[team('Home'),team('Away')]},boardTactic:side=>({name:['Home','Away'][side],tactic:structuredClone(board)}),poolDefaults:()=>({}),
  tacticsTaking:box=>box==='test'?tests:opponents,displayName:player=>player.name,FM27I18n:{label:x=>x},tacticSignature:JSON.stringify,runQualities:()=>[],familiarityText:standard=>standard?'F 100':'F engine',
  desktopPositionNames:{},labMatchupLabel:row=>row.id,labMatchupNames:{even:'even',underdog:'underdog'},openTacticList:()=>opened.push('list'),tacticListDialog:null,
  labAgainst:names=>`<span>${names.join(', ')}</span><button data-lab-opponents></button>`,$:key=>({value:{'#seed-mode':'fixed'}[key]??'2'}),$$:()=>[],poll:async()=>{},
  api:async(url,data)=>{
   sent.push([url,structuredClone(data)]);
   if(url.endsWith('estimate'))return {candidates:70,search:4008,proof:992,smallest:.18,depths:[2500,5000,10000].map(budget=>({budget,available:!small.includes(budget)}))};
   if(refuse)throw Error(refuse);return {id:'new'};}});
 c.labPane=name=>{const pane=new Element('section');pane.className=name;pane.open=false;pane.showModal=()=>{pane.open=true;place.append(pane);};pane.close=()=>{pane.open=false;};return pane;};
 const experiment=read('tactic-experiment.js'),pool=read('tactic-pool.js');
 vm.runInContext('var activeJob,polledJob,selectedJob,view="lab";'+pool.slice(pool.indexOf('function teamStrength'),pool.indexOf('// The opponents are those ticked'))+read('best-tactic.js')+read('best-series.js')
  +experiment.slice(experiment.indexOf('const tacticEntry'),experiment.indexOf('// The size of the next run'))+read('best-page.js')+';openBestTactic();this.choices=seriesChoices;this.shared=seriesShared;',c);
 await settle();
 const pane=place.children[0],find=selector=>pane.querySelector(selector),all=selector=>pane.querySelectorAll(selector);
 return {c,sent,opened,pane,find,all,
  text:name=>find(`[data-best-${name}]`).text,player:(phase,slot)=>find(`#best-${phase}-player-${slot}`),place:(phase,id)=>find(`#best-${phase}-place-${id}`),
  kind:async kind=>{find(`[data-best-kind=${kind}]`).tick();await settle();},
  // A box round these players.
  box:(phase,slots,ctrl=false)=>{
   const pitch=all('[data-best-pitch]')[phase];pitch.clientLeft=pitch.clientTop=0;pitch.getBoundingClientRect=()=>({left:0,top:0,right:900,bottom:900});
   for(const button of pitch.querySelectorAll('[data-best-player]')){const on=slots.includes(Number(button.dataset.bestPlayer));button.getBoundingClientRect=()=>on?{left:100,right:120,top:100,bottom:120}:{left:500,right:520,top:500,bottom:520};}
   pitch.onpointerdown({button:0,clientX:50,clientY:50,pointerId:1});pitch.onpointermove({clientX:200,clientY:200,pointerId:1});pitch.onpointerup({clientX:200,clientY:200,pointerId:1,ctrlKey:ctrl});},
  picked:()=>[...new Set(all('[data-best-player][aria-pressed="true"]').map(button=>Number(button.dataset.bestPlayer)))].sort((a,b)=>a-b),
  start:async()=>{await find('form').onsubmit({preventDefault(){}});return plain(sent.at(-1));}};
}
const A=()=>row('Alpha',attack,defend),B=()=>row('Beta',other,other);

test('with nothing ticked the tactic on the board is searched against the other team, ready to start',async()=>{
 const p=await open();
 assert.equal(p.find('[type=submit]').disabled,false);assert.match(p.text('estimate'),/最多共 5,000 场.*搜索 4,008 场，再用最多 992 场新比赛验证；结果明确时提前结束/);
 assert.match(p.text('list'),/^Home/);assert.equal(p.text('against'),'Away');assert.equal(p.find('[data-best-same]').closest('label').hidden,true);assert.equal(p.find('[data-best-final-line]').hidden,true);
 const [url,body]=await p.start();
 assert.equal(url,'/api/run-tactical-screen');
 assert.deepEqual([body.plan,body.side,body.opponents,body.budget,body.home_away,body.players,body.matchups,body.kinds,body.slots.length],['best',0,['current'],5000,true,'automatic',['even'],['role'],11]);
 const away=await open();away.all('[data-best-side]')[1].click();await settle();
 assert.equal(away.text('against'),'Home');assert.equal((await away.start())[1].side,1);
});
test('the three steps stand in order, and the single window is gone',async()=>{
 const p=await open({tests:[A()]});
 assert.deepEqual(p.all('h2').map(title=>title.querySelector('i').text+title.childNodes.at(-1)).slice(0,1),['1哪些战术']);
 assert.deepEqual(p.all('h2').map(title=>title.querySelector('i').text),['1','2','3']);
 for(const file of ['best-tactic.js','best-series.js'])assert.doesNotMatch(read(file),/createElement\('dialog'\)/,file);
});
test('one ticked tactic is one search with that tactic, several are searched in turn with a final round',async()=>{
 const one=await open({tests:[A()],opponents:[row('Foe',other,other)]});
 const [url,body]=await one.start();
 assert.equal(url,'/api/run-tactical-screen');assert.deepEqual([body.scenario.teams[0].tactic_name,body.opponents,body.scenario.away_tactic_pool.entries.map(entry=>entry.name)],['Alpha','pool',['Foe']]);
 const two=await open({tests:[A(),B()]});
 assert.match(two.text('estimate'),/最多共 14,000 场/);
 const [to,all]=await two.start();
 assert.equal(to,'/api/run-best-series');assert.deepEqual([all.tactics.map(tactic=>tactic.name),all.choices.length,all.final,all.opponents],[['Alpha','Beta'],2,true,['current']]);
 const many=await open({tests:Array.from({length:9},(_,i)=>({...A(),id:'t'+i}))});
 assert.equal(many.find('[type=submit]').disabled,true);assert.match(many.text('estimate'),/最多 8 套测试战术/);
});
test('the time beside each depth is for all tactics together and agrees with the total',async()=>{
 const depths=async tests=>{const p=await open({tests});p.c.history.push({elapsed_seconds:60,completed:1000,created:1});p.pane.refresh();await settle();
  return [p,()=>p.find('[data-best-depths]').querySelectorAll('small').map(line=>line.children.map(part=>part.text))];};
 const [two,read2]=await depths([A(),B()]);
 assert.deepEqual(read2(),[['每套 2,500 场','约 7 分钟（2 套合计）'],['每套 5,000 场','约 14 分钟（2 套合计）'],['每套 10,000 场','约 28 分钟（2 套合计）']]);
 assert.match(two.text('estimate'),/最多共 14,000 场 · 约 14 分钟/);
 two.find('[data-best-final]').tick(false);await settle();assert.deepEqual(read2()[1],['每套 5,000 场','约 10 分钟（2 套合计）']);
 const [,read1]=await depths([A()]);assert.deepEqual(read1()[1],['5,000 场','约 5 分钟']);
});
test('a box on the pitch switches several players at once, in every tactic by position',async()=>{
 const p=await open({tests:[A(),B()]});
 p.box(0,[7,10]);await settle();
 assert.deepEqual(p.picked(),[0,1,2,3,4,5,6,8,9]);
 // The left winger and the striker stand on shirts 7 and 1 there.
 assert.deepEqual([...p.c.choices.get('Beta').players].sort((a,b)=>a-b),[0,2,3,4,5,6,8,9,10]);
 p.box(0,[7,8]);await settle();assert.ok(p.picked().includes(7),'a mixed box switches all of them on');
 p.find('[data-best-same]').tick(false);p.player(0,8).click();await settle();
 assert.ok(!p.picked().includes(8)&&p.c.choices.get('Beta').players.has(8),'without "same" only the shown tactic changes');
});
test('the quality and its CA are in the open, and without one the players of the board are named with theirs',async()=>{
 const p=await open({tests:[A(),B()]}),lines=()=>p.all('[data-best-quality]').map(box=>[box.checked,...box.parentElement.querySelectorAll('span').map(part=>part.text)]),note=()=>p.text('players');
 // The figures are the catalogue's.
 assert.deepEqual(lines(),catalog.lab_matchups.map(row=>[row.id==='even',row.id,`CA ${row.tested_ca} 对 ${row.opponent_ca}`]));
 assert.equal(p.find('details'),null);assert.equal(note(),'双方都使用标准球员。 F 100');assert.doesNotMatch(p.pane.text,/定位球/);
 p.find('[data-best-quality=even]').tick(false);await settle();
 assert.match(note(),/两队实力不同：首发平均属性 75 对 50 F engine$/);const sent=(await p.start())[1];assert.deepEqual([sent.players,sent.matchups],['edited',[]]);
 const board=await open();board.find('[data-best-quality=even]').tick(false);await settle();board.all('[data-best-side]')[1].click();await settle();assert.match(board.text('players'),/50 对 75 F engine$/);
 board.c.state.teams[1].players.forEach(player=>player.attributes=[75,75]);board.c.state.teams[0].players.forEach(player=>player.attributes=[75,75]);board.pane.refresh();await settle();
 assert.match(board.text('players'),/首发平均属性 75 对 75 F engine$/);assert.doesNotMatch(board.text('players'),/不同/);
});
test('a tactic ticked again takes over what was chosen without it',async()=>{
 const rows=[A(),B()],p=await open({tests:rows}),[,beta]=rows;
 rows.pop();p.pane.refresh();p.box(0,[7]);await settle();
 rows.push(beta);p.pane.refresh();await settle();
 assert.deepEqual([...p.c.choices.get('Beta').players].sort((a,b)=>a-b),[0,1,2,3,4,5,6,8,9,10],'as chosen for the shown one, by position');
});
test('positions begin with the free places near each player, and a place goes to all selected players',async()=>{
 const p=await open({tests:[A()]});await p.kind('position');
 const choice=p.c.choices.get('Alpha');
 assert.ok(choice.places[0].get(8).size>0);assert.ok(!p.c.nearbyPlaces(A(),0,8).some(id=>attack.includes(id)||id==='GK'));
 assert.match(p.text('tools'),/谁可以改动（11）.*可以改踢哪里/);
 p.all('[data-best-do=clear]')[0].click();await settle();assert.match(p.text('estimate'),/请为至少一名球员选择可以改踢的位置/);assert.equal(p.find('[type=submit]').disabled,true);
 p.box(0,[5,6,8]);await settle();assert.deepEqual(p.picked(),[5,6,8]);
 p.place(0,'DMC').click();await settle();
 assert.equal(p.place(0,'DMC').getAttribute('aria-pressed'),'true');assert.match(p.place(0,'DMC').title??p.place(0,'DMC').getAttribute('title'),/./);
 assert.deepEqual([5,6,8].map(slot=>[...choice.places[0].get(slot)]),[['DMC'],['DMC'],['DMC']]);assert.equal(p.text('hint').startsWith('Home5, Home6, Home8 ·'),true);
 // A teammate's place: they change places. His own is left out.
 p.find('#best-0-swap-8').click();await settle();assert.deepEqual([5,6,8].map(slot=>choice.places[0].get(slot).has('AMC')),[true,true,false]);
 p.find('[data-best-across]').click();await settle();assert.ok(choice.places[1].get(5).has('DMC'));
 const [,body]=await p.start();
 assert.deepEqual(body.positions[0],{5:['DMC','AMC'],6:['DMC','AMC'],8:['DMC']});assert.equal(body.experimental,true);
});
test('nearest free takes the free wide places of the defensive and central midfield lines, each phase by its own',async()=>{
 // In possession both wide places of both lines are free; out of possession the left ones are held.
 const wide=row('Wide','GK DL DCL DCR DR DML DMC MC AML AMR ST'.split(' '),'GK WBL DCL DCR DR DML DMC MC ML AMR ST'.split(' '));
 const p=await open({tests:[wide]});await p.kind('position');
 const choice=p.c.choices.get('Wide'),got=()=>[0,1].map(phase=>[5,6,7,2].map(slot=>[...choice.places[phase].get(slot)].sort()));
 // DML, DMC, MC and, as another line, DCL.
 const expected=[[['MCL','WBL','WBR'],['DC','DMR','WBL','WBR'],['AMC','MCL','MCR','ML','MR'],['DC']],
                 [['MCL','WBR'],['DC','DMR','WBR'],['AMC','MCL','MCR','MR'],['DC','DL']]];
 assert.deepEqual(got(),expected,'as the places start');
 p.all('[data-best-do=clear]')[0].click();await settle();p.all('[data-best-do=near]')[0].click();await settle();
 assert.deepEqual(got(),expected,'by the button');
});
test('a player who may not change keeps his place, and one phase can be left out',async()=>{
 const p=await open({tests:[A()]});await p.kind('position');
 p.find('[data-best-mode=players]').click();p.player(0,9).click();p.find('[data-best-mode=places]').click();await settle();
 assert.equal(p.player(0,9).disabled,true);assert.equal(p.player(0,0).disabled,true);
 p.find('[data-best-phase="1"]').tick(false);await settle();
 const [,body]=await p.start();assert.deepEqual([body.phases,Object.keys(body.positions)],[[0],['0']]);assert.ok(!body.slots.includes(9));
});
test('a depth too small for the choice cannot be chosen, and the next one is taken',async()=>{
 const p=await open({tests:[A()],small:[2500,5000]});
 assert.deepEqual(p.all('[data-best-depth]').map(box=>[box.value,box.disabled,box.checked]),[['2500',true,false],['5000',true,false],['10000',false,true]]);
 assert.match(p.text('depths'),/对此选择过少/);assert.equal((await p.start())[1].budget,10000);
});
test('team instructions need no players; nothing ticked is pointed out',async()=>{
 const p=await open({tests:[A()]});await p.kind('team');await p.kind('role');
 assert.match(p.text('hint'),/只改动球队指令与心态/);assert.equal(p.player(0,5).disabled,true);assert.equal(p.find('[type=submit]').disabled,false);
 await p.kind('team');assert.match(p.text('estimate'),/请选择可以改动的内容/);
});
test('the list opens from both places, and a refused start says why',async()=>{
 const p=await open({tests:[A()],refuse:'Busy'});
 p.find('[data-best-list-open]').click();p.find('[data-lab-opponents]').click();assert.deepEqual(p.opened,['list','list']);
 await p.start();assert.equal(p.text('estimate'),'Busy');assert.equal(p.find('[type=submit]').disabled,false);assert.equal(p.pane.open,true);
});
test('a save match searches the own tactic against opponents of the save',async()=>{
 const p=await open({save:true});
 assert.match(p.text('against'),/1 支球队 City/);assert.equal(p.find('[data-best-list-open]'),null);
 const [,body]=await p.start();
 assert.deepEqual([body.save_id,body.club_uid,body.opponents,body.players],['s',7,['k2'],'edited']);
});
