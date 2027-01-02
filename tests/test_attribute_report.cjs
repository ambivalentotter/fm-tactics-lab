const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

(async () => {
 const metric = {delta:0.005,standard_error:0.001};
 const row = {slot:0,attribute:0,player:'<script>unsafe</script>',before:60,after:75,
  phases:[{position:'ST',role:'Forward'},{position:'ST',role:'Forward'}],
  n:40,selected:true,recommended:false,lower:0.001,upper:0.009,
  xg_difference_per_three:0.005,xg_difference_per_point:0.005/3,standard_error:0.001,
  exploration:{n:16,metrics:{xg_difference:metric}},
  metrics:Object.fromEntries(['goals_for','goals_against','xg','xga','xg_difference'].map(k=>[k,metric])),
  opponents:[{name:'Opponent',delta:0.005,n:40}]};
 const higher={...row,attribute:1,xg_difference_per_three:0.025,xg_difference_per_point:0.025/3};
 const job = {id:'report-test',name:'Test',status:'complete',completed:112,total:112,
  attribute_screen:{schema:2,tested_slots:[0],cases:[row],opponent_names:['Opponent'],seed_count:40,
   exploration_seeds:Array.from({length:16},(_,i)=>i),validation_seeds:Array.from({length:40},(_,i)=>16+i),
   candidate_threshold:0.02,strong_threshold:0.05,candidate_limit:5,recommendation_limit:3},
  attribute_report:[row,higher]};
 let exported;
 const button = {};
 const context = {selectedJob:job,catalog:{attributes:[{label:'Passing'},{label:'Finishing'}]},
  roles:()=>({Forward:{label:'Forward'}}),resultsView:()=>'',tacticsView:()=>'',bind:()=>{},poll:async()=>{},
  esc:s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),
  $:id=>id==='#export-attribute-report'?button:null,
  DOMParser:class {parseFromString(html){return {documentElement:{outerHTML:html.slice(15)},createTreeWalker:()=>({nextNode:()=>null})};}},
  NodeFilter:{SHOW_TEXT:4},window:{FM27I18n:{language:'zh-CN',translate:s=>s}},
  downloadFile:(name,html)=>{assert.equal(name,'attribute-report-report-test.html');exported=html;}};
 vm.createContext(context);
 const pool=fs.readFileSync(path.join(__dirname,'../src/tactics_ui/tactic-pool.js'),'utf8');
 vm.runInContext(pool.slice(pool.indexOf('const labMatchupNames'),pool.indexOf('function labConditions(')),context);
 vm.runInContext(pool.slice(pool.indexOf('const labOpponentName'),pool.indexOf('const updateRunbarHeight')),context);
 const results=fs.readFileSync(path.join(__dirname,'../src/tactics_ui/experiment-results.js'),'utf8');
 vm.runInContext(results.slice(results.indexOf('const abT95'),results.indexOf('// Matches from the tested team')),context);
 vm.runInContext(fs.readFileSync(path.join(__dirname,'../src/tactics_ui/attribute-analysis.js'),'utf8'),context);
 assert.deepEqual([...context.attributeCheckedSlots({querySelectorAll:()=>[
  {checked:true,value:'1'},{checked:true,value:'4'}]} )],[1,4]);
 const html=context.attributeScreenReport(job);
 assert(html.includes('暂无复测为正的属性'));
 assert(html.includes('候选：复测未转正'));
 // A real 95% range from the seeds' own spread: 40 pairs, t = 2.023. An old report's stored bounds are not used.
 assert(html.includes('<th>95% 区间</th>'));
 assert(html.includes('<td>+0.003 ～ +0.007</td>'));
 assert(html.includes('<th>实际收益排名</th>'));
 assert(html.includes('<th>每点敏感度排名</th>'));
 assert(html.includes('探索 2 / 2<br>验证 2 / 2'));
 assert(!html.includes('探索候选（待验证）'));
 assert(html.includes('<td>1</td><td>Finishing</td>'));
 assert(html.indexOf('<td>1</td><td>Finishing</td>') < html.indexOf('<td>2</td><td>Passing</td>'));
 assert(!html.includes('<script>unsafe'));
 context.bind();button.onclick();
 assert(exported.startsWith('<!doctype html>'));
 assert(!exported.includes('id="export-attribute-report"'));
 assert(exported.includes('95% 区间'));
 job.attribute_screen.selection_policy='dual_v1';
 higher.recommended=true;higher.recommendation_tier='preliminary';
 const revised=context.attributeScreenReport(job);
 const overview=revised.slice(0,revised.indexOf('<details>'));
 assert(overview.includes('复测为正'));
 assert(overview.includes('40/40 对'));
 assert(revised.includes('两次达线：两个阶段的总收益均达到 +0.020'));
 assert(revised.includes('不是检验：复测中毫无作用的属性，最多约有一半也会两次达线。请看 95% 区间。'));
 assert(!/一般推荐|初步关注/.test(revised));
 assert(revised.includes('多数种子和对手为正，且收益远大于误差。'));
 // Labs in estimated points test the top label; the text says for what and is translated.
 const tested=JSON.parse(JSON.stringify(job).replaceAll('"xg_difference":','"estimated_points":'));tested.attribute_screen.measure='points';
 assert(context.attributeScreenReport(tested).includes('且收益通过检验：如果所有属性都毫无作用，至多 5% 的位置会有属性误获此等级。'));
 higher.n=1;
 assert(context.attributeScreenReport(job).includes('探索 2 / 2<br>验证 1 / 2'));
 assert(context.attributeScreenReport(job).includes('<td>—</td><td>—</td><td>Finishing</td>'));
 higher.n=40;
 const savedReport=job.attribute_report;
 delete job.attribute_report;job.status='error';job.error='marker busy';
 const incomplete=context.attributeScreenReport(job);
 assert(incomplete.includes('关键属性报告尚未生成'));
 assert(incomplete.includes('继续未完成场次即可生成报告。'));
 job.status='running';
 assert(!context.attributeScreenReport(job).includes('继续未完成场次即可生成报告。'));
 job.attribute_report=savedReport;
 // Home and away matches against an opponent are one figure; two opponents of one name stay apart.
 assert.deepEqual(JSON.parse(JSON.stringify(context.attributeOpponents([0,1].flatMap(twin=>[{name:'X',matchup:'even',reverse:0,n:30,delta:.1+twin},{name:'X',matchup:'even',reverse:1,n:10,delta:.5+twin}])
  .concat({name:'Y',n:0,delta:null})))).map(row=>[row.name,row.n,row.delta==null?null:+row.delta.toFixed(3)]),[['X',40,.2],['X',40,1.2],['Y',0,null]]);
 // Judged by estimated points, with the xG difference beside them.
 const pointed=JSON.parse(JSON.stringify(job));pointed.attribute_screen.measure='points';
 for(const row of pointed.attribute_report){row.exploration.metrics={estimated_points:{delta:.011}};row.metrics.xg_difference={delta:.033};}
 const judged=context.attributeScreenReport(pointed);
 assert(judged.includes('<th>探索估计积分变化</th>')&&judged.includes('<th>验证净 xG 变化</th>')&&!judged.includes('探索 xG 差变化'));
 assert(judged.includes('<td>+0.011</td><td>+0.025</td><td>+0.033</td>'));
 console.log('Research recommendations and standalone export verified');
})().catch(error=>{console.error(error);process.exitCode=1});
