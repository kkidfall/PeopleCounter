"""Short-lived geometry observations for a guided walk on a single computer."""
from collections import deque
from math import dist

from auto_align import UNIT, check_marks, outline
from counter import footpoint
from floor import transform

WINDOW=30
SKEW=.12


def five_points(views):
    """Points 1–4 define the patch. Check both directions on independent point 5."""
    quads=[v['marks'][:4] for v in views]
    for i,quad in enumerate(quads):
        warning=check_marks(quad) if len(quad)==4 else ''
        if warning:
            raise ValueError(('Primary' if i==0 else 'Second')+' view · '+warning.replace('A, B, C and D','1, 2, 3 and 4'))
    if any(len(v['marks'])!=5 for v in views):
        return None
    inside=[]
    for i,source in enumerate(views):
        dot=source['marks'][4]
        uv=transform(quads[i],UNIT)(*dot)
        if uv is None or not all(.05<=u<=.95 for u in uv):
            raise ValueError('Place point 5 inside the outline, away from the edges.')
        inside.append(uv)
    errors=[]
    for i,uv in enumerate(inside):
        target=views[1-i]
        prediction=transform(UNIT,quads[1-i])(*uv)
        if prediction is None:
            raise ValueError('Check the point order in both views.')
        error=dist(prediction,target['marks'][4])
        if error>max(6,.012*dist((0,0),target['size'])):
            raise ValueError(f'Point 5 is off by {error:.0f} px. Undo and check the matching floor points.')
        errors.append(error)
    return dict(error=round(max(errors),1),matches=5)


class Motion:
    """Cache just box bottoms and heights for a fraction of a second, without IDs."""
    def __init__(self):
        self.recent=deque(maxlen=36)

    def observe(self,stamp,boxes,dims):
        w,h=dims
        now=[(*footpoint(box,.05),box[3]-box[1]) for box in boxes
             if box[3]<h-3 and box[1]>1 and box[3]-box[1]>=28 and box[0]>1 and box[2]<w-2]
        while self.recent and stamp-self.recent[0][0]>.5:
            self.recent.popleft()
        self.recent.append((stamp,now))
        if not now or stamp-self.recent[0][0]<.24:
            return None
        before=self.recent[0][1]
        moving=[]
        for x,y,height in now:
            options=sorted(dist((x,y),(u,v)) for u,v,z in before if .65<z/height<1.55)
            if not options or options[0]>height*.85 or options[0]<max(5,height*.055):
                continue
            if len(options)>1 and options[1]<options[0]+.08*height:
                return None
            moving.append((x,y))
        return moving[0] if len(moving)==1 else None


class Walk:
    """Only one distinct moving candidate on both feeds may contribute per timestamp."""
    def __init__(self,started):
        self.started=started
        self.series=[deque(maxlen=320),deque(maxlen=320)]

    def add(self,index,stamp,point):
        samples=self.series[index]
        if stamp<self.started or stamp>self.started+WINDOW or samples and stamp<=samples[-1][0]:
            return
        samples.append((stamp,point))

    def matches(self):
        left,right=self.series
        if not right:
            return []
        result=[]
        j=0
        for t,p in left:
            if p is None or j>=len(right):
                continue
            while j+1<len(right) and abs(right[j+1][0]-t)<abs(right[j][0]-t):
                j+=1
            other,q=right[j]
            if q is None or abs(other-t)>SKEW:
                continue
            j+=1
            if all(dist(p,a)>=6 and dist(q,b)>=6 for a,b in result):
                result.append((p,q))
        return result

    def solve(self,sizes):
        import numpy as np
        import cv2 as cv
        rows=self.matches()
        if len(rows)<20:
            raise ValueError('Too few matched positions. Walk alone in a wide loop visible to both cameras.')
        a,b=np.float32(rows).transpose(1,0,2).copy()
        # Set aside whole groups of steps before estimating the plane.
        test=np.arange(len(a))%8<2
        weak='The paths disagree. Keep both feet visible and try a slower loop, or match five points.'
        for pts,(w,h) in zip((a,b),sizes):
            if cv.contourArea(cv.convexHull(pts))<.045*w*h:
                raise ValueError('Walk a wider loop with turns. A straight path cannot locate the floor.')
        H,mask=cv.findHomography(a[~test],b[~test],cv.RANSAC,9.,maxIters=3000,confidence=.999)
        if H is None or not np.isfinite(H).all() or np.linalg.cond(H)>1e8:
            raise ValueError(weak)
        def residual(src,dst,matrix):
            return np.linalg.norm(cv.perspectiveTransform(src[None],matrix)[0]-dst,axis=1)
        errors=np.maximum(residual(a,b,H),residual(b,a,np.linalg.inv(H)))
        support=(errors<=10)&~test
        support[~test]&=mask.ravel().astype(bool)
        if (support.sum()<.75*sum(~test) or (errors[test]<=12).mean()<.75
                or np.median(errors[test])>7 or np.median(errors[~test])>6):
            raise ValueError(weak)
        # Require motion in both axes and across the patch, not just one track line.
        for cloud in (a[support],b[support]):
            width,height=cv.minAreaRect(cloud)[1]
            if min(width,height)<.16*max(width,height):
                raise ValueError('Walk around the edges and through the middle of the shared floor.')
        quad=outline(a[support],b[support],H,sizes)
        return quad,dict(matches=int(support.sum()),tested=int(test.sum()),
                         error=round(float(np.median(errors[test])),2))
