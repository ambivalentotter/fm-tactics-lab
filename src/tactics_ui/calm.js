'use strict';
// The bottom bar, and the page's small menus. Loaded last, after every script has added its controls.

// The bar is the same on every page: one row with what every run uses, its state, Options and Run. Everything
// else is in a panel above it that stays closed until asked for; a short note beside its button names what
// is not at its default there.
{
 const bar=$('.runbar'),inputs=$('.run-inputs'),make=(tag,name)=>{const element=document.createElement(tag);element.className=name;return element;};
 const label=id=>$('#'+id).closest('label');
 const row=make('div','run-row'),main=make('div','run-main'),more=make('div','run-more'),actions=make('div','run-actions');
 main.append(label('count'),tacticsButton,label('quick-score-mode'),label('worker-mode'),label('workers'),label('worker-budget'));
 const groups=[
  ['比赛条件',[conditionInputs.querySelector('.run-quality'),label('run-venues'),$('#run-condition-note'),runSettings]],
  ['两队',[label('run-familiarity')]],
  ['种子',[label('seed-mode'),label('seed')]],
  ['数据与记录',[label('experiment-name'),label('event-telemetry')]],
 ];
 groups.forEach(([name,controls],index)=>{
  const group=make('div','run-group'),title=make('span','run-group-name'),body=make('div','run-group-body');
  title.id='run-group-'+index;title.textContent=name;group.setAttribute('role','group');group.setAttribute('aria-labelledby',title.id);
  body.append(...controls);group.append(title,body);more.append(group);
  // The labs have conditions of their own; familiarity and seeds are the bar's on every page.
  if(!['两队','种子'].includes(name))group.dataset.runOnly='';
 });
 conditionInputs.remove();
 more.id='run-more';
 const toggle=make('button','button');
 toggle.type='button';toggle.id='run-options-toggle';toggle.setAttribute('aria-controls','run-more');
 toggle.innerHTML='<span>选项</span><i aria-hidden="true"></i>';
 const note=make('span','run-note tiny');note.id='run-options-note';
 actions.append(toggle,note,$('#pause'),$('#cancel'),$('#run-match-count'),$('#run'));
 inputs.remove();
 row.append(main,$('.run-description'),actions);bar.prepend(more,row);

 const show=open=>{more.hidden=!open;toggle.setAttribute('aria-expanded',String(open));};
 toggle.onclick=()=>{
  show(more.hidden);
  localStorage.setItem('fm27-run-more',more.hidden?'closed':'open');
 };
 show(localStorage.getItem('fm27-run-more')==='open');
 // A value that cannot be used is never pointed at inside a closed block.
 document.addEventListener('invalid',event=>{
  if(more.contains(event.target))show(true);
  const block=event.target.closest('details:not([open])');
  if(block)block.open=true;
 },true);

 // In the order of the panel; the first of them fit beside the button, the tooltip has all.
 let uneven=''; // stands out: the two teams are not equally strong
 const changed=()=>{
  const seed=$('#seed-mode').value==='random'?'随机种子':$('#seed').value!=='42'?`种子 ${$('#seed').value}`:'';
  const qualities=saveMode==='save'?['even']:runQualities(),familiarity=$('#run-familiarity').value;
  const importance=$('#match-importance'),board=qualities.length||!state||!catalog?null:boardTeamsText(runTeams());
  uneven=board?.short;
  const usual=$('#execution-enabled').checked&&$$('[data-execution-component]').every(input=>input.value==='70');
  const played=usual||$('#execution-enabled').disabled?'':['30','100'].includes(familiarity)?`战术熟悉度 ${familiarity}`:familiarity==='engine'?'战术熟悉度由引擎计算':'执行力手动';
  if(view==='lab')return [played,seed].filter(Boolean);
  return [
   board?.short,board?.teams,
   qualities.length>2?'三种实力':qualities.join()==='even'?'':qualities.map(id=>labMatchupNames[id]).join(' + '),
   saveMode!=='save'&&!$('#run-venues').value?'仅主场':'',
   played,
   !importance.disabled&&importance.value!=='13'?matchImportanceLabel():'',
   saveMode==='save'&&!careerTwoRounds?'单轮测试':'',
   seed,
   $('#experiment-name').value.trim()?'已命名':'',
   $('#event-telemetry').checked&&!$('#event-telemetry').disabled?'逐事件日志':'',
  ].filter(Boolean);
 };
 const describe=()=>{
  const items=changed(),text=items.join(' · ');
  if(note.dataset.text===text)return;
  note.dataset.text=text;
  note.innerHTML=items.map(item=>`<span${item===uneven?' class="over"':''}>${esc(item)}</span>`).join(' · ');
  note.title=text;
 };
 for(const type of ['input','change','click'])document.addEventListener(type,()=>setTimeout(describe));

 const calmRender=render;
 render=function(){
  calmRender();
  bar.dataset.view=view;
  describe();
 };
}

// Small menus (File, Export): one open at a time; a click elsewhere, a choice or Esc closes them.
// A menu that is open when the results are redrawn stays open.
{
 const openMenus=()=>$$('details.menu[open]');
 document.addEventListener('click',event=>{
  for(const menu of openMenus())if(!menu.contains(event.target)||event.target.closest('.menu-items button'))menu.open=false;
 });
 document.addEventListener('keydown',event=>{
  if(event.key!=='Escape')return;
  for(const menu of openMenus()){menu.open=false;menu.querySelector('summary').focus();}
 });
 const menuRender=render;
 render=function(){
  const open=openMenus().map(menu=>menu.dataset.menu);
  menuRender();
  for(const name of open){const menu=$(`details.menu[data-menu="${name}"]`);if(menu)menu.open=true;}
 };
}

// Bulk editing of players stays as it was left while the page is redrawn.
document.addEventListener('toggle',event=>{
 if(event.target.matches?.('.team-bulk-controls'))teamBulkOpen=event.target.open;
},true);
