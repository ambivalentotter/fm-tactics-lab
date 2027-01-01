// The data folder's buttons work in the desktop app and in a browser.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const ui=path.join(__dirname,'../src/tactics_ui'),source=fs.readFileSync(path.join(ui,'engine-settings.js'),'utf8');
const html=fs.readFileSync(path.join(ui,'index.html'),'utf8');
(async()=>{
 for(const desktop of [true,false]){
  const elements={},calls=[];let start,answer={errors:2,temporary:14,bytes:3250000,failed:0};
  const element=id=>elements[id]??={hidden:/id="data-settings"[^>]*hidden/.test(html)&&['#data-settings','#engine-settings'].includes(id),disabled:false,textContent:'',value:'',scrollIntoView(){}};
  const context=vm.createContext({window:{addEventListener:(_,action)=>start=action},document:{title:'FM27',querySelector:element},localStorage:{'fm27-a':'1',other:'2'},
   desktopInvoke:desktop?async(name,value)=>{calls.push([name,value]);return 'D:\\Data';}:null,
   api:async(url,body)=>{calls.push([url,body]);if(answer instanceof Error&&body)throw answer;return url==='/api/data-directory'?{path:'D:\\Data'}:url==='/api/status'?{can_simulate:true,compatible:true,application_version:'v1216',fork_version:18}:answer;}});
  vm.runInContext(source,context);
  await start();
  // The File menu and the window name both versions, as the app itself gives them.
  assert.deepEqual([elements['#desktop-version']?.textContent,context.document.title],['v1216 · fork 19','FM27 · v1216 · fork 19']);
  assert.match(html,/id="desktop-version"><\/span>/);
  const click=async id=>{await elements[id].onclick();return elements['#data-status'].textContent;};
  // Both folders are opened and closed from the File menu.
  for(const hidden of [false,true,false]){elements['#open-folders'].onclick();assert.deepEqual([elements['#engine-settings'].hidden,elements['#data-settings'].hidden],[hidden,hidden]);}
  assert.equal(elements['#data-path'].value,'D:\\Data');
  // Only the desktop app can move its data.
  assert.equal(elements['#change-data-directory'].hidden,!desktop);
  for(const id of ['#open-data-directory','#remove-leftovers'])assert.ok(!elements[id].hidden&&!elements[id].disabled&&html.includes(id.slice(1)));
  assert.equal(await click('#open-data-directory'),'');
  assert.equal(calls.at(-1)[0],'/api/data-directory/open');
  assert.equal(await click('#remove-leftovers'),'已清理 2 条旧错误和 14 个临时文件（3.1 MB）');
  answer={errors:0,temporary:0,bytes:0,failed:3};
  assert.equal(await click('#remove-leftovers'),'没有需要清理的内容；3 个文件正在使用，未清理');
  answer=new Error('busy');
  assert.equal(await click('#remove-leftovers'),'busy');
  assert.equal(elements['#remove-leftovers'].disabled,false);
  if(desktop){await elements['#change-data-directory'].onclick();assert.equal(calls.at(-1)[0],'editor_change_data_directory');
   assert.deepEqual(JSON.parse(JSON.stringify(calls.at(-1)[1])),{storage:{'fm27-a':'1'}});}
 }
 console.log('Data folder buttons verified');
})().catch(error=>{console.error(error);process.exitCode=1;});
