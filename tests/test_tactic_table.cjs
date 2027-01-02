// The shared tactic table: ranges, sorting, unfolded lines, difference columns and export.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),{tacticNames}=require('./page_stub.cjs');
const ui=path.join(__dirname,'../src/tactics_ui'),read=name=>fs.readFileSync(path.join(ui,name),'utf8');
const results=read('experiment-results.js'),labs=read('tactical-analysis.js');
const c=vm.createContext({esc:String,fmt:x=>Number(x).toFixed(2),FM27I18n:{language:'en',translate:x=>x}});
vm.runInContext(tacticNames+labs.slice(labs.indexOf('function sortHeader'),labs.indexOf('const automaticHelp'))
 +results.slice(results.indexOf('const abT95'),results.indexOf('// Matches from the tested team'))
 +results.slice(results.indexOf('const abNumber'),results.indexOf('function abVerdict'))+read('tactic-table.js'),c);
const figures=net=>({xg:1+net,xga:1,net,variance:.01,freedom:9,gf:2,ga:1,points:1.5});
const row=(id,name,net,matches)=>({id,name,matches,figures:net==null?null:figures(net),difference:null,unfolds:true,lines:null});
const model={key:'one',counts:[['matches','场数']],rows:[row('x','Press',.5,10),row('y','Block',.8,30),row('z','Wide',null,20)],
 compared:'',sort:null,open:new Set()};
let html=c.tacticTableHtml(model);
// The 95% range is the A/B report's: 2.262 standard errors at 9 degrees of freedom.
assert.match(html,/\+0\.27 ～ \+0\.73/);assert.doesNotMatch(html,/NaN|undefined|null|与对照之差/);
const order=()=>[...c.tacticTableHtml(model).matchAll(/class="tactic-name"[^>]*>(\w+)/g)].map(x=>x[1]).join();
assert.equal(order(),'Press,Block,Wide');
for(const [key,direction,want] of [['net',-1,'Block,Press,Wide'],['matches',-1,'Block,Wide,Press'],['name',1,'Block,Press,Wide']]){
 model.sort={key,direction};assert.equal(order(),want,key);
}
model.sort=null;model.compared='估计积分，与对照之差';
model.rows[1].difference={value:.3,variance:.01,freedom:9,shared:2};model.rows[1].mark='基准';
model.rows[1].lines=[{title:'球队实力',items:[{label:'even',matches:5,figures:figures(.1),difference:null}]},{title:'对手',items:[]}];
assert.doesNotMatch(c.tacticTableHtml(model),/ab-sub/);
model.open.add('y');html=c.tacticTableHtml(model);
assert.match(html,/\+0\.07 ～ \+0\.53/);assert.equal(html.match(/class="ab-sub/g).length,2);assert.doesNotMatch(html,/>对手<\/th><td colspan/);
assert.doesNotMatch(html,/NaN|undefined|null/);
const csv=c.tacticTableCsv(model).split('\r\n');
assert.equal(csv.length,4);assert.match(csv[0],/"战术".*"估计积分，与对照之差","差值下限","差值上限","共同情境"/);assert.match(csv[2],/^"Block","","30",.*"0.3",.*"2"$/);
// What sets a tactic apart from others of its name stands after the name, in full in the tooltip and in a column of the export.
model.rows[1].label={name:'Block',en:'much wider +2',en_full:'much wider, higher tempo, striker roam'};
html=c.tacticTableHtml(model);
assert.match(html,/title="Block · much wider, higher tempo, striker roam"[^>]*>Block</);assert.match(html,/much wider \+2/);
assert.match(c.tacticTableCsv(model),/^"Block","much wider, higher tempo, striker roam","30"/m);
// The reference leads when the largest difference comes first and closes the table the other way round; a row without matches stays last.
const against=(id,name,value,variance,reference=false)=>({...row(id,name,value==null&&!reference?null:.5,10),difference:value==null?null:{value,variance,freedom:9},reference});
const compared={key:'two',counts:[['matches','场数']],compared:'净 xG，与对照之差',shared:false,open:new Set(),
 rows:[against('a','Anchor',-.2,.0001),against('b','Base',null,null,true),against('c','Chase',-.1,.04),against('d','Drift',.3,.01),against('e','Empty',null)]};
const list=()=>[...c.tacticTableHtml(compared).matchAll(/class="tactic-name"[^>]*>(\w+)/g)].map(x=>x[1]).join();
for(const [key,direction,want] of [['delta',-1,'Base,Drift,Chase,Anchor,Empty'],['delta',1,'Anchor,Chase,Drift,Base,Empty'],
 ['delta-range',-1,'Base,Drift,Anchor,Chase,Empty'],['delta-range',1,'Chase,Anchor,Drift,Base,Empty']]){
 compared.sort={key,direction};assert.equal(list(),want,key+direction);
}
assert.match(c.tacticTableHtml(compared),/aria-sort="ascending"><button type="button" class="sort-header" data-table-sort="delta-range"/);
console.log('Tactic table verified');
