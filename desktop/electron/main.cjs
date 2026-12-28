'use strict';
const {app,BrowserWindow,dialog,ipcMain,Menu,protocol}=require('electron');
const {spawn}=require('node:child_process');
const fs=require('node:fs/promises');
const path=require('node:path');
const {channel,gesture,newer,verify,recoverable}=require('./protocol.cjs');
const root=path.dirname(process.execPath);
const {scheme,pages,loadBundle,allowed}=require('./bundle.cjs');
protocol.registerSchemesAsPrivileged([{scheme,privileges:{standard:true,secure:true}}]);
let win,engine,control,closing=false,updating=false,ready=false,posted=false;
const flight=new Map(), pending=new Map();
// What the window and engine process did, next to the engine's own engine.log.
// Times, exit codes and error text only. Never pictures, samples or commands.
const logFile=path.join(process.env.LOCALAPPDATA||app.getPath('appData'),'PeopleCounter','window.log');
function note(text){
  try{
    const disk=require('node:fs');
    disk.mkdirSync(path.dirname(logFile),{recursive:true});
    try{if(disk.statSync(logFile).size>262144)disk.renameSync(logFile,logFile+'.1');}catch{}
    disk.appendFileSync(logFile,new Date().toLocaleString('sv-SE')+'  '+app.getVersion()+'  '+String(text).slice(0,5000)+'\n');
  }catch{}  // A full disk must not stop the counter.
}
const noted=new Set();
function noteOnce(text){if(!noted.has(text)&&noted.size<40){noted.add(text);note(text);}}
// Text the engine printed most recently. Native libraries explain an abort only there.
let printed='';
function lastWords(){const text=printed.trim();return text?'\n    '+text.split(/\r?\n/).join('\n    '):'';}
app.commandLine.appendSwitch('disable-background-networking');
app.commandLine.appendSwitch('disable-component-update');
app.commandLine.appendSwitch('disable-sync');
app.commandLine.appendSwitch('no-proxy-server');
app.setAppUserModelId('Local.PeopleCounter');
function trusted(event) {
  return win&&!win.isDestroyed()&&event.sender===win.webContents&&
    event.senderFrame&&event.senderFrame===win.webContents.mainFrame&&pages.includes(event.senderFrame.url);
}
function preview(packet){
  if(!posted||closing||!win||win.isDestroyed())return;
  const {slot,run}=packet;
  if(flight.has(slot)) {pending.set(slot,packet);return;}
  flight.set(slot,run);
  win.webContents.send('preview',packet);
}
ipcMain.on('drawn',(event,slot,run)=>{
  if(!trusted(event)||flight.get(slot)!==run)return;
  flight.delete(slot);
  if(pending.has(slot)){const next=pending.get(slot);pending.delete(slot);preview(next);}
});
ipcMain.on('gesture',(event,data)=>{
  if(trusted(event)&&gesture(data)&&engine?.stdin.writable&&!engine.stdin.writableNeedDrain)
    engine.stdin.write(JSON.stringify(data)+'\n');
});
ipcMain.handle('version',event=>trusted(event)?app.getVersion():null);
ipcMain.handle('staff-review',async(event,request)=>{
  const {slot,run,action,revision}=request||{};
  const live=()=>trusted(event)&&event.senderFrame.url===pages[1]&&ready&&!closing&&
    engine?.stdin.writable&&!engine.stdin.writableNeedDrain;
  if(action==='storage-check'){
    if(!live()||slot!==0||![run,revision].every(n=>Number.isSafeInteger(n)&&n>0))return false;
    const answer=await dialog.showMessageBox(win,{type:'question',buttons:['Cancel','Run check'],
      defaultId:0,cancelId:0,message:'Test Windows user protection?',
      detail:'Save, read and remove a temporary generated record. No camera or employee sample is used.'});
    if(answer.response!==1||!live())return false;
    engine.stdin.write(JSON.stringify([0,run,action,revision])+'\n');
    return true;
  }
  if(action==='backup-folder'){
    // The page never names a folder. Only this dialog does.
    if(!live()||slot!==0||!(Number.isSafeInteger(run)&&run>0))return false;
    const {filePaths,canceled}=await dialog.showOpenDialog(win,{title:'Choose where to save backups',
      buttonLabel:'Save backups here',properties:['openDirectory','createDirectory']});
    const folder=filePaths?.[0];
    if(canceled||typeof folder!=='string'||!folder.length||folder.length>1024||!live())return false;
    engine.stdin.write(JSON.stringify([0,run,action,folder])+'\n');
    return true;
  }
  if(action==='daily-enable'){
    const {digest,prompt}=request;
    if(!live()||slot!==0||![run,revision].every(n=>Number.isSafeInteger(n)&&n>0)||
       typeof digest!=='string'||!/^[a-f0-9]{64}$/.test(digest)||
       typeof prompt!=='string'||!prompt.length||prompt.length>330||/[^ -~\n]/.test(prompt))return false;
    const answer=await dialog.showMessageBox(win,{type:'question',buttons:['Cancel','Enable daily startup'],
      defaultId:0,cancelId:0,message:'Start cameras, map counting and staff exclusion each scheduled day?',
      detail:prompt+'\n\nThis takes control of the listed cameras now, stops them outside hours and resumes during open hours, even after restart. '+
        'Saved samples unlock automatically. All faces in view, including visitors, may be compared. Matches change totals and can be wrong. '+
        'Only enable for a supervised trial with permission from everyone in view.'});
    if(answer.response!==1||!live())return false;
    engine.stdin.write(JSON.stringify([0,run,action,revision,digest,prompt])+'\n');
    return true;
  }
  const saved=['show-enroll','show-compare','show-automatic','show-delete'].includes(action);
  const remove=action==='show-delete',extra=request?.value;
  if(!live()||![run,revision].every(n=>Number.isSafeInteger(n)&&n>0)||
     !(remove?slot===0:Number.isSafeInteger(slot)&&slot>0)||
     (!saved&&!['enroll','compare','automatic'].includes(action)))return false;
  const enroll=action==='enroll'||action==='show-enroll';
  const auto=action==='automatic'||action==='show-automatic',hours=request.hours??2;
  if(saved?(!Number.isSafeInteger(extra)||extra<0||(!remove&&(extra*1000<=Date.now()||extra>=2**38))):
      ![2,8,12].includes(hours))return false;
  const expiration=saved&&!remove?new Date(extra*1000).toLocaleString():'';
  const answer=await dialog.showMessageBox(win,{type:'question',
    buttons:['Cancel',remove?'Delete':enroll?'Add sample':auto?'Exclude automatically':'Start review'],
    defaultId:0,cancelId:0,
    message:remove?(extra?'Delete sample #'+extra+'?':'Delete all saved samples for this show?'):
      enroll?'Add a staff face sample from camera #'+slot+'?':auto?
      'Automatically exclude staff from map visitor counts?':'Start comparing faces on all mapped cameras?',
    detail:remove?'Matching will stop. Deleted samples require fresh enrollment. Counts will stay.':
      enroll?'Confirm one consenting employee is alone in view. '+(saved?
        'Save their biometric template on this PC using Windows user protection until '+expiration+'? Get permission for this retention period.':
        'The biometric sample stays in memory for up to '+hours+' hours from first enrollment.'):
      (saved?'Unlock this show’s samples until '+expiration+'. ':'')+
      'All mapped cameras will compare faces, including visitors. Only use with permission from everyone in the trial. '+
      (auto?'Repeated matches change totals without further prompts. Visitors can be excluded by mistake.':'Review suggestions manually.')});
  if(answer.response!==1||!live())return false;
  const packet=[slot,run,action,revision];
  if(saved)packet.push(extra);
  else if(enroll&&hours!==2)packet.push(hours);
  engine.stdin.write(JSON.stringify(packet)+'\n');
  return true;
});
ipcMain.handle('counter-request',async(event,path,body)=>{
  if(!trusted(event)||!ready||closing){
    noteOnce('Refused a command: '+(closing?'the app is closing':!ready?'the engine is not ready':
      'unexpected page '+String(event.senderFrame?.url).slice(0,200)));
    throw Error('Counter unavailable');
  }
  const mode=event.senderFrame.url===pages[1]?'booths':'single';
  const reply=await control.send(mode,path,body);
  // The engine is stopping. Close the window the same way as its own close button.
  if(path==='/quit'&&reply.status===200)shutdown();
  return reply;
});
ipcMain.handle('startup',async(event,value)=>{
  if(!trusted(event))return false;
  if(typeof value==='boolean'){
    const answer=await dialog.showMessageBox(win,{type:'question',buttons:['Cancel','Apply'],defaultId:0,cancelId:0,
      message:value?'Open People Counter when you sign in to Windows?':'Turn off opening People Counter at sign-in?',
      detail:'If daily startup is enabled, cameras and staff matching resume during event hours.'});
    if(answer.response===1&&trusted(event)&&!closing)app.setLoginItemSettings({openAtLogin:value,path:process.execPath});
  }
  return app.getLoginItemSettings({path:process.execPath}).openAtLogin;
});
ipcMain.handle('save',async(event,report)=>{
  if(!trusted(event)||!['csv','json','pdf','xlsx','txt'].includes(report?.format)||typeof report.content!=='string'||
    report.content.length>16000000)return false;
  const ext=report.format;
  const binary=ext==='pdf'||ext==='xlsx';
  const bytes=binary?Buffer.from(report.content,'base64'):report.content;
  if(binary&&bytes.subarray(0,ext==='pdf'?5:2).toString()!==(ext==='pdf'?'%PDF-':'PK'))return false;
  const {filePath,canceled}=await dialog.showSaveDialog(win,{title:ext==='txt'?'Save problem report':'Save counts',
    defaultPath:(ext==='txt'?'People Counter problem report.':'People Counter.')+ext,filters:[{name:ext.toUpperCase(),extensions:[ext]}]});
  if(canceled||path.extname(filePath).toLowerCase()!=='.'+ext)return false;
  await fs.writeFile(filePath,bytes,'utf8');
  return true;
});
// Opening the app again during a close starts it once this copy has ended.
let reopen=false;
function leave(code){
  if(reopen)app.relaunch({args:[]});
  app.exit(code);
}
function fail(reason){
  if(closing)return;
  closing=true;
  note('Stopped: '+reason+lastWords());
  if(engine?.stdin.writable)engine.stdin.end();
  // Shown on the window itself. A separate box can sit hidden behind it, and
  // until it is answered the window would refuse every command, Quit included.
  if(win&&!win.isDestroyed()&&win.isVisible())
    dialog.showMessageBoxSync(win,{type:'error',title:'People Counter',message:reason,detail:'Details are in '+logFile,buttons:['Close']});
  else dialog.showErrorBox('People Counter',reason+'\n\nDetails are in '+logFile);
  if(engine&&engine.exitCode===null)engine.kill();
  app.exit(1);
}
function shutdown(){
  if(closing)return;
  closing=true;
  note('Closing');
  // The engine still saves totals and tidies old versions for a few seconds. Nothing
  // on the page can be used meanwhile, so do not leave it on screen looking broken.
  if(win&&!win.isDestroyed())win.hide();
  if(engine?.stdin.writable)engine.stdin.end();
  if(!engine||engine.exitCode!==null)leave();
  else setTimeout(()=>{note('The engine had not stopped after 15 seconds and was ended.'+lastWords());engine.kill();leave();},15000).unref();
}
function openWindow(){
  let assets;
  try{assets=loadBundle(root,app.getVersion());}
  catch{return fail('The installed interface or engine does not match this build. Reinstall the complete Windows package.');}
  Menu.setApplicationMenu(null);
  const title='People Counter '+app.getVersion()+' · Camera monitor';
  win=new BrowserWindow({title,width:1420,height:940,minWidth:820,minHeight:640,
    backgroundColor:'#f5f7fb',icon:path.join(root,'counter.ico'),show:false,
    webPreferences:{preload:path.join(__dirname,'preload.cjs'),contextIsolation:true,sandbox:true,
      nodeIntegration:false,webSecurity:true,devTools:false,partition:'counter-memory',spellcheck:false}});
  const wc=win.webContents,session=wc.session;
  wc.on('page-title-updated',event=>event.preventDefault());
  session.setPermissionCheckHandler(()=>false);
  session.setPermissionRequestHandler((_w,_p,done)=>done(false));
  session.protocol.handle(scheme,assets);
  session.webRequest.onBeforeRequest((r,done)=>done({cancel:!allowed(r.url)}));
  session.on('will-download',event=>event.preventDefault());
  wc.setWindowOpenHandler(()=>({action:'deny'}));
  wc.on('will-navigate',(event,target)=>{
    const url=typeof target==='string'?target:target?.url||event.url;
    if(!pages.includes(url))event.preventDefault();
  });
  wc.on('will-redirect',event=>event.preventDefault());
  wc.on('will-attach-webview',event=>event.preventDefault());
  wc.on('did-start-navigation',(_e,_u,_i,main)=>{if(main){posted=false;flight.clear();pending.clear();}});
  wc.on('did-finish-load',async()=>{
    try{
      if(!pages.includes(wc.getURL()))throw Error('Unexpected page');
      const ok=await wc.executeJavaScript("typeof window.counterDesktop?.onPreview==='function' && typeof window.counterDesktop.request==='function' && !!document.getElementById('screens') && !!document.getElementById('cameraCheck')");
      if(!ok)throw Error('Missing preload');
      posted=true;win.setTitle(title);win.show();
    }catch{fail('The embedded preview could not start. Reinstall the complete Windows package.');}
  });
  let reloaded=false;
  wc.on('render-process-gone',(_event,details)=>{
    note('Display process ended: '+details?.reason+' (code '+details?.exitCode+')');
    if(closing||updating)return;
    if(reloaded||!posted)return fail('The display closed unexpectedly. Reopen the app.');
    reloaded=true;posted=false;flight.clear();pending.clear();
    win.loadURL(pages[1]).catch(()=>fail('The display could not restart. Reopen the app.'));
  });
  win.on('close',event=>{event.preventDefault();if(!updating)shutdown();});
  const env={...process.env};
  delete env.PYTHONPATH; delete env.PYTHONHOME;
  engine=spawn(path.join(root,'engine','python.exe'),
    ['-I','-S','-B','-X','utf8',path.join(root,'app','entry.py'),'--electron-window'],
    {cwd:root,env,windowsHide:true,stdio:['pipe','pipe','pipe']});
  note('Opened. Engine process '+engine.pid);
  engine.stderr.setEncoding('utf8');
  engine.stderr.on('data',text=>{printed=(printed+text).slice(-4000);});
  engine.on('error',()=>fail('Cannot start the local counter. Check the installation.'));
  engine.stdin.on('error',()=>{});
  engine.on('exit',async code=>{
    if(updating&&ready&&code===0)return;
    if(closing||ready&&code===0){closing=true;note('Closed. Engine code '+code);leave();return;}
    if(code===49){
      closing=true;
      const result=await dialog.showMessageBox({type:'warning',title:'People Counter',
        message:'Another counter still has the history database open.',
        detail:'Stop any feeds in the older app, choose Quit app there and close its window. If only its browser tab was closed, reopen the old dashboard at 127.0.0.1:8766 and choose Quit app. Then retry.',
        buttons:['Retry','Cancel'],cancelId:1,defaultId:0});
      if(result.response===0)app.relaunch({args:[]});
      app.exit();return;
    }
    // Let the engine's final message arrive before the app moves on.
    if(!engine.stderr.readableEnded)await new Promise(done=>{engine.stderr.once('end',done);setTimeout(done,300);});
    if(closing)return leave();
    if(recoverable({posted,closing,updating,code,retried:process.argv.includes('--counter-retried')})){
      closing=true;
      note('The engine stopped (code '+code+'). Restarting once.'+lastWords());
      app.relaunch({args:['--counter-retried']});
      app.exit(1);return;
    }
    fail('The local counter stopped (code '+code+'). Check the installation and restart.');
  });
  control=channel(engine,async()=>{
    try{
      // Before displaying anything, require this exact child to be providing
      // booth controls, camera discovery and private in-window video.
      const {status,data}=await control.send('booths','/state');
      if(status!==200||!data.embedded||!data.native||!data.devicePicker||!data.boothSwitch)
        throw Error('Incompatible engine');
      ready=true;
      await win.loadURL(pages[1]);
    }catch{fail('The desktop interface could not connect to its packaged counter. Reinstall this version.');}
  },preview);
  engine.stdout.on('data',chunk=>{try{control.decode(chunk);}catch(error){fail('The private desktop channel stopped ('+String(error?.message).slice(0,60)+'). Reopen the app.');}});
  engine.stdout.on('end',()=>control.close());
  setTimeout(()=>{if(!ready)fail('The local counter did not start in time.');},25000).unref();
}

// Native-only updater. The renderer never gets a token, a download URL,
// a staging path or authority to choose a command to execute.
let checkProcess=null;
app.on('quit',()=>checkProcess?.kill());
function releases(action,value){
  return new Promise((resolve,reject)=>{
    const args=['-I','-S','-B','-X','utf8',path.join(root,'app','github_updates.py'),action,app.getVersion()];
    if(value)args.push(value);
    const helper=checkProcess=spawn(path.join(root,'engine','python.exe'),args,
      {cwd:root,windowsHide:true,stdio:['ignore','pipe','ignore']});
    const timeout=setTimeout(()=>helper.kill(),17*60*1000);
    let buf='',result;
    const failed=()=>reject(Error('The GitHub update check could not finish. Try again.'));
    helper.stdout.setEncoding('utf8');
    helper.stdout.on('data',bytes=>{
      buf+=bytes;
      if(buf.length>8192){helper.kill();return;}
      let i;
      while((i=buf.indexOf('\n'))>=0){
        const line=buf.slice(0,i);buf=buf.slice(i+1);
        let msg;
        try{msg=JSON.parse(line);}catch{helper.kill();return;}
        if(Number.isInteger(msg.percent)){
          if(posted&&!closing&&!win.isDestroyed())win.webContents.send('update-progress',msg.percent);
        }else result=msg;
      }
    });
    helper.on('error',failed);
    helper.on('close',code=>{
      clearTimeout(timeout);
      checkProcess=null;
      if(code===0&&result)resolve(result);
      else failed();
    });
  });
}
ipcMain.handle('github',async(event,action,value='')=>{
  if(!trusted(event)||!ready||closing||updating||checkProcess)return {error:'Updater busy. Try again.'};
  if(typeof value!=='string'||value.length>140)return {error:'Invalid update selection.'};
  if(action==='install'){
    if(!/^\d{1,5}\.\d{1,5}\.\d{1,5}$/.test(value))return {error:'Check the release again.'};
    return install(event,null,value);
  }
  if(!['status','check','connect','disconnect'].includes(action)||
     (action==='connect'?!/^[a-z\d-]+\/[a-z\d_.-]+$/i.test(value):value!==''))return {error:'Use owner/name for the repository.'};
  try{return await releases(action,value);}
  catch{return {error:'GitHub check unavailable. Try again.'};}
});

ipcMain.handle('update',(event,expected)=>install(event,expected));
async function install(event,expected,available){
  if(!trusted(event)||updating||closing||checkProcess)return {error:'Update unavailable.'};
  updating=true;
  let dir,stopped=false;
  try{
    let source,name,origin='Local file';
    if(available){
      const result=await releases('prepare',available);
      if(result.error)return result;
      source=result.file;expected=result.sha256;
      origin='GitHub release from '+result.repo;
      name='PeopleCounter-'+result.version+'-win-x64.exe';
    }else{
      if(typeof expected!=='string'||!/^[0-9a-f]{64}$/i.test(expected))throw Error('Enter the trusted SHA-256 first.');
      const selection=await dialog.showOpenDialog(win,{title:'Choose a newer People Counter installer',
        properties:['openFile'],filters:[{name:'People Counter Windows setup',extensions:['exe']}]});
      if(selection.canceled)return {message:'Update cancelled.'};
      source=selection.filePaths[0];name=path.basename(source);
    }
    if(!/^[A-Za-z]:[\\/]/.test(source))throw Error('Choose an installer from a local drive.');
    const version=newer(name,app.getVersion());
    dir=await fs.mkdtemp(path.join(app.getPath('temp'),'PeopleCounter-'));
    const staged=path.join(dir,'setup.exe');
    await fs.copyFile(source,staged);
    await verify(staged,expected);
    const confirm=await dialog.showMessageBox(win,{type:'warning',title:'Install local update',
      message:'Install People Counter '+version+' and restart?',
      detail:origin+'\nUnsigned test build. Only install from a trusted publisher. SHA-256\n\n'+expected+
        '\n\nThe current window will close. History stays here. We keep one previous managed version and remove older unchanged copies.',
      buttons:['Cancel','Install and restart'],defaultId:0,cancelId:0});
    if(confirm.response!==1)return {message:'Update cancelled.'};
    if(!trusted(event))throw Error('Return to the app before updating.');
    if(engine.exitCode!==null)throw Error('Reopen the counter before updating.');
    const res=await control.send('single','/prepare-update',{confirm:'update'},true);
    if(res.status!==200)throw Error('Stop all feeds and disable schedules before updating.');
    stopped=true;
    const code=engine.exitCode??await new Promise(resolve=>engine.once('exit',resolve));
    if(code!==0)throw Error('The counter did not stop cleanly.');
    await verify(staged,expected);
    const result=await new Promise((resolve,reject)=>{
      const installer=spawn(staged,['/S'],{cwd:dir,windowsHide:true,stdio:'ignore'});
      installer.once('error',reject);installer.once('exit',resolve);
    });
    if(result!==0)throw Error('Setup failed. The current version remains available.');
    const exe=path.join(path.dirname(root),'PeopleCounter-'+version,'People Counter.exe');
    await fs.access(exe);
    app.relaunch({execPath:exe,args:[]});
    closing=true;
    return {message:'Restarting…'};
  }catch(e){
    if(stopped){
      dialog.showErrorBox('Update stopped',e.message);
      app.relaunch({args:[]});closing=true;
    }
    return {error:e.message};
  }finally{
    if(dir)await fs.rm(dir,{recursive:true,force:true}).catch(()=>{});
    updating=false;
    if(!closing && engine.exitCode!==null)closing=true;
    if(closing)app.exit();
  }
}
// A running 0.6.0/0.6.1 shell must not claim this launch and refocus an old UI.
// Keep the new shell's single-instance lock separate, but keep counter data.
const shellData=path.join(app.getPath('appData'),'People Counter Desktop');
require('node:fs').mkdirSync(shellData,{recursive:true});
app.setPath('userData',shellData);
if(!app.requestSingleInstanceLock())app.quit();
else {
  app.on('child-process-gone',(_event,details)=>note('Helper process ended: '+details?.type+' '+details?.reason+' (code '+details?.exitCode+')'));
  process.on('uncaughtExceptionMonitor',error=>note('Window error: '+(error?.stack||error)));
  app.on('second-instance',()=>{if(closing){reopen=true;return;}if(win){if(win.isMinimized())win.restore();win.focus();}});
  app.on('before-quit',e=>{if(!closing){e.preventDefault();if(!updating)shutdown();}});
  app.whenReady().then(openWindow).catch(e=>fail(e.message));
}
