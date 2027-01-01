// Results split by team quality and by home and away: the switch above the grid of several tactics, the table of two,
// and the filter above the tables of both.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const {Element}=require('./page_stub.cjs');
const ui=path.join(__dirname,'../src/tactics_ui'),read=name=>fs.readFileSync(path.join(ui,name),'utf8');
const results=read('experiment-results.js'),labs=read('tactical-analysis.js');
const esc=value=>String(value).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
const workspace=new Element('main'),focused=[],requests=[],listeners={},toasts=[];
const all=selector=>selector==='#workspace'?[workspace]:selector.split(' ').reduce((found,one)=>found.flatMap(element=>element.querySelectorAll(one)),[workspace]);
Object.defineProperty(Element.prototype,'outerHTML',{set(html){
 const box=new Element('div'),parent=this.parentElement;box.innerHTML=html;
 parent.childNodes.splice(parent.childNodes.indexOf(this),1,...box.childNodes);box.childNodes.forEach(node=>{node.parentElement=parent;});
}});
const page={activeElement:null,addEventListener:(type,run)=>(listeners[type]??=[]).push(run)};
Element.prototype.focus=function(){focused.push(this);page.activeElement=this;};
const select=(options,value,attributes)=>`<select ${attributes}>${options.map(row=>`<option value="${row.id}" ${row.id===value?'selected':''}>${row.label}</option>`).join('')}</select>`;
const c=vm.createContext({structuredClone,esc,select,fmt:x=>Number(x).toFixed(2),pct:x=>(x*100).toFixed(1)+'%',document:page,FM27I18n:{language:'en',translate:x=>x,label:x=>x},FM27Fold:{apply(){}},
 labMatchupNames:{underdog:'劣势',even:'势均力敌',favourite:'优势'},labConditionsSummary:()=>'',bind(){},tacticalReport:()=>'other',$:selector=>all(selector)[0]??null,$$:all,view:'results',selectedJob:null,
 comparedName:(job,group)=>'战术 '+group,isComparison:job=>job.mode==='comparison',toast:text=>toasts.push(text),downloadFile(){},
 api:url=>new Promise((resolve,reject)=>requests.push({url,resolve,reject}))});
c.render=()=>{workspace.innerHTML=c.abReport(c.selectedJob)+c.matchStatistics(c.selectedJob);};
vm.runInContext(labs.slice(labs.indexOf('function sortHeader'),labs.indexOf('const automaticHelp'))
 +results.slice(results.indexOf('const abT95'),results.indexOf('function experimentOverview'))+results.slice(results.indexOf("document.addEventListener('click'"))
 +read('tactic-table.js')+read('compare-results.js'),c);
const settle=()=>new Promise(resolve=>setImmediate(resolve));
const text=row=>row.children.map(cell=>cell.text),body=table=>table.querySelector('tbody').querySelectorAll('tr').map(text);
const chosen=menu=>menu.querySelectorAll('option').filter(option=>option.getAttribute('selected')!==null).map(option=>option.text).join();

(async()=>{
// Several tactics -------------------------------------------------------------
const columns=['matches','net','variance','freedom','xg','xga','gf','ga','points'],qualities=['underdog','even','favourite'];
const figures=(net,matches)=>[matches,net,.01,30,1.5+net,1.5,2,1,1.4];
// Press is best of all, Wall is better away. Every figure tells where it is from.
const tables=(matches,shift=0)=>({columns,matches,leader:0,tactics:[.3,.1].map(net=>({figures:figures(net+shift*(net<.2),matches)})),pairs:[[],[[.02,50]]],critical:[null,2.4],
 groups:{opponents:[[.5,.1],[.2,0]].map(row=>row.map(net=>figures(net,matches/2))),matchups:[[-.3,.3,.9],[-.1,.1,.3]].map(row=>row.map(net=>figures(net,matches/3))),
  venues:[[.6,0],[0,.2]].map(row=>row.map(net=>figures(net,matches/2)))}});
const job=(id,matches=240,status='complete',more={})=>({id,status,tactical_screen:{compare:1,tactics:[{name:'Press'},{name:'Wall'}],opponent_names:['Diamond','Anchor'],opponent_tactics:[null,0],shared:false,drop:false,plan:{each:20},
  contexts:[0,1].flatMap(entry=>qualities.flatMap(matchup=>[0,1].map(reverse=>({entry,matchup,reverse})))),...more},
 tactical_report:{...tables(matches),stage:status==='complete'?'done':'play',round:1,rounds:1,dropped:[null,null],behind:[1]}});
const show=next=>{c.selectedJob=next;workspace.innerHTML=c.tacticalReport(next);c.bind();};
const grid=()=>body(c.$('.compare-grid')),by=id=>c.$(`[data-compare-by="${id}"]`),ranking=()=>body(c.$('.tactic-table')),menu=name=>c.$(`.compare-results [data-split="${name}"]`);
const choose=(name,value)=>{const control=menu(name);control.focus();control.value=value;control.onchange({target:control});};

show(job('one'));
assert.deepEqual(c.$('.compare-by').querySelectorAll('button').map(button=>[button.text,button.getAttribute('aria-pressed')]),[['按对手','true'],['按球队实力','false'],['主客场','false']]);
assert.deepEqual(grid(),[['Diamond','+0.50','+0.20'],['Anchor','+0.10','0.00']]);
by('matchups').click();assert.equal(focused.at(-1),by('matchups'));
assert.deepEqual(grid(),[['劣势','-0.30','-0.10'],['势均力敌','+0.30','+0.10'],['优势','+0.90','+0.30']]);
assert.match(c.$('.compare-grid').querySelector('thead').text,/^球队实力/);
// The rows sort like those of the opponents, and keep the order through a refresh.
const sort=index=>c.$('.compare-grid').querySelector('thead').querySelectorAll('button')[index].click();
sort(1);assert.deepEqual(grid().map(row=>row[0]),['优势','势均力敌','劣势']);
show(job('one',250));assert.deepEqual(grid().map(row=>row[0]),['优势','势均力敌','劣势']);sort(1);sort(1);
by('venues').click();assert.deepEqual(grid(),[['在主场','+0.60','0.00'],['在客场','0.00','+0.20']]);
// Nothing to split by: no switch and no filter, and the heading says what the table is.
show(job('plain',40,'complete',{contexts:[0,1].map(entry=>({entry,matchup:'even',reverse:0}))}));
assert.equal(c.$('.compare-by'),null);assert.equal(menu('quality')??menu('venue'),null);assert.match(workspace.text,/各对手净 xG/);
assert.equal(requests.length,0);

// The filter. Another experiment starts with everything.
show(job('two'));
assert.deepEqual([chosen(menu('quality')),chosen(menu('venue')),grid()[0][0]],['全部','主场和客场','Diamond']);
assert.deepEqual(['quality','venue'].map(name=>menu(name).querySelectorAll('option').map(option=>option.text)),[['全部','劣势','势均力敌','优势'],['主场和客场','在主场','在客场']]);
const verdict=c.$('.best-verdict').text,csv=c.compareCsv(c.selectedJob);
assert.match(workspace.text,/第一/);assert.match(workspace.text,/落后/);
choose('venue','A');
assert.deepEqual(requests.map(row=>row.url),['/api/jobs/two/split?venue=A']);
// Until the answer is there the old figures stay, are marked as waiting, and are still those of all matches.
assert.equal(c.$('.compare-results').getAttribute('aria-busy'),'true');assert.deepEqual([chosen(menu('venue')),ranking()[0][3]],['在客场','240']);assert.equal(focused.at(-1),menu('venue'));
requests[0].resolve(tables(120,.5));await settle();
assert.equal(c.$('.compare-results').getAttribute('aria-busy'),'false');assert.equal(focused.at(-1),menu('venue'),'the keyboard stays on the filter');
// Ranked by the matches shown, without marks; the headline, the ticks and the exports stay those of all matches.
assert.deepEqual(ranking().map(row=>[row[0].replace(/^▸\s*/,'').trim(),row[1],row[3]]),[['Wall','+0.30','120'],['Press','—','120']]);
assert.equal(c.$('.best-verdict').text,verdict);assert.equal(c.compareCsv(c.selectedJob),csv);
assert.deepEqual(c.$$('[data-compare-tick]').map(box=>[box.getAttribute('data-compare-tick'),box.checked]),[['1',false],['0',true]]);
by('venues').click();assert.deepEqual(grid().map(row=>row[0]),['在客场']);assert.equal(grid()[0][2],'0.00');
by('matchups').click();assert.equal(grid().length,3);
// An opened row does not list the one venue again.
c.$('[data-table-open="0"]').click();assert.deepEqual(ranking().map(row=>row[0]).filter(name=>/^(场地|球队实力|对手)$/.test(name)),['球队实力','对手']);
assert.equal(requests.length,1,'the switch, the sort and the rows ask for nothing');
// Both at once; an answer that comes too late is not shown.
choose('quality','even');choose('quality','underdog');
assert.deepEqual(requests.slice(1).map(row=>row.url),['/api/jobs/two/split?quality=even&venue=A','/api/jobs/two/split?quality=underdog&venue=A']);
requests[2].resolve(tables(40));await settle();requests[1].resolve(tables(41));await settle();
assert.equal(ranking()[0][3],'40');assert.deepEqual(grid().map(row=>row[0]),['劣势']);
// What cannot be read puts the filter back to what is shown.
choose('quality','favourite');requests[3].reject(Error('no'));await settle();
assert.deepEqual([chosen(menu('quality')),ranking()[0][3],toasts.join()],['劣势','40','no']);assert.equal(c.$('.compare-results').getAttribute('aria-busy'),'false');
// Everything again needs no answer.
choose('quality','');requests[4].resolve(tables(120));await settle();choose('venue','');
assert.equal(requests.length,5);assert.equal(ranking()[0][3],'240');assert.match(workspace.text,/第一/);

// While matches play the filter stays, and the figures shown stay until those of the new report are there.
show(job('live',60,'running'));choose('venue','H');requests[5].resolve(tables(30));await settle();
show(job('live',60,'running'));assert.equal(requests.length,6);
show(job('live',90,'running'));assert.equal(requests[6].url,'/api/jobs/live/split?venue=H');
assert.deepEqual([chosen(menu('venue')),ranking()[0][3],c.$('.compare-results').getAttribute('aria-busy')],['在主场','30','false']);
requests[6].resolve(tables(45));await settle();assert.equal(ranking()[0][3],'45');
// An answer for an experiment that is no longer on the page changes nothing on it.
show(job('live',100,'running'));show(job('two'));const before=workspace.text;requests[7].resolve(tables(50));await settle();assert.equal(workspace.text,before);

console.log('Split by team quality and venue verified');
})().catch(error=>{console.error(error.stack.slice(0,1500));process.exit(1);});
