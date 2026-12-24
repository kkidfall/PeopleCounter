'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const path=require('node:path');
const fs=require('node:fs');
const vm=require('node:vm');

function chooser(){
  const src=fs.readFileSync(path.join(__dirname,'../web/panel.js'),'utf8');
  const nodes={},calls=[];
  class Option{constructor(text,value){this.text=text;this.value=value;}}
  const el=id=>nodes[id]??={value:'',dataset:{},replaceChildren(...items){this.options=items;},
    add(option){this.options.push(option);}, querySelector(){return el('submit');}};
  const vmContext=vm.createContext({el,Option,deviceFor:p=>p.device,align:(action,data)=>calls.push({action,data})});
  vm.runInContext(src.slice(src.indexOf('function cameraLabel('),src.indexOf('function showAlignment(')),vmContext);
  function load(ids){
    const views=[1,2,3,4].map(id=>({id,name:'Booth camera '+id,device:{name:'Same webcam',index:[0,1,3,2][id-1]},
      status:ids.includes(id)?'Counting':'Stopped',run:ids.includes(id)?100+id:null}));
    vmContext.chooseLivePair({choices:ids},views);
  }
  return {el,load,calls};
}

test('only live profiles 1 and 4 are selected and submitted with the matching sessions',()=>{
  const {el,load,calls}=chooser();
  load([]);
  assert.equal(el('scanPair').disabled,true);
  load([1]);
  assert.equal(el('scanPair').disabled,true);
  load([1,4]);
  assert.equal(el('viewA').value,'1');
  assert.equal(el('viewB').value,'4');
  assert.equal(el('viewA').options.length,2);
  assert.deepEqual(el('viewB').options.map(x=>x.text),['Same webcam · #0 — Booth camera 1','Same webcam · #2 — Booth camera 4']);
  assert.equal(el('scanPair').disabled,false);
  el('cornerAssist').checked=true;
  el('beginPair').onsubmit({preventDefault(){}});
  assert.deepEqual(JSON.parse(JSON.stringify(calls)),[{action:'begin',data:{ids:[1,4],runs:[101,104],assist:true}}]);
});
test('swapping the primary survives refresh and same-length replacement of a running pair',()=>{
  const {el,load}=chooser();
  load([1,4]);
  el('viewA').value='4';
  el('viewA').onchange();
  load([1,4]);
  assert.equal(el('viewA').value,'4');
  assert.equal(el('viewB').value,'1');
  load([2,4]);
  assert.equal(el('viewA').value,'4');
  assert.equal(el('viewB').value,'2');
  load([2]);
  assert.equal(el('scanPair').disabled,true);
});

test('automatic uses both live session ids and never mixes scan mode with snapping',()=>{
  const {el,load,calls}=chooser();
  load([1]);
  assert.equal(el('manualPair').disabled,true);
  load([1,4]);
  el('cornerAssist').checked=true;
  el('beginPair').onsubmit({submitter:el('scanPair'),preventDefault(){}});
  assert.deepEqual(JSON.parse(JSON.stringify(calls)),[{action:'begin',data:{ids:[1,4],runs:[101,104],automatic:true}}]);
});
test('the manual guide requests the same physical point in the other camera',()=>{
  const src=fs.readFileSync(path.join(__dirname,'../web/panel.js'),'utf8');
  const ctx=vm.createContext({});
  vm.runInContext(src.slice(src.indexOf('function floorGuide('),src.indexOf('function alignmentView(')),ctx);
  assert.match(ctx.floorGuide({counts:[1,0]}),/A in the second/);
  assert.match(ctx.floorGuide({counts:[2,4]}),/C in the primary/);
  assert.match(ctx.floorGuide({counts:[4,4],automatic:true,fit:{matches:30,error:1}}),/floor detail/);
});
