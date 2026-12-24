"""Local adaptations of ByteTrack and OC-SORT for transient booth tracks.

Only a measurement can update the counter. All state here is per feed.
"""
from collections import deque
from math import hypot
from counter import Track

MODES=('classic','bytetrack','ocsort','hybrid','steady')


def assignment(weights):
    """Rectangular Hungarian assignment. Each row may take a zero-value dummy."""
    if not weights or not weights[0]:
        return []
    n,m=len(weights),len(weights[0])
    cols=m+n
    u=[0.]*(n+1)
    v=[0.]*(cols+1)
    owner=[0]*(cols+1)
    prev=[0]*(cols+1)
    for start in range(1,n+1):
        owner[0]=start
        j=0
        slack=[float('inf')]*(cols+1)
        seen=set()
        while owner[j]:
            seen.add(j)
            i=owner[j]
            step=float('inf')
            for k in range(1,cols+1):
                if k in seen:
                    continue
                cost=-(weights[i-1][k-1] if k<=m else 0)-u[i]-v[k]
                if cost<slack[k]:
                    slack[k],prev[k]=cost,j
                if slack[k]<step:
                    step,nxt=slack[k],k
            for k in range(cols+1):
                if k in seen:
                    u[owner[k]]+=step
                    v[k]-=step
                else:
                    slack[k]-=step
            j=nxt
        while j:
            owner[j]=owner[prev[j]]
            j=prev[j]
    return [(i-1,j-1) for j,i in enumerate(owner[1:m+1],1) if i and weights[i-1][j-1]>0]


def iou(a,b):
    x,y,r,s=a
    l,t,u,v=b
    overlap=max(0,min(r,u)-max(x,l))*max(0,min(s,v)-max(y,t))
    return overlap/max(1,(r-x)*(s-y)+(u-l)*(v-t)-overlap)


def center(box):
    l,t,r,b=box
    return (l+r)/2,(t+b)/2


class Motion:
    """Constant velocity Kalman filter for box centre and dimensions.

    Four independent 2-state filters, with shared covariance in pixel units.
    Stored state is the posterior at the last observation.
    """
    def __init__(self,box):
        self.state=(*center(box),box[2]-box[0],box[3]-box[1])
        self.velocity=(0.,)*4
        self.cov=(9.,0.,64.)

    def predict(self,dt):
        return tuple(x+dt*v for x,v in zip(self.state,self.velocity))

    def box(self,dt):
        x,y,w,h=self.predict(dt)
        w,h=max(2,w),max(2,h)
        return x-w/2,y-h/2,x+w/2,y+h/2

    def correct(self,z,dt):
        p,c,q=self.cov
        # F P F^T + Q, with one unit of velocity noise per frame.
        p,c,q=(p+2*dt*c+dt*dt*q+dt*(dt+1)*(2*dt+1)/6,
               c+dt*q+dt*(dt+1)/2,q+dt)
        k,g=p/(p+9),c/(p+9)
        prior=self.predict(dt)
        error=[a-b for a,b in zip(z,prior)]
        self.state=tuple(a+k*d for a,d in zip(prior,error))
        self.velocity=tuple(v+g*d for v,d in zip(self.velocity,error))
        self.cov=((1-k)*p,(1-k)*c,q-g*c)

    def update(self,old,new,dt,replay):
        z=(*center(new),new[2]-new[0],new[3]-new[1])
        if replay and dt>1:
            start=(*center(old),old[2]-old[0],old[3]-old[1])
            for i in range(1,dt):
                self.correct([a+(b-a)*i/dt for a,b in zip(start,z)],1)
            dt=1
        self.correct(z,dt)


class BoxTrack(Track):
    def __init__(self,point,box):
        super().__init__(*point)
        self.box=box
        self.motion=Motion(box)
        self.history=deque([center(box)],maxlen=4)
        self.weak=0

    def momentum(self,box):
        x,y=self.history[0]
        a,b=self.history[-1]
        u,v=center(box)
        scale=hypot(a-x,b-y)*hypot(u-x,v-y)
        if scale<4:
            return 0
        return ((a-x)*(u-x)+(b-y)*(v-y))/scale


def update(c,boxes,points,weak,weak_points,mode):
    """Assign strong boxes globally, then optionally rescue active tracks."""
    oc=mode in ('ocsort','hybrid')
    byte=mode in ('bytetrack','hybrid')
    c.events=[]
    c.visible=[None]*len(boxes)
    used=set()
    taken=set()

    def run(low=False,recover=False):
        pool=weak if low else boxes
        coords=weak_points if low else points
        rows=[i for i,t in enumerate(c.tracks) if i not in used and
              (not low or (not t.missed and t.inside is not None and t.weak<c.max_missed))]
        cols=[j for j in range(len(pool)) if low or j not in taken]
        weights=[]
        for i in rows:
            track=c.tracks[i]
            predicted=track.box if recover else track.motion.box(track.missed+1)
            costs=[]
            for j in cols:
                overlap=iou(predicted,pool[j])
                minimum=.45 if low else .3 if recover else .2
                bonus=.18*track.momentum(pool[j]) if oc and not recover and not low else 0
                costs.append(overlap+bonus if overlap>=minimum else 0)
            weights.append(costs)
        for ri,cj in assignment(weights):
            i,j=rows[ri],cols[cj]
            t=c.tracks[i]
            used.add(i)
            t.motion.update(t.box,pool[j],t.missed+1,oc)
            t.box=pool[j]
            t.history.append(center(t.box))
            t.x,t.y=coords[j]
            t.missed=0
            if low:
                # A low score can maintain motion but cannot establish a side,
                # advance confirmation or create a crossing on its own.
                t.weak+=1
                t.streak=0
                continue
            t.weak=0
            taken.add(j)
            c.visible[j]=t
            event=t.observe(c.observed_side(t))
            if event is not None:
                c.events.append((event,t.x,t.y))
                c.entered+=int(event)
                c.left+=int(not event)

    run()
    if oc:
        run(recover=True)
    if byte and weak:
        run(low=True)
    for i,t in enumerate(c.tracks):
        if i not in used:
            t.missed+=1
            t.streak=0
    c.tracks=[t for t in c.tracks if t.missed+t.weak<=c.max_missed]
    for j,box in enumerate(boxes):
        if j not in taken:
            t=BoxTrack(points[j],box)
            t.observe(c.side(t.x,t.y))
            c.tracks.append(t)
            c.visible[j]=t
