'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../web/studio.js'),'utf8');
const html=fs.readFileSync(path.join(__dirname,'../web/index.html'),'utf8');
const area=source.slice(source.indexOf('function insideFloor('),source.indexOf('function dayMenu('));
const {heatField,heatRamp,paintAreas}=vm.runInNewContext(area+';({heatField,heatRamp,paintAreas})',{
  v:{shape:[3,2],plan:{size:[30,20],boundary:[[0,0],[30,0],[30,20],[20,20],[20,10],[0,10]]}},
  document:{createElement(){return {getContext(){return {
    createImageData(w,h){return {data:new Uint8Array(4*w*h)};},putImageData(){}
  };}};}}
});
test('smooth is the default, exact cell view stays available',()=>{
  assert.match(html,/id="heatStyle"><option value="areas">Smooth areas<\/option><option value="cells">/);
});
test('field preserves original centres and shared scale, fades to zero, leaves history unchanged',()=>{
  const rgba=new Uint8Array(4*33*33),cells=[0,0,0,0,.5,0,0,0,0];
  heatField(Object.freeze(cells),3,3,11,rgba);
  const pixel=(x,y)=>Array.from(rgba.slice(4*(y*33+x),4*(y*33+x+1)));
  assert.deepEqual(pixel(16,16),Array.from(heatRamp[128]));
  assert.equal(pixel(5,16)[3],0);
  assert.equal(pixel(25,4)[3],0);
  for(let i=1;i<=11;i++){
    assert.deepEqual(pixel(16-i,16),pixel(16+i,16));
    assert.deepEqual(pixel(16,16-i),pixel(16+i,16));
    assert.ok(pixel(16-i,16)[3]<=pixel(17-i,16)[3]);
  }
});
test('quiet gradients respect the perimeter and recorded coverage mask',()=>{
  const rects=[],calls=[];
  const ctx={save(){},restore(){},beginPath(){},moveTo(){},lineTo(){},closePath(){},
    rect(...args){rects.push(args);},clip(){calls.push('clip');},drawImage(){calls.push('draw');}};
  paintAreas(ctx,{heat:{},max:[0,0],coverage:new Set([0,3,4,5])},'quiet',30,20,1);
  assert.deepEqual(rects,[[0,0,10,10],[20,10,10,10]]);
  assert.deepEqual(calls,['clip','clip','draw']);
});
