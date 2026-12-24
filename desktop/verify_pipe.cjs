'use strict';
// Windows-style engine verification on any developer platform. All control
// traffic and video use child stdio. Never open a camera or the legacy server.
const {spawn}=require('node:child_process');
const assert=require('node:assert/strict');
const {once}=require('node:events');
const path=require('node:path');
const {channel}=require('./electron/protocol.cjs');
const root=path.resolve(__dirname,'..');
const child=spawn(process.argv[2]||'python3',['-B','-c',`
from pathlib import Path
import sys,tempfile,socket
if len(sys.argv)>1:
    sys.path.insert(0,sys.argv[1])
import dashboard
from devices import CameraMap
def forbidden(*a,**k):
    raise AssertionError("Private desktop attempted a socket or physical input")
socket.socket.bind=socket.socket.connect=forbidden
dashboard.LoopbackServer=dashboard.app.capture=dashboard.app.preview_window=forbidden
dashboard.CameraMap=lambda f:CameraMap(f,lambda:[dict(index=i,key=str(i),name=n)
    for i,n in enumerate(('Integrated','USB A','USB B'))])
sys.argv=['dashboard','--no-browser']
with tempfile.TemporaryDirectory(dir='build') as folder:
    dashboard.main(Path(folder),True,(sys.stdin.buffer,sys.stdout.buffer))
`,...(process.argv[3]?[path.resolve(process.argv[3],'app')]:[])],
{cwd:root,env:{...process.env,PEOPLE_COUNTER_WINDOWS_DESKTOP:'1'},stdio:['pipe','pipe','inherit']});
const exited=once(child,'exit');
const timeout=setTimeout(()=>child.kill(),24000);
async function run(){
  let frames=0,runId,start,done;
  const ready=new Promise(resolve=>start=resolve), received=new Promise(resolve=>done=resolve);
  const transport=channel(child,start,p=>{
    if(!p.jpeg.length)return;
    assert.equal(p.slot,0);
    assert.equal(p.jpeg[0],255);
    assert.equal(p.jpeg[1],216);
    assert.equal(p.labels[0].name,'Primary');
    runId=p.run;
    if(++frames===3)child.stdin.write(JSON.stringify([0,p.run,'key',112])+'\n');
    if(frames===12)done();
  });
  child.stdout.on('data',transport.decode);
  child.stdout.on('end',transport.close);
  const failed=exited.then(()=>{throw Error('Counter closed before test finished');});
  await Promise.race([ready,failed]);
  const {send}=transport;
  const state=await send('booths','/state');
  assert.equal(state.status,200);
  assert.ok(state.data.native&&state.data.embedded&&state.data.devicePicker&&state.data.boothSwitch);
  assert.equal((await send('booths','/devices')).data.devices.length,3);
  const demo=await send('single','/state?location=1');
  assert.ok(demo.data.demoScene);
  const session=await send('single','/start',{id:1});
  assert.equal(session.status,200);
  assert.equal((await send('single','/prepare-update',{confirm:'update'},true)).status,400);
  await Promise.race([received,failed]);
  assert.equal(session.data.id,runId);
  const active=await send('single','/state?location=1');
  assert.ok(active.data.spots.drawing);
  await send('single','/stop',{id:session.data.id});
  for(let n=0;n<60;n++){
    if(!(await send('single','/state')).data.active)break;
    await new Promise(r=>setTimeout(r,50));
  }
  assert.equal((await send('single','/prepare-update',{confirm:'update'},true)).status,200);
  assert.equal((await exited)[0],0);
  console.log('No sockets. 3 fixture devices,',frames,'private demo frames, labels, drawing key, stop and update shutdown OK.');
}
run().catch(error=>{child.kill();console.error(error);process.exitCode=1;}).finally(()=>clearTimeout(timeout));
