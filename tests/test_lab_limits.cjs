// Limits and weights of the labs' results table: a way to look at it that leaves the experiment and its verdicts alone.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const ui=path.join(__dirname,'../src/tactics_ui'),read=name=>fs.readFileSync(path.join(ui,name),'utf8');
(async()=>{
 async function page(saved){
  const stored=new Map(saved?[['fm27-lab-limits',typeof saved==='string'?saved:JSON.stringify(saved)]]:[]),listeners={};
  const context={window:{},navigator:{language:'en'},document:{addEventListener:(name,run)=>(listeners[name]??=[]).push(run),documentElement:{nodeType:1,childNodes:[],matches:()=>false,hasAttribute:()=>false}},
   localStorage:{getItem:key=>stored.get(key)??null,setItem:(key,value)=>stored.set(key,value)},
   state:{teams:[]},fetch:async()=>({ok:true,json:async()=>({language:'en'})}),MutationObserver:class{observe(){}disconnect(){}},
   esc:s=>String(s),desktopPositionNames:{},labMatchupNames:{even:'实力相当',weaker:'弱队'},labConditionsSummary:()=>'',selectedJob:null};
  vm.createContext(context);
  for(const file of ['desktop-transport.js','i18n-messages.js','i18n-en.js','i18n.js'])vm.runInContext(read(file),context);
  await context.window.FM27I18n.ready;
  vm.runInContext('var FM27I18n=window.FM27I18n,resultsView=()=>"<!--after-batch-status-->",bind=()=>{},api=async()=>({}),$=()=>null,$$=()=>[],view="results";',context);
  const results=read('experiment-results.js');
  vm.runInContext(results.slice(results.indexOf('const abT95'),results.indexOf('// Matches from the tested team')),context);
  vm.runInContext(read('tactical-analysis.js'),context);
  const call=(code,values)=>{Object.assign(context,values);return vm.runInContext(code,context);};
  return {context,stored,listeners,call,report:job=>call('tacticalReport(job)',{job})};
 }
 const translator=(await page()).context.window.FM27I18n;
 const english=html=>{
  const pieces=[...html.replace(/<[^>]*>/g,'\n').split('\n'),...[...html.matchAll(/title="([^"]*)"/g)].map(match=>match[1])];
  const text=pieces.map(piece=>piece.trim()).filter(Boolean).map(piece=>translator.translate(piece));
  for(const piece of text)assert.doesNotMatch(piece,/[\u3400-\u9fff]/,piece);
  return text.join('\n');
 };
 const rows=html=>html.match(/<tbody>[^]*?<\/tbody>/)[0].match(/<tr[^]*?<\/tr>/g);
 const names=html=>rows(html).map(row=>/<b>.*?(\w+)<\/b>/.exec(row)[1]);
 const only=(html,name)=>rows(html).find(row=>row.includes(name+'</b>'));

 // Goals conceded, draws, yellow and red cards per match, each with its difference and standard error.
 const figure=(value,delta,error,n=64)=>({value,delta,error,n,df:n-2});
 const figures=(conceded,yellow,more={})=>({conceded:figure(conceded,conceded-1.2,.1),draws:figure(.25,0,.05),yellow:yellow&&figure(...yellow),red:yellow&&figure(.05,0,.03),...more});
 const option=name=>({phase:0,slot:null,group:'Tempo',option:name,baseline_option:'Standard',adjustments:[],factor:0});
 const retest=(delta,points,figures,more={})=>({state:'unproven',look:1,p:.2,adjusted:.3,matches:64,delta,points,goals:.1,range:[delta-.3,delta+.3],figures,...more});
 const automatic={id:'a',status:'complete',completed:500,total:500,event_details:true,
  tactical_screen:{kind:'team',automatic:7,target:.3,confidence:.95,direction:'improve',sd:1.3,contexts:[{}],plan:{mode:'pooled'},options:['Real','Many','Few','Weak','Out'].map(option)},
  tactical_report:{stage:'done',look:1,pairs:[],options:[
   {screen:{delta:.5,p:.001,matches:300},retest:retest(.5,.4,figures(1,[1.9,.4,.16]),{state:'real',adjusted:.01})},
   {screen:{delta:.4,p:.002,matches:300},retest:retest(.3,.5,figures(1.1,[2.6,1.1,.17]))},
   {screen:{delta:.3,p:.003,matches:300},retest:retest(.1,.1,figures(1.4,[1.2,-.3,.12]))},
   {screen:{delta:.2,p:.2,matches:300},out:true},{screen:{delta:.9,p:.3,matches:300},out:true}]}};
 const sample=(delta,points,figures)=>({pairs:16,seeds:8,win_rate:.5,baseline_win_rate:.4,win_delta:.1,win_error:.2,points:1.5,points_delta:points,xg_delta:delta,xg_p:.2,xg_q:.4,figures});
 const none={pairs:0,seeds:0};
 const manual={id:'m',status:'complete',completed:300,total:300,event_details:true,tactical_screen:{kind:'team',exploration_seeds:Array(8),validation_seeds:Array(32)},
  tactical_report:[['Real',sample(.9,.9,figures(1,[1,0,.1])),sample(.2,.1,figures(1,[1.9,.4,.16]))],['Many',sample(.1,.1,figures(1,[1,0,.1])),sample(.1,.3,figures(1.1,[2.6,1.1,.17]))],
   ['Few',sample(.8,1.2,figures(1.4,[1.2,-.3,.12])),none],['Out',none,none]].map(([name,exploration,validation])=>({...option(name),exploration,validation}))};
 const clear=job=>({...job,event_details:false});

 // Off: no marks, no extra columns, the experiment's own order.
 const off=await page();
 for(const job of [automatic,manual]){
  const html=off.report(job),text=english(html);
  assert.match(text,/Limits and weights/);
  assert.doesNotMatch(html,/lab-over|lab-limit |data-tactical-sort="(score|shown)/);
  assert.doesNotMatch(text,/Ordered by your own|Cards were not recorded/);
  assert.match(html,/data-lab-limits-on hidden/);
 }
 assert.deepEqual(names(off.report(automatic)),['Real','Many','Few','Weak','Out']);
 // Manual match counts: retested options first, the most estimated points at the top. The win rate is a heading to sort by,
 // and the order of experiments judged by the xG difference.
 const counted=structuredClone(manual);
 [[.6,.02],[.5,.2],[.3,.1],[.9,.3]].forEach(([win_rate,estimated_delta],index)=>{
  const row=counted.tactical_report[index],part=index<2?'validation':'exploration';
  row[part]={...row.exploration,...row[part],pairs:16,win_rate,estimated_delta,estimated_p:.2,xg_delta:[.4,.3,.1,.2][index],points:1,win_delta:0};
 });
 assert.deepEqual(names(off.report(counted)),['Real','Many','Out','Few']);
 counted.tactical_screen={...counted.tactical_screen,measure:'points'};
 assert.deepEqual(names(off.report(counted)),['Many','Real','Out','Few']);
 off.call('tacticalSort={key:"validation.win_rate",direction:-1}');
 assert.deepEqual(names(off.report(counted)).slice(0,2),['Real','Many']);
 assert.match(off.report(counted),/aria-sort="descending"><button[^>]*data-tactical-sort="validation\.win_rate"/);
 off.call('tacticalSort=null');

 // Limits: three states, and only the one that is certain is faded and goes to the end. No order by score appears with them.
 const limited=await page({limits:{yellow:1.7,conceded:1.3}});
 let html=limited.report(automatic),text=english(html);
 assert.deepEqual(names(html),['Real','Few','Weak','Out','Many']);
 assert.equal(html.split('class="lab-over"').length-1,1);
 assert.match(only(html,'Many'),/^<tr class="lab-over">/);
 assert.match(english(only(html,'Many')),/Yellow cards per match: 2\.60, over the limit of 1\.7\n/);
 assert.match(english(only(html,'Many')),/Goals conceded per match: 1\.10, within the limit of 1\.3\n/);
 // 1.90 with a range from 1.58: above 1.7, but it may be luck.
 assert.match(english(only(html,'Real')),/Yellow cards per match: 1\.90, above the limit of 1\.7, not certain\n/);
 assert.match(english(only(html,'Out')),/Yellow cards per match: No retest figures\n/);
 assert.match(text,/Ordered by your own limits and weights\. This does not say that a difference is proven\./);
 assert.doesNotMatch(html,/data-tactical-sort="score"/);
 assert.deepEqual(names(limited.report(manual)).at(-1),'Many');
 assert.match(english(only(limited.report(manual),'Out')),/Yellow cards per match: No matches yet\n/);
 // An average whose error is not known is never called certain.
 {
  const job=structuredClone(automatic);job.tactical_report.options[1].retest.figures.yellow.error=null;
  assert.match(english(only(limited.report(job),'Many')),/above the limit of 1\.7, not certain/);
 }
 // Red cards are counted over 38 matches, draws in percent.
 const other=await page({limits:{red:1.5,draws:10}});
 text=english(only(other.report(automatic),'Real'));
 assert.match(text,/Red cards per 38 matches: 1\.9, above the limit of 1\.5, not certain/);
 assert.match(text,/Draws \(%\): 25\.0, over the limit of 10\n/);

 // Without event details cards are unknown: not 0, not within the limit, not faded.
 const bare=structuredClone(clear(automatic));
 for(const entry of bare.tactical_report.options)if(entry.retest)Object.assign(entry.retest.figures,{yellow:null,red:null});
 const cardsOnly=await page({limits:{yellow:1.7,red:1},preset:'balanced',columns:true});
 html=cardsOnly.report(bare);text=english(html);
 assert.match(text,/Cards were not recorded in this experiment\. If you need them, tick “Record cards” before you start one\./);
 assert.match(english(only(html,'Many')),/Yellow cards per match: No card data\nRed cards per 38 matches: No card data\n/);
 assert.doesNotMatch(english(rows(html).join('')),/cards[^\n]*(within|limit of)/);
 assert.doesNotMatch(html,/lab-over/);
 // A weight on cards has nothing to weigh, so there is no score, and the reason is given.
 assert.match(only(html,'Real'),/<td class="lab-score">—<small>没有红黄牌数据<\/small><\/td>/);
 assert.doesNotMatch(english(cardsOnly.report(automatic)),/Cards were not recorded/);

 // Score: differences to the unchanged tactic, retested options first, the others by their own.
 const weights={points:1,xg:.5,yellow:.25,conceded:.5,draws:1};
 const weighted=await page({preset:'custom',weights});
 const expected=.3+.5*.1-.25*1.1-.5*(1.1-1.2);
 html=weighted.report(manual);
 assert.deepEqual(names(html),['Real','Many','Few','Out']);
 assert.match(only(html,'Many'),new RegExp(`<td class="lab-score">\\+${expected.toFixed(2)}<small>复测</small></td>`));
 assert.match(only(html,'Few'),/<small>探索<\/small>/);
 assert.match(html,/aria-sort="descending"><button[^>]*data-tactical-sort="score"/);
 // Turned round, the retested ones still come first and options without a score last.
 weighted.call('tacticalSort={key:"score",direction:1}');
 assert.deepEqual(names(weighted.report(manual)),['Many','Real','Few','Out']);
 weighted.call('tacticalSort={key:"score",direction:-1}');
 assert.match(only(weighted.report(automatic),'Out'),/<td class="lab-score">—<small>没有复测数据<\/small><\/td>/);
 // Estimated points already contain the xG: the presets leave it out there, and the score is the same whatever the xG.
 for(const [preset,conceded,yellow] of [['balanced',.25,.25],['defensive',.6,.2]]){
  const view=await page({preset}),older=structuredClone(automatic),points=structuredClone(automatic);points.tactical_screen.measure='points';
  for(const option of points.tactical_report.options)if(option.retest)Object.assign(option.retest,{xg:9,delta:.3});
  const score=job=>/<td class="lab-score">([^<]*)</.exec(only(view.report(job),'Many'))[1],weight=job=>/value="([^"]*)" data-weight="xg"/.exec(view.report(job))[1];
  const rest=-yellow*1.1-conceded*(1.1-1.2),xg=preset==='balanced'?.35:.25,signed=value=>(value>0?'+':'')+value.toFixed(2);
  assert.deepEqual([score(points),weight(points)],[signed(.3+rest),'0']);
  assert.deepEqual([score(older),weight(older)],[signed(.5+xg*.3+rest),String(xg)]);
  assert.match(english(view.report(points)),/Estimated points already contain the effect of the xG difference, draws and goals conceded\./);
  // The user's own weights count as they are.
  const own=await page({preset:'custom',weights:{points:1,xg:1}});
  assert.match(only(own.report(points),'Many'),/<td class="lab-score">\+9\.30</);
  // Chosen on the page, and kept by name.
  const box=panel(view);view.context.selectedJob=points;
  box.preset.value=preset;box.change(box.preset);
  assert.equal(Number(box.weight('xg').value),0);assert.equal(JSON.parse(view.stored.get('fm27-lab-limits')).preset,preset);
 }
 // Weights on xG alone: options that were only screened have a score too, but after the retested ones.
 const xg=await page({preset:'custom',weights:{xg:1}});
 assert.deepEqual(names(xg.report(automatic)),['Real','Many','Few','Out','Weak']);

 // Verdicts, ranges and chances from luck are the same to the letter whatever is set.
 const everything=await page({limits:{yellow:1.7,conceded:1,draws:10,red:1},preset:'defensive',columns:true});
 for(const [job,first,count] of [[automatic,1,5],[manual,1,10]]){
  const mine=off.report(job),theirs=everything.report(job),cells=(html,name,start)=>only(html,name).match(/<td[^]*?<\/td>/g).slice(start,start+count);
  for(const name of names(mine))assert.deepEqual(cells(theirs,name,first+1),cells(mine,name,first),name);
  const headings=html=>[...html.matchAll(/data-tactical-sort="([^"]*)"/g)].map(match=>match[1]);
  assert.deepEqual(headings(theirs).filter(key=>key!=='score'&&!key.startsWith('shown.')).sort(),headings(mine).sort());
  english(theirs);
 }
 // Every form of the table keeps as many cells as headings.
 const direct=structuredClone(automatic);direct.tactical_screen.plan.mode='direct';
 const split=structuredClone(automatic);split.tactical_screen.matchups=[{id:'even',tested_ca:1,opponent_ca:1},{id:'weaker',tested_ca:1,opponent_ca:1}];
 const both=structuredClone(split);both.tactical_screen.plan.mode='direct';
 for(const job of [automatic,direct,split,both,manual])for(const view of [off,everything]){
  const html=view.report(job),head=html.match(/<thead>[^]*?<\/thead>/)[0].match(/<tr>[^]*?<\/tr>/g);
  const width=[...head[0].matchAll(/<th([^>]*)>/g)].reduce((sum,[,attributes])=>sum+Number(/colspan="(\d+)"/.exec(attributes)?.[1]??1),0);
  for(const row of rows(html))assert.equal(row.split('<td').length-1,width);
  if(head[1])assert.equal(head[1].split('<th').length-1+(head[0].match(/rowspan/g)||[]).length,width);
 }
 // The extra columns: level, range, difference, stage and matches. A share of draws stays between 0 and 100.
 text=english(only(everything.report(automatic),'Many'));
 assert.match(text,/2\.60\n95% range 2\.26 to 2\.94\n\+1\.10 against your tactic\nRetest\n64 matches/);
 assert.match(text,/1\.9\n95% range 0\.0 to 4\.2\n/);

 // The panel: a preset shows its weights, changing one makes them the user's own, and all of it is remembered.
 function panel(view){
  const html=view.call('labLimitsPanel()'),fields=[...html.matchAll(/<input type="number" min="(\d+)" max="(\d+)" step="[^"]*" value="([^"]*)" data-(limit|weight)="(\w+)">/g)]
   .map(([,min,max,value,kind,name])=>({min,max,value,dataset:{[kind]:name}}));
  const preset={value:/<option value="(\w+)" selected>/.exec(html)[1],dataset:{}},columns={checked:/data-lab-columns checked/.test(html),dataset:{}},on={},hidden=[{}];
  const one={'[data-weight-preset]':preset,'[data-lab-columns]':columns,'[data-lab-limits-on]':on},all={'[data-weight]':fields.filter(field=>field.dataset.weight),'[data-limit]':fields.filter(field=>field.dataset.limit),'[data-weight-field]':hidden};
  const field=name=>fields.find(field=>Object.values(field.dataset).includes(name)&&field.dataset.weight)||null;
  return {html,preset,columns,on,hidden,limit:name=>all['[data-limit]'].find(field=>field.dataset.limit===name),weight:field,
   change:target=>view.call('labReadLimits(changedPanel,target)',{changedPanel:{querySelector:name=>one[name],querySelectorAll:name=>all[name]},target})};
 }
 const fresh=await page(),box=panel(fresh),kept=()=>JSON.parse(fresh.stored.get('fm27-lab-limits'));
 english(box.html);
 assert.equal(box.preset.value,'none');
 box.limit('yellow').value='2';box.change(box.limit('yellow'));
 assert.deepEqual([kept().limits,kept().preset,box.on.hidden,fresh.call('tacticalSort')],[{yellow:2},'none',false,null]);
 // A limit that cannot be is no limit.
 for(const wrong of ['-1','21','']){box.limit('yellow').value=wrong;box.change(box.limit('yellow'));assert.deepEqual(kept().limits,{});}
 assert.equal(box.on.hidden,true);
 box.preset.value='defensive';box.change(box.preset);
 assert.deepEqual([box.weight('conceded').value,box.weight('xg').value,box.hidden[0].hidden],[.6,.25,false]);
 assert.deepEqual({...fresh.call('tacticalSort')},{key:'score',direction:-1});
 box.weight('draws').value='0.3';box.change(box.weight('draws'));
 assert.deepEqual([box.preset.value,kept().weights.draws,kept().weights.conceded],['custom',.3,.6]);
 assert.deepEqual(names(fresh.report(manual)),names((await page(kept())).report(manual)));
 // Switched off, the experiment's own order is back.
 box.preset.value='none';box.change(box.preset);
 assert.equal(fresh.call('tacticalSort'),null);
 assert.deepEqual(names(fresh.report(automatic)),names(off.report(automatic)));
 box.columns.checked=true;box.change(box.columns);fresh.call('tacticalSort={key:"shown.yellow",direction:1}');
 assert.deepEqual(names(fresh.report(automatic)).slice(0,3),['Few','Real','Many']);
 box.columns.checked=false;box.change(box.columns);
 assert.equal(fresh.call('tacticalSort'),null);
 // Damaged or foreign settings are read as far as they make sense.
 for(const saved of ['{','null','[]','{"limits":{"yellow":"x","red":-1},"preset":"toString","weights":{"xg":1e9},"columns":1}']){
  const view=await page(saved);
  assert.deepEqual(names(view.report(automatic)),['Real','Many','Few','Weak','Out']);
  assert.match(view.call('labLimitsPanel()'),/value="none" selected/);
 }

 // A live update writes the page again: the panel, its field in use and the table's place stay.
 {
  const view=await page(),first={contains:()=>true},field={focused:0,focus(options){assert.equal(options.preventScroll,true);this.focused++;}};
  let shown=first,table={scrollLeft:0};
  view.context.$=selector=>selector==='.tactical-lab-results .lab-limits'?shown:selector==='.tactical-lab-results .table-scroll'?table:null;
  view.context.selectedJob=automatic;view.call('bind()');
  view.context.document.activeElement=field;table.scrollLeft=120;
  assert.match(view.call('resultsView()'),/data-fold-key="lab-limits"/);
  let replaced;shown={replaceWith:other=>replaced=other};table={scrollLeft:0};
  view.call('bind()');
  assert.equal(replaced,first);assert.equal(field.focused,1);assert.equal(table.scrollLeft,120);
  // An experiment judged by points has a panel of its own.
  {
   const points={...automatic,tactical_screen:{...automatic.tactical_screen,measure:'points'}};
   replaced=null;shown={replaceWith:kept=>replaced=kept};view.context.selectedJob=points;view.call('bind()');assert.equal(replaced,null);
   shown={replaceWith:kept=>replaced=kept};view.call('bind()');assert.notEqual(replaced,null);assert.notEqual(replaced,first);
   view.context.selectedJob=automatic;shown=first;view.call('bind()');shown={replaceWith(){}};
  }
  // Another experiment's table starts at its left edge.
  view.context.selectedJob=manual;view.call('resultsView()');table={scrollLeft:0};view.call('bind()');assert.equal(table.scrollLeft,0);
  // The keyboard is not taken from elsewhere.
  first.contains=()=>false;field.focused=0;view.call('resultsView()');view.call('bind()');assert.equal(field.focused,0);
 }

 // The start dialog keeps one box for the cards and sends no limits.
 const source=read('tactical-analysis.js'),dialog=source.slice(source.indexOf('function openTacticalLab'),source.indexOf('const leftOutPosition'));
 assert.match(dialog,/data-lab-events>记录红黄牌/);assert.match(dialog,/event_details:get\('events'\)\.checked/);assert.doesNotMatch(dialog,/constraints|权重/);
 assert.equal(translator.translate('记录红黄牌（红黄牌上限需要）'),'Record cards (needed for card limits)');
 console.log('Limits and weights: states, cards without a record, score, unchanged verdicts, panel and redraw verified');
})().catch(error=>{console.error(error);process.exitCode=1;});
