// "xG difference by opponent" of a comparison: opponents are the rows, tested tactics the columns, and every heading sorts.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const {Element,tacticNames}=require('./page_stub.cjs');
const ui=path.join(__dirname,'../src/tactics_ui'),read=name=>fs.readFileSync(path.join(ui,name),'utf8');
const results=read('experiment-results.js'),labs=read('tactical-analysis.js');
const esc=value=>String(value).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
const workspace=new Element('main'),focused=[],folded=[];
// The part of a page the small one does not have: descendants in a selector, and replacing an element by its HTML.
const all=selector=>selector==='#workspace'?[workspace]:selector.split(' ').reduce((found,one)=>found.flatMap(element=>element.querySelectorAll(one)),[workspace]);
Object.defineProperty(Element.prototype,'outerHTML',{set(html){
 const box=new Element('div'),parent=this.parentElement;box.innerHTML=html;
 parent.childNodes.splice(parent.childNodes.indexOf(this),1,...box.childNodes);box.childNodes.forEach(node=>{node.parentElement=parent;});
}});
Element.prototype.focus=function(){focused.push(this);};
const c=vm.createContext({catalog:{points:{least:100}},structuredClone,esc,fmt:x=>Number(x).toFixed(2),FM27I18n:{language:'en',translate:x=>x,label:x=>x},labMatchupNames:{even:'实力相当'},FM27Fold:{apply:root=>folded.push(root.querySelector('.compare-results'))},
 labConditionsSummary:()=>'',bind(){},tacticalReport:()=>'other',$:selector=>all(selector)[0]??null,$$:all,view:'results',selectedJob:null});
vm.runInContext(tacticNames+labs.slice(labs.indexOf('function sortHeader'),labs.indexOf('const automaticHelp'))
 +results.slice(results.indexOf('const abT95'),results.indexOf('// Matches from the tested team'))
 +results.slice(results.indexOf('const abNumber'),results.indexOf('function abVerdict'))+read('tactic-table.js')+read('compare-results.js'),c);

const long='A tactic <with> a name far too long for the heading of one column',opponents=['Wall','Anchor','Press','Diamond'];
const columns=['matches','net','variance','freedom','xg','xga','gf','ga','points'],figures=(net,variance=.01)=>net==null?null:[40,net,variance,30,1.5+net,1.5,2,1,1.4];
// One row of values per tested tactic: Press, then the long name. Press is also an opponent.
const job=(grid,nets=[.3,.1],extra={})=>({id:'grid',status:'running',tactical_screen:{compare:1,tactics:[{name:'Press'},{name:long}],opponent_names:opponents,opponent_tactics:[null,null,0,null],
  contexts:opponents.map(()=>({matchup:'even',reverse:0})),plan:{each:10},shared:true,drop:false,...extra},
 tactical_report:{stage:'search',round:1,rounds:1,dropped:[null,null],columns,leader:nets[0]>nets[1]?0:1,behind:[],tactics:nets.map(net=>({figures:figures(net)})),pairs:[[],[[.02,50]]],
  groups:{opponents:grid.map(row=>row.map((net,index)=>figures(net,row===grid[0]&&index===2?0:.01)))}}});
const show=next=>{c.selectedJob=next;workspace.innerHTML=c.tacticalReport(next);c.bind();};
const table=()=>c.$('.compare-grid'),heads=()=>table().querySelector('thead').querySelectorAll('th');
const rows=()=>table().querySelector('tbody').querySelectorAll('tr').map(row=>row.children.map(cell=>cell.text));
const names=()=>rows().map(row=>row[0]).join(),sorts=()=>heads().map(head=>head.getAttribute('aria-sort')).join();
const button=index=>heads()[index].querySelector('button'),click=index=>button(index).click();

// Layout: a row for each opponent in the order of the experiment, a column for each tactic from the highest down.
show(job([[.5,-.2,0,null],[-.3,.4,.1,.2]]));
assert.deepEqual(rows(),[['Wall','+0.50','-0.30'],['Anchor','-0.20','+0.40'],['Press','0.00','+0.10'],['Diamond','—','+0.20']]);
assert.deepEqual(heads().map(head=>head.text.replace(/\s*[↕▲▼]$/,'')),['对手','Press',long]);
assert.ok(table().querySelector('tbody').querySelectorAll('th').every(head=>head.getAttribute('scope')==='row'));
// A cell keeps its colour and its tooltip: the range and the matches, or that both play the same tactic.
const cells=table().querySelector('tbody').querySelectorAll('td');
assert.deepEqual(cells.slice(0,2).map(cell=>cell.getAttribute('style')),['background:rgba(88,201,138,0.20)','background:rgba(224,122,108,0.12)']);
assert.match(cells[0].getAttribute('title'),/^95% 区间 \+0\.\d\d ～ \+0\.\d\d · 40 场$/);assert.equal(cells[4].getAttribute('title'),'同一套战术');
// A name too long for its heading is whole in the tooltip, and no name is translated.
for(const [index,name] of [[1,'Press'],[2,long]]){const label=button(index).querySelector('[title]');assert.deepEqual([label.getAttribute('title'),label.getAttribute('translate')],[name,'no']);}

// Sorting, by real buttons: highest first, then turned round, then as it was. Without a value is last both ways.
assert.equal(sorts(),'none,none,none');assert.ok([0,1,2].every(index=>button(index).type==='button'));
click(1);assert.equal(names(),'Wall,Press,Anchor,Diamond');assert.equal(sorts(),'none,descending,none');assert.match(heads()[1].text,/▼$/);
assert.equal(focused.at(-1),button(1),'the keyboard stays on the heading');
assert.equal(folded.at(-1),c.$('.compare-results'),'the card drawn anew can still be folded');
click(1);assert.equal(names(),'Anchor,Press,Wall,Diamond');assert.equal(sorts(),'none,ascending,none');assert.match(heads()[1].text,/▲$/);
click(1);assert.equal(names(),opponents.join());assert.equal(sorts(),'none,none,none');
click(2);assert.equal(names(),'Anchor,Diamond,Press,Wall');
click(0);assert.equal(names(),'Anchor,Diamond,Press,Wall');assert.equal(sorts(),'ascending,none,none');
click(0);assert.equal(names(),'Wall,Press,Diamond,Anchor');assert.equal(sorts(),'descending,none,none');

// A refresh while matches play keeps the order by the same tactic, also when that tactic changes its place.
click(2);assert.equal(sorts(),'none,none,descending');
show(job([[.5,-.2,0,.1],[.6,.4,null,.9]],[.1,.5]));
assert.deepEqual(heads().map(head=>head.text.replace(/\s*[↕▲▼]$/,'')),['对手',long,'Press']);
assert.equal(sorts(),'none,descending,none');assert.equal(names(),'Diamond,Wall,Anchor,Press');
// The ranking above it has an order of its own.
const ranking=()=>c.$('[data-tactic-table="compare"]').querySelectorAll('[aria-sort="descending"]').length;
assert.equal(ranking(),0);c.$('[data-tactic-table="compare"] [data-table-sort="net"]').click();
assert.equal(ranking(),1);assert.equal(names(),'Diamond,Wall,Anchor,Press');
// Another experiment starts in its own order, and the export is not sorted with the page.
const csv=c.compareCsv(c.selectedJob).split('\r\n\r\n')[1].split('\r\n').slice(1,5).map(line=>line.split('","')[1]);
assert.deepEqual(csv,opponents);
show({...job([[.5,-.2,0,.1],[.6,.4,null,.9]]),id:'other'});assert.equal(names(),opponents.join());
// The opponent on the board has no name of its own: its words are the app's and are translated.
const board=(...names)=>({...job([names.map(()=>.5),names.map(()=>.6)],undefined,{opponent_names:names,opponent_tactics:names.map(()=>null),contexts:names.map(()=>({matchup:'even',reverse:0}))}),id:'board'+names.length});
show(board('当前对手','Wall'));
assert.equal(names(),'当前对手,Wall');assert.equal(table().querySelector('tbody').querySelectorAll('[translate="no"]').length,1);
// Against one opponent the table would repeat the ranking.
show(board('当前对手'));assert.equal(table(),null);
console.log('Table by opponent verified');
