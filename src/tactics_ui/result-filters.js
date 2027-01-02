'use strict';

// Filters by tactic and by opponent in the list of experiments. Names and fingerprints come from the
// server's index, which reads only small files.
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
// What can be chosen: every known tactic once, with its label where one name stands for several.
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
  return ids.length<2?[{id:ids[0]??'',name,label}]:ids.map((id,index)=>({id,name,label:label+(tacticLabel(id)?` · ${tacticAdded(name,tacticLabel(id))||FM27I18n.translate('最早的版本')}`:` #${index+1}`)}));
 })};
}
function resultFilterBar(){
 const choices=resultFilterChoices(),hidden=history.filter(job=>!resultExperimentShown(job)).length;
 const field=(kind,title,options)=>`<label>${title} <input type="search" list="result-filter-${kind}" data-result-filter="${kind}" placeholder="输入以搜索"></label>
  <datalist id="result-filter-${kind}">${options.map(option=>`<option value="${esc(option.label)}"></option>`).join('')}</datalist>${
  resultFilters[kind].map((item,index)=>`<button type="button" class="button small filter-chip" data-result-filter-remove="${kind}:${index}" aria-label="移除"><span translate="no">${esc(item.label)}</span> ×</button>`).join('')}`;
 return `<div class="result-filters">${field('tactics','战术',choices.tactics)}${field('opponents','对手',choices.opponents)}${
  resultFiltering()?`<span class="tiny muted">已隐藏 ${hidden} 个实验</span><button type="button" class="button small" data-result-filter-clear>清除筛选</button>`:''}</div>`;
}
async function resultFilterLoad(){
 const key=history.map(job=>`${job.id}:${job.status}`).join();
 if(key===resultFilters.key)return false;
 resultFilters.key=key;
 try{resultFilters.index=(await api('/api/combined',{index:true})).jobs;}catch(error){resultFilters.key=null;return false;}
 return true;
}
// Draws the filters into the list of experiments; changed() narrows that list.
function resultFilterBind(place,changed){
 const redraw=focus=>{
  place.innerHTML=resultFilterBar();changed();
  const all=(name,event,act)=>place.querySelectorAll(`[data-result-filter${name}]`).forEach(element=>element[event]=()=>act(element));
  all('','onchange',input=>{
   const kind=input.dataset.resultFilter,choices=resultFilterChoices()[kind],found=choices.find(choice=>choice.label===input.value);
   if(!found||resultFilters[kind].some(item=>item.label===input.value))return;
   resultFilters[kind].push(found);redraw(`[data-result-filter="${kind}"]`);
  });
  all('-remove','onclick',button=>{
   const [kind,index]=button.dataset.resultFilterRemove.split(':');
   resultFilters[kind].splice(+index,1);redraw(`[data-result-filter="${kind}"]`);
  });
  all('-clear','onclick',()=>{resultFilters.tactics=[];resultFilters.opponents=[];redraw('[data-result-filter]');});
  if(focus)place.querySelector(focus)?.focus({preventScroll:true});
 };
 redraw();
 Promise.all([resultFilterLoad(),tacticNamesLoad()]).then(([read,named])=>{if((read||named)&&place.isConnected)redraw();});
}
