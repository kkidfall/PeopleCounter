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
