'use strict';
// Keep diagnostics outside the rerendered tactic workspace. No storage access.
let engineNoted=false;
function showEngineStatus(status){
 const e=status.engine_compatibility||status,checking=e.reason==='checking',note=checking||e.reason==='check_timed_out';
 // The check still runs, or was not finished: one line, and nothing about folders, which are not at fault.
 document.querySelector('#engine-note').hidden=!note;document.querySelector('#engine-note-text').textContent=note?e.message:'';
 document.querySelector('#engine-again').hidden=!note||checking;document.querySelector('#engine-details').hidden=note;
 if(note)document.querySelector('#engine-settings').hidden=false;
 else if(engineNoted&&e.compatible)document.querySelector('#engine-settings').hidden=document.querySelector('#data-settings').hidden;
 engineNoted=note;
 if(checking)setTimeout(readEngineStatus,2000);
 document.querySelector('#engine-summary').textContent=e.can_simulate?(e.compatible?'本地引擎：关键接口检查通过':'本地引擎：尚未验证，可试运行'):'本地引擎：需要设置，战术编辑可正常使用';
 document.querySelector('#engine-message').textContent=e.message||'';
 document.querySelector('#engine-path').value=e.selected_game_root||'';
 document.querySelector('#engine-diagnostics').textContent=JSON.stringify({adapter:e.adapter,adapter_version:e.adapter_version,reason:e.reason,diagnostics:e.diagnostics,diagnostic_error:e.diagnostic_error,missing_files:e.missing_files,actual_dll_sha256:e.actual_dll_sha256},null,2);
 document.querySelector('#engine-details').open=!e.compatible;
 if(!e.compatible&&!note)showFolders(true);
 if(typeof updateExecutionAvailability==='function')updateExecutionAvailability(status.execution_available===true);
 if(typeof updateTelemetryAvailability==='function')updateTelemetryAvailability(status.event_telemetry_available===true);
 if(typeof updateMatchExportAvailability==='function')updateMatchExportAvailability(e.can_simulate===true);
 if(typeof updateMatchImportanceAvailability==='function')updateMatchImportanceAvailability(e.match_importance_available===true);
}
// Until the check is done. The rules can be those of another build then.
async function readEngineStatus(){
 try{
  const status=await api('/api/status');
  if(status.engine_compatibility?.reason!=='checking')await readEngineRules();
  showEngineStatus(status);
 }catch(e){setTimeout(readEngineStatus,2000);}
}
async function readEngineRules(){
 if(typeof catalog!=='undefined'&&catalog)Object.assign(catalog,window.FM27I18n.catalogue(await api('/api/catalog')));
}
async function checkEngine(button){
 button.disabled=true;
 try{
  const status=await api('/api/engine/select',{path:document.querySelector('#engine-path').value});
  await readEngineRules(); // the rules of the new build
  showEngineStatus(status);
 }
 catch(e){document.querySelector('#engine-message').textContent=document.querySelector('#engine-note-text').textContent=e.message;}
 finally{button.disabled=false;}
}
function leftoverSummary({errors,temporary,bytes,failed}){
 const removed=errors+temporary?`已清理 ${errors} 条旧错误和 ${temporary} 个临时文件（${(bytes/2**20).toFixed(1)} MB）`:'没有需要清理的内容';
 return removed+(failed?`；${failed} 个文件正在使用，未清理`:'');
}
// The game folder and the data folder. Shown unasked only when a check fails.
function showFolders(open){
 document.querySelector('#engine-settings').hidden=!open;
 document.querySelector('#data-settings').hidden=!open;
}
document.querySelector('#open-folders').onclick=()=>{
 const open=document.querySelector('#engine-settings').hidden;
 showFolders(open);
 if(!open)return;
 document.querySelector('#engine-details').open=true;
 document.querySelector('#engine-settings').scrollIntoView({block:'center'});
};
window.addEventListener('DOMContentLoaded',async()=>{
 const path=document.querySelector('#data-path');
 const change=document.querySelector('#change-data-directory');
 const notice=document.querySelector('#data-status');
 const act=(button,action)=>{button.onclick=async()=>{
  button.disabled=true;
  try{notice.textContent=await action()||'';}
  catch(e){notice.textContent=String(e?.message||e);}
  finally{button.disabled=false;}
 };};
 act(document.querySelector('#open-data-directory'),async()=>{await api('/api/data-directory/open',{});});
 act(document.querySelector('#remove-leftovers'),async()=>leftoverSummary(await api('/api/data-directory/leftovers',{})));
 // The desktop app can move its data; in a browser the folder is only shown.
 change.hidden=!desktopInvoke;
 try{
  path.value=desktopInvoke?await desktopInvoke('editor_data_directory'):(await api('/api/data-directory')).path;
  change.disabled=false;
 }catch(e){notice.textContent=String(e?.message||e);}
 if(desktopInvoke)change.onclick=async()=>{
  change.disabled=true;
  notice.textContent='如需复制，时间取决于数据大小。更改完成后工具会退出。';
  try{
   const storage=Object.fromEntries(Object.entries(localStorage).filter(([key])=>key.startsWith('fm27-')));
   await desktopInvoke('editor_change_data_directory',{storage});
   notice.textContent='';
  }catch(e){notice.textContent=String(e?.message||e);}
  finally{change.disabled=false;}
 };
 try{
  const status=await api('/api/status'),version=`${status.application_version} · fork ${status.fork_version}`;
  document.querySelector('#desktop-version').textContent=version;
  document.title+=' · '+version;
  showEngineStatus(status);
 }catch(e){document.querySelector('#engine-summary').textContent='引擎诊断读取失败：'+e.message;showFolders(true);}
 for(const id of ['#engine-check','#engine-again'])document.querySelector(id).onclick=()=>checkEngine(document.querySelector(id));
});
