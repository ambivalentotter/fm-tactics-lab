'use strict';

// One table of tactics: a row each, sortable, with an optional difference to a reference tactic and
// lines that unfold under a row. It only draws what it is given. Ranges and number formats are those
// of the A/B report (experiment-results.js), the sort header is sortHeader (tactical-analysis.js).
//
// model = {
//   key: 'combined',          a word without spaces; several tables can be on one page
//   counts: [[key, title]],   count columns of the caller, shown first, e.g. [['matches','场数']]
//   rows: [row],
//   compared: '',             heading of the difference columns, which names what they compare; without it there are none
//   rangeNote: '',            tooltip of the range of the difference
//   shared: true,             false leaves out the column of shared situations
//   sort: null, open: new Set()   owned by the caller, changed by tacticTableBind
// }
// row = {
//   id: 'unique',
//   name: 'as saved',         never translated
//   label: null,              what tells equal names apart (tactic-names.js)
//   mark: '',                 a short Chinese tag beside the name, e.g. '基准'
//   lead: html,               before the name, e.g. a tick box
//   notes: [html],            small lines under the name; the caller escapes them
//   [count key]: number,
//   figures: {xg, xga, net, variance, freedom, gf, ga, points} or null,
//   difference: {value, variance, freedom, shared} or null,   the row's value minus the reference's
//   reference: false,         true for the row the differences are taken against
//   unfolds: false,
//   lines: [{title: '球队实力', items: [{label: html, figures, difference, [count key]}]}] or null
// }
// variance and freedom (degrees of freedom) give the 95% range; variance null shows none. A difference with
// ``critical`` has a range that many standard errors wide, for a reference that was chosen by its result.
// A row with unfolds and no lines yet is asked for through tacticTableBind's changed(focus, id).

const tacticFigureColumns=[['xg','xG'],['xga','对手 xG'],['net','净 xG'],['range','95% 区间'],['gf','进球'],['ga','失球'],['points','实得积分']];
function tacticRange(item,value){
 if(item?.variance==null)return null;
 if(!item.critical)return abRange(item[value],Math.sqrt(item.variance),item.freedom);
 const width=item.critical*Math.sqrt(item.variance);
 return [item[value]-width,item[value]+width];
}

function tacticTableValue(row,key){
 if(key==='name')return row.name;
 if(key==='range')return tacticRange(row.figures,'net')?.[0];
 if(key==='delta')return row.difference?.value;
 if(key==='delta-range')return tacticRange(row.difference,'value')?.[0];
 if(key==='shared')return row.difference?.shared;
 return key in row?row[key]:row.figures?.[key];
}
// The reference has no difference to itself: sorted by the difference it stands at the top, or at the bottom when
// the smallest comes first. Other rows without a value stay last.
function tacticTableSorted(model){
 const sort=model.sort;
 if(!sort)return model.rows;
 const byDifference=sort.key.startsWith('delta');
 return [...model.rows].sort((x,y)=>{
  const a=tacticTableValue(x,sort.key),b=tacticTableValue(y,sort.key);
  if(byDifference&&x.reference)return b==null?-1:sort.direction;
  if(byDifference&&y.reference)return a==null?1:-sort.direction;
  if(a==null||b==null)return (a==null)-(b==null);
  return sort.direction*(sort.key==='name'?a.localeCompare(b,FM27I18n.language):a-b);
 });
}
function tacticTableCells(model,item){
 const {figures,difference}=item,delta=tacticRange(difference,'value');
 return (model.compared?`<td class="ab-first ab-delta ${abTone(delta)}">${abSigned(difference?.value)}</td><td>${abBounds(delta)}</td>${model.shared===false?'':`<td>${difference?.shared??'—'}</td>`}`:'')
  +model.counts.map(([key],index)=>`<td${index?'':' class="ab-first"'}>${item[key]??''}</td>`).join('')
  +`<td class="ab-first">${abNumber(figures?.xg)}</td><td>${abNumber(figures?.xga)}</td><td>${abSigned(figures?.net)}</td><td>${abBounds(tacticRange(figures,'net'))}</td>`
  +`<td class="ab-first">${abNumber(figures?.gf)}</td><td>${abNumber(figures?.ga)}</td><td>${abNumber(figures?.points)}</td>`;
}
const tacticTableName=row=>`<span class="tactic-name" translate="no" title="${esc(tacticFullName(row.name||'',row.label,true))}">${esc(row.name||FM27I18n.translate('手动战术'))}</span>${
 tacticAdded(row.name,row.label)?`<small class="tactic-added" translate="no" title="${esc(tacticAdded(row.name,row.label,true))}">${esc(tacticAdded(row.name,row.label))}</small>`:''}`;
function tacticTableRow(model,row,width){
 const open=model.open.has(row.id),title=tacticTableName(row)+(row.mark?` <span class="tag">${row.mark}</span>`:'');
 let html=`<tr><th scope="row"><div class="tactic-cell">${row.lead||''}${row.unfolds?`<button type="button" class="ab-toggle" data-table-open="${esc(row.id)}" aria-expanded="${open}"><i aria-hidden="true">${open?'▾':'▸'}</i><span>${title}</span></button>`:`<span>${title}</span>`}</div>${
  (row.notes||[]).map(note=>`<small class="tactic-note">${note}</small>`).join('')}</th>${tacticTableCells(model,row)}</tr>`;
 for(const {title:heading,items} of open&&row.lines||[]){
  if(!items.length)continue;
  html+=`<tr class="ab-sub tactic-heading"><th scope="row">${heading}</th><td colspan="${width}"></td></tr>`;
  html+=items.map(item=>`<tr class="ab-sub"><th scope="row">${item.label}</th>${tacticTableCells(model,item)}</tr>`).join('');
 }
 return html;
}
function tacticTableHtml(model){
 const header=(key,label,first=false)=>sortHeader(key,label,first?'class="ab-first"':'',model.sort,'table-sort');
 const head=header('name',(model.rows.some(row=>row.lead)?'<small>继续比赛</small> ':'')+'战术')+(model.compared?header('delta',model.compared,true)+sortHeader('delta-range','差值 95% 区间',model.rangeNote?`title="${model.rangeNote}"`:'',model.sort,'table-sort')+(model.shared===false?'':header('shared','共同情境')):'')
  +model.counts.map(([key,label],index)=>header(key,label,!index)).join('')
  +tacticFigureColumns.map(([key,label])=>header(key,label,key==='xg'||key==='gf')).join('');
 const width=(model.compared?model.shared===false?2:3:0)+model.counts.length+tacticFigureColumns.length;
 return `<div class="table-scroll" data-tactic-table="${model.key}"><table class="ab-table tactic-table"><thead><tr>${head}</tr></thead><tbody>${
  tacticTableSorted(model).map(row=>tacticTableRow(model,row,width)).join('')}</tbody></table></div>`;
}
// Sorting and opening change model.sort and model.open, then call changed(focus, openedId):
// redraw, and put the keyboard back on the control ``focus`` selects.
function tacticTableBind(model,changed){
 const table=`[data-tactic-table="${model.key}"]`;
 $$(`${table} [data-table-sort]`).forEach(button=>button.onclick=()=>{
  const key=button.dataset.tableSort,first=key==='name'?1:-1,sort=model.sort;
  model.sort=sort?.key!==key?{key,direction:first}:sort.direction===first?{key,direction:-first}:null;
  changed(`${table} [data-table-sort="${key}"]`,null);
 });
 $$(`${table} [data-table-open]`).forEach(button=>button.onclick=()=>{
  const id=button.dataset.tableOpen,opening=!model.open.has(id);
  opening?model.open.add(id):model.open.delete(id);
  changed(`${table} [data-table-open="${id}"]`,opening?id:null);
 });
}
// The rows in the order shown, for a spreadsheet.
function tacticTableCsv(model){
 const quote=value=>'"'+String(value??'').replaceAll('"','""')+'"';
 const header=['战术','区别',...model.counts.map(column=>column[1]),'xG','对手 xG','净 xG','95% 下限','95% 上限','进球','失球','实得积分',
  ...(model.compared?[model.compared,'差值下限','差值上限',...(model.shared===false?[]:['共同情境'])]:[])].map(text=>FM27I18n.translate(text));
 const rows=tacticTableSorted(model).map(row=>{
  const figures=row.figures||{},range=tacticRange(row.figures,'net'),delta=tacticRange(row.difference,'value');
  return [row.name,tacticAdded(row.name,row.label,true),...model.counts.map(([key])=>row[key]),figures.xg,figures.xga,figures.net,range?.[0],range?.[1],
   figures.gf,figures.ga,figures.points,...(model.compared?[row.difference?.value,delta?.[0],delta?.[1],...(model.shared===false?[]:[row.difference?.shared])]:[])];
 });
 return '\ufeff'+[header,...rows].map(row=>row.map(quote).join(',')).join('\r\n');
}
