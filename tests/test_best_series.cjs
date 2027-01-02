// Find best tactic for several tactics: what each may change, copying a choice by position, and the overview.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),{tacticNames}=require('./page_stub.cjs');
const ui=path.join(__dirname,'../src/tactics_ui'),read=name=>fs.readFileSync(path.join(ui,name),'utf8');
const results=read('experiment-results.js'),labs=read('tactical-analysis.js'),best=read('best-tactic.js'),source=read('best-series.js');
const fields={'#seed-mode':{value:'fixed'},'#seed':{value:'7'},'#workers':{value:'2'}};
const c=vm.createContext({catalog:{points:{least:100}},structuredClone,esc:String,fmt:x=>Number(x).toFixed(2),FM27I18n:{language:'en',translate:x=>x,label:x=>x},localStorage:{getItem:()=>null},
 tacticSignature:JSON.stringify,poll(){},openBestTactic(){},bind(){},tacticalReport:()=>'the report',view:'results',history:[],$:key=>fields[key]??null,$$:()=>[],clone:value=>structuredClone(value),
 poolData:()=>({profile:'p'}),tacticEntry:row=>({name:row.name,weight:1,tactic:row.tactic}),state:{teams:[{name:'A',tactic_name:'board'},{name:'B'}]}});
const app=read('app.js');
vm.runInContext(tacticNames+app.slice(app.indexOf('// The runs that the user has just asked'),app.indexOf('function resumeShown'))+labs.slice(labs.indexOf('function sortHeader'),labs.indexOf('const automaticHelp'))
 +results.slice(results.indexOf('const abT95'),results.indexOf('// Matches from the tested team'))
 +results.slice(results.indexOf('const abNumber'),results.indexOf('function abVerdict'))+read('tactic-table.js')+read('compare-results.js')
 +best.slice(best.indexOf('const bestKinds'),best.indexOf('function bestChange'))+source+';this.views=seriesViews;',c);
const plain=value=>JSON.parse(JSON.stringify(value));
const shape=(...with_)=>({phases:with_.map(text=>text.split(' ').map(position=>({position})))});
const four=shape('GK DR DCR DCL DL DMC MCR MCL AMR AML STC','GK DR DCR DCL DL DMC MCR MCL MR ML STC');
// The same positions on other shirts, with wing-backs in place of full-backs.
const back=shape('GK WBR STC DCL WBL DCR AML MCL AMR MCR DMC','GK DR STC DCL DL DCR ML MCL MR MCR DMC');
const a={id:'a',name:'Four',tactic:four},b={id:'b',name:'Back',tactic:back};
// At first everybody may change his role, in both phases.
assert.deepEqual(plain(c.seriesSelection(a)),{kinds:['role'],phases:[0,1],experimental:false,slots:[0,1,2,3,4,5,6,7,8,9,10],positions:{}});
const first=c.seriesChoice(a);
first.kinds=['role','position'];
assert.equal(c.seriesProblem(a),'请为至少一名球员选择可以改踢的位置');
// The left winger may go inside or up front; the striker may not move, so his place is never offered.
first.players.delete(10);first.places[0].set(9,new Set(['AMCL','STC']));first.places[1].set(9,new Set(['AML']));first.places[0].set(10,new Set(['AMC']));
assert.equal(c.seriesProblem(a),'');
assert.deepEqual(plain(c.seriesSelection(a).positions),{0:{9:['AMCL']},1:{9:['AML']}});assert.equal(c.seriesSelection(a).experimental,true);
first.players.add(10);assert.deepEqual(plain(c.seriesSelection(a).positions[0]),{9:['AMCL','STC'],10:['AMC']});first.players.delete(10);
assert.match(c.seriesSummary(a).replace(/<[^>]*>/g,''),/角色 · 位置 · 10 名球员 · 2 个位置/);
assert.match(c.seriesSummary(a,true).replace(/<[^>]*>/g,''),/^10 名球员 · 2 个位置/);
// The same for the other tactic: by position, whatever the shirt. A position the first one lacks keeps its own choice.
const second=c.seriesChoice(b);second.players.delete(1);
c.seriesCopy(a,b);
assert.deepEqual(plain([...second.players].sort((x,y)=>x-y)),[0,3,4,5,6,7,8,9,10]);
assert.deepEqual(plain(c.seriesSelection(b).positions),{0:{6:['AMCL']},1:{6:['AML']}});
// Two tactics never share one choice, and a tactic that was replaced starts anew.
second.places[0].get(6).add('AMC');assert.equal(first.places[0].get(9).has('AMC'),false);
assert.notEqual(c.seriesChoice({...a,tactic:back}),first);
// Team instructions need no players.
const third=c.seriesChoice({id:'c',tactic:four});third.kinds=['team'];third.players.clear();
assert.equal(c.seriesProblem({id:'c',tactic:four}),'');assert.deepEqual(plain(c.seriesSelection({id:'c',tactic:four}).slots),[]);
third.kinds=[];assert.equal(c.seriesProblem({id:'c',tactic:four}),'请选择可以改动的内容');

// Minutes come from matches really played.
assert.equal(c.matchSpeed(),null);
c.history.push({completed:600,elapsed_seconds:60,created:1},{completed:900,elapsed_seconds:60,created:2},{completed:3,elapsed_seconds:60,created:3});
assert.equal(c.matchSpeed(),900);

// The overview: measured figures only.
const row=(id,more)=>({id,place:0,tactic:'T'+id,status:'complete',completed:2500,total:2500,step:'done',nothing:false,result:null,changes:0,...more});
const result={verdict:'better',gain:.21,low:.08,high:.34,own:.1,new:.31,matches:400,won:{own:1.3,new:1.5,against:false}};
const base={id:'s',count:3,final:true,preparing:false,problem:null,last:null};
const card=view=>{c.views.set('s',{...base,...view});return c.tacticalReport({id:'1',series:{id:'s'}});};
const text=html=>html.replace(/<[^>]*>/g,' ').replace(/\s+/g,' ').trim();
let html=card({searches:[row('1',{result,changes:4}),row('2',{status:'running',step:'search',completed:900}),row('3',{status:'queued',completed:0})]});
assert.doesNotMatch(html,/NaN|undefined|null/);assert.match(html,/the report$/);
assert.match(text(html),/T1 已完成 2,500 \/ 2,500 \+0\.10 \+0\.31 \+0\.21 \+0\.08 ～ \+0\.34 4 显示在下方 保存新战术/);
assert.match(text(card({searches:[row('2',{status:'running',step:'search',completed:900,open_total:true}),row('3',{open_total:true})]})),/T2 正在搜索 900 \/ 最多 2,500 .*T3 已完成 2,500 \/ 2,500/);
assert.match(text(html),/T2 正在搜索 900 \/ 2,500 打开 T3 等待中/);assert.doesNotMatch(html,/data-series-resume/);
// Before the proof has figures: what the search estimates, and that it is not proven.
assert.match(text(card({searches:[row('1',{status:'running',step:'search',changes:3,estimate:{gain:.12,low:-.1,high:.34,measure:'points'}})]})),/— — \+0\.12 -0\.10 ～ \+0\.34 搜索估计，尚未证实 3 /);
assert.match(text(card({searches:[row('1',{status:'paused',step:'search',changes:3,estimate:{gain:.12,low:-.1,high:.34,measure:'xg'}})]})),/\+0\.12 净 xG -0\.10/);
// Points won that contradict the estimate are named; a gain of an earlier version, in xG, is not shown as points.
assert.match(text(card({searches:[row('1',{result:{...result,won:{...result.won,against:true}}})]})),/\+0\.34 与实得积分相悖/);
assert.match(text(card({searches:[row('1',{result:{...result,won:undefined}})]})),/\+0\.10 \+0\.31 — /);
// Being continued: every row says what is going on, and the button is gone.
html=card({searches:[row('1',{status:'queued',resuming:{done:200,total:3860}}),row('2',{status:'paused',resuming:{done:0,total:null}}),row('3',{status:'queued',completed:900}),row('4',{status:'running',stage:'正在选择下一轮的战术'})]});
assert.match(text(html),/T1 正在核对已完成比赛：200 \/ 3,860 .*T2 正在继续：正在读取已完成的比赛 .*T3 等待继续 .*T4 正在选择下一轮的战术 /);assert.doesNotMatch(html,/data-series-resume/);
vm.runInContext("resumeAsked.add('2')",c);assert.match(text(card({searches:[row('2',{status:'paused'})]})),/T2 正在继续/);vm.runInContext("resumeAsked.clear()",c);
// Stopped: one button goes on with all that is left.
assert.match(card({searches:[row('1',{}),row('2',{status:'cancelled'})]}),/没有测得提升的数值/);assert.doesNotMatch(card({searches:[row('2',{status:'queued'})]}),/没有测得提升/);
assert.match(card({searches:[row('1',{}),row('2',{status:'paused'}),row('3',{status:'paused'})]}),/data-series-resume>继续全部/);
// Without the final round there is no ranking, and the page says why.
html=card({final:false,searches:[row('1',{result,changes:4}),row('2',{nothing:true})]});
assert.match(html,/战术之间还没有排名/);assert.match(html,/data-series-resume>进行最后一轮/);assert.match(html,/没有找到更好的战术/);
assert.match(card({problem:'disk full',searches:[row('1',{})]}),/最后一轮未能开始：<\/span>disk full/);
// With it, the ranking of all of them stands below the searches, as on the page of the final round.
const columns=['matches','net','variance','freedom','xg','xga','gf','ga','points'],figures=net=>({figures:[1000,net,.002,900,1.5+net,1.5,2,1,1.4]});
const last={id:'9',status:'complete',completed:3000,total:3000,tactics:['T1','T2','T1 · new'],table:{stage:'done',columns,leader:2,behind:[0],tactics:[figures(.1),figures(.2),figures(.3)],pairs:[[],[[.003,900]],[[.003,900],[.003,900]]]}};
html=card({last,searches:[row('1',{result,changes:4}),row('2',{nothing:true})]});
assert.doesNotMatch(html,/NaN|undefined|null/);assert.match(text(html),/T1 · new 净 xG 最高。 未明显落后（1 套）： T2/);
{const judged=structuredClone(last);judged.table.tactics.forEach((row,index)=>{row.estimate=[-.2,-.05,0][index];});const shown=card({last:judged,searches:[]});assert.match(text(shown),/T1 · new 估计积分最高。/);assert.match(text(shown),/ 估计积分，与对照之差/);
 // All of it at home: the figures are points per home match.
 assert.match(text(card({last:{...judged,home:true},searches:[]})),/主场估计积分，与对照之差/);}
assert.ok(html.indexOf('data-tactic-table="series"')>html.indexOf('series-table'));assert.doesNotMatch(html,/data-table-open|data-compare-tick|data-series-resume/);
assert.equal(c.tacticalReport({id:'x'}),'the report');
console.log('Several searches verified');
