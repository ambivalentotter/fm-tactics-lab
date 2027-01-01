'use strict';
// The data folder's card: compress the match logs of all finished experiments.
window.addEventListener('DOMContentLoaded', () => {
 const card = document.querySelector('#data-settings details');
 if (!card) return;
 const add = (tag, text, parent) => {
  const element = document.createElement(tag);
  element.textContent = text;
  return parent.appendChild(element);
 };
 const row = add('p', '', card);
 const start = add('button', '压缩已完成实验的比赛日志', row);
 const stop = add('button', '停止', row);
 start.id = 'pack-logs';
 stop.id = 'pack-logs-stop';
 start.type = stop.type = 'button';
 start.className = stop.className = 'button';
 stop.hidden = true;
 add('small', '日志内容逐字节不变，仍可下载和核对。新实验自动压缩。旧版程序不能完整使用压缩后的实验：无法下载其日志，也无法继续这些实验。请勿用旧版程序继续已暂停的实验，否则它会被标记为失败。', add('p', '', card));
 const status = add('p', '', card);
 status.id = 'pack-logs-status';
 status.setAttribute('role', 'status');
 const size = bytes => (Math.max(0, bytes) / 1e6).toFixed(1);

 function show(report) {
  const active = Boolean(report?.active);
  start.disabled = active;
  stop.hidden = !active;
  if (!report) return active;
  const kept = report.problems.length ? `${report.problems.length} 个文件或实验未能压缩，已保持原样，原因见启动日志` : '';
  let text;
  if (active) text = report.waiting ? '等待比赛结束后继续压缩' : `正在压缩：已处理 ${report.done} / ${report.total} 个实验，节省 ${size(report.saved)} MB`;
  else if (report.files) text = `已压缩 ${report.files} 个文件，节省 ${size(report.saved)} MB`;
  else text = report.cancelled || kept ? '没有压缩任何文件' : '没有需要压缩的日志';
  status.textContent = [text, kept].filter(Boolean).join('；');
  return active;
 }

 let timer = null;
 async function follow() {
  clearTimeout(timer);
  try {
   if (show((await editorRequest('/api/match-packs')).report)) timer = setTimeout(follow, 1000);
  } catch (error) {
   status.textContent = error.message;
   start.disabled = false;
  }
 }
 const press = action => async () => {
  start.disabled = true;
  try {
   show((await editorRequest('/api/match-packs/' + action, {})).report);
   follow();
  } catch (error) {
   status.textContent = error.message;
   start.disabled = false;
  }
 };
 start.onclick = press('start');
 stop.onclick = press('cancel');
 follow();
});
