// Choosing save opponents at random, and the table of results by opponent.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../src/tactics_ui/save-mode.js'),'utf8');
const cut=(from,to)=>source.slice(source.indexOf(from),source.indexOf(to,source.indexOf(from)));
const context=vm.createContext({esc:String,pct:value=>value+'%',fmt:String,careerResultScope:()=>'',isComparison:()=>false});
vm.runInContext(cut('const SAVE_OPPONENT_LIMIT','function enhanceOpponentPicker')+cut('function careerOpponentTable','const saveResultsPrevious')
 +';Object.assign(globalThis,{limit:SAVE_OPPONENT_LIMIT});',context);

// The page offers as many teams as the server accepts.
const server=fs.readFileSync(path.join(__dirname,'../src/fm27_tactics_server.py'),'utf8');
assert.equal(context.limit,Number(server.match(/^MAX_SAVE_OPPONENTS = (\d+)/m)[1]));

// Ten teams: three hidden by the filter, two without a tactic, one of them hidden as well.
const rows=Array.from({length:10},(_,id)=>({id,hidden:id>=7,box:id===2||id===9?null:{id,checked:id===8||id===0},querySelector(){return this.box;}}));
const list={querySelectorAll:selector=>selector==='[data-opponent-row]'?rows:rows.map(row=>row.box).filter(Boolean)};
const chosen=()=>rows.filter(row=>row.box?.checked).map(row=>row.id);
const times=new Map();
for(let round=0;round<400;round++){
 assert.equal(context.pickOpponentsAtRandom(list,3),6);
 assert.equal(chosen().length,3);
 for(const id of chosen())times.set(id,(times.get(id)||0)+1);
}
// Only visible teams with a tactic, each of them, and the earlier choice is replaced.
assert.deepEqual([...times.keys()].sort(),[0,1,3,4,5,6]);
assert.equal(context.pickOpponentsAtRandom(list,20),6);
assert.deepEqual(chosen(),[0,1,3,4,5,6]);

const metrics={n:4,wins:2,draws:1,losses:1,win_rate:50,possession:52,xg:1.2,xga:.9,shots:11,pass_completion:80};
const table=(...leagues)=>{
 const schedule=Object.fromEntries(leagues.map((league_name,index)=>['B_'+index+'_H',{opponent_key:'k'+index,opponent:'Team '+index,league_name}]));
 return context.careerOpponentTable({schedule,opponent_metrics:Object.fromEntries(leagues.map((_,index)=>['k'+index,{A:null,B:metrics}]))});
};
const cells=html=>[...html.matchAll(/<tr>(.*?)<\/tr>/g)].map(row=>[...row[1].matchAll(/<t[hd]>(.*?)<\/t[hd]>/g)].map(cell=>cell[1]));
// Wins, draws and losses in one column; every row has as many cells as the head.
for(const [leagues,column] of [[['L1','L1'],false],[[undefined,undefined],false],[['L1','L2'],true],[['L1','L2',undefined],true]]){
 const all=cells(table(...leagues));
 assert.ok(all.every(row=>row.length===all[0].length));
 assert.equal(all[0].includes('联赛'),column);
 assert.equal(all[1][all[0].indexOf('场数')],'4');
 assert.equal(all[1][all[0].indexOf('胜／平／负')],'2 / 1 / 1');
}
assert.equal(cells(table('L1','L2',undefined))[3][1],'—');
// An experiment of an older version has no leagues and still shows.
assert.equal(cells(context.careerOpponentTable({opponent_metrics:{k0:{B:metrics}}})).length,2);
console.log('Random choice of opponents and results by opponent verified');
