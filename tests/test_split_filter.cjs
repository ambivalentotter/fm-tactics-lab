// Results split by team quality: the tables of several tactics and of two, and the filter above the tables of both.
// Home and away count together everywhere.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const {Element,tacticNames}=require('./page_stub.cjs');
const ui=path.join(__dirname,'../src/tactics_ui'),read=name=>fs.readFileSync(path.join(ui,name),'utf8');
const results=read('experiment-results.js'),labs=read('tactical-analysis.js'),career=read('save-mode.js');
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
const c=vm.createContext({catalog:{points:{least:100}},structuredClone,esc,select,fmt:x=>Number(x).toFixed(2),pct:x=>(x*100).toFixed(1)+'%',document:page,FM27I18n:{language:'en',translate:x=>x,label:x=>x},FM27Fold:{apply(){}},
 labMatchupNames:{underdog:'劣势',even:'势均力敌',favourite:'优势'},labConditionsSummary:()=>'',bind(){},tacticalReport:()=>'other',$:selector=>all(selector)[0]??null,$$:all,view:'results',selectedJob:null,
 comparedName:(job,group)=>'战术 '+group,isComparison:job=>job.mode==='comparison',toast:text=>toasts.push(text),downloadFile(){},
 api:url=>new Promise((resolve,reject)=>requests.push({url,resolve,reject}))});
c.render=()=>{workspace.innerHTML=c.abReport(c.selectedJob)+c.matchStatistics(c.selectedJob);};
vm.runInContext(tacticNames+labs.slice(labs.indexOf('function sortHeader'),labs.indexOf('const automaticHelp'))
 +results.slice(results.indexOf('const abT95'),results.indexOf('function experimentOverview'))+results.slice(results.indexOf("document.addEventListener('click'"))
 +career.slice(career.indexOf('// Results against each opponent as'),career.indexOf('function careerOpponentTable'))
 +read('tactic-table.js')+read('compare-results.js'),c);
const settle=()=>new Promise(resolve=>setImmediate(resolve));
const text=row=>row.children.map(cell=>cell.text),body=table=>table.querySelector('tbody').querySelectorAll('tr').map(text);
const chosen=menu=>menu.querySelectorAll('option').filter(option=>option.getAttribute('selected')!==null).map(option=>option.text).join();

(async()=>{
// Several tactics -------------------------------------------------------------
const columns=['matches','net','variance','freedom','xg','xga','gf','ga','points'],qualities=['underdog','even','favourite'];
const figures=(net,matches)=>[matches,net,.01,30,1.5+net,1.5,2,1,1.4];
const tables=(matches,shift=0)=>({columns,matches,leader:0,tactics:[.3,.1].map(net=>({figures:figures(net+shift*(net<.2),matches)})),pairs:[[],[[.02,50]]],critical:[null,2.4],
 groups:{opponents:[[.5,.1],[.2,0]].map(row=>row.map(net=>figures(net,matches/2))),matchups:[[-.3,.3,.9],[-.1,.1,.3]].map(row=>row.map(net=>figures(net,matches/3))),
  // Reports saved by an earlier version have these as well.
  venues:[[.6,0],[0,.2]].map(row=>row.map(net=>figures(net,matches/2)))}});
const job=(id,matches=240,status='complete',more={})=>({id,status,tactical_screen:{compare:1,tactics:[{name:'Press'},{name:'Wall'}],opponent_names:['Diamond','Anchor'],opponent_tactics:[null,0],shared:false,drop:false,plan:{each:20},matchups:qualities.map((id,index)=>({id,tested_ca:119+index*10,opponent_ca:138})),
  contexts:[0,1].flatMap(entry=>qualities.flatMap(matchup=>[0,1].map(reverse=>({entry,matchup,reverse})))),...more},
 tactical_report:{...tables(matches),stage:status==='complete'?'done':'play',round:1,rounds:1,dropped:[null,null],behind:[1]}});
const show=next=>{c.selectedJob=next;workspace.innerHTML=c.tacticalReport(next);c.bind();};
const grid=()=>body(c.$('.compare-grid')),split=id=>c.$(`[data-tactic-table="compare-${id}"]`),heads=id=>split(id).querySelector('thead').querySelectorAll('tr').map(cells=>text(cells).map(cell=>cell.replace('↕','').trim())),ranking=()=>body(c.$('.tactic-table')),menu=name=>c.$(`.compare-results [data-split="${name}"]`);
const choose=(name,value)=>{const control=menu(name);control.focus();control.value=value;control.onchange({target:control});};

show(job('one'));
// Under the ranking the table of team qualities, and last the one of the opponents.
const order=()=>c.$$('.compare-results [data-tactic-table]').map(box=>box.getAttribute('data-tactic-table')).slice(1),four=['实得积分','净 xG','xG','对手 xG'];
const row=id=>body(split(id)).map(cells=>cells.map(cell=>cell.trim())),split_by_venue=/主客场|主场|客场|场地/;
assert.deepEqual(order(),['compare-matchups','compare-grid']);assert.deepEqual(c.$$('.compare-results h4').map(title=>title.text),['球队实力','各对手净 xG']);
assert.doesNotMatch(workspace.text,split_by_venue);
assert.deepEqual(grid(),[['Diamond','+0.50','+0.20'],['Anchor','+0.10','0.00']]);
assert.deepEqual(heads('matchups'),[['战术','劣势 CA 119 对 13880 场','势均力敌 CA 129 对 13880 场','优势 CA 139 对 13880 场'],[...four,...four,...four]]);
assert.deepEqual(row('matchups'),[['Press','1.40','-0.30','1.20','1.50','1.40','+0.30','1.80','1.50','1.40','+0.90','2.40','1.50'],
 ['Wall','1.40','-0.10','1.40','1.50','1.40','+0.10','1.60','1.50','1.40','+0.30','1.80','1.50']]);
// The best of each column is marked; xG against is best when least. Equal values are no best.
const marked=id=>split(id).querySelector('tbody').querySelectorAll('tr').map(cells=>cells.children.flatMap((cell,index)=>/compare-best/.test(cell.getAttribute('class')??'')?[index]:[]));
assert.deepEqual(marked('matchups'),[[6,7,10,11],[2,3]]);
const tight=job('tight');tight.tactical_report.groups.matchups[1][0][5]=1.2;show(tight);assert.deepEqual(marked('matchups'),[[6,7,10,11],[2,3,4]]);show(job('one'));
// The table sorts by itself and keeps its order through a refresh; a third click is the order of the ranking again.
const sort=index=>split('matchups').querySelector('thead').querySelectorAll('button')[index].click(),names=()=>row('matchups').map(cells=>cells[0]);
sort(2);assert.deepEqual(names(),['Wall','Press']);
show(job('one',250));assert.deepEqual(names(),['Wall','Press']);sort(2);assert.deepEqual(names(),['Press','Wall']);sort(2);assert.deepEqual(names(),['Press','Wall']);
// A tactic without matches there has dashes.
const fewer=job('fewer');fewer.tactical_report.groups.matchups[0][0][0]=40;show(fewer);assert.match(heads('matchups')[0][1],/40–80 场$/);
const gap=job('gap');gap.tactical_report.groups.matchups[0][0]=null;show(gap);assert.deepEqual(row('matchups')[0].slice(0,5),['Press','—','—','—','—']);
// Nothing to split by: no table and no filter.
show(job('plain',40,'complete',{contexts:[0,1].flatMap(entry=>[0,1].map(reverse=>({entry,matchup:'even',reverse})))}));
assert.deepEqual(order(),['compare-grid']);assert.equal(menu('quality'),null);assert.match(workspace.text,/各对手净 xG/);
// Against one opponent the ranking says it all.
{const one=job('single');one.tactical_screen.opponent_names=['Diamond'];one.tactical_report.groups.opponents=one.tactical_report.groups.opponents.map(row=>row.slice(0,1));show(one);assert.deepEqual(order(),['compare-matchups']);assert.doesNotMatch(workspace.text,/各对手净 xG/);}
assert.equal(requests.length,0);

// The filter. Another experiment starts with everything.
show(job('two'));
assert.deepEqual([chosen(menu('quality')),grid()[0][0]],['全部','Diamond']);assert.equal(menu('venue'),null);
assert.deepEqual(menu('quality').querySelectorAll('option').map(option=>option.text),['全部','劣势','势均力敌','优势']);
const verdict=c.$('.best-verdict').text,csv=c.compareCsv(c.selectedJob);
assert.match(workspace.text,/第一/);assert.match(workspace.text,/落后/);
choose('quality','even');
assert.deepEqual(requests.map(row=>row.url),['/api/jobs/two/split?quality=even']);
// Until the answer is there the old figures stay, are marked as waiting, and are still those of all matches.
assert.equal(c.$('.compare-results').getAttribute('aria-busy'),'true');assert.deepEqual([chosen(menu('quality')),ranking()[0][3]],['势均力敌','240']);assert.equal(focused.at(-1),menu('quality'));
requests[0].resolve(tables(80,.5));await settle();
assert.equal(c.$('.compare-results').getAttribute('aria-busy'),'false');assert.equal(focused.at(-1),menu('quality'),'the keyboard stays on the filter');
// Ranked by the matches shown, without marks; the headline, the ticks and the exports stay those of all matches.
assert.deepEqual(ranking().map(row=>[row[0].replace(/^▸\s*/,'').trim(),row[1],row[3]]),[['Wall','+0.30','80'],['Press','—','80']]);
assert.equal(c.$('.best-verdict').text,verdict);assert.equal(c.compareCsv(c.selectedJob),csv);
assert.deepEqual(c.$$('[data-compare-tick]').map(box=>[box.getAttribute('data-compare-tick'),box.checked]),[['1',false],['0',true]]);
// The quality chosen needs no table of its own, and an opened row does not list it again.
assert.deepEqual(order(),['compare-grid']);
c.$('[data-table-open="0"]').click();assert.deepEqual(ranking().map(row=>row[0]).filter(name=>/^(场地|主客场|球队实力|对手)$/.test(name)),['对手']);
// Without estimated points for these matches the difference is named net xG.
assert.match(c.$('.tactic-table').text,/净 xG，与对照之差/);
assert.equal(requests.length,1,'the rows ask for nothing');
// An answer that comes too late is not shown.
choose('quality','underdog');choose('quality','favourite');
assert.deepEqual(requests.slice(1).map(row=>row.url),['/api/jobs/two/split?quality=underdog','/api/jobs/two/split?quality=favourite']);
requests[2].resolve(tables(40));await settle();requests[1].resolve(tables(41));await settle();
assert.equal(ranking()[0][3],'40');
// What cannot be read puts the filter back to what is shown.
choose('quality','even');requests[3].reject(Error('no'));await settle();
assert.deepEqual([chosen(menu('quality')),ranking()[0][3],toasts.join()],['优势','40','no']);assert.equal(c.$('.compare-results').getAttribute('aria-busy'),'false');
// Everything again needs no answer.
choose('quality','');assert.equal(requests.length,4);assert.equal(ranking()[0][3],'240');assert.match(workspace.text,/第一/);
c.$('[data-table-open="0"]')&&assert.deepEqual(ranking().map(row=>row[0]).filter(name=>/^(场地|主客场|球队实力|对手)$/.test(name)),['球队实力','对手']);

// While matches play the filter stays, and the figures shown stay until those of the new report are there.
show(job('live',60,'running'));choose('quality','even');requests[4].resolve(tables(20));await settle();
show(job('live',60,'running'));assert.equal(requests.length,5);
show(job('live',90,'running'));assert.equal(requests[5].url,'/api/jobs/live/split?quality=even');
assert.deepEqual([chosen(menu('quality')),ranking()[0][3],c.$('.compare-results').getAttribute('aria-busy')],['势均力敌','20','false']);
requests[5].resolve(tables(30));await settle();assert.equal(ranking()[0][3],'30');
// Estimated points of a part; only a run with nothing but home matches has them per home match.
const rated=matches=>{const made=tables(matches);made.tactics.forEach((row,index)=>{row.estimate=[0,-.25][index];});return made;};
show(job('points',300));choose('quality','even');requests.at(-1).resolve(rated(100));await settle();
assert.match(c.$('.tactic-table').text,/估计积分，与对照之差/);assert.doesNotMatch(workspace.text,split_by_venue);assert.equal(ranking()[1][1],'-0.25');requests.pop();
const home=job('home',300,'complete',{contexts:[0,1].map(entry=>({entry,matchup:'even',reverse:0}))});Object.assign(home.tactical_report,rated(300));show(home);
assert.match(c.$('.tactic-table').text,/主场估计积分，与对照之差/);
// An answer for an experiment that is no longer on the page changes nothing on it.
show(job('live',100,'running'));show(job('two'));const before=workspace.text;requests[6].resolve(tables(50));await settle();assert.equal(workspace.text,before);

// Two tactics -----------------------------------------------------------------
const stats=xg=>({xg,shots:10,shots_on_target:4,passes:400,completed_passes:300,possession:.5});
const played=[];
for(const [q,quality] of qualities.entries())for(const entry of [0,1])for(const venue of ['H','A'])for(const seed of [1,2,3,4])for(const group of ['A','B']){
 const gain=(group==='B')*(1-q)*(venue==='H'?1:-.5),teams=[stats(1+seed/10+gain+(group==='B')*(seed%2)/5),stats(1+entry/5)],score=[1+(gain>0),1];
 played.push({quality,venue,run:{variant:`${group}_${q}_${entry}_${venue}`,seed,tactic_pool_entry:{index:entry,name:['Diamond','Anchor'][entry]},
  result:{score:venue==='A'?score.reverse():score},statistics:{teams:venue==='A'?teams.reverse():teams}}});
}
const pair=(id,part=()=>true,matchups=qualities)=>({id,mode:'comparison',status:'complete',runs:played.filter(part).map(row=>row.run),run_conditions:{matchups:matchups.map(name=>({id:name,tested_ca:138,opponent_ca:119}))},
 schedule:Object.fromEntries(played.map(({quality,venue,run})=>[run.variant,{group:run.variant[0],venue,tested_side:+(venue==='A'),opponent_key:run.variant.split('_')[2],matchup:quality}])),
 opponent_metrics:{0:{A:{n:1},B:{n:1}},1:{A:{n:1},B:{n:1}}}});
const filter=(name,value)=>{const control=c.$('.ab-filter').querySelector(`[data-split="${name}"]`);control.value=value;listeners.change.forEach(run=>run({target:control}));};
const named=title=>c.$$('.ab-report table').find(table=>table.querySelector('thead').text.startsWith(title));
const summary=()=>body(c.$('.ab-summary'));
c.selectedJob=pair('ab');c.render();
assert.deepEqual(['球队实力','对手战术'].map(title=>body(named(title)).map(row=>row[0].replace(/^▸\s*/,''))),
 [['劣势 CA 138 对 119','势均力敌 CA 138 对 119','优势 CA 138 对 119'],['Diamond','Anchor']]);
assert.doesNotMatch(workspace.text,split_by_venue);
const best=c.$('.ab-verdict').text;
// The tables under a filter are those of an experiment with only these matches.
for(const quality of ['underdog','favourite']){
 const shown=()=>[summary(),body(named('球队实力')),body(named('对手战术')),body(c.$('.stat-compact'))].map(rows=>rows.map(row=>row.map(cell=>cell.replace(/^▸\s*/,''))));
 c.selectedJob=pair('only'+quality,row=>row.quality===quality,[quality]);c.render();const wanted=shown();
 c.selectedJob=pair('ab');c.render();filter('quality',quality);
 assert.deepEqual(shown(),wanted,quality);assert.equal(c.$('.ab-verdict').text,best);assert.equal(summary()[0][1],'16');
 assert.equal(focused.at(-1).getAttribute('data-split'),'quality');
}
// Results against the save's opponents, which the server gives for all matches, are worked out for these.
const metrics=c.careerOpponentMetrics(c.selectedJob)[1];
assert.deepEqual([metrics.A.n,metrics.B.n,metrics.A.pass_completion,metrics.A.shots,metrics.A.win_rate],[8,8,.75,10,0]);
// The filter has its own estimated points, if the server could work them out for its matches.
const gaps={...pair('rated'),points_gap:[.1,.02,.18],points_gaps:{'':[.1,.02,.18],'quality=even':[.15,-.1,.4],'quality=favourite':null}};
c.selectedJob=gaps;c.render();assert.doesNotMatch(c.$('.ab-filter').text,/估计积分/);assert.match(c.$('.ab-verdict').text,/每场约 \+0\.10/);
filter('quality','even');assert.match(c.$('.ab-filter').text,/所选比赛的估计积分，B − A： 每场约 \+0\.15（95% 区间 -0\.10 ～ \+0\.40）/);assert.match(c.$('.ab-verdict').text,/每场约 \+0\.10/);
assert.match(c.$('.ab-filter').text,/结论按全部比赛得出，不随筛选改变。$/);
// Too few matches for an estimate: the reason stands in its place, and the verdict names what it rests on.
filter('quality','favourite');assert.doesNotMatch(c.$('.ab-filter').text,/所选比赛的估计积分/);assert.match(c.$('.ab-filter').text,/结论按全部比赛得出，不随筛选改变。 按此筛选每套不足 100 场：没有估计积分。$/);assert.match(c.$('.ab-verdict').text,/每场约 \+0\.10/);
filter('quality','');assert.doesNotMatch(c.$('.ab-filter').text,/结论按全部比赛/);
// Another experiment starts with everything, and one without a choice has no filter.
c.selectedJob=pair('later');c.render();assert.equal(summary()[0][1],'48');
const lone=pair('lone',row=>row.quality==='even'&&row.venue==='H',['even']);lone.schedule=Object.fromEntries(Object.entries(lone.schedule).filter(([,game])=>game.venue==='H'));
c.selectedJob=lone;c.render();assert.equal(c.$('.ab-filter'),null);
assert.doesNotMatch(workspace.text,/NaN|undefined|null/);
console.log('Split by team quality verified');
})().catch(error=>{console.error(error.stack.slice(0,1500));process.exit(1);});
