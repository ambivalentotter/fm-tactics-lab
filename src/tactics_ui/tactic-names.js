'use strict';

// What is shown after a tactic's name where several share it, and after one that a search found: see desktop_names.py.
// The server finds the words; a saved name never changes.
// A label is {name, zh, en, zh_full, en_full, also}: also holds the labels of the tactic's other names.
const tacticNames={labels:{},jobs:{},key:null,asking:false};
const tacticLabel=id=>tacticNames.labels[id]??null;
// The tactic that a group of an experiment played: A or B, the number of a compared tactic, start or found of a
// search, o and the number of an opponent.
const tacticLabelOf=(job,group)=>tacticLabel(tacticNames.jobs[job?.id]?.[group]);
// The words after a name, short or in full; empty where the name is enough.
function tacticAdded(name,label,full=false){
 const own=!label||label.name===name?label:label.also?.[name];
 return own?.[(/^zh/.test(FM27I18n.language)?'zh':'en')+(full?'_full':'')]||'';
}
// Name and words as one text: for a search, the options of a menu, an export, a tooltip.
function tacticFullName(name,label,full=false){
 const added=tacticAdded(name,label,full);
 return added?`${name} · ${added}`:name;
}
// The name as shown in a table or a sentence; everything is in the tooltip.
function tacticNameHtml(name,label){
 const added=tacticAdded(name,label),title=esc(tacticFullName(name,label,true));
 return `<span translate="no" title="${title}">${esc(name)}${added?` <small class="tactic-added">${esc(added)}</small>`:''}</span>`;
}
// Reads the labels where experiments were added, finished or deleted since. Tells whether any is new.
async function tacticNamesLoad(){
 const key=history.map(job=>`${job.id}:${job.status}`).join();
 if(tacticNames.asking||key===tacticNames.key)return false;
 tacticNames.asking=true;
 try{
  const before=JSON.stringify([tacticNames.labels,tacticNames.jobs]),{labels,jobs,more}=await api('/api/tactic-names',{});
  Object.assign(tacticNames,{labels,jobs,key});
  // Experiments not read yet are read behind the page: ask again in a while, not with every drawing.
  if(more)setTimeout(()=>{tacticNames.key=null;tacticNamesShow();},2000);
  return before!==JSON.stringify([labels,jobs]);
 }catch(_){return false;}  // names alone stay
 finally{tacticNames.asking=false;}
}
// Draws the results again with new labels, but never under the user's hands.
async function tacticNamesShow(){
 if(view==='results'&&await tacticNamesLoad()&&view==='results'&&!document.querySelector('dialog[open]')&&!document.activeElement?.matches('input,select,textarea'))render();
}
{
 const previous=render;
 render=function(){previous();tacticNamesShow();};
}
