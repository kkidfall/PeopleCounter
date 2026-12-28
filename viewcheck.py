"""Compare a camera's view with the one saved when it was set up.

Only positions and 256-bit descriptions of details in the fixed background are
kept. Areas with detected people are left out. No picture is stored.
"""
import base64
import json
import time
from math import hypot

DETAILS=320
SHIFT=14        # pixels in the preview, as for movement during a session
DISTANCE=40     # largest descriptor difference for one matching detail
FIT=4           # pixels from the common movement of the whole view


def spread(points,size):
    """A person, screen or moving prop in one region is not the whole view."""
    w,h=size
    if len(points)<18:
        return False
    xs,ys=[p[0] for p in points],[p[1] for p in points]
    return (max(xs)-min(xs)>.45*w and max(ys)-min(ys)>.35*h
            and len({(int(3*x/w),int(3*y/h)) for x,y in points})>=5)


def details(view,boxes):
    """Positions and descriptors of the background. None where there is too little."""
    import cv2 as cv
    import numpy as np
    mask=np.full(view.shape[:2],255,np.uint8)
    for l,t,r,b in boxes:
        mask[t:b,l:r]=0
    marks,desc=cv.ORB_create(nfeatures=DETAILS).detectAndCompute(view,mask)
    if desc is None or len(marks)<25:
        return None
    return [m.pt for m in marks],desc


def pack(size,lens,points,desc):
    return dict(size=[int(n) for n in size],lens=float(lens),
                points=[[round(float(x),1),round(float(y),1)] for x,y in points],
                desc=base64.b64encode(desc.tobytes()).decode('ascii'))


def unpack(saved):
    """Raises ValueError for anything that is not a complete saved view."""
    import numpy as np
    try:
        size=tuple(saved['size'])
        points=[(float(x),float(y)) for x,y in saved['points']]
        raw=base64.b64decode(saved['desc'],validate=True)
        if len(size)!=2 or not 18<=len(points)<=2*DETAILS or len(raw)!=32*len(points):
            raise ValueError
        return size,points,np.frombuffer(raw,np.uint8).reshape(-1,32)
    except (KeyError,TypeError,ValueError) as exc:
        raise ValueError('Unreadable saved view.') from exc


def shift(saved,now,size):
    """Pixels the view moved since it was saved, or None when it cannot tell.

    Changed lighting, a new backdrop or a camera that now points elsewhere all
    leave too few matching details. Those are reported as unknown, not as moved.
    """
    import cv2 as cv
    import numpy as np
    old_size,old,before=saved
    points,desc=now
    if tuple(old_size)!=tuple(size):
        return None
    pairs=[p for p in cv.BFMatcher(cv.NORM_HAMMING,crossCheck=True).match(before,desc) if p.distance<=DISTANCE]
    if len(pairs)<18:
        return None
    a=np.float32([old[p.queryIdx] for p in pairs])
    b=np.float32([points[p.trainIdx] for p in pairs])
    # One movement has to explain details all over the view. Unrelated scenes
    # can match by chance, but not in the same direction.
    model,kept=cv.findHomography(a,b,cv.RANSAC,FIT)
    if model is None:
        return None
    kept=kept.ravel().astype(bool)
    a,b=a[kept],b[kept]
    if not spread(a.tolist(),size):
        # A large turn leaves only part of the old view in the picture. Accept it
        # when nearly every match agrees.
        cells={(int(3*x/size[0]),int(3*y/size[1])) for x,y in a.tolist()}
        if len(a)<30 or len(a)<.6*len(pairs) or len(cells)<3:
            return None
    elif not spread(b.tolist(),size) and len(a)<30:
        return None
    # A tilted camera hardly moves the middle of the picture, so judge by the outer part.
    return float(np.percentile([hypot(*d) for d in (b-a).tolist()],75))


class Views:
    """The saved view of each camera, held in the booth database."""
    def __init__(self,fleet):
        self.f=fleet
        fleet.db.execute('CREATE TABLE IF NOT EXISTS camera_views(camera INTEGER PRIMARY KEY, stamp INTEGER, view TEXT)')
        # Cameras without a match whose boundary someone drew on the picture.
        fleet.db.execute('CREATE TABLE IF NOT EXISTS camera_drawn(camera INTEGER PRIMARY KEY)')
        self.saved={}
        self.stamps={}
        for i,stamp,raw in fleet.db.execute('SELECT * FROM camera_views').fetchall():
            try:
                self.saved[i],self.stamps[i]=json.loads(raw),stamp
            except ValueError:
                pass

    def matched(self,i):
        return (any(i in link.layout['ids'] for link in self.f.alignment.links.values())
                or str(i) in self.f.venue.plan['anchors'])

    def expected(self,i,lens=0):
        """For a new worker. A lens correction bends the whole view, so it needs a new one."""
        saved=self.saved.get(i)
        if not saved or saved.get('lens')!=float(lens or 0):
            return None
        # Nothing set up here depends on the view yet, so it may still be aimed freely.
        drawn=self.f.db.execute('SELECT 1 FROM camera_drawn WHERE camera=?',(i,)).fetchone()
        return saved if self.matched(i) or drawn else None

    def redrawn(self,i):
        """A boundary was drawn on the present picture. A match, if any, still decides."""
        with self.f.db as db:
            db.execute('INSERT OR IGNORE INTO camera_drawn VALUES(?)',(i,))
        if not self.matched(i):
            self.renew(i)

    def receive(self,i,view):
        """A worker sends one only when it had none to compare with, or was told to renew it."""
        unpack(view)
        stamp=int(time.time())
        with self.f.db as db:
            db.execute('INSERT OR REPLACE INTO camera_views VALUES(?,?,?)',(i,stamp,json.dumps(view)))
        self.saved[i],self.stamps[i]=view,stamp

    def renew(self,i):
        """Someone just confirmed where this camera points, for example by matching it."""
        with self.f.db as db:
            db.execute('DELETE FROM camera_views WHERE camera=?',(i,))
        self.saved.pop(i,None)
        self.stamps.pop(i,None)
        self.f.health.shifted.discard(i)
        job=self.f.running.get(i)
        if job and job.get('process') is not None and job['stop'] is None:
            job.pop('shifted',None)
            # Quality reports sent before the worker reads this still carry the old answer.
            job['renewals']=job.get('renewals',0)+1
            job['commands'].append(('renew-view',None))
            if job.get('quality'):
                job['quality']={**job['quality'],'moved':False,'view':None}
