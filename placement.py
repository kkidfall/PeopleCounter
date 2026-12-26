"""Put people on the booth map from two cameras matched by objects.

The matched details give where the two cameras sit relative to each other and a position
in space for every detail. Marking a few of those details on the map fixes the scale, the
direction and which way is up. A head seen by both cameras is then located in space and
dropped straight down onto the map, so nothing at ground level has to be in view.

Where only one camera sees a person, their head is placed where that camera's line of
sight meets head level. That level is learned from the heads both cameras see.
"""
from collections import deque
from hashlib import sha1
from math import hypot
import json

from sightline import TOLERANCE, _camera, _solve

MINIMUM=4           # details that must be marked on the map
SHARES=(.4,.48,.58,.7,.85,1.02,1.22,1.47)   # trial lens lengths as a share of the longer preview side
LIMIT=60            # cm a marked detail may sit from where the cameras put it
ABOVE,BELOW=70,75   # cm around the usual head level that still counts as a head
MARGIN=150          # cm outside the map that is still reported
LEVEL=120           # cm of misfit charged for a camera tilted fully sideways
LEARN=12            # clear sightings before the usual head level is trusted
BAND=40             # cm of head levels that count as one usual height
USUAL=1/6           # least downward slope of a line of sight placed at the usual head level
OWN=1/8             # the same for a person whose own head level was just measured
LEVELS={}
BUILT={}


def fingerprint(layout):
    """Changes whenever the pair is matched again, so old map marks are never reused."""
    views=[[list(v['size']),[list(p) for p in v['marks']]] for v in layout['views']]
    return sha1(json.dumps([list(layout['ids']),views]).encode()).hexdigest()[:12]


def key(ids):
    return '-'.join(map(str,sorted(ids)))


def _pose(np,cv,F,xa,xb,sizes,share):
    """Camera positions for one trial lens length, and the details in space."""
    K=[_camera(np,size,share) for size in sizes]
    inverse=[np.linalg.inv(k) for k in K]
    U,_,Vt=np.linalg.svd(K[1].T@F@K[0])
    E=U@np.diag([1.,1.,0.])@Vt
    na=np.ascontiguousarray((inverse[0]@xa.T).T[:,:2])
    nb=np.ascontiguousarray((inverse[1]@xb.T).T[:,:2])
    try:
        _,R,t,_=cv.recoverPose(E,na,nb,np.eye(3))
    except cv.error:
        return None

    def relation(p):
        R=cv.Rodrigues(np.float64(p[:3]).reshape(3,1))[0]
        t=p[3:6]/max(np.linalg.norm(p[3:6]),1e-12)
        tx=np.array([[0,-t[2],t[1]],[t[2],0,-t[0]],[-t[1],t[0],0]])
        return inverse[1].T@tx@R@inverse[0],R,t

    def residual(p):
        G=relation(p)[0]
        la,lb=xa@G.T,xb@G
        return (xb*la).sum(1)/np.sqrt(la[:,0]**2+la[:,1]**2+lb[:,0]**2+lb[:,1]**2+1e-18)

    p,_=_solve(residual,np.r_[cv.Rodrigues(R)[0].ravel(),t.ravel()])
    G,R,t=relation(p)
    X=cv.triangulatePoints(np.hstack((np.eye(3),np.zeros((3,1)))),np.hstack((R,t.reshape(3,1))),na.T,nb.T)
    with np.errstate(divide='ignore',invalid='ignore'):
        X=(X[:3]/X[3]).T
    if not np.isfinite(X).all() or ((X[:,2]>0)&((X@R.T+t)[:,2]>0)).mean()<.9:
        return None
    return K,inverse,R,t,G,X


def _onto_map(np,cv,X,P,down,level):
    """Scale, turn and shift that drop points in space onto the map. Six unknowns."""
    def residual(p):
        Rm=cv.Rodrigues(np.float64(p[:3]).reshape(3,1))[0]
        # Cameras are rarely mounted tilted sideways, so each picture's horizontal should be
        # close to level. This steadies the fit when the marked details are at similar heights.
        return np.r_[(np.exp(p[3])*X@Rm[:2].T+p[4:6]-P).ravel(),LEVEL*(level@Rm[2])]

    centre=X.mean(0)
    _,_,Vt=np.linalg.svd(X-centre)
    normal=Vt[2]
    flat=X-np.outer((X-centre)@normal,normal)
    starts=[]
    for points in (X,flat):
        sol=np.linalg.lstsq(np.c_[points,np.ones(len(points))],P,rcond=1e-9)[0]
        M=sol[:3].T
        variants=[M]
        if points is flat:
            # Details that share one surface fit two tilts equally well. Try both.
            a,b=M[0]@M[0],M[1]@M[1]
            c=M[0]@M[1]
            w1=np.sqrt(max(0,((b-a)+np.sqrt((b-a)**2+4*c*c))/2))
            w2=-c/w1 if w1>1e-9 else np.sqrt(max(0,a-b))
            variants=[M+sign*np.outer([w1,w2],normal) for sign in (1,-1)]
        for M in variants:
            U,S,Wt=np.linalg.svd(M,full_matrices=False)
            if S.mean()<1e-9:
                continue
            R2=U@Wt
            R=np.array([R2[0],R2[1],np.cross(R2[0],R2[1])])
            starts.append(np.r_[cv.Rodrigues(R)[0].ravel(),np.log(S.mean()),sol[3]])
    found=[]
    for start in starts:
        p,cost=_solve(residual,start,40)
        Rm=cv.Rodrigues(np.float64(p[:3]).reshape(3,1))[0]
        found.append((float(np.sqrt(cost/(2*len(X)+len(level)))),bool(Rm[2]@down>0),p,Rm))
    if not found:
        return None
    best=min(found,key=lambda item:item[0])
    # Looking down on the map, a camera mounted the right way up has its picture's
    # downward direction pointing at the ground. Prefer that reading when it fits about as well.
    upright=[item for item in found if item[1]]
    if upright:
        choice=min(upright,key=lambda item:item[0])
        if choice[0]<=max(1.6*best[0],best[0]+4):
            best=choice
    rms,_,p,Rm=best
    return rms,float(np.exp(p[3])),Rm,p[4:6]


class Placement:
    def __init__(self,layout,floor,size):
        import cv2 as cv
        import numpy as np
        self.np=np
        self.ids=list(layout['ids'])
        self.sizes=[tuple(v['size']) for v in layout['views']]
        a,b=[np.float64(v['marks']) for v in layout['views']]
        numbers=sorted(floor,key=int)
        index=[int(n)-1 for n in numbers]
        if len(index)<MINIMUM:
            raise ValueError(f'Mark at least {MINIMUM} of the numbered details on the map.')
        if not all(0<=k<len(a) for k in index):
            raise ValueError('The camera match changed. Mark its details on the map again.')
        P=np.float64([floor[n] for n in numbers])
        # Two details may share a map position, one above the other. They only need to span some distance.
        if hypot(*(P.max(0)-P.min(0)))<100:
            raise ValueError('Spread the marked details across the map.')
        ones=np.ones((len(a),1))
        xa,xb=np.hstack((a,ones)),np.hstack((b,ones))
        F=np.float64(layout['fundamental'])
        best=None
        for share in SHARES:
            pose=_pose(np,cv,F,xa,xb,self.sizes,share)
            if pose is None:
                continue
            K,inverse,R,t,G,X=pose
            down=np.array([0,1.,0])+R.T@np.array([0,1.,0])
            level=np.array([[1.,0,0],R.T@np.array([1.,0,0])])
            fit=_onto_map(np,cv,X[index],P,down,level)
            if fit and (best is None or fit[0]<best[0][0]):
                best=fit,pose
        if best is None:
            raise ValueError('These details cannot be placed. Match the cameras again with more points.')
        (_,self.scale,self.Rm,self.c),(self.K,self.inverse,self.R,self.t,self.F,X)=best
        gaps=np.linalg.norm(self.scale*X[index]@self.Rm[:2].T+self.c-P,axis=1)
        worst=int(gaps.argmax())
        if gaps[worst]>LIMIT:
            raise ValueError(f'Detail {numbers[worst]} is {round(float(gaps[worst]))} cm from where the cameras '
                             'place it. Check it on the map, or leave it out.')
        self.centre=-self.R.T@self.t
        self.size=tuple(size)
        self.limits=[TOLERANCE*hypot(*s) for s in self.sizes]
        self.base=float(np.median(self.scale*X@self.Rm[2]))
        self.spots=(self.scale*X@self.Rm[:2].T+self.c).round(1).tolist()
        self.heights=LEVELS.setdefault(fingerprint(layout)+json.dumps(floor,sort_keys=True),deque(maxlen=900))
        self.quality=dict(model='Objects',matches=len(index),error=round(float(gaps.max()),1))
        self.name=fingerprint(layout)+sha1(json.dumps(floor,sort_keys=True).encode()).hexdigest()[:12]
        self.seed=None          # usual head level kept from an earlier run
        self.settled=(None,None)
        self.memory=[[],[]]     # recent heads per camera with the level both cameras measured
        self.reach=[.06*hypot(*s) for s in self.sizes]

    def level(self):
        """Usual head level once enough clear sightings are in, as cm along the downward direction."""
        if len(self.heights)<LEARN:
            return self.seed
        if self.settled[0]!=(len(self.heights),self.heights[0],self.heights[-1]):
            # The commonest height, so a child, a seated person or a wrong pairing cannot drag it.
            rows=sorted(self.heights)
            best=start=0
            span=(0,0)
            for end,value in enumerate(rows):
                while value-rows[start]>BAND:
                    start+=1
                if end-start>=best:
                    best,span=end-start,(start,end)
            self.settled=(len(self.heights),self.heights[0],self.heights[-1]),rows[(span[0]+span[1])//2]
        return self.settled[1]

    def pixel(self,p,which,level=None):
        """Where a map position at head level appears in one of the two cameras."""
        np=self.np
        level=level if level is not None else self.level()
        level=self.base if level is None else level
        X=self.Rm.T@(np.array([p[0]-self.c[0],p[1]-self.c[1],level])/self.scale)
        if which:
            X=self.R@X+self.t
        if X[2]<=1e-6:
            return None
        q=self.K[which]@X
        return float(q[0]/q[2]),float(q[1]/q[2])

    def single(self,which,x,y,level,slope):
        """Map position of a head only one camera sees, from where its line of sight meets a head level."""
        np=self.np
        d=self.inverse[which]@np.array([x,y,1.])
        origin=np.zeros(3)
        if which:
            d,origin=self.R.T@d,self.centre
        fall=self.Rm[2]@d
        across=np.sqrt(max(d@d-fall*fall,1e-18))
        # A line of sight that runs nearly level meets the head level far too vaguely to use.
        if abs(fall)<slope*across:
            return None
        reach=(level/self.scale-self.Rm[2]@origin)/fall
        if reach<=0:
            return None
        p=self.scale*self.Rm[:2]@(origin+reach*d)+self.c
        if not all(-MARGIN<=v<=edge+MARGIN for v,edge in zip(p,self.size)):
            return None
        return float(p[0]),float(p[1])

    def alone(self,p,which):
        """Whether one camera looks down on a head above this map position steeply enough to place it."""
        level=self.level()
        if level is None:
            return False
        q=self.pixel(p,which,level)
        return bool(q and self.single(which,*q,level,USUAL))

    def recall(self,which,x,y,now):
        """Head level of the person last seen at this spot in one camera, if they were recently measured."""
        best=None
        for row in self.memory[which]:
            gap=hypot(row[1]-x,row[2]-y)
            if now-row[0]<=1. and gap<=self.reach[which] and (best is None or gap<best[0]):
                best=gap,row
        return best[1] if best else None

    def remember(self,which,x,y,now,level):
        rows=self.memory[which]
        rows[:]=[row for row in rows if now-row[0]<=1.5][-80:]
        row=self.recall(which,x,y,now)
        if row:
            row[:]=[now,x,y,level]
        else:
            rows.append([now,x,y,level])

    def locate(self,first,second,now=0.):
        """Map positions for every head each camera sees, as one list per camera.

        Rows are (x, y, flag) at the top of each box. None stands for a camera with no read
        this time. A head both cameras see is located in space. A head only one camera sees is
        placed where its line of sight meets that person's own head level if both cameras
        measured them a moment ago, and otherwise the usual head level.
        """
        np=self.np
        views=[first or [],second or []]
        result=[[],[]]
        matched=[{},{}]
        options=[]
        if views[0] and views[1]:
            xa=np.float64([(x,y,1) for x,y,*_ in views[0]])
            xb=np.float64([(x,y,1) for x,y,*_ in views[1]])
            la,lb=xa@self.F.T,xb@self.F
            value=np.abs(la@xb.T)
            with np.errstate(divide='ignore',invalid='ignore'):
                gap=np.maximum(value/np.hypot(la[:,0],la[:,1])[:,None]/self.limits[1],
                               value/np.hypot(lb[:,0],lb[:,1])[None,:]/self.limits[0])
            rays=(self.inverse[0]@xa.T).T,(self.R.T@self.inverse[1]@xb.T).T
            c=self.centre
            for i,j in zip(*np.nonzero(gap<=1)):
                d1,d2=rays[0][i],rays[1][j]
                A=np.array([[d1@d1,-(d1@d2)],[d1@d2,-(d2@d2)]])
                if abs(np.linalg.det(A))<1e-12:
                    continue
                near,far=np.linalg.solve(A,[d1@c,d2@c])
                if near<=0 or far<=0:
                    continue
                X=(near*d1+c+far*d2)/2
                p=self.scale*self.Rm[:2]@X+self.c
                if not all(-MARGIN<=v<=edge+MARGIN for v,edge in zip(p,self.size)):
                    continue
                options.append((float(gap[i,j]),int(i),int(j),(float(p[0]),float(p[1])),float(self.scale*self.Rm[2]@X)))
        level=self.level()
        rows,columns={},{}
        for _,i,j,_,_ in options:
            rows[i]=rows.get(i,0)+1
            columns[j]=columns.get(j,0)+1
        scored=[]
        for g,i,j,p,down in options:
            # A head with a single possible partner teaches the usual level, even one outside
            # the range accepted so far. Otherwise a first odd height could never be corrected.
            if rows[i]==1 and columns[j]==1:
                self.heights.append(down)
            if level is not None:
                lower=down-level
                if not -ABOVE<=lower<=BELOW:
                    continue
                g+=.5*(lower/60)**2
            scored.append((g,i,j,p,down))
        for g,i,j,p,down in sorted(scored):
            if i in matched[0] or j in matched[1]:
                continue
            flag=bool(views[0][i][2] or views[1][j][2])
            matched[0][i]=matched[1][j]=p,flag
            self.remember(0,*views[0][i][:2],now,down)
            self.remember(1,*views[1][j][:2],now,down)
        for which,heads in enumerate(views):
            for n,(x,y,flag,*_) in enumerate(heads):
                if n in matched[which]:
                    result[which].append(matched[which][n])
                    continue
                own=self.recall(which,x,y,now)
                height=own[3] if own else level
                if height is None:
                    continue
                p=self.single(which,x,y,height,OWN if own else USUAL)
                if p:
                    result[which].append((p,bool(flag)))
                    if own:
                        self.remember(which,x,y,now,height)
        return result


def build(layout,floor,size):
    """Placement for a matched pair. Repeated requests for the same marks are answered from memory."""
    name=json.dumps([fingerprint(layout),floor,list(size)],sort_keys=True)
    if name not in BUILT:
        if len(BUILT)>=12:
            BUILT.clear()
        try:
            BUILT[name]=Placement(layout,floor,size)
        except ValueError as error:
            BUILT[name]=error
    if isinstance(BUILT[name],ValueError):
        raise ValueError(str(BUILT[name]))
    return BUILT[name]
