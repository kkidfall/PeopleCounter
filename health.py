"""Optional per-worker processing and session-scoped USB recovery."""
import json
from collections import deque
from math import hypot
from statistics import median
from viewcheck import SHIFT,details,pack,shift,spread,unpack

DEFAULT=dict(processor='CPU',adaptive=False,lens=0,reconnect=True,tracker='profile',focus=None)


def detection_region(dims,options,fallback=None):
    focus=options.get('focus')
    if focus is None:
        return fallback
    return tuple(round(n*x/100) for x,n in zip(focus,tuple(dims)*2))


class SampleSync:
    """Match already available camera reads on the computer's monotonic clock.

    The queues contain only projected observations. An empty detection set
    is a valid frame. A missing camera is not an empty detection set.
    """
    MAX_AGE=.45
    WAIT=.26
    TARGET=.05
    SKEW=.08

    def __init__(self):
        self.clear()

    def clear(self):
        self.queues={}
        self.waiting=None
        self.previous={}
        self.hold_until=0
        self.retry=0

    def can_catch_up(self,raw):
        # Already running when a feed falls behind. Only hold the faster
        # view if the last observed intervals suggest a close match within
        # one or two more reads on every remaining view.
        if raw.keys()!=self.previous.keys():
            return False
        newest=max(raw.values())
        for i,stamp in raw.items():
            step=stamp-self.previous[i]
            if not .06<=step<=.18:
                return False
            if min(abs(stamp+j*step-newest) for j in range(3))>self.TARGET:
                return False
        return True

    def add(self,i,stamp,rows):
        if stamp<=self.previous.get(i,float('-inf')):
            return
        q=self.queues.setdefault(i,deque(maxlen=8))
        if not q or stamp>q[-1][0]:
            q.append((stamp,rows))

    def take(self,now,count,last):
        for q in self.queues.values():
            while q and now-q[0][0]>=self.MAX_AGE:
                q.popleft()
        latest={i:q[-1] for i,q in self.queues.items() if q}
        complete=len(latest)==count
        if latest and not complete:
            if self.waiting is None:
                self.waiting=now
            # Give a late first frame time to join the faster stream. After
            # that keep partial views running even during a long outage.
            if now-self.waiting<self.WAIT and (last<0 or now-last<.17):
                return None
        elif complete:
            self.waiting=None
        chosen=latest
        raw={i:s for i,(s,_) in latest.items()}
        if complete and count>1:
            target=min(raw.values())
            if self.SKEW<=max(raw.values())-target<=self.WAIT:
                near={i:min(self.queues[i],key=lambda r:(abs(r[0]-target),-r[0])) for i in latest}
                times=[s for s,_ in near.values()]
                # Require a close match across the entire group. Never
                # replace a fresh set with several loosely aligned copies.
                if max(times)-min(times)<=self.TARGET+1e-9:
                    chosen=near
                elif now<self.hold_until:
                    return None
                elif now>=self.retry and self.can_catch_up(raw):
                    self.hold_until=now+self.WAIT
                    self.retry=now+5
                    return None
        self.hold_until=0
        self.previous=raw
        for i,(stamp,_) in chosen.items():
            q=self.queues[i]
            while q and q[0][0]<=stamp:
                q.popleft()
        return chosen,raw


class MapTiming:
    """Recent map inputs on the local monotonic clock. No foot positions."""
    WINDOW=10.
    MAX_SPREAD=.150

    def __init__(self):
        self.clear()

    def clear(self):
        self.rows=deque(maxlen=110)  # map runs at most 10 updates/s
        self.start=None

    def add(self,now,stamps,count,raw=None):
        if self.start is None:
            self.start=now
        complete=len(stamps)==count and count>=2
        spread=max(stamps.values())-min(stamps.values()) if complete else None
        late=complete and spread>self.MAX_SPREAD+1e-9
        raw=stamps if raw is None else raw
        latest=max(raw.values(),default=0)
        original=latest-min(raw.values()) if complete else None
        self.rows.append((now,{i:latest-t for i,t in raw.items()},spread,late,original,
                          complete and stamps!=raw))
        return spread,late

    def state(self,now,cameras):
        if self.start is None or len(cameras)<2:
            return None
        age=min(self.WINDOW,max(0,now-self.start))
        rows=[r for r in self.rows if r[0]>now-age]
        spreads=sorted(r[2] for r in rows if r[2] is not None)
        original=sorted(r[4] for r in rows if r[4] is not None)
        def rate(n):
            return round(n/age,1) if age>=2 else None
        behind={}
        for i in cameras:
            differences=[r[1][i] for r in rows if r[2] is not None and i in r[1]]
            behind[i]=round(1000*median(differences)) if differences else None
        return dict(behind=behind,seconds=round(age,1),complete=rate(len(spreads)),
                    aligned=rate(sum(not r[3] and r[2] is not None for r in rows)),
                    limit=round(self.MAX_SPREAD*1000),late=sum(r[3] for r in rows),
                    p95=round(1000*spreads[(95*len(spreads)-1)//100]) if spreads else None,
                    rawP95=round(1000*original[(95*len(original)-1)//100]) if original else None,
                    synced=sum(r[5] for r in rows),
                    rates={i:rate(sum(i in r[1] for r in rows)) for i in cameras})


class Health:
    def __init__(self,fleet):
        self.f=fleet
        fleet.db.execute('CREATE TABLE IF NOT EXISTS processing(camera INTEGER PRIMARY KEY, options TEXT)')
        # Rows are kept exactly as saved, because a daily approval covers them. A missing
        # reconnect choice is an old row, not a decision. See retries().
        self.options={i:{**DEFAULT,'reconnect':False,**json.loads(p)} for i,p in fleet.db.execute('SELECT * FROM processing')}
        self.pending={}
        self.exhausted=set()
        # Cameras that had moved when they stopped. See lost().
        self.shifted=set()

    def retries(self,i):
        """On for USB cameras unless someone turned it off.

        Retry used to be off unless ticked, and every save stored that. Only rows
        marked as chosen say what the user decided.
        """
        if not self.f.cameras or type(self.f.feeds[i]['source'])!=int:
            return False
        saved=self.options.get(i)
        return bool(saved['reconnect']) if saved and saved.get('chosen') else True

    def save(self,msg):
        i=msg.get('camera')
        if type(i)!=int or i not in self.f.feeds:
            raise ValueError('Choose a camera.')
        if msg.get('action')=='accept-view':
            if self.f.daily.armed or i not in self.f.running:
                raise ValueError('Start this camera first, with daily startup off, and check its picture.')
            self.f.views.renew(i)
            return
        if msg.get('action')=='cancel-retry':
            self.pending.pop(i,None)
            self.exhausted.discard(i)
            return
        if i in self.f.running or i in self.f.schedule.armed or i in self.pending:
            raise ValueError('Stop the camera, retry and schedule before changing processing.')
        p={k:msg.get(k) for k in DEFAULT}
        p['tracker']=msg.get('tracker','profile')
        focus=p['focus']
        if focus is not None and not (type(focus)==list and len(focus)==4 and
                all(type(n) in (int,float) and 0<=n<=100 and n==round(n,1) for n in focus) and
                round(focus[2]-focus[0],1)>=10 and round(focus[3]-focus[1],1)>=10):
            raise ValueError('Keep at least 10% of the view in both directions. Use percentages with at most one decimal place.')
        changed=focus!=self.options.get(i,DEFAULT)['focus'] and i in self.f.venue.maps
        if changed and (self.f.venue.enabled or self.f.venue.mark):
            raise ValueError('Pause map counting and finish marking the floor first.')
        if (p['tracker'] not in ('profile','classic','steady','hybrid') or
                p['processor'] not in ('CPU','AUTO','GPU') or type(p['lens']) not in (float,int)
                or not -.45<=p['lens']<=.45 or type(p['adaptive'])!=bool or type(p['reconnect'])!=bool):
            raise ValueError('Invalid camera options.')
        if p['reconnect'] and (not self.f.cameras or type(self.f.feeds[i]['source'])!=int):
            raise ValueError('Recovery needs a camera with a stable device binding.')
        if p['lens']!=self.options.get(i,DEFAULT)['lens'] and (
                i in self.f.venue.maps or any(i in x.layout['ids'] for x in self.f.alignment.links.values())):
            raise ValueError('Remove the floor registration and camera pairs before changing the lens.')
        p['chosen']=True
        with self.f.db as db:
            db.execute('INSERT OR REPLACE INTO processing VALUES(?,?)',(i,json.dumps(p)))
        self.options[i]=p
        self.exhausted.discard(i)
        if changed:
            self.f.venue.refresh()

    def tracker(self,i):
        choice=self.options.get(i,DEFAULT)['tracker']
        return self.f.feeds[i].get('tracker','classic') if choice=='profile' else choice

    def lost(self,i,job,result):
        # A restarted worker compares its view with the saved one, but that takes a
        # moment and can be inconclusive. Keep the warning until it has an answer.
        if job.get('shifted') or (job.get('quality') or {}).get('moved'):
            self.shifted.add(i)
        else:
            self.shifted.discard(i)
        if (self.f.daily.armed or job.get('retrying_start') or job.get('stop') is not None or not result.startswith('Failed:') or not self.f.cameras
                or not self.retries(i) or i in self.f.schedule.armed
                or i not in self.f.cameras.bound):
            return
        now=self.f.clock()
        n=job.get('attempt',0) if now-job['start']<60 else 0
        self.queue(i, n, self.f.cameras.bound[i][0])

    def queue(self,i,attempt,key):
        self.pending.pop(i,None)
        if attempt>=5:
            self.exhausted.add(i)
            return
        self.pending[i]=(self.f.clock()+min(30,3*2**attempt),attempt+1,key)

    def tick(self):
        for i,(due,n,key) in list(self.pending.items()):
            if (i in self.f.running or i in self.f.schedule.armed or self.f.daily.armed
                    or not self.f.cameras or self.f.cameras.bound.get(i,(None,))[0]!=key):
                self.pending.pop(i,None)
            elif due<=self.f.clock():
                self.pending.pop(i)
                try:
                    self.f.start(i,selection=key)
                    self.f.running[i].update(attempt=n,shifted=i in self.shifted)
                except (ValueError,OSError):
                    self.queue(i,n,key)

    def state(self,i):
        pending=self.pending.get(i)
        return dict(options={**self.options.get(i,DEFAULT),'reconnect':self.retries(i)},exhausted=i in self.exhausted,actual=self.f.running.get(i,{}).get('quality'),
                    retry=dict(seconds=max(0,round(pending[0]-self.f.clock())),attempt=pending[1])
                    if pending else None)


class Processing:
    def __init__(self,options):
        self.lens=options.get('lens',0)
        self.maps=None
        self.mode=options['analysis']
        self.adaptive=options.get('adaptive',False)
        self.level=self.mode
        self.fast=0
        self.reference=None
        # The view saved when this camera was set up. See viewcheck.py.
        self.saved=None
        self.view=None
        self.fresh=None
        self.renewing=not options.get('view')
        self.checks=self.displaced=0
        if options.get('view'):
            try:
                self.saved=unpack(options['view'])
                self.view='checking'
            except ValueError:
                self.renewing=True
        self.last_check=-1
        self.unstable=0
        self.moved=False
        self.detail_baseline=None
        self.bad_views=0
        self.clear_views=0
        self.obstructed=False

    def visibility(self,detail,contrast):
        """Sustained near-flat view or large loss of detail. No image history."""
        poor=(contrast<5 or (self.detail_baseline is not None and
              detail<min(2,self.detail_baseline*.12) and contrast<24))
        if poor:
            self.bad_views+=1
            self.clear_views=0
            if self.bad_views>=3:
                self.obstructed=True
        else:
            self.bad_views=0
            self.clear_views+=1
            if self.clear_views>=2:
                self.obstructed=False
            if detail>3 and not self.obstructed:
                self.detail_baseline=detail if self.detail_baseline is None else .95*self.detail_baseline+.05*detail

    def correct(self,frame):
        if not self.lens:
            return frame
        import cv2 as cv
        import numpy as np
        h,w=frame.shape[:2]
        if self.maps is None or self.maps[0].shape[:2]!=(h,w):
            f=max(w,h)*.75
            camera=np.array([[f,0,w/2],[0,f,h/2],[0,0,1]],dtype=float)
            self.maps=cv.initUndistortRectifyMap(camera,np.array([float(self.lens),0.,0.,0.]),
                                                  None,camera,(w,h),cv.CV_16SC2)
        return cv.remap(frame,*self.maps,cv.INTER_LINEAR)

    def tune(self,fps):
        if not self.adaptive or not fps:
            return
        self.fast=self.fast+1 if fps>=14 else 0
        if fps<7:
            self.level='standard' if self.level!='native' else 'detail'
        elif self.fast>=4:
            self.level='detail'
            self.fast=0

    def renew(self):
        """Take the present view as the right one."""
        self.saved=self.view=self.reference=None
        self.moved=False
        self.renewing=True
        self.unstable=self.checks=self.displaced=0
        self.last_check=-1

    def compare(self,found,size):
        """Has the camera moved since it was set up? Asked until there is an answer."""
        offset=shift(self.saved,found,size) if found else None
        if offset is None:
            self.displaced=0
            self.checks+=1
            # Well within the time daily startup waits for a camera.
            if self.checks>=5:
                self.view='unsure'
        elif offset>SHIFT:
            self.displaced+=1
            if self.displaced>=2:
                self.view='moved'
                self.moved=True
        else:
            self.view='same'

    def movement(self,now,view,boxes):
        # Only descriptors of the fixed background stay in this process.
        if now-self.last_check<3 or self.moved:
            return
        self.last_check=now
        import cv2 as cv
        import numpy as np
        small=cv.resize(cv.cvtColor(view,cv.COLOR_BGR2GRAY),(96,54),interpolation=cv.INTER_AREA)
        self.visibility(float(cv.absdiff(small[:,1:],small[:,:-1]).mean()),float(small.std()))
        size=view.shape[1],view.shape[0]
        found=details(view,boxes)
        if self.saved and self.view!='same':
            self.compare(found,size)
            if self.moved:
                return
        if found is None:
            return
        marks,desc=found
        if not self.reference:
            if not spread(marks,size):
                return
            self.reference=found
            if self.renewing:
                self.renewing=False
                self.fresh=pack(size,self.lens,marks,desc)
            return
        old,baseline=self.reference
        pairs=cv.BFMatcher(cv.NORM_HAMMING,crossCheck=True).match(baseline,desc)
        offsets=[hypot(*(a-b for a,b in zip(old[p.queryIdx],marks[p.trainIdx])))
                 for p in pairs if p.distance<=35]
        good=[p for p in pairs if p.distance<=35]
        if not spread([old[p.queryIdx] for p in good],size) or not spread([marks[p.trainIdx] for p in good],size):
            self.unstable=0
            return
        self.unstable=self.unstable+1 if np.median(offsets)>SHIFT else 0
        self.moved=self.unstable>=2


def foot_samples(view,boxes,marker,heads=False):
    from counter import footpoint
    samples=[]
    for box in boxes[:80]:
        match=False
        if marker:
            import numpy as np
            l,t,r,b=box
            chest=view[t+(b-t)//5:t+(b-t)//2,l+(r-l)//4:r-(r-l)//4]
            target=np.array(list(bytes.fromhex(marker))[::-1],dtype=np.int16)
            if chest.size:
                match=bool((np.abs(chest.astype(np.int16)-target).max(axis=2)<36).mean()>.24)
        # Pairs placed on the map by objects locate a person from the top of the box in both views.
        samples.append((*footpoint(box,.025),match,(box[0]+box[2])/2,box[1]) if heads else (*footpoint(box,.025),match))
    return samples
