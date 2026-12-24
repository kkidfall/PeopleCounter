'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');

const js=fs.readFileSync(path.join(__dirname,'../web/panel.js'),'utf8');
const html=fs.readFileSync(path.join(__dirname,'../web/index.html'),'utf8');
const controls=js.slice(js.indexOf('let releaseBusy='),js.indexOf("el('updates').onclick="));
const flushed=()=>new Promise(resolve=>setImmediate(resolve));

async function boot(repo){
  const calls=[],nodes={};
  const el=id=>{
    assert.ok(html.includes('id="'+id+'"'),id);
    return nodes[id]??={value:'',classList:{toggle(){}}};
  };
  const ready={version:'0.7.0',size:3000};
  const runner={calls,el};
  const updater={
    onUpdateProgress:fn=>runner.progress=fn,
    github:async(action,value)=>{
      calls.push([action,value]);
      if(action==='status')return {repo};
      if(action==='install')return {message:'Update cancelled.'};
      if(action==='disconnect')return {repo:''};
      if(action==='connect')repo=value;
      return runner.check?runner.check():{repo,...ready};
    }
  };
  vm.runInNewContext(controls,{el,updater,bridge:true,clearTimeout,setTimeout,stamp:String,
    setInterval:(fn,ms)=>{runner.timer=fn;runner.period=ms;}});
  await flushed();
  return runner;
}

test('disabled app stays offline, one click restores the official feed, turning off stops checks',async()=>{
  const {calls,el,timer}=await boot('');
  timer();
  assert.deepEqual(calls,[['status','']]);
  await el('connectRelease').onclick();
  assert.deepEqual(calls.at(-1),['connect','kkidfall/PeopleCounter']);
  assert.equal(el('updateCaption').textContent,'Update ready');
  assert.ok(el('releaseHeading').textContent.includes('0.7.0'));
  assert.equal(calls.length,2);
  await el('disconnectRelease').onclick();
  timer();
  assert.equal(calls.length,3);
  assert.ok(el('installRelease').hidden);
});

test('startup and six-hour timer check and stage without starting setup',async()=>{
  const {calls,el,timer,period}=await boot('kkidfall/peoplecounter');
  assert.equal(period,21600000);
  assert.equal(el('sourceName').textContent,'kkidfall/PeopleCounter');
  assert.ok(el('sourceForm').hidden);
  assert.deepEqual(calls,[['status',''],['check','']]);
  timer();
  await flushed();
  assert.deepEqual(calls.at(-1),['check','']);
  assert.ok(!el('installRelease').hidden);
  await el('installRelease').onclick();
  assert.deepEqual(calls.at(-1),['install','0.7.0']);
  assert.equal(el('updateStatus').textContent,'Update cancelled.');
});

test('an in-progress download is not duplicated, and a failed check can be retried',async()=>{
  const app=await boot('example/counter');
  let done;
  app.check=()=>new Promise(resolve=>{done=resolve;});
  app.timer();app.timer();
  app.progress(50);
  assert.ok(app.el('releaseHeading').textContent.includes('50%'));
  assert.equal(app.calls.length,3);
  assert.ok(app.el('installRelease').disabled);
  done({error:'Offline'});
  await flushed();
  assert.ok(app.el('installRelease').hidden);
  assert.equal(app.el('releaseDetail').textContent,'Offline');
  assert.ok(!app.el('checkRelease').disabled);
});
