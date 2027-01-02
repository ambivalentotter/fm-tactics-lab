// The experiment history: one line for each experiment, its result in a few words, filters, series, ticks, hiding,
// deleting, the way back to the same place, speed and English, on made-up experiments.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const ui=path.join(__dirname,'../src/tactics_ui'),read=name=>fs.readFileSync(path.join(ui,name),'utf8');
const results=read('experiment-results.js'),labs=read('tactical-analysis.js'),app=read('app.js'),saves=read('save-mode.js');
const part=(text,from,to)=>text.slice(text.indexOf(from),text.indexOf(to,text.indexOf(from)));
// Just enough of the page: the list keeps its days as children, as historyDraw writes them.
class Element{
 constructor(){this.children=[];this.dataset={};this.style={};this.html='';this.drawn=0;}
 set innerHTML(html){this.html=html;this.drawn++;this.children=[];}get innerHTML(){return this.html;}
 get childElementCount(){return (this.html.match(/class="history-(row|day)/g)||[]).length||+!!this.html;}
 get firstElementChild(){return this.children[0]??null;}
 get nextElementSibling(){return this.parent.children[this.parent.children.indexOf(this)+1]??null;}
 insertBefore(node,before){node.parent=this;this.children.splice(before?this.children.indexOf(before):this.children.length,0,node);}
 remove(){this.parent.children.splice(this.parent.children.indexOf(this),1);}
 contains(){return false;}
 querySelectorAll(selector){
  const html=this.children.map(child=>child.html).join('')+this.html;
  return selector.includes('tick')?[...html.matchAll(/data-history-tick="([^"]+)"/g)].map(found=>({dataset:{historyTick:found[1]}})):selector==='button'?[{}]:[];
 }
 querySelector(){return null;}
 get text(){return this.children.map(child=>child.html).join('');}
}
const metrics=(points,more={})=>({n:200,win_rate:.4,points,...more}),now=new Date(2027,0,2,12).getTime()/1000;
const job=(id,more={})=>({id,name:'Run '+id,status:'complete',mode:'single',created:now,completed:200,total:200,metrics:{B:metrics(1.5)},...more});
const screen=(kind,report,more={})=>({experiment_type:'tactical_screen',tactical_screen:{kind,options:[{},{},{}],...more},tactical_report:report,metrics:{}});
const elements={},stores=[{},{}],store=kept=>({getItem:name=>kept[name]??null,setItem:(name,value)=>{kept[name]=value;}});
const asked=[],toasts=[],opened=[];let question='',agree=true,fail='';
function page(language='zh-CN',translate=text=>text){
 const c=vm.createContext({history:[],view:'results',combined:{},resultFilters:{index:{},tactics:[],opponents:[]},esc:text=>String(text).replace(/"/g,'&quot;').replace(/</g,'&lt;'),
  FM27I18n:{language,translate,label:text=>text},resultFiltering:()=>false,resultExperimentShown:()=>true,resultFilterBind(){},bind(){},render(){},
  fmt:x=>Number(x).toFixed(2),localStorage:store(stores[0]),sessionStorage:store(stores[1]),selectedJob:null,polledJob:null,barJob:null,showRunbar(){},
  document:{activeElement:null,createElement:()=>new Element()},window:{scrollY:0,scrollTo(_,y){this.scrollY=y;}},
  confirm:text=>{question=text;return agree;},toast:text=>toasts.push(text),openJob:async id=>{opened.push(id);},
  api:async(url,data)=>{if(data.id===fail)throw Error('locked');asked.push([url,data.id]);},
  showResultsTab(tab){c.tab=tab;},$:name=>elements[name]??null,$$:()=>[]});
 vm.runInContext(part(app,'function isComparison','\n')+part(labs,'function jobProgress','function automaticReport')+part(results,'const historyBaselines','function historyBaseline')+part(results,'const abNumber','const abWhole')+part(results,'const abTone','\n')
  +part(results,'function historyBaseline','function resultDelta')
  +part(saves,'function experimentsGone','const saveBindPrevious')+part(read('combined-results.js'),'const combinedArrow','\n')+read('experiment-history.js')
  +';Object.assign(globalThis,{list:historyList,baselines:historyBaselines,result:historyResult,draw:historyDraw,found:historyFound,tick:historyTick,act:historyAct,open:historyOpen,leave:historyLeave,back:historyReturn,view_:historyView,unfold:historyUnfold,days:historyDays})',c);
 for(const name of ['#history-list','#history-bar','#history-menus'])elements[name]=new Element();
 return c;
}
let c=page();
const plain=value=>JSON.parse(JSON.stringify(value)),clean=html=>assert.doesNotMatch(html,/NaN|undefined|null|\[object/);

// The result of each kind in a few words, estimated points first.
const proof=(verdict,gain,more={})=>({proof:{verdict,gain,won:{own:1,new:1+gain},...more},result:{verdict}});
for(const [made,want] of [
 [job('a',{mode:'comparison',points_gap:[.2,.1,.3]}),['B 更好 +0.20 分','up']],
 [job('a',{mode:'comparison',points_gap:[-.2,-.3,-.1]}),['B 更差 -0.20 分','down']],
 [job('a',{mode:'comparison',points_gap:[.02,-.1,.2]}),['没有明确差别 +0.02 分','']],
 // Too few matches for an estimate: the points won by both.
 [job('a',{mode:'comparison',points_gap:null,metrics:{A:metrics(1.2),B:metrics(1.3)}}),['实得积分 A 1.20，B 1.30','']],
 [job('a',screen('best',proof('better',.12))),['更好 +0.12 分','up']],
 [job('a',screen('best',proof('unclear',.02))),['未能证实 +0.02 分','']],
 // A verdict by xG of an earlier version has no points.
 [job('a',screen('best',proof('better',.12,{won:undefined}))),['更好','up']],
 [job('a',screen('best',{result:{verdict:'none'}})),['没有找到更好的战术','']],
 // A second proof decides alone.
 [job('a',screen('best',{...proof('unclear',.02),again:{verdict:'better',gain:.09,won:{}}})),['更好 +0.09 分','up']],
 [job('a',screen('role',{options:[{retest:{state:'real'}},{},{}]})),['1 / 3 项有真实作用','']],
 [job('a',screen('team',{options:[{},{},{}]})),['没有证实任何选项','']],
 [job('a',screen('team',[])),['','']],
 [job('a',{experiment_type:'season',metrics:{},season_report:{kinds:{S:{points:{mean:71.26}}}}}),['平均每赛季 71.3 分','']],
 [job('a',{experiment_type:'setpiece_episode',metrics:{B:{goals_per_100:4.25}}}),['每 100 次进 4.3 球','']],
 [job('a'),['实得积分 1.50','']],
 [job('a',{status:'paused'}),['已暂停','']],[job('a',{status:'error'}),['失败','down']],[job('a',{status:'queued'}),['等待中','']]])assert.deepEqual(plain(c.result(made)),want);
c.resultFilters.index={a:{xp:1.42,net:.3,tactics:[['x','Found Tactic']],opponents:['City']}};
assert.deepEqual(plain(c.result(job('a'))),['估计积分 1.42 · 净 xG +0.30','']);

c.resultFilters.index.a={xp:null,net:-.4,tactics:[],opponents:[]};assert.deepEqual(plain(c.result(job('a'))),['实得积分 1.50 · 净 xG -0.40','']);
c.resultFilters.index={a:{xp:1.42,net:.3,tactics:[['x','Found Tactic']],opponents:['City']}};

// Days from the newest, a series as one line, its experiments in playing order.
const member=(id,place,last,more={})=>job(id,{created:now-86400+place,series:{id:'s',place,count:2,tactic:last?'':'T'+place,last},...more});
c.history=[job('a'),job('b',{created:now-60,status:'cancelled',completed:80,mode:'comparison',tactic_snapshots:{A:{name:'Press'},B:{name:'Run b'}}}),
 member('s3',2,true,{...screen('compare',{leader:1},{compare:{},tactics:[{name:'One'},{name:'Two & "Co"'}]}),completed:500}),member('s2',1,false,screen('best',proof('better',.1))),member('s1',0,false,screen('best',proof('unclear',0))),
 job('c',{created:now-40*86400})];
c.draw();
let html=elements['#history-list'].text;clean(html);
assert.equal(elements['#history-list'].children.length,3);
assert.match(html,/Run a[^]*单套战术[^]*估计积分 1\.42[^]*>200<[^]*Run b<\/b> <small>Press<\/small>[^]*两套战术[^]*已取消[^]*>80 \/ 200<[^]*寻找最佳战术：2 套战术<\/b> <small>T0, T1[^]*第一：Two & &quot;Co&quot;[^]*>900<[^]*Run c/);
assert.doesNotMatch(html,/Run s1/);assert.match(html,/今天|昨天|2027|1月|2025|2026/);
const order=()=>[...elements['#history-list'].text.matchAll(/data-history-open="(\w+)"/g)].map(found=>found[1]).join();
c.unfold('series s',true);assert.equal(order(),'a,b,s1,s2,s3,c');assert.ok(page().list.open.has('series s'),'open after a restart');
// Before the final round a series says how many tactics it improved.
c.history.find(item=>item.id==='s3').status='paused';c.draw();assert.match(elements['#history-list'].text,/1 \/ 2 套已改进/);c.history.find(item=>item.id==='s3').status='complete';
c.list.open.clear();

// Search goes through names, tactics and opponents, filters through kind and state; a hit inside a series is shown.
const ids=()=>c.found().map(item=>item.id).join();
for(const [filter,want] of [[{search:'found city'},'a'],[{search:'press'},'b'],[{search:'RUN B'},'b'],[{search:'t1'},'s2'],[{search:'nothing'},''],[{kind:'best'},'s2,s1'],[{kind:'ab'},'b'],[{state:'ended'},'b'],[{state:'complete',kind:'single'},'a,c']]){
 Object.assign(c.list,{search:'',kind:'',state:'',...filter});assert.equal(ids(),want,JSON.stringify(filter));
}
Object.assign(c.list,{search:'t1',kind:'',state:''});c.draw();assert.equal(order(),'s2');
assert.match(elements['#history-bar'].html,/找到 1 \/ 6 个实验[^]*清除筛选/);
// Folded while searching, a series is open again with the next search and as it was without one.
c.unfold('series s',false);assert.equal(order(),'');assert.ok(!c.list.open.size);c.list.folded.clear();
c.list.search='nothing';c.draw();assert.match(elements['#history-list'].html,/没有符合的实验/);
// An experiment is also found by the name it had before.
c.history[0].old_name='Find best tactic #03';c.list.search='best tactic #03';assert.deepEqual(plain(c.found().map(job=>job.id)),[c.history[0].id]);delete c.history[0].old_name;
c.list.search='';c.draw();assert.match(elements['#history-bar'].html,/^<span>6 个实验<\/span>$/);
assert.match(c.view_(),/单套战术 \(2\)[^]*寻找最佳战术 \(2\)[^]*未完成 \(1\)/);assert.doesNotMatch(c.view_(),/赛季模拟|已隐藏/);

// A tick draws only its day again. A series and a day tick all they hold, Shift everything between.
const days=elements['#history-list'].children,drawn=()=>days.map(day=>day.drawn),before=drawn();
c.tick('a',true);assert.deepEqual(drawn().map((count,index)=>count-before[index]),[1,0,0]);
assert.match(elements['#history-bar'].html,/已选 1 个实验 · 200 场/);assert.doesNotMatch(elements['#history-bar'].html,/对照这两个实验/);
c.tick('series s',true);assert.deepEqual([...c.list.ticked].sort(),['a','s1','s2','s3']);
c.tick('series s',false);c.tick('a',false);c.tick('a',true);c.tick('series s',true,true);assert.deepEqual([...c.list.ticked].sort(),['a','b','s1','s2','s3']);
c.act('none');assert.equal(c.list.ticked.size,0);
c.tick('a',true);c.tick('c',true);assert.match(elements['#history-bar'].html,/对照这两个实验/);

(async()=>{
 // Two of one kind: the later one's page opens with the earlier as its comparison; the place in the list is kept.
 c.window.scrollY=640;c.leave();await c.act('compare');
 assert.equal(c.baselines.get('a'),'c');assert.deepEqual(opened,['a']);assert.equal(c.tab,'one');assert.equal(c.window.scrollY,0);
 c.back();assert.equal(c.window.scrollY,640);c.draw();assert.match(elements['#history-list'].text,/history-row last"><input type="checkbox" data-history-tick="a"/);

 // Hidden ones leave the list and its count of states, not the program; they come back the same way, also in the next session.
 c.list.ticked.clear();c.tick('b',true);c.act('hide');assert.equal(ids(),'a,s3,s2,s1,c');assert.equal(asked.length,0);
 assert.match(elements['#history-menus'].html,/已隐藏 \(1\)/);
 const next=page();next.history=c.history;assert.deepEqual([...next.list.hidden],['b']);assert.equal(next.list.last,'a');
 c=next;c.list.state='hidden';assert.equal(ids(),'b');c.tick('b',true);assert.match(elements['#history-bar'].html,/重新显示在列表中/);c.act('hide');c.list.state='';assert.equal(ids(),'a,b,s3,s2,s1,c');

 // Deleting asks once for all, leaves out what is playing or paused, and stops at the first problem.
 const button={};c.history[0].status='running';
 c.tick('a',true);c.tick('b',true);c.tick('c',true);
 agree=false;await c.act('delete',button);assert.equal(asked.length,0);assert.equal(question,'永久删除 2 个实验（280 场比赛）及其本地结果和日志？');
 agree=true;fail='c';await c.act('delete',button);
 assert.deepEqual(asked,[['/api/jobs/delete','b']]);assert.equal(toasts.at(-1),'locked');assert.equal(ids(),'a,s3,s2,s1,c');assert.deepEqual([...c.list.ticked],['a','c']);
 fail='';await c.act('delete',button);assert.equal(question,'永久删除「Run c」及其本地结果和日志？');assert.equal(toasts.at(-1),'实验已删除');assert.equal(ids(),'a,s3,s2,s1');
 // The one shown is replaced by the newest that is left.
 c.history[0].status='complete';c.selectedJob=c.history[0];vm.runInContext('selectedJob=history[0];experimentsGone(["a"])',c);assert.equal(opened.at(-1),'s3');

 // 1,000 experiments.
 c.history=Array.from({length:1000},(_,index)=>job('n'+index,{created:now-index*7200,name:'Experiment '+index}));c.list.days.clear();elements['#history-list']=new Element();
 const start=process.cpuUsage();c.draw();c.list.search='99';c.draw();c.list.search='';c.draw();
 assert.equal(order().split(',').length,1000);assert.ok(process.cpuUsage(start).user<2e6,'the list is slow');

 // English: every text of the list, the line above it and the menus has its message.
 const source=vm.createContext({window:{}});
 for(const name of ['i18n-en.js','i18n-messages.js'])vm.runInContext(read(name),source);
 const messages={...source.window.FM27English,...source.window.FM27EnglishMessages};
 const patterns=Object.keys(messages).filter(key=>key.includes('{}')).map(key=>RegExp('^'+key.split('{}').map(text=>text.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('.*?')+'$'));
 const known=text=>text in messages||patterns.some(pattern=>pattern.test(text));
 const missing=new Set(),check=text=>{if(/[\u3400-\u9fff]/.test(text)&&!text.split(' · ').every(piece=>known(piece))&&!known(text))missing.add(text);return 'EN';};
 c=page('en',check);c.resultFilters.index={x:{xp:1.4,net:.1,tactics:[],opponents:[]}};
 const many=[job('x'),job('y'),...[[.2,.1,.3],[-.2,-.3,-.1],[0,-1,1]].map((gap,index)=>job('g'+index,{mode:'comparison',points_gap:gap})),...['better','worse','unclear'].flatMap((verdict,index)=>[job('p'+index,screen('best',proof(verdict,.1))),job('q'+index,screen('best',proof(verdict,.1,{won:undefined})))]),
  job('m',screen('best',{result:{verdict:'none'}})),job('r',screen('role',{options:[{retest:{state:'real'}}]})),job('t',screen('role',{options:[{}]})),job('u',{experiment_type:'setpiece_episode',metrics:{B:{goals_per_100:4}}}),
  job('v',{experiment_type:'season',metrics:{},season_report:{kinds:{S:{points:{mean:70}}}}}),job('w',{experiment_type:'save_opponents',mode:'comparison',points_gap:null,metrics:{A:metrics(1),B:metrics(1)}}),member('s1',0,false,screen('best',null)),
  ...['queued','running','paused','cancelled','interrupted','error'].map(status=>job(status,{status,created:now-86400*3}))];
 c.history=many;c.draw();assert.doesNotMatch(elements['#history-list'].text,/[\u3400-\u9fff]/);
 const visible=html=>[...html.matchAll(/>([^<]+)</g),...html.matchAll(/(?:placeholder|aria-label|title)="([^"]+)"/g)].map(found=>found[1].replace(/ \(\d+\)$/,'').trim()).forEach(check);
 visible(c.view_());visible(elements['#history-bar'].html);c.tick('x',true);c.tick('y',true);visible(elements['#history-bar'].html);
 c.list.hidden=new Set(['x','y']);c.draw();visible(elements['#history-bar'].html);c.list.search='x';c.draw();c.list.ticked.clear();c.draw();visible(elements['#history-bar'].html);c.list.search='none';c.draw();
 for(const text of ['今天','昨天',question,'永久删除 2 个实验（280 场比赛）及其本地结果和日志？','正在删除 1 / 2','已删除 2 个实验','实验已重新显示在列表中','实验已隐藏，比赛仍计入战术战绩'])check(text.replace('「Run c」','「x」'));
 assert.deepEqual([...missing],[]);
 console.log('Experiment history verified');
})().catch(error=>{console.error(error);process.exit(1);});
