// A/B summary numbers and 95% ranges on a fixed made-up result set.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),{tacticNames}=require('./page_stub.cjs');
const ui=path.join(__dirname,'../src/tactics_ui'),read=name=>fs.readFileSync(path.join(ui,name),'utf8');
const source=read('experiment-results.js'),labs=read('tactical-analysis.js');
const select=(options,value,attributes)=>`<select ${attributes}>${options.map(o=>`<option>${o.label}</option>`).join('')}</select>`;
const c=vm.createContext({catalog:{points:{least:100}},select,comparedName:(job,group)=>group==='A'?'战术 A':'战术 B',isComparison:job=>job.mode==='comparison',esc:String,fmt:x=>Number(x).toFixed(2),pct:x=>(x*100).toFixed(1)+'%',FM27I18n:{language:'en',translate:x=>x}});
vm.runInContext(tacticNames+labs.slice(labs.indexOf('function sortHeader'),labs.indexOf('const automaticHelp'))
 +source.slice(source.indexOf('const abT95'),source.indexOf('function experimentOverview'))
 +';globalThis.setSort=value=>abSort=value;globalThis.open=abOpen;globalThis.statQuality=statQuality;globalThis.abFilters=abFilters',c);
const near=(got,want)=>{assert.equal(got.length,want.length);got.forEach((value,index)=>assert.ok(Math.abs(value-want[index])<.0006,`${got} v ${want}`));};
// Opponent 0: B minus A in net xG is .2 .4 .6 .0; opponent 1: -.5 -.5 -.3 -.3.
const deltas=[[.2,.4,.6,0],[-.5,-.5,-.3,-.3]],runs=[];
const run=(variant,seed,entry,score,xg,xga)=>({variant,seed,tactic_pool_entry:{index:entry,name:['Press','Block'][entry],probability:.5},
 result:{score},statistics:{teams:variant.endsWith('_A')?[{xg:xga},{xg}]:[{xg},{xg:xga}]}});
deltas.forEach((values,entry)=>values.forEach((delta,index)=>{
 const seed=10*entry+(index>>1),venue=index%2?'A':'H',turn=score=>venue==='A'?[...score].reverse():score;
 runs.push(run('A_0_'+venue,seed,entry,turn([1,1]),1+index/10,1),run('B_0_'+venue,seed,entry,turn([2,1]),1+index/10+delta,1));
}));
const schedule=Object.fromEntries(['A_0_H','A_0_A','B_0_H','B_0_A'].map(label=>[label,{group:label[0],venue:label.at(-1),tested_side:+(label.at(-1)==='A'),opponent:null,opponent_key:'opponent'}]));
const job={mode:'comparison',runs,schedule,tactic_snapshots:{A:{name:'Old'},B:{name:'New'}}};
const {matches}=c.abMatches(job),total=c.abRow(matches),rows=c.abOpponents(matches);
assert.deepEqual([total.a.n,total.b.n,total.d.n,total.d.paired],[8,8,8,true]);
assert.deepEqual([total.a.wins,total.a.draws,total.b.wins,total.b.points,total.d.points,total.d.gd,total.d.wins],[0,8,8,3,2,1,8]);
// Every match ended alike: points have no known spread, so no range.
assert.deepEqual([total.a.pointsRange,total.b.pointsRange,total.d.pointsRange],[null,null,null]);
near([total.a.xg,total.a.xga,total.a.xgd,total.b.xgd],[1.15,1,.15,.1]);
near(total.a.range,[.15-2.365*.119523/Math.sqrt(8),.15+2.365*.119523/Math.sqrt(8)]);
near([rows[0].d.xgd,...rows[0].d.range],[.3,-.1108,.7108]);
near([rows[1].d.xgd,...rows[1].d.range],[-.4,-.5837,-.2163]);
near([total.d.xgd],[-.05]);
assert.deepEqual([...rows.map(row=>row.name)],['Press','Block']);
near([c.abRow(rows[0].part.filter(m=>m.venue==='A')).d.xgd],[.2]);
// A match that had to be played with another seed is left out with its partner.
{
 const moved=c.abMatches({...job,runs:runs.map((r,i)=>i?r:{...r,played_seed:77})}).matches,d=c.abRow(moved).d;
 assert.deepEqual([d.paired,d.n],[true,7]);near([d.xgd],[(-.4-.2)/7]);
}
// Different seeds: unpaired, Welch.
const apart=c.abDifference(matches.filter(m=>m.key==='0').map(m=>({...m,seed:m.seed+(m.group==='B'?100:0)})));
assert.equal(apart.paired,false);near([apart.xgd],[.3]);assert.ok(apart.range[0]<0&&apart.range[1]>.6);
// Points ranges by hand. A gets 3 1 0 0, B gets 3 3 1 0 on the same seeds: means 1 and 1.75, and B minus A is 0 2 1 0.
{
 const game=(group,seed,points)=>({group,seed,venue:'H',key:'0',quality:undefined,qualities:1,gf:points===3?1:0,ga:points?0:1,xg:1,xga:1});
 const made=[[3,1,0,0],[3,3,1,0]].flatMap((list,g)=>list.map((points,seed)=>({...game('AB'[g],seed,points),...(points===1?{gf:1,ga:1}:{})})));
 const {a,b,d}=c.abRow(made),sa=Math.sqrt(2/4),sb=Math.sqrt(2.25/4),sd=Math.sqrt(2.75/3/4);
 near([a.points,b.points,d.points],[1,1.75,.75]);
 near(a.pointsRange,[0,3]);near(b.pointsRange,[0,3]); // 1 +- 3.182 x .71 and 1.75 +- 3.182 x .75, kept within 0 to 3
 near(d.pointsRange,[.75-3.182*sd,.75+3.182*sd]);
 // Unpaired: Welch on the two means.
 const loose=c.abDifference(made.map(m=>({...m,seed:m.seed+(m.group==='B'?100:0)})));
 const freedom=(sa**2+sb**2)**2/((sa**4+sb**4)/3);
 near(loose.pointsRange,[.75-c.abCritical(freedom)*Math.hypot(sa,sb),.75+c.abCritical(freedom)*Math.hypot(sa,sb)]);
 // Inside 0 to 3 nothing is cut off: 40 matches, 20 won and 20 lost.
 const many=c.abTactic(Array.from({length:40},(_,seed)=>game('B',seed,seed%2?3:0))),error=Math.sqrt(40*2.25/39/40);
 near(many.pointsRange,[1.5-2.0227*error,1.5+2.0227*error]);
 // Points need no xG: matches without statistics have their range as well.
 assert.ok(c.abTactic(Array.from({length:40},(_,seed)=>({...game('B',seed,seed%2?3:0),xg:undefined}))).pointsRange);
}
// Critical values against published t tables.
near([1,10,11,20,30,100,1000].map(c.abCritical),[12.706,2.228,2.201,2.086,2.042,1.984,1.962]);
// The verdict: the estimated points gap of the server, or net xG where there is none.
{
 const verdict=(points_gap,range,n=100,venues='HA',status='complete')=>{const [tone,html]=c.abVerdict({points_gap,status},{range,n,xgd:range&&(range[0]+range[1])/2},[...venues].map(venue=>({venue})));return [tone,html.replace(/<[^>]*>/g,'')].join('|');};
 assert.equal(verdict([.12,.03,.21],[-.3,-.1]),'up|估计积分：B 更好 每场约 +0.12（95% 区间 +0.03 ～ +0.21）');
 assert.equal(verdict([-.12,-.21,-.03],null,200,'HH'),'down|估计积分：B 更差 每个主场约 -0.12（95% 区间 -0.21 ～ -0.03）');
 assert.equal(verdict([.12,-.03,.27],[.1,.3]),'|估计积分没有明确差别： 每场约 +0.12（95% 区间 -0.03 ～ +0.27）');
 // While matches are to come the state so far is named as such, with its colour.
 for(const status of ['queued','running','paused']){
  assert.equal(verdict([.12,.03,.21],[-.3,-.1],100,'HA',status),'up|目前估计积分：B 领先 每场约 +0.12（95% 区间 +0.03 ～ +0.21）');
  assert.equal(verdict([-.12,-.21,-.03],[.1,.3],100,'HA',status),'down|目前估计积分：B 落后 每场约 -0.12（95% 区间 -0.21 ～ -0.03）');
  assert.equal(verdict([.12,-.03,.27],[.1,.3],100,'HA',status),'|目前估计积分没有明确差别： 每场约 +0.12（95% 区间 -0.03 ～ +0.27）');
 }
 assert.equal(verdict(null,[.1,.3],60),'up|净 xG：B 更好 估计积分需要每套至少 100 场');
 // Matches without shots: net xG, with nothing to explain. Experiments of older versions say why.
 assert.equal(verdict(null,[-.1,.3],400),'|净 xG 没有明确差别');
 assert.equal(verdict(undefined,[-.3,-.1],60),'down|净 xG：B 更差 按净 xG 判断：此实验早于版本 19');
 assert.equal(verdict(undefined,null,1),'|比赛太少，还不能给出 95% 区间 按净 xG 判断：此实验早于版本 19');
 // The same by net xG below 100 matches.
 assert.equal(verdict(null,[.1,.3],60,'HA','running'),'up|目前净 xG：B 领先 每场约 +0.20（95% 区间 +0.10 ～ +0.30） 估计积分需要每套至少 100 场');
 assert.equal(verdict(undefined,[-.3,-.1],60,'HA','paused'),'down|目前净 xG：B 落后 每场约 -0.20（95% 区间 -0.30 ～ -0.10）');
 assert.equal(verdict(null,[-.1,.3],60,'HA','running'),'|目前净 xG 没有明确差别： 每场约 +0.10（95% 区间 -0.10 ～ +0.30） 估计积分需要每套至少 100 场');
 assert.equal(verdict(null,null,1,'HA','running'),'|比赛太少，还不能给出 95% 区间 估计积分需要每套至少 100 场');
 // Only then does a tooltip say that it can change. The tables have their colours at any time.
 const live=c.abReport({...job,status:'running',points_gap:[.12,.03,.21]}),ended=c.abReport({...job,status:'complete',points_gap:[.12,.03,.21]});
 assert.match(live,/ab-verdict up" role="status" title="还会变化：全部比赛完成后才有最终结论。"><span>目前估计积分：B 领先/);assert.doesNotMatch(ended,/还会变化|目前/);
 const body=html=>html.slice(html.indexOf('</strong>'));
 assert.equal(body(live),body(ended));assert.match(live,/ab-delta (up|down)"/);assert.doesNotMatch(read('save-mode.css'),/ab-playing/);
 const shown=c.abReport({...job,points_gap:[.12,.03,.21]});
 assert.match(shown,/ab-verdict up" role="status"><span>估计积分：B 更好/);assert.match(shown,/场均实得积分/);assert.doesNotMatch(shown,/>积分</);
}
const order=()=>{const html=c.abReport(job);return html.indexOf('>Press<')<html.indexOf('>Block<');};
c.setSort({key:'d.xgd',direction:1});assert.equal(order(),false);
c.setSort({key:'d.xgd',direction:-1});assert.equal(order(),true);
c.setSort({key:'name',direction:1});assert.equal(order(),false);c.setSort(null);assert.equal(order(),true);
// One team quality: an opponent has nothing to unfold, and home and away are never listed.
c.open.add('0');assert.doesNotMatch(c.abReport(job),/ab-toggle|ab-sub|ab-venue|[>][主客]</);
assert.doesNotMatch(c.abReport(job),/NaN|undefined|null/);c.open.clear();
// Quick runs without statistics, one venue, one opponent.
const plain={mode:'comparison',runs:['A','B'].map(variant=>({variant,seed:1,result:{score:[1,0]}}))};
assert.doesNotMatch(c.abReport(plain),/NaN|undefined|ab-toggle|tfoot/);
assert.equal(c.abReport({mode:'comparison',runs:[]}),'');
// More statistics: totals and ratios, from each side's point of view.
const team=(xg,shots,target,passes,completed,possession)=>({xg,shots,shots_on_target:target,passes,completed_passes:completed,possession});
const statistics=(mode,rows,more)=>{
 const html=c.matchStatistics({mode,...more,runs:rows.map(([variant,score,...teams],seed)=>({variant,seed,result:{score},statistics:{teams}}))});
 return Object.fromEntries([...html.matchAll(/<tr><th scope="row">(.*?)<\/th>(.*?)<\/tr>/g)].map(([,label,cells])=>[label,[...cells.matchAll(/<td[^>]*>(.*?)<\/td>/g)].map(cell=>cell[1])]));
};
const made=[['A',[1,0],team(1,10,4,400,300,.5),team(.5,5,1,400,320,.5)],['A',[0,2],team(2,20,5,600,500,.6),team(1.5,15,5,400,280,.4)],
 ['B',[1,0],team(1.2,8,4,500,450,.55),team(.4,8,2,300,180,.45)],['B',[2,0],team(1.6,12,6,500,400,.65),team(.6,12,3,300,240,.35)]];
// Each line: A, B and B minus A, in three groups. What the opponent did is what the tactic allowed.
const both=statistics('comparison',made);
assert.deepEqual(both['进球'],['0.50','1.50','+1.00']);assert.deepEqual(both['失球'],['1.00','0.00','-1.00']);
assert.deepEqual(both['xG'],['1.50','1.40','-0.10']);assert.deepEqual(both['对手 xG'],['1.00','0.50','-0.50']);
assert.deepEqual(both['被射正'],['3.00','2.50','-0.50']);
assert.deepEqual(both['每次被射门 xG'],['0.100','0.050','-0.050']);
assert.deepEqual(both['零封率'],['50.0%','100.0%','+50.0 pp']);
assert.deepEqual(both['传球成功率'],['80.0%','85.0%','+5.0 pp']);
assert.deepEqual(both['控球率'],['55.0%','60.0%','+5.0 pp']);
assert.deepEqual(Object.keys(both),['进球','xG','射门次数','射正','射正率','每次射门 xG','失球','对手 xG','零封率','被射门次数','被射正','每次被射门 xG','控球率','传球次数','成功传球','传球成功率']);
// Home v Away: both teams of the board. One tactic against a list: only what it did and allowed.
const single=statistics('single',made.slice(2));
assert.deepEqual([single['零封率'],single['xG'],single['进球'],single['成功传球']],[['100.0%','0.0%'],['1.40','0.50'],['1.50','0.00'],['425.00','210.00']]);
assert.equal(Object.keys(single).length,11);
for(const more of [{tactic_pool:{enabled:true}},{experiment_type:'save_opponents'}]){const listed=statistics('single',made.slice(2),more);assert.deepEqual([listed['失球'],listed['射门次数'],Object.keys(listed).length],[['0.00'],['10.00'],16]);}
assert.match(c.matchStatistics(plain),/没有球队统计/);
assert.doesNotMatch(c.matchStatistics(job),/NaN|undefined/);

// Several team qualities: fixed strata of equal weight, blocks of the same seed.
vm.runInContext("labMatchupNames={underdog:'劣势',even:'势均力敌',favourite:'优势'}",c);
const strata={underdog:[.2,.6,.1,.5],even:[1.2,1.5,1.0,1.1],favourite:[-.4,.3,0,-.1]},ids=Object.keys(strata);
const many=(changes,mode='comparison',venues=['H'])=>({mode,run_conditions:{matchups:ids.map(id=>({id,tested_ca:138,opponent_ca:119}))},
 schedule:Object.fromEntries(['A','B'].flatMap(group=>ids.flatMap((id,q)=>venues.map(venue=>[`${group}_${q}_${venue}`,{group,venue,tested_side:+(venue==='A'),opponent:null,opponent_key:'opponent',matchup:id}])))),
 runs:ids.flatMap((id,q)=>(changes[id]||[]).flatMap((delta,seed)=>['A','B'].map(group=>{const own=team(1+q+(group==='B'?delta:0),10,5,500,400,.5);
  return {variant:`${group}_${q}_H`,seed,result:{score:[group==='B'?1:0,0]},statistics:{teams:[own,team(1,10,5,500,400,.5)]}};})))});
const three=many(strata),all=c.abMatches(three).matches,d=c.abDifference(all);
// By hand: seed means of the three changes are 1/3, .8, 1.1/3, .5; n=4, 3 degrees of freedom.
const blocks=[1/3,.8,1.1/3,.5],mean=blocks.reduce((x,y)=>x+y)/4,error=Math.sqrt(blocks.reduce((s,x)=>s+(x-mean)**2,0)/3/4);
assert.deepEqual([d.paired,d.n],[true,12]);near([d.xgd,...d.range],[.5,.5-3.182*error,.5+3.182*error]);
// The gap between qualities is not noise: shifting one of them moves the centre, not the width.
const shifted=c.abDifference(c.abMatches(many({...strata,even:strata.even.map(x=>x+30)})).matches);
near([shifted.xgd,shifted.range[1]-shifted.range[0]],[10.5,d.range[1]-d.range[0]]);
// The same change in every quality on a seed is one observation, not three.
const copied=c.abDifference(c.abMatches(many({underdog:strata.underdog,even:strata.underdog,favourite:strata.underdog})).matches);
const alone=c.abDifference(c.abMatches(many(strata)).matches.filter(m=>m.quality==='underdog').map(m=>({...m,qualities:1})));
near([copied.xgd,...copied.range],[alone.xgd,...alone.range]);
// Unfinished: equal weights still, and no combined range before every quality has two pairs.
const part=c.abDifference(c.abMatches(many({...strata,even:[1.2,1.5]})).matches);
near([part.xgd],[(.35+1.35-.05)/3]);assert.ok(part.range);
assert.equal(c.abDifference(c.abMatches(many({...strata,even:[1.2]})).matches).range,null);
assert.equal(c.abDifference(c.abMatches(many({...strata,even:[]})).matches).range,null);
// Pairs never cross qualities.
const crossed=all.filter(m=>m.group==='A'?m.quality==='even':m.quality==='favourite');
assert.equal(c.abDifference(crossed).paired,false);
// Report: a row per quality and the combined row; the opponent table only with several opponents.
const report=c.abReport(three);
for(const text of ['劣势','势均力敌','优势','合计','+0.35','+1.20','-0.05','+0.50'])assert.ok(report.includes(text),text);
assert.equal(report.match(/<table/g).length,2);assert.equal(c.abReport({...three,tactic_pool:{enabled:true}}).match(/<table/g).length,2);
assert.doesNotMatch(report,/NaN|undefined|null/);
// More statistics stays one narrow table: a team quality is chosen, not listed beside the others. Two tactics have one filter for all tables.
const xg=()=>[.../<th scope="row">xG<\/th>(.*?)<\/tr>/.exec(c.matchStatistics({...three,id:'q'}))[1].matchAll(/<td[^>]*>(.*?)<\/td>/g)].map(x=>x[1]);
assert.deepEqual(xg(),['2.00','2.50','+0.50']);
c.abFilters.set('q',{quality:'even'});assert.deepEqual(xg(),['2.00','3.20','+1.20']);
assert.doesNotMatch(c.matchStatistics(three),/data-stat-quality/);assert.doesNotMatch(c.matchStatistics({...job,mode:'single'}),/data-stat-quality/);
const one=many(strata,'single');one.runs=one.runs.filter(r=>r.variant[0]==='B');
assert.match(c.matchStatistics(one),/data-stat-quality/);
assert.doesNotMatch(c.matchStatistics(one),/NaN|undefined/);
assert.equal(c.qualityReport(one).match(/<tr>/g).length,5);assert.doesNotMatch(c.qualityReport(one),/NaN|undefined|null/);
assert.match(c.qualityReport(one),/场均实得积分/);
// A mix adds a table by opponent, also for one tactic.
const mixed={...job,mode:'single',runs:runs.filter(r=>r.variant[0]==='B')};
assert.match(c.qualityReport(mixed),/各对手战术的结果.*对手战术[^]*Press[^]*Block/);
// Estimated points stand first in the table by team quality, with their own range and colour, where the server has them.
{
 const estimated=c.abReport({...three,points_gap:[.12,.03,.21],points_gaps:{'':[.12,.03,.21],'quality=underdog':[-.2,-.3,-.1],'quality=even':[.05,-.04,.14],'quality=favourite':null}});
 const cells=[...estimated.matchAll(/<td class="ab-first ab-estimate ab-delta ([a-z]*)">(.*?)<\/td>/g)].map(found=>found.slice(1).join('|').replace(/<[^>]*>/g,' ').trim());
 assert.deepEqual(cells,['down|-0.20 -0.30 ～ -0.10','|+0.05 -0.04 ～ +0.14','|—','up|+0.12 +0.03 ～ +0.21']);
 assert.match(estimated,/colspan="5"/);assert.doesNotMatch(report,/ab-estimate|colspan="5"[^>]*>B − A/);
}
assert.equal(c.qualityReport(plain),'');assert.doesNotMatch(c.abReport(plain),/labMatchup|劣势/);
// Unfolding: team quality by opponent, on two venues, against a direct calculation on the same matches.
{
 const names=['Press','Block','Wide'],made=[];
 ids.forEach((quality,q)=>names.forEach((opponent,entry)=>[0,1,2].forEach(seed=>['H','A'].forEach((venue,v)=>['A','B'].forEach(group=>{
  const xg=1+q/3+(group==='B')*(entry-1+seed/10+v/20+q*entry/7);
  made.push({variant:`${group}_${q}_${entry}_${venue}`,group,venue,quality,entry,seed,xg});
 })))));
 const crossed={mode:'comparison',tactic_pool:{enabled:true},run_conditions:{matchups:ids.map(id=>({id,tested_ca:138,opponent_ca:119}))},
  schedule:Object.fromEntries(made.map(m=>[m.variant,{group:m.group,venue:m.venue,tested_side:+(m.venue==='A'),opponent_key:'x',matchup:m.quality}])),
  runs:made.map(m=>{const teams=[team(m.xg,10,5,500,400,.5),team(1,10,5,500,400,.5)];if(m.venue==='A')teams.reverse();
   return {variant:m.variant,seed:m.seed,tactic_pool_entry:{index:m.entry,name:names[m.entry],probability:1/3},result:{score:[1,1]},statistics:{teams}};})};
 // Opponent e at quality q: both venues pooled, a block per venue and seed.
 const direct=(q,entry)=>{
  const deltas=made.filter(m=>m.group==='B'&&m.quality===ids[q]&&m.entry===entry).map(m=>m.xg-(1+q/3));
  const mean=deltas.reduce((x,y)=>x+y)/6,error=Math.sqrt(deltas.reduce((s,x)=>s+(x-mean)**2,0)/5/6);
  return [mean,mean-2.571*error,mean+2.571*error];
 };
 const signed=x=>(x>=.005?'+':'')+(Math.abs(x)<.005?0:x).toFixed(2);
 const expected=(q,entry)=>{const [mean,low,high]=direct(q,entry);return [signed(mean),`${signed(low)} ～ ${signed(high)}`];};
 // The lines under one row of one table: [label, change, range].
 const under=(html,key)=>{
  const from=html.indexOf(`data-ab-open="${key}"`),rest=html.slice(html.indexOf('</tr>',from)+5);
  const block=/^(?:\s*<tr class="ab-sub">.*?<\/tr>)*/.exec(rest)[0];
  return [...block.matchAll(/<th scope="row">(.*?)<\/th><td[^>]*>.*?<\/td><td>.*?<\/td><td[^>]*>(.*?)<\/td><td>(.*?)<\/td>/g)].map(x=>[x[1].replace(/<[^>]*>/g,'').split(' ')[0],x[2],x[3]]);
 };
 c.setSort(null);c.open.clear();
 let html=c.abReport(crossed);
 assert.equal(html.match(/ab-toggle/g).length,6);assert.doesNotMatch(html,/ab-sub/);
 assert.doesNotMatch(html,/data-ab-open="(quality-)?total"/);
 c.open.add('quality-even');c.open.add('2');html=c.abReport(crossed);
 assert.deepEqual(under(html,'quality-even'),names.map((name,entry)=>[name,...expected(1,entry)]));
 assert.deepEqual(under(html,'2'),['劣势','势均力敌','优势'].map((name,q)=>[name,...expected(q,2)]));
 assert.equal(html.match(/ab-sub/g).length,6);assert.doesNotMatch(html,/NaN|undefined|null|ab-venue|[>][主客]</);
 const order=()=>under(c.abReport(crossed),'quality-even').map(line=>line[0]).join();
 c.setSort({key:'d.xgd',direction:-1});assert.equal(order(),'Wide,Block,Press');
 c.setSort({key:'name',direction:1});assert.equal(order(),'Block,Press,Wide');
 assert.deepEqual(under(c.abReport(crossed),'2').map(line=>line[0]),['劣势','势均力敌','优势']);
 c.setSort(null);assert.equal(order(),'Press,Block,Wide');
 // One opponent: the team qualities have nothing to unfold, and no table repeats them.
 c.open.add('0');
 const lone=c.abReport({...crossed,runs:crossed.runs.filter(r=>r.tactic_pool_entry.index===0)});
 assert.doesNotMatch(lone,/data-ab-open="quality-/);assert.doesNotMatch(lone,/对手战术/);
 // A quality without matches has no arrow.
 const early=c.abReport({...crossed,runs:crossed.runs.filter(r=>!r.variant.includes('_2_'))});
 assert.doesNotMatch(early,/data-ab-open="quality-favourite"/);assert.match(early,/data-ab-open="quality-even"/);
 c.open.clear();
}
console.log('A/B summary, opponent table and ranges verified');
// The combined range when some qualities have few finished matches. The old size is the number of seeds.
{
 const old=vm.createContext({catalog:{points:{least:100}},comparedName:(job,group)=>group==='A'?'战术 A':'战术 B',isComparison:()=>true,esc:String,fmt:String,pct:String,FM27I18n:{language:'en',translate:x=>x}});
 const part=source.slice(source.indexOf('const abT95'),source.indexOf('function experimentOverview'));
 const changed=part.replace('const n=Math.min(...[...parts.values()].map(part=>part.length));','const n=blocks.size;');
 assert.notEqual(changed,part);vm.runInContext(tacticNames+changed,old);
 const figures=(context,counts)=>{
  const matches=counts.flatMap((count,quality)=>Array.from({length:count},(_,seed)=>['A','B'].map(group=>({group,seed,venue:'H',key:'0',
   quality:'q'+quality,qualities:counts.length,gf:1,ga:1,xga:1,xg:1+(group==='B')*Math.sin(3*seed+7*quality)}))).flat());
  const {a,b,d}=context.abRow(matches),width=range=>range&&range[1]-range[0];
  const apart=context.abDifference(matches.map(m=>({...m,seed:m.seed+(m.group==='B'?1000:0)})));
  return {all:JSON.stringify([a,b,d,apart]),d:width(d.range),b:width(b.range),apart:width(apart.range)};
 };
 for(const counts of [[20,20,20],[5,5],[2,2,2],[20],[3]])assert.equal(figures(c,counts).all,figures(old,counts).all);
 for(const counts of [[20,20,3],[8,7,5],[5,4,2]]){
  const now=figures(c,counts),before=figures(old,counts);
  for(const key of ['d','b','apart'])assert.ok(now[key]>before[key],`${counts} ${key}`);
 }
}
