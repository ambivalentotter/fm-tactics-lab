// The combined results tab: rows, ranges, unfolded lines, sorting and export, on made-up rows.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const ui=path.join(__dirname,'../src/tactics_ui'),read=name=>fs.readFileSync(path.join(ui,name),'utf8');
const results=read('experiment-results.js'),labs=read('tactical-analysis.js');
const jobs=[{id:'a',name:'First',created:0,completed:10,status:'complete'},{id:'b',name:'Second',created:0,completed:5,status:'paused'},
 {id:'c',name:'Busy',created:0,completed:5,status:'running'},{id:'d',name:'Corners',created:0,completed:5,status:'complete',experiment_type:'setpiece_episode'}];
const c=vm.createContext({history:jobs,view:'results',resultExperimentShown:()=>true,resultFilters:{tactics:[],opponents:[]},resultFiltering:()=>false,esc:String,fmt:x=>Number(x).toFixed(2),FM27I18n:{language:'en',translate:x=>x,label:x=>x},
 labMatchupNames:{even:'势均力敌'},resultsView:()=>'<div>one</div>',bind:()=>{},$:()=>null,$$:()=>[]});
vm.runInContext(labs.slice(labs.indexOf('function sortHeader'),labs.indexOf('const automaticHelp'))
 +results.slice(results.indexOf('const abT95'),results.indexOf('// Matches from the tested team'))
 +results.slice(results.indexOf('const abNumber'),results.indexOf('function abVerdict'))
 +read('tactic-table.js')+read('combined-results.js')+';globalThis.state=combined',c);
assert.match(c.resultsView(),/data-results-tab="combined"[^>]*>合并结果<\/button><\/div><div>one<\/div>/);
c.state.shown=true;
// Running experiments and set-piece tests are not offered.
let html=c.resultsView();
assert.doesNotMatch(html,/>one<|Busy|Corners/);assert.match(html,/First[\s\S]*Second/);assert.match(html,/id="combined-run" disabled/);
const figures=(n,net)=>({n,xg:1+net,xga:1,net,variance:.01,freedom:9,gf:2,ga:1,points:1.5});
const row=(id,name,net,whole=true)=>({id,name,also:[],variant:0,differs:[],whole,matches:10,tests:2,circumstances:2,
 figures:figures(10,net),difference:null});
const data={rows:[row('x','Press',.5),row('y','Block',.8,false)],hidden:0,unlisted:7,read:45,used:40,experiments:2,
 excluded:{conflict:3,duplicate:2},reference:null};
c.state.data=data;
html=c.resultsView();
assert.match(html,/两份记录结果不同（全部不计）<\/span> <span>3 场/);assert.match(html,/另有 7 套只作为修改版/);
assert.match(html,/请选基准战术/);assert.match(html,/只作为修改版出现过<\/small>/);assert.doesNotMatch(html,/NaN|undefined|null|净 xG 差/);
data.reference='x';
data.rows[1].difference={value:.3,variance:.01,freedom:9,pairs:4,shared:1};
data.rows[1].lines={quality:[{label:'even',...figures(5,.1),difference:null}],opponent:[{label:'United',...figures(5,.2),difference:null}],
 experiment:[{label:'b',n:10},{label:'gone',n:1}]};
c.state.table.open.add('y');
html=c.resultsView();
assert.match(html,/净 xG 差/);assert.match(html,/都打过的情境/);assert.match(html,/>基准</);
assert.match(html,/势均力敌/);assert.match(html,/United/);assert.match(html,/Second/);assert.match(html,/gone/);
assert.doesNotMatch(html,/NaN|undefined|null/);
c.state.data=null;c.state.progress={done:1,total:3,name:'Second'};
assert.match(c.resultsView(),/正在读取实验 2 \/ 3/);
console.log('Combined results tab verified');
