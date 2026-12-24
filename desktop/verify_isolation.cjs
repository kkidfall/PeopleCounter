'use strict';
// Validate the packaged assets and engine without running a Windows binary.
// An existing listener stays untouched. Otherwise, occupy the legacy port.
const http=require('node:http');
const assert=require('node:assert/strict');
const {once}=require('node:events');
const {spawn}=require('node:child_process');
const path=require('node:path');
const fs=require('node:fs');
async function run(){
  const [python,stage]=process.argv.slice(2);
  const root=path.resolve(stage);
  const scripts=path.join(root,'resources','app');
  const {version}=JSON.parse(fs.readFileSync(path.join(scripts,'package.json')));
  for(const name of ['main.cjs','protocol.cjs','bundle.cjs','preload.cjs']){
    const content=fs.readFileSync(path.join(scripts,name),'utf8');
    assert.doesNotMatch(content,/http:\/\/127\.0\.0\.1|\bfetch\s*\(/);
  }
  const {loadBundle,pages,home,allowed}=require(path.join(scripts,'bundle.cjs'));
  let hits=0;
  const legacy=http.createServer((_req,res)=>{
    ++hits;
    res.end('The first two use device indices 0 and 1.');
  });
  try{
    legacy.listen(8766,'127.0.0.1');
    await once(legacy,'listening');
    console.log('Legacy port occupied by stale test page.');
  }catch(e){
    if(e.code!=='EADDRINUSE')throw e;
    console.log('Legacy port already occupied. Existing listener left untouched.');
  }
  try{
    const serve=loadBundle(root,version);
    const get=url=>serve({method:'GET',url});
    const old='http://127.0.0.1:8766/?mode=booths';
    assert.equal(allowed(old),false);
    assert.equal(get(old).status,404);
    const response=get(pages[1]);
    assert.match(response.headers.get('content-security-policy'),/connect-src 'none'/);
    const html=await response.text();
    for(const id of ['screens','cameraCheck','deviceList','startGroup'])assert.ok(html.includes('id="'+id+'"'));
    assert.ok(!html.includes('device indices 0 and 1'));
    assert.match(await get(home+'panel.js').text(),/bridge\.request/);
    assert.match(await get(home+'panel.css').text(),/#screens/);
    const proc=spawn(process.execPath,[path.join(__dirname,'verify_pipe.cjs'),python,root],{stdio:'inherit'});
    const [code]=await once(proc,'exit');
    assert.equal(code,0);
    if(legacy.listening)assert.equal(hits,0);
    console.log(version+' packaged UI, isolated synthetic engine and legacy URL rejection passed.');
  }finally{if(legacy.listening)legacy.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
