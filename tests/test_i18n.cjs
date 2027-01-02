const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const ui = path.join(__dirname, '../src/tactics_ui');
function text(data, ignored=false){return {nodeType:3,data,parentElement:{closest:()=>ignored}};}
async function environment(system,browser){
 const title=text('战术板'), status=text('已选 19 队'), log=text('保持队形',true);
 const name=text('张 三（保持队形）');
 const control={nodeType:1,childNodes:[],value:'保持队形',attrs:{placeholder:'选择存档'},
  matches:()=>false,hasAttribute(k){return k in this.attrs;},getAttribute(k){return this.attrs[k];},setAttribute(k,v){this.attrs[k]=v;}};
 const root={nodeType:1,childNodes:[title,status,log,name,control],matches:()=>false,hasAttribute:()=>false};
 const original={teams:[{name:'张 三（保持队形）',instructions:{1:123},players:[{name:'张 三（保持队形）',attributes:[15,18]}]}]};
 const state=structuredClone(original);
 let callback;
 const context={window:{},navigator:{language:browser},document:{documentElement:root},state,
  fetch:async()=>({ok:true,json:async()=>({language:system})}),
  MutationObserver:class{constructor(fn){callback=fn;}observe(){}disconnect(){}}};
 vm.createContext(context);
 for(const file of ['desktop-transport.js','i18n-messages.js','i18n-en.js','i18n.js'])vm.runInContext(fs.readFileSync(path.join(ui,file),'utf8'),context);
 // Browser globals expose window properties as identifiers.
 await context.window.FM27I18n.ready;
 return {context,title,status,log,name,control,original,state,mutate:node=>callback([{type:'characterData',target:node}])};
}
(async()=>{
 // The OS setting overrides a browser with the opposite language.
 const en=await environment('en','zh-CN');
 // Populate the isolated window object as the browser would before re-evaluation.
 // Catalogue is referenced on window, so no global alias is needed.
 assert.equal(en.title.data,'Tactics board');
 assert.match(en.status.data,/Selected 19 teams/);
 assert.equal(en.name.data,'张 三（保持队形）');
 assert.equal(en.log.data,'保持队形');
 assert.equal(en.control.value,'保持队形');
 assert.equal(en.control.attrs.placeholder,'Choose save');
 assert.deepEqual(en.state,en.original);
 const translate=en.context.window.FM27I18n.translate;
 assert.equal(translate('普通联赛 / 洲际联赛阶段（13）'),'League / continental league phase (13)');
 assert.equal(translate('快速模式：本场未采集射手、助攻及红黄牌明细，比分与球队统计已核对。'),'Fast mode: scorers, assists and cards were not recorded for this match. The score and team statistics were checked.');
 assert.equal(translate('自定义'),'Custom');
 assert.equal(translate('保持队形'),'Hold Shape');
 assert.equal(translate('有球阶段配置'),'In-possession phase Configuration');
 assert.equal(translate('导入客队战术池'),'Import into away tactic pool');
 assert.equal(translate('主队球员 01'),'Home player 01');
 assert.equal(translate('主队已加载比赛战术：Counter 4231'),'Home match tactic loaded: Counter 4231');
 assert.equal(translate('客队已加载比赛战术：Counter 4231。未使用比赛引擎读取此文件。'),'Away match tactic loaded: Counter 4231. The file was read without the match engine.');
 assert.equal(en.context.window.FM27I18n.label('Lions · 客场复测 · 10场'),'Lions · Away retest · 10 matches');assert.equal(en.context.window.FM27I18n.label('客场复测'),'客场复测');
 // The app names a manager preset itself; the name is also part of the names of experiments.
 assert.equal(en.context.window.FM27I18n.label('教练偏好预设 · Custom Wing Play'),'Manager-preferred preset · Custom Wing Play');
 assert.equal(en.context.window.FM27I18n.label('Match-test v 教练偏好预设 · 我的战术 #01'),'Match-test v Manager-preferred preset · 我的战术 #01');
 assert.equal(en.context.window.FM27I18n.label('未入比赛名单'),'Not in the matchday squad');
 assert.equal(en.context.window.FM27I18n.translate('重新启动引擎 2 次'),'2 engines restarted');
 assert.equal(en.context.window.FM27I18n.translate('重新启动引擎 1 次'),'1 engine restarted');
 assert.equal(en.context.window.FM27I18n.translate('重赛 1 场'),'1 match replayed');
 const cause='引擎意外结束，代码 0xC0000005 (game_plugin.dll)';
 assert.equal(en.context.window.FM27I18n.translate(`比赛引擎连续 5 次意外结束，其间没有完成任何比赛。原因：${cause}。已完成的比赛已保留，可继续此实验`),
  'The match engine ended unexpectedly 5 times in a row without finishing a match. Cause: the engine ended unexpectedly, code 0xC0000005 (game_plugin.dll). Finished matches are kept; the experiment can be resumed.');
 // Where an opponent's tactic comes from is a sentence of the app, also when the save's data hold it as a field.
 {
  const origin='教练偏好预设 · Coach · 边路进攻 · 主偏好 4-2-2-2 / 次偏好 4-2-2-2 · 按同风格最接近阵型匹配；非当天实战还原。',line=text(origin);
  en.context.saveOpponents={opponents:[{name:'张 三俱乐部',source:origin}]};en.mutate(line);assert.doesNotMatch(line.data,/[\u3400-\u9fff]/);
  const club=text('张 三俱乐部');en.mutate(club);assert.equal(club.data,'张 三俱乐部');
  delete en.context.saveOpponents;
 }
 // Text put together from words has no stray spaces, and a part after a comma begins small unless a name does.
 for(const [text,english] of [['比赛重要性（双方共用）','Match importance (both teams)'],['默认／手动设置','Default / Set manually'],['0／0／10','0 / 0 / 10'],['选择 .fm 存档','Select .fm Save'],['95% 区间 32.0% — 80.7%','95% range 32.0% to 80.7%'],
  ['每个主场约 +0.19（95% 区间 +0.02 ～ +0.37）','about +0.19 per home match (95% range +0.02 to +0.37)'],['势均力敌：-0.666，4 对','Evenly matched: -0.666, 4 pairs']])assert.equal(translate(text),english);
 assert.match(translate('选择「按球员」'),/“By player”/);
 assert.equal(translate('立刻反击'),'Counter-Attack');
 assert.equal(translate('重新组织防守'),'Regroup');
 assert.equal(translate('立即反抢'),'Counter-Press');
 assert.equal(translate('为每个对手生成主场和客场两套战术。首次运行较慢。'),
  'Creates a home and an away tactic for each opponent. The first run is slower.');
 assert.equal(translate('比赛样本缺少球员资料'),"The match sample is missing the player's data");
 for(const [text,english] of [['已导入 4 套真实AI战术','Imported 4 real AI tactics'],['已导入 1 套战术','Imported 1 tactic'],['相同的战术只列一次，少列 1 套','Equal tactics are listed once: 1 fewer in the list'],['1 套未能导入','1 could not be imported']])assert.equal(translate(text),english);
 // A saved experiment's failure text reads the same as a new one's.
 for(const end of ['','，未自动重跑整场比赛'])assert.equal(translate('3项原生比赛或数据校验失败；现场与原种子保留'+end),'3 matches failed simulation or data checks. Their files and seeds were kept');
 // One of anything is singular, in a whole message and in text put together from words; 11, 21, 0.1 and a range are not one.
 for(const [text,english] of [['战术：1 套测试，1 个对手','Tactics: 1 to test, 1 opponent'],['战术：主队，1 个对手','Tactics: home team, 1 opponent'],['战术：11 套测试，21 个对手','Tactics: 11 to test, 21 opponents'],
  ['1 套战术 · 1 个对手 · 每套 1 场','1 tactic · 1 opponent · 1 match each'],['1 套战术 · 2 个对手 · 每套 1,001 场','1 tactic · 2 opponents · 1,001 matches each'],
  ['1 / 1 场','1 of 1 match'],['已完成 0 / 1 场','0 of 1 match complete'],['已读取 1 套战术','1 tactic read'],['1 个实验','1 experiment'],['1 × 1 种实力 = 1 场','1 × 1 quality = 1 match'],
  ['场数太少：1 个对手没有比赛','Too few matches: 1 opponent gets none'],['1 个文件正在使用，未清理','1 file is in use and was not removed'],['平均每赛季 0.1 分','0.1 points per season on average'],
  ['请选择1–1个不重复的真实对手方案','Choose 1–1 different real opponent plans'],['已选 1 队','Selected 1 team'],['已选 11 队','Selected 11 teams'],
  ['同联赛（11/11可用）','Same league (11/11 Available)'],['Adelaide（23人） · 人类经理执教','Adelaide (23 players) · Human-managed'],
  ['1项原生比赛或数据校验失败；现场与原种子保留','1 match failed simulation or data checks. Its files and seed were kept']])assert.equal(translate(text),english);
 // No message says "1 matches" or "1 match are". Records of one match that differ are never one.
 for(const key of Object.keys(en.context.window.FM27EnglishMessages).filter(key=>key.includes('{}')&&!key.startsWith('{} 份记录属于'))){
  const said=translate(key.replaceAll('{}','1'));
  for(const [all,between,word] of said.matchAll(/(?<![\d.,–-])\b1 ((?:[a-z-]+ ){0,3}?)([a-z-]+s)\b/g))
   assert.ok(/^(is|was|has|does|this|those|his|its|contains|stays|needs|gets|plays|counts|brings|across|less|keys|ms|as)$/.test(word)||/\b(of|to|for|in|is|has|at|than|match|tactic|from|with|left|per|was|max|those)\b/.test(between),`${said} <${all}>`);
  assert.doesNotMatch(said.replaceAll('1 must have',''),/(?<![\d.,–-])\b1 (?:[a-z-]+ ){1,4}?(?:are|were|have|their)\b/);
 }
 // What is said about a game platform that is not ready, with the ending of each place.
 for(const reason of fs.readFileSync(path.join(ui,'../desktop_engine.py'),'utf8').match(/'[^'\n]*拥有 FM27 的账号。'/g))for(const end of ['已完成场次已保留，可继续未完成场次。','处理后请重试。'])
  assert.match(translate(reason.slice(1,-1)+end),/^The [^\u3400-\u9fff]* the account that owns FM27\. (Finished matches are kept\. You can resume the rest|Then try again)\.$/);
 en.status.data='正在模拟 2 / 6';en.mutate(en.status);
 assert.equal(en.status.data,'Simulating 2 / 6');
 en.mutate(en.status);assert.equal(en.status.data,'Simulating 2 / 6');
 en.state.teams[0].players[0].name='保持队形（测试）';
 en.name.data='保持队形（测试）';en.mutate(en.name);
 assert.equal(en.name.data,'保持队形（测试）');
 const zh=await environment('zh-CN','en-US');
 assert.equal(zh.title.data,'战术板');assert.equal(zh.control.attrs.placeholder,'选择存档');
 const dictionary=en.context.window.FM27English;
 // English role names follow the game: unique within a phase and the words of the role's id.
 // The catalogue is one of the private inputs (docs/DEVELOPMENT.md); without it these checks are left out.
 if(fs.existsSync(path.join(ui,'catalog.json'))){
 const catalog=JSON.parse(fs.readFileSync(path.join(ui,'catalog.json'),'utf8'));
 const plain=text=>text.toLowerCase().replace(/[^a-z]/g,'');
 const exceptions={OPLineKeeper:'Line-Holding Keeper',OPWideCoverCentralMidfielder:'Wide Covering Central Midfielder',OPWideCoverDefensiveMidfielder:'Wide Covering Defensive Midfielder'};
 for(const phase of [0,1]){
  const seen=new Map();
  for(const role of catalog.roles.filter(role=>role.phase===phase)){
   const name=dictionary[role.label];
   assert.ok(name,`No English name for ${role.id}`);
   assert.ok(!seen.has(name),`${role.id} and ${seen.get(name)} are both "${name}"`);
   seen.set(name,role.id);
   if(exceptions[role.id])assert.equal(name,exceptions[role.id]);
   else assert.equal(plain(name),plain(role.id.replace(/^OP/,'')),`${role.id} is "${name}"`);
  }
 }
 // Mentalities and instructions are named by id, as the game names them: unique within a group,
 // a team group by the words of its id, every option by a name.
 const named=en.context.window.FM27EnglishCatalog,unique=names=>assert.equal(new Set(names).size,names.length,names.join(', '));
 assert.deepEqual(catalog.mentalities.map(item=>named.mentalities[item.id]),['Very Defensive','Defensive','Cautious','Balanced','Positive','Attacking','Very Attacking']);
 for(const kind of ['team','player'])for(const group of catalog[kind+'_instructions']){
  const names=named[kind][group.id];
  assert.ok(names.label);
  unique(group.options.map(option=>names.options[option.id]));
  for(const option of group.options)assert.ok(names.options[option.id]);
 }
 unique(catalog.team_instructions.map(group=>named.team[group.id].label));
 // In English the catalogue carries these names, and a lab row's phrases resolve through them.
 const i18n=en.context.window.FM27I18n,copy=i18n.catalogue(JSON.parse(JSON.stringify(catalog)));
 assert.equal(copy.mentalities[1].label,'Defensive');
 assert.equal(translate('防守'),'Defending');
 assert.equal(i18n.instruction('team','球门球','短传'),'Short');
 assert.equal(i18n.instruction('team','传球方式','短传'),'Shorter');
 assert.equal(i18n.instruction('team','球门球'),'Goal Kicks');
 assert.equal(i18n.instruction('player','角色','中锋'),'中锋');
 // The mentality is offered to the labs as a team setting and takes the game's seven names.
 assert.equal(i18n.instruction('team','比赛心态'),'Mentality');
 assert.deepEqual(catalog.mentalities.map(item=>i18n.instruction('team','比赛心态',item.label)),['Very Defensive','Defensive','Cautious','Balanced','Positive','Attacking','Very Attacking']);
 assert.equal(zh.context.window.FM27I18n.catalogue(JSON.parse(JSON.stringify(catalog))).mentalities[1].label,'防守');
 // Slot names are unique, cover every slot and never read as a role name, the goalkeeper apart.
 const slots=en.context.window.FM27EnglishPositions,roleNames=new Set(catalog.roles.map(role=>dictionary[role.label]));
 assert.deepEqual(Object.keys(slots).sort(),catalog.positions.map(position=>position.id).sort());
 assert.equal(new Set(Object.values(slots)).size,catalog.positions.length);
 assert.deepEqual(Object.values(slots).filter(name=>roleNames.has(name)).sort(),['Attacking Midfielder','Central Midfielder','Centre-Back','Defensive Midfielder','Goalkeeper']);
 // The board's short names cover every slot and stay short.
 const board=en.context.window.FM27EnglishBoardPositions;
 assert.deepEqual(Object.keys(board).sort(),catalog.positions.map(position=>position.id).sort());
 for(const name of Object.values(board))assert.ok(name.length<=18&&!/[\u3400-\u9fff]/.test(name),name);
 }
 const messages=en.context.window.FM27EnglishMessages;
 // i18n.js reuses whole Chinese messages of three characters or more as words.
 const words=word=>dictionary[word]||word.length>2&&messages[word];
 // Any other run must stand inside a complete message, not only share its words.
 const inMessage=(text,at,word)=>Object.keys(messages).some(key=>{
  for(let i=key.indexOf(word);i>=0;i=key.indexOf(word,i+1))if(text.startsWith(key,at-i))return true;
  return false;
 });
 for(const filename of fs.readdirSync(ui).filter(f=>/\.(js|html)$/.test(f)&&!f.startsWith('i18n'))){
  let text=fs.readFileSync(path.join(ui,filename),'utf8');
  const missing=body=>[...body.matchAll(/[\u3400-\u9fff]+/g)].filter(m=>!words(m[0])&&!inMessage(body,m.index,m[0])).map(m=>m[0]);
  // Innermost values become {}, as in the message keys, so nested templates are read as well.
  let left=missing(text);
  for(let next;left.length&&(next=text.replace(/\$\{[^{}]*(?:\{\}[^{}]*)*\}/g,'{}'))!==text;text=next){
   const still=new Set(missing(next));left=left.filter(word=>still.has(word));
  }
  assert.deepEqual(left,[],`Missing translation in ${filename}`);
 }
 // What the server says is a whole message too: word by word, English gets Chinese word order.
 const server=path.join(ui,'..'),spoken=[];
 // The calibration module speaks on the command line only.
 for(const filename of fs.readdirSync(server).filter(f=>f.endsWith('.py')&&f!=='fm27_career_calibration.py'))
  for(const [,quote,text,more] of fs.readFileSync(path.join(server,filename),'utf8').matchAll(/(?:ValueError\(|stage\(|'stage': ?|\['stage'\] ?= ?|stage=)f?(['"])((?:(?!\1).)*[\u3400-\u9fff](?:(?!\1).)*)\1(\s*\+)?/g)){
   const said=value=>translate((text+(more?'{}':'')).replace(/\{[^{}]*\}/g,value));
   // The rest of a longer message stands further on in the source.
   const begins=text.replace(/\{[^{}]*\}/g,'{}');
   if(['7','有球'].every(value=>/[\u3400-\u9fff]/.test(said(value)))&&!Object.keys(messages).some(key=>key.length>begins.length&&key.startsWith(begins)))spoken.push(filename+': '+text);
  }
 assert.deepEqual(spoken,[]);
 // Text built from values is only visible once rendered, so render a lab report.
 const report=en.context;
 Object.assign(report,{FM27I18n:report.window.FM27I18n,catalog:{attributes:[{label:'Passing'}],lab_matchups:[]},roles:()=>({Forward:{label:'Forward'}}),
  resultsView:()=>'',tacticsView:()=>'',bind:()=>{},poll:async()=>{},esc:String,$:()=>null});
 const pool=fs.readFileSync(path.join(ui,'tactic-pool.js'),'utf8');
 vm.runInContext(pool.slice(pool.indexOf('const labMatchupNames'),pool.indexOf('function labConditions(')),report);
 vm.runInContext(pool.slice(pool.indexOf('const labOpponentName'),pool.indexOf('const updateRunbarHeight')),report);
 const results=fs.readFileSync(path.join(ui,'experiment-results.js'),'utf8');
 vm.runInContext(results.slice(results.indexOf('const abT95'),results.indexOf('// Matches from the tested team')),report);
 vm.runInContext(fs.readFileSync(path.join(ui,'attribute-analysis.js'),'utf8'),report);
 const metric={delta:.1,standard_error:.01};
 const row={slot:0,attribute:0,player:'Player',before:60,after:75,phases:[{position:'ST',role:'Forward'},{position:'ST',role:'Forward'}],
  n:4,selected:true,recommended:false,lower:.1,upper:.2,xg_difference_per_three:.1,xg_difference_per_point:.03,standard_error:.01,
  exploration:{n:4,metrics:{xg_difference:metric}},
  metrics:Object.fromEntries(['goals_for','goals_against','xg','xga','xg_difference'].map(k=>[k,metric])),
  opponents:['underdog','even','favourite'].map((matchup,i)=>({name:'Opponent',delta:.12,n:4,matchup,reverse:i%2}))};
 const html=report.attributeScreenReport({id:'x',name:'Test',status:'complete',completed:8,total:8,attribute_report:[row],
  attribute_screen:{schema:2,side:0,home_away:true,players:'automatic',matchups:[],tested_slots:[0],cases:[row],opponent_names:['Opponent'],seed_count:4,
   exploration_seeds:[1,2,3,4],validation_seeds:[5,6,7,8],candidate_threshold:.02,strong_threshold:.05,candidate_limit:5,recommendation_limit:3}});
 // The labels of the attribute lab, in estimated points and in xG difference.
 for(const text of ['稳定推荐：两个阶段均达到 +0.030 估计积分，至少 8 对，多数种子和对手为正，且收益通过检验：如果所有属性都毫无作用，至多 5% 的位置会有属性误获此等级。',
  '稳定推荐：两个阶段均达到 +0.050 净 xG，至少 8 对，多数种子和对手为正，且收益远大于误差。','复测为正：验证收益为正。两次达线：两个阶段的总收益均达到 +0.010 估计积分，或每点收益均达到 +0.0033。',
  '“两次达线”和“复测为正”只把收益与所设收益线比较，不是检验：复测中毫无作用的属性，最多约有一半也会两次达线。请看 95% 区间。'])assert.doesNotMatch(translate(text),/[\u3400-\u9fff]/);
 const shown=html.split(/<[^>]*>/).filter(piece=>/[\u3400-\u9fff]/.test(piece)).map(piece=>translate(piece));
 assert.ok(shown.length>10);
 assert.deepEqual(shown.filter(piece=>/[\u3400-\u9fff]/.test(piece)),[]);
 // The guide is fully translated and names only the filter the results have.
 const app=fs.readFileSync(path.join(ui,'app.js'),'utf8'),guide=app.match(/function guideView\(\)\{return `([^`]*)`/)[1]
  .split(/<[^>]*>/).filter(piece=>/[\u3400-\u9fff]/.test(piece)).map(piece=>translate(piece.trim()));
 assert.ok(guide.length>10);
 assert.deepEqual(guide.filter(piece=>/[\u3400-\u9fff]/.test(piece)),[]);
 assert.match(guide.join(' '),/Above the tables you can filter by team quality\./);
 // No text has two different translations: the later one would silently win.
 const meanings=new Map();
 for(const [,key,value] of fs.readFileSync(path.join(ui,'i18n-messages.js'),'utf8').matchAll(/^ ("(?:[^"\\]|\\.)*"): ("(?:[^"\\]|\\.)*")/gm)){
  assert.equal(meanings.get(key)??value,value,key);meanings.set(key,value);
 }
 assert.ok(meanings.size>1000);
 console.log('OS language, dynamic rendering, native values, names and transition labels verified');
})().catch(error=>{console.error(error);process.exitCode=1;});
