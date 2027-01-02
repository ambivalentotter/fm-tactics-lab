// What Run plays from the tactic list, and the comparison of several tactics: the ranking, the grid, more matches and the export.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),{tacticNames}=require('./page_stub.cjs');
const ui=path.join(__dirname,'../src/tactics_ui'),read=name=>fs.readFileSync(path.join(ui,name),'utf8');
const results=read('experiment-results.js'),labs=read('tactical-analysis.js'),form=read('tactic-experiment.js'),pool=read('tactic-pool.js');
const fields={'#seed-mode':{value:'fixed'},'#seed':{value:'42'},'#workers':{value:'4'},'#count':{value:'100',checkValidity:()=>true},'#run-venues':{value:'both'},'#quick-score-mode':{checked:false},'#execution-enabled':{checked:false},'.runbar':{addEventListener(){}}};
const tactic=name=>({tactic_name:'x',mentality:name.length,instructions:{},phases:[]});
const rows=['One','Two','Three'].map(name=>({name,tactic:tactic(name)}));
const c=vm.createContext({catalog:{points:{least:100}},select:(options,value,attributes)=>`<select ${attributes}></select>`,structuredClone,esc:String,fmt:x=>Number(x).toFixed(2),FM27I18n:{language:'en',translate:x=>x,label:x=>x},
 labMatchupNames:{even:'实力相当',underdog:'弱队'},labConditionsSummary:()=>'',bind(){},tacticalReport:()=>'other',$:key=>fields[key]??null,$$:()=>[],view:'other',
 localStorage:{getItem:()=>null},history:[],openTacticList(){},poolDefaults:()=>({profile:'p'}),runQualities:()=>c.qualities,qualities:['even','underdog'],saveMode:'free',tacticListDialog:null,clone:value=>structuredClone(value),
 state:{rules:'lab',teams:[{name:'A',players:[1],tactic_name:'board'},{name:'B'}]},ticked:{test:rows,opponent:rows.slice(1)}});
c.tacticsTaking=box=>c.ticked[box];
Object.assign(c,{playsList:()=>true,runPlan:()=>({tests:c.ticked.test,opponents:c.ticked.opponent,compares:false}),drawRunBoard(){}});
vm.runInContext(tacticNames+labs.slice(labs.indexOf('function sortHeader'),labs.indexOf('const automaticHelp'))
 +results.slice(results.indexOf('const abT95'),results.indexOf('// Matches from the tested team'))
 +results.slice(results.indexOf('const abNumber'),results.indexOf('function abVerdict'))+read('tactic-table.js')+read('compare-results.js')
 +pool.slice(pool.indexOf('function poolAllocate'),pool.indexOf('\n}',pool.indexOf('function poolAllocate'))+2)+form+';this.choose=value=>{tacticTest={...tacticTest,...value};};',c);
const plain=value=>JSON.parse(JSON.stringify(value));

(async()=>{
// Nothing ticked: the two teams on the board, as they are.
const run=async()=>{const [url,body]=await c.tacticRun({scenario:c.clone(c.state),count:100,workers:4,seed_mode:'fixed',first_seed:42,matchups:['even','underdog'],home_away:true});return [url,plain(body)];};
c.ticked={test:[],opponent:[]};
let [url,sent]=await run();assert.deepEqual([url,sent.scenario.teams[0].tactic_name,sent.reference,sent.count],['/api/run','board',undefined,100]);
// One ticked tactic is worn by the home team; its players stay.
c.ticked.test=rows.slice(0,1);[url,sent]=await run();
assert.deepEqual([url,sent.scenario.teams[0].tactic_name,sent.scenario.teams[0].players,sent.reference],['/api/run','One',[1],undefined]);
assert.equal(c.state.teams[0].tactic_name,'board');
// Two: both play the same seeds; the one higher in the list comes first.
c.ticked.test=rows.slice(0,2);[url,sent]=await run();
assert.deepEqual([url,sent.reference.teams[0].tactic_name,sent.scenario.teams[0].tactic_name],['/api/run','One','Two']);
// Three or more: one comparison of all of them, against the ticked opponents or the away team of the board.
c.ticked.test=rows;c.choose({drop:true});[url,sent]=await run();
assert.deepEqual([url,sent.plan,sent.tactics.map(row=>row.name),sent.opponents,sent.scenario.away_tactic_pool.enabled],['/api/run-tactical-screen','compare',['One','Two','Three'],['current'],false]);
c.ticked.opponent=rows.slice(1);[url,sent]=await run();
assert.deepEqual([sent.opponents,sent.scenario.away_tactic_pool.entries.map(row=>row.name),sent.scenario.away_tactic_pool.enabled],['pool',['Two','Three'],true]);
assert.deepEqual([sent.matches,sent.drop,sent.home_away,sent.players,sent.matchups,sent.first_seed,sent.workers],[400,true,true,'automatic',['even','underdog'],42,4]);
// The counts beside the ticks: one or two tactics follow the shares, more meet every opponent equally often.
const size=(tests,weights,count=100)=>{c.ticked={test:rows.slice(0,tests),opponent:weights.map(weight=>({...rows[0],weight}))};fields['#count'].value=String(count);const {against,matches,total}=c.tacticRunSize();return plain([against,matches,total]);};
c.qualities=[];fields['#run-venues'].value='';
assert.deepEqual(size(0,[]),[[100],100,100]);assert.deepEqual(size(1,[3,1]),[[75,25],100,100]);assert.deepEqual(size(2,[3,1]),[[75,25],100,200]);
assert.deepEqual(size(3,[3,1]),[[50,50],100,300]);assert.deepEqual(size(1,[1,1,1],2),[[1,1,0],2,2]);assert.deepEqual(size(3,[1,1,1],2),[[2,2,2],6,18]);
c.qualities=['even','underdog'];fields['#run-venues'].value='both';assert.deepEqual(size(1,[3,1]),[[300,100],400,400]);

// The results: three tactics against two opponents, one of them a tested tactic.
const columns=['matches','net','variance','freedom','xg','xga','gf','ga','points'],figures=(net,matches=40,variance=.01)=>[matches,net,variance,30,1.5+net,1.5,2,1,1.4];
const job=(stage='done',status='complete')=>({id:'j'+stage+status,status,tactical_screen:{compare:1,tactics:[{name:'Wing'},{name:'Press'},{name:'Block'}],opponent_names:['Press','Wall'],opponent_tactics:[1,null],
 contexts:[{matchup:'even',reverse:0},{matchup:'even',reverse:1},{matchup:'underdog',reverse:0},{matchup:'underdog',reverse:1}],plan:{each:10},shared:true,drop:false},
 tactical_report:{stage,matches:120,round:1,rounds:1,dropped:[null,null,null],columns,leader:1,behind:[0],
  tactics:[{figures:figures(-.4)},{figures:figures(.3)},{figures:figures(.2)}],pairs:[[],[[.02,50]],[[.02,50],[.02,50]]],
  groups:{matchups:[-.4,.3,.2].map(net=>[figures(net),figures(net)]),venues:[0,1,2].map(()=>[figures(.1),figures(.2)]),opponents:[[figures(-.5),figures(-.3)],[figures(0,10,0),figures(.6)],[figures(.1),null]]}}});
const text=html=>html.replace(/<[^>]*>/g,' ').replace(/\s+/g,' ').trim(),done=job();
let html=c.tacticalReport(done);
assert.doesNotMatch(html,/NaN|undefined|null/);assert.doesNotMatch(html,/共同情境/);
assert.match(text(html),/Press 净 xG 最高。 未明显落后（1 套）： Block/);
const order=html=>[...html.split('compare-split')[0].matchAll(/class="tactic-name"[^>]*>(\w+)/g)].map(x=>x[1]).join();
assert.equal(order(html),'Press,Block,Wing');
// Behind is the verdict when all matches are done; nothing can be added before.
assert.equal(html.match(/>落后</g).length,1);assert.match(html,/继续比赛（2）/);assert.equal(html.match(/data-compare-tick="\d" checked/g).length,2);
const playing=c.tacticalReport(job('search','running'));
assert.doesNotMatch(playing,/>落后<|data-compare-more/);assert.equal(playing.match(/>目前落后</g).length,1);assert.doesNotMatch(html,/目前|还会变化/);
assert.match(playing,/best-verdict unclear" title="还会变化：全部比赛完成后才有最终结论。">/);assert.match(text(playing),/Press 目前净 xG 领先。/);
// The colour of the headline says that all others are behind so far. A dropped tactic is marked as dropped; a stopped run no longer changes.
{
 const live=job('play','paused');live.tactical_report.behind=[0,2];live.tactical_report.dropped=[1,null,null];const shown=c.tacticalReport(live);
 assert.match(shown,/best-verdict better" title=/);assert.match(shown,/明显落后，第 1 轮后淘汰/);assert.equal(shown.match(/>目前落后</g).length,1);
 const stopped=c.tacticalReport(job('play','cancelled'));assert.match(stopped,/目前落后/);assert.doesNotMatch(stopped,/还会变化/);
}
// A page opened while it played ticks the right tactics once it is done.
const same={...done,id:'later'};c.tacticalReport({...job('search','running'),id:'later'});assert.match(c.tacticalReport(same),/继续比赛（2）/);
// A difference has the sign of the row, whichever tactic is the reference.
const difference=(reference,tactic)=>{c.compareView(done).reference=String(reference);return plain(c.compareModel(done)).rows.find(row=>row.id===String(tactic)).difference;};
assert.ok(Math.abs(difference(0,1).value-.7)<1e-9);assert.ok(Math.abs(difference(1,0).value+.7)<1e-9);assert.equal(difference(1,1),null);
c.compareView(done).reference='';c.compareView(done).open.add('1');html=c.tacticalReport(done);
assert.match(html,/实力相当/);assert.doesNotMatch(html,/在主场|主客场/);
// The grid: a tactic against itself is named as such, and a cell without matches is a dash.
assert.match(html,/title="同一套战术">0\.00/);assert.match(html,/<td>—<\/td>/);assert.match(html,/95% 区间 \+0\.40 ～ \+0\.80 · 40 场/);
const csv=c.compareCsv(done).split('\r\n');
assert.equal(csv.length,4+1+1+6);assert.match(csv[1],/^"Press"/);assert.match(csv[6],/"Press","Press","10"/);
assert.equal(c.tacticalReport({tactical_screen:{}}),'other');
// Early leaving, and after how many matches it was switched, on the page and in the exported table.
const dropping=(drop,...changes)=>{const made=job();Object.assign(made.tactical_screen,{drop},changes.length?{drop_changes:changes.map(([on,matches])=>({on,matches}))}:{});
 return [plain(c.compareDrop(made.tactical_screen)),/每套 20|每套 40/.test(text(c.tacticalReport(made)))&&text(c.tacticalReport(made)).match(/每套 40 场([^共]*)/)?.[1].trim(),c.compareCsv(made).split('\r\n').slice(12)];};
assert.deepEqual(dropping(false),[[],'',[]]);
assert.deepEqual(dropping(true),[['提前淘汰'],'· 提前淘汰',['','"提前淘汰"']]);
assert.deepEqual(dropping(true,[true,0])[0],['提前淘汰']);assert.deepEqual(dropping(false,[false,0])[0],[]);
assert.deepEqual(dropping(true,[true,48]),[['第 48 场后开启提前淘汰'],'· 第 48 场后开启提前淘汰',['','"第 48 场后开启提前淘汰"']]);
assert.deepEqual(dropping(false,[false,48])[0],['提前淘汰','第 48 场后关闭提前淘汰']);
// More matches: not once early leaving was switched on during play, nor in runs of older versions that dropped tactics.
{const can=more=>{const made=job();Object.assign(made.tactical_screen,more);return /data-compare-more/.test(c.tacticalReport(made));};
 assert.deepEqual([can({drop:false}),can({drop:true}),can({drop:true,looks:[1,2]}),can({drop:false,looks:[1]})],[true,false,false,false]);
 const plan={...job().tactical_screen.plan,looks:[5,10],rounds:3};assert.deepEqual([can({drop:true,plan}),can({drop:true,looks:[1,2],plan})],[true,true]);}
// Against the leader, a range as wide as the verdict asks for; against any other tactic the plain one.
const wide=c.tacticRange({value:-.1,variance:.01,freedom:50,critical:3},'value');assert.ok(Math.abs(wide[0]+.4)<1e-9&&Math.abs(wide[1]-.2)<1e-9);
assert.ok(c.tacticRange({value:-.1,variance:.01,freedom:50},'value')[1]<.11);
const limits=job();limits.tactical_report.critical=[3,null,3];
assert.equal(c.compareDifference(limits.tactical_report,0,1).critical,3);assert.ok(!c.compareDifference(limits.tactical_report,0,2).critical);
// The heading of that range says why it is wider, and only there.
{
 const note=/<th title="同时比较多套战术，所以比单独比较两套时的区间更宽。" aria-sort="none"><button[^>]*data-table-sort="delta-range">差值 95% 区间/;limits.id='limits';
 assert.match(c.tacticalReport(limits),note);assert.doesNotMatch(c.tacticalReport(done),note);
 c.compareView(limits).reference='0';assert.doesNotMatch(c.tacticalReport(limits),note);
}
// Sorted by the difference, the chosen reference leads or closes the ranking, wherever it stands itself.
{
 const sorted=job(),view=c.compareView(Object.assign(sorted,{id:'sorted'}));view.reference='2';
 for(const key of ['delta','delta-range'])for(const [direction,want] of [[-1,'Block,Press,Wing'],[1,'Wing,Press,Block']]){
  view.sort={key,direction};assert.equal(order(c.tacticalReport(sorted)),want,key+direction);
 }
}
// Estimated points rank, name the leader and the unit, whatever the net xG says; the xG difference stays in its column.
{
 const points=job();Object.assign(points.tactical_report,{leader:2,behind:[1]});points.id='points';
 points.tactical_report.tactics.forEach(row=>{row.figures[0]=120;row.estimate=[-.05,-.12,0][points.tactical_report.tactics.indexOf(row)];});
 const shown=c.tacticalReport(points);
 assert.equal(order(shown),'Block,Wing,Press');assert.match(text(shown),/Block 估计积分最高。 未明显落后（1 套）： Wing/);assert.match(shown,/估计积分，与对照之差/);assert.doesNotMatch(shown,/100 场。/);
 assert.ok(Math.abs(plain(c.compareModel(points)).rows[2].difference.value+.12)<1e-9);assert.match(shown,/\+0\.30/);
 points.tactical_screen.contexts.forEach(row=>{row.reverse=0;});assert.match(c.tacticalReport(points),/主场估计积分，与对照之差/);
 assert.match(c.tacticalReport(done),/净 xG，与对照之差/);assert.match(c.tacticalReport(done),/估计积分需要每套至少 100 场。/);
 // A run of an older version that dropped tactics is shown, and cannot go on.
 const older=job();older.id='older';older.tactical_screen.drop=true;assert.doesNotMatch(c.tacticalReport(older),/data-compare-more/);
 older.tactical_screen.plan.looks=[5];assert.match(c.tacticalReport(older),/data-compare-more/);
}
// The range before a run: net xG below 100 matches, then estimated points, read off between two sizes of the server's list.
c.catalog={points:{least:100,xg:Array(100).fill(.53),ranges:{even:[[100,.2],[200,.14],[400,.1]],underdog:[[100,.1],[200,.07],[400,.05]]}}};c.qualities=[];
assert.deepEqual([50,100,200,400].map(matches=>c.usualRange(matches)),['0.53','0.20','0.14','0.10']);assert.equal(c.usualRange(141),'0.17');
c.qualities=['even','underdog'];assert.equal(c.usualRange(100),'0.16');
// A part of the matches too small for estimated points shows xG, and says why; the headline still counts all matches.
{
 const whole=job();whole.id='whole';whole.tactical_report.tactics.forEach((row,index)=>{row.figures[0]=120;row.estimate=[-.3,0,-.1][index];});
 const reason=/按此筛选每套不足 100 场：改为显示净 xG 差。/,rests=/结论按全部比赛得出，不随筛选改变。/;
 let shown=text(c.tacticalReport(whole));assert.doesNotMatch(shown,reason);assert.doesNotMatch(shown,rests);
 Object.assign(c.compareView(whole),{filter:{quality:'even'},part:{filter:{quality:'even'},table:job().tactical_report}});
 shown=text(c.tacticalReport(whole));assert.match(shown,reason);assert.match(shown,rests);assert.match(shown,/Press 估计积分最高。/);
 // The same while matches are still played.
 Object.assign(whole,{status:'running'});whole.tactical_report.stage='play';
 shown=text(c.tacticalReport(whole));assert.match(shown,/Press 目前估计积分领先。/);assert.match(shown,reason);assert.match(shown,rests);
}
// The line under the tables gives the matches played: the plan at first, then what each tactic has, with both ends.
{
 const line=job=>/· 每套 (.*?) 场/.exec(text(c.tacticalReport(job)))[1],again=job();again.id='again';
 assert.equal(line(again),'40');
 again.tactical_report.tactics[1].figures=figures(.3,160);assert.equal(line(again),'40–160');
 assert.equal(line({...again,id:'again1',status:'running'}),'40');
 assert.equal(line({...again,id:'again2',status:'running',tactical_screen:{...again.tactical_screen,more:[{tactics:[1],each:30}]}}),'40–160');
}
console.log('Tactic comparison verified');
})().catch(error=>{console.error(error);process.exit(1);});
