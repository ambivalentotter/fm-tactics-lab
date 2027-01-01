// Detailed analysis on the results page: when it is worked out, that its totals are those of the
// A/B card, how often its 95% ranges miss, what it says without player events, and its English text.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const ui=path.join(__dirname,'../src/tactics_ui'),read=name=>fs.readFileSync(path.join(ui,name),'utf8');
const part=(text,from,to)=>text.slice(text.indexOf(from),text.indexOf(to));

async function page(language='en',stored={}){
 const listeners={},box={innerHTML:''},requests=[],card={open:false,dataset:{abDetails:'analysis'}};
 const context={window:{},navigator:{language},view:'results',selectedJob:null,stored,requests,box,card,listeners,
  document:{addEventListener:(name,run)=>(listeners[name]??=[]).push(run),body:null,activeElement:null,documentElement:{nodeType:1,childNodes:[],matches:()=>false,hasAttribute:()=>false}},
  MutationObserver:class{observe(){}disconnect(){}},fetch:async()=>({ok:true,json:async()=>({language})}),
  localStorage:{getItem:key=>stored[key]??null,setItem:(key,value)=>stored[key]=value},
  $:selector=>selector==='#detailed-analysis'?box:selector==='[data-ab-details="analysis"]'?card:null,$$:()=>[],
  setTimeout,resultsView:()=>'BASE',bind(){},eventPosition:code=>code,resultPlayerName:row=>row.name};
 vm.createContext(context);
 for(const file of ['desktop-transport.js','i18n-messages.js','i18n-en.js','i18n.js'])vm.runInContext(read(file),context);
 await context.window.FM27I18n.ready;
 context.api=url=>new Promise((resolve,reject)=>requests.push({url,resolve,reject}));
 const app=read('app.js'),results=read('experiment-results.js'),labs=read('tactical-analysis.js');
 vm.runInContext('var FM27I18n=window.FM27I18n;'+part(app,'const esc=','\nconst pct=')+'\n'+/const pct=.*/.exec(app)[0],context);
 vm.runInContext(part(labs,'function sortHeader','const automaticHelp')+part(results,'const abT95','function experimentOverview')+part(app,'function isComparison','function variantLabel')
  +read('enhanced-analytics.js')+';Object.assign(globalThis,{detailedAnalysis,abMatches,abTactic,abPoints,detailsShown,abFilters})',context);
 return context;
}
const settle=()=>new Promise(resolve=>setImmediate(resolve));
const toggle=(c,open)=>{c.card.open=open;c.detailsShown.set('analysis',open);for(const run of c.listeners.toggle)run({target:c.card});};

const stats=(xg,shots=10)=>({xg,shots,shots_on_target:4,passes:400,completed_passes:300,possession:.5});
const played=(variant,seed,score,xg,more={})=>({variant,seed,result:{score},statistics:{teams:xg.map(value=>stats(value))},events:{collected:false,cards:[]},...more});
const band=(name,scored,conceded)=>({band:name,scored,conceded,scored_38:scored*3.8,conceded_38:conceded*3.8});
const person=(name,position,group,more={})=>({name,position,position_group:group,variant:'B_0_H',side:0,native_id:7,matches:4,minutes:320,goals:2,assists:1,own_goals:0,yellow:1,red:0,goals_90:.5625,assists_90:.28125,yellow_90:.28125,red_90:0,condition:81.2,...more});
const group=(more={})=>({matches:16,events:16,goals_used:16,cards_used:16,bands:{matches:16,unknown:0,rows:['1–15','16–30','31–45+','46–60','61–75','76–90+'].map((name,i)=>band(name,i,2))},
 players:[person('Nine','ST','FWD'),person('One','GK','GK',{goals:0,assists:0,goals_90:0,native_id:1}),person('Late','AMC','AM',{minutes:null,goals_90:null,assists_90:null,yellow_90:null,red_90:null})],...more});
// Four opponents home and away on two seeds, two leagues; the away side is the second team.
function job(change={}){
 const schedule={},runs=[];
 for(const team of 'AB')for(let club=0;club<4;club++)['H','A'].forEach((venue,side)=>{
  const label=`${team}_${club}_${venue}`;
  schedule[label]={group:team,tested_side:side,venue,opponent:'Club '+club,opponent_key:'club-'+club,league_key:club%2,league_name:['First League','Second League'][club%2]};
  for(const seed of [1,2]){
   const own=(team==='B')+(seed===2&&club%2),score=[own,club===3?2:0],xg=[1+own*.3+seed/10,.8+club/10],cards=[{card:'yellow',player:{side}},{card:'second_yellow',player:{side:1-side}}];
   runs.push(played(label,seed,side?score.reverse():score,side?xg.reverse():xg,{events:{collected:true,cards}}));
  }
 });
 return {id:'one',status:'complete',completed:runs.length,mode:'comparison',experiment_type:'save_opponents',schedule,runs,...change};
}
const answer=(more={})=>({groups:{A:group(),B:group()},strength:[{id:'stronger',keys:['club-3','club-2'],names:['Club 3','Club 2']},{id:'weaker',keys:['club-1','club-0'],names:['Club 1','Club 0']}],...more});
const cells=(html,row)=>[...html.split(new RegExp(`<tr><th scope="row"[^>]*>${row}</th>`))[1].split('</tr>')[0].matchAll(/<td>(.*?)<\/td>/g)].map(cell=>cell[1]);

(async()=>{
 const c=await page(),analysis=c.detailedAnalysis;
 // Closed: nothing is asked for. Running, labs and seasons: not offered or not yet.
 c.selectedJob=job();
 assert.match(c.resultsView(),/^BASE<details class="card ab-more" data-ab-details="analysis" /);
 c.bind();assert.equal(c.requests.length,0);
 for(const other of [{tactical_screen:{}},{attribute_screen:{}},{experiment_type:'season'},{experiment_type:'setpiece_episode'},{completed:0}])assert.equal(analysis.offered(job(other)),false);
 c.selectedJob=job({status:'running'});toggle(c,true);
 assert.equal(c.requests.length,0);assert.match(c.box.innerHTML,/比赛结束后可以查看/);
 // Opened: one request, however often the page is redrawn, then the figures in the page and in later redraws.
 c.selectedJob=job();toggle(c,true);toggle(c,true);c.bind();
 assert.deepEqual(c.requests.map(request=>request.url),['/api/jobs/one/analytics']);
 assert.match(c.resultsView(),/正在分析比赛/);
 c.requests[0].resolve(answer());await settle();
 assert.match(c.box.innerHTML,/己方球员/);assert.ok(c.resultsView().includes(c.box.innerHTML));
 c.bind();assert.equal(c.requests.length,1);
 // Another number of matches is worked out again.
 const more=job();more.completed=99;c.selectedJob=more;c.bind();assert.equal(c.requests.length,2);
 // An error is shown with a retry, and not asked again by a redraw.
 c.requests[1].reject(Error('Could not read'));await settle();
 assert.match(c.box.innerHTML,/Could not read <button[^>]*data-analysis="retry:1"/);
 c.bind();c.resultsView();assert.equal(c.requests.length,2);
 analysis.choose('retry:1');assert.equal(c.requests.length,3);
 c.requests[2].resolve(answer());await settle();assert.match(c.box.innerHTML,/己方球员/);

 // The filter above the tables of two tactics holds here as well.
 {
 const part=await page();part.abFilters.set('one',{quality:'even'});const sorted=job({run_conditions:{matchups:[{id:'even'},{id:'underdog'}]}});
 for(const game of Object.values(sorted.schedule))game.matchup=game.opponent_key<'club-2'?'even':'underdog';
 part.selectedJob=sorted;toggle(part,true);
 assert.equal(part.requests[0].url,'/api/jobs/one/analytics?quality=even');part.requests[0].resolve(answer());await settle();
 assert.match(part.box.innerHTML,/<tbody><tr><th scope="row">[^<]*<\/th><td>8<\/td>/);
 }

 // The totals are those of the A/B card: with several qualities of unequal size, and with two rounds.
 const uneven=job({schedule:Object.fromEntries(['A','B'].flatMap(team=>['even','underdog'].map((matchup,i)=>[`${team}_${i}_H`,{group:team,tested_side:0,venue:'H',opponent_key:'opponent',matchup}]))),
  run_conditions:{matchups:[{id:'even'},{id:'underdog'}]}});
 uneven.runs=['A','B'].flatMap(team=>[[0,[1,2,3,4,5,6]],[1,[1,2]]].flatMap(([quality,seeds])=>seeds.map(seed=>played(`${team}_${quality}_H`,seed,[(seed*7+quality)%3,quality],[1+seed/7+(team==='B')*.2,1+quality]))));
 const rounds={...uneven,test_rounds:[{seeds:[1,2]},{seeds:[3,4,5,6]}]};
 for(const item of [job(),uneven,rounds]){
  const {matches}=c.abMatches(item),tables=analysis.teamTables(item,answer());
  for(const team of ['A','B']){
   const own=c.abTactic(matches.filter(match=>match.group===team)),{values,ranges}=tables.totals[team];
   assert.deepEqual([values.n,values.gf,values.ga,values.xg,values.xga,values.xgd,values.points],[own.n,own.gf,own.ga,own.xg,own.xga,own.xgd,own.points*38]);
   assert.deepEqual(ranges.xgd,own.range);
  }
 }
 assert.equal(analysis.teamTables(rounds,answer()).totals.B.values.n,4);

 // Rows by strength and league, by hand for tactic B.
 const [strength,league]=analysis.teamTables(job(),answer()).sections('B');
 const counts=section=>[...section.rows].map(row=>[row.label,row.values.n]);
 assert.deepEqual(counts(strength),[['较强的对手',8],['较弱的对手',8]]);
 assert.deepEqual(counts(league),[['First League',8],['Second League',8]]);
 // Club 3 scores twice against one or two goals: a loss and a draw. Club 2 never scores.
 const [strong,weak]=strength.rows;
 assert.deepEqual([strong.values.win,strong.values.draw,strong.values.loss,strong.values.points],[.5,.25,.25,1.75*38]);
 assert.deepEqual([weak.values.win,weak.values.clean],[1,1]);assert.equal(weak.ranges.points??null,null);
 assert.deepEqual([strong.values.yellow,strong.values.red,strong.values.otherYellow],[1,0,1]);
 // One opponent, no league: no rows to compare.
 assert.deepEqual(Object.keys(analysis.teamTables(uneven,answer({strength:[]})).sections('B')),[]);
 // Cards that failed their check do not count as none.
 const unchecked=job();for(const run of unchecked.runs)run.events.cards_verified_against_native_totals=false;
 assert.equal(analysis.teamTables(unchecked,answer()).totals.B.values.yellow,null);

 // 600 experiments, all with the same known chances: the 95% ranges of points and net xG miss in about 5%.
 let state=27;const random=()=>(state=(state*48271)%2147483647)/2147483647,normal=()=>Math.sqrt(-2*Math.log(random()))*Math.cos(2*Math.PI*random());
 const truth=38*(3*.4+.25);
 for(const size of [10,60]){
  const missed={points:0,xgd:0};
  for(let experiment=0;experiment<600;experiment++){
   const matches=Array.from({length:size},(_,seed)=>{const luck=random(),[gf,ga]=luck<.4?[1,0]:luck<.65?[1,1]:[0,1];return {seed,key:'x',venue:'H',qualities:1,gf,ga,xg:1.4+normal(),xga:1.2+normal()};});
   const {ranges}=analysis.teamRow(matches);
   missed.points+=!(ranges.points[0]<=truth&&truth<=ranges.points[1]);missed.xgd+=!(ranges.xgd[0]<=.2&&.2<=ranges.xgd[1]);
  }
  for(const [name,count] of Object.entries(missed))assert.ok(count/600>=.03&&count/600<=.08,`${name} with ${size} matches: ${count/6}% missed`);
 }
 // One match, or only equal results, gives no range.
 const single=analysis.teamRow([{seed:1,key:'x',venue:'H',qualities:1,gf:1,ga:0,xg:1,xga:0}]);
 assert.deepEqual([single.values.points,single.ranges.points??null,single.ranges.xgd],[114,null,null]);

 // The table: chosen columns, ranges beside points and net xG, no verdict and no colour for one.
 c.selectedJob=more;analysis.choose('preset:overview');
 let html=c.box.innerHTML;
 assert.equal(cells(html,'战术 B').length,8);assert.match(cells(html,'战术 B')[1],/^\d+\.\d <small>\d+\.\d ～ \d+\.\d<\/small>$/);
 assert.match(cells(html,'战术 B')[6],/^\+0\.\d\d <small>.* ～ .*<\/small>$/);
 assert.doesNotMatch(html,/显著|标准差|赛季|ab-delta|NaN|undefined|null/);
 assert.match(html,/A 与 B 是否有差别，由上方的对比表检验/);assert.match(html,/出现个别突出的行是正常的/);
 assert.match(html,/data-fold-key="analysis columns"/);
 analysis.choose('preset:all');assert.equal(cells(c.box.innerHTML,'战术 A').length,24);
 analysis.choose('team:gf',false);assert.equal(cells(c.box.innerHTML,'战术 A').length,23);
 assert.doesNotMatch(c.box.innerHTML,/data-analysis="preset:\w+" aria-pressed="true"/);
 // Players: sorting puts missing values last, the position filter works, the choice is kept.
 analysis.choose('sort:goals_90');
 const order=()=>[...c.box.innerHTML.matchAll(/<th scope="row" translate="no">(Nine|One|Late)</g)].map(found=>found[1]).join();
 assert.equal(order(),'Nine,One,Late');analysis.choose('sort:goals_90');assert.equal(order(),'One,Nine,Late');
 assert.match(c.box.innerHTML,/只计首发，不算每 90 分钟数据/);
 analysis.choose('place:GK');assert.equal(order(),'One');analysis.choose('place:DEF');assert.match(c.box.innerHTML,/这个位置没有球员出场/);
 const again=await page('en',c.stored);again.selectedJob=job();toggle(again,true);again.requests[0].resolve(answer());await settle();
 assert.equal(cells(again.box.innerHTML,'战术 A').length,23);assert.match(again.box.innerHTML,/data-analysis="place:DEF" aria-pressed="true"/);
 // Settings that cannot be read, or name columns that no longer exist, do not break the page.
 for(const value of ['{','null','{"team":["points_38_sd"],"player":3,"sort":{"key":"x"},"place":"X"}']){
  const other=await page('en',{'fm27-analysis':value});other.selectedJob=job();toggle(other,true);other.requests[0].resolve(answer());await settle();
  assert.match(other.box.innerHTML,/己方球员/);
 }

 // Without player events: no cards or players as if they were none, one sentence why, and the goal times remain.
 const quick=job();for(const run of quick.runs)run.events={collected:false,goals:[],cards:[]};
 const none=await page();none.selectedJob=quick;toggle(none,true);
 none.requests[0].resolve(answer({groups:{A:group({events:0,players:[]}),B:group({events:0,players:[]})}}));await settle();
 assert.equal(cells(none.box.innerHTML,'战术 B')[7],'—');
 assert.equal(none.box.innerHTML.match(/本实验没有记录球员事件/g).length,1);
 assert.doesNotMatch(none.box.innerHTML,/data-analysis-scroll="players"/);assert.match(none.box.innerHTML,/analysis-bands/);

 // English: every text, attribute and heading is a whole message.
 const english=html=>[...html.replace(/<(\w+)[^>]*translate="no"[^>]*>[^<]*<\/\1>/g,'').replace(/<[^>]*>/g,'\n').split('\n'),...[...html.matchAll(/(?:title|aria-label)="([^"]*)"/g)].map(found=>found[1])]
  .map(text=>text.trim()).filter(text=>/[\u3400-\u9fff]/.test(text)).map(text=>{
   const shown=c.window.FM27I18n.translate(text);
   assert.doesNotMatch(shown,/[\u3400-\u9fff]|  /,text);
   for(const piece of text.split(' · ')){
    const known=c.window.FM27EnglishMessages,pattern=piece.replace(/\d+(\.\d+)?/g,'{}');
    assert.ok(piece in known||pattern in known||piece in c.window.FM27English,'not a whole message: '+piece);
   }
   return shown;
  }).join('\n');
 const partial=await page();partial.selectedJob=job();toggle(partial,true);
 partial.requests[0].resolve(answer({groups:{A:group(),B:group({goals_used:12,cards_used:14,bands:{matches:12,unknown:2,rows:[...group().bands.rows,band('extra',1,0)]}})},
  strength:['top','middle','bottom'].map((id,i)=>({id,keys:['club-'+i],names:['Club '+i]}))}));await settle();
 partial.detailedAnalysis.choose('preset:all');
 const text=[c.resultsView(),none.box.innerHTML,partial.box.innerHTML].map(english).join('\n');
 for(const line of ['Points won per 38 matches','Goals per 90 minutes','Tactic B · Opponent strength','Strongest third','Extra time','3.8 scored','From 12 of 16 matches. In the others the goal times do not match the score.',
  'Goals and assists come from 12 of 16 matches, cards from 14 of 16. The others were not recorded or failed the check.','2 goals are left out because their time is unclear.'])assert.ok(text.includes(line),line);
 english(c.resultsView());c.selectedJob=job({status:'running'});english(c.resultsView());
 // Names are neither translated nor taken as markup.
 const odd=await page();odd.selectedJob=job();toggle(odd,true);
 odd.requests[0].resolve(answer({groups:{A:group(),B:group({players:[person('<b>前锋</b>','ST','FWD')]})}}));await settle();
 assert.match(odd.box.innerHTML,/<th scope="row" translate="no">&lt;b&gt;前锋/);
 console.log('Detailed analysis checks passed');
})().catch(error=>{console.error(error);process.exitCode=1;});
