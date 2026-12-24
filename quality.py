"""Per-input resolution requests and observed processing performance."""
import time
from collections import deque

SIZES={'auto':None,'1080p':(1920,1080),'4k':(3840,2160)}
ANALYSES=('standard','detail','native')


def check(capture,analysis):
    if not isinstance(capture,str) or capture not in SIZES or analysis not in ANALYSES:
        raise ValueError('Choose a listed capture resolution and analysis mode.')
    return capture,analysis


def request_size(cv,cap,capture):
    """The driver may decline, round or ignore these requests. Measure the decoded frame."""
    size=SIZES[capture]
    if size:
        for prop,value in zip((cv.CAP_PROP_FRAME_WIDTH,cv.CAP_PROP_FRAME_HEIGHT),size):
            try:
                cap.set(prop,value)
            except cv.error:
                # Backends without property controls can still return a usable picture.
                pass


class Rate:
    def __init__(self,clock=time.monotonic):
        self.clock=clock
        self.recent=deque(maxlen=256)
        self.sent=None
        self.size=None

    def observe(self,frame):
        h,w=frame.shape[:2]
        now=self.clock()
        if (w,h)!=self.size:
            self.recent.clear()
            self.size=(w,h)
            self.sent=None
        self.recent.append(now)
        while len(self.recent)>2 and self.recent[1]<now-3:
            self.recent.popleft()
        if self.sent is not None and now-self.sent<1:
            return None
        self.sent=now
        span=now-self.recent[0]
        fps=round((len(self.recent)-1)/span,1) if span>0 else None
        return dict(width=w,height=h,fps=fps)


class Quality:
    """Local profiles. Web callers can only change stopped, unscheduled feeds."""
    def __init__(self,station,multi):
        self.s=station
        self.multi=multi
        station.db.execute('''CREATE TABLE IF NOT EXISTS video_quality(
            location INTEGER PRIMARY KEY,capture TEXT,analysis TEXT)''')

    def options(self,i):
        if self.multi:
            if self.s.simulated:
                return None
            entry=self.s._feed(i)
            device=type(entry['source']) is int
        else:
            entry={}
            row=self.s.db.execute('SELECT camera FROM locations WHERE id=?',(i,)).fetchone()
            if row is None or row[0] is None:
                return None
            device=True
        row=self.s.db.execute('SELECT capture,analysis FROM video_quality WHERE location=?',(i,)).fetchone()
        capture,analysis=check(*(row or (entry.get('capture','auto'),entry.get('analysis','standard'))))
        return dict(capture=capture if device else 'auto',analysis=analysis)

    def state(self,i):
        settings=self.options(i)
        if settings is None:
            return None
        if self.multi:
            status=self.s.running.get(i,{}).get('quality')
            device=type(self.s.feeds[i]['source']) is int
        else:
            job=self.s.active
            status=job.quality if job and job.profile['id']==i else None
            device=True
        return dict(**settings,device=device,actual=status)

    def save(self,msg):
        i=msg.get('location')
        if type(i)!=int or not 0<i<2**63:
            raise ValueError('Invalid camera.')
        capture,analysis=check(msg.get('capture'),msg.get('analysis'))
        with self.s.lock:
            if not self.options(i):
                raise ValueError('Select a camera or video input.')
            if i in self.s.schedule.armed or self.s.schedule.active(i):
                raise ValueError('Stop this feed and disable its schedule before changing quality.')
            if self.multi and type(self.s.feeds[i]['source']) is not int and capture!='auto':
                raise ValueError('Files and streams use their original resolution.')
            with self.s.db as db:
                db.execute('INSERT OR REPLACE INTO video_quality VALUES(?,?,?)',(i,capture,analysis))
