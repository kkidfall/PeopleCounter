'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');

const js=fs.readFileSync(path.join(__dirname,'../web/studio.js'),'utf8');
const html=fs.readFileSync(path.join(__dirname,'../web/index.html'),'utf8');
const warnings=js.slice(js.indexOf('function issues('),js.indexOf('let shownCheck;'));
const guide=js.slice(js.indexOf("const guide=$('setupDialog')"),js.indexOf('function go(next)'));
function state(){
  const buttons=[],pages=[],nodes={};
  const $=id=>{
    assert.ok(html.includes('id="'+id+'"'),id);
    return nodes[id]??={showModal(){this.open=true;},close(){this.open=false;},querySelectorAll(){return buttons;},
      replaceChildren(){buttons.length=0;},getClientRects(){return [1];},scrollIntoView(){},focus(){}};
  };
  const ctx={$,document:{},draft:null,profiles:()=>[{id:1,name:'Front',run:17,status:'Counting'}],
    node:()=>({}),button:(el,name,click)=>{
      const step={click,classList:{toggle(){}},setAttribute(k,v){this[k]=v;}};
      buttons.push(step);
      return step;
    },go:page=>pages.push(page),
    v:{event:1,plan:{name:'Demo',cameras:[1],boundary:[1,2,3,4]},maps:{1:{ready:true,visible:true}},
      active:true,review:{},checkCurrent:true,check:{incoming:{matched:20,manual:20,detected:20},
        outgoing:{matched:20,manual:20,detected:20},trial:{mode:'Off'}}}};
  vm.runInNewContext(warnings+guide,ctx);
  return {ctx,buttons,pages,open:()=>$('setupGuide').onclick(),progress:()=>$('guideProgress').textContent};
}
test('guide only navigates and never opens during a trial or drawing',()=>{
  const {ctx,buttons,pages,open,progress}=state();
  ctx.draft={};open();assert.equal(buttons.length,0);
  ctx.draft=null;ctx.v.trial={};open();assert.equal(buttons.length,0);
  ctx.v.trial=null;open();assert.match(progress(),/6 of 6/);
  for(const step of buttons)step.click();
  assert.deepEqual(pages,['live','events','plan','plan','plan','plan']);
  ctx.v.maps[1].ready=false;open();assert.match(progress(),/5 of 6/);
  ctx.v.checkCurrent=false;open();assert.match(progress(),/4 of 6/);
});
test('guide requires staff checks for auto-exclusion and flags mistakes independently of visitor score',()=>{
  const {ctx,open,progress}=state();
  ctx.v.review.automatic=true;open();assert.match(progress(),/5 of 6/);
  const c=ctx.v.check;
  c.trial.mode='Auto-exclusion';c.staff={incoming:{manual:1},outgoing:{manual:1}};
  open();assert.match(progress(),/6 of 6/);
  c.classification={guest_as_staff:1};open();assert.match(progress(),/5 of 6/);
});
test('directional flags distinguish under 80 and under 85 without changing measurements',()=>{
  const {ctx}=state();
  const c=ctx.v.check;
  c.incoming.matched=15;c.outgoing.matched=16;
  assert.match(ctx.issues(c).join(' '),/below 80% for entries.*below 85% for exits/);
  c.incoming.matched=c.outgoing.matched=17;
  assert.equal(ctx.issues(c).length,0);
  assert.equal(c.incoming.matched,17);
});
test('bumped cameras and possible sleep are named above every page',()=>{
  const words=js.slice(js.indexOf('const movedText='),js.indexOf('function update(d){'));
  const code=words+js.slice(js.indexOf('const blocked=d.venue?'),js.indexOf("$('mapPausedAlert').hidden=true;"));
  const show=(cameras,awake,venue={backup:{error:''}})=>{
    const box={};
    vm.runInNewContext(code,{$:id=>{assert.equal(id,'viewAlert');return box;},d:{venue,awake},
      profiles:()=>cameras.map(([name,actual])=>({name,health:{actual}}))});
    return box;
  };
  assert.equal(show([['Front',{moved:false}],['Side',null]],true).hidden,true);
  assert.equal(show([['Front',null]],null).hidden,true);
  assert.match(show([['Front',{moved:true}],['Side',null]],true).textContent,/^Front moved since it was set up\. It is left out/);
  const both=show([['Front',{moved:true}],['Side',{moved:true,obstructed:true}]],false);
  assert.equal(both.hidden,false);
  assert.match(show([['Front',{view:'unsure'}]],true).textContent,/^Front looks different .*Use this view/);
  assert.doesNotMatch(show([['Front',{view:'unsure',moved:true}]],true).textContent,/looks different/);
  assert.match(show([],true,{backup:{error:'The stick is missing.'}}).textContent,/stick is missing/);
  assert.match(both.textContent,/Check the view on Side.*Front, Side moved since they were set up\. They are left out.*may go to sleep/);
});
test('the daily banner names a missing camera while the others count',()=>{
  const code=js.slice(js.indexOf('const out=d.out||[]'),js.indexOf("$('dailyStop').hidden"));
  const show=d=>{
    const nodes={};let warn;
    vm.runInNewContext(code,{d,next:'Next opening 2027-02-16 09:00',
      $:id=>nodes[id]??={classList:{toggle:(_name,on)=>{warn=on;}}}});
    return [nodes.dailyState.textContent,nodes.dailyNote.textContent,warn];
  };
  assert.deepEqual(show({phase:'Counting',message:'',cameras:[3,3],out:[],retry:0,alert:false}),
    ['Daily startup · Counting','Staff exclusion on',false]);
  assert.deepEqual(show({phase:'Counting',message:'',cameras:[2,3],retry:0,alert:false,
      out:[{camera:2,reason:'Camera #2 stopped. Check its connection.',retry:0}]}),
    ['Daily startup · Counting with 2 of 3 cameras','Camera #2 stopped. Check its connection. Retry in 0s. Staff exclusion on',true]);
  assert.equal(show({phase:'Off',message:'',retry:0,alert:false})[2],false);
});
