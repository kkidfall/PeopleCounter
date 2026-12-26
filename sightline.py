"""Match two cameras from the same details on any fixed objects. No shared surface is assumed.

A detail seen in one view must lie along one line in the other. That line is all two
cameras can agree on without knowing how far away the detail is, so a person is matched
between views by following the top of their box along those lines for about a second.
"""
from collections import deque
from itertools import combinations
from math import dist, hypot, inf, log

MINIMUM=8
LIMIT=16
TOLERANCE=.02       # share of the preview diagonal a matched head may sit from its line
SPAN=1.6            # seconds of head positions sent with a crossing
FOCALS=(.45,.62,.85,1.15)   # trial lens lengths as a share of the longer preview side
SPREAD='Spread the points out. Avoid repeated locations.'
MORE='These details sit at different depths, which is fine. Match {} more to align by objects ({} of 8).'


def apart(F,p,q):
    """Pixels from q to the line p predicts in the second view, and from p to q's line in the first."""
    (a,b,c),(d,e,f),(g,h,i)=F
    x,y=p
    u,v=q
    second=(a*x+b*y+c,d*x+e*y+f)
    first=(a*u+d*v+g,b*u+e*v+h)
    value=abs(u*second[0]+v*second[1]+g*x+h*y+i)
    n,m=hypot(*second),hypot(*first)
    if n<1e-12 or m<1e-12:
        return inf,inf
    return value/n,value/m


def sight(F,point,size,reverse=False):
    """Where a clicked detail can be in the other view: the two ends of its line inside that preview."""
    (a,b,c),(d,e,f),(g,h,i)=F
    x,y=point
    l=(a*x+d*y+g,b*x+e*y+h,c*x+f*y+i) if reverse else (a*x+b*y+c,d*x+e*y+f,g*x+h*y+i)
    w,h=size[0]-1,size[1]-1
    ends=[]
    if abs(l[1])>1e-12:
        ends+=[(0,-l[2]/l[1]),(w,-(l[2]+l[0]*w)/l[1])]
    if abs(l[0])>1e-12:
        ends+=[(-l[2]/l[0],0),(-(l[2]+l[1]*h)/l[0],h)]
    inside=sorted({(round(u),round(v)) for u,v in ends if -.5<=u<=w+.5 and -.5<=v<=h+.5})
    if len(inside)<2 or dist(inside[0],inside[-1])<20:
        return None
    return inside[0],inside[-1]


def _camera(np,size,share):
    w,h=size
    f=share*max(w,h)
    return np.array([[f,0,w/2],[0,f,h/2],[0,0,1.]])


def _solve(fun,p,rounds=30):
    """Small damped least squares. The problems here have at most seven unknowns."""
    import numpy as np
    damping=1e-3
    r=fun(p)
    cost=r@r
    for _ in range(rounds):
        J=np.empty((len(r),len(p)))
        for k in range(len(p)):
            step=np.zeros(len(p))
            step[k]=1e-6
            J[:,k]=(fun(p+step)-r)/1e-6
        A,g=J.T@J,J.T@r
        for _ in range(8):
            try:
                move=np.linalg.solve(A+damping*np.diag(np.diag(A)+1e-9),-g)
            except np.linalg.LinAlgError:
                damping*=10
                continue
            trial=fun(p+move)
            if trial@trial<cost:
                gain=cost-trial@trial
                p,r,cost=p+move,trial,trial@trial
                damping=max(damping/5,1e-9)
                break
            damping*=10
        else:
            break
        if gain<1e-9*max(cost,1e-9):
            break
    return p,cost


def fit_objects(views):
    """The line relation between two views from 8–16 matched details at any depth."""
    import cv2 as cv
    import numpy as np
    a,b=[np.float64(v['marks']) for v in views]
    sizes=[tuple(v['size']) for v in views]
    n=len(a)
    if len(b)!=n or not MINIMUM<=n<=LIMIT:
        raise ValueError(f'Match {MINIMUM} to {LIMIT} numbered points in both cameras.')
    ones=np.ones((n,1))
    xa,xb=np.hstack((a,ones)),np.hstack((b,ones))
    low,high=log(.3),log(1.8)

    def relation(p,share):
        R=cv.Rodrigues(np.float64(p[:3]).reshape(3,1))[0]
        t=p[3:6]/max(np.linalg.norm(p[3:6]),1e-12)
        tx=np.array([[0,-t[2],t[1]],[t[2],0,-t[0]],[-t[1],t[0],0]])
        return np.linalg.inv(_camera(np,sizes[1],share)).T@tx@R@np.linalg.inv(_camera(np,sizes[0],share)),R,t

    def lens(p,share):
        return share if share is not None else float(np.exp(np.clip(p[6],low,high)))

    def residual(p,share=None,keep=None):
        F=relation(p,lens(p,share))[0]
        la,lb=xa@F.T,xb@F
        r=(xb*la).sum(1)/np.sqrt(la[:,0]**2+la[:,1]**2+lb[:,0]**2+lb[:,1]**2+1e-18)
        return r if keep is None else r[keep]

    limits=[max(6,.012*hypot(*size)) for size in sizes]

    def offsets(F):
        """How far each detail sits from its line, in units of the allowed click error."""
        rows=[apart(F,p,q) for p,q in zip(a.tolist(),b.tolist())]
        return np.array([max(second/limits[1],first/limits[0]) for second,first in rows])

    def ahead(p,share,keep):
        """Share of the kept details that end up in front of both cameras."""
        _,R,t=relation(p,share)
        na=(np.linalg.inv(_camera(np,sizes[0],share))@xa[keep].T)[:2]
        nb=(np.linalg.inv(_camera(np,sizes[1],share))@xb[keep].T)[:2]
        X=cv.triangulatePoints(np.hstack((np.eye(3),np.zeros((3,1)))),np.hstack((R,t.reshape(3,1))),na,nb)
        with np.errstate(divide='ignore',invalid='ignore'):
            X=(X[:3]/X[3]).T
        return float(((X[:,2]>0)&((X@R.T+t)[:,2]>0)).mean())

    rng=np.random.default_rng(0)
    subsets=[rng.choice(n,5,replace=False) for _ in range(48)]
    everything=np.ones(n,bool)
    best=None
    for share in FOCALS:
        inverse=[np.linalg.inv(_camera(np,size,share)) for size in sizes]
        na=(inverse[0]@xa.T).T[:,:2].copy()
        nb=(inverse[1]@xb.T).T[:,:2].copy()
        found=[]
        for idx in subsets:
            try:
                E,_=cv.findEssentialMat(na[idx],nb[idx],np.eye(3),method=0)
            except cv.error:
                continue
            if E is None:
                continue
            for k in range(len(E)//3):
                e=E[3*k:3*k+3]
                d=offsets((inverse[1].T@e@inverse[0]).tolist())
                found.append((float(np.minimum(d,2)@np.minimum(d,2)),e,d))
        found.sort(key=lambda item:item[0])
        for _,e,d in found[:4]:
            R1,R2,t=cv.decomposeEssentialMat(e)
            start=d<4 if (d<4).sum()>=7 else everything
            for R in (R1,R2):
                for sign in (1,-1):
                    p=np.r_[cv.Rodrigues(R)[0].ravel(),sign*t.ravel()]
                    if ahead(p,share,start)<.7:
                        continue
                    # Fit, drop details that sit far from their lines, and fit again without them.
                    keep=start
                    for _ in range(3):
                        p,_=_solve(lambda q:residual(q,share,keep),p)
                        d=offsets(relation(p,share)[0].tolist())
                        kept=d<2
                        if kept.sum()<7 or (kept==keep).all():
                            break
                        keep=kept
                    score=float(np.minimum(d,2)@np.minimum(d,2))
                    if ahead(p,share,keep)>=.9 and (best is None or score<best[0]):
                        best=(score,p,share,keep)
    disagree='The numbered points disagree. Check that each number marks the same detail in both views.'
    if best is None:
        raise ValueError(disagree)
    _,p,share,keep=best
    # Let the lens length move too. It is weakly determined, but the lines it gives are what matter.
    cost=residual(p,share,keep)@residual(p,share,keep)
    q,free=_solve(lambda v:residual(v,None,keep),np.r_[p,log(share)])
    if free<cost and ahead(q,lens(q,None),keep)>=.9:
        p,share=q[:6],lens(q,None)
    # Settle on the details that agree, fitted without the ones that do not.
    for _ in range(3):
        d=offsets(relation(p,share)[0].tolist())
        kept=d<2
        if kept.sum()<7 or (kept==keep).all():
            break
        keep=kept
        p,_=_solve(lambda v:residual(v,share,keep),p)
    F=relation(p,share)[0]
    F=(F/np.linalg.norm(F)).tolist()
    d=offsets(F)
    wrong=[int(k)+1 for k in np.flatnonzero(d>=2)]
    spare=n//4          # details that may be left out of a larger set
    if len(wrong)>max(2,spare) or n-len(wrong)<7:
        raise ValueError(disagree)
    if len(wrong)>spare or n-len(wrong)<MINIMUM:
        names='Point '+str(wrong[0]) if len(wrong)==1 else f'Points {wrong[0]} and {wrong[1]}'
        raise ValueError(f'{names} {"does" if len(wrong)==1 else "do"} not line up with the others. '+
                         ('Click one more matching detail in both cameras, or undo back to it and click it again.'
                          if n<LIMIT else 'Undo back to it on both cameras and click the same detail again.'))
    errors=[max(apart(F,p1,p2)) for k,(p1,p2) in enumerate(zip(a.tolist(),b.tolist()),1) if k not in wrong]
    fit=dict(matches=n-len(wrong),model='Objects',error=round(max(errors),1))
    if wrong:
        # One imprecise click must not block the rest. The fit does not use these.
        fit['left']=wrong
    return F,fit

def fit_any(views):
    """Flat mapping when the details share one surface, lines when they do not."""
    import cv2 as cv
    import numpy as np
    from booth import fit_points, project
    a,b=[v['marks'] for v in views]
    n=len(a)
    if len(b)!=n or not 3<=n<=LIMIT:
        raise ValueError(f'Match 3 to {LIMIT} numbered points in both cameras.')
    close=[{pair for pair in combinations(range(n),2) if dist(pts[pair[0]],pts[pair[1]])<10} for pts in (a,b)]
    if close[0]&close[1]:
        # The same place in both views is one detail marked twice.
        raise ValueError(SPREAD)
    # Two details can line up in one view and stand apart in the other. That only happens
    # at different depths, so it is fine for objects and rules out one flat surface.
    flat=not (close[0]|close[1])
    if n<=5:
        if not flat:
            raise ValueError(MORE.format(MINIMUM-n,n))
        try:
            matrices,fit=fit_points(views)
            return matrices,None,fit
        except ValueError as error:
            # Not one flat surface. That is expected for details on objects, so keep collecting.
            raise ValueError(MORE.format(MINIMUM-n,n)) from error
    if n<MINIMUM:
        raise ValueError(MORE.format(MINIMUM-n,n))
    # Eight or more details on one flat surface, or two cameras that only differ by a turn,
    # are fully described by the flat mapping. Lines would be badly determined there.
    try:
        H,_=cv.findHomography(np.float64(a),np.float64(b),0)
    except cv.error:
        H=None
    if flat and H is not None and np.isfinite(H).all() and np.linalg.cond(H)<1e9:
        matrices=[H.tolist(),np.linalg.inv(H).tolist()]
        errors=[]
        for i,M in enumerate(matrices):
            for p,q in zip(views[i]['marks'],views[1-i]['marks']):
                r=project(M,p)
                errors.append(dist(q,r)/max(6,.012*hypot(*views[1-i]['size'])) if r else inf)
        z=[[M[2][0]*x+M[2][1]*y+M[2][2] for x,y in views[i]['marks']] for i,M in enumerate(matrices)]
        if max(errors)<=1 and all(min(v)>0 or max(v)<0 for v in z):
            return matrices,None,dict(matches=n,model='Perspective',
                                      error=round(max(errors)*max(6,.012*hypot(*views[0]['size'])),1))
    F,fit=fit_objects(views)
    return None,F,fit


class Heads:
    """Box tops for the last couple of seconds. Coordinates only, no identities or pixels."""
    def __init__(self):
        self.frames=deque()

    def observe(self,stamp,boxes):
        while self.frames and stamp-self.frames[0][0]>SPAN+.4:
            self.frames.popleft()
        self.frames.append((stamp,[((l+r)/2,t,b-t,b) for l,t,r,b in boxes]))

    def trail(self,x,y):
        """Follow the person whose feet are at a crossing back through recent frames."""
        if not self.frames:
            return ()
        stamp,now=self.frames[-1]
        near=[(hypot(cx-x,bottom-y),cx,top,height) for cx,top,height,bottom in now
              if hypot(cx-x,bottom-y)<=max(14,.35*height)]
        if not near:
            return ()
        _,hx,hy,height=min(near)
        result=[(stamp,hx,hy)]
        last=stamp
        for at,heads in reversed(list(self.frames)[:-1]):
            if stamp-at>SPAN or last-at>.5:
                break
            reach=max(10,.45*height)*min(3,max(1,(last-at)/.1))
            options=[(hypot(cx-hx,top-hy),cx,top,h) for cx,top,h,_ in heads
                     if .7<h/height<1.4 and hypot(cx-hx,top-hy)<=reach]
            if options:
                _,hx,hy,height=min(options)
                result.append((at,hx,hy))
                last=at
        return tuple((round(t,3),round(u,1),round(v,1)) for t,u,v in reversed(result))


def at(trail,when):
    """A trail's position at one moment, between samples no more than 0.3 s apart."""
    for (t0,x0,y0),(t1,x1,y1) in zip(trail,trail[1:]):
        if t0<=when<=t1 and t1-t0<=.3:
            k=(when-t0)/(t1-t0) if t1>t0 else 0
            return x0+k*(x1-x0),y0+k*(y1-y0)
    for t,x,y in (trail[:1]+trail[-1:]):
        if abs(t-when)<=.06:
            return x,y
    return None


def trail_gap(F,first,second,sizes):
    """Up to 1 when two head trails stay on each other's lines while both are seen."""
    limits=[TOLERANCE*hypot(*size) for size in sizes]
    scores=[]
    for t,x,y in first:
        other=at(second,t)
        if other:
            d=apart(F,(x,y),other)
            scores.append(max(d[0]/limits[1],d[1]/limits[0]))
    if len(scores)<3:
        for t,u,v in second:
            own=at(first,t)
            if own:
                d=apart(F,own,(u,v))
                scores.append(max(d[0]/limits[1],d[1]/limits[0]))
    if len(scores)<3:
        return inf
    scores.sort()
    return scores[len(scores)//2]
