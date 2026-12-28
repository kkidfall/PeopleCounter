'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {createHash}=require('node:crypto');
const {decoder,gesture,newer,verify}=require('../desktop/electron/protocol.cjs');

function packet(slot,run,jpeg,labels=[]){
  const meta=Buffer.from(JSON.stringify(labels));
  const header=Buffer.alloc(20);
  header.writeUInt32BE(slot);
  header.writeBigUInt64BE(BigInt(run),4);
  header.writeUInt32BE(jpeg.length,12);
  header.writeUInt32BE(meta.length,16);
  return Buffer.concat([header,meta,Buffer.from(jpeg)]);
}
test('a split handshake and fragmented and consecutive frames preserve slot, session and label',()=>{
  let started=0;
  const frames=[], send=decoder(()=>started++,frame=>frames.push(frame));
  const labels=[{name:'Côté C',entered:2,left:1}];
  const data=Buffer.concat([Buffer.from('PC_DESKTOP_2\n'),packet(2,3,[1,2],labels),packet(1,8,[3]),packet(2,3,[])]);
  for(let i=0;i<55;i++)send(data.subarray(i,i+1));
  send(data.subarray(55));
  assert.equal(started,1);
  assert.deepEqual(frames.map(f=>[f.slot,f.run,Array.from(f.jpeg)]),[[2,3,[1,2]],[1,8,[3]],[2,3,[]]]);
  assert.deepEqual(frames[0].labels,labels);
});
test('invalid handshakes, out-of-range sessions and oversized frames fail closed',()=>{
  const decode=()=>decoder(()=>{},()=>assert.fail('unexpected image'));
  assert.throws(()=>decode()(Buffer.from('PC_READY\nold dashboard')),/Unexpected/);
  const huge=packet(0,1,[]);
  huge.writeUInt32BE(3000000,12);
  for(const frame of [huge,packet(1,0,[]),packet(33,1,[]),packet(1,5,[],Array(13).fill({}))]){
    const send=decode();
    send(Buffer.from('PC_DESKTOP_2\n'));
    assert.throws(()=>send(frame),/Invalid/);
  }
});
test('only normalized coordinates and supported keys cross the input pipe',()=>{
  assert.ok(gesture([0,8,'mouse',0,0,1,1]));
  assert.ok(gesture([3,7,'key',112]));
  for(const bad of [[2,8,'mouse',0,0,1,1.2],[1,0,'key',13],[0,1,'exec','cmd'],[1,5,'key',0],null,{}])
    assert.equal(gesture(bad),false);
});
test('only a strictly newer Windows x64 release filename is permitted',()=>{
  const parse=v=>newer('PeopleCounter-'+v+'-win-x64.exe','0.6.0');
  assert.equal(parse('0.10.2'),'0.10.2');
  assert.equal(parse('1.0.0'),'1.0.0');
  for(const bad of ['0.5.12','0.6.0','test','0.06.1','1/0.1','1.2.3.bat','..'])assert.throws(()=>parse(bad));
  assert.throws(()=>newer('PeopleCounter-1.0.0-win-x64.exe.bat','0.6.0'));
});
test('local update verifies digest and MZ marker without running any installer',async t=>{
  const dir=fs.mkdtempSync(path.join(__dirname,'tmp-update-'));
  t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));
  const file=path.join(dir,'dummy.bin');
  const data=Buffer.from('MZ test data only');
  const hash=bytes=>createHash('sha256').update(bytes).digest('hex');
  fs.writeFileSync(file,data);
  await verify(file,hash(data).toUpperCase());
  await assert.rejects(verify(file,'12345'));
  fs.appendFileSync(file,'tampered');
  await assert.rejects(verify(file,hash(data)));
  fs.writeFileSync(file,'other');
  await assert.rejects(verify(file,hash('other')));
});

const {EventEmitter}=require('node:events');
const vm=require('node:vm');
const tick=()=>new Promise(resolve=>setImmediate(resolve));

async function startShell(hasBridge,argv=[]) {
  // Use the actual project main process script with OS, Electron and child
  // process calls replaced. No executable, webcam, web request or installer.
  const app=new EventEmitter(), ipcMain=new EventEmitter(),child=new EventEmitter();
  const result={windows:[],children:[],errors:[],previews:[],log:[]};
  const noop=()=>{};
  Object.assign(app,{getVersion:()=> '0.6.2',getPath:()=>'/app',setPath:noop,commandLine:{appendSwitch:noop},
    getLoginItemSettings:()=>({openAtLogin:!!result.login?.openAtLogin}),
    setLoginItemSettings:settings=>{result.login=settings;},
    setAppUserModelId:noop,requestSingleInstanceLock:()=>true,whenReady:()=>Promise.resolve(),
    relaunch:opts=>{result.relaunch=opts.args;},exit:code=>{result.exit=code;}});
  result.child=child;result.app=app;
  ipcMain.handle=(name,callback)=>{if(name==='startup')result.startup=callback;if(name==='staff-review')result.staff=callback;if(name==='counter-request')result.requestApi=callback;if(name==='github')result.github=callback;};
  Object.assign(child,{stdin:Object.assign(new EventEmitter(),{writable:true,end:noop}),stdout:new EventEmitter(),
    stderr:Object.assign(new EventEmitter(),{setEncoding:noop,readableEnded:true})});
  child.stdin.write=(line,cb)=>{
    if(Array.isArray(JSON.parse(line))){result.handled=JSON.parse(line);return;}
    const {seq,path}=JSON.parse(line);
    const data=path==='/state'?{embedded:true,native:true,devicePicker:true,boothSwitch:true}:{};
    const payload=Buffer.from(JSON.stringify({status:200,data}));
    const header=Buffer.alloc(20);
    header.writeUInt32BE(0xffffffff);header.writeBigUInt64BE(BigInt(seq),4);header.writeUInt32BE(payload.length,12);
    queueMicrotask(()=>child.stdout.emit('data',Buffer.concat([header,payload])));
    cb();
  };
  class Window extends EventEmitter {
    constructor(opts){
      super();this.opts=opts;
      const session=Object.assign(new EventEmitter(),{
        protocol:{handle:(scheme,serve)=>{result.scheme=scheme;}},setPermissionCheckHandler:noop,setPermissionRequestHandler:noop,
        webRequest:{onBeforeRequest:f=>{result.request=f;}}});
      this.webContents=Object.assign(new EventEmitter(),{session,
        getURL:()=>this.url,executeJavaScript:async()=>hasBridge,
        setWindowOpenHandler:f=>{result.popup=f;},send:(kind,data)=>result.previews.push({kind,data})});
      result.windows.push(this);
    }
    isDestroyed(){return false;}
    isVisible(){return !!this.visible;}
    setTitle(title){this.title=title;}
    show(){this.visible=true;}
    hide(){this.visible=false;}
    isMinimized(){return false;}
    focus(){this.focused=true;}
    async loadURL(url){this.url=url;this.webContents.emit('did-finish-load');}
  }
  const bindings={
    'node:fs':{mkdirSync:noop,appendFileSync:(file,text)=>{
      assert.equal(path.basename(file),'window.log');
      if(result.diskFull)throw Error('ENOSPC');
      result.log.push(text);}},
    './bundle.cjs':{...require('../desktop/electron/bundle.cjs'),loadBundle:()=>noop},
    electron:{app,ipcMain,protocol:{registerSchemesAsPrivileged:noop},BrowserWindow:Window,dialog:{showMessageBox:async()=>({response:result.confirmed?1:0}),
      showOpenDialog:async()=>({canceled:!result.folder,filePaths:result.folder?[result.folder]:[]}),showErrorBox:(_title,error)=>result.errors.push(error),
      showMessageBoxSync:(owner,box)=>{result.errors.push(box.message);result.boxOwner=owner;return 0;}},Menu:{setApplicationMenu:noop}},
    'node:child_process':{spawn:(program,args,options)=>{result.children.push({program,args,options});
      if(!args.includes('--electron-window')){
        const helper=new EventEmitter();
        helper.stdout=Object.assign(new EventEmitter(),{setEncoding:noop});
        helper.kill=noop;
        queueMicrotask(()=>{
          helper.stdout.emit('data','{"percent":5}\n{"repo":"test/');
          helper.stdout.emit('data','counter","version":"0.6.3"}\n');
          helper.emit('close',0);
        });
        return helper;
      }
      return child;}},
    './protocol.cjs':require('../desktop/electron/protocol.cjs')
  };
  const main=path.resolve(__dirname,'../desktop/electron/main.cjs');
  vm.runInNewContext(fs.readFileSync(main,'utf8'),{
    __dirname:path.dirname(main),require:name=>bindings[name]||require(name),
    clearTimeout:noop,setTimeout:(run,ms)=>{(result.timers??={})[ms]=run;return {unref:noop};},
    Date:class extends Date{static now(){return result.now??Date.now();}},process:{execPath:'/app/People Counter.exe',env:{},argv,on:noop}});
  await tick();
  assert.equal(result.windows.length,1);
  assert.equal(result.children.length,1);
  assert.equal(result.windows[0].url,undefined);
  result.send=bytes=>child.stdout.emit('data',bytes);
  result.send(Buffer.from('PC_DESKTOP_2\n'));
  await tick();
  return result;
}
test('desktop uses one window, waits for private engine, and sends all three previews to it',async()=>{
  const shell=await startShell(true);
  const [win]=shell.windows,[engine]=shell.children;
  assert.equal(engine.args.at(-1),'--electron-window');
  assert.equal(engine.options.windowsHide,true);
  assert.deepEqual(Array.from(engine.options.stdio),['pipe','pipe','pipe']);
  assert.equal(win.url,'people-counter://desktop/?mode=booths');
  assert.equal(shell.scheme,'people-counter');
  shell.request({url:'http://127.0.0.1:8766/?mode=booths'},r=>assert.ok(r.cancel));
  assert.match(win.title,/0\.6\.2/);
  assert.ok(win.visible);
  assert.equal(shell.popup().action,'deny');
  assert.ok(win.opts.webPreferences.sandbox);
  assert.equal(win.opts.webPreferences.nodeIntegration,false);
  shell.request({url:'https://example.invalid/'},r=>assert.ok(r.cancel));
  for(let i=1;i<=3;i++)shell.send(packet(i,12+i,[i]));
  assert.deepEqual(shell.previews.map(p=>p.data.slot),[1,2,3]);
  assert.equal(shell.windows.length,1);
  assert.equal(shell.errors.length,0);
});
test('broken desktop bridge stops before showing an unusable browser page',async()=>{
  const shell=await startShell(false);
  assert.ok(!shell.windows[0].visible);
  assert.match(shell.errors[0],/embedded preview/);
  assert.equal(shell.exit,1);
});

test('private transport rejects old hub, foreign origins, arbitrary methods and renderer update shutdown',async()=>{
  const {channel}=require('../desktop/electron/protocol.cjs');
  const {allowed}=require('../desktop/electron/bundle.cjs');
  const backend=channel({stdin:{writable:true,write:()=>assert.fail('unexpected write')}},()=>{},()=>{});
  for(const url of ['http://127.0.0.1:8766/','http://localhost:8766/?mode=booths',
    'people-counter://desktop/../entry.py','people-counter://desktop/app/entry.py','file:///tmp/index.html']){
    assert.equal(allowed(url),false);
    await assert.rejects(backend.send('booths',url));
  }
  await assert.rejects(backend.send('single','/prepare-update',{confirm:'update'}));
  await assert.rejects(backend.send('single','/state',{}));
  await assert.rejects(backend.send('booths','/start'));
  await assert.rejects(backend.send('other','/state'));
  for(const asset of ['','?mode=booths','panel.css','panel.js'])assert.ok(allowed('people-counter://desktop/'+asset));
});

test('private reply can span reads between JPEGs, including a large report',()=>{
  const seq=[];
  const decode=decoder(()=>seq.push('ready'),frame=>seq.push(frame.slot),
    (id,value)=>seq.push([id,value.status,value.data.content.length]));
  const header=Buffer.alloc(20);
  const data=Buffer.from(JSON.stringify({status:200,data:{content:'a'.repeat(1000000)}}));
  header.writeUInt32BE(0xffffffff);header.writeBigUInt64BE(9n,4);header.writeUInt32BE(data.length,12);
  const batch=Buffer.concat([Buffer.from('PC_DESKTOP_2\n'),packet(1,1,[0]),header,data,packet(2,2,[1])]);
  for(let i=0;i<batch.length;i+=257)decode(batch.subarray(i,i+257));
  assert.deepEqual(seq,['ready',1,[9,200,1000000],2]);
});

test('installed UI is read locally and checked before any navigation',async t=>{
  const {loadBundle,home}=require('../desktop/electron/bundle.cjs');
  const dir=fs.mkdtempSync(path.join(__dirname,'tmp-shell-'));
  t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));
  fs.mkdirSync(path.join(dir,'resources','app'),{recursive:true});
  fs.mkdirSync(path.join(dir,'app','web'),{recursive:true});
  const payload={};
  const config=path.join(dir,'resources','app','package.json');
  for(const name of ['github_updates.py','app.py','entry.py','dashboard.py','monitor.py','workers.py','devices.py','windows_devices.py','fleet.py',
    'alignment.py','auto_align.py','walk_align.py','booth.py','projection.py','visits.py','spatial.py','housekeeping.py','venue.py','health.py','staff_review.py','show_staff.py','daily.py','event_report.py','event_archive.py','station_lab.py','web/studio.js','web/index.html','web/panel.css','web/panel.js']){
    const file=['entry.py','github_updates.py','housekeeping.py'].includes(name)?'desktop/'+name:name;
    const bytes=fs.readFileSync(path.join(__dirname,'..',file));
    fs.writeFileSync(path.join(dir,'app',name),bytes);
    payload[name]=createHash('sha256').update(bytes).digest('hex');
  }
  fs.writeFileSync(config,JSON.stringify({payload,version:'0.6.2',desktopProtocol:2}));
  const serve=loadBundle(dir,'0.6.2');
  const html=serve({url:home+'?mode=booths',method:'GET'});
  assert.match(html.headers.get('content-security-policy'),/connect-src 'none'/);
  assert.match(await html.text(),/id="screens"/);
  assert.equal(serve({url:home+'panel.css',method:'GET'}).status,200);
  assert.equal(serve({url:home+'panel.js',method:'POST'}).status,404);
  assert.equal(serve({url:'http://127.0.0.1:8766/',method:'GET'}).status,404);
  assert.throws(()=>loadBundle(dir,'0.6.1'),/Mismatched/);
  fs.writeFileSync(path.join(dir,'app','web','index.html'),'Choose a camera card and start each feed');
  assert.throws(()=>loadBundle(dir,'0.6.2'),/Mixed/);
  assert.doesNotMatch(await serve({url:home,method:'GET'}).text(),/Choose a camera card/);
});

test('only the main window can request GitHub checks and native helper commands are fixed',async()=>{
  const shell=await startShell(true);
  const wc=shell.windows[0].webContents;
  wc.mainFrame={url:shell.windows[0].url};
  const event={sender:wc,senderFrame:wc.mainFrame};
  assert.ok((await shell.github({...event,senderFrame:{}},'check')).error);
  for(const args of [['prepare'],['check','extra'],['connect','https://example.com'],['install','x.exe'],['other']])
    assert.ok((await shell.github(event,...args)).error);
  assert.equal(shell.children.length,1);
  const result=await shell.github(event,'connect','test/counter');
  assert.equal(result.repo,'test/counter');
  assert.equal(shell.children.length,2);
  const child=shell.children[1];
  assert.equal(child.options.windowsHide,true);
  assert.equal(child.args.at(-4),'/app/app/github_updates.py');
  assert.deepEqual(Array.from(child.args.slice(-3)),['connect','0.6.2','test/counter']);
  assert.equal(shell.previews.at(-1).kind,'update-progress');
  assert.equal(shell.previews.at(-1).data,5);
});

test('face controls need the local main frame and explicit native confirmation',async()=>{
  const shell=await startShell(true),wc=shell.windows[0].webContents;
  wc.mainFrame={url:shell.windows[0].url};
  const event={sender:wc,senderFrame:wc.mainFrame};
  const req={slot:1,run:2,action:'enroll',revision:3};
  assert.equal(await shell.staff(event,req),false);
  shell.confirmed=true;
  assert.equal(await shell.staff({...event,senderFrame:{}},req),false);
  assert.equal(await shell.staff(event,{...req,revision:false}),false);
  assert.equal(await shell.staff(event,{...req,action:'export'}),false);
  assert.equal(shell.handled,undefined);
  assert.equal(await shell.staff(event,req),true);
  assert.deepEqual(shell.handled,[1,2,'enroll',3]);
  assert.equal(await shell.staff(event,{...req,action:'compare'}),true);
  assert.deepEqual(shell.handled,[1,2,'compare',3]);
  for(const hours of [8,12]){
    assert.equal(await shell.staff(event,{...req,hours}),true);
    assert.deepEqual(shell.handled,[1,2,'enroll',3,hours]);
  }
  assert.equal(await shell.staff(event,{...req,hours:24}),false);
  const auto={...req,action:'automatic',hours:12};
  assert.equal(await shell.staff(event,auto),true);
  assert.deepEqual(shell.handled,[1,2,'automatic',3]);
  shell.confirmed=false;
  assert.equal(await shell.staff(event,auto),false);
  assert.equal(gesture([1,2,'automatic',3]),false);
  assert.equal(gesture([1,2,'enroll',3]),false);
});

test('whole show enrollment, activation and withdrawal all require private confirmation',async()=>{
  const shell=await startShell(true),wc=shell.windows[0].webContents;
  wc.mainFrame={url:shell.windows[0].url};
  const event={sender:wc,senderFrame:wc.mainFrame};
  const until=Math.floor(Date.now()/1000)+86400;
  const req={slot:1,run:2,action:'show-enroll',revision:3,value:until};
  assert.equal(await shell.staff(event,req),false);
  shell.confirmed=true;
  for(const action of ['show-enroll','show-automatic','show-compare']){
    assert.equal(await shell.staff(event,{...req,action,value:5}),false);
    assert.equal(await shell.staff(event,{...req,action}),true);
    assert.deepEqual(shell.handled,[1,2,action,3,until]);
    assert.equal(gesture(shell.handled),false);
  }
  const del={...req,slot:0,action:'show-delete'};
  for(const value of [-1,true,1.5,'0'])assert.equal(await shell.staff(event,{...del,value}),false);
  for(const value of [0,5]){
    assert.equal(await shell.staff(event,{...del,value}),true);
    assert.deepEqual(shell.handled,[0,2,'show-delete',3,value]);
    assert.equal(gesture(shell.handled),false);
  }
  shell.confirmed=false;
  assert.equal(await shell.staff(event,del),false);
});

test('only a confirmed main booth window can authorize a specific daily schedule',async()=>{
  const shell=await startShell(true),wc=shell.windows[0].webContents;
  wc.mainFrame={url:shell.windows[0].url};
  const event={sender:wc,senderFrame:wc.mainFrame};
  const request={slot:0,run:2,revision:3,action:'daily-enable',digest:'f'.repeat(64),prompt:'Event #2\nMon 09:00-17:00'};
  assert.equal(await shell.staff(event,request),false);
  shell.confirmed=true;
  for(const patch of [{slot:1},{revision:0},{digest:'wrong'},{prompt:'\u0000'},{prompt:'x'.repeat(331)}])
    assert.equal(await shell.staff(event,{...request,...patch}),false);
  assert.equal(await shell.staff({...event,senderFrame:{}},request),false);
  assert.equal(await shell.staff(event,request),true);
  assert.deepEqual(shell.handled,[0,2,'daily-enable',3,request.digest,request.prompt]);
  assert.equal(gesture(shell.handled),false);
});

test('protected storage check requires a private confirmation and cannot pick records',async()=>{
  const shell=await startShell(true),wc=shell.windows[0].webContents;
  wc.mainFrame={url:shell.windows[0].url};
  const event={sender:wc,senderFrame:wc.mainFrame};
  const request={slot:0,run:2,revision:3,action:'storage-check'};
  assert.equal(await shell.staff(event,request),false);
  shell.confirmed=true;
  assert.equal(await shell.staff(event,{...request,slot:1}),false);
  assert.equal(await shell.staff({...event,senderFrame:{}},request),false);
  assert.equal(await shell.staff(event,{...request,value:9}),true);
  assert.deepEqual(shell.handled,[0,2,'storage-check',3]);
  assert.equal(gesture(shell.handled),false);
});

test('a backup folder comes only from the system dialog',async()=>{
  const shell=await startShell(true),wc=shell.windows[0].webContents;
  wc.mainFrame={url:shell.windows[0].url};
  const event={sender:wc,senderFrame:wc.mainFrame};
  const request={slot:0,run:2,action:'backup-folder',folder:'/chosen/by/page'};
  assert.equal(await shell.staff(event,request),false);
  shell.folder='E:\\Bäckups';
  assert.equal(await shell.staff(event,{...request,slot:1}),false);
  assert.equal(await shell.staff(event,{...request,run:0}),false);
  assert.equal(await shell.staff({...event,senderFrame:{}},request),false);
  assert.equal(shell.handled,undefined);
  assert.equal(await shell.staff(event,request),true);
  assert.deepEqual(shell.handled,[0,2,'backup-folder','E:\\Bäckups']);
  assert.equal(gesture(shell.handled),false);
});

test('opening at Windows login requires a trusted window and approval, independent of camera access',async()=>{
  const shell=await startShell(true),wc=shell.windows[0].webContents;
  wc.mainFrame={url:shell.windows[0].url};
  const event={sender:wc,senderFrame:wc.mainFrame};
  assert.equal(await shell.startup(event,true),false);
  shell.confirmed=true;
  assert.equal(await shell.startup({...event,senderFrame:{}},true),false);
  assert.equal(await shell.startup(event),false);
  assert.equal(await shell.startup(event,true),true);
  assert.equal(shell.login.path,'/app/People Counter.exe');
  assert.equal(shell.handled,undefined);
  assert.equal(await shell.startup(event,false),false);
});
test('retry only a crashed ready counter once per launch',async()=>{
  for(const [code,args,expected] of [[1,[],true],[null,[],true],[1,['--counter-retried'],false],[0,[],false],[49,[],false]]){
    const s=await startShell(true,args);
    if(code===49)s.confirmed=true; // dialog button 1 is Cancel
    s.child.emit('exit',code);
    await tick();
    assert.equal(Boolean(s.relaunch),expected);
    if(expected)assert.deepEqual(Array.from(s.relaunch),['--counter-retried']);
  }
  const {recoverable}=require('../desktop/electron/protocol.cjs');
  for(const state of [{closing:true},{updating:true},{posted:false}]){
    assert.equal(recoverable({posted:true,code:1,...state}),false);
  }
});
test('a failure with the window open is shown on the window and refuses further commands',async()=>{
  const shell=await startShell(true);
  const [win]=shell.windows,wc=win.webContents;
  wc.mainFrame={url:win.url};
  const event={sender:wc,senderFrame:wc.mainFrame};
  assert.equal((await shell.requestApi(event,'/state',null)).status,200);
  shell.send(packet(1,5,[0],Array(13).fill({})));
  assert.match(shell.errors[0],/private desktop channel stopped \(Invalid labels\)/);
  assert.equal(shell.boxOwner,win);
  assert.equal(shell.exit,1);
  await assert.rejects(shell.requestApi(event,'/state',null),/Counter unavailable/);
});
test('closing hides the window at once and gives the counter time to save',async()=>{
  const shell=await startShell(true);
  const [win]=shell.windows;
  Object.assign(shell.child,{exitCode:null,kill:()=>{shell.killed=true;}});
  const close=()=>win.emit('close',{preventDefault(){}});
  close();
  assert.equal(win.visible,false);
  close();
  assert.ok(!shell.killed);
  assert.equal('exit' in shell,false);
  shell.child.exitCode=0;
  shell.child.emit('exit',0);
  await tick();
  assert.ok('exit' in shell);
  assert.equal(shell.errors.length,0);
  assert.equal(shell.relaunch,undefined);
  assert.match(shell.log.join(''),/Opened[^]*Closing[^]*Closed\. Engine code 0/);
});
test('a counter that does not stop is ended after 15 seconds',async()=>{
  const shell=await startShell(true);
  Object.assign(shell.child,{exitCode:null,kill:()=>{shell.killed=true;}});
  shell.windows[0].emit('close',{preventDefault(){}});
  shell.timers[15000]();
  assert.ok(shell.killed);
  assert.ok('exit' in shell);
  assert.match(shell.log.join(''),/not stopped after 15 seconds/);
});
test('Quit on the page closes the window the same way',async()=>{
  const shell=await startShell(true),[win]=shell.windows,wc=win.webContents;
  shell.child.exitCode=null;
  wc.mainFrame={url:win.url};
  const event={sender:wc,senderFrame:wc.mainFrame};
  assert.equal((await shell.requestApi(event,'/quit',{confirm:'quit'})).status,200);
  assert.equal(win.visible,false);
  assert.equal(typeof shell.timers[15000],'function');
});
test('opening the app during a close starts it again afterwards',async()=>{
  const shell=await startShell(true);
  shell.child.exitCode=null;
  shell.app.emit('second-instance');
  assert.ok(shell.windows[0].focused);
  shell.windows[0].emit('close',{preventDefault(){}});
  shell.app.emit('second-instance');
  assert.equal(shell.relaunch,undefined);
  shell.child.exitCode=0;
  shell.child.emit('exit',0);
  await tick();
  assert.deepEqual(Array.from(shell.relaunch),[]);
});
test('the window log keeps the last engine output and why commands were refused',async()=>{
  const shell=await startShell(true),wc=shell.windows[0].webContents;
  shell.child.stderr.emit('data','x'.repeat(9000)+'\nOpenVINO: device lost');
  shell.child.emit('exit',3221225477);
  await tick();
  const text=shell.log.join('');
  assert.match(text,/engine stopped \(code 3221225477\)\. Restarting once\.[^]*OpenVINO: device lost/);
  assert.ok(text.length<5500);
  wc.mainFrame={url:shell.windows[0].url};
  const event={sender:wc,senderFrame:wc.mainFrame};
  for(let i=0;i<3;i++)await assert.rejects(shell.requestApi(event,'/state',null),/Counter unavailable/);
  assert.equal(shell.log.filter(line=>/Refused a command: the app is closing/.test(line)).length,1);
});
test('a full disk does not stop the window',async()=>{
  const shell=await startShell(true);
  shell.diskFull=true;
  shell.child.exitCode=0;
  shell.windows[0].emit('close',{preventDefault(){}});
  assert.ok('exit' in shell);
});
test('one display recovery keeps the existing engine',async()=>{
  const s=await startShell(true);
  s.windows[0].webContents.emit('render-process-gone');
  await tick();
  assert.equal(s.children.length,1);
  assert.equal(s.errors.length,0);
  s.windows[0].webContents.emit('render-process-gone');
  assert.equal(s.errors.length,1);
});
