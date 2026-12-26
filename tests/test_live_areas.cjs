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
  function load(ids,plans=[]){
    const views=[1,2,3,4].map(id=>({id,name:'Booth camera '+id,device:{name:'Same webcam',index:[0,1,3,2][id-1]},
      status:ids.includes(id)?'Counting':'Stopped',run:ids.includes(id)?100+id:null}));
    vmContext.chooseLivePair({choices:ids,plans},views);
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
  assert.match(ctx.floorGuide({method:'points',counts:[5,4]}),/point 5 in the second preview/);
  assert.match(ctx.floorGuide({method:'walk',counts:[0,0],walking:true}),/wide loop/);
  assert.match(ctx.floorGuide({method:'landmarks',counts:[1,2]}),/point 2 in the primary/);
  assert.match(ctx.floorGuide({method:'landmarks',counts:[3,3],fit:{matches:3}}),/Approximate/);
  assert.match(ctx.floorGuide({method:'landmarks',counts:[5,5],fit:{matches:5,error:2}}),/test the mapping/);
  assert.match(ctx.floorGuide({method:'landmarks',counts:[0,0]}),/any fixed object/);
  assert.match(ctx.floorGuide({method:'landmarks',counts:[5,5],issue:'These details sit at different depths, which is fine. Match 3 more to align by objects (5 of 8).'}),/Keep going\. Click point 6 in each preview/);
  assert.match(ctx.floorGuide({method:'landmarks',counts:[6,5],issue:'Spread the points out.'}),/Undo the incorrect mark/);
  assert.match(ctx.floorGuide({method:'landmarks',counts:[9,9],fit:{matches:9,model:'Objects',error:3.2}}),/9 points matched by objects.*Test a detail/);
  assert.match(ctx.floorGuide({method:'landmarks',counts:[9,9],testing:true,fit:{matches:9,model:'Objects',error:3.2}}),/line drawn in the other view/);
  assert.match(ctx.floorGuide({counts:[1,0]}),/A in the second/);
  assert.match(ctx.floorGuide({counts:[2,4]}),/C in the primary/);
  assert.match(ctx.floorGuide({counts:[4,4],automatic:true,fit:{matches:30,error:1}}),/floor detail/);
});

test('three live cameras can select a second overlap with its own method and sessions',()=>{
  const {el,load,calls}=chooser();
  load([1,2,3]);
  const submit=id=>el('beginPair').onsubmit({submitter:el(id),preventDefault(){}});
  submit('walkPair');
  load([1,2,3],[{ids:[1,2]}]);
  assert.equal(el('viewB').value,'3');
  el('viewA').value='2';
  el('viewA').onchange();
  submit('pointsPair');
  assert.deepEqual(JSON.parse(JSON.stringify(calls)),[
    {action:'begin',data:{ids:[1,2],runs:[101,102],method:'walk'}},
    {action:'begin',data:{ids:[2,3],runs:[102,103],method:'landmarks'}}
  ]);
  el('viewB').value='1';
  el('viewB').onchange();
  for(const id of ['pointsPair','walkPair','manualPair','scanPair'])assert.equal(el(id).disabled,true);
  assert.match(el('readyPair').textContent,/Already paired/);
});

function wizardScreen(){
  const src=fs.readFileSync(path.join(__dirname,'../web/panel.js'),'utf8');
  const nodes={},calls=[];
  const node=()=>({value:'',dataset:{},children:[],hidden:false,classList:{names:new Set(),toggle(name,on){this.names[on?'add':'delete'](name);},remove(name){this.names.delete(name);}},setAttribute(){},
    replaceChildren(...items){this.children=items;},append(){},scrollIntoView(){}});
  const el=id=>nodes[id]??=node();
  const corners=node();
  const ctx=vm.createContext({el,Option:class{},deviceFor:p=>p.device,align:(action,data)=>calls.push({action,data}),
    openTool(){},bridge:null,document:{querySelector:()=>corners,createElement:node}});
  vm.runInContext('var wizard=null,planPoints=[];function drawPlan(){}',ctx);
  vm.runInContext(src.slice(src.indexOf('function cameraLabel('),src.indexOf('function showAlignment(')),ctx);
  vm.runInContext(src.slice(src.indexOf('function floorGuide('),src.indexOf("for(const [i,side] of ['A','B'].entries()) el('back'+side).onclick")),ctx);
  vm.runInContext(src.slice(src.indexOf("el('switchPoints').onclick"),src.indexOf("el('cancelPair').onclick")),ctx);
  const views=[1,4].map(id=>({id,name:'Booth camera '+id,device:{name:'Webcam',index:id},status:'Counting',run:100+id}));
  const show=a=>ctx.alignmentView({revision:'r',choices:[1,4],warning:'',plans:[],selected:0,...a},views);
  return {el,show,calls,corners};
}

test('matching by objects shows sixteen numbers, a test button and a save that needs confirmation',()=>{
  const {el,show,calls,corners}=wizardScreen();
  const draft=fields=>({ids:[1,4],method:'landmarks',automatic:false,assist:false,walking:false,testing:false,hints:['',''],issue:'',fit:null,...fields});
  show({draft:draft({counts:[5,5],issue:'These details sit at different depths, which is fine. Match 3 more to align by objects (5 of 8).'})});
  assert.equal(el('step').textContent,'2 of 3 · Match points');
  assert.equal(corners.children.length,6);
  assert.equal(el('testPair').hidden,true);
  assert.equal(el('applyPair').disabled,true);
  assert.match(el('alignWarning').textContent,/Match 3 more/);
  assert.match(el('countA').textContent,/5 marked · Click 6/);
  assert.ok(el('alignWarning').classList.names.has('progress'));
  assert.match(el('pairGuide').textContent,/Keep going\. Click point 6 in each preview\./);
  show({draft:draft({counts:[8,8],issue:'Point 3 does not line up with the others. Click one more matching detail in both cameras, or undo back to it and click it again.'})});
  assert.ok(!el('alignWarning').classList.names.has('progress'));
  assert.match(el('countA').textContent,/8 marked · Click 9/);
  assert.match(el('pairGuide').textContent,/Nothing has to be undone\. Click point 9 in each preview\./);
  assert.equal(el('applyPair').disabled,true);
  show({draft:draft({counts:[9,9],fit:{matches:8,model:'Objects',error:14.2,left:[3]}})});
  assert.match(el('pairGuide').textContent,/8 points matched by objects\. Largest gap 14\.2 px\. Point 3 does not line up and will be left out\. This match is loose\./);
  assert.match(el('countA').textContent,/9 marked · More optional/);
  show({draft:draft({counts:[10,10],fit:{matches:10,model:'Objects',error:2.1}})});
  assert.equal(corners.children.length,11);
  assert.equal(el('testPair').hidden,false);
  assert.equal(el('testPair').textContent,'Test a detail');
  assert.equal(el('applyPair').disabled,true);
  el('floorVerified').checked=true;
  el('floorVerified').onchange();
  assert.equal(el('applyPair').disabled,false);
  assert.equal(el('verifyText').textContent,'Each number marks the same detail in both views');
  el('testPair').onclick();
  assert.deepEqual(JSON.parse(JSON.stringify(calls)),[{action:'test',data:{enabled:true}}]);
  show({draft:draft({counts:[16,16],testing:true,fit:{matches:16,model:'Objects',error:2.1}})});
  assert.equal(corners.children.length,16);
  assert.equal(el('testPair').textContent,'Add more points');
  show({plan:{ids:[1,4],landmarks:true,objects:true,fit:{matches:10,model:'Objects',error:2.1},areas:[]},active:true});
  assert.match(el('pointNote').textContent,/Matched by objects/);
  assert.match(el('planInfo').textContent,/10 matches · Objects/);
  show({plan:{ids:[1,4],landmarks:true,fit:{matches:4,model:'Perspective',error:1},areas:[]},active:true});
  assert.match(el('pointNote').textContent,/Draw once on the clearest view/);
});

test('details of an object-matched pair are marked on the plan in any order, with skips and undo',()=>{
  const src=fs.readFileSync(path.join(__dirname,'../web/studio.js'),'utf8');
  const html=fs.readFileSync(path.join(__dirname,'../web/index.html'),'utf8');
  const ctx=vm.createContext({});
  vm.runInContext(src.slice(src.indexOf('function pairCoverage('),src.indexOf('function showZones(')),ctx);
  const d={numbers:[]};
  assert.equal(ctx.nextDetail(d,10,0),1);
  d.numbers.push(1);
  assert.equal(ctx.nextDetail(d,10,1),2);
  // Skipping moves on and comes back round to what was left out.
  assert.equal(ctx.nextDetail(d,10,2),3);
  d.numbers.push(3,4,5,6,7,8,9,10);
  assert.equal(ctx.nextDetail(d,10,10),2);
  d.numbers.push(2);
  assert.equal(ctx.nextDetail(d,10,2),0);
  assert.match(html,/id="skipDetail" hidden/);
  assert.match(src,/apply\('place',\{pair:pair\.ids,runs:members\.map\(p=>p\.run\)\}\)/);
  assert.match(src,/floor:Object\.fromEntries\(d\.numbers\.map\(\(n,k\)=>\[String\(n\),d\.pts\[k\]\]\)\)/);
  assert.match(src,/objects:\{\},areas:\[\],boundary:\[\]/);
});

test('each object-matched setup reports how much of the booth it can place',()=>{
  const src=fs.readFileSync(path.join(__dirname,'../web/studio.js'),'utf8');
  const ctx=vm.createContext({});
  vm.runInContext(src.slice(src.indexOf('function pairCoverage('),src.indexOf('function showZones(')),ctx);
  // Eight cells count. Camera 3 belongs to another setup and the last two cells are outside the booth.
  const grid=[[1,4],[1,4],[1,4],[1],[4],[4,3],[3],[],[1,4],[1]];
  const share=ctx.pairCoverage(grid,[1,4],i=>i<8);
  assert.deepEqual(JSON.parse(JSON.stringify(share)),{both:38,one:38,none:24});
  assert.deepEqual(JSON.parse(JSON.stringify(ctx.pairCoverage(grid,[1,4],()=>false))),{both:0,one:0,none:0});
  assert.match(src,/coverage · both cameras /);
});
