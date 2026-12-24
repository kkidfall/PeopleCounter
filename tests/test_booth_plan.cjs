// The offline planner embeds its geometry to keep the HTML self-contained.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const html=fs.readFileSync(path.resolve(__dirname,'../Booth right wall.html'),'utf8');
const script=html.match(/<script>([\s\S]*)<\/script>/)[1];
const model=script.slice(0,script.indexOf('const $=id=>'));
const {site,example,measure,blocked,optics,foot}=vm.runInNewContext(
  model+'\n;({site,example,measure,blocked,optics,foot})');
const angles=[120,90,70];

test('all three layouts use identical mount points and three matching lenses',()=>{
  for(const a of angles){
    const cfg=example(a);
    assert.deepEqual(Array.from(cfg.cameras,c=>c.pos),[150,2200,4250]);
    assert.ok(cfg.cameras.every(c=>c.angle===a&&c.on));
    assert.equal(cfg.height,3048);
    assert.equal(cfg.diagonal,true);
  }
});
test('measured footprint is exact even when edges split cells',()=>{
  assert.equal(site.booth,12192);
  assert.equal(site.core,7550);
  for (const step of [50,77]){
    const m=measure(example(),step);
    assert.equal(m.near,2242*4400);
    assert.equal(m.total,4642*6705-2*2400*1400);
    assert.equal(m.cells[0].at(-1),-1);
    assert.equal(m.cells.at(-1).at(-1),-1);
    assert.ok(m.cells[Math.floor(m.cells.length/2)].at(-1)>=0);
  }
});
test('disabled and overlapping cameras affect union area correctly',()=>{
  const cfg=example();
  cfg.cameras.forEach(c=>c.on=false);
  let m=measure(cfg);
  assert.equal(m.covered,0);
  assert.equal(m.nearCovered,0);
  assert.ok(m.approaches.flat().every(n=>n===0));
  cfg.cameras[0].on=true;
  m=measure(cfg);
  assert.equal(m.individual[0],m.covered);
  assert.equal(m.overlap,0);
  assert.ok(m.covered>0);
  cfg.cameras[1]={...cfg.cameras[0]};
  const pair=measure(cfg);
  assert.equal(pair.covered,m.covered);
  assert.equal(pair.overlap,m.covered);
});
test('side A display can obstruct feet with a clear head sightline',()=>{
  const cfg=example(),cam=cfg.cameras[0];
  assert.equal(blocked(2500,1450,cam,cfg),true);
  assert.equal(blocked(2500,2500,cam,cfg),false);
  cfg.blocks=0;
  assert.equal(blocked(2500,1450,cam,cfg),false);
});
test('diagonal and horizontal ratings differ and margins are applied',()=>{
  const cfg=example(90),cam=cfg.cameras[1];
  const d=optics(cam,cfg);
  assert.ok(Math.abs(d.h-.9*16/Math.hypot(16,9))<1e-10);
  assert.equal(d.views.length,9);
  cfg.diagonal=false;
  cfg.tolerance=0;
  const h=optics(cam,cfg);
  assert.ok(Math.abs(h.h-.9)<1e-10);
  assert.equal(h.views.length,1);
  assert.ok(Math.abs(6*foot-1828.8)<1e-8);
});
test('wider lenses at fixed aim cannot remove coverage',()=>{
  const cfg=example(90);
  let area=0,priority=0;
  for(const a of [70,90,120]){
    cfg.cameras.forEach(c=>c.angle=a);
    const m=measure(cfg);
    assert.ok(m.covered>=area&&m.nearCovered>=priority);
    area=m.covered;
    priority=m.nearCovered;
  }
});
test('area estimates converge to within 0.3 percentage points on a 20 mm grid',()=>{
  for(const a of angles){
    const cfg=example(a);
    const m=measure(cfg),fine=measure(cfg,20);
    for(const k of ['covered','nearCovered','overlap']){
      const base=k==='nearCovered'?m.near:m.total;
      assert.ok(Math.abs(m[k]-fine[k])/base<.003);
    }
    cfg.tolerance=0;
    const exact=measure(cfg);
    assert.ok(exact.covered>=m.covered&&exact.nearCovered>=m.nearCovered);
  }
});
test('the 90° gap is around mid-wall and both lane crossings have a single owner',()=>{
  const m=measure(example(90));
  assert.equal(m.cells[m.ys.indexOf(2200)][0],0);
  assert.ok(m.nearCovered/m.near>.93 && m.nearCovered/m.near<.94);
  for(const a of [90,120]){
    const p=measure(example(a),20);
    assert.equal(p.approaches[0][2],2242);
    assert.equal(p.approaches[1][0],2242);
  }
});

// The full-side planner also keeps the two-front layouts for comparison.
const fullHtml=fs.readFileSync(path.resolve(__dirname,'../Booth camera plan.html'),'utf8');
const fullScript=fullHtml.match(/<script>([\s\S]*)<\/script>/)[1];
const full=vm.runInNewContext(fullScript.slice(0,fullScript.indexOf('const $=id=>'))+
  '\n;({site,example,measure,pose,blocked,optics,sees})');

test('C spans exclude the stand, left wall and right display',()=>{
  const cfg=full.example(120,'shared');
  const m=full.measure(cfg);
  assert.equal(m.edge,12192-100-2500-2400);
  assert.equal(m.band,(12192-100)*2305-2500*600-2400*1400);
  assert.equal(m.front,4642*6705-2*2400*1400);
  assert.equal(m.total,m.front+7450*2305-2500*600);
  assert.equal(m.near,2242*4400);
  assert.equal(m.segments.reduce((n,p)=>n+p.end-p.x,0),m.edge);
  assert.ok(m.segments.every(p=>p.end<=2600||p.x>=5100));
  cfg.table=950;
  const changed=full.measure(cfg);
  assert.equal(m.band-changed.band,2500*350);
  assert.equal(m.edge,changed.edge);
});
test('each layout keeps mount locations across matching lenses',()=>{
  for(const layout of ['left','corner','shared']){
    const mounts=angles.map(k=>{
      const cfg=full.example(k,layout);
      assert.ok(cfg.cameras.every(c=>c.on&&c.angle===k));
      return Array.from(cfg.cameras,(c,i)=>{
        const cam=full.pose(c,i,cfg.layout);
        return [cam.x,cam.y];
      });
    });
    assert.deepEqual(mounts[0],mounts[1]);
    assert.deepEqual(mounts[1],mounts[2]);
    if(layout==='shared')assert.deepEqual(mounts[0],[[7550,4250],[7450,4400],[100,4550]]);
  }
});
test('on C each walkable span has one owner in the 120 degree example',()=>{
  const cfg=full.example(120,'shared');
  const m=full.measure(cfg);
  assert.equal(m.edgeCovered,7192);
  assert.equal(m.approaches[1][2],2500);
  assert.equal(m.approaches[2][1]+m.approaches[3][1],4692);
  assert.ok(m.bandCovered/m.band>.96&&m.bandCovered<m.band);
  assert.equal(m.segments[0].x,100);
  assert.equal(m.segments.at(-1).end,9792);
  for(const s of m.segments)assert.ok(s.views.includes(s.x<2600?2:1));
  cfg.cameras[2].on=false;
  assert.equal(full.measure(cfg).edgeCovered,4692);
  cfg.cameras[1].on=false;
  assert.equal(full.measure(cfg).edgeCovered,0);
  cfg.cameras[0].on=false;
  assert.equal(full.measure(cfg).covered,0);
});
test('left return wall view cannot see through the core or stand',()=>{
  const cfg=full.example(120,'shared');
  const cam=full.optics(cfg.cameras[2],cfg,2);
  assert.equal(full.blocked(7900,3000,cam,cfg),true);
  assert.equal(full.blocked(8500,5000,cam,cfg),false);
  assert.equal(full.blocked(5500,7210,cam,cfg),true);
  assert.equal(full.blocked(2300,7100,cam,cfg),false);
  cfg.blocks=0;
  assert.equal(full.blocked(5500,7210,cam,cfg),false);
  assert.equal(full.blocked(7900,3000,cam,cfg),true);
});
test('a wide floor view can still miss crossings on one side of the stand',()=>{
  // Keep the original steep side view as a reference. It sees more floor
  // but clips the far end of the new interior line on camera 3.
  const steep=full.example(120,'left');
  steep.cameras[2].tilt=44;
  const left=full.measure(steep);
  assert.ok(left.interior[2]<4692);
  const corner=full.measure(full.example(120,'corner'));
  assert.equal(left.openings[0].covered,2500);
  assert.equal(left.openings[1].covered,2242);
  assert.equal(corner.openings[0].covered,0);
  assert.equal(corner.openings[1].covered,4692);
  assert.ok(left.bandCovered/left.band>.95&&left.edgeCovered/left.edge<.67);
});
test('C areas converge, and aiming tolerance can expose an edge gap',()=>{
  for(const k of angles){
    const cfg=full.example(k,'shared');
    const m=full.measure(cfg),fine=full.measure(cfg,20);
    assert.equal(m.edgeCovered,fine.edgeCovered);
    assert.ok(Math.abs(m.bandCovered-fine.bandCovered)/m.band<.003);
    assert.ok(Math.abs(m.frontCovered-fine.frontCovered)/m.front<.003);
    assert.ok(m.edgeCovered<=m.edge);
    cfg.tolerance=5;
    const varied=full.measure(cfg);
    assert.ok(varied.edgeCovered<=m.edgeCovered);
    if(k===120)assert.equal(varied.edgeCovered,7000);
  }
});
test('front cameras stay at the corners by A and C and look toward each other',()=>{
  for(const k of angles){
    const cfg=full.example(k);
    assert.equal(cfg.layout,'left');
    const [upper,lower,side]=cfg.cameras.map((c,i)=>full.pose(c,i,cfg.layout));
    assert.deepEqual([upper.x,upper.y,lower.x,lower.y],[7550,150,7550,4250]);
    assert.ok(upper.bearing>0&&upper.bearing<90&&lower.bearing<0&&lower.bearing>-90);
    assert.deepEqual([side.x,side.y],[100,4550]);
  }
});
test('interior checks leave the gap beside the stand in the physical edge result',()=>{
  const cfg=full.example();
  const m=full.measure(cfg);
  assert.equal(m.frontCovered,m.front);
  assert.equal(m.edgeCovered,4742);
  assert.equal((100*m.bandCovered/m.band).toFixed(1),'93.8');
  assert.equal(m.approaches[0][1],2242);
  assert.equal(m.approaches[1][2],2500);
  assert.equal(m.approaches[3][0],2242);
  const gap=m.segments.filter(s=>!s.views.length);
  assert.deepEqual([gap[0].x,gap.at(-1).end],[5100,7550]);
  assert.equal(m.interior[2],4692);
  cfg.inset=600;
  const closer=full.measure(cfg);
  assert.ok(closer.interior[2]<4692);
  assert.equal(closer.edgeCovered,m.edgeCovered);
  cfg.inset=0;
  assert.equal(full.measure(cfg).interior,null);
  cfg.inset=1250;
  cfg.cameras[2].on=false;
  assert.equal(full.measure(cfg).interior[2],0);
});
