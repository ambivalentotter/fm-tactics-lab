// A small page for tests without a browser: reads the HTML the scripts write, finds elements and fires their handlers.
const empty=new Set(['input','br','hr','img']);
const text=value=>value.replace(/&quot;/g,'"').replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&#39;/g,"'").replace(/&amp;/g,'&');
class Element{
 constructor(tag,attributes={}){
  this.tagName=tag.toUpperCase();this.attributes=attributes;this.childNodes=[];this.parentElement=null;this.style={};this.listeners={};
  this.classList={add:name=>this.setClass(name,true),remove:name=>this.setClass(name,false),toggle:(name,on)=>this.setClass(name,on)};
  this.dataset=new Proxy({},{get:(_,key)=>attributes['data-'+key.replace(/[A-Z]/g,c=>'-'+c.toLowerCase())],has:(_,key)=>'data-'+key.replace(/[A-Z]/g,c=>'-'+c.toLowerCase()) in attributes,
   set:(_,key,value)=>{attributes['data-'+key.replace(/[A-Z]/g,c=>'-'+c.toLowerCase())]=String(value);return true;}});
  this.checked='checked' in attributes;this.value=attributes.value??'';this.type=attributes.type??'';
 }
 setClass(name,on){const names=new Set(this.className.split(' ').filter(Boolean));names[on?'add':'delete'](name);this.className=[...names].join(' ');}
 get className(){return this.attributes.class??'';} set className(value){this.attributes.class=value;}
 get id(){return this.attributes.id??'';} set id(value){this.attributes.id=value;}
 get disabled(){return 'disabled' in this.attributes;} set disabled(on){if(on)this.attributes.disabled='';else delete this.attributes.disabled;}
 get hidden(){return 'hidden' in this.attributes;} set hidden(on){if(on)this.attributes.hidden='';else delete this.attributes.hidden;}
 getAttribute(name){return this.attributes[name]??null;} setAttribute(name,value){this.attributes[name]=String(value);}
 get children(){return this.childNodes.filter(node=>node instanceof Element);}
 get textContent(){return this.childNodes.map(node=>node instanceof Element?node.textContent:node).join('');}
 set textContent(value){this.childNodes=[String(value)];}
 get text(){return this.textContent.replace(/\s+/g,' ').trim();}
 get innerHTML(){return this.html??'';}
 set innerHTML(html){
  this.html=html;this.childNodes=[];let at=this;
  for(const [,close,tag,rest,plain] of html.matchAll(/<(\/?)([a-z]\w*)((?:\s+[^\s=>/]+(?:="[^"]*")?)*)\s*\/?>|([^<]+)/gi)){
   if(plain!==undefined){at.childNodes.push(text(plain));continue;}
   if(close){let up=at;while(up!==this&&up.tagName!==tag.toUpperCase())up=up.parentElement;if(up!==this)at=up.parentElement;continue;}
   const child=new Element(tag,Object.fromEntries([...rest.matchAll(/([^\s=]+)(?:="([^"]*)")?/g)].map(([,name,value])=>[name,text(value??'')])));
   child.parentElement=at;at.childNodes.push(child);if(!empty.has(tag))at=child;
  }
 }
 append(...nodes){for(const node of nodes){if(node.parentElement)node.parentElement.childNodes=node.parentElement.childNodes.filter(other=>other!==node);node.parentElement=this;this.childNodes.push(node);}}
 matches(selector){
  return selector.split(',').some(one=>{
   if(/\s/.test(one.trim()))throw Error('not supported: '+selector);
   return [...one.trim().matchAll(/:not\(:disabled\)|:checked|\[([\w-]+)(?:="?([^"\]]*)"?)?\]|#([\w-]+)|\.([\w-]+)|^[a-z]\w*/gi)].every(([part,name,value,id,cls])=>
    part===':not(:disabled)'?!this.disabled:part===':checked'?this.checked:name?name in this.attributes&&(value===undefined||this.attributes[name]===value):id?this.id===id:cls?this.className.split(' ').includes(cls):this.tagName===part.toUpperCase());});
 }
 querySelectorAll(selector){return this.children.flatMap(child=>[...(child.matches(selector)?[child]:[]),...child.querySelectorAll(selector)]);}
 querySelector(selector){return this.querySelectorAll(selector)[0]??null;}
 closest(selector){for(let at=this;at;at=at.parentElement)if(at.matches(selector))return at;return null;}
 contains(node){for(let at=node;at;at=at.parentElement)if(at===this)return true;return false;}
 addEventListener(type,run){(this.listeners[type]??=[]).push(run);} dispatchEvent(event){for(const run of this.listeners[event.type]??[])run(event);}
 focus(){} setPointerCapture(){} remove(){if(this.parentElement)this.parentElement.childNodes=this.parentElement.childNodes.filter(node=>node!==this);}
 click(){if(this.disabled)throw Error('disabled: '+JSON.stringify(this.attributes));return this.onclick?.({currentTarget:this,target:this});}
 tick(on=!this.checked){if(this.disabled)throw Error('disabled: '+JSON.stringify(this.attributes));this.checked=on;return this.onchange?.({currentTarget:this,target:this});}
}
// The names of tactics as the pages write them, without the part that asks the server while a page is drawn.
const source=require('node:fs').readFileSync(require('node:path').join(__dirname,'../src/tactics_ui/tactic-names.js'),'utf8');
const tacticNames=source.slice(0,source.indexOf('{\n const previous=render;'));
module.exports={Element,tacticNames};
