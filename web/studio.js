'use strict';
window.studio=(()=>{
  const $=id=>document.getElementById(id), all=selector=>Array.from(document.querySelectorAll(selector));
  const captions={heatmaps:'Heatmaps',stations:'Stations',plan:'Floor plan',insights:'Analytics',events:'Events',checks:'Cameras',prefs:'Settings'};
  const canvas=$('room'),ctx=canvas.getContext('2d');
  const profiles=()=>data.locations.filter(p=>!p.calibrated);
  const profile=id=>data.locations.find(p=>p.id===id);
  const summary=(d,k)=>d.reduce((n,v)=>n+(v[k]||0),0);
  const percent=(a,b)=>b?Math.round(100*a/b)+'%':'—';
  let data,v,page='live',version='',draft=null,art=null,photo='',hist=null,playing=null,slot=null;
  let progress=false,deviceKey='',formKey='',comparison=null,historyAt=0,showIds='',otherStations=[];
  const faceBridge=window.counterDesktop?.staff||window.webkit?.messageHandlers?.staffReview;
  const previewCanvas=$('facePreview');
  let previewTimer;
  function resetPreview(){
    clearTimeout(previewTimer);
    previewCanvas.hidden=true;previewCanvas.width=0;
    if(window.counterDesktop)$('enrollStaff').disabled=true;
  }
  const canEnroll=()=>v&&!v.recovery&&!v.daily?.armed&&(v.active||(v.enabled&&session.value==='whole'&&v.review.closes*1000>Date.now()));
  function preview(screen){
    if(page!=='prefs'||!canEnroll()||v.review.scanning||!faceBridge||
       screen.slot!==Number($('sampleCamera').value)||screen.run!==profile(screen.slot)?.run)return;
    const source=screen.canvas;
    previewCanvas.width=source.width;previewCanvas.height=source.height;
    previewCanvas.getContext('2d').drawImage(source,0,0);
    previewCanvas.hidden=false;
    $('enrollStaff').disabled=v.review.pending||v.review.count>=12||document.body.classList.contains('wide');
    clearTimeout(previewTimer);
    previewTimer=setTimeout(resetPreview,1800);
  }
  $('sampleCamera').onchange=resetPreview;
  const session=$('sampleHours'),endField=$('sampleEnd');
  function localTime(stamp){
    if(!stamp||stamp<0)return '';
    const d=new Date(stamp*1000);
    return new Date(d.getTime()-d.getTimezoneOffset()*60000).toISOString().slice(0,16);
  }
  function showRetention(r){
    const hasSaved=!!r.samples?.length;
    const whole=$('wholeOption');
    whole.hidden=whole.disabled=!r.protectedBy;
    const key=v.event+'|'+(r.closes||0)+'|'+(r.deadline||0);
    if(endField.dataset.key!==key){
      endField.dataset.key=key;
      endField.value=localTime(r.deadline||r.closes);
      endField.max=localTime(r.closes);
      if(!r.deadline)session.value=String(r.hours||2);
    }
    if(r.deadline)session.value='whole';
    else if(r.count||r.pending)session.value=String(r.hours);
    const lasting=session.value==='whole';
    endField.disabled=!!r.deadline;
    $('showRetention').hidden=!lasting;
    $('shortSession').hidden=lasting;
    $('savedTeam').hidden=!hasSaved;
    $('storageNotice').textContent='With employee permission, save a biometric template using '+r.protectedBy+
      '. Use Events → Daily startup to resume automatically during scheduled hours. If the app is closed at expiry, deletion runs on next launch.';
    const saved=$('savedSample'),ids=JSON.stringify(r.samples);
    if(saved.dataset.ids!==ids){
      saved.dataset.ids=ids;
      saved.replaceChildren(...(r.samples||[]).map(id=>new Option('Sample #'+id,id)));
      if(hasSaved)saved.value=r.samples.at(-1);
    }
    for(const id of ['deleteSample','deleteTeam'])$(id).disabled=r.pending||!hasSaved;
    return hasSaved;
  }
  session.onchange=()=>reviewTools();
  function reviewTools(){
    const r=v.review,pick=$('sampleCamera');
    $('faceTools').hidden=!faceBridge;
    if(!faceBridge){
      $('reviewHelp').textContent='Staff matching requires the Windows or Mac desktop app and local webcams.';
      return;
    }
    $('storageCheck').hidden=!r.protectedBy;
    $('probeStorage').disabled=!!v.daily?.armed||r.scanning||r.pending;
    $('storageResult').textContent=r.storageCheck||'Use generated data to check access before enrollment. No webcam needed.';
    const saved=showRetention(r);
    const actions=$('matchActions');
    if(saved&&actions.nextElementSibling!==$('showRetention'))$('showRetention').before(actions);
    if(!saved&&actions.previousElementSibling!==previewCanvas)previewCanvas.after(actions);
    $('forgetStaff').hidden=saved?!r.scanning&&!r.pending:!r.count&&!r.pending;
    $('forgetStaff').textContent=saved?'Lock samples':'Clear samples ('+r.count+')';
    $('staffMode').hidden=!r.count;
    $('staffMode').textContent=(r.automatic?'Auto-exclude on':r.scanning?'Review only':saved?'Team saved':'Samples loaded')+
      (saved?' · '+r.count+' for this show':' · '+Math.floor(r.minutes/60)+'h '+r.minutes%60+'m left');
    const list=profiles().filter(p=>v.maps[p.id]?.ready&&p.run);
    const ids=JSON.stringify(list.map(p=>[p.id,p.run,cameraLabel(p)]));
    if(pick.dataset.list!==ids){
      resetPreview();
      const prev=pick.value;
      pick.replaceChildren(...list.map(p=>new Option('#'+p.id+' · '+cameraLabel(p),p.id)));
      if(list.some(p=>String(p.id)===prev))pick.value=prev;
      pick.dataset.list=ids;
    }
    const blocked=document.body.classList.contains('wide')||!list.length||r.pending||r.scanning||v.daily?.armed;
    const busy=blocked||!v.active||v.recovery;
    if(!canEnroll()||r.scanning||page!=='prefs')resetPreview();
    $('enrollStaff').disabled=blocked||!canEnroll()||r.count>=12||!!window.counterDesktop&&previewCanvas.hidden;
    $('compareStaff').disabled=busy||!r.count;
    const conflict=!!v.plan.marker||v.plan.areas.some(z=>z.kind==='staff');
    $('staffConflict').hidden=!conflict;
    $('automaticStaff').disabled=busy||!r.count||conflict;
    $('resumeTeam').hidden=!saved||busy||conflict||page==='prefs';
    session.disabled=!!(r.count||r.pending);
    $('stopReview').hidden=!r.scanning;
    for(const id of ['compareStaff','automaticStaff','enrollStaff'])$(id).hidden=r.scanning;
    const message=v.recovery?'Restart map counting with overlap recovery off to use staff matching.':r.message||(canEnroll()&&!v.active?'Enrollment is available before opening. Matching waits for event hours.':!v.active?'Start map counting to use samples.':saved?'Choose a matching mode to resume.':'Matching off.');
    $('faceStatus').textContent=(r.purgeWarning?r.purgeWarning+' ':'')+(r.count?r.count+' of 12 samples · '+
      (saved?'Saved until '+new Date(r.deadline*1000).toLocaleString():r.minutes+' min left')+'. ':'')+message;
  }
  async function staffRequest(action,sample=0){
    const remove=action==='delete',slot=remove?0:Number($('sampleCamera').value);
    const request={action,slot,run:remove?v.event:profile(slot)?.run,revision:v.revision};
    if(remove||session.value==='whole'){
      request.action='show-'+action;
      request.value=remove?sample:v.review.deadline||new Date(endField.value).getTime()/1000;
      if(!remove&&(!Number.isInteger(request.value)||request.value*1000<=Date.now()||
          (v.review.closes&&request.value>v.review.closes))){
        endField.focus();
        throw Error('Choose a future deletion time at or before the last scheduled closing.');
      }
    }else request.hours=Number(session.value);
    const ok=await (typeof faceBridge==='function'?faceBridge(request):faceBridge.postMessage(request));
    tell(ok?'Request sent.':'Request cancelled.');
    await refresh();
    if(ok&&!remove&&action!=='enroll'&&v.review.scanning)go('plan');
  }
  listen('forgetStaff',async()=>{await apply('clear-review');if(page==='live')go('prefs');});
  listen('probeStorage',async()=>{
    const request={slot:0,run:v.event,revision:v.revision,action:'storage-check'};
    const ok=await (typeof faceBridge==='function'?faceBridge(request):faceBridge.postMessage(request));
    tell(ok?'':'Storage check cancelled.');
    if(ok)await refresh();
  });
  listen('enrollStaff',()=>staffRequest('enroll'));
  listen('compareStaff',()=>staffRequest('compare'));
  listen('resumeTeam',()=>staffRequest('automatic'));
  listen('automaticStaff',()=>staffRequest('automatic'));
  listen('stopReview',()=>apply('stop-review'));
  listen('deleteSample',()=>staffRequest('delete',Number($('savedSample').value)));
  listen('deleteTeam',()=>staffRequest('delete'));
  function node(parent,tag,text,cls){
    const n=document.createElement(tag);
    if(text!=null)n.textContent=text;
    if(cls)n.className=cls;
    parent.append(n);
    return n;
  }
  function button(parent,text,click,disabled=false){
    const b=node(parent,'button',text);
    b.type='button';b.disabled=disabled;b.onclick=()=>attempt(click);
    return b;
  }
  function line(parent,k,x){
    const row=node(parent,'div',null,'measure');
    node(row,'span',k);node(row,'b',x);
  }
  function tell(s,error=false){
    $('workMessage').textContent=s;
    $('workMessage').classList.toggle('warning',error);
    // The message bar sits above the plan. Repeat a refusal beside the marking buttons.
    $('planError').textContent=error?s:'';
    $('planError').hidden=!error;
  }
  async function attempt(fn){
    if(progress)return;
    progress=true;
    try{await fn();}
    catch(e){tell(e.message||'Could not complete that action.',true);}
    finally{progress=false;}
  }
  function listen(id,fn){$(id).onclick=()=>attempt(fn);}
  async function call(action,fields={}){
    const reply=await api('/venue',{action,event:v.event,revision:v.revision,...fields});
    return reply.id;
  }
  async function apply(action,fields={},message=''){
    await call(action,fields);
    tell(message);
    await refresh();
  }
  const save=async changes=>apply('save',{plan:{...v.plan,...changes}},'Event setup saved.');

  function preference(id,attr){
    try{$(id).value=localStorage.getItem('show-'+id)||$(id).value;}catch{}
    const set=()=>{
      const choice=$(id).value;
      document.documentElement.dataset[attr]=choice==='system'?(matchMedia('(prefers-color-scheme:dark)').matches?'dark':'light'):choice;
      try{localStorage.setItem('show-'+id,choice);}catch{}
    };
    $(id).onchange=set;set();
  }
  preference('appearance','theme');preference('tileCount','columns');
  const guide=$('setupDialog');
  $('closeSetup').onclick=()=>guide.close();
  let guideKey='';
  function renderGuide(){
    const ids=v.plan.cameras;
    const running=profiles().filter(p=>p.run&&p.status==='Counting');
    const live=ids.filter(id=>running.some(p=>p.id===id));
    const assigned=!!ids.length;
    const ready=ids.filter(id=>v.maps[id]?.ready&&v.maps[id]?.visible).length;
    const checked=v.checkCurrent&&v.check?.trial&&!v.check.trial.reason&&
      v.check.incoming.manual&&v.check.outgoing.manual;
    const missingStaffCheck=v.review.automatic&&(v.check?.trial?.mode!=='Auto-exclusion'||
      !v.check?.staff?.incoming.manual||!v.check?.staff?.outgoing.manual);
    const flagged=checked&&(missingStaffCheck||issues(v.check).length||v.check.classification?.guest_as_staff||
        v.check.classification?.staff_as_guest);
    const steps=[
      ['Start cameras',running.length?running.map(p=>p.name).join(' · '):'Select your devices and check each preview.',running.length>0,'live','picker'],
      ['Choose event cameras',assigned?live.length+' of '+ids.length+' selected cameras running. Review dates and hours.':'Select the profiles for this booth, then save the event.',assigned&&live.length===ids.length,'events','assign'],
      ['Match the floor',ready+' of '+ids.length+' views ready. Match four or five floor points per camera.',assigned&&ready===ids.length,'plan','mapCameras'],
      ['Draw the perimeter',v.plan.boundary.length?v.plan.boundary.length+' corners saved. Review coverage along every open edge.':'Trace the area on the plan once for all cameras.',v.plan.boundary.length>=3,'plan','shapeTools'],
      ['Start map counting',v.active?'Counting on the shared floor plan.':v.enabled?'Waiting for event hours.':'Start once the boundary and camera positions are ready.',v.active,'plan','runMap'],
      ['Check entries and exits',missingStaffCheck?'Repeat the check with visitors and staff in both directions.':flagged?'Review missed or extra counts and staff errors before opening.':checked?'Observer taps recorded for this setup. Review the results.':'Walk in and out, including groups of three in the overlap.',!!checked&&!flagged,'plan','testMap']
    ];
    const key=JSON.stringify([v.event,v.plan.name,steps]);
    if(key===guideKey)return;
    guideKey=key;
    $('guideProgress').textContent=v.plan.name+' · '+steps.filter(s=>s[2]).length+' of '+steps.length+' steps complete';
    const box=$('guideSteps'),focus=Array.from(box.querySelectorAll('button')).indexOf(document.activeElement);
    box.replaceChildren();
    steps.forEach(([name,note,done,destination,target],i)=>{
      const item=node(box,'li');
      const step=button(item,null,()=>{
        guide.close();
        go(destination);
        const el=$(target);
        if(!el.getClientRects().length)return;
        el.scrollIntoView({block:'center'});
        if(el.tabIndex<0)el.tabIndex=-1;
        el.focus({preventScroll:true});
      });
      step.classList.toggle('complete',!!done);
      node(step,'span',done?'✓':String(i+1));
      const copy=node(step,'span');
      node(copy,'strong',name);node(copy,'small',note);
      node(step,'span','›');
      step.setAttribute('aria-label',(done?'Complete. ':'Step '+(i+1)+'. ')+name+'. '+note);
      if(i===focus)step.focus({preventScroll:true});
    });
  }
  $('setupGuide').onclick=()=>{
    if(!v||draft||v.trial||v.mark)return;
    renderGuide();
    guide.showModal();
  };
  function go(next){
    if(draft&&next!=='plan'){tell('Finish or cancel the drawing first.',true);return;}
    page=next;stopReplay();pauseHeat();tell('');
    if(next==='prefs'&&window.counterDesktop){const screen=screens.get(Number($('sampleCamera').value));if(screen?.last&&performance.now()-screen.last<1800)preview(screen);}
    $('study').hidden=page==='live';
    document.querySelector('main').dataset.page=page;
    for(const b of all('#workNav [data-page]'))b.setAttribute('aria-pressed',String(b.dataset.page===page));
    for(const n of all('[data-view]'))n.hidden=!n.dataset.view.split(' ').includes(page);
    $('workTitle').textContent=captions[page]||'Live';
    if(['insights','events','heatmaps','stations'].includes(next)){
      $('layer').value='traffic';loadHistory().catch(e=>tell(e.message,true));
    }else if(next==='plan')$('layer').value=v.enabled?'dots':'coverage';
    update(data);
    window.scrollTo(0,0);
  }
  for(const b of all('[data-page]'))b.onclick=()=>go(b.dataset.page);
  $('wideMode').onclick=async()=>{
    if(!document.body.classList.contains('wide')&&v.daily?.armed){tell('Disable daily startup before presentation.',true);return;}
    if(!document.body.classList.contains('wide')&&(v.review.scanning||v.review.count&&!v.review.deadline||v.review.pending)){tell('Lock or clear face samples before presentation.',true);return;}
    document.body.classList.toggle('wide');
    const wide=document.body.classList.contains('wide');
    $('wideMode').textContent=wide?'Exit presentation':'Presentation';
    try{if(wide)await document.documentElement.requestFullscreen?.();else if(document.fullscreenElement)await document.exitFullscreen();}catch{}
  };
  document.addEventListener('keydown',e=>{
    if(e.key==='Escape'&&document.body.classList.contains('wide'))$('wideMode').click();
  });
  function showMetrics(){
    const today=v.today,inside=v.dots.filter(d=>d.inside&&!d.staff).length;
    const tiles=$('workStats');tiles.replaceChildren();
    const metrics=[['Visible inside',v.active?inside:'—'],['Staff inside',v.active?v.dots.filter(d=>d.staff&&d.inside).length:'—'],
       ['Average stay',today.complete?Math.round(today.seconds/today.complete)+' s':'—']];
    for(const [title,value] of metrics){
      const tile=node(tiles,'div');node(tile,'small',title);node(tile,'strong',value);
    }
  }
  // The engine chooses which total to show. See headline.py.
  function showMain(h){
    $('mainCount').hidden=!h;
    if(!h)return;
    $('mainIn').textContent=h.source?h.entered:'—';
    $('mainOut').textContent=h.source?h.departed:'—';
    $('mainNote').textContent=h.note;
    $('mainCount').classList.toggle('paused',h.paused);
    $('otherTotals').hidden=!h.others.length;
    const key=JSON.stringify(h.others);
    if($('otherRows').dataset.key===key)return;
    $('otherRows').dataset.key=key;
    $('otherRows').replaceChildren();
    for(const o of h.others){
      line($('otherRows'),o.label,o.entered+' in, '+o.departed+' out');
      node($('otherRows'),'small',o.note);
    }
  }
  const pageButtons={};
  // Rebuild only on a change, so a refresh cannot swallow a click.
  function actionButtons(id,items){
    const key=JSON.stringify(items.map(([text])=>text));
    if(pageButtons[id]===key)return;
    pageButtons[id]=key;
    $(id).replaceChildren();
    for(const [text,click] of items)button($(id),text,click);
  }
  const movedText=names=>names.join(', ')+' moved since '+(names.length>1?'they were':'it was')+' set up. '+(names.length>1?'They are':'It is')+
    ' left out of the map and booth total. Put the camera back and restart it, or match it again.';
  const unsureText=names=>names.join(', ')+' look'+(names.length>1?'':'s')+' different from when '+(names.length>1?'they were':'it was')+
    ' set up. Check that the camera points the right way. If it does, open Cameras and choose Use this view.';
  function update(d){
    data=d;
    showMain(d.headline);
    $('workNav').hidden=!d.venue;
    const blocked=d.venue?profiles().filter(p=>p.health?.actual?.obstructed).map(p=>p.name):[];
    const shifted=d.venue?profiles().filter(p=>p.health?.actual?.moved).map(p=>p.name):[];
    const alerts=[];
    if(blocked.length)alerts.push('Check the view on '+blocked.join(', ')+'. The lens may be covered or the lighting too low. Counts may be incomplete.');
    if(shifted.length)alerts.push(movedText(shifted));
    const unsure=d.venue?profiles().filter(p=>p.health?.actual?.view==='unsure'&&!p.health.actual.moved).map(p=>p.name):[];
    if(unsure.length)alerts.push(unsureText(unsure));
    if(d.venue?.backup.error)alerts.push(d.venue.backup.error);
    if(d.awake===false)alerts.push('This computer may go to sleep and stop counting. Turn off sleep in its power settings.');
    $('viewAlert').hidden=!alerts.length;
    $('viewAlert').textContent=alerts.join(' ');
    $('mapPausedAlert').hidden=true;
    if(!d.venue){if(guide.open)guide.close();return;}
    v=d.venue;
    const paused=v.exclusionPaused&&!v.enabled;
    $('mapPausedAlert').hidden=!paused;
    $('mapPausedAlert').textContent=paused?v.review.message:'';
    $('setupGuide').disabled=!!(draft||v.trial||v.mark);
    if(guide.open){
      if($('setupGuide').disabled)guide.close();else renderGuide();
    }
    reviewTools();
    const revision=v.event+'-'+v.revision;
    const changed=version!==revision;
    if(changed){
      if(!version)$('workNav').querySelector('[data-page=live]').setAttribute('aria-pressed','true');
      if(!version||version.split('-')[0]!==String(v.event)){
        hist=art=comparison=null;photo='';slot=null;stopReplay();
        pauseHeat();heatSlot=null;heatDay=heatComparison='';$('heatBoard').replaceChildren();
        if(['events','insights','heatmaps','stations'].includes(page))loadHistory().catch(e=>tell(e.message,true));
        fetchArt().catch(e=>tell(e.message,true));
      }
      version=revision;
      $('recover').checked=!!v.recovery;
      $('edgeSource').value='ready';
      $('edgeOmit').value='';$('edgePick').value='';
      $('checkArchive').open=false;
      $('pastChecks').replaceChildren();
      draft=null;
      deviceKey='';
      initEvent();
      showZones();
    }
    if(showIds!==JSON.stringify(profiles().map(p=>[p.id,p.name])))assignCameras(true);
    dailyStatus();
    const ready=Object.values(v.maps).filter(m=>m.ready).length;
    const health=v.trial?'Observer check · Map totals paused':v.enabled?(v.active?(ready<v.plan.cameras.length?'Partial coverage':'Counting'):'Outside hours'):'Map paused';
    $('eventPill').textContent=v.plan.name+' · '+health;
    $('workCaption').textContent=v.plan.name+'   /   '+health+'   /   '+ready+' of '+v.plan.cameras.length+' ready';
    if(v.trial&&page!=='plan'){
      draft=null;go('plan');return;
    }
    showObserver(v.trial);
    if(page==='live')return;
    $('runMap').textContent=v.enabled?'Pause map counting':'Start map counting';
    $('runMap').hidden=!!v.daily?.armed||page==='stations';
    $('runMap').disabled=!!v.mark||!!draft||!!v.daily?.armed;
    const unavailable=v.daily?.armed||v.plan.cameras.length<2||v.review.scanning||v.plan.marker||v.plan.areas.some(a=>a.kind==='staff');
    $('recover').disabled=v.enabled||!!unavailable;
    if(v.enabled||unavailable)$('recover').checked=!!v.recovery;
    showRecovery();
    $('workStats').hidden=['prefs','heatmaps','stations'].includes(page);
    if(['events','heatmaps','stations'].includes(page)&&Date.now()-historyAt>15000)loadHistory().catch(e=>tell(e.message,true));
    showMetrics();
    if(page==='plan'||page==='insights'){
      renderDrawing();showTiming();draw();
      if(page==='plan')renderCameras();
      if(page==='insights'&&Date.now()-historyAt>15000)loadHistory().catch(e=>tell(e.message,true));
    }
    if(page==='checks')showHealth();
    if(page==='prefs'){showStations();showAlerts(d.alerts);}
    if(page==='events')showBackup();
    if(page==='stations'){
      renderStations();
      if(simulated.length&&Date.now()-stationPoll>=1500)stationDemo('read');
    }
    if(page==='plan'){
      $('testMap').disabled=!v.active||v.trial!=null||ready!==v.plan.cameras.length;
      $('exportChecks').disabled=!v.check;
      $('testMap').title=$('testMap').disabled?'Start map counting with all mapped cameras during event hours.':'';
      const c=v.check,m=c?.trial;
      $('trialStatus').textContent=!c?'':!m?'Earlier check · Setup unknown':m.scenario+' · '+m.cameras+' cameras · '+m.duration+' s · '+(m.reason||'Complete')+(v.checkCurrent?'':' · Setup changed');
      $('trialStatus').classList.toggle('warning',!!c&&(!v.checkCurrent||!!m?.reason));
      $('testResult').textContent=c?'Visitors · '+c.matched+' matched · '+c.missed+' missed · '+c.extra+' extra · F1 '+(c.f1==null?'—':c.f1+'%')+
        '   /   IN '+c.incoming.matched+' of '+c.incoming.manual+'   /   OUT '+c.outgoing.matched+' of '+c.outgoing.manual:'';
      showComparison(c);
      const team=c?.staff,mix=c?.classification;
      $('staffResult').textContent=team&&(team.manual||team.detected)?'Staff · '+team.matched+' matched · '+team.missed+
        ' missed · '+team.extra+' extra · IN '+team.incoming.matched+' of '+team.incoming.manual+
        '   /   OUT '+team.outgoing.matched+' of '+team.outgoing.manual:'';
      $('trialWarning').textContent=mix&&!c.comparisons?'Isolated pairs '+mix.isolated+' · Visitors counted as staff '+mix.guest_as_staff+
        ' · Staff counted as visitors '+mix.staff_as_guest+' · Ambiguous taps '+mix.ambiguous:'';
    }
  }
  function timingHint(t){
    if(t.aligned==null)return 'Measuring the update rate…';
    if(!t.complete)return 'No updates included every camera. Check the feeds under Cameras.';
    if(t.late)return 'Some samples arrived more than '+t.limit+' ms apart. Recovery skips these updates. Check camera load and delay.';
    if(t.aligned<7)return 'Below 7 complete updates/s. Check the slowest feed under Cameras. Try lower resolution or adaptive detail.';
    return 'Most recent complete updates were within '+t.limit+' ms. Check for hidden delays with a walk test.';
  }
  function showTiming(){
    const t=v.timing;
    $('timingCard').hidden=page!=='plan'||!t;
    if($('timingCard').hidden)return;
    $('spatialCard').hidden=Object.keys(v.maps).length<2;
    const shifts=v.offsets||[],rows=$('spatialRows');
    $('joinedTracks').textContent=(v.rejoined||0)+' possible reconnections this run';
    rows.replaceChildren();
    for(const m of shifts){
      const row=node(rows,'div',null,'row');
      node(row,'span','#'+m.camera+' to #'+m.anchor+' · '+m.median+' cm median gap');
      node(row,'b',m.correction?'Adjusted '+m.correction+' cm':'Original mapping');
    }
    const hint=$('spatialHint');
    const large=shifts.some(m=>!m.correction&&m.median>10);
    hint.classList.toggle('warning',large);
    hint.textContent=large?'Foot positions disagree. Recheck floor points and camera timing.':
      shifts.length?'Small offsets apply to this run only. Check both directions with a walk test.':
      'Checking shared floor positions. Walk across the overlap in both directions. Your floor points stay fixed.';
    $('timingWindow').textContent='Last '+t.seconds+' s';
    const stats=$('timingStats');stats.replaceChildren();
    for(const [label,value] of [['All views / s',t.complete],['Within '+t.limit+' ms / s',t.aligned],['Read gap · p95',t.rawP95==null?null:t.rawP95+' ms'],['Paired gap · p95',t.p95==null?null:t.p95+' ms'],['Realigned updates',t.synced]]){
      const tile=node(stats,'div');node(tile,'small',label);node(tile,'b',value??'—');
    }
    $('timingHint').textContent=(t.synced?'Matched camera reads within 50 ms on '+t.synced+' updates. ':'')+timingHint(t);
    $('timingHint').classList.toggle('warning',t.aligned!=null&&(t.aligned<7||t.late>0));
  }
  function showRecovery(){
    $('recoveryNote').textContent=v.recovery?
      (v.recoveryReady?'Active · Adds agreed crossings to visitor totals.':'Waiting for all views within 150 ms at 7+ updates/s. Standard counting still follows event hours.') :
      v.enabled?'Standard counting. Use the Camera overlap check to compare both settings. Pause to change modes.':
      $('recover').disabled?'Requires manual startup, two or more cameras and staff features off.':
      $('recover').checked?'For this run only. Adds agreed crossings after a short delay. Extra counts are possible. Staff controls will be unavailable.':
      'Try Validate your counts → Camera overlap first. Compare missed and extra counts before opting in.';
  }
  $('recover').onchange=showRecovery;
  listen('runMap',async()=>{
    await apply(v.enabled?'pause':'start',v.enabled?{}:{recover:$('recover').checked});
    if(v.active)$('layer').value='dots';
  });
  const observer=$('observer'),buttons=all('#taps button');
  let currentTrial=null,groupSize=1;
  const tips={
    mixed:'Cross each open edge in both directions.',
    overlap:'Use two or more mapped views with staff features off. Walk both ways through a shared edge, alone and in groups. Count everyone as a visitor. Wait two seconds after the last crossing before finishing.',
    groups:'Walk three to five abreast through an overlap, then return.',
    turns:'Pause at an edge, turn back and walk behind a display.',
    opposing:'Have two groups pass each other in opposite directions.',
    staff:'Alternate one visitor and one employee at least three seconds apart.',
    empty:'Stay outside the perimeter to check for false crossings.'
  };
  const chooseSize=n=>{
    groupSize=n;
    for(const b of all('#groupButtons button'))b.setAttribute('aria-pressed',Number(b.dataset.size)===n);
  };
  $('checkType').onchange=()=>{$('walkHint').textContent=tips[$('checkType').value];};
  $('checkType').onchange();
  for(const b of all('#groupButtons button'))b.onclick=()=>chooseSize(Number(b.dataset.size));
  listen('testMap',()=>apply('test',{scenario:$('checkType').value}));
  listen('exportChecks',async()=>{
    const result=await call('export-checks');
    await download(result.format,result.content);
  });
  const f1=r=>r?.f1==null?'—':r.f1+'%';
  const rate=(hits,total)=>total?(100*hits/total).toFixed(1)+'%':'—';
  function issues(result){
    const warnings=[];
    for(const [d,label] of [['incoming','entries'],['outgoing','exits']]){
      const part=result[d];
      for(const [metric,total,detail] of [['recall',part.manual,part.missed+' missed'],['precision',part.detected,part.extra+' extra']]){
        if(total&&part.matched*100<85*total){
          const target=part.matched*100<80*total?80:85;
          warnings.push('Visitor '+metric+' below '+target+'% for '+label+' · '+detail+'.');
        }
      }
      const lost=result.comparisons?.[0]?.[d].lost;
      if(lost)warnings.push(lost+' observer '+(lost===1?'tap':'taps')+' for '+label+' matched by the previous tracker only.');
    }
    return warnings;
  }
  let shownCheck;
  function showComparison(c){
    const box=$('checkDetails');
    const token=JSON.stringify([v.event,c,v.checkCurrent]);
    if(shownCheck===token)return;
    shownCheck=token;box.replaceChildren();
    if(!c)return;
    const multiple=!!c.comparisons?.length;
    const table=node(node(box,'div',null,'checkScroll'),'table');
    table.setAttribute('aria-label','Visitor crossing comparison');
    const head=node(node(table,'thead'),'tr');
    const columns=['View','Direction','Matched','Missed','Extra','Recall','Precision','F1'];
    if(multiple)columns.push('Combined only','Other only');
    for(const k of columns)node(head,'th',k);
    for(const entry of [c,...(c.alternative?[c.alternative]:[]),...(c.comparisons||[])]){
      const body=node(table,'tbody');
      const label=entry===c?(c.alternative?'Combined · Recovery '+(c.trial.recovery?'on':'off'):'Combined'):
        entry===c.alternative?'Recovery '+(c.trial.recovery?'off':'on'):entry.camera?'#'+entry.camera+' '+(v.checkCurrent?profile(entry.camera)?.name||'Camera':'Camera'):'Previous · '+entry.tracker;
      for(const [d,title] of [['incoming','In'],['outgoing','Out']]){
        const row=node(body,'tr'),part=entry[d];
        const values=[label,title,part.matched+' / '+part.manual,part.missed,part.extra,
          rate(part.matched,part.manual),rate(part.matched,part.detected),f1(part)];
        if(multiple)values.push(part.gained??'—',part.lost??'—');
        for(const value of values)node(row,'td',value);
      }
    }
    node(box,'small','Recall measures how many observer crossings the app caught. Precision measures how many app counts matched. A dash means there was no sample.');
    if(multiple){
      const count=c.trial.paired,seconds=c.trial.duration;
      node(box,'p',count+' updates with two or more cameras'+(seconds?' · '+(count/seconds).toFixed(1)+' per second on average':'')+'. The tracker keeps its previous rules below seven paired updates per second.');
    }
    if(multiple&&c.trial.complete!=null){
      const t=c.trial;
      node(box,'p',t.complete?('All cameras updated together '+t.complete+' times. '+t.late+' updates exceeded the 150 ms limit. Largest gap '+t.worst+' ms.'):'No update included every camera.',t.late||!t.complete?'warning':'');
    }
    if(c.alternative){
      const on=c.trial.recovery?c:c.alternative,off=on===c?c.alternative:c;
      const change=(k)=>on[k]-off[k];
      node(box,'p',c.trial.eligible?'Recovery gained '+change('matched')+' matches and added '+change('extra')+' extra counts. '+c.trial.eligible+' updates met the rate and camera checks.':'Recovery had no qualifying updates. Repeat with all views within 150 ms at 7+ updates/s.',!c.trial.eligible||change('extra')>0?'warning':'');
    }
    if(multiple)node(box,'p','The last two columns compare the same observer taps with each row. Other only shows crossings the combined map may have missed. Close taps are approximate. Views can cover different areas. Never add the rows.');
    if(v.checkCurrent&&!c.trial?.reason){
      for(const warning of issues(c))node(box,'p',warning,'warning');
      if(multiple&&(!c.incoming.manual||!c.outgoing.manual))
        node(box,'p','Repeat the walk with taps in both directions.','warning');
    }
  }
  async function showPast(){
    const event=v.event,rows=await call('checks');
    if(event!==v.event)return;
    const box=$('pastChecks');box.replaceChildren();
    if(!rows.length){node(box,'p','No checks saved for this event.');return;}
    const table=node(box,'table');
    const head=node(node(table,'thead'),'tr');
    for(const k of ['Ended','Check','Status','Cameras','Observer in / out','App in / out','Visitor F1','Staff F1'])node(head,'th',k);
    const body=node(table,'tbody');
    for(const r of rows){
      const row=node(body,'tr'),m=r.trial;
      for(const val of [new Date(1000*r.stamp).toLocaleString(),m?.scenario||'Legacy',m?m.reason||'Complete':'Unknown',
        m?.cameras??'—',r.incoming.manual+' / '+r.outgoing.manual,r.incoming.detected+' / '+r.outgoing.detected,
        f1(r),f1(r.staff)])node(row,'td',val);
    }
    node(box,'small','Latest 12 checks. In and out columns show visitors. Save CSV for every check and separate staff counts.');
  }
  $('checkArchive').ontoggle=()=>{if($('checkArchive').open)showPast().catch(e=>tell(e.message,true));};
  function paintTally(t){
    buttons.forEach((b,i)=>b.querySelector('b').textContent=t.totals[i]);
    const total=t.totals.reduce((a,b)=>a+b,0);
    $('tapCount').textContent=total+' recorded'+(t.queue.length?' · '+t.queue.length+' pending':'');
    $('undoTap').disabled=t.finishing||(!total&&!t.queue.length);
    $('finishTrial').disabled=t.finishing;
    buttons.forEach((b,i)=>b.disabled=t.finishing||(t.visitorOnly&&i>1));
  }
  function showObserver(info){
    if(!info){
      if(currentTrial){
        currentTrial=null;
        observer.close();
        if($('checkArchive').open)showPast().catch(e=>tell(e.message,true));
        $('trialStatus').scrollIntoView({block:'center'});
      }
      return;
    }
    if(currentTrial?.id!==info.id){
      currentTrial={...info,queue:[],busy:false,finishing:false,revision:v.revision,event:v.event};
      chooseSize(1);
      $('tapStaffIn').hidden=$('tapStaffOut').hidden=!!info.visitorOnly;
      $('trialContext').textContent=info.scenario+' · Staff matching '+info.mode.toLowerCase();
      $('tallyError').textContent='';
      if(!observer.open)observer.showModal();
    }
    const t=currentTrial;
    if(!t.busy&&info.sequence>=t.sequence){
      t.sequence=info.sequence;t.totals=info.totals;
    }
    $('timeLeft').textContent=Math.floor(info.remaining/60)+':'+String(info.remaining%60).padStart(2,'0')+' left';
    paintTally(t);
  }
  // A tap must never disappear behind a slow state refresh. Serialize writes,
  // use a server-side sequence number, and never retry uncertain writes.
  async function submitTap(action,index){
    const t=currentTrial;
    if(!t||t.finishing)return;
    if(action==='finish-test')t.finishing=true;
    $('tallyError').textContent='';
    t.queue.push({action,index,count:groupSize});
    chooseSize(1);
    paintTally(t);
    if(t.busy)return;
    t.busy=true;
    try{
      while(t.queue.length&&t===currentTrial){
        const item=t.queue[0];
        const payload={event:t.event,revision:t.revision,id:t.id,sequence:t.sequence};
        if(item.action==='tap')Object.assign(payload,{count:item.count,staff:item.index>=2,inside:item.index%2===0});
        const ack=await call(item.action,payload);
        t.queue.shift();
        if(item.action==='finish-test')break;
        t.sequence=ack.sequence;
        t.totals=ack.totals;
        if(t===currentTrial)paintTally(t);
      }
    }catch(e){
      if(t===currentTrial){
        $('tallyError').textContent=e.message+' Check all four totals. '+t.queue.length+' actions unconfirmed.';
        t.queue.length=0;t.finishing=false;
      }
    }finally{
      t.busy=false;
      if(t===currentTrial)await refresh();
    }
  }
  buttons.forEach((b,i)=>b.onclick=()=>submitTap('tap',i));
  $('undoTap').onclick=()=>submitTap('undo-tap');
  $('finishTrial').onclick=()=>submitTap('finish-test');
  observer.oncancel=e=>{e.preventDefault();$('tallyError').textContent='Choose Finish check to save and resume map totals.';};
  observer.onkeydown=e=>{
    if(e.ctrlKey||e.metaKey||e.altKey||e.repeat)return;
    const i=['a','s','k','l'].indexOf(e.key.toLowerCase());
    if(i>=0)buttons[i].click();
    else if(/^[1-5]$/.test(e.key))chooseSize(Number(e.key));
    else if(e.key==='Backspace')$('undoTap').click();
    else return;
    e.preventDefault();
  };
  function renderCameras(){
    const signature=JSON.stringify([version,v.enabled,!!draft,v.maps,v.pairs,v.grid.map(c=>c.join('.')).join(),profiles().map(p=>[p.id,p.name,p.status,p.run])]);
    if(signature===deviceKey)return;
    deviceKey=signature;
    const rows=$('mapCameras');rows.replaceChildren();
    for(const p of profiles()){
      const m=v.maps[p.id],assigned=v.plan.cameras.includes(p.id);
      const row=node(rows,'div',null,'camEntry');
      const text=node(row,'div');
      node(text,'strong',p.name);
      const quality=m?(m.fit.model==='Objects'?'With '+(profile(m.fit.partner)?.name||'#'+m.fit.partner)+' by objects · '+m.fit.matches+' details · '+m.fit.error+' cm fit residual':
        m.origin!==p.id?'Via '+profile(m.origin)?.name:m.fit.matches+' points · '+m.fit.error+' cm fit residual'):'No map';
      node(text,'small',assigned?quality+' · '+(m?.ready?'Live':p.status):'Outside this event');
      if(!assigned){
        button(row,'Include',()=>save({cameras:[...v.plan.cameras,p.id]}),v.enabled||!!draft);
        continue;
      }
      button(row,m?'Remap':'Match',async()=>{
        await apply('mark',{camera:p.id,run:p.run});
        draft={kind:'register',pts:[]};deviceKey='';renderDrawing();
      },v.enabled||!!draft||!p.editable);
      button(row,v.plan.pins[p.id]?'Move pin':'Pin',()=>{
        $('layer').value='coverage';draft={kind:'pin',id:p.id,pts:[]};update(data);
      },v.enabled||!!draft);
      if(v.plan.anchors[p.id])button(row,'Clear',async()=>{
        const anchors={...v.plan.anchors};delete anchors[p.id];await save({anchors});
      },v.enabled||!!draft);
    }
    // Pairs matched by objects are placed together: some of their numbered details are marked on the plan.
    for(const pair of v.pairs||[]){
      const members=pair.ids.map(profile);
      const row=node(rows,'div',null,'camEntry pairEntry');
      const text=node(row,'div');
      node(text,'strong',pair.ids.map((id,k)=>members[k]?.name||'#'+id).join(' + '));
      const included=pair.ids.every(id=>v.plan.cameras.includes(id));
      node(text,'small','Matched by objects · '+(!included?'Include both cameras to place them':
        pair.placed?pair.marked+' of '+pair.count+' details marked on the plan'+(pair.level?' · Head height learned':
          ' · Have someone walk through the area both cameras see, to teach head height'):
        pair.stale?'Matched again since. Mark the details on the plan again':
        pair.marked?'Marked, but these cameras already have their own maps':'Not on the plan yet'));
      if(pair.placed){
        // What this setup can place, so the reach of each camera is plain before counting starts.
        const drawn=v.plan.boundary.length>0;
        const share=pairCoverage(v.grid,pair.ids,i=>!drawn||insideFloor(i));
        node(text,'small',(drawn?'Booth':'Plan')+' coverage · both cameras '+share.both+'% · one camera '+share.one+'%'+
          (pair.level?'':' (after head height is learned)')+' · not placed '+share.none+'%'+
          (share.none?'. See the Coverage layer for where.':''));
      }
      if(!included)continue;
      button(row,pair.marked||pair.stale?'Mark again':'Place on plan',async()=>{
        await apply('place',{pair:pair.ids,runs:members.map(p=>p.run)});
        deviceKey='';renderDrawing();
      },v.enabled||!!draft||!members.every(p=>p?.editable));
      if(pair.marked||pair.stale)button(row,'Clear',async()=>{
        const objects={...v.plan.objects};delete objects[[...pair.ids].sort((a,b)=>a-b).join('-')];await save({objects});
      },v.enabled||!!draft);
    }
    if(!profiles().some(p=>p.editable))node(rows,'small','Start a camera under Live to place it on the plan.');
  }
  function pairCoverage(grid,ids,inside){
    // Shares of the cells that count, by how many of the pair's cameras can place a person there.
    let both=0,one=0,total=0;
    grid.forEach((cell,i)=>{
      if(!inside(i))return;
      total++;
      const seen=ids.filter(id=>cell.includes(id)).length;
      if(seen===2)both++;else if(seen===1)one++;
    });
    const percent=n=>total?Math.round(100*n/total):0;
    return {both:percent(both),one:percent(one),none:total?100-percent(both)-percent(one):0};
  }
  function nextDetail(d,count,from){
    for(let k=1;k<=count;k++){
      const n=(from+k-1)%count+1;
      if(!d.numbers.includes(n))return n;
    }
    return 0;
  }
  function showZones(){
    const p=v.plan;
    $('floorWidth').value=(p.size[0]/100).toFixed(3);
    $('floorDepth').value=(p.size[1]/100).toFixed(3);
    const rows=$('zones');rows.replaceChildren();
    for(const [n,a] of p.areas.entries()){
      const row=node(rows,'div',null,'camEntry');
      node(row,'span',a.name+' · '+(a.kind==='staff'?'Staff':'Display'));
      button(row,'Remove',()=>save({areas:p.areas.filter((_,index)=>index!==n)}),v.enabled);
    }
  }
  function renderDrawing(){
    const mark=v.mark;
    if(mark?.objects&&draft?.kind!=='objects')draft={kind:'objects',pts:[],numbers:[],next:1};
    if(mark&&!draft)draft={kind:'register',pts:[]};
    if(!mark&&(draft?.kind==='register'||draft?.kind==='objects'))draft=null;
    $('planEdit').hidden=!draft;
    $('shapeTools').hidden=!!draft;
    $('drawShape').disabled=v.enabled;
    $('resizeRoom').disabled=!!draft||v.enabled;
    $('exampleRoom').disabled=!!draft||v.enabled;
    document.querySelector('main').classList.toggle('placing',!!mark);
    document.querySelector('main').classList.toggle('placingPair',!!mark?.objects);
    $('skipDetail').hidden=draft?.kind!=='objects';
    if(!draft)return;
    const n=draft.pts.length;
    $('undoCam').hidden=!mark||!!mark.objects;
    if(draft.kind==='objects'){
      $('saveShape').hidden=$('venueundoPlan').hidden=false;
      $('venueundoPlan').disabled=!n;
      $('skipDetail').disabled=!draft.next||n+1>=mark.objects.count;
      $('saveShape').disabled=n<4;
      $('saveShape').textContent='Place cameras';
      $('planStep').textContent=(draft.next?'Detail '+draft.next+' is numbered in both previews. Click where it is on this plan, or skip it. ':
        'Every detail is marked. ')+n+' of '+mark.objects.count+' marked · 4 or more needed. Spread them across the plan. Different heights are fine.';
      return;
    }
    $('saveShape').hidden=$('venueundoPlan').hidden=draft.kind==='pin';
    if(draft.kind==='pin'){
      $('planStep').textContent='Click the mount position for '+profile(draft.id).name+'. This pin is a visual note only.';
      return;
    }
    $('venueundoPlan').disabled=!n;
    $('saveShape').disabled=mark?(n<4||mark.image.length!==n):n<3;
    $('saveShape').textContent=mark?'Link camera':'Save shape';
    $('planStep').textContent=mark?'Click the same 4 or 5 details in '+profile(mark.camera)?.name+' and on this plan, in order. Camera '+mark.image.length+' · Plan '+n+'. Spread points across the floor.':n+' corners · Click each corner, then save to close the area.';
  }
  const token=()=>v.mark?{camera:v.mark.camera,run:v.mark.run}:{};
  listen('undoCam',()=>apply('undo',token()));
  listen('cancelPlan',async()=>{
    if(v.mark)await apply('cancel',token());
    draft=null;update(data);
  });
  $('venueundoPlan').onclick=()=>{
    $('planError').hidden=true;
    draft.pts.pop();
    if(draft.kind==='objects')draft.next=draft.numbers.pop();
    renderDrawing();draw();
  };
  $('skipDetail').onclick=()=>{draft.next=nextDetail(draft,v.mark.objects.count,draft.next);renderDrawing();};
  $('areaType').onchange=()=>{$('areaNameWrap').hidden=$('areaType').value==='boundary';};
  $('drawShape').onclick=()=>{
    draft={kind:$('areaType').value,name:$('venueareaName').value.trim(),pts:[]};
    if(draft.kind!=='boundary'&&!draft.name){draft=null;tell('Name this zone first.',true);return;}
    $('layer').value='coverage';tell('');update(data);
  };
  listen('saveShape',async()=>{
    const d=draft;
    if(v.mark?.objects)await apply('register',{...token(),floor:Object.fromEntries(d.numbers.map((n,k)=>[String(n),d.pts[k]]))},
      'Cameras placed. Have someone walk through the area both cameras see, so people only one camera sees can be placed too.');
    else if(v.mark)await apply('register',{...token(),image:v.mark.image,floor:d.pts},'Camera linked. Check the projected edges.');
    else if(d.kind==='boundary')await save({boundary:d.pts});
    else await save({areas:[...v.plan.areas,{kind:d.kind,name:d.name,points:d.pts}]});
    draft=null;update(data);
  });
  listen('resizeRoom',async()=>{
    const size=[$('floorWidth').valueAsNumber*100,$('floorDepth').valueAsNumber*100].map(n=>Math.round(n*10)/10);
    if(v.plan.boundary.length||v.plan.areas.length||Object.keys(v.plan.anchors).length||Object.keys(v.plan.pins).length||Object.keys(v.plan.objects||{}).length){
      if(!confirm('Changing dimensions removes drawn zones and map registrations for this event. Continue?'))return;
    }
    await save({size,anchors:{},pins:{},objects:{},areas:[],boundary:[]});
  });
  listen('exampleRoom',async()=>{
    const display=(name,l,t,r,b)=>({kind:'product',name,points:[[l,t],[r,t],[r,b],[l,b]]});
    await apply('new',{plan:{...v.plan,name:'L-shaped booth',size:[1219.2,670.5],pins:{},anchors:{},objects:{},hours:null,marker:'',
      boundary:[[755,0],[1219.2,0],[1219.2,670.5],[10,670.5],[10,440],[755,440]],
      areas:[display('Open A',925,0,1219.2,195),display('Open C',925,475,1219.2,670.5),
             display('Side counter',230,550,540,670.5)]}},
      'New event created. Display zones include estimated standing space. Check them and map your cameras.');
  });
  $('fitMap').onclick=()=>{
    $('floorView').classList.toggle('bigMap');
    $('fitMap').textContent=$('floorView').classList.contains('bigMap')?'Restore':'Expand';
  };
  function viewport(){
    const [w,h]=v.plan.size;
    const scale=Math.min(1190/w,650/h);
    return {left:(1300-w*scale)/2,top:(760-h*scale)/2,w:w*scale,h:h*scale,scale};
  }
  canvas.onclick=e=>{
    const r=canvas.getBoundingClientRect(),b=viewport();
    const x=((e.clientX-r.left)*1300/r.width-b.left)/b.scale,y=((e.clientY-r.top)*760/r.height-b.top)/b.scale;
    if(draft){
      $('planError').hidden=true;
      if(x<0||x>v.plan.size[0]||y<0||y>v.plan.size[1]||draft.pts.length>=(draft.kind==='objects'?16:v.mark?5:36))return;
      if(draft.kind==='objects'){
        if(!draft.next)return;
        draft.numbers.push(draft.next);
        draft.pts.push([Math.round(x*10)/10,Math.round(y*10)/10]);
        draft.next=nextDetail(draft,v.mark.objects.count,draft.next);
        renderDrawing();draw();
        return;
      }
      if(draft.kind==='pin'){
        attempt(()=>save({pins:{...v.plan.pins,[draft.id]:[Math.round(x*10)/10,Math.round(y*10)/10]}}));
        return;
      }
      draft.pts.push([Math.round(x*10)/10,Math.round(y*10)/10]);renderDrawing();draw();
    }else if($('layer').value==='edges'){
      const pts=v.plan.boundary;
      let selected='',nearest=26;
      pts.forEach(([ax,ay],n)=>{
        const [bx,by]=pts[(n+1)%pts.length],dx=bx-ax,dy=by-ay;
        const t=Math.max(0,Math.min(1,((x-ax)*dx+(y-ay)*dy)/(dx*dx+dy*dy)));
        const d=Math.hypot(x-ax-dx*t,y-ay-dy*t)*b.scale;
        if(d<nearest){nearest=d;selected=String(n);}
      });
      $('edgePick').value=selected;draw();
    }else if(v.active&&['dots','coverage'].includes($('layer').value)){
      if(v.recovery){tell('Restart map counting with overlap recovery off to mark staff.');return;}
      const hits=v.dots.filter(p=>Math.hypot(p.x-x,p.y-y)*b.scale<22);
      if(hits.length===1)attempt(()=>apply('staff',{key:hits[0].key},hits[0].staff?'Staff mark removed.':'Marked as staff for this track.'));
      else if(hits.length>1)tell('Overlapping dots. Wait for separation.',true);
    }
  };
  const palette=['#087d76','#4259cf','#af5922','#be4678','#00859c','#6a50b3','#907208','#49863b'];
  const edgeColors=['#ff8277','#ffcd65','#49e7bd'],edgeLabels=['Gap','One view','Two or more'];
  for(const id of ['edgeSource','edgeOmit','edgePick'])$(id).onchange=()=>draw();

  function edgeChoices(select,rows){
    const token=JSON.stringify(rows);
    if(select.dataset.choices===token)return;
    const current=select.value;
    select.dataset.choices=token;
    select.replaceChildren(...rows.map(([id,name])=>new Option(name,id)));
    if(rows.some(([id])=>String(id)===current))select.value=current;
  }

  function paintEdges(boundary,scale,visible){
    const spans=v.edgeSpans||{},all=Object.keys(spans).map(Number);
    const preset=JSON.stringify(boundary)==='[[755,0],[1219.2,0],[1219.2,670.5],[10,670.5],[10,440],[755,440]]';
    const names=['Open A','Back wall B','Open C','Left return','Core · bottom','Core · right'];
    edgeChoices($('edgePick'),[['','All edges'],...boundary.map((_,n)=>[n,preset?(n+1)+' · '+names[n]:'Edge '+(n+1)])]);
    edgeChoices($('edgeOmit'),[['','None'],...all.map(id=>[id,'#'+id+' '+(profile(id)?.name||'Camera')])]);
    const selected=$('edgePick').value,omitted=$('edgeOmit').value;
    const baseline=all.filter(id=>$('edgeSource').value==='mapped'||visible.has(id));
    const cams=baseline.filter(id=>String(id)!==omitted);
    let lost=0;
    const totals=[0,0,0],parts=[];
    const metres=n=>(n/100).toFixed(2)+' m';
    ctx.save();
    boundary.forEach(([x,y],n)=>{
      const [endX,endY]=boundary[(n+1)%boundary.length],dx=endX-x,dy=endY-y;
      const length=Math.hypot(dx,dy),active=selected===''||Number(selected)===n;
      const ids=baseline.filter(id=>spans[id][n]);
      const cuts=[...new Set([0,1,...ids.flatMap(id=>spans[id][n])])].sort((a,b)=>a-b);
      ctx.globalAlpha=active?1:.32;
      for(let k=1;k<cuts.length;k++){
        const a=cuts[k-1],b=cuts[k],mid=(a+b)/2;
        const before=ids.filter(id=>{const [lo,hi]=spans[id][n];return lo<=mid&&mid<=hi;});
        const views=before.filter(id=>String(id)!==omitted);
        if(active&&before.length&&!views.length)lost+=(b-a)*length;
        const level=Math.min(2,views.length);
        if(active){
          totals[level]+=(b-a)*length;
          if(selected!==''&&(b-a)*length>.01){
            const label=views.length?'#'+views.join(', #'):'Gap';
            const last=parts[parts.length-1];
            if(last?.label===label)last.end=b*length;
            else parts.push({start:a*length,end:b*length,label});
          }
        }
        ctx.strokeStyle=edgeColors[level];ctx.lineWidth=active?13:7;ctx.beginPath();
        ctx.moveTo((x+dx*a)*scale,(y+dy*a)*scale);ctx.lineTo((x+dx*b)*scale,(y+dy*b)*scale);ctx.stroke();
      }
    });
    ctx.globalAlpha=1;ctx.font='bold 21px system-ui';
    boundary.forEach(([x,y],n)=>{
      const [ex,ey]=boundary[(n+1)%boundary.length],cx=(ex+x)/2*scale,cy=(ey+y)/2*scale;
      if(Math.hypot(ex-x,ey-y)*scale<50&&selected!==String(n))return;
      ctx.beginPath();ctx.arc(cx,cy,18,0,Math.PI*2);ctx.fillStyle='#101e32';ctx.fill();
      ctx.strokeStyle=String(n)===selected?'#fff':'#8497aa';ctx.lineWidth=2;ctx.stroke();
      ctx.fillStyle='white';ctx.fillText(n+1,cx,cy+7);
    });
    if(selected!==''){
      const [x,y]=boundary[Number(selected)];
      ctx.fillStyle='#fff';ctx.beginPath();ctx.arc(x*scale,y*scale,10,0,2*Math.PI);ctx.fill();
    }
    ctx.restore();
    const stats=$('edgeStats');stats.replaceChildren();
    if(boundary.length)totals.forEach((m,i)=>node(stats,'span',edgeLabels[i]+' · '+metres(m),i===0&&m>.01?'gap':''));
    if(boundary.length&&omitted)node(stats,'span','New gap · '+metres(lost),lost>.01?'gap':'');
    $('edgeDetail').textContent=!boundary.length?'':!cams.length?'No cameras in this scenario.':
      selected===''?cams.length+(cams.length===1?' camera':' cameras')+' included. Click an edge for distances and camera numbers.':
      'From the white dot   ·   '+parts.map(p=>metres(p.start)+' – '+metres(p.end)+'  '+p.label).join('   /   ');
  }
  const heatModes={traffic:['Foot traffic','Cell entries'],dwell:['Dwell time','Seconds in cell'],
    flow:['Movement','Cell entries · net direction'],quiet:['Low activity','Fewer entries in covered cells']};
  let heatDay='',heatComparison='',heatSlot=null,heatMode='all',heatTimer;
  function heatSeries(intervals){
    const heat={},coverage=new Set(),max=[0,0];
    for(const d of intervals){
      for(const [key,stats] of Object.entries(d.heat||{})){
        const a=heat[key]??=[0,0,0,0];
        stats.forEach((n,i)=>a[i]+=n);
        for(let i=0;i<2;i++)max[i]=Math.max(max[i],a[i]);
      }
      if(d.coverage)for(let i=0;i<d.coverage.length;i++)if(d.coverage[i]==='1')coverage.add(i);
    }
    return {heat,coverage,max};
  }
  function insideFloor(i){
    const [cols,rows]=v.shape,[width,height]=v.plan.size;
    const x=(i%cols+.5)*width/cols,y=(Math.floor(i/cols)+.5)*height/rows;
    const points=v.plan.boundary;
    let inside=false;
    for(let a=0,b=points.length-1;a<points.length;b=a++){
      const [u,t]=points[a],[s,r]=points[b];
      if((t>y)!==(r>y)&&x<(s-u)*(y-t)/(r-t)+u)inside=!inside;
    }
    return inside;
  }
  const heatRamp=Array.from({length:256},(_,k)=>{
    const stops=[[50,102,214],[36,188,227],[26,211,171],[255,212,83],[255,79,60]];
    const f=k/255,n=f*4,i=Math.min(3,Math.floor(n));
    const rgb=stops[i].map((c,j)=>Math.round(c+(stops[i+1][j]-c)*(n-i)));
    return [...rgb,Math.round(255*(.6+.35*f)*Math.min(1,f*6))];
  });
  // Interpolate intensities before applying the palette. A single isolated
  // reading fades to zero at the adjacent cell centres. Never rescale a day.
  function heatField(values,cols,rows,steps,rgba){
    const width=cols*steps,height=rows*steps;
    // Monotone cubic interpolation preserves peaks without creating
    // rings, overshoots or a flat stripe through every sample centre.
    const slope=(a,b)=>a*b<=0?0:2*a*b/(a+b);
    function blend(samples,start,stride,length,x){
      const at=Math.max(0,Math.min(length-1,(x+.5)/steps-.5));
      const k=Math.floor(at),i=start+k*stride,t=at-k;
      const a=samples[i],b=k+1<length?samples[i+stride]:a;
      const left=k?slope(a-samples[i-stride],b-a):0;
      const right=k+2<length?slope(b-a,samples[i+2*stride]-b):0;
      return a+(b-a)*t*t*(3-2*t)+t*(1-t)*((1-t)*left-t*right);
    }
    const lines=new Float32Array(rows*width);
    for(let y=0;y<rows;y++)for(let x=0;x<width;x++)
      lines[y*width+x]=blend(values,y*cols,1,cols,x);
    for(let y=0;y<height;y++)for(let x=0;x<width;x++){
      const value=blend(lines,x,width,rows,y);
      rgba.set(heatRamp[Math.round(255*value)],4*(y*width+x));
    }
  }
  function paintAreas(ctx,series,mode,w,h,scale){
    const [cols,rows]=v.shape,quiet=mode==='quiet',index=mode==='dwell'?1:0;
    const max=Math.max(.01,series.max[index]),steps=11;
    const values=new Float32Array(cols*rows);
    for(let i=0;i<values.length;i++){
      const fraction=Math.sqrt((series.heat[i]?.[index]||0)/max);
      if(!quiet)values[i]=fraction;
      else if(series.coverage.has(i)&&insideFloor(i))values[i]=1-fraction;
    }
    const surface=document.createElement('canvas');
    surface.width=cols*steps;surface.height=rows*steps;
    const brush=surface.getContext('2d'),image=brush.createImageData(surface.width,surface.height);
    heatField(values,cols,rows,steps,image.data);
    brush.putImageData(image,0,0);
    ctx.save();
    ctx.beginPath();
    v.plan.boundary.forEach(([x,y],i)=>ctx[i?'lineTo':'moveTo'](x*scale,y*scale));
    ctx.closePath();ctx.clip();
    if(quiet){
      // A gradient is not evidence that a camera saw the neighbouring area.
      ctx.beginPath();
      for(const i of series.coverage)if(insideFloor(i))
        ctx.rect(i%cols*w/cols,Math.floor(i/cols)*h/rows,w/cols,h/rows);
      ctx.clip();
    }
    ctx.drawImage(surface,0,0,w,h);ctx.restore();
  }
  function dayMenu(select,days,caption,current){
    const token=JSON.stringify([caption,days]);
    if(select.dataset.options!==token){
      select.replaceChildren(new Option(caption,''),...days.map(day=>new Option(day,day)));
      select.dataset.options=token;
    }
    select.value=days.includes(current)?current:'';
    return select.value;
  }
  function pauseHeat(){
    clearInterval(heatTimer);heatTimer=null;$('heatPlay').textContent='Play intervals';
  }
  function heatIntervals(){
    return Object.keys(hist?.slots||{}).sort().filter(day=>day.startsWith(heatDay));
  }
  function selectHeat(mode){
    heatMode=mode;
    for(const b of all('[data-heat]'))b.setAttribute('aria-pressed',b.dataset.heat===mode);
    renderHeatmaps();
  }
  for(const b of all('[data-heat]'))b.onclick=()=>selectHeat(b.dataset.heat);
  $('heatStyle').onchange=()=>{renderHeatmaps();draw();};
  $('heatDay').onchange=()=>{
    heatDay=$('heatDay').value;
    if(!heatDay||heatComparison===heatDay)heatComparison='';
    pauseHeat();heatSlot=null;renderHeatmaps();
  };
  $('heatCompare').onchange=()=>{
    heatComparison=$('heatCompare').value;pauseHeat();heatSlot=null;renderHeatmaps();
  };
  $('heatReset').onclick=()=>{pauseHeat();heatSlot=null;renderHeatmaps();};
  $('heatSlider').oninput=()=>{
    pauseHeat();const n=$('heatSlider').valueAsNumber;
    heatSlot=n<heatIntervals().length?n:null;renderHeatmaps();
  };
  $('heatPlay').onclick=()=>{
    if(heatTimer){pauseHeat();return;}
    const next=()=>{
      if(page!=='heatmaps'||!hist||!heatIntervals().length){pauseHeat();return;}
      if(heatSlot==null||heatSlot>=heatIntervals().length-1)heatSlot=0;
      else heatSlot++;
      renderHeatmaps();
      if(heatSlot===heatIntervals().length-1)pauseHeat();
    };
    heatTimer=setInterval(next,1400);$('heatPlay').textContent='Pause';next();
  };
  function heatCard(parent,mode,label,series,hasInterval){
    const [title,unit]=heatModes[mode],card=node(parent,'article',null,'surface heatCard');
    const row=node(card,'div',null,'row');
    node(row,'h2',title+(label?' · '+label:''));
    button(row,heatMode==='all'?'Expand':'Overview',()=>selectHeat(heatMode==='all'?mode:'all'));
    const chart=node(card,'canvas');
    chart.width=1300;chart.height=760;chart.tabIndex=0;
    chart.setAttribute('aria-label',title+' '+label+'. Use arrow keys to inspect cells.');
    draw(chart,{...series,mode});
    const legend=node(card,'div',null,'colorKey');
    const maximum=series.max[mode==='dwell'?1:0];
    const end=mode==='dwell'?Number(maximum.toFixed(1))+' s':String(maximum);
    node(legend,'span',mode==='quiet'?end:'0');node(legend,'i');node(legend,'span',mode==='quiet'?'0':end);
    const note=node(card,'small');
    const hint=!hasInterval?'No recorded intervals. Start map counting on the Floor plan tab.':
      mode==='quiet'&&!series.coverage.size?'Coverage was not recorded during this period.':
      !maximum&&mode!=='quiet'?'No activity recorded for this layer.':unit+' · Point or use arrow keys for recorded values.';
    note.textContent=hint;
    const [cols,rows]=v.shape;
    let x=Math.floor(cols/2),y=Math.floor(rows/2);
    function inspect(){
      if(x<0||x>=cols||y<0||y>=rows){note.textContent=hint;return;}
      const i=y*cols+x,[n,seconds]=series.heat[i]||[0,0];
      note.textContent='Cell '+(x+1)+' × '+(y+1)+'   ·   '+n+' entries   ·   '+seconds.toFixed(1)+' s'+
        (series.coverage.has(i)?'':'   ·   No recorded coverage');
    }
    chart.onpointermove=e=>{
      const r=chart.getBoundingClientRect(),b=viewport();
      x=Math.floor(((e.clientX-r.left)*1300/r.width-b.left)/b.w*cols);
      y=Math.floor(((e.clientY-r.top)*760/r.height-b.top)/b.h*rows);inspect();
    };
    chart.onpointerleave=chart.onblur=()=>{note.textContent=hint;};
    chart.onkeydown=e=>{
      if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key))return;
      e.preventDefault();
      x=Math.max(0,Math.min(cols-1,x+(e.key==='ArrowRight')-(e.key==='ArrowLeft')));
      y=Math.max(0,Math.min(rows-1,y+(e.key==='ArrowDown')-(e.key==='ArrowUp')));inspect();
    };
  }
  function renderHeatmaps(){
    if(!v||page!=='heatmaps')return;
    const days=Object.keys(hist?.days||{}).sort();
    heatDay=dayMenu($('heatDay'),days,'All event days',heatDay);
    heatComparison=dayMenu($('heatCompare'),days.filter(d=>d!==heatDay),'No comparison',heatComparison);
    $('heatCompare').disabled=!heatDay||days.length<2;
    const slots=heatIntervals(),key=slots[heatSlot];
    const values=(key?[key]:slots).map(k=>hist.slots[k]);
    const series=heatSeries(values),groups=[[heatComparison?heatDay:'',series,values.length]];
    if(heatComparison){
      const comparisonValues=Object.entries(hist.slots).filter(([k])=>k.startsWith(heatComparison)&&
        (!key||k.slice(11)===key.slice(11))).map(([,value])=>value);
      const second=heatSeries(comparisonValues);
      series.max=second.max=series.max.map((n,i)=>Math.max(n,second.max[i]));
      groups.push([heatComparison,second,comparisonValues.length]);
    }
    $('heatTotals').textContent=summary(values,'entered')+' in   /   '+summary(values,'departed')+' out   ·   '+
      values.length+' recorded intervals'+(heatComparison?' on '+heatDay:'');
    $('heatTime').textContent=key?key+' · 15 minutes':'Whole period · Choose a day to compare matching time slots';
    $('heatSlider').max=slots.length;$('heatSlider').value=key?heatSlot:slots.length;
    for(const id of ['heatPlay','heatSlider','heatReset'])$(id).disabled=!slots.length;
    const board=$('heatBoard');
    board.replaceChildren();board.classList.toggle('heatFull',heatMode!=='all'&&!heatComparison);
    for(const mode of heatMode==='all'?Object.keys(heatModes):[heatMode]){
      for(const group of groups)heatCard(board,mode,...group);
    }
    $('heatExplain').textContent=($('heatStyle').value==='areas'?'Gradients blend nearby readings. Point to see the original values. ':'')+'Each cell measures visits to that part of the floor. A visitor can enter multiple cells. Arrows show net motion. Low activity highlights quiet areas inside the perimeter with recorded camera coverage. Blank areas may be unseen. Comparisons use the same color scale per layer. Playback skips unrecorded intervals.';
  }
  function draw(target=null,display=null){
    if(!v)return;
    const ctx=(target||canvas).getContext('2d');
    const p=v.plan,{left,top,w,h,scale}=viewport(),[cols,rows]=v.shape;
    ctx.fillStyle='#101e32';ctx.fillRect(0,0,1300,760);
    ctx.save();ctx.translate(left,top);
    ctx.fillStyle='#213650';ctx.fillRect(0,0,w,h);
    if(art){ctx.globalAlpha=.65;ctx.drawImage(art,0,0,w,h);ctx.globalAlpha=1;}
    const mode=display?.mode||$('layer').value;
    const historyMode=!['dots','coverage','edges'].includes(mode);
    if(!display)$('edgeCheck').hidden=mode!=='edges';
    const series=display||heatSeries(historyMode?filterHistory(true):[]);
    const {heat,coverage}=series;
    const index=mode==='dwell'?1:0;
    const max=Math.max(.01,series.max[index]);
    const cw=w/cols,ch=h/rows;
    const smooth=historyMode&&$('heatStyle').value==='areas';
    if(smooth)paintAreas(ctx,series,mode,w,h,scale);
    let gaps=0;
    const visible=new Set(Object.entries(v.maps).filter(([,m])=>m.ready).map(([k])=>Number(k)));
    for(let i=0;i<cols*rows;i++){
      const x=(i%cols)*cw,y=Math.floor(i/cols)*ch;
      const cell=v.grid[i].filter(id=>visible.has(id));
      if(!cell.length)gaps++;
      if(mode==='coverage'){
        ctx.fillStyle=cell.length===0?'#dd5f562d':cell.length>1?'#42d4baad':palette[p.cameras.indexOf(cell[0])%8]+'90';
        ctx.fillRect(x,y,cw,ch);
      }else if(historyMode){
        const a=heat[i]||[0,0,0,0],percent=a[index]/max;
        if(mode==='quiet'&&(!coverage.has(i)||!insideFloor(i)))continue;
        const intensity=mode==='quiet'?1-Math.sqrt(percent):Math.sqrt(percent);
        if(!smooth&&intensity>0){
          const [r,g,b,alpha]=heatRamp[Math.round(255*intensity)];
          ctx.fillStyle='rgba('+[r,g,b,alpha/255].join(',')+')';
          ctx.fillRect(x+.5,y+.5,Math.max(1,cw-1),Math.max(1,ch-1));
        }
        if(mode==='flow'&&(!smooth||insideFloor(i))&&Math.hypot(a[2],a[3])>5){
          ctx.save();ctx.translate(x+cw/2,y+ch/2);ctx.rotate(Math.atan2(a[3],a[2]));
          ctx.strokeStyle='white';ctx.lineWidth=2;ctx.beginPath();ctx.moveTo(-9,0);ctx.lineTo(9,0);
          ctx.lineTo(3,-5);ctx.moveTo(9,0);ctx.lineTo(3,5);ctx.stroke();ctx.restore();
        }
      }
    }
    ctx.lineWidth=1;ctx.strokeStyle='#ffffff29';
    if(!smooth)for(const [d,k] of [[w,0],[h,1]])for(let n=0;n<d;n+=100*scale){
      ctx.beginPath();ctx.moveTo(k?0:n,k?n:0);ctx.lineTo(k?w:n,k?n:h);ctx.stroke();
    }
    ctx.strokeStyle='#b5c5d6';ctx.strokeRect(0,0,w,h);
    ctx.font='24px system-ui';ctx.fillStyle='#e7f0ff';ctx.textAlign='center';
    ctx.fillText((p.size[0]/100).toFixed(3)+' m',w/2,-16);
    ctx.save();ctx.translate(-18,h/2);ctx.rotate(-Math.PI/2);ctx.fillText((p.size[1]/100).toFixed(3)+' m',0,0);ctx.restore();
    function polygon(pts,color,name='',editing=false,labels=null){
      if(!pts.length)return;
      ctx.strokeStyle=color;ctx.lineWidth=4;ctx.beginPath();
      pts.forEach(([x,y],k)=>ctx[k?'lineTo':'moveTo'](x*scale,y*scale));
      if(!editing)ctx.closePath();
      if(!editing&&name&&!historyMode){ctx.fillStyle=color+'35';ctx.fill();}
      if(!editing||!v.mark)ctx.stroke();
      if(name){
        const x=summary(pts,0)*scale/pts.length,y=summary(pts,1)*scale/pts.length;
        ctx.strokeStyle='#0b1e36';ctx.lineWidth=6;ctx.strokeText(name,x,y);
        ctx.fillStyle='white';ctx.fillText(name,x,y);
      }
      if(editing)pts.forEach(([x,y],i)=>{
        ctx.fillStyle=color;ctx.beginPath();ctx.arc(x*scale,y*scale,17,0,2*Math.PI);ctx.fill();
        ctx.fillStyle='#121f34';ctx.fillText(labels?labels[i]:i+1,x*scale,y*scale+8);
      });
    }
    polygon(p.boundary,'#65deff');
    p.areas.forEach(z=>polygon(z.points,z.kind==='staff'?'#ffb25c':'#db9aff',z.name));
    if(mode==='coverage')for(const [id,[x,y]] of Object.entries(p.pins)){
      ctx.beginPath();ctx.arc(x*scale,y*scale,22,0,2*Math.PI);
      ctx.fillStyle=palette[p.cameras.indexOf(Number(id))];ctx.fill();
      ctx.strokeStyle='white';ctx.lineWidth=2;ctx.stroke();
      ctx.fillStyle='white';ctx.fillText(id,x*scale,y*scale+8);
    }
    if(mode==='edges')paintEdges(p.boundary,scale,visible);
    if(draft)polygon(draft.pts,'#fadb72','',true,draft.numbers);
    if(!historyMode&&mode!=='edges')for(const dot of v.dots){
      ctx.beginPath();ctx.arc(dot.x*scale,dot.y*scale,11,0,2*Math.PI);
      ctx.fillStyle=dot.staff?'#ffbf56':dot.inside?'#85ffdb':'#c2cde0';ctx.fill();
      ctx.strokeStyle='#091929';ctx.lineWidth=3;ctx.stroke();
      if(dot.review||dot.automatic){
        ctx.beginPath();ctx.arc(dot.x*scale,dot.y*scale,20,0,2*Math.PI);
        ctx.strokeStyle=dot.automatic?'#ffbf56':'#da9aff';ctx.lineWidth=5;ctx.stroke();
      }
    }
    ctx.restore();
    if(display)return;
    const labels=$('venuelegend');labels.replaceChildren();
    const key=(color,title)=>{
      const tag=node(labels,'span',title);
      const icon=node(tag,'i');icon.style.backgroundColor=color;
    };
    if(mode==='edges'){
      edgeLabels.forEach((label,n)=>key(edgeColors[n],label));
      $('mapNote').textContent=p.boundary.length?'Each view must see 40 cm on both sides of the line. Includes walls. Check open edges in person for furniture and blind spots. Simulating an outage leaves counting unchanged.':'Draw the booth perimeter and map the cameras to check both sides of each line.';
      return;
    }
    if(mode==='coverage'){
      p.cameras.forEach((id,n)=>key(palette[n],'#'+id+' '+(profile(id)?.name||'')));
      key('#42d4ba','Overlap');key('#b95a60','Uncovered');
    }else if(mode==='dots'){key('#85ffdb','Visitor');key('#ffbf56','Staff');key('#c2cde0','Outside');}
    else{key('#367edc','Low');key('#ff5842','High');}
    if(v.review.automatic&&!historyMode)key('#ffbf56','Amber ring · automatic staff match · click for future crossings');
    else if(v.review.scanning&&!historyMode)key('#da9aff','Possible staff · click to confirm');
    $('mapNote').textContent=historyMode?
      (Object.keys(heat).length?'Explore all four views in Heatmaps. Low activity requires recorded coverage.':'No recorded activity in this period.'):
      (v.enabled&&!v.active?'Event hours are closed. ':draft?'Click the floor to mark points. ':'')+
      Math.round(100*(1-gaps/cols/rows))+'% estimated live floor coverage. Furniture and people may block the view. Grid spacing is 1 m.';
  }
  async function download(format,content){
    const native=window.counterDesktop?.save||window.webkit?.messageHandlers?.saveCounts;
    if(native){
      const packet={format,content};
      const ok=await (window.counterDesktop?.save?native(packet):native.postMessage(packet));
      tell(ok?'Saved locally.':'Save cancelled.');
      return;
    }
    const payload=['xlsx','pdf'].includes(format)?Uint8Array.from(atob(content),v=>v.charCodeAt(0)):content;
    const a=document.createElement('a');
    a.href=URL.createObjectURL(new Blob([payload]));a.download='People Counter.'+format;a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),10000);
  }
  async function showPhoto(content){
    const id=v.event;
    let result=null;
    if(content){
      if(typeof content!=='string'||content.length>1500000||!content.startsWith('/9j/'))throw Error('Use a smaller JPEG floor plan.');
      const blob=new Blob([Uint8Array.from(atob(content),c=>c.charCodeAt(0))],{type:'image/jpeg'});
      result=await createImageBitmap(blob);
    }
    if(v.event!==id)return;
    art?.close?.();art=result;photo=content;
    $('clearImage').hidden=!art;
    if(page==='plan'||page==='insights')draw();
    if(page==='heatmaps')renderHeatmaps();
  }
  async function fetchArt(){
    const id=v.event,content=await call('background');
    if(v.event===id)await showPhoto(content);
  }
  async function storeArt(content){
    const event=v.event;
    await showPhoto(content);
    for(let i=0;i<Math.max(1,content.length);i+=11000){
      if(event!==v.event)throw Error('The active event changed.');
      await call('art',{chunk:content.slice(i,i+11000),offset:i,done:i+11000>=content.length});
    }
    tell('Floor image updated.');
  }
  function fileInput(id,action){
    $(id).onchange=()=>{
      const file=$(id).files[0];$(id).value='';
      if(file)attempt(()=>action(file));
    };
  }
  fileInput('floorImage',async f=>{
    if(!['image/jpeg','image/png'].includes(f.type)||f.size>12000000)throw Error('Choose a PNG or JPEG under 12 MB.');
    const bitmap=await createImageBitmap(f);
    const s=Math.min(1,1500/Math.max(bitmap.width,bitmap.height));
    const target=document.createElement('canvas');target.width=bitmap.width*s;target.height=bitmap.height*s;
    const g=target.getContext('2d');g.fillStyle='white';g.fillRect(0,0,target.width,target.height);
    g.drawImage(bitmap,0,0,target.width,target.height);bitmap.close();
    await storeArt(target.toDataURL('image/jpeg',.78).split(',')[1]);
  });
  listen('clearImage',()=>storeArt(''));
  function assignCameras(preserve=false){
    const current=preserve?all('#assign input:checked').map(c=>Number(c.value)):v.plan.cameras;
    showIds=JSON.stringify(profiles().map(p=>[p.id,p.name]));
    $('assign').replaceChildren();
    for(const camera of profiles()){
      const row=node($('assign'),'label',null,'tick');
      const input=node(row,'input');input.type='checkbox';input.value=camera.id;input.checked=current.includes(camera.id);
      node(row,'span',camera.name);
    }
  }
  listen('copyDay',()=>{
    const rows=all('#windows .hoursRow').filter(row=>row.children[0].checked);
    for(const row of rows.slice(1))for(const i of [2,3])row.children[i].value=rows[0].children[i].value;
  });
  function dailyStatus(){
    const d=v.daily;
    $('dailySetup').hidden=!faceBridge||!d;
    $('dailyBanner').hidden=!d?.armed&&!d?.alert;
    if(!d)return;
    const next=d.next?'Next opening '+d.next:'No further openings';
    const out=d.out||[],partial=d.phase==='Counting'&&d.cameras[0]<d.cameras[1];
    $('dailyState').textContent='Daily startup · '+d.phase+(partial?' with '+d.cameras[0]+' of '+d.cameras[1]+' cameras':'');
    $('dailyOff').hidden=!d.armed;
    $('dailyBanner').classList.toggle('dailyWarning',d.alert||d.phase==='Retrying'||out.length>0);
    $('dailyNote').hidden=d.alert&&!d.message;
    $('dailyNote').textContent=[d.message,...out.map(c=>c.reason+(c.retry!=null?' Retry in '+c.retry+'s.':'')),d.retry?'Retry in '+d.retry+'s':d.phase==='Counting'?'Staff exclusion on':next].filter(Boolean).join(' ');
    $('dailyStop').hidden=!d.canStop;
    actionButtons('dailyHeld',out.filter(c=>c.held).map(c=>['Check camera #'+c.camera+' again',
      ()=>apply('daily-recheck',{camera:c.camera})]));
    $('dailyEnable').hidden=d.armed;
    const dirtyHours=$('timed').checked!==!!v.plan.hours||($('timed').checked&&
      ($('begins').value!==v.plan.hours?.first||$('ends').value!==v.plan.hours?.last||
       JSON.stringify(readDays())!==JSON.stringify(v.plan.hours?.days)));
    const dirty=dirtyHours||$('showName').value!==v.plan.name||
      JSON.stringify(all('#assign input:checked').map(c=>Number(c.value)).sort())!==JSON.stringify([...v.plan.cameras].sort());
    $('dailyEnable').disabled=!d.digest||dirty;
    $('dailyPlan').textContent=d.armed?next:d.prompt||'';
    $('dailyCameras').textContent=v.plan.cameras.map(i=>'#'+i+' '+profile(i)?.name).join('   ·   ');
    $('dailyHelp').textContent=d.armed?'Disable daily startup to change the setup.':
      dirty?'Save your event details before enabling. Pause the map first if it is running.':[d.message,d.needs||'Review the saved schedule above. Starting now will take over all listed cameras.'].filter(Boolean).join(' ');
    $('dailyRecent').replaceChildren();
    for(const [stamp,msg] of d.recent||[])node($('dailyRecent'),'small',new Date(stamp*1000).toLocaleString()+' · '+msg);
    for(const id of ['copyDay','saveEvent','newEvent','copyEvent','restoreEvent','saveStaff'])$(id).disabled=d.armed;
    $('loadArchive').disabled=d.armed||v.enabled;
    for(const el of all('#eventList button'))el.disabled=d.armed||v.enabled||el.textContent==='Active';
    for(const el of all('#assign input,#windows input,#begins,#ends,#timed,#showName,#brandText,#shortVisit,#engaged'))el.disabled=d.armed;
  }
  listen('dailyEnable',async()=>{
    dailyStatus();
    if(!faceBridge||$('dailyEnable').disabled||document.body.classList.contains('wide'))return;
    const request={slot:0,run:v.event,revision:v.revision,action:'daily-enable',digest:v.daily.digest,prompt:v.daily.prompt};
    const ok=await (typeof faceBridge==='function'?faceBridge(request):faceBridge.postMessage(request));
    tell(ok?'':'Daily startup cancelled.');
    await refresh();
  });
  function showBackup(){
    const b=v.backup;
    $('backupStatus').classList.toggle('warning',!!b.error);
    $('backupStatus').textContent=b.error||(!b.folder?(faceBridge?'Off. Choose a folder or USB stick to turn it on.':'Available in the Windows and Mac apps.'):
      (b.busy?'Saving to ':b.last?'Last saved '+new Date(b.last*1000).toLocaleString()+' in ':'On. Nothing to save yet. Folder: ')+b.folder);
    $('backupFolder').hidden=!faceBridge;
    $('backupFolder').textContent=b.folder?'Change folder':'Choose folder';
    $('backupNow').hidden=$('backupOff').hidden=!b.folder;
    $('backupNow').disabled=b.busy;
  }
  listen('backupFolder',async()=>{
    const request={slot:0,run:v.event,action:'backup-folder'};
    await (typeof faceBridge==='function'?faceBridge(request):faceBridge.postMessage(request));
    await refresh();
  });
  listen('backupNow',()=>apply('backup-now'));
  listen('backupOff',()=>apply('backup-off',{},'Automatic backup is off. Files already saved stay in the folder.'));
  function showAlerts(a){
    $('alertPair').hidden=!a||a.on&&!a.problem;
    $('alertActions').hidden=!a?.on;
    $('alertShare').hidden=!a?.on;
    $('shareWatched').hidden=!a?.watched;
    if(a?.on){$('shareCounts').checked=a.counts;$('sharePictures').checked=a.pictures;}
    $('alertStatus').classList.toggle('warning',!!a?.problem);
    $('alertStatus').textContent=!a?'Not available here.':!a.on?'Off.':
      [a.message||(a.ok?'On'+(a.name?' as “'+a.name+'”.':'.'):'Connecting…'),
       a.ok&&a.phones===0?'No phone gets alerts yet. Open GameReady Check-in on your phone and turn on alerts.':
       a.ok&&a.phones?a.phones+(a.phones===1?' phone gets':' phones get')+' alerts.':''].filter(Boolean).join(' ');
  }
  async function alertCommand(action,fields={}){
    await api('/alerts',{action,...fields});
    await refresh();
  }
  listen('alertConnect',async()=>{
    await alertCommand('pair',{code:$('alertCode').value});
    $('alertCode').value='';tell('');
  });
  listen('alertTest',()=>alertCommand('test'));
  const share=()=>alertCommand('share',{counts:$('shareCounts').checked,pictures:$('sharePictures').checked});
  $('shareCounts').onchange=()=>share().catch(e=>tell(e.message,true));
  $('sharePictures').onchange=()=>{
    if($('sharePictures').checked&&!confirm('Let signed-in GameReady staff with People Counter access see these cameras? The pictures show your visitors.')){
      $('sharePictures').checked=false;return;
    }
    share().catch(e=>tell(e.message,true));
  };
  listen('alertRemove',async()=>{
    if(confirm('Disconnect GameReady? Counts, cameras and phone alerts from this computer stop. You need a new pairing code to connect again.'))await alertCommand('remove');
  });
  listen('problemReport',async()=>{
    const {id}=await api('/problem-report',{});
    await download(id.format,id.content);
  });
  listen('dailyStop',()=>apply('daily-stop'));
  listen('dailyOff',()=>apply('daily-disable'));
  function initEvent(){
    const p=v.plan;
    $('showName').value=p.name;$('brandText').value=p.brand;
    $('shortVisit').value=p.minimum;$('engaged').value=p.engaged;
    $('uniform').checked=!!p.marker;$('shirt').value='#'+(p.marker||'db278d');
    assignCameras();
    $('timed').checked=!!p.hours;$('venuedates').hidden=!p.hours;
    $('begins').value=p.hours?.first||'';$('ends').value=p.hours?.last||'';
    $('windows').replaceChildren();
    ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].forEach((day,n)=>{
      const row=node($('windows'),'div',null,'hoursRow');
      const check=node(row,'input');check.type='checkbox';check.checked=p.hours?!!p.hours.days[n]:true;
      check.setAttribute('aria-label',day);node(row,'b',day);
      ['09:00','17:00'].forEach((value,k)=>{
        const input=node(row,'input');input.type='time';input.value=p.hours?.days[n]?.[k]||value;
        input.setAttribute('aria-label',day+(k?' closing':' opening'));
      });
    });
    comparison=null;
    $('eventList').replaceChildren();$('versus').replaceChildren(new Option('Select an event',''),new Option('This event','same'));
    for(const event of v.events){
      const row=node($('eventList'),'div',null,'camEntry');node(row,'strong',event.name);
      const selected=v.event===event.id;
      button(row,selected?'Active':'Open',()=>apply('switch',{key:event.id}),selected||v.enabled);
      if(!selected)$('versus').add(new Option(event.name,event.id));
    }
    $('compareResult').replaceChildren();
  }
  $('timed').onchange=()=>{$('venuedates').hidden=!$('timed').checked;};
  const readDays=()=>all('#windows .hoursRow').map(row=>row.children[0].checked?[row.children[2].value,row.children[3].value]:null);
  listen('saveEvent',()=>{
    const cameras=all('#assign input:checked').map(c=>Number(c.value));
    const anchors=Object.fromEntries(Object.entries(v.plan.anchors).filter(([k])=>cameras.includes(Number(k))));
    const pins=Object.fromEntries(Object.entries(v.plan.pins).filter(([k])=>cameras.includes(Number(k))));
    const hours=$('timed').checked?{first:$('begins').value,last:$('ends').value,
      days:readDays()}:null;
    return save({name:$('showName').value,brand:$('brandText').value,cameras,anchors,pins,hours,
      minimum:$('shortVisit').valueAsNumber,engaged:$('engaged').valueAsNumber});
  });
  listen('saveStaff',()=>save({marker:$('uniform').checked?$('shirt').value.slice(1):''}));
  listen('newEvent',()=>apply('new',{plan:{...v.plan,name:'New event',cameras:[],hours:null,anchors:{},pins:{},objects:{},areas:[],marker:'',boundary:[]}},'Name the new event and assign its cameras.'));
  listen('copyEvent',async()=>{
    const image=photo;
    await apply('new',{plan:{...v.plan,name:v.plan.name.slice(0,46)+' copy'}},'Copied the setup. Check positions before counting.');
    if(image)await storeArt(image);
  });
  listen('backupEvent',()=>download('json',JSON.stringify({format:'people-counter-layout-1',plan:v.plan,image:photo})));
  fileInput('restoreEvent',async f=>{
    if(f.size>1600000)throw Error('Setup file is too large.');
    const config=JSON.parse(await f.text());
    if(config.format!=='people-counter-layout-1'||!config.plan)throw Error('Choose a People Counter setup file.');
    await apply('new',{plan:{pins:{},...config.plan}},'Setup restored as a new event. Verify assigned cameras.');
    if(config.image)await storeArt(config.image);
  });
  async function loadHistory(){
    const id=v.event;
    historyAt=Date.now();
    const result=await call('history',{key:id});
    if(id!==v.event)return;
    hist=result;stationTime=result.localDay;
    const pick=$('dayPick'),prior=pick.value;
    pick.replaceChildren(new Option('All event days',''),...Object.keys(hist.days).sort().map(day=>new Option(day,day)));
    if(hist.days[prior])pick.value=prior;
    renderAnalytics();
    if(page==='heatmaps')renderHeatmaps();
    if(page==='events')showReports();
    if(page==='stations')renderStations();
  }
  function keys(){
    const filter=page==='insights'?$('dayPick').value:'';
    return Object.keys(hist?.slots||{}).sort().filter(k=>k.startsWith(filter));
  }
  function filterHistory(forMap=false){
    const ks=keys();
    return (forMap&&slot!=null?ks.slice(slot,slot+1):ks).map(k=>hist.slots[k]);
  }
  const adjustments=[['staffIn','entered',true,false],['staffOut','departed',false,false],
                     ['restoreIn','moved_in',true,true],['restoreOut','moved_out',false,true],
                     ['guestIn','auto_in',true,false,true],['guestOut','auto_out',false,false,true],
                     ['redoIn','restored_in',true,true,true],['redoOut','restored_out',false,true,true]];
  function showInterval(){
    const row=hist?.slots[$('correctSlot').value];
    $('correctCounts').textContent=row?'Visitors '+row.entered+' in / '+row.departed+' out · Staff '+
      row.staff_in+' in / '+row.staff_out+' out · Moved '+row.moved_in+' in / '+row.moved_out+' out':'No recorded intervals';
    $('restoreAuto').hidden=!row||!(row.auto_in||row.auto_out);
    $('autoCounts').textContent=row?row.auto_in+' entries and '+row.auto_out+' exits excluded · '+
      row.restored_in+' entries and '+row.restored_out+' exits restored to visitors':'';
    for(const [id,k,inside,undo] of adjustments){
      const restored=inside?'restored_in':'restored_out';
      $(id).disabled=!row||row[k]-(undo?0:row[restored])<=0;
    }
  }
  $('correctSlot').onchange=showInterval;
  for(const [id,,inside,undo,restore=false] of adjustments)listen(id,async()=>{
    await call('correct',{inside,undo,restore,slot:$('correctSlot').value});
    await refresh();await loadHistory();tell('Staff and visitor totals updated.');
  });
  function renderAnalytics(){
    const select=$('correctSlot'),labels=keys().reverse();
    if(select.dataset.signature!==JSON.stringify(labels)){
      const selected=select.value;
      select.dataset.signature=JSON.stringify(labels);
      select.replaceChildren(...labels.map(k=>new Option(k,k)));
      if(labels.includes(selected))select.value=selected;
    }
    showInterval();
    const values=filterHistory(),read=k=>summary(values,k),complete=read('complete');
    const m=$('conversion');m.replaceChildren();
    line(m,'Entries / exits',read('entered')+' / '+read('departed'));
    line(m,'Recovered in / out',read('recovered_in')+' / '+read('recovered_out'));
    line(m,'Outside passes',read('passers'));
    line(m,'Capture rate',percent(read('entered'),read('passers')+read('entered')));
    line(m,'Completed visits',complete);
    line(m,'Average stay',complete?Math.round(read('seconds')/complete)+' s':'—');
    line(m,'Short stays',percent(read('bounce'),complete));
    line(m,'Qualified visits',read('qualified'));
    line(m,'Engagement rate',percent(read('engaged'),complete));
    line(m,'Incomplete stays',read('incomplete'));
    line(m,'Staff in / out',read('staff_in')+' / '+read('staff_out'));
    line(m,'Auto-excluded in / out',(read('auto_in')-read('restored_in'))+' / '+(read('auto_out')-read('restored_out')));
    line(m,'Visitors restored in / out',read('restored_in')+' / '+read('restored_out'));
    line(m,'Merged samples',read('merged'));line(m,'Uncertain samples',read('uncertain'));
    const prod=new Map();
    for(const d of values)for(const [name,[visits,seconds]] of Object.entries(d.products||{})){
      const [n,s]=prod.get(name)||[0,0];prod.set(name,[n+visits,s+seconds]);
    }
    $('interest').replaceChildren();
    for(const [name,[n,s]] of prod)line($('interest'),name,n+' stops · '+Math.round(s)+' s');
    if(!prod.size)node($('interest'),'small','Draw product zones to see activity.');
    const bars=new Map(),step=$('chartStep').value;
    for(const key of keys()){
      const label=key.slice(0,step==='15'?16:step==='60'?13:10),row=hist.slots[key];
      if(!bars.has(label))bars.set(label,[0,0]);
      const b=bars.get(label);b[0]+=row.entered;b[1]+=row.departed;
    }
    const container=$('barChart');container.replaceChildren();
    if(!bars.size)node(container,'p','Map counting has no recorded activity in this period.');
    const max=Math.max(1,...[...bars.values()].flat());
    let peak=0,at='';
    for(const [label,[inside,out]] of bars){
      const b=node(container,'div',null,'barGroup');b.tabIndex=0;b.title=label+' · '+inside+' in / '+out+' out';
      b.setAttribute('aria-label',b.title);
      const stack=node(b,'div');
      for(const n of [inside,out])node(stack,'i').style.height=Math.max(1,n/max*112)+'px';
      node(b,'small',label.slice(step==='1440'?5:11)+(step==='60'?':00':''));
      if(inside>peak){peak=inside;at=label;}
    }
    line(m,'Peak entries',at?at+' · '+peak:'—');
    $('timeline').hidden=!values.length||!['traffic','flow','quiet','dwell'].includes($('layer').value);
    $('moment').max=values.length;
    $('moment').value=slot??values.length;
    $('clockLabel').textContent=slot==null?'All intervals':keys()[slot]||'—';
    draw();
  }
  function stopReplay(){
    clearInterval(playing);playing=null;slot=null;$('replay').textContent='Play intervals';
  }
  $('moment').oninput=()=>{stopReplay();const n=Number($('moment').value);slot=n<keys().length?n:null;renderAnalytics();};
  $('replay').onclick=()=>{
    if(playing){stopReplay();renderAnalytics();return;}
    slot=0;$('replay').textContent='Stop';renderAnalytics();
    playing=setInterval(()=>{
      if(++slot>=keys().length)stopReplay();
      renderAnalytics();
    },1100);
  };
  $('dayPick').onchange=$('chartStep').onchange=()=>{stopReplay();renderAnalytics();};
  $('layer').onchange=()=>{stopReplay();if(['dots','coverage','edges'].includes($('layer').value))renderAnalytics();else attempt(loadHistory);};
  listen('reloadHistory',loadHistory);
  listen('archiveEvent',async()=>{
    const archive=await call('archive');
    await download('json',JSON.stringify(archive));
  });
  fileInput('loadArchive',async file=>{
    if(file.size>15100000)throw Error('Choose an event backup up to 15 MB.');
    const archive=JSON.parse(await file.text());
    if(archive?.format!=='people-counter-event-1'||typeof archive.payload!=='string'||!archive.payload.length)
      throw Error('Choose an event and history backup.');
    const id=v.event,rev=v.revision;
    for(let n=0;n<archive.payload.length;n+=11000){
      if(id!==v.event||rev!==v.revision)throw Error('The event changed. Restore again.');
      await call('import-archive',{chunk:archive.payload.slice(n,n+11000),offset:n,done:n+11000>=archive.payload.length});
    }
    await refresh();tell('Restored as a separate event. Check all camera assignments and links before counting.');
  });
  function showReports(){
    const box=$('dayReports');box.replaceChildren();
    if(!hist.reports?.length)node(box,'small','No completed reports yet.');
    for(const day of hist.reports||[]){
      const row=node(box,'div',null,'measure');
      node(row,'span',day);
      button(row,'Save PDF',async()=>{
        const result=await call('day-report',{day});
        await download(result.format,result.content);
      });
    }
    const days=Object.keys(hist.days).sort();
    dayMenu($('periodA'),days,'All days',$('periodA').value);
    renderPeriods();
  }
  function renderPeriods(){
    const box=$('compareResult');box.replaceChildren();
    const other=$('versus').value==='same'?hist:comparison;
    $('periodBLabel').hidden=!other;
    if(!hist||!other)return;
    const days=Object.keys(other.days).sort(),a=$('periodA').value;
    const b=dayMenu($('periodB'),days,'All days',$('periodB').value);
    const table=node(box,'table'),header=node(table,'tr');
    for(const text of ['Metric',a||'All days',b||'All days','Change'])node(header,'th',text);
    const measures=(event,key)=>{
      const rows=key?[event.days[key]]:Object.values(event.days);
      const read=k=>summary(rows,k),total=read('complete');
      return [read('entered'),read('departed'),read('passers'),total?Math.round(read('seconds')/total):null,
        total?Math.round(100*read('engaged')/total):null,read('staff_in'),read('staff_out')];
    };
    const first=measures(hist,a),second=measures(other,b);
    ['Visitors in','Visitors out','Passes','Avg stay (s)','Engaged (%)','Staff in','Staff out'].forEach((key,i)=>{
      const row=node(table,'tr'),d=first[i]==null||second[i]==null?null:first[i]-second[i];
      for(const value of [key,first[i],second[i],d>0?'+'+d:d])node(row,'td',value??'—');
    });
    node(box,'small','Change is the first period minus the second. Engagement changes are in percentage points.');
  }
  $('periodA').onchange=$('periodB').onchange=renderPeriods;
  $('versus').onchange=async()=>{
    const id=$('versus').value,original=v.event;
    comparison=null;$('periodB').value='';renderPeriods();
    if(!id||id==='same')return;
    try{
      const reply=await call('history',{key:Number(id)});
      if(original===v.event&&id===$('versus').value){comparison=reply;renderPeriods();}
    }catch(e){tell(e.message,true);}
  };
  function showHealth(){
    const box=$('preflight');box.replaceChildren();
    const warnings=[];
    if(!v.plan.cameras.length)warnings.push('Assign cameras to this event.');
    if(!v.plan.boundary.length)warnings.push('Draw a perimeter on the plan.');
    const active=Object.values(v.maps).filter(m=>m.ready).length;
    line(box,'Mapped cameras ready',active+' / '+v.plan.cameras.length);
    const timing=v.timing;
    if(timing&&timing.aligned!=null){
      line(box,'All views within '+timing.limit+' ms',timing.aligned+' updates/s');
      if(timing.aligned<7||timing.late)warnings.push(timingHint(timing));
    }
    for(const p of profiles()){
      const m=v.maps[p.id],q=p.health.actual,r=p.health.retry;
      line(box,p.name,r?'Retry '+r.attempt+' in '+r.seconds+' s':p.status+(q?' · '+q.width+' × '+q.height+' · '+(q.fps??'—')+' fps · '+q.processor+' · '+q.level:''));
      const rate=timing?.rates[p.id];
      const behind=timing?.behind?.[p.id];
      if(rate!=null)line(box,'#'+p.id+' · Used by map',rate+' updates/s'+(behind==null?'':' · '+behind+' ms behind newest sample (median)'));
      if(p.health.exhausted)warnings.push(p.name+' could not reconnect after five attempts. Check the USB connection and restart this camera in Live.');
      if(q?.obstructed)warnings.push(p.name+' has very little detail. Check for an obstruction or poor lighting.');
      if(q?.moved)warnings.push(movedText([p.name]));
      else if(q?.view==='unsure')warnings.push(unsureText([p.name]));
      if(q&&q.fps!=null&&q.fps<7)warnings.push(p.name+' is below 7 processed fps. Try adaptive detail or lower resolution.');
      if(q&&!q.background)warnings.push(p.name+' needs more static detail to detect movement.');
      if(q&&q.processor==='CPU'&&p.health.options.processor==='GPU')warnings.push(p.name+' is using the CPU fallback.');
      if(v.plan.cameras.includes(p.id)&&(!m||!m.ready||!m.visible))warnings.push(p.name+' needs a live mapped view of the perimeter.');
    }
    if(v.check?.classification?.guest_as_staff)warnings.push('The last check suggests a visitor was excluded as staff. Review matching before opening.');
    if(v.review.purgeWarning)warnings.push(v.review.purgeWarning);
    if(!v.check)warnings.push('Run a manual crossing check before opening.');
    else if(!v.checkCurrent||v.check.trial?.reason)warnings.push('Run a complete check with the current map and cameras.');
    else {
      warnings.push(...issues(v.check));
      if(!v.check.incoming.manual||!v.check.outgoing.manual)warnings.push('Check both directions with actual visitors.');
      if(v.review.automatic&&(v.check.trial?.mode!=='Auto-exclusion'||!v.check.staff?.incoming.manual||!v.check.staff?.outgoing.manual))
        warnings.push('Repeat the staff check in both directions with auto-exclusion enabled.');
      if(v.check.classification?.staff_as_guest)warnings.push('The last check suggests a staff member was counted as a visitor.');
    }
    actionButtons('viewTools',v.daily?.armed?[]:profiles().filter(p=>p.run&&(p.health.actual?.moved||p.health.actual?.view==='unsure')).map(p=>
      ['Use this view for '+p.name,()=>{
        if(confirm('Is '+p.name+' pointing exactly where it was when you matched it or drew its boundary? If not, cancel and match it again. Accepting a moved camera gives wrong counts.'))
          return apply('accept-view',{camera:p.id},'View accepted.');
      }]));
    if(data.awake!=null)line(box,'Computer sleep',data.awake?'Held off while cameras or schedules are on':'Not controlled');
    if(v.space!=null)line(box,'Free history storage',v.space+' GB');
    if(v.space!=null&&v.space<1)warnings.push('Less than 1 GB left for local data.');
    for(const text of warnings)node(box,'p',text,'warning');
    if(!warnings.length)node(box,'p','No current camera alerts. A short check cannot establish overall accuracy.');
    const signature=JSON.stringify(profiles().map(p=>[p.id,p.name,p.run,p.health.options,!!p.health.retry]));
    if(signature===formKey)return;
    formKey=signature;
    const parent=$('processorRows');parent.replaceChildren();
    for(const p of profiles()){
      const o=p.health.options,block=node(parent,'div',null,'engineRow');
      node(block,'strong',p.name);
      const form=node(block,'div',null,'actions');
      const field=node(form,'label','Processor'),s=node(field,'select');
      for(const [name,key] of [['CPU','CPU'],['Auto · prefer GPU','AUTO'],['GPU with fallback','GPU']])s.add(new Option(name,key));
      s.value=o.processor;
      const tracker=node(node(form,'label','Camera tracker'),'select');
      for(const [key,name] of [['profile','Use profile'],['steady','Steady'],['classic','Classic'],['hybrid','Hybrid']])
        tracker.add(new Option(name,key));
      tracker.value=o.tracker;
      const lens=node(node(form,'label','Lens k1'),'input');lens.type='number';lens.step='.01';lens.min='-.45';lens.max='.45';lens.value=o.lens;
      const checkbox=(label,active)=>{
        const l=node(form,'label',null,'tick'),input=node(l,'input');input.type='checkbox';
        input.checked=active;node(l,'span',label);return input;
      };
      const adaptive=checkbox('Adaptive detail',o.adaptive),retry=checkbox('Retry lost USB',o.reconnect);
      const locked=!!p.run||!!p.health.retry;
      const crop=checkbox('Focus area',!!o.focus);
      const limits=node(block,'div',null,'actions focusLimits');
      const coords=['Left','Top','Right','Bottom'].map((name,k)=>{
        const field=node(node(limits,'label',name+' %'),'input');
        Object.assign(field,{type:'number',min:0,max:100,step:0.1,value:(o.focus||[0,0,100,100])[k]});
        return field;
      });
      node(limits,'p','Measure from the top left to the nearest 0.1%. Keep full bodies and some approach visible on both sides of the boundary. All counts ignore the rest of the view. Look for the dashed gold outline in Live.');
      crop.onchange=()=>{limits.hidden=!crop.checked;};
      crop.onchange();
      for(const el of [s,tracker,lens,adaptive,retry,crop,...coords])el.disabled=locked;
      button(form,'Save',()=>apply('processing',{camera:p.id,processor:s.value,lens:lens.valueAsNumber,
        focus:crop.checked?coords.map(el=>el.valueAsNumber):null,tracker:tracker.value,adaptive:adaptive.checked,reconnect:retry.checked},'Processing saved.'),locked);
      if(p.health.retry)button(form,'Cancel retry',()=>apply('cancel-retry',{camera:p.id}));
    }
    node(parent,'p','Change settings while stopped. Camera tracker affects individual counts. Map counting uses its own tracker. Auto tries an OpenVINO GPU with CPU fallback. Adaptive detail reduces work at low frame rates. Set lens correction before calibration. USB recovery is on unless you turn it off. It tries the same device up to five times over about 75 seconds.');
  }
  listen('recheck',async()=>{if(data.devicePicker)await scanDevices();await refresh();tell('Camera status refreshed.');});
  // Snapshots carry aggregate data only. No station address or remote commands.
  let simulated=[],selectedStation='local',stationPoll=0,stationBusy=null,chartVersion='',stationTime='';
  function localStation(){
    const source=profiles().filter(p=>v.plan.cameras.includes(p.id));
    const cameras=source.map(p=>[p.name,p.health?.actual?.obstructed?'Check view':
      p.health?.actual?.moved?'Moved':p.status]);
    const day=stationTime;
    const inside=v.active?v.dots.filter(d=>d.inside&&!d.staff).length:null;
    const bars=Object.keys(hist?.slots||{}).filter(key=>key.startsWith(day)).sort().map(key=>
      [key.slice(11),hist.slots[key].entered,hist.slots[key].departed]);
    return {id:'local',name:v.plan.name,online:true,running:v.active,inside,cameras,bars,
      entered:v.today.entered,departed:v.today.departed};
  }
  function stationBars(bars){
    const signature=JSON.stringify([selectedStation,bars]);
    if(signature===chartVersion)return;
    chartVersion=signature;
    const box=$('stationChart');box.replaceChildren();$('stationReadout').textContent='';
    if(!bars.length){node(box,'small','No intervals available for this station today.');return;}
    const max=Math.max(1,...bars.flatMap(row=>row.slice(1)));
    for(const [label,a,b] of bars){
      const item=node(box,'button'),text=label+' · '+a+' in / '+b+' out';
      item.title=text;item.setAttribute('aria-label',text);
      const pair=node(item,'span');
      for(const n of [a,b])node(pair,'i').style.height=Math.max(1,100*n/max)+'px';
      node(item,'small',label);
      item.onclick=item.onfocus=()=>{$('stationReadout').textContent=text;};
    }
    box.scrollLeft=box.scrollWidth;
  }
  function stationDemo(cmd,id,serial){
    if(stationBusy){
      if(cmd==='read')return stationBusy;
      return stationBusy.then(()=>stationDemo(cmd,id,serial));
    }
    stationBusy=call('station-lab',{command:cmd,station:id,serial}).then(rows=>{
      simulated=rows;
      if(cmd==='open')selectedStation=rows[0].id;
      if(cmd==='close')selectedStation='local';
      renderStations();
    }).catch(e=>tell(e.message,true)).finally(()=>{stationBusy=null;stationPoll=Date.now();});
    return stationBusy;
  }
  function renderStations(){
    if(page!=='stations')return;
    const entries=[localStation(),...simulated,...otherStations];
    const pick=entries.find(x=>x.id===selectedStation)||entries[0];
    selectedStation=pick.id;
    const box=$('stationCards');
    if(box.dataset.ids!==JSON.stringify(entries.map(p=>p.id))){
      box.replaceChildren();box.dataset.ids=JSON.stringify(entries.map(p=>p.id));
      for(const item of entries){
        const b=button(box,'',()=>{selectedStation=item.id;renderStations();});
        node(b,'small');node(b,'strong');node(b,'span');
      }
    }
    function state(p){
      return p.at?'Snapshot':!p.online?'Offline':p.running?'Counting':'Stopped';
    }
    entries.forEach((p,i)=>{
      const b=box.children[i];
      b.setAttribute('aria-pressed',p.id===selectedStation);
      b.children[0].textContent=(p.at?'Read only':p.id==='local'?'This computer':'Simulation')+' · '+state(p);
      b.children[1].textContent=p.name;
      b.children[2].textContent=p.entered+' in / '+p.departed+' out';
    });
    const demo=pick.id.startsWith('sim-');
    $('demoStations').textContent=simulated.length?'End simulation':'Try simulated stations';
    $('stationTitle').textContent=pick.name;
    $('stationWhen').textContent=pick.at?'Saved snapshot · '+new Date(pick.at).toLocaleString():
      demo?'Simulated station · Last report at minute '+pick.minute:'This computer · Today · '+state(pick);
    $('simCommands').hidden=!demo;
    if(demo){
      $('simToggle').disabled=!pick.online;
      $('simToggle').textContent=pick.running?'Stop simulation count':'Start simulation count';
      $('simCable').textContent=pick.online?'Simulate outage':'Reconnect simulation';
      $('simToggle').onclick=()=>stationDemo(pick.running?'stop':'start',pick.id,pick.revision);
      $('simCable').onclick=()=>stationDemo(pick.online?'disconnect':'reconnect',pick.id,pick.revision);
    }
    const cameras=demo?[['Simulated camera',state(pick)]]:pick.cameras||[];
    const alerts=$('stationAlerts');
    const issues=cameras.filter(([,status])=>['Failed','Stalled','Moved','Check view','Offline'].includes(status));
    alerts.textContent=demo&&!pick.online?'Connection lost. Showing the last received counts. Controls are paused until reconnection.':
      pick.at?'Historical data only. Camera and occupancy values describe the moment of export.':
      issues.length?'Check '+issues.map(([name])=>name).join(', ')+'. Coverage may be incomplete.':
      pick.id==='local'&&v.active&&cameras.some(([,s])=>s!=='Counting')?'Some mapped cameras are not counting.':'';
    alerts.hidden=!alerts.textContent;
    const metrics=$('stationMetrics');metrics.replaceChildren();
    for(const [k,value] of [['Entries',pick.entered],['Exits',pick.departed],['Visible inside',pick.inside??'—']]){
      const item=node(metrics,'div');node(item,'small',k);node(item,'strong',value);
    }
    const devices=$('stationCameras');devices.replaceChildren();
    for(const [name,status] of cameras)line(devices,name,status);
    if(!cameras.length)node(devices,'small','No mapped camera information.');
    stationBars(pick.bars||[]);
  }
  function showStations(){
    const box=$('stations');box.replaceChildren();
    line(box,'This computer',v.plan.name+' · '+v.today.entered+' in / '+v.today.departed+' out');
    for(const p of profiles())line(box,p.name,p.status);
    for(const s of otherStations)line(box,s.name,s.entered+' in / '+s.departed+' out · Snapshot '+new Date(s.at).toLocaleString());
  }
  $('toStations').onclick=()=>go('stations');
  $('demoStations').onclick=()=>stationDemo(simulated.length?'close':'open');
  listen('stationSave',async()=>{
    await loadHistory();
    const {name,entered,departed,inside,bars,cameras}=localStation();
    await download('json',JSON.stringify({format:'people-counter-snapshot-2',name,at:Date.now(),entered,departed,inside,bars,cameras}));
  });
  fileInput('stationLoad',async f=>{
    if(f.size>32000)throw Error('Choose a station snapshot.');
    const s=JSON.parse(await f.text()),valid=n=>Number.isSafeInteger(n)&&n>=0;
    const label=x=>typeof x==='string'&&x.length<=55&&x.trim()&&!/[\x00-\x1f]/.test(x);
    if(!s||!['people-counter-snapshot-1','people-counter-snapshot-2'].includes(s.format)||
       !label(s.name)||![s.at,s.entered,s.departed].every(valid)||!s.at||s.at>8640000000000000)throw Error('Invalid station snapshot.');
    const entry={id:'snapshot-'+s.at+'-'+s.name,name:s.name,at:s.at,entered:s.entered,departed:s.departed};
    if(s.format==='people-counter-snapshot-2'){
      if(!(s.inside===null||valid(s.inside))||!Array.isArray(s.bars)||s.bars.length>96||
         !s.bars.every(r=>Array.isArray(r)&&r.length===3&&label(r[0])&&valid(r[1])&&valid(r[2]))||
         !Array.isArray(s.cameras)||s.cameras.length>8||!s.cameras.every(r=>Array.isArray(r)&&r.length===2&&r.every(label)))
        throw Error('Invalid camera or interval summary.');
      Object.assign(entry,{inside:s.inside,bars:s.bars,cameras:s.cameras});
    }
    otherStations=[entry,...otherStations.filter(p=>p.id!==entry.id)].slice(0,12);
    selectedStation=entry.id;renderStations();
  });
  if(window.counterDesktop?.startup){
    $('loginRow').hidden=false;
    const setting=async enabled=>{$('atLogin').checked=await window.counterDesktop.startup(enabled);};
    setting().catch(()=>{$('loginRow').hidden=true;});
    $('atLogin').onchange=()=>attempt(()=>setting($('atLogin').checked));
  }
  return {update,preview};
})();
