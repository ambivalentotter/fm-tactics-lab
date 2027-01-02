'use strict';
// "Start Football Manager" in the bottom left corner of every page. The server does the work and says what it is doing (desktop_game_start.py).
{
 const foot=document.createElement('div');foot.className='rail-foot';
 foot.append($('.rail-bottom'));
 const part=document.createElement('div');part.id='game-start-part';part.hidden=true;
 part.innerHTML='<p id="game-start-line" role="status" hidden></p><button type="button" id="game-resume" class="button small" hidden>恢复比赛</button><button type="button" id="game-start" class="button small" aria-label="启动 Football Manager"><span id="game-start-long">启动 Football Manager</span><span id="game-start-short" aria-hidden="true" translate="no">▶ FM</span></button>';
 foot.append(part);$('.rail').append(foot);
 const hint=document.createElement('span');hint.id='game-hint';hint.hidden=true;
 hint.textContent=hint.title='请先启动游戏再开始比赛；比赛进行时 Steam 不会启动游戏。';$('.run-main').after(hint);
 const line=$('#game-start-line'),start=$('#game-start'),resume=$('#game-resume');
 let timer,clear,shown='',reads=0;
 const say=text=>{
  if(shown===text)return;
  shown=text;line.textContent=text;line.hidden=!text;
  if(text&&window.innerWidth<=850)toast(text);
 };
 function draw(state,asked){
  const was=part.dataset.step||'';
  part.hidden=hint.hidden=!state.available;part.dataset.step=state.step||'';
  start.disabled=state.busy;resume.hidden=!state.offer;
  // How the last start ended is news only to the page that saw it.
  if(state.step||asked||was){
   say(state.message);clearTimeout(clear);
   if(!state.step)clear=setTimeout(()=>say(''),20000);
  }
  if(was!==(state.step||''))void readQueue();
 }
 async function read(asked){
  clearTimeout(timer);const number=++reads;
  let state;
  try{state=await (asked?api(asked,{now:true}):api('/api/game'));if(number===reads)draw(state,asked);}
  catch(error){if(asked)toast(error.message);}
  if(number===reads)timer=setTimeout(read,state?.step?700:10000);
 }
 start.onclick=()=>{start.disabled=true;void read('/api/game/start').finally(()=>{if(!part.dataset.step)start.disabled=false;});};
 resume.onclick=()=>{resume.hidden=true;void read('/api/game/resume');};
 const bootBeforeGame=boot;
 boot=async function(){void read();await bootBeforeGame();};
}
