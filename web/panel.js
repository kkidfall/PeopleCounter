'use strict';
const el = id => document.getElementById(id);
const bridge=window.counterDesktop;
const macUpdate=window.webkit?.messageHandlers?.macUpdate;
const updater=bridge||(macUpdate && {
  github:(command,value)=>macUpdate.postMessage({action:'github',command,value}),
  version:()=>macUpdate.postMessage({action:'version'}),
  update:checksum=>macUpdate.postMessage({action:'install',checksum})
});
if(updater)updater.version().then(version=>{
  if(!version)return;
  el('buildTag').textContent=version+' · '+(bridge?'Windows':'Mac');
  el('buildTag').hidden=false;
}).catch(()=>{});
const booths = new URLSearchParams(location.search).get('mode')==='booths';
let page=0;
let locationId = null, offset = 0, active = null, version = 0, busy = false, selected = null;
let polling, animation, lastPaint=0;
let spotVersion='';
function editSpot(action, fields={}) {
  if (!active || busy) return;
  command('/edit',{location:locationId,id:active.id,action,...fields});
}
function spotsView(spots,native) {
  el('spots').hidden=!spots || (!active && !spots.items.length && !spots.history.length);
  if (!spots) return;
  const canEdit=!spots.locked && active && ['Online','Counting'].includes(active.status);
  el('spotControl').hidden=!canEdit;
  el('drawing').hidden=!spots.drawing;
  el('spotForm').hidden=!!spots.drawing;
  el('draft').textContent='Drawing '+spots.drawing;
  el('instructions').textContent=spots.drawing?
    'Click at least three corners in the '+(native?'preview above':'preview window')+', then choose Save spot.':
    'Name a spot, choose Add spot, then click its corners in the preview. Overlapping spots can count the same person.';
  if(spots.drawing?.startsWith('Opening · ')) {
    el('instructions').textContent='Click each end of the line in the preview, then a point inside the booth. Check the IN arrow and save.';
  } else if(!spots.drawing) {
    el('instructions').textContent='Name a spot. Use Add spot for a polygon or Opening line to count trips across one entrance. Use Booth total to match overlapping cameras.';
  }
  if(spots.locked) el('instructions').textContent='Shared plan in use';
  const version=JSON.stringify([locationId,active?.id,canEdit,spots]);
  if (version===spotVersion) return;
  spotVersion=version;
  el('spotList').replaceChildren(...spots.items.map(item=>{
    const row=document.createElement('div');
    const total=document.createElement('span');
    total.textContent=item.entered==null?'Saved':item.entered+' in · '+item.departed+' out';
    row.append((item.opening?'Opening · ':'#'+item.id+' ')+item.name,total);
    if (canEdit && !spots.drawing) {
      const remove=document.createElement('button');
      remove.textContent='Remove';
      remove.onclick=()=>{
        if (confirm('Remove '+item.name+'? Its previous counts will stay in history.')) editSpot('remove',{spot:item.id});
      };
      row.append(remove);
    }
    return row;
  }));
  el('spotRecords').hidden=!spots.history.length;
  el('spotRows').replaceChildren(...spots.history.map(row=>{
    const tr=document.createElement('tr');
    for(const value of [stamp(row.started),row.run,'#'+row.spot+' '+row.name,row.entered,row.departed])
      tr.insertCell().textContent=value;
    return tr;
  }));
}
el('spotForm').onsubmit=e=>{
  e.preventDefault();
  editSpot(e.submitter?.id==='opening'?'opening':'add',{name:el('spotName').value.trim()});
};
for(const action of ['primary','clear','save','undo','cancel']) el(action).onclick=()=>editSpot(action);
const stamp = t => t ? new Date(1000*t).toLocaleString() : '—';
async function api(path, body) {
  if(bridge?.request){
    const {status,data}=await bridge.request(path,body);
    if(status!==200)throw Error(data.error||'Request refused');
    return data;
  }
  if(location.protocol==='people-counter:')throw Error('Missing desktop connection. Reinstall the Windows package.');
  const headers = booths ? {'X-Station-Mode':'booths'} : {};
  const timer = new AbortController();
  const timeout = setTimeout(()=>timer.abort(),8000);
  try {
    const response = await fetch(path, {signal:timer.signal, ...(body ? {
    method:'POST', mode:'same-origin', headers:{...headers,'Content-Type':'application/json'}, body:JSON.stringify(body)
    } : {headers:{...headers,'X-Station-Read':'1'},mode:'same-origin'})});
    const result = await response.json();
    if (!response.ok) throw Error(result.error || 'Request refused');
    return result;
  } finally { clearTimeout(timeout); }
}
// Only the two generated demo paths are drawn here. Camera pixels stay in OpenCV.
function showSample(scene) {
  cancelAnimationFrame(animation);
  el('session').classList.toggle('preview',!!scene);
  el('sample').hidden=!scene;
  if (!scene) return;
  const {width:w,height:h,lanes,amplitude,period,zone,elapsed}=scene;
  const zero=elapsed==null?0:performance.now()-elapsed*1000;
  el('sampleLabel').textContent=elapsed==null?'Sample preview':'Simulated session';
  const ctx=el('scene').getContext('2d');
  const [, ,l,t,r,b]=zone || [w,h,w/4,h/5,3*w/4,4*h/5];
  const corners=l==='polygon'?t:[[l,t],[r,t],[r,b],[l,b]];
  const still=matchMedia('(prefers-reduced-motion: reduce)').matches && elapsed==null;
  function draw(now) {
    if (!still) animation=requestAnimationFrame(draw);
    if (!still && now-lastPaint<32) return;
    lastPaint=now;
    const time=still?1.3:(now-zero)/1000;
    ctx.clearRect(0,0,w,h);
    ctx.lineWidth=1;
    ctx.strokeStyle='#203e47';
    ctx.beginPath();
    for(let x=0;x<w;x+=60){ctx.moveTo(x,0);ctx.lineTo(x,h);}
    for(let y=0;y<h;y+=60){ctx.moveTo(0,y);ctx.lineTo(w,y);}
    ctx.stroke();
    ctx.fillStyle='#15413f';
    ctx.strokeStyle='#5addb7';
    ctx.lineWidth=3;
    ctx.beginPath();
    for(const point of corners) ctx.lineTo(...point);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle='#a1c1c9';
    ctx.font='500 23px system-ui';
    ctx.textAlign='center';
    ctx.fillText('Counting area',w/2,h-39);
    for (const [i,y] of lanes.entries()) {
      const phase=time*Math.PI*2/period;
      const x=Math.floor(w/2+(i?-1:1)*amplitude*Math.cos(phase));
      const step=13*Math.sin(time*8)*Math.sin(phase);
      ctx.save();
      ctx.translate(x,y);
      ctx.lineCap='round';
      ctx.strokeStyle=ctx.fillStyle=i?'#ffba70':'#87dafa';
      ctx.lineWidth=12;
      for(const side of [-1,1]) {
        ctx.beginPath();
        ctx.moveTo(side*7,-49);
        ctx.lineTo(side*(9+step),-12);
        ctx.moveTo(side*12,-83);
        ctx.lineTo(side*(24-step*.55),-50);
        ctx.stroke();
      }
      ctx.beginPath();ctx.roundRect(-16,-92,32,51,12);ctx.fill();
      ctx.beginPath();ctx.arc(0,-111,13,0,2*Math.PI);ctx.fill();
      ctx.strokeStyle='#d8f0f6aa';ctx.lineWidth=2;ctx.strokeRect(-36,-135,72,135);
      ctx.fillStyle='#fff';ctx.beginPath();ctx.arc(0,0,6,0,2*Math.PI);ctx.fill();
      ctx.restore();
    }
  }
  draw(performance.now());
}
function select(id) {
  if (busy) return;
  locationId=id;
  el('chartSpot').value='0';
  active=selected=null;
  showSample(null);
  el('toggle').disabled=el('link').disabled=true;
  el('error').textContent='';
  offset=0;
  refresh();
}
function setupTotal(open){
  el('boothSetup').hidden=!open;
  el('toggleBooth').setAttribute('aria-expanded',String(open));
}
function boundaryHelp(){
  el('boundaryHelp').textContent=el('boothSource').value==='openings'?
    'Use + Add spot → Opening line once per outside segment. Check the projected lines and IN arrows. Add a new segment for any outside edge the first camera cannot see.':
    'Use Set main area on a view that sees the whole perimeter. Check its projected edges on the other cameras. If no view sees the whole booth, use opening lines.';
  el('boundariesReady').checked=false;
}
function boothView(data){
  const b=data.booth;
  el('boothTotal').hidden=!b;
  if(!b)return;
  const ready=b.enabled&&b.live.length===b.ids.length&&!b.warning;
  el('boothHealth').classList.toggle('warn',!!b.warning);
  el('boothHealth').textContent=b.enabled?
    (ready?'Counting':'Partial coverage')+' · '+b.live.length+' of '+b.ids.length+' cameras · '+
      (b.source==='primary'?'Main areas':'Opening lines')+(b.warning?' · '+b.warning:''):
    (b.entered||b.departed?'Paused · Today’s counts are saved':'Combine overlapping cameras into one estimate');
  el('boothIn').textContent=b.enabled||b.entered||b.departed?b.entered:'—';
  el('boothOut').textContent=b.enabled||b.entered||b.departed?b.departed:'—';
  el('boothDetail').textContent=b.enabled||b.merged||b.uncertain?
    [b.merged+' likely duplicates merged',b.uncertain+' uncertain groups',b.pending+' pending',b.skipped+' skipped',
     ...(b.approximate?['3-point alignment is approximate']:[]),
     ...(b.objects?['Matched by objects: people seen by two cameras are merged by sight line']:[])].join(' · '):'';
  el('toggleBooth').textContent=b.enabled?'Manage total':'Set up total';
  el('boothForm').hidden=b.enabled;
  el('pauseBooth').disabled=data.locations.some(p=>b.ids.includes(p.id)&&p.drawing);
  el('boothRunning').hidden=!b.enabled;
  const choices=el('boothChoices');
  const live=(data.alignment?.choices||[]).map(i=>data.locations.find(p=>p.id===i));
  const connected=new Set((data.alignment?.plans||[]).flatMap(p=>p.ids));
  const key=JSON.stringify(live.map(p=>[cameraLabel(p),p.id,p.run,connected.has(p.id)]));
  if(choices.dataset.key!==key){
    el('boothMessage').textContent='';
    choices.dataset.key=key;
    choices.replaceChildren();
    el('boundariesReady').checked=false;
    for(const p of live){
      const label=document.createElement('label');
      const check=document.createElement('input');
      check.type='checkbox';check.value=p.id;check.dataset.run=p.run;
      check.checked=connected.has(p.id)&&connected.size<=3;
      label.append(check,cameraLabel(p));choices.append(label);
    }
    if(live.length<2)choices.append('Start at least two cameras and finish any open drawings.');
  }
  el('enableBooth').disabled=live.length<2||!!data.alignment?.draft;
  el('matchCameras').disabled=live.length<2;
}
el('toggleBooth').onclick=()=>setupTotal(el('boothSetup').hidden);
el('goBooth').onclick=()=>{setupTotal(true);el('boothTotal').scrollIntoView({block:'center'});};
el('matchCameras').onclick=()=>showAlignment();
el('boothChoices').onchange=()=>{el('boundariesReady').checked=false;};
el('boothSource').onchange=boundaryHelp;
boundaryHelp();
el('boothForm').onsubmit=e=>{
  e.preventDefault();
  const inputs=[...el('boothChoices').querySelectorAll('input:checked')];
  align('booth-start',{ids:inputs.map(x=>Number(x.value)),runs:inputs.map(x=>Number(x.dataset.run)),
    source:el('boothSource').value,confirmed:el('boundariesReady').checked});
};
el('pauseBooth').onclick=()=>align('booth-stop');
el('boothChart').onclick=()=>{
  el('chartSpot').value='1';page=0;refresh();
  el('trend').scrollIntoView({block:'center'});
};

function fleetView(data,profile) {
  const demo=data.mode==='simulation';
  el('badge').textContent=data.devicePicker?'SAVED SETTINGS · SEPARATE FROM DEVICE LIST':demo?'DEMO · SIMULATED STATIONS':'LOCAL INPUTS';
  const totals=data.openings;
  el('openingTotals').hidden=!totals||!!data.booth?.enabled;
  if(totals) {
    el('openingNumbers').textContent=totals.entered+' in · '+totals.departed+' out';
    const live=totals.lines && totals.running===totals.lines;
    el('lineStatus').textContent=totals.running+' of '+totals.lines+' lines running'+(live?'':' · Coverage incomplete');
    el('lineStatus').classList.toggle('warn',!live);
  }
  const group=el('cards');
  const list=data.locations;
  if(group.children.length!==list.length) {
    group.replaceChildren(...list.map(p=>{
      const button=document.createElement('button');
      for (const tag of ['small','strong','span','small']) button.append(document.createElement(tag));
      return button;
    }));
  }
  list.forEach((p,i)=>{
    const button=group.children[i];
    button.onclick=()=>select(p.id);
    button.setAttribute('aria-pressed',String(locationId===p.id));
    button.className=p.online?'':'offline';
    const values=[p.device!=null?profileSource(p):p.computer+' · Cam '+p.id,p.name,(p.device!=null?p.status:p.online?'● Online · '+p.status:'○ Offline'),
                  p.entered===null?'No active session':p.entered+' in  /  '+p.departed+' out'+(p.online?'':' · stale')];
    values.forEach((v,j)=>button.children[j].textContent=v);
  });
  el('link').hidden=!demo;
  el('link').disabled=busy;
  el('link').textContent=(profile.online?'Disconnect ':'Reconnect ')+profile.computer;
  el('source').textContent=(profile.device!=null?profileSource(profile):profile.computer+' · Camera '+profile.id)+(active?' · Since '+stamp(active.started):'');
  el('hint').textContent=!profile.online?'Last known totals · Offline for '+profile.seen+' s. Commands are disabled.'
    :demo?'Simulated totals only. Disconnecting a computer pauses updates for all its cameras.'
    :'Tracker · '+profile.tracker+(profile.calibrated?' · Calibrated floor':' · Image coordinates')+
     (data.editor?' · Each camera opens its own preview window.':' · Start with --view to enable local preview windows.');
  agreementView(data.agreement || []);
  const routes=el('routes');
  routes.hidden=!data.routes.length;
  routes.replaceChildren();
  const title=document.createElement('strong');
  title.textContent='Possible transitions · since launch';
  routes.append(title);
  const name=id=>list.find(p=>p.id===id).name;
  for(const r of data.routes) {
    const line=document.createElement('p');
    line.textContent=name(r.source)+' → '+name(r.target)+'  ·  '+r.possible+' possible  /  '+r.ambiguous+
      ' ambiguous  /  '+r.unmatched+' unmatched arrivals  ·  '+(r.geometry?'Timing + position':'Timing only');
    routes.append(line);
  }
  const note=document.createElement('small');
  note.textContent='Estimates only. Matches can be wrong and never change the camera totals.'+
    (data.dropped?' Skipped events due to delay or overload.':'');
  routes.append(note);
  el('connection').textContent=demo?'Simulated computers':'Local dashboard';
  document.querySelector('footer').textContent='Local times · Sessions are saved on this computer. Closing the tab leaves the counters running.';
}
function agreementView(pairs) {
  const section=el('agreement');
  section.hidden=!pairs.length;
  const expanded=new Set(Array.from(section.querySelectorAll('details[open]'),node=>node.dataset.name));
  section.replaceChildren();
  function add(parent,tag,text) {
    const node=document.createElement(tag);
    node.textContent=text;
    parent.append(node);
    return node;
  }
  const range=s=>s.estimate===s.upper?String(s.estimate):s.estimate+'–'+s.upper;
  for (const p of pairs) {
    const block=add(section,'div','');
    const guarded=p.policy==='guarded';
    const assist=guarded || p.policy==='assist';
    add(block,'h2',p.name+' · '+p.cameras.join(' + ')+' · Shared booth estimate');
    if (assist) add(block,'p','Primary camera '+p.cameras[0]+(guarded?' · Guarded counting with camera ':' · Group assistance from camera ')+p.cameras[1]);
    add(block,'small','Cameras '+p.cameras.join(' + ')+' · '+
      (p.ready?'Comparing views':p.active?'Waiting for fresh readings':'Start both cameras to compare'));
    if (p.active) {
      const grid=add(block,'div','');
      grid.className='pairCounts';
      for (const [label,s] of [['Entering',p.enter],['Leaving',p.leave]]) {
        const cell=add(grid,'div',label);
        add(cell,'b',assist?String(s.estimate):range(s));
        add(cell,'small',s.paired+' paired · '+s.single+(assist?' primary only · ':' single view · ')+s.ambiguous+' uncertain groups');
      }
      if (guarded) {
        add(block,'p',p.added+' added from camera '+p.cameras[1]+' ('+(p.added-p.recovered)+
          ' with group support, '+p.recovered+' from sustained tracks) · '+p.held+' held out');
      } else if (assist) add(block,'p',p.added+' additional crossings estimated · '+p.held+' secondary observations held out');
      add(block,'p',p.pending+' pending · '+p.skipped+' skipped. '+
        (assist?'The second camera can miss or duplicate a person.':'Ranges show competing matches. Even a pair can be wrong.'));
    }
    if(p.history.length) {
      const history=add(block,'details','');
      history.dataset.name=JSON.stringify([p.cameras,p.area,p.name]);
      history.open=expanded.has(history.dataset.name);
      add(history,'summary','Recent shared sessions');
      for (const row of p.history) {
        const display=['guarded','assist'].includes(row.policy)?s=>s.estimate:range;
        add(history,'p',stamp(row.started)+' · '+(row.policy==='guarded'?'Guarded':row.policy==='assist'?'Assist':'Union')+
          ' · '+display(row.enter)+' in / '+display(row.leave)+' out · '+(row.enter.ambiguous+row.leave.ambiguous)+' uncertain groups · '+row.skipped+' skipped');
      }
    }
    add(block,'small',p.area?'Select Shared · '+p.cameras.join(' + ')+' · '+p.name+' in Foot traffic for this estimate.':'Individual camera totals and charts stay separate.');
  }
}
async function refresh() {
  clearTimeout(polling);
  const request=++version;
  try {
    const data=await api('/state?period='+el('period').value+'&page='+page+'&offset='+offset+'&spot='+el('chartSpot').value+(locationId===null?'':'&location='+locationId));
    if (request!==version) return;
    if(data.embedded&&!bridge){
      const warning=document.createElement('h1');
      warning.textContent='Open People Counter from the versioned Windows shortcut to see live previews.';
      document.querySelector('main').replaceChildren(warning);
      return;
    }
    if(!data.mode && data.active && locationId!==data.active.location && (locationId==null || data.native)) {
      locationId=data.active.location;
      offset=page=0;
      el('chartSpot').value='0';
      return refresh();
    }
    locationId ??= data.locations[0].id;
    const p=selected=data.locations.find(p=>p.id===locationId);
    if(data.devicePicker) {
      currentData=data;
      if(devices===null&&!scanning)scanDevices().then(()=>{if(!busy)refresh();});
      drawInventory();
    }
    const here=data.active?.location===locationId;
    active=here?data.active:null;
    const other=data.active && !here;
    el('fleet').hidden=!data.mode;
    boothView(data);
    window.studio?.update(data);
    el('desktop').hidden=!data.desktop;
    el('switch').hidden=!data.boothSwitch;
    el('switch').textContent=booths?'Single camera & demo':'Booth cameras';
    el('heading').textContent=booths?'Camera monitor':data.mode?'Station overview':data.demoScene?'Demo monitor':'Camera monitor';
    el('boothHelp').hidden=!(booths && data.boothSwitch);
    el('switch').disabled=busy || !!data.venue?.daily?.armed || !!data.active || data.locations.some(p=>p.entered!=null);
    el('single').hidden=(!!data.mode && !data.canAddCamera) || !!data.demoOnly;
    el('chooseLocation').hidden=!!data.mode;
    if(data.devicePicker&&booths)el('single').hidden=!(devices||[]).some(d=>!d.profile);
    el('renameButton').hidden=!data.canAddCamera;
    el('renameButton').disabled=!!active||!!data.schedule?.enabled;
    if(el('renameTool').dataset.feed!==String(locationId))el('renameTool').hidden=true;
    el('newLocation').textContent=data.canAddCamera?'Add camera':'Add location';
    if(data.canAddCamera && !el('add').parentElement.open) {
      let index=0;
      while(data.locations.some(p=>p.device===index)) ++index;
      el('camera').defaultValue=String(index);
      el('camera').value=String(index);
    }
    const demo=!!data.demoScene;
    const monitoring=data.native && (data.active || data.locations.some(p=>p.entered!=null)) &&
       (!data.mode || data.editor);
    document.body.classList.toggle('monitor',!!monitoring&&!bridge);
    document.body.classList.toggle('windows',!!bridge);
    el('updates').hidden=!updater||!!data.demoOnly;
    showSample(!monitoring && !other && active?.status!=='Offline' && data.demoScene);
    spotsView(data.spots,data.native);
    const areas=[...(data.spots?.items || []),...(data.agreement || []).filter(p=>p.area)
      .map(p=>({id:-p.area,name:p.cameras.join(' + ')+' · '+p.name}))];
    if(data.booth)areas.unshift({id:1,name:'Booth total · All selected cameras'});
    const graphMenu=el('chartSpot');
    graphMenu.hidden=!areas.length;
    const names=JSON.stringify(areas.map(s=>[s.id,s.name]));
    if(graphMenu.dataset.names!==names) {
      graphMenu.replaceChildren(new Option('Primary area','0'),...areas.map(s=>new Option((s.id===1?'':s.id<0?'Shared · ':'#'+s.id+' ')+s.name,s.id)));
      graphMenu.dataset.names=names;
    }
    graphMenu.value=String(data.chartSpot);
    drawTrend(data.trend);
    if(data.mode) fleetView(data,p);
    else {
      el('connection').textContent='Station online · This computer';
      const selector=el('locations');
      const labels=data.locations.map(f=>f.name+(f.camera!=null&&data.devicePicker?' · '+profileSource(f):''));
      if(selector.dataset.options!==JSON.stringify(labels)){
        selector.replaceChildren(...data.locations.map((f,i)=>new Option(labels[i],f.id)));
        selector.dataset.options=JSON.stringify(labels);
      }
      selector.value=locationId;
      el('source').textContent=active?(demo?'Demo':'Camera '+p.camera)+' · Since '+stamp(active.started):
        demo?'Sample only · Counts start with the demo':'Camera '+p.camera+' · Off';
      el('hint').textContent=other?'Stop '+data.active.name+' first.':active?
        'In the separate preview window, click a person to follow them. Drag a rectangle or press P to draw a polygon.':
        demo?'Start demo opens the interactive preview. For live video, select Local camera above and click Start camera.':
        'Start camera opens a separate live preview on this computer. Allow camera access if prompted.';
    }
    if(data.native) {
      document.querySelector('footer').textContent=data.demoOnly?'Camera-free test · This window keeps counts only until you quit.':
        'Local times · History stays on this computer. Closing the main window stops all counters.';
      if(!data.mode) {
        el('connection').textContent=data.demoOnly?'Camera-free test':demo?'Demo · Camera off':'This computer';
        if (active) el('hint').textContent='The preview stays above the controls. Click a person to follow them. Drag to replace the primary rectangle.';
        else if (data.demoOnly) el('hint').textContent='Start demo to draw multiple spots and track crossings. Cameras are disabled in this test.';
        else el('hint').textContent=demo?'Start demo to try the controls. For live video, select Local camera above and click Start camera.':
          'Start camera to see the live feed above the controls. Allow access if prompted.';
      } else if (data.editor) el('hint').textContent='Each running feed stays visible above. Select its card to edit spots or stop that camera.';
    }
    const last=data.history[0]?.result;
    const failed=!active && !offset && last?.startsWith('Failed');
    el('failure').hidden=!failed;
    if(failed) el('failure').textContent='Last session · '+last+
      (booths?' · Check the device connection and camera permissions.':'');
    el('title').textContent=p.name+(areas.length?' · Primary':'');
    if(active && active.status==='Starting') el('hint').textContent='Opening the preview. Camera access may require permission. You can stop at any time.';
    if(active && ['Offline','Stalled'].includes(active.status)) el('hint').textContent='No new frames. Check permissions and the input connection, then stop and restart the feed.';
    el('status').textContent=p.status || active?.status || (failed?'Failed':demo?'Ready':'Stopped');
    for(const key of ['entered','departed']) el(key).textContent=active?.[key] ?? '—';
    el('toggle').textContent=here?(active.status==='Stopping'?'Stopping…':'Stop'):demo?'Start demo':
      data.mode==='simulation'?'Start':data.mode==='feeds' && !booths?'Start feed':'Start camera';
    el('toggle').classList.toggle('stop',here);
    el('toggle').disabled=busy || !!other || active?.status==='Stopping' || p.online===false;
    if(data.devicePicker && !demo){
      const device=deviceFor(p);
      if(!active&&!device)el('toggle').disabled=true;
      if(!data.mode)el('source').textContent=profileSource(p);
    }
    if(bridge) {
      updateScreens(data);
      el('connection').textContent='Local monitoring';
      if(!['Stalled','Offline','Starting'].includes(active?.status))el('hint').textContent=monitoring?'Choose a preview to edit spots. Click a person to follow them, or drag to change the primary rectangle.':
        demo?'Sample scene · No camera needed.':'Cameras stay off until you start them. Video stays on this computer.';
    }
    if(!bridge&&data.native)updateNativeEditors(data);
    toolsView(data,p);
    if(data.spots?.locked) {
      el('title').textContent=p.name+' · Individual primary';
      el('hint').textContent=data.alignment?.draft?.method==='landmarks'?'Match the same details by number in both views.':'Individual totals continue separately. The shared floor plan controls both previews. Combined estimates appear below.';
    }
    el('prev').disabled=!offset;
    el('next').disabled=!data.more;
    el('empty').hidden=data.history.length>0;
    el('history').replaceChildren(...data.history.map(row=>{
      const tr=document.createElement('tr');
      const status=row.result==='Running' && p.online===false?'Last known running':row.result;
      for(const value of [stamp(row.started),stamp(row.ended),row.entered,row.departed,status]) tr.insertCell().textContent=value;
      return tr;
    }));
  } catch(error) {
    if(request!==version) return;
    showSample(null);
    el('spotControl').hidden=true;
    if(!el('boothTotal').hidden)el('boothHealth').textContent='Offline · Last known totals';
    el('connection').textContent='Station offline · Last known values';
    el('failure').hidden=false;
    // The window refuses every command once its link to the counter has ended.
    el('failure').textContent=/Counter unavailable|local counter closed/.test(error.message)?
      'This window has lost its link to the counter. Close the window and open People Counter again.':
      'Cannot refresh the local counter. Retrying… '+error.message;
    el('status').textContent='Offline';
    el('toggle').disabled=el('link').disabled=true;
    el('cards').replaceChildren();
  } finally {
    if(request===version && !busy) polling=setTimeout(refresh,active?450:1400);
  }
}
async function command(path,body) {
  if(busy) return;
  busy=true;
  clearTimeout(polling);
  ++version;
  el('toggle').disabled=el('link').disabled=true;
  el('error').textContent='';
  toolError('');
  if(path==='/start') el('status').textContent='Starting…';
  if(path==='/stop') el('status').textContent='Stopping…';
  try {
    if(path==='/start'&&currentData){
      const device=deviceFor(selected);
      if(device)body.device=device.key;
    }
    const result=await api(path,body);
    if(path==='/alignment'&&body.action.startsWith('booth-')){
      el('boothMessage').textContent='';el('boundariesReady').checked=false;setupTotal(false);
    }
    if(path==='/start-selected'){
      if(result.id.started.length)locationId=result.id.started[0];
      el('error').textContent=result.id.errors.join(' · ');
      picks.clear();
      await scanDevices();
    }
    if(path==='/locations'&&currentData)await scanDevices();
    if(path==='/profile-name')el('renameTool').hidden=true;
    if(path==='/quality') el('qualityStatus').textContent='Saved';
    if(path==='/edit' && ['add','opening'].includes(body.action)) el('spotName').value='';
    if(path==='/locations') {
      locationId=result.id;
      el('chartSpot').value='0';
      el('add').reset();
      el('add').parentElement.open=false;
    }
    offset=0;
  } catch(error) {
    if(path==='/alignment'&&body.action==='project-boundary')el('error').textContent=error.message;
    else if(path==='/alignment'&&body.action.startsWith('booth-'))el('boothMessage').textContent=error.message;
    else if(path==='/schedule' || path==='/alignment' || path==='/quality') toolError(error.message);
    else el('error').textContent=error.message;
  }
  finally { busy=false; refresh(); }
}
el('renameButton').onclick=()=>{
  el('renameTool').dataset.feed=String(locationId);
  el('renameHeading').textContent='Rename '+selected.name;
  el('profileName').value=selected.name;
  el('renameTool').hidden=false;
  el('profileName').select();
};
el('cancelRename').onclick=()=>{el('renameTool').hidden=true;};
el('renameForm').onsubmit=e=>{
  e.preventDefault();
  command('/profile-name',{id:locationId,name:el('profileName').value.trim()});
};
el('locations').onchange=e=>select(Number(e.target.value));
el('toggle').onclick=()=>active?command('/stop',{id:active.id,location:locationId}):command('/start',{id:locationId});
el('link').onclick=()=>command('/link',{location:locationId,connected:!selected.online});
el('add').onsubmit=e=>{
  e.preventDefault();
  const camera=Number(el('byName').hidden?el('camera').value:el('choice').value);
  command('/locations',{name:el('name').value,camera,device:devices?.find(d=>d.index===camera)?.key});
};
el('prev').onclick=()=>{offset=Math.max(0,offset-20); refresh();};
el('next').onclick=()=>{offset+=20; refresh();};
el('switch').onclick=()=>location.assign(booths?'/':'/?mode=booths');
el('quit').onclick=async ()=>{
  if (busy || !confirm('Stop all local counters and quit People Counter?')) return;
  busy=true;
  clearTimeout(polling);
  ++version;
  try {
    await api('/quit',{confirm:'quit'});
    showSample(null);
    const done=document.createElement('h1');
    done.textContent=bridge?'People Counter is closing.':'People Counter is closing. You can close this tab.';
    document.querySelector('main').replaceChildren(done);
  } catch(error) {
    busy=false;
    // With no counter to ask, closing the window is what ends the app.
    if(bridge&&/Counter unavailable|local counter closed/.test(error.message)){window.close();return;}
    el('error').textContent=error.message; refresh();
  }
};

function drawTrend(rows) {
  const period=Number(el('period').value);
  el('earlier').disabled=page>=365;
  el('later').disabled=page===0;
  const fmt=t=>new Date(t*1000).toLocaleDateString(undefined,{month:'short',day:'numeric',year:'numeric'});
  el('dates').textContent=fmt(rows[0][0])+' – '+fmt(rows[rows.length-1][0]);
  el('legendIn').textContent='Entering '+rows.reduce((a,b)=>a+b[1],0);
  el('legendOut').textContent='Leaving '+rows.reduce((a,b)=>a+b[2],0);
  const svg=el('graph');
  svg.replaceChildren();
  function shape(tag,attrs,text) {
    const node=document.createElementNS('http://www.w3.org/2000/svg',tag);
    for(const [k,v] of Object.entries(attrs)) node.setAttribute(k,v);
    if(text!==undefined) node.textContent=text;
    svg.append(node);
    return node;
  }
  const peak=Math.max(3,...rows.map(r=>Math.max(r[1],r[2])));
  const max=Math.ceil(peak/3)*3, width=780/rows.length;
  for(let idx=0;idx<=3;idx++){
    const y=134-idx*40;
    shape('line',{x1:48,x2:828,y1:y,y2:y,stroke:'#d5e0df'});
    shape('text',{x:40,y:y+4,'text-anchor':'end'},max*idx/3);
  }
  el('intervals').replaceChildren(...rows.map(([t,inc,out],i)=>{
    const x=48+(i+.5)*width;
    const date=new Date(t*1000);
    const label=period===1440?date.toLocaleDateString(undefined,{month:'short',day:'numeric'}):
      date.toLocaleTimeString(undefined,{hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
    [inc,out].forEach((value,j)=>{
      const h=120*value/max;
      shape('rect',{x:x+(j===0?-.33:.025)*width,y:134-h,width:.3*width,height:h,rx:2,
                    fill:j===0?'#345dea':'#0c9b89'});
    });
    if(i%2===0 || period===1440) shape('text',{x,y:154,'text-anchor':'middle'},label);
    const target=shape('rect',{x:x-width/2,y:0,width,height:135,fill:'transparent'});
    const tip=document.createElementNS('http://www.w3.org/2000/svg','title');
    tip.textContent=stamp(t)+' · '+inc+' in, '+out+' out';
    target.append(tip);
    const tr=document.createElement('tr');
    for(const v of [stamp(t),inc,out]) tr.insertCell().textContent=v;
    return tr;
  }));
}
el('period').onchange=()=>{page=0;refresh();};
el('chartSpot').onchange=()=>{page=0;refresh();};
el('earlier').onclick=()=>{page=Math.min(365,page+1);refresh();};
el('later').onclick=()=>{page=Math.max(0,page-1);refresh();};

// Tools share the current station selection. Preserve unsaved form input while polling.
let wizard=null, planPoints=[], schedule=null, hoursKey='', reportData=null, toolsLocation=null;
const tools=['quality','align','hours','report'];
function openTool(name) {
  for(const key of tools) {
    el(key+'Tool').hidden=key!==name;
    el(key+'Button').setAttribute('aria-expanded',String(key===name));
  }
  el('toolError').textContent='';
}
for(const key of tools) el(key+'Button').onclick=()=>openTool(el(key+'Tool').hidden?key:null);
function toolError(msg) {
  el('toolError').textContent=msg;
  if(msg) el('toolError').scrollIntoView({block:'nearest'});
}
function align(action,fields={}) {
  if(wizard) command('/alignment',{action,revision:wizard.revision,...fields});
}
function cameraLabel(p){
  if(!p)return 'Missing camera';
  const d=deviceFor(p);
  if(d)return d.name+' · #'+d.index+' — '+p.name;
  if(p.deviceName)return p.deviceName+' — '+p.name;
  return p.name+(p.device!=null?' · #'+p.device:'');
}
function chooseLivePair(a,locations){
  const live=a.choices.map(i=>locations.find(p=>p.id===i))
    .filter(p=>p?.run&&p.status==='Counting'&&p.online!==false&&!p.drawing);
  const options=live.map(p=>[String(p.id),cameraLabel(p),p.run]);
  const menus=[el('viewA'),el('viewB')];
  const previous=menus.map(m=>m.value);
  const saved=(a.plans||[]).map(p=>p.ids.map(String));
  const used=(x,y)=>saved.some(pair=>pair.includes(x)&&pair.includes(y));
  const fingerprint=JSON.stringify([options,saved]);
  const ids=options.map(([id])=>id);
  if(menus[0].dataset.choices!==fingerprint){
    let first=ids.includes(previous[0])?previous[0]:ids.find(i=>i!==previous[1])||ids[0];
    let second=ids.includes(previous[1])&&previous[1]!==first?previous[1]:ids.find(i=>i!==first);
    if(used(first,second)){
      const free=ids.find(x=>ids.some(y=>y!==x&&!used(x,y)));
      if(free){first=free;second=ids.find(y=>y!==first&&!used(first,y));}
    }
    menus.forEach((menu,index)=>{
      menu.replaceChildren(...options.map(([id,label])=>new Option(label,id)));
      if(!ids.length||index>=ids.length)menu.add(new Option('Waiting for a live camera',''));
      menu.value=(index?second:first)||'';
      menu.disabled=ids.length<2;
    });
    menus[0].dataset.choices=fingerprint;
  }
  function sync(){
    const duplicate=used(menus[0].value,menus[1].value);
    const ready=menus.every(m=>ids.includes(m.value))&&menus[0].value!==menus[1].value&&!duplicate;
    for(const id of ['scanPair','manualPair','pointsPair','walkPair'])el(id).disabled=!ready;
    const drawing=locations.filter(p=>p.run&&p.drawing);
    el('readyPair').textContent=duplicate?'Already paired. Select the saved pair above or choose a different camera.':ready?'Both views are ready.':
      drawing.length?'Save or cancel the open spot drawing on '+drawing.map(cameraLabel).join(', ')+'.':
      ids.length===1?'One camera is ready. Start another camera and wait for both feeds to be counting.':
      'Start two cameras. Only running, editable views with fresh video appear here.';
  }
  menus.forEach((menu,index)=>{
    menu.onchange=()=>{
      const other=menus[1-index];
      if(menu.value===other.value)other.value=ids.find(i=>i!==menu.value)||'';
      sync();
    };
  });
  sync();
  el('beginPair').onsubmit=e=>{
    e.preventDefault();
    const pair=menus.map(m=>live.find(p=>String(p.id)===m.value));
    if(pair.some(p=>!p)||pair[0]===pair[1])return;
    if(used(...menus.map(m=>m.value)))return;
    const choice=e.submitter===el('scanPair')?{automatic:true}:e.submitter===el('walkPair')?{method:'walk'}:
      e.submitter===el('pointsPair')?{method:'landmarks'}:{assist:el('cornerAssist').checked};
    align('begin',{ids:pair.map(p=>p.id),runs:pair.map(p=>p.run),...choice});
  };
}
function showAlignment(){
  openTool('align');
  el('alignTool').scrollIntoView({block:'nearest'});
}
el('quickAlign').onclick=showAlignment;
function floorGuide(draft){
  const [a,b]=draft.counts;
  if(draft.method==='landmarks'){
    if(draft.fit&&draft.fit.model==='Objects'){
      const left=draft.fit.left||[];
      return draft.fit.matches+' points matched by objects. Largest gap '+draft.fit.error+' px. '+
        (left.length?(left.length===1?'Point '+left[0]+' does':'Points '+left.slice(0,-1).join(', ')+' and '+left[left.length-1]+' do')+
          ' not line up and will be left out. ':'')+
        (draft.fit.error>13?'This match is loose. More points will steady it. ':'')+
        (draft.testing?'Click any detail in either preview. It must sit on the line drawn in the other view.':
        'Add more points for a steadier match, or choose Test a detail to check it.')+
        ' Confirm each number marks the same detail before saving.';
    }
    if(draft.fit){
      const count=draft.fit.matches;
      return count+' points matched. '+(count===3?'Approximate alignment. Add one or two more for different camera angles.':
        count===4?'Perspective alignment. Add a fifth point to check consistency.':
        'Maximum fit error '+draft.fit.error+' px. Click a different detail in either preview to test the mapping.')+
        ' Confirm each number refers to the same spot before saving.';
    }
    const next='Click point '+(Math.min(a,b)+1)+(a===b?' in each preview.':a<b?' in the primary preview.':' in the second preview.');
    if(draft.issue)return draft.issue.startsWith('These details sit at different depths')?'Keep going. '+next:
      draft.issue.includes('Click one more')&&Math.max(a,b)<16?'Nothing has to be undone. '+next:
      'Undo the incorrect mark and try again.';
    return 'Click point '+(Math.min(a,b)+1)+(a===b?' in each preview. ':a<b?' in the primary preview. ':' in the second preview. ')+
      'Match the same detail on any fixed object in both views. The numbers pair the views. Use 8 or more when the details are at different depths.';
  }
  if(draft.method==='points'){
    const n=Math.min(a,b);
    if(n===5)return draft.fit?'Point 5 agrees within '+draft.fit.error+' preview pixels. Check the outlines before saving.':
      'Check the order of points 1–4 and the position of point 5. Undo on the affected camera.';
    return 'Click point '+(n+1)+(a===b?' in both previews. ':a<b?' in the primary preview. ':' in the second preview. ')+
      (n===4?'Use the same off-center detail inside the outline, away from its edges.':
      'Go around the shared floor in order. Each number must mark the same physical spot in both views.');
  }
  if(draft.method==='walk'){
    if(draft.walking)return 'One person should walk a wide loop and cross the middle. Keep feet visible in both views. Aim for at least 24 matched positions. Avoid straight lines and groups.';
    if(!draft.fit)return 'Try a clearer walk or use Match points. No alignment was saved.';
    return draft.fit.matches+' supporting positions · '+draft.fit.tested+' test positions · '+draft.fit.error+
      ' px median test error. Click inside either outline to check the same point in both views before saving.';
  }
  if(draft.automatic){
    if(!draft.fit)return draft.hints[0].startsWith('No reliable')||draft.hints[0].includes('timed out')?
      'Try again with fewer people in view, or mark a smaller shared rectangle manually.':
      'Comparing the two views on this computer. Keep the cameras still.';
    return draft.fit.matches+' matching details · '+draft.fit.error+' px median fit error. '+
      'Click a floor detail inside either outline. Check the dot lands on the same detail in both views. '+
      'Reject walls, furniture or mismatched points. Only the outlined patch will have shared counts.';
  }
  if(a===4&&b===4)return 'Check that each letter identifies the same corner in both previews. Enter the measured width and depth below.';
  const point='ABCD'[Math.min(a,b)];
  if(a!==b)return 'Click '+point+' in the '+(a<b?'primary':'second')+' preview. Match the physical point labeled '+point+' in the other view.';
  return 'Click '+point+' in both previews. '+['Choose a floor corner visible to both cameras.',
    'Follow the width from A to B.','Turn at B and follow the depth to C.','Complete the rectangle.'][a];
}
function alignmentView(a,locations) {
  const changed=a?.revision!==wizard?.revision;
  wizard=a;
  el('alignButton').hidden=!a;
  el('quickAlign').hidden=!a||(!a.plan&&!a.draft&&!locations.some(p=>p.run));
  if(!a) return;
  const modeTitle={landmarks:'Match points',walk:a.draft?.walking?'Walking path':'Review walk',points:'Match 5 points',features:'Review scan'};
  el('alignButton').textContent=a.draft?(modeTitle[a.draft.method]||'Mark corners'):a.plan?.landmarks?'Camera pairs':a.plan?'Shared floor plan':'Align cameras';
  el('quickAlign').textContent=el('alignButton').textContent;
  el('step').textContent=a.draft?(a.draft.automatic?'2 of 3 · Scan both views':'2 of 3 · Mark both views'):a.plan?.landmarks?'3 of 3 · Points saved':a.plan?'3 of 3 · Shared spots':'1 of 3 · Choose two views';
  el('alignWarning').textContent=a.warning;
  el('alignWarning').classList.remove('progress');
  el('choosePair').hidden=!!(a.plan||a.draft);
  el('markPair').hidden=!a.draft;
  el('planPair').hidden=!a.plan;
  const profile=id=>locations.find(p=>p.id===id);
  const label=id=>cameraLabel(profile(id));
  const plans=a.plans||[];
  el('pairTools').hidden=!plans.length||!!a.draft;
  el('newPair').hidden=!a.plan;
  const list=el('pairList');
  const items=plans.map(p=>[p.key,p.ids.map(label).join('  +  ')+' · '+(p.warning?'Check setup':p.active?'Active':'Waiting')]);
  if(!a.selected)items.unshift([0,'Choose a new pair']);
  const key=JSON.stringify(items);
  if(list.dataset.choices!==key){
    list.replaceChildren(...items.map(([id,title])=>new Option(title,String(id))));
    list.dataset.choices=key;
  }
  list.value=String(a.selected||0);
  if(a.draft) {
    const loose=a.draft.method==='landmarks',scan=a.draft.automatic,numbered=loose||a.draft.method==='points',walking=a.draft.method==='walk';
    const relative=scan||numbered,limit=numbered?5:4,letters=numbered?'12345':'ABCD';
    if(numbered)el('step').textContent=loose?'2 of 3 · Match points':'2 of 3 · Match 3–5 points';
    if(walking)el('step').textContent='2 of 3 · Walking path';
    if(changed){
      openTool('align');
      el('floorVerified').checked=false;
      if(bridge&&!scan)el('screens').scrollIntoView({block:'start'});
    }
    el('switchManual').hidden=el('switchPoints').hidden=!scan;
    const objects=loose&&a.draft.fit?.model==='Objects';
    el('testPair').hidden=!(objects||loose&&a.draft.testing);
    el('testPair').textContent=a.draft.testing?'Add more points':'Test a detail';
    el('switchWalk').hidden=!scan||walking;
    el('retryScan').hidden=!scan||!!a.draft.walking;
    el('retryScan').textContent=walking?'Walk again':'Scan again';
    el('finishWalk').hidden=!a.draft.walking;
    el('inspectPair').hidden=!bridge||!relative||!a.draft.fit;
    el('confirmOverlap').hidden=!relative||!a.draft.fit;
    const fingerprint=JSON.stringify([a.revision,a.draft.counts]);
    if(!a.draft.fit||el('floorVerified').dataset.check!==fingerprint)el('floorVerified').checked=false;
    el('floorVerified').dataset.check=fingerprint;
    el('verifyText').textContent=loose?'Each number marks the same detail in both views':'Both outlines match the same floor area';
    el('widthLabel').hidden=el('depthLabel').hidden=relative;
    el('width').disabled=el('depth').disabled=relative;
    el('applyPair').textContent=loose?'Save point matches':relative?'Use shared overlap':'Save alignment';
    el('pairGuide').textContent=floorGuide(a.draft);
    const shown=loose?Math.max(5,Math.min(16,Math.max(...a.draft.counts)+1)):0;
    const next=scan?'':loose?String(Math.min(...a.draft.counts)+1):letters[Math.min(...a.draft.counts)];
    const diagram=document.querySelector('.corners');
    diagram.classList.toggle('matches',loose);
    if(diagram.dataset.mode!==(loose?'free'+shown:letters)){
      diagram.dataset.mode=loose?'free'+shown:letters;
      diagram.setAttribute('aria-label',loose?'Individual matching point numbers':numbered?'Points 1 to 4 around the outside and 5 inside':'Corners A to D');
      diagram.replaceChildren(...(loose?Array.from({length:shown},(_,i)=>i):numbered?[0,1,3,2,4]:[0,1,3,2]).map(i=>{
        const tag=document.createElement('span');tag.textContent=loose?String(i+1):letters[i];
        if(!loose&&i===4)tag.className='middle';
        return tag;
      }));
    }
    for(const letter of diagram.children){
      letter.classList.toggle('current',letter.textContent===next);
      letter.classList.toggle('matched',loose&&Number(letter.textContent)<=Math.min(...a.draft.counts));
    }
    // More points are required, not optional, until the views agree.
    const more=/^These details sit at different depths|Click one more/.test(a.draft.issue||'');
    for(const [i,side] of ['A','B'].entries()) {
      const n=a.draft.counts[i];
      el('count'+side).textContent=label(a.draft.ids[i])+' · '+(scan?a.draft.hints[i]:loose?n+' marked'+(n<3||more&&n<16?' · Click '+(n+1):n<16&&a.draft.fit?' · More optional':''):n+'/'+limit+(n<limit?' · Click '+letters[n]:' · Ready'));
      el('back'+side).hidden=scan;
      el('back'+side).disabled=!n;
    }
    const ready=a.draft.ids.every(id=>a.choices.includes(id));
    if(!ready)el('alignWarning').textContent='Both views must be live to save. Wait for the cameras or cancel.';
    else if(a.draft.issue)el('alignWarning').textContent=a.draft.issue;
    // Counting up to eight details is progress, not a fault.
    el('alignWarning').classList.toggle('progress',ready&&(a.draft.issue||'').startsWith('These details sit at different depths'));
    const incomplete=!ready||!!a.draft.issue||(loose?!a.draft.fit:a.draft.counts.some(n=>n!==limit));
    const allow=()=>{el('applyPair').disabled=incomplete||(relative&&(!a.draft.fit||!el('floorVerified').checked));};
    el('floorVerified').onchange=allow;
    allow();
  } else if(a.plan) {
    el('pointPlan').hidden=!a.plan.landmarks;
    el('areaPlan').hidden=!!a.plan.landmarks;
    if(a.plan.landmarks){
      el('pointNote').textContent=a.plan.objects?
        'Matched by objects. Draw each camera’s own boundary under its preview. Drawings cannot be copied between these views. Set up total uses this match to count a person seen by both cameras once.':
        'Draw once on the clearest view. When you save, matched cameras show the edges they can see. Use Linked boundaries under a preview to project an existing area or stop projecting it.';
      el('planInfo').textContent=a.plan.ids.map(label).join(' + ')+' · '+a.plan.fit.matches+' matches · '+a.plan.fit.model+
        (a.plan.fit.matches===3?' (approximate)':'');
      return;
    }
    el('planInfo').textContent=a.plan.ids.map(label).join(' + ')+' · '+(a.plan.relative?'Shared overlap · Relative scale · ':a.plan.width+' × '+a.plan.depth+' cm · ')+
      (a.active?'Showing this camera’s counts on each preview. See shared estimates below.':'Start both cameras to project this plan.');
    if(changed) {
      planPoints=[];
      el('areaName').value='';
      drawPlan();
      el('planList').replaceChildren(...a.plan.areas.map((area,i)=>{
        const row=document.createElement('div'), name=document.createElement('span');
        name.textContent=(i+1)+' · '+area.name;
        row.append(name);
        if(i) {
          const remove=document.createElement('button');
          remove.textContent='Remove';
          remove.onclick=()=>{if(confirm('Remove '+area.name+' from both views? History will stay saved.')) align('remove',{index:i});};
          row.append(remove);
        }
        return row;
      }));
    }
  } else {
    chooseLivePair(a,locations);
  }
}
for(const [i,side] of ['A','B'].entries()) el('back'+side).onclick=()=>align('undo',{camera:wizard.draft.ids[i]});
el('newPair').onclick=()=>align('choose',{key:0});
el('reusePoints').onclick=()=>{
  if(confirm('Keep this camera alignment as four matching points? This retires the shared area counters for this pair and unlocks the individual boundaries. Previous counts stay in history.'))
    align('reuse',{confirmed:true});
};
el('pairList').onchange=e=>align('choose',{key:Number(e.target.value)});
el('finishWalk').onclick=()=>align('finish-walk');
el('switchWalk').onclick=()=>align('walk');
el('switchPoints').onclick=()=>align('landmarks');
el('testPair').onclick=()=>align('test',{enabled:!wizard.draft.testing});
el('cancelPair').onclick=()=>align('cancel');
el('inspectPair').onclick=()=>el('screens').scrollIntoView({block:'start'});
el('switchManual').onclick=()=>align('manual');
el('retryScan').onclick=()=>align('retry');
el('dimensions').onsubmit=e=>{
  e.preventDefault();
  align('apply',wizard.draft.method==='landmarks'?{confirmed:el('floorVerified').checked,count:wizard.draft.fit?.matches}:wizard.draft.automatic||wizard.draft.method==='points'?{confirmed:el('floorVerified').checked}:
    {width:Number(el('width').value),depth:Number(el('depth').value)});
};
el('unlink').onclick=()=>{
  if(confirm('Remove this alignment and its shared spots? Individual areas and saved counts will remain.')) align('unlink');
};
el('areaForm').onsubmit=e=>{
  e.preventDefault();
  align('add',{name:el('areaName').value.trim(),vertices:planPoints});
};
function drawPlan() {
  const svg=el('floorPlan');
  const {width:w,depth:h,areas}=wizard.plan;
  const unit=Math.max(w,h)/450;
  svg.setAttribute('viewBox',[-25*unit,-25*unit,w+50*unit,h+50*unit].join(' '));
  svg.replaceChildren();
  function add(tag,attributes,txt) {
    const shape=document.createElementNS('http://www.w3.org/2000/svg',tag);
    for(const [k,v] of Object.entries(attributes)) shape.setAttribute(k,v);
    if(txt) shape.textContent=txt;
    svg.append(shape);
  }
  function label(x,y,txt,fill='#fff') {
    add('text',{x,y,fill,'font-size':14*unit,'font-weight':650,'text-anchor':'middle'},txt);
  }
  for(let i=1;i<10;i++) {
    add('path',{d:'M0 '+i*h/10+'H'+w+' M'+i*w/10+' 0V'+h,stroke:'#284650','stroke-width':unit});
  }
  areas.forEach(({vertices},i)=>{
    const color=i?['#50bcff','#ffbd78','#e578e8','#cde872','#ff7d9f'][(i-1)%5]:'#63e1bc';
    add('polygon',{points:vertices.join(' '),stroke:color,fill:color,'fill-opacity':i?.17:.06,'stroke-width':unit*2});
    if(i) label(vertices[0][0]+8*unit,vertices[0][1]+14*unit,String(i+1),color);
  });
  const refs=wizard.plan.relative?['A/1','B/2','C/3','D/4']:['A','B','C','D'];
  label(0,-7*unit,refs[0]);label(w,-7*unit,refs[1]);label(w,h+17*unit,refs[2]);label(0,h+17*unit,refs[3]);
  add('polyline',{points:planPoints.join(' '),fill:'none',stroke:'#fff','stroke-width':unit*2});
  if(planPoints.length>=3) add('polyline',{points:[planPoints[0],planPoints.at(-1)].join(' '),
    stroke:'#fff','stroke-dasharray':4*unit,'stroke-width':unit*1.5});
  for(const [cx,cy] of planPoints) add('circle',{cx,cy,r:4*unit,fill:'#fff'});
  el('cornerCount').textContent=planPoints.length+' corners';
  el('undoPlan').disabled=el('resetPlan').disabled=!planPoints.length;
  el('savePlan').disabled=planPoints.length<3;
}
el('floorPlan').onclick=e=>{
  if(busy || !wizard?.plan || planPoints.length>=64) return;
  const svg=el('floorPlan'),point=svg.createSVGPoint();
  point.x=e.clientX;point.y=e.clientY;
  const {x,y}=point.matrixTransform(svg.getScreenCTM().inverse());
  if(x<0 || y<0 || x>wizard.plan.width || y>wizard.plan.depth) return;
  planPoints.push([Math.round(x),Math.round(y)]);
  drawPlan();
};
el('undoPlan').onclick=()=>{planPoints.pop();drawPlan();};
el('resetPlan').onclick=()=>{planPoints=[];drawPlan();};

const week=['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'].map(day=>{
  const row=document.createElement('div'),label=document.createElement('label');
  const check=document.createElement('input');
  check.type='checkbox';
  label.append(check,day);
  row.append(label);
  const times=['start','end'].map(kind=>{
    const input=document.createElement('input');
    input.type='time';
    input.required=true;
    input.setAttribute('aria-label',day+' '+kind);
    row.append(input);
    return input;
  });
  check.onchange=()=>times.forEach(input=>input.disabled=!check.checked);
  el('week').append(row);
  return {check,times};
});
function hours() {
  return {days:week.map(({check,times})=>check.checked?times.map(t=>t.value):null),
          first:el('firstDay').value,last:el('lastDay').value};
}
el('copyHours').onclick=()=>{
  const first=week.find(d=>d.check.checked);
  if(first) for(const day of week) if(day.check.checked) day.times.forEach((t,i)=>t.value=first.times[i].value);
};
el('hoursForm').onsubmit=e=>{
  e.preventDefault();
  command('/schedule',{action:'save',location:locationId,...hours()});
};
el('armHours').onclick=()=>{
  if(!schedule) return;
  if(schedule.enabled) {
    if(confirm('Disable this schedule and stop its scheduled session?')) command('/schedule',{action:'disable',location:locationId});
  } else if(confirm('Enable saved hours for '+selected.name+' until you quit? If the current time is in range, the session will start now.')) {
    command('/schedule',{action:'enable',location:locationId,...hours()});
  }
};
function hoursView(s,profile) {
  schedule=s;
  el('hoursButton').hidden=!s;
  if(!s) return;
  const key=JSON.stringify([profile.id,s.plan]);
  if(hoursKey!==key){
    hoursKey=key;
    el('firstDay').value=s.plan?.first || '';
    el('lastDay').value=s.plan?.last || '';
    week.forEach(({check,times},i)=>{
      const window=s.plan?.days[i];
      check.checked=s.plan?!!window:i<5;
      check.onchange();
      times[0].value=window?.[0]||'09:00';
      times[1].value=window?.[1]||'17:00';
    });
  }
  el('hoursTitle').textContent='Schedule · '+profile.name;
  el('localClock').textContent=s.local;
  el('hoursEditor').disabled=s.enabled;
  el('storeHours').hidden=s.enabled;
  el('armHours').textContent=s.enabled?'Disable schedule':'Enable schedule';
  el('armHours').disabled=!s.enabled && (!s.plan || !!active);
  el('hoursStatus').textContent=s.enabled?s.status:s.plan?'Hours saved · Off. Enable while stopped to run automatically.':'Choose days and times, then save and enable.';
  el('scheduleBadge').textContent=s.enabled?s.status:s.enabledIds.length?'Scheduled · '+s.enabledIds.map(i=>'#'+i).join(', '):'';
  if(!active && (s.enabled || (el('fleet').hidden && s.enabledIds.length))) {
    el('toggle').disabled=true;
    el('toggle').textContent='Scheduled';
  }
  if(s.enabledIds.length) el('switch').disabled=true;
}
function clearReport() {
  reportData=null;
  el('prepared').hidden=true;
  el('reportText').value='';
  el('reportStatus').textContent='';
}
el('reportForm').oninput=clearReport;
el('reportForm').onsubmit=async e=>{
  e.preventDefault();
  clearReport();
  const id=locationId;
  const form=()=>({location:el('scope').value==='one'?locationId:0,period:Number(el('granularity').value),
    first:el('rangeStart').value,last:el('rangeEnd').value,format:el('fileType').value});
  const request=form();
  try {
    const result=(await api('/report',request)).id;
    if(locationId!==id || JSON.stringify(form())!==JSON.stringify(request)) return;
    reportData=result;
    el('prepared').hidden=false;
    el('rowCount').textContent=result.count+' rows · Snapshot '+new Date().toLocaleTimeString();
    el('reportText').value=result.content;
    el('reportStatus').textContent=result.count?'':'No records for this selection.';
  } catch(err){el('reportStatus').textContent=err.message;}
};
el('clipboard').onclick=async()=>{
  if(!reportData) return;
  try {
    await navigator.clipboard.writeText(reportData.content);
    el('reportStatus').textContent='Copied. Paste it into a spreadsheet or message.';
  } catch {
    el('reportText').focus();
    el('reportText').select();
    el('reportStatus').textContent='Report selected. Press Ctrl+C or Command+C to copy.';
  }
};
el('download').onclick=async()=>{
  if(!reportData) return;
  const {content,format}=reportData;
  const native=bridge?{postMessage:bridge.save}:window.webkit?.messageHandlers?.saveCounts;
  if(native) {
    try {
      const done=await native.postMessage({content,format});
      el('reportStatus').textContent=done?'Report saved.':'Save cancelled.';
    } catch {el('reportStatus').textContent='Could not save. Try another folder or copy the report.';}
    return;
  }
  const url=URL.createObjectURL(new Blob([content],{type:format==='csv'?'text/csv;charset=utf-8':'application/json'}));
  const a=document.createElement('a');
  a.href=url;
  a.download='people-counts-'+new Date().toISOString().slice(0,10)+'.'+format;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),30000);
  el('reportStatus').textContent='Download requested. Check your browser’s downloads.';
};
const sizes={'4k':[3840,2160],'1080p':[1920,1080]};
const analysisNames={standard:'Standard',detail:'Enhanced',native:'Full pixel scan'};
let qualityKey='';
function explainQuality() {
  const value=el('analysisMode').value;
  el('qualityTip').textContent={
    standard:'Uses the full view at the detector’s usual input size. Choose Enhanced to use extra source detail.',
    detail:'Looks at four overlapping sections of the original feed as well as the whole view. Try this first for groups at a distance.',
    native:'Scans overlapping 544 × 320 sections at source resolution. At 4K this can take over half a second per frame on a CPU. Low frame rates can miss crossings.'
  }[value];
}
el('qualityForm').oninput=e=>{
  if(e.target===el('captureSize') && el('captureSize').value==='4k' && el('analysisMode').value==='standard') {
    el('analysisMode').value='detail';
  }
  explainQuality();
  el('qualityStatus').textContent='Unsaved changes';
};
el('qualityForm').onsubmit=e=>{
  e.preventDefault();
  command('/quality',{location:locationId,capture:el('captureSize').value,analysis:el('analysisMode').value});
};
function qualityView(q,profile,schedule) {
  const open=el('qualityTool');
  el('qualityButton').hidden=!q;
  el('qualityReadout').hidden=!q || !active;
  if(!q) {
    if(!open.hidden) openTool(null);
    qualityKey='';
    return;
  }
  const key=JSON.stringify([profile.id,q.capture,q.analysis]);
  if(qualityKey!==key) {
    el('qualityStatus').textContent=qualityKey && JSON.parse(qualityKey)[0]===profile.id?'Saved':'';
    qualityKey=key;
    el('captureSize').value=q.capture;
    el('analysisMode').value=q.analysis;
    explainQuality();
  }
  el('qualityTitle').textContent='Camera quality · '+profile.name;
  el('qualityButton').textContent='Camera quality'+(q.capture==='4k'?' · 4K requested':'');
  el('resolutionField').hidden=!q.device;
  const locked=!!active || !!schedule?.enabled;
  for(const name of ['captureSize','analysisMode','applyQuality']) el(name).disabled=locked;
  el('qualityInfo').textContent=locked?'Stop this feed and disable its schedule to change quality.':
    q.device?'Use a resolution supported by your device. The camera may deliver a different size.':'Video files and streams use their original resolution.';
  if(!active) return;
  const node=el('qualityReadout'),actual=q.actual;
  if(!actual) {
    node.textContent='Waiting for a decoded frame…';
    return;
  }
  const {width,height,fps}=actual;
  const wanted=sizes[q.capture];
  const different=wanted && (width!==wanted[0] || height!==wanted[1]);
  const slow=fps!=null && fps<10;
  const stale=['Offline','Stalled','Stopping'].includes(active.status);
  node.classList.toggle('warn',!!different || slow || stale);
  node.textContent=(stale?'Last reading · ':'')+'Received '+width+' × '+height+' · '+analysisNames[q.analysis]+
    (fps==null?' · Measuring speed…':' · '+fps+' processed fps')+
    (different?' · Requested '+wanted.join(' × ')+' unavailable.':'')+
    (slow?' · Slow analysis can miss crossings. Try a faster detail setting.':'');
}
function toolsView(data,profile) {
  if(toolsLocation!==profile.id) {
    toolsLocation=profile.id;
    clearReport();
    el('scope').options[0].textContent=profile.name;
    el('scope').options[1].disabled=!!data.demoOnly;
  }
  qualityView(data.quality,profile,data.schedule);
  hoursView(data.schedule,profile);
  if(data.venue?.daily?.armed){
    el('armHours').disabled=true;
    el('hoursStatus').textContent='Daily startup controls these cameras. Use Events to change the saved schedule.';
    el('toggle').textContent=active?'Stop booth for today':'Daily startup enabled';
    if(!active)el('toggle').disabled=true;
    el('applyQuality').disabled=true;
  }
  alignmentView(data.alignment,data.locations);
}

// OS metadata is independent of saved booth profiles. A scan never starts a stream.
let currentData=null,devices=null,scanning=false,inventoryKey='',scanError='',driverReport=null;
const picks=new Set();
function deviceFor(profile){
  if(!profile||!devices)return null;
  return devices.find(d=>booths?(profile.deviceKey?d.key===profile.deviceKey:d.profile===profile.id):
    d.index===profile.camera);
}
function profileSource(p){
  const d=deviceFor(p);
  if(d)return d.name+' · #'+d.index;
  if(p.deviceName)return p.deviceName+(p.run?' · #'+p.device:' · Disconnected');
  return 'Device '+(p.device??p.camera)+(devices?' · Unavailable':'');
}
async function scanDevices(){
  if(scanning)return;
  scanning=true;scanError='';
  drawInventory();
  try{
    const result=await api('/devices');
    devices=result.devices;driverReport=result.report;
    el('cameraCheck').hidden=!driverReport;
    if(driverReport){
      const checks=driverReport.checks.map(c=>c.name+' · '+(c.count??'Scan failed'));
      el('cameraSummary').textContent=checks.join('     ');
      const unavailable=driverReport.unavailable;
      el('cameraTrouble').textContent=unavailable.length?
        'Reported without a matching capture input — '+unavailable.join(', '):
        'One camera can appear in both capture lists. The picker combines matching device IDs.';
    }
  }catch(err){devices=[];driverReport=null;el('cameraCheck').hidden=true;scanError=err.message;}
  finally{
    scanning=false;
    for(const key of picks)if(!devices.some(d=>d.key===key))picks.delete(key);
    inventoryKey='';
    drawInventory();
  }
}
function drawInventory(){
  if(!currentData)return;
  const list=devices||[];
  const feeds=currentData.locations;
  const profile=d=>feeds.find(p=>p.id===d.profile);
  const running=feeds.filter(p=>p.run!=null);
  const available=list.filter(d=>!profile(d)?.run);
  for(const key of picks)if(!available.some(d=>d.key===key))picks.delete(key);
  el('picker').hidden=!booths;
  el('batch').hidden=false;
  el('startGroup').hidden=!booths;
  el('session').classList.toggle('choosing',booths&&!!picks.size&&!running.length);
  el('boothHelp').textContent=running.length?running.length+' running · Select a preview or profile to manage it.':
    'Select one or more connected cameras to monitor together.';
  el('stopGroup').hidden=!booths||!running.length;
  el('refreshDevices').disabled=scanning||busy;
  el('startGroup').disabled=!!currentData?.venue?.daily?.armed||busy||scanning||!picks.size||picks.size>8;
  el('startGroup').querySelector('span').textContent=picks.size?'Start selected ('+picks.size+')':'Start selected';
  el('pickAll').disabled=busy||scanning||!available.length;
  el('pickAll').textContent=available.length&&picks.size===available.length?'Clear selection':'Select all';
  el('deviceCount').textContent=scanning?'…':list.length;
  el('deviceNotice').textContent=scanning?'Looking for video devices…':scanError||
    (driverReport?.unavailable.length?'Additional Windows devices have no matching video input. Open Camera diagnostics.':
      driverReport?.checks.some(c=>c.count==null)?'A Windows device check failed. Open Camera diagnostics.':
      !list.length?'No cameras found. Connect a camera and choose Refresh.':list.length>8?'Select up to eight cameras.':'');
  const key=JSON.stringify([devices,scanning,feeds.map(p=>[p.id,p.name,p.status,p.run]),Array.from(picks)]);
  if(inventoryKey===key)return;
  inventoryKey=key;
  el('byName').hidden=false;
  el('byIndex').hidden=true;
  const choices=list.filter(d=>!booths||!d.profile);
  const prev=el('choice').value;
  el('choice').replaceChildren(...choices.map(d=>new Option(d.name+' · #'+d.index,d.index)));
  if(choices.some(d=>String(d.index)===prev))el('choice').value=prev;
  el('choice').required=true;
  el('add').querySelector('button').disabled=!choices.length;
  if(!booths)return;
  const focused=document.activeElement?.dataset.device;
  el('deviceList').replaceChildren(...list.map(d=>{
    const saved=profile(d);
    const card=document.createElement('label');
    const box=document.createElement('input');
    box.type='checkbox';box.checked=picks.has(d.key)||!!saved?.run;box.disabled=!!saved?.run||scanning;
    box.dataset.device=d.key;
    const name=document.createElement('strong'),line=document.createElement('span');
    name.textContent=d.name;
    line.textContent='#'+d.index+' · '+(saved?saved.name:'New camera')+(saved?.run?' · '+saved.status:'');
    card.classList.toggle('picked',box.checked&&!saved?.run);
    card.classList.toggle('streaming',!!saved?.run);
    const icon=document.createElementNS('http://www.w3.org/2000/svg','svg');
    const use=document.createElementNS(icon.namespaceURI,'use');
    use.setAttribute('href','#vid');icon.append(use);
    const text=document.createElement('div');text.append(name);
    if(d.backend){
      const info=document.createElement('small');
      info.textContent=(d.modelInfo?d.modelInfo+' · ':'')+(d.backend==='msmf'?'Media Foundation':'DirectShow')+' '+d.captureIndex;
      text.append(info);
    }
    text.append(line);
    card.append(icon,text,box);
    box.onchange=()=>{
      if(box.checked)picks.add(d.key);else picks.delete(d.key);
      drawInventory();
    };
    return card;
  }));
  if(focused)Array.from(el('deviceList').querySelectorAll('input')).find(n=>n.dataset.device===focused)?.focus({preventScroll:true});
}
el('pickAll').onclick=()=>{
  const clear=el('pickAll').textContent==='Clear selection';
  picks.clear();
  if(!clear)for(const d of devices||[])if(!currentData.locations.find(p=>p.id===d.profile)?.run&&picks.size<8)picks.add(d.key);
  drawInventory();
};
el('refreshDevices').onclick=async()=>{await scanDevices();refresh();};
el('startGroup').onclick=()=>{
  if(!picks.size||scanning||busy)return;
  el('startGroup').disabled=true;
  command('/start-selected',{keys:Array.from(picks)});
};
el('stopGroup').onclick=async()=>{
  if(busy||!confirm('Stop every running booth camera?'))return;
  if(currentData.venue?.daily?.armed)return command('/venue',{action:'daily-stop',event:currentData.venue.event,revision:currentData.venue.revision});
  busy=true;clearTimeout(polling);++version;
  const errors=[];
  for(const p of currentData.locations.filter(p=>p.run&&p.status!=='Stopping')){
    try{await api('/stop',{id:p.run,location:p.id});}catch(err){errors.push(err.message);}
  }
  el('error').textContent=errors.join(' · ');
  busy=false;refresh();
};

// Only the sandboxed Electron preload receives JPEGs, over inherited pipes.
// One decoded frame per feed. Dropped/stopped runs cannot repaint new sessions.
const screens=new Map();
// The image is transient. Keep all names and counts as native-resolution DOM text.
function layoutBadges(v){
  const width=v.picture.clientWidth,height=v.picture.clientHeight;
  if(!width||!height||!v.canvas.width||!v.labels)return;
  const placed=[];
  for(const [i,badge] of Array.from(v.layer.children).entries()){
    const [x,y]=v.items[i].rect;
    const w=badge.offsetWidth,h=badge.offsetHeight;
    const l=Math.min(width-w-6,Math.max(6,x*width/v.canvas.width));
    const t=Math.max(6,Math.min(height-h-6,y*height/v.canvas.height));
    const fits=(a,b)=>a>=4&&a+w<=width-4&&b>=4&&b+h<=height-4&&
      placed.every(([p,q,r,s])=>a+w+4<=p||p+r+4<=a||b+h+4<=q||q+s+4<=b);
    const candidates=[[l,t]];
    for(const [p,q,r,s] of placed)candidates.push([l,q+s+5],[l,q-h-5],[p+r+5,t],[p-w-5,t]);
    const [left,top]=candidates.find(([a,b])=>fits(a,b))||[l,t];
    placed.push([left,top,w,h]);
    badge.style.left=Math.round(left)+'px';
    badge.style.top=Math.round(top)+'px';
  }
}
function showBadges(v,items){
  const content=JSON.stringify(items);
  if(v.lastLabels===content)return;
  v.lastLabels=content;
  v.glyphs.replaceChildren(...(items[0]?.glyphs||[]).map(([text,x,y])=>{
    const mark=document.createElement('span');
    mark.textContent=text;
    mark.style.left=Math.max(0,Math.min(94,100*x/v.canvas.width))+'%';
    mark.style.top=Math.max(8,Math.min(100,100*y/v.canvas.height))+'%';
    return mark;
  }));
  v.items=items.filter(item=>item.rect);
  v.hint.textContent=items[0]?.hint||'';
  v.hint.hidden=!v.hint.textContent;
  v.layer.replaceChildren(...v.items.map(item=>{
    const badge=document.createElement('div');
    badge.className='areaLabel';
    badge.style.setProperty('--area','rgb('+item.color.join(',')+')');
    const name=document.createElement('strong');
    name.textContent=item.name;
    const counts=document.createElement('span');
    counts.textContent='In '+item.entered+'   Out '+item.left;
    badge.append(name,counts);
    return badge;
  }));
  layoutBadges(v);
}
function clearScreen(v){
  ++v.seq;v.last=0;
  v.canvas.width=v.canvas.width;
  showBadges(v,[]);
  v.status.textContent='Waiting';
}
// Each editor belongs to the camera and session that created its preview.
// Never route an edit to a card chosen elsewhere on the dashboard.
function previewEditor(slot,run,showName=false){
  const box=document.createElement('div');
  box.className='previewEditor';
  box.dataset.slot=slot;
  function part(parent,tag,text,style){
    const node=document.createElement(tag);
    if(style)node.className=style;
    if(text)node.textContent=text;
    parent.append(node);
    return node;
  }
  function button(parent,title,handler,style){
    const b=part(parent,'button',title,style);
    b.type='button';b.onclick=handler;
    return b;
  }
  const caption=part(box,'strong');
  caption.hidden=!showName;
  const idle=part(box,'div',null,'areaActions');
  const primary=button(idle,'Set main area',()=>send('primary'));
  const add=button(idle,'+ Add spot',()=>{
    form.hidden=!form.hidden;
    add.setAttribute('aria-expanded',String(!form.hidden));
    if(!form.hidden)name.focus();
  },'extraSpot');
  const form=part(box,'form',null,'areaAdd');
  form.hidden=true;
  const name=part(form,'input');
  name.maxLength=32;name.required=true;name.placeholder='Spot name';
  const go=part(form,'button','Draw spot','action');
  const line=part(form,'button','Opening line');
  form.onsubmit=e=>{e.preventDefault();if(name.value.trim())send(e.submitter===line?'opening':'add',{name:name.value.trim()});};
  const drafting=part(box,'div',null,'areaActions');
  const note=part(drafting,'span');
  note.setAttribute('role','status');
  const undo=button(drafting,'Undo',()=>send('undo'));
  const cancel=button(drafting,'Cancel',()=>send('cancel'));
  const save=button(drafting,'Save area',()=>send('save'),'action');
  const plan=part(box,'div',null,'areaActions');
  const progress=part(plan,'span');
  const back=button(plan,'Undo',()=>align('undo',{camera:slot}));
  const jump=button(plan,'Alignment',showAlignment);
  const mapping=part(box,'div',null,'linkedAreas');
  const summary=part(mapping,'div',null,'linkedSummary');
  const details=part(mapping,'details');
  part(details,'summary','Linked boundaries');
  const list=part(details,'div');
  const warnings=part(mapping,'div',null,'linkedWarnings');
  warnings.setAttribute('role','status');
  let lastMapping='';
  function showLinks(p,data,visible){
    const info=p.projection;
    mapping.hidden=!visible||!info;
    if(mapping.hidden)return;
    const paused=!data.booth?.enabled;
    const names=data.locations.map(x=>[x.id,x.name]);
    const signature=JSON.stringify([info,paused,names]);
    if(signature===lastMapping)return;
    lastMapping=signature;
    const label=id=>data.locations.find(x=>x.id===id)?.name||'#'+id;
    const sending=info.sent.filter(x=>x.enabled);
    const incoming=info.received.map(x=>x.name+' from '+label(x.camera)+(x.partial?' · Partial':'')+(x.via?' · Via another camera':''));
    summary.replaceChildren();
    for(const text of incoming)part(summary,'div',text);
    for(const x of sending)if(x.views.length)part(summary,'div',x.name+' → '+x.views.map(label).join(', '));
    if(!incoming.length&&!sending.length)part(summary,'div','New boundaries appear on matched cameras when saved.');
    list.replaceChildren();
    part(list,'small',paused?'Check a saved boundary to project it. A new main area replaces the previous projection. Uncheck to restore local areas.':'Pause the booth total to change these settings.');
    for(const x of info.sent){
      const row=part(list,'label');
      const input=part(row,'input');
      input.type='checkbox';input.checked=x.enabled;input.disabled=!paused;
      input.setAttribute('aria-label','Project '+x.name+' from '+p.name);
      part(row,'span',x.name);
      input.onchange=()=>{
        input.checked=x.enabled;
        if(enabled&&!busy&&box.isConnected)align('project-boundary',{camera:slot,spot:x.spot,run,enabled:!x.enabled});
      };
    }
    warnings.textContent=info.warnings.join(' · ');
  }
  const blocked=part(box,'span',null,'areaWait');
  let camera=null,enabled=false;
  function send(action,fields={}){
    if(!enabled||busy||!camera||!box.isConnected)return;
    if(slot) {
      if(slot!==locationId){
        locationId=slot;offset=0;el('chartSpot').value='0';
        active=selected=null;
      }
    }
    command('/edit',{location:camera,id:run,action,...fields});
  }
  function update(p,data){
    const a=data.alignment;
    const index=a?.draft?.ids.indexOf(slot)??-1;
    const linked=a?.plans?.filter(pair=>!pair.landmarks&&pair.active&&pair.ids.includes(slot)&&!data.booth?.ids.includes(slot))||[];
    const shared=linked.length>0;
    const live=booths?p.editable:!!data.spots&&['Online','Counting'].includes(p.status);
    const drawing=booths?p.drawing:data.spots?.drawing;
    const locked=booths?p.locked:data.spots?.locked;
    const label=booths?cameraLabel(p):p.name;
    camera=slot||data.active?.location;
    caption.textContent=label;
    box.setAttribute('aria-label','Monitoring areas for '+label);
    name.setAttribute('aria-label','New spot name for '+label);
    primary.setAttribute('aria-label','Set main area for '+label);
    add.setAttribute('aria-label','Add spot for '+label);
    enabled=!!live&&!locked&&!shared&&index<0;
    box.hidden=booths?!data.editor:!data.spots;
    idle.hidden=!enabled||!!drawing;
    showLinks(p,data,enabled&&!drawing);
    if(drawing||!enabled){
      form.hidden=true;
      add.setAttribute('aria-expanded','false');
      if(drawing)name.value='';
    }
    drafting.hidden=!enabled||!drawing;
    note.textContent=drawing==='Primary'?'Main area · Click 3+ corners':drawing?.startsWith('Opening · ')?
      drawing+' · Mark both ends and the inside':(drawing||'')+' · Click 3+ corners';
    for(const b of [primary,add,go,line,save,cancel,undo])b.disabled=busy||!enabled;
    plan.hidden=index<0&&!shared;
    if(index>=0){
      const n=a.draft.counts[index];
      progress.textContent=a.draft.method==='landmarks'?
        n<3?'Click point '+(n+1):a.draft.testing?n+' points · Test a detail':n<16&&!(n===5&&a.draft.fit&&a.draft.fit.model!=='Objects')?n+' points · Save or add '+(n+1):n+' points · Check projection':a.draft.automatic?a.draft.hints[index]:a.draft.method==='points'?
        n===5?'All five marked':n===4?'Point 5 · Inside outline':'Click floor point '+(n+1)+' of 5':
        n<4?'Floor marks · Click '+('ABCD'[n])+' ('+n+'/4)':'All 4 corners marked';
      back.hidden=a.draft.automatic;back.disabled=!n;
      jump.textContent=a.draft.method==='landmarks'?'Review points':a.draft.automatic||a.draft.method==='points'?'Review overlap':a.draft.counts.every(n=>n===4)?'Enter dimensions':'Alignment';
    }else if(shared){
      progress.textContent='Active pairs · '+linked.map(x=>x.ids.join(' + ')).join(', ');
      back.hidden=true;jump.textContent='Manage shared spots';
    }
    blocked.hidden=enabled||!plan.hidden;
    blocked.textContent=p.calibrated?'Calibrated floor is locked.':'Waiting for live video to edit areas…';
  }
  return {box,update,run};
}
const nativeEditors=new Map();
function updateNativeEditors(data){
  const parent=el('nativeEditors');
  const live=booths?data.locations.filter(p=>p.run):data.active?[{...data.active,run:data.active.id,id:0}]:[];
  for(const [slot,editor] of nativeEditors){
    if(!live.some(p=>p.id===slot&&p.run===editor.run)){
      editor.box.remove();nativeEditors.delete(slot);
    }
  }
  parent.hidden=!live.length;
  for(const p of live.sort((a,b)=>a.id-b.id)){
    if(!nativeEditors.has(p.id)){
      const item=previewEditor(p.id,p.run,true);
      nativeEditors.set(p.id,item);
      const before=Array.from(parent.children).find(el=>Number(el.dataset.slot)>p.id);
      parent.insertBefore(item.box,before||null);
    }
    nativeEditors.get(p.id).update(p,data);
  }
}
function newScreen(slot,run){
  const tile=document.createElement('section');
  tile.className='tile';
  const bar=document.createElement('div'),title=document.createElement('button'),
    labels=document.createElement('button'),expand=document.createElement('button'),
    canvas=document.createElement('canvas'),status=document.createElement('span'),
    picture=document.createElement('div'),layer=document.createElement('div'),
    hint=document.createElement('span'),footer=document.createElement('div'),
    model=document.createElement('span'),counts=document.createElement('strong'),
    stop=document.createElement('button');
  bar.className='tileBar';picture.className='picture';layer.className='frameLabels';
  footer.className='tileFooter';hint.className='frameHint';hint.hidden=true;
  canvas.width=960;canvas.height=540;canvas.tabIndex=0;
  canvas.setAttribute('aria-label','Live camera. Click to follow or drag to mark a rectangle.');
  title.onclick=()=>{if(slot)select(slot);};
  labels.textContent='Hide labels';expand.textContent='Expand';stop.textContent='Stop';
  const glyphs=document.createElement('div');
  glyphs.className='videoMarks';
  const view={tile,slot,run,canvas,title,status,glyphs,labels:true,seq:0,last:0,picture,layer,hint,model,counts,stop,items:[]};
  view.resize=new ResizeObserver(()=>layoutBadges(view));
  view.resize.observe(picture);
  stop.onclick=()=>command('/stop',{id:run,location:slot||currentData.active.location});
  labels.onclick=()=>{
    view.labels=!view.labels;layer.hidden=!view.labels;
    labels.textContent=view.labels?'Hide labels':'Show labels';
    layoutBadges(view);
  };
  expand.onclick=()=>{
    tile.classList.toggle('large');
    expand.textContent=tile.classList.contains('large')?'Restore':'Expand';
    if(tile.classList.contains('large'))tile.scrollIntoView({block:'nearest'});
  };
  const point=e=>{
    const bounds=canvas.getBoundingClientRect();
    const unit=n=>Math.min(1,Math.max(0,n));
    return [unit((e.clientX-bounds.left)/bounds.width),unit((e.clientY-bounds.top)/bounds.height)];
  };
  let gestureStart;
  canvas.onpointerdown=e=>{
    if(!view.last||e.button!==0||!e.isPrimary)return;
    if(slot&&slot!==locationId)select(slot);
    canvas.focus({preventScroll:true});canvas.setPointerCapture(e.pointerId);gestureStart=point(e);
  };
  canvas.onpointercancel=()=>{gestureStart=null;};
  canvas.onpointerup=e=>{
    if(!gestureStart||!e.isPrimary)return;
    bridge.gesture([slot,run,'mouse',...gestureStart,...point(e)]);
    gestureStart=null;
  };
  canvas.onkeydown=e=>{
    if(e.key.toLowerCase()==='l'){labels.click();return;}
    const key={Enter:13,Escape:27,Backspace:8,Delete:127,c:99,n:110,p:112,r:114}[e.key];
    if(!key||e.ctrlKey||e.metaKey||e.altKey)return;
    e.preventDefault();bridge.gesture([slot,run,'key',key]);
  };
  bar.append(title,status,labels,expand);
  picture.append(canvas,layer,glyphs,hint);
  footer.append(model,counts,stop);
  view.editor=previewEditor(slot,run);
  tile.append(bar,picture,footer,view.editor.box);
  el('screens').append(tile);
  return view;
}
function updateScreens(data){
  const list=booths?data.locations.filter(p=>p.run):data.active?[{...data.active,run:data.active.id,id:0}]:[];
  for(const [slot,v] of screens){
    if(!list.some(p=>p.id===slot&&p.run===v.run)){
      v.resize.disconnect();v.canvas.width=0;v.tile.remove();screens.delete(slot);
    }
  }
  for(const p of list){
    const slot=p.id;
    if(!screens.has(slot))screens.set(slot,newScreen(slot,p.run));
    const v=screens.get(slot);
    v.title.textContent=p.name;
    v.editor.update(p,data);
    v.model.textContent=booths?profileSource(p):data.demoScene?'Demo':profileSource(selected);
    v.model.title=v.model.textContent;
    v.counts.textContent='In '+(p.entered??0)+'   Out '+(p.departed??0);
    v.stop.disabled=busy||p.status==='Stopping';
    v.stop.textContent=data.venue?.daily?.armed?'Stop booth for today':'Stop';
    v.stop.setAttribute('aria-label',data.venue?.daily?.armed?'Stop booth for today':'Stop '+p.name);
    v.tile.classList.toggle('chosen',slot===locationId);
    v.tile.classList.toggle('placingView',(data.venue?.mark?.objects?.ids||[data.venue?.mark?.camera]).includes(slot));
    const stale=performance.now()-v.last>4000;
    if(stale&&v.last)clearScreen(v);
    v.status.textContent=v.last?'Live':p.status==='Starting'?'Starting…':'Waiting for video';
  }
  el('screens').hidden=!list.length;
  el('screens').classList.toggle('solo',list.length===1);
  el('standby').hidden=!!list.length||!el('sample').hidden;
  el('screens').classList.toggle('many',list.length>2);
  if(list.length&&el('screens').dataset.active!=='yes')window.scrollTo(0,0);
  el('screens').dataset.active=list.length?'yes':'no';
  el('idleText').textContent=booths?'Select cameras below, then choose Start selected.':'Choose a camera and start a session to see the live view.';
}
async function receiveFrame({slot,run,jpeg,labels}){
  try{
    const v=screens.get(slot);
    if(!v||v.run!==run)return;
    const seq=++v.seq;
    const canvas=v.canvas;
    if(!jpeg.length){clearScreen(v);return;}
    const image=await createImageBitmap(new Blob([jpeg],{type:'image/jpeg'}));
    try{
      if(screens.get(slot)!==v||seq!==v.seq)return;
      if(canvas.width!==image.width||canvas.height!==image.height){
        canvas.width=image.width;canvas.height=image.height;
        v.picture.style.setProperty('--ratio',String(image.width/image.height));
      }
      const ctx=canvas.getContext('2d');
      ctx.drawImage(image,0,0);
      v.last=performance.now();v.status.textContent='Live';
      window.studio?.preview(v);
      showBadges(v,labels);
    }finally{image.close();}
  }catch{el('error').textContent='A preview could not be displayed. Check the camera and restart that feed.';}
  finally{bridge.drawn(slot,run);}
}
if(bridge)bridge.onPreview(receiveFrame);
// Update traffic lives in a separate native helper. The dashboard receives
// only status, progress and version data. Never ask for a token in the page.
let releaseBusy=false,releaseRepo='',downloaded='',bootRetry;
const officialRelease='kkidfall/PeopleCounter';
function releaseButtons(){
  for(const id of ['connectRelease','disconnectRelease','checkRelease','installRelease','chooseUpdate']){
    el(id).disabled=releaseBusy;
  }
  el('sourceForm').hidden=!!releaseRepo;
  el('sourceInfo').hidden=!releaseRepo;
  el('sourceName').textContent=releaseRepo===officialRelease.toLowerCase()?officialRelease:releaseRepo;
  el('installRelease').hidden=!downloaded;
  el('updates').classList.toggle('ready',!!downloaded);
  el('updateCaption').textContent=downloaded?'Update ready':'Updates';
}
function releaseText(title,detail){
  el('releaseHeading').textContent=title;
  el('releaseDetail').textContent=detail;
}
async function releaseAction(action,value=''){
  if(releaseBusy||!updater?.github)return;
  clearTimeout(bootRetry);
  releaseBusy=true;
  el('updateStatus').textContent='';
  releaseButtons();
  const installing=action==='install';
  const checking=action==='connect'||action==='check';
  if(checking)releaseText('Checking GitHub…','A newer release will download in the background.');
  if(installing)el('updateStatus').textContent='Verifying the downloaded release…';
  let start=false;
  try{
    const result=await updater.github(action,value);
    if(result.error)throw Error(result.error);
    if(installing){el('updateStatus').textContent=result.message;return;}
    releaseRepo=result.repo||'';
    downloaded=result.version||'';
    el('lastChecked').textContent=result.checked?'Last checked '+stamp(result.checked):'';
    if(!releaseRepo){
      releaseText('Automatic updates are off','Enable updates from '+officialRelease+' on GitHub. No sign-in required.');
    }else if(downloaded){
      releaseText('Version '+downloaded+' is ready','Downloaded and verified · '+Math.ceil(result.size/1048576)+' MB. Stop all feeds and disable schedules before installing.');
    }else if(action==='status'){
      start=true;
    }else if(result.empty){
      releaseText('Connected to GitHub','No stable release has been published yet.');
    }else{
      releaseText('You’re up to date','No newer stable release is available.');
    }
  }catch(e){
    const reason=e.message||'The update check could not finish.';
    if(installing)el('updateStatus').textContent=reason;
    else{
      downloaded='';
      releaseText('Check unavailable',reason);
      if(action==='status')bootRetry=setTimeout(()=>releaseAction('status'),30000);
    }
  }finally{
    releaseBusy=false;el('releaseProgress').hidden=true;
    releaseButtons();
  }
  if(start)await releaseAction('check');
}
el('connectRelease').onclick=()=>releaseAction('connect',officialRelease);
el('disconnectRelease').onclick=()=>releaseAction('disconnect');
el('checkRelease').onclick=()=>releaseAction('check');
el('installRelease').onclick=()=>releaseAction('install',downloaded);
if(updater?.github){
  el('releasePanel').hidden=false;
  updater.onUpdateProgress?.(percent=>{
    if(!releaseBusy)return;
    el('releaseProgress').hidden=false;el('releaseProgress').value=percent;
    releaseText(percent===100?'Verifying download…':'Downloading update · '+percent+'%','You can close this panel and keep counting.');
  });
  releaseAction('status');
  setInterval(()=>{if(releaseRepo)releaseAction('check');},6*60*60*1000);
}else el('manualRelease').open=true;
el('updates').onclick=async()=>{
  el('updateType').textContent=bridge?'Windows installer':'Mac release ZIP';
  el('currentVersion').textContent='Installed version '+await updater.version()+(bridge?' · Windows x64':' · Apple Silicon');
  el('updateStatus').textContent='';el('hash').value='';el('upgrade').showModal();
};
el('closeUpdate').onclick=()=>el('upgrade').close();
el('chooseUpdate').onclick=async()=>{
  if(releaseBusy)return;releaseBusy=true;releaseButtons();
  el('updateStatus').textContent='Checking update…';
  try{
    const result=await updater.update(el('hash').value.trim());
    el('updateStatus').textContent=result.error||result.message;
  }catch{el('updateStatus').textContent='Could not verify the installer.';}
  finally{releaseBusy=false;releaseButtons();}
};
refresh();
