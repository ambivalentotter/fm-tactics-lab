'use strict';
// The browser closes a menu when the page around it is drawn anew. While one is open, drawing therefore waits: only
// live reports can draw then, as every click of the user closes the menu first. What the last report brought is
// kept as always and drawn as soon as the menu is closed, with or without a choice.
const menuHeld=new Map();let menuTimer=null;
const menuOpen=()=>{try{return !!document.querySelector('#workspace select:open');}catch(_){return false;}}; // unknown to an old browser
function menuClosed(){
 if(menuOpen()){menuTimer=setTimeout(menuClosed,50);return;}
 menuTimer=null;
 // The whole page includes its parts.
 const draws=menuHeld.has('page')?[menuHeld.get('page')]:[...menuHeld.values()];menuHeld.clear();
 const menu=document.activeElement?.matches?.('#workspace select')?[...document.activeElement.attributes].find(({name})=>name==='id'||name.startsWith('data-')):null;
 for(const draw of draws)draw();
 // The keyboard stays on the menu just used.
 if(menu&&document.activeElement===document.body)document.querySelector(`#workspace select[${menu.name}="${CSS.escape(menu.value)}"]`)?.focus({preventScroll:true});
}
const menuWaits=(name,draw)=>function(...given){
 if(!menuOpen())return draw.apply(this,given);
 menuHeld.set(name,()=>draw.apply(this,given));
 menuTimer??=setTimeout(menuClosed,50);
};
render=menuWaits('page',render);
compareRedraw=menuWaits('comparison',compareRedraw);
combinedDraw=menuWaits('record',combinedDraw);
