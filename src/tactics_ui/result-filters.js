'use strict';

// Results page: filters by tactic and by opponent. They narrow the list of experiments and the
// opponent rows of the result tables. The record of a tactic has a choice of its own. Names and
// fingerprints come from the server's index, which reads only small files.
const resultFilters={tactics:[],opponents:[],index:null,key:null};
const resultFiltering=()=>resultFilters.tactics.length+resultFilters.opponents.length>0;
const resultOpponentShown=name=>!resultFilters.opponents.length||resultFilters.opponents.some(chosen=>chosen.name===name);
// Stored names the app gave itself (the default opponent, a default experiment name) read in the display language.
const resultName=name=>FM27I18n.translate(FM27I18n.label(name)||name);
// Same tactic by fingerprint where both sides know it, by name otherwise.
const resultSameTactic=(chosen,id,name)=>chosen.id&&id?chosen.id===id:chosen.name===name;
function resultExperimentShown(job){
 if(!resultFiltering())return true;
 const known=resultFilters.index?.[job.id];
 if(!known)return false;
 return (!resultFilters.tactics.length||resultFilters.tactics.some(chosen=>known.tactics.some(([id,name])=>resultSameTactic(chosen,id,name))))
  &&(!resultFilters.opponents.length||known.opponents.some(resultOpponentShown));
}
// What can be chosen: every known tactic once, numbered where one name stands for several.
function resultFilterChoices(){
 const tactics=new Map(),opponents=new Set();
 for(const known of Object.values(resultFilters.index||{})){
  for(const [id,name] of known.tactics)if(name){
   const found=tactics.get(name)??tactics.set(name,new Set()).get(name);
   if(id)found.add(id);
  }
  for(const name of known.opponents)if(name)opponents.add(name);
 }
 const names=[...tactics.keys()].sort((a,b)=>a.localeCompare(b));
 return {opponents:[...opponents].sort((a,b)=>a.localeCompare(b)).map(name=>({name,label:resultName(name)})),tactics:names.flatMap(name=>{
  const ids=[...tactics.get(name)],label=resultName(name);
  return ids.length<2?[{id:ids[0]??'',name,label}]:ids.map((id,index)=>({id,name,label:`${label} #${index+1}`}));
 })};
}
function resultFilterBar(){
 const choices=resultFilterChoices(),hidden=history.filter(job=>!resultExperimentShown(job)).length;
 const field=(kind,title,options)=>`<label>${title} <input type="search" list="result-filter-${kind}" data-result-filter="${kind}" placeholder="输入以搜索"></label>
  <datalist id="result-filter-${kind}">${options.map(option=>`<option value="${esc(option.label)}"></option>`).join('')}</datalist>${
  resultFilters[kind].map((item,index)=>`<button type="button" class="button small filter-chip" data-result-filter-remove="${kind}:${index}" aria-label="移除"><span translate="no">${esc(item.label)}</span> ×</button>`).join('')}`;
 return `<div class="result-filters" id="result-filters">${field('tactics','战术',choices.tactics)}${field('opponents','对手',choices.opponents)}${
  resultFiltering()?`<span class="tiny muted">已隐藏 ${hidden} 个实验</span><button type="button" class="button small" id="result-filter-clear">清除筛选</button>`:''}</div>`;
}
async function resultFilterLoad(){
 const key=history.map(job=>`${job.id}:${job.status}`).join();
 if(key===resultFilters.key)return;
 resultFilters.key=key;
 try{resultFilters.index=(await api('/api/combined',{index:true})).jobs;}catch(error){resultFilters.key=null;return;}
 if(view==='results')render();
}
function resultFilterChanged(){
 render();
}
const resultFilterBind=bind;
bind=function(){
 resultFilterBind();
 if(view!=='results')return;
 resultFilterLoad();
 $$('[data-result-filter]').forEach(input=>input.onchange=()=>{
  const kind=input.dataset.resultFilter,choices=resultFilterChoices()[kind];
  const found=choices.find(choice=>choice.label===input.value);
  if(!found||resultFilters[kind].some(item=>item.label===input.value))return;
  resultFilters[kind].push(found);resultFilterChanged();
  $(`[data-result-filter="${kind}"]`)?.focus({preventScroll:true});
 });
 $$('[data-result-filter-remove]').forEach(button=>button.onclick=()=>{
  const [kind,index]=button.dataset.resultFilterRemove.split(':');
  resultFilters[kind].splice(+index,1);resultFilterChanged();
 });
 const clear=$('#result-filter-clear');
 if(clear)clear.onclick=()=>{resultFilters.tactics=[];resultFilters.opponents=[];resultFilterChanged();};
};
const resultFilterView=resultsView;
resultsView=function(){return (history.length&&!combined.shown?resultFilterBar():'')+resultFilterView();};
