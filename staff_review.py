"""Opt-in matching. A short session is memory-only. Event enrollment requires native consent."""
import math
from dataclasses import dataclass
from pathlib import Path
import time
from show_staff import Enrollments,closing_time

SHIFT_HOURS=(2,8,12)
SAMPLE_LIFE=4
LIMIT=12
BINS=59
CELLS=25
THRESHOLD=.12
AUTO_THRESHOLD=.085
MIN_SEPARATION=.018


@dataclass(frozen=True)
class Vote:
    """One face observation. None means a clear face failed the match test."""
    slot:int|None
    stamp:float


def _bin(n):
    return sum(((n>>i) ^ (n>>((i+1)%8))) & 1 for i in range(8))<=2


# Uniform local binary patterns, with one bin for non-uniform patterns.
_UNIFORM=[v for v in range(256) if _bin(v)]
_TABLE=[_UNIFORM.index(v) if _bin(v) else BINS-1 for v in range(256)]


def descriptor(gray):
    """A 5 by 5 grid of texture histograms. Treat as sensitive biometric data."""
    import cv2 as cv
    import numpy as np
    if gray.shape!=(62,62) or gray.std()<19 or cv.Laplacian(gray,cv.CV_32F).var()<32:
        return None
    blur=cv.GaussianBlur(gray,(3,3),.7)
    middle=blur[1:-1,1:-1]
    code=np.zeros_like(middle)
    for bit,(x,y) in enumerate(((0,0),(1,0),(2,0),(2,1),(2,2),(1,2),(0,2),(0,1))):
        code|=(blur[y:y+60,x:x+60]>=middle).astype(np.uint8)<<bit
    values=np.array(_TABLE,dtype=np.uint8)[code].reshape(5,12,5,12).transpose(0,2,1,3)
    return np.array([np.bincount(v,minlength=BINS) for v in values.reshape(CELLS,-1)],dtype=np.uint8)


def distance(a,b):
    # Mean symmetric chi-squared distance of the normalized histograms.
    # Experimental operating point. No probability or identity is inferred.
    x,y=a.astype('float32'),b.astype('float32')
    return float((((x-y)**2)/(x+y+1.e-6)).sum())/(2*144*CELLS)


def similar(a,b):
    return distance(a,b)<THRESHOLD


class Extractor:
    """Lazy worker-only OpenCV cascades. No reference photos held between calls."""
    def __init__(self):
        import cv2 as cv
        base=Path(cv.data.haarcascades)
        self.faces=cv.CascadeClassifier(str(base/'haarcascade_frontalface_default.xml'))
        self.eyes=cv.CascadeClassifier(str(base/'haarcascade_eye.xml'))
        if self.faces.empty() or self.eyes.empty():
            raise ValueError('Face review unavailable.')

    def extract(self,image,enroll=False):
        import cv2 as cv
        import numpy as np
        h,w=image.shape[:2]
        if min(h,w)<72:
            return None
        scale=min(1,(1100 if enroll else 430)/max(h,w))
        if scale<1:
            image=cv.resize(image,None,fx=scale,fy=scale,interpolation=cv.INTER_AREA)
        gray=cv.cvtColor(image,cv.COLOR_BGR2GRAY)
        rects=self.faces.detectMultiScale(gray,1.11,6,minSize=(38,38))
        if len(rects)!=1:
            return None
        x,y,s,_=map(int,rects[0])
        if s<max(54,scale*(105 if enroll else 72)):
            return None
        if enroll and abs(x+s/2-gray.shape[1]/2)>.18*gray.shape[1]:
            return None
        eyes=self.eyes.detectMultiScale(gray[y+int(.15*s):y+int(.60*s),x:x+s],
                                      1.08,5,minSize=(max(10,s//8),)*2)
        if len(eyes)!=2:
            return None
        (l,a),(r,b)=sorted((ex+ew/2,ey+eh/2) for ex,ey,ew,eh in eyes)
        if not (.26*s<r-l<.58*s and l<.5*s<r and abs(a-b)<.12*s):
            return None
        angle=math.degrees(math.atan2(b-a,r-l))
        center=(x+(l+r)/2,y+int(.15*s)+(a+b)/2)
        matrix=cv.getRotationMatrix2D(center,angle,27/math.hypot(r-l,b-a))
        matrix[:,2]+=np.array((31,21))-center
        return descriptor(cv.warpAffine(gray,matrix,(62,62),borderMode=cv.BORDER_REPLICATE))

    def queries(self,frame,dims,boxes,offset):
        # Skip overlapping heads and rotate the limited per-frame work through a crowd.
        boxes=boxes[:80]
        sx,sy=frame.shape[1]/dims[0],frame.shape[0]/dims[1]
        rois=[(max(0,int(l*sx)),max(0,int(t*sy)),int(r*sx),int((t+.35*(b-t))*sy))
              for l,t,r,b in boxes]
        for step in range(min(len(rois),6)):
            i=(offset+step)%len(rois)
            l,t,r,b=rois[i]
            if any(j!=i and min(r,x2)>max(l,x1) and min(b,y2)>max(t,y1)
                   for j,(x1,y1,x2,y2) in enumerate(rois)):
                continue
            feature=self.extract(frame[t:b,l:r])
            if feature is not None:
                yield i,feature


class StaffReview:
    """The private native channel alone can request a sample or enable comparisons."""
    def __init__(self,venue):
        self.v=venue
        self.gallery=[]
        self.scanning=False
        self.automatic=False
        self.hours=2
        self.pending=None
        self.ends=0
        self.wall_end=0
        self.message=''
        self.epoch=0
        self.store=None
        self.pending_until=0
        self.loaded=False
        self.storage_check=''

    def check_storage(self,event,revision):
        if (not self.store or self.v.key!=event or self.v.revision!=revision or self.v.f.daily.armed
                or self.scanning or self.pending):
            return
        try:
            self.store.probe()
        except (OSError,ValueError):
            self.storage_check='Check failed. Verify protected storage access before enrolling the team.'
        else:
            self.storage_check='Passed. A generated record was saved, read back and removed.'

    def enable_storage(self,backend):
        if backend is not None:
            self.store=Enrollments(self.v.f.db,backend)
            self.v.f.daily.restore()

    def saved(self):
        return self.store.rows(self.v.key) if self.store else []

    def unload(self):
        for feature in self.gallery:
            feature.fill(0)
        self.gallery.clear()
        self.hours=2
        self.ends=0
        self.wall_end=0
        self.loaded=False

    def stop(self,message='Comparisons paused. The sample expiry time is unchanged.'):
        if self.automatic:
            self.v.flush_pending()
        self.epoch+=1
        if self.pending:
            self.v.f.alignment.send(self.pending[0],'cancel-enroll')
        self.pending=None
        self.pending_until=0
        if self.loaded:
            self.unload()
        self.scanning=False
        self.automatic=False
        self.message=message
        if getattr(self.v,'visits',None):
            for t in self.v.visits.items:
                t.hints=0
                t.hint_at=None
                t.forget_face()
            self.v.sync.clear()
            for i,(stamp,rows) in self.v.samples.items():
                self.v.samples[i]=(stamp,[(p,flag is True) for p,flag in rows])

    def clear(self,message=''):
        self.stop(message)
        self.unload()

    def request(self,i,run,action,revision,value=2):
        # The last field is a duration for short sessions, an absolute expiry
        # for a saved show, or the selected sample number for deletion.
        f=self.v.f
        self.expire()
        if type(revision)!=int or revision!=self.v.revision or type(value)!=int:
            return
        saved=self.saved()
        if action=='show-delete':
            if not self.store or i!=0 or run!=self.v.key or not saved or (
                    value!=0 and value not in {row[0] for row in saved}):
                return
            f.daily.disable("Enrollment changed. Daily startup disabled.")
            self.clear()
            self.v.attach()
            self.store.retire(self.v.key,value)
            self.message=('Sample removed. Matching is off.' if value else 'All event samples removed.')
            return
        if self.v.recovery:
            self.message='Restart map counting without overlap recovery before using staff matching.'
            return
        persistent=action in ('show-enroll','show-automatic','show-compare')
        if persistent:
            deadline=value
            end=closing_time(self.v.plan['hours'])
            if (not self.store or self.gallery or not time.time()<deadline<2**38
                    or end and deadline>end or any(row[2]!=deadline for row in saved)):
                self.message='Check the saved enrollment and closing time for this show.'
                return
            action=action[5:]
        elif saved or value not in SHIFT_HOURS:
            return
        preopen=persistent and action=='enroll' and self.v.enabled and end and end>time.time()
        if (not (preopen or self.v.open_now()) or i not in self.v.maps or not self.v.ready(i)
                or f.running[i]['id']!=run or self.pending or self.scanning
                or any(type(f.feeds[c]['source'])!=int for c in self.v.maps)):
            self.message='Check your live local cameras and active map before trying again.'
            return
        if action=='enroll' and len(saved or self.gallery)<LIMIT:
            if persistent:
                self.pending_until=deadline
            elif not self.gallery:
                self.hours=value
            elif self.hours!=value:
                self.message='Clear the current samples to start a different session length.'
                return
            now=f.clock()
            token=time.monotonic_ns()
            self.pending=(i,token,now)
            f.alignment.send(i,'enroll',(token,now))
            self.message='Checking the next frame…'
        elif action in ('compare','automatic') and (saved or self.gallery):
            if action=='automatic' and (self.v.plan['marker'] or
                                       any(a['kind']=='staff' for a in self.v.plan['areas'])):
                self.message='Turn off the shirt filter and remove staff-only zones before automatic exclusion.'
                return
            if persistent:
                try:
                    self.gallery=self.store.load(self.v.key)
                except (OSError,ValueError):
                    self.message='Could not unlock every sample. Check protected storage. Matching is off.'
                    return
                if not self.gallery or not self.v.open_now() or time.time()>=deadline or not self.v.ready(i):
                    self.unload()
                    self.message='Check your cameras and closing time before resuming.'
                    return
                self.loaded=True
                # Also cap every worker's comparison window at this shift's
                # closing time, even if the controller cannot send a stop.
                self.wall_end=min(deadline,f.daily.shift_end or deadline)
                self.ends=f.clock()+self.wall_end-time.time()
            self.scanning=True
            self.automatic=action=='automatic'
            self.epoch+=1
            self.message=('Automatic exclusion is on for map totals.' if self.automatic
                          else 'Review only. Check outlined dots before marking staff.')
            self.v.attach()

    def receive(self,i,token,stamp,feature):
        self.expire()
        if not self.pending or self.pending[:2]!=(i,token):
            if feature is not None:
                feature.fill(0)
            return
        start=self.pending[2]
        deadline,self.pending_until=self.pending_until,0
        self.pending=None
        if feature is None or not start<=stamp<=start+SAMPLE_LIFE or not self.v.ready(i):
            if feature is not None:
                feature.fill(0)
            self.message='No clear sample. Centre one person facing the camera in good light. Move closer and retry.'
            return
        if deadline:
            try:
                self.store.add(self.v.key,deadline,feature)
                self.message=f"Saved sample #{self.saved()[-1][0]} for this show. Matching is off."
            except (ValueError,OSError):
                self.message='Could not save enrollment. Check local protected storage and end time.'
            finally:
                feature.fill(0)
            return
        if not self.gallery:
            self.ends=self.v.f.clock()+self.hours*3600
            self.wall_end=time.time()+self.hours*3600
        self.gallery.append(feature)
        self.message='Sample added in memory. Add another sample or start comparisons.'

    def remaining(self):
        if not self.ends:
            return 0
        return max(0,min(self.ends-self.v.f.clock(),self.wall_end-time.time()))

    def expire(self):
        now=self.v.f.clock()
        if self.store:
            self.store.sweep()
        preopen=self.v.enabled and self.pending_until>time.time() and closing_time(self.v.plan['hours'])>time.time()
        if (self.gallery or self.pending) and (not (preopen or self.v.open_now()) or (self.ends and not self.remaining())):
            stored=self.loaded or self.pending_until
            if self.loaded and not self.v.f.daily.armed and now>=self.ends and self.wall_end>time.time():
                self.store.retire(self.v.key)
            self.clear('Matching off. Event samples locked or expired.' if stored
                       else 'Face review expired. All samples cleared.')
            self.v.attach()
        elif self.pending and now-self.pending[2]>SAMPLE_LIFE:
            self.pending=None
            self.pending_until=0
            self.message='Sample timed out. Check the camera and retry.'

    def matches(self,epoch,queries,stamp):
        if not self.scanning or self.epoch!=epoch:
            return {}
        if not self.automatic:
            return {n:'review' for n,feature in queries if any(similar(feature,ref) for ref in self.gallery)}
        results={}
        for n,feature in queries:
            ranked=sorted((distance(feature,ref),k) for k,ref in enumerate(self.gallery))
            score,slot=ranked[0]
            if score>=AUTO_THRESHOLD or len(ranked)>1 and ranked[1][0]-score<MIN_SEPARATION:
                slot=None
            results[n]=Vote(slot,stamp)
        return results

    def state(self):
        rows=self.saved()
        return dict(storageCheck=self.storage_check,count=len(rows or self.gallery),scanning=self.scanning,automatic=self.automatic,
                    protectedBy=self.store.backend.label if self.store else '',
                    purgeWarning=self.store.warning if self.store else '',
                    samples=[row[0] for row in rows],deadline=rows[0][2] if rows else self.pending_until,
                    closes=closing_time(self.v.plan['hours']),
                    hours=self.hours,pending=bool(self.pending),
                    message=self.message,minutes=math.ceil(self.remaining()/60))
