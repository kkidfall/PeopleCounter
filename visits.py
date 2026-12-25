"""Anonymous, short-lived floor observations. Persist only aggregate changes."""
from collections import defaultdict,deque
from staff_review import Vote
from dataclasses import dataclass,field
from math import dist
from tracking import assignment
from spatial import FloorOffsets
from counter import Track, cross, intersects

# Physical coordinates in cm. Never match people from one view to one another.
RADIUS=42
ISOLATED_RADIUS=80
GAP=1.4
OCCLUSION=3.0
GRID=(36,20)
# Seconds of temporary position history to allow a clear face just past the edge.
SETTLE=2.0
MAX_SKIP=.65
# Someone standing on the line has feet that jitter across it. Seconds of
# measured depth to keep for telling them apart from a walker.
LINGER=2.0


@dataclass(frozen=True)
class Step:
    now:float
    minute:int
    p:tuple
    old:tuple
    dt:float
    inside:bool
    change:bool|None
    interrupted:bool=False
    event:tuple|None=None


class Totals:
    def __init__(self):
        self.delta=defaultdict(float)
        self.heat=defaultdict(lambda:[0,0.,0.,0.])
        self.products=defaultdict(lambda:[0,0.])
        self.crossings=[]
        self.staff_crossings=[]
        self.evidence=[]



def fuse(views,visible=None,support=None,separate=None):
    groups=[]
    sources=[]
    ambiguous=set()
    uncertain=0
    for camera,rows in sorted(views.items(),key=lambda v:(-len(v[1]),v[0])):
        if not rows:
            continue
        gaps=[[max(dist(p,q) for q,_ in g) for p,_ in rows] for g in groups]
        weights=[[max(0,1000-d*1000/RADIUS) for d in row] for row in gaps]
        # A delayed or slightly misregistered observation may land beyond
        # the normal radius. Only accept an isolated, mutually visible pair.
        # Count it as uncertain. It cannot carry a staff vote.
        separated=set()
        if visible and gaps:
            choices=[sum(d<ISOLATED_RADIUS for d in column) for column in zip(*gaps)]
            for k,row in enumerate(gaps):
                if sum(d<ISOLATED_RADIUS for d in row)!=1:
                    continue
                j=min(range(len(row)),key=row.__getitem__)
                if (choices[j]==1 and RADIUS<=row[j]<ISOLATED_RADIUS and
                        all(visible(camera,q) for q,_ in groups[k]) and
                        all(visible(source,rows[j][0]) for source in sources[k])):
                    if separate and len(groups[k])==1 and separate(sources[k][0],groups[k][0][0],camera,rows[j][0]):
                        # Preserve both observations, but suppress any identity
                        # evidence until they are clearly separated again.
                        separated.add(j)
                    else:
                        weights[k][j]=1
                    ambiguous.add(k)
                    uncertain+=1
        matched=set()
        for i,j in assignment(weights):
            if sum(bool(x) for x in weights[i])>1 or sum(bool(w[j]) for w in weights)>1:
                uncertain+=1
                ambiguous.update(k for k,w in enumerate(weights) if w[j])
            groups[i].append(rows[j])
            sources[i].append(camera)
            matched.add(j)
        for j,row in enumerate(rows):
            if j not in matched:
                if j in separated:
                    ambiguous.add(len(groups))
                groups.append([row])
                sources.append([camera])
    def flag(i,g):
        if i in ambiguous:
            return 'uncertain'
        votes=[v for _,v in g if isinstance(v,Vote)]
        if votes:
            # Several views of one moment may cast only one vote.
            if len({v.slot for v in votes})!=1:
                return 'uncertain'
            return max(votes,key=lambda v:v.stamp)
        if any(v is True for _,v in g):
            return True
        return 'review' if any(v=='review' for _,v in g) else False
    points=[(tuple(sum(p[k] for p,_ in g)/len(g) for k in (0,1)),flag(i,g))
            for i,g in enumerate(groups)]
    if support is not None:
        support.extend(map(frozenset,sources))
    return points,uncertain


@dataclass
class Visit:
    key:int
    p:tuple
    seen:float
    born:float
    velocity:tuple=(0.,0.)
    side:Track=field(default_factory=lambda:Track(0,0))
    arrived:float|None=None
    staff:bool=False
    marker:int=0
    excluded:bool=False
    override:bool=False
    face_slot:int|None=None
    votes:deque=field(default_factory=deque)
    pending:deque=field(default_factory=deque)
    hints:int=0
    hint_at:float|None=None
    visited:bool=False
    outside:float=0
    samples:int=0
    recent:int=0
    approach:tuple|None=None
    cameras:frozenset=field(default_factory=frozenset)
    zones:set=field(default_factory=set)
    last_cell:tuple|None=None
    trail:deque=field(default_factory=lambda:deque(maxlen=16))
    last_cross:tuple|None=None
    hidden:bool=False
    confirming:bool=False
    steps:deque=field(default_factory=deque)

    def forget_face(self):
        self.votes.clear()
        self.face_slot=None
        self.excluded=False

    def vote(self,marker,dt):
        if self.override or dt>MAX_SKIP or marker=='uncertain':
            self.forget_face()
            return
        if not isinstance(marker,Vote):
            return
        if marker.slot is None or marker.slot!=self.face_slot:
            self.forget_face()
        if marker.slot is None:
            return
        self.face_slot=marker.slot
        while self.votes and marker.stamp-self.votes[0]>1.8:
            self.votes.popleft()
        if not self.votes or marker.stamp-self.votes[-1]>=.2:
            self.votes.append(marker.stamp)
        if len(self.votes)>=3 and self.votes[-1]-self.votes[0]>=.5:
            self.excluded=True

    def weight(self,p,now):
        dt=now-self.seen
        estimate=tuple(a+v*min(.45,dt) for a,v in zip(self.p,self.velocity))
        radius=min(170,32+dt*225)
        last=dist(self.p,p)
        gap=.72*dist(estimate,p)+.28*last
        # Across a gap, the person may have stopped or turned. A new
        # observation near the last measured feet is still plausible.
        if dt>.25:
            gap=min(last,gap)
        return 1-gap/radius if 0<dt<=GAP+1e-9 and gap<radius else 0


def can_wait(t):
    """Keep only stable anonymous approaches beyond the normal timeout."""
    return (not (t.staff or t.excluded or t.override or t.marker or t.hints or
                 t.votes or t.face_slot is not None or t.side.streak)
            and t.side.inside is not None and t.recent>=5 and len(t.trail)>=5
            and len(t.cameras)>=2)


def resume_distance(t,p,now,zone):
    """Gate a new measurement against motion before an extended obstruction."""
    path=list(t.trail)[-5:]
    first,start,_=path[0]
    if (t.seen-first<.3 or any(zone.side(*q)!=t.side.inside for _,q,_ in path)
            or sum(len(src)>=2 for _,_,src in path)<3):
        return None
    travel=dist(start,t.p)
    gap=dist(t.p,p)
    if gap<24 and zone.side(*p)==t.side.inside and travel<24:
        return gap
    if (travel<18 or gap>330 or zone.side(*p) is None
            or sum(dist(a[1],b[1]) for a,b in zip(path,path[1:]))>1.35*travel):
        return None
    # No shortcuts across a corner, a concavity or multiple edges.
    edges=sum(intersects(t.p,p,a,b) for a,b in zone.edges)
    if edges!=int(zone.side(*p)!=t.side.inside):
        return None
    projected=tuple(x+(x-y)*(now-t.seen)/(t.seen-first) for x,y in zip(t.p,start))
    error=dist(p,projected)
    return error if error<=max(RADIUS,gap*.18) else None


def reconnect(hidden,live,assigned,points,support,now,zone):
    """Dormant tracks may only claim otherwise unassigned, isolated returns."""
    choices=defaultdict(list)
    for t in hidden:
        for j,(p,marker) in enumerate(points):
            if (marker is not False or len(support[j] & t.cameras)<2
                    or resume_distance(t,p,now,zone) is None):
                continue
            choices[t.key].append(j)
    for t in hidden:
        if len(choices[t.key])!=1:
            continue
        j=choices[t.key][0]
        p=points[j][0]
        if (j in assigned or sum(j in options for options in choices.values())>1
                or any(k!=j and dist(p,q)<ISOLATED_RADIUS for k,(q,_) in enumerate(points))
                or any(q.weight(p,now)>0 for q in live)):
            continue
        yield j,t


def crosses_mid_edge(boundary,p,q):
    """Only distrust jumps across one edge, clear of its corners."""
    edges=[(a,b) for a,b in boundary.edges if intersects(a,b,p,q)]
    if len(edges)!=1:
        return False
    a,b=edges[0]
    length=dist(a,b)
    for point in (p,q):
        along=sum((x-r)*(s-r) for x,r,s in zip(point,a,b))/length
        if not RADIUS/2<along<length-RADIUS/2:
            return False
    return True


def corner_entry(t,old,now,boundary,points):
    """Check an entry across one edge while walking beside a second edge.

    Require two measured steps inside, clear of the crossed edge itself.
    Two samples near the same line are still treated as jitter.
    """
    if not t.approach or now-t.approach[0]>MAX_SKIP or t.recent<2 or len(points)<3:
        return False
    start=t.approach[1]
    travel=dist(start,t.p)
    if (travel<=RADIUS or travel-dist(start,old)<=6 or
            boundary.side(*old) is not None or
            boundary.side(*old,margin=2) is not True or boundary.side(*t.p,margin=2) is not True or
            sum(dist(t.p,p)<2*ISOLATED_RADIUS for p,_ in points)<3):
        return False
    for a,b in boundary.edges:
        if not intersects(start,old,a,b):
            continue
        clearance=dist(a,b)*boundary.margin
        u,v=cross(a,b,old),cross(a,b,t.p)
        if u*v>0 and min(abs(u),abs(v))>clearance:
            return True
    return False


def outside_group(t,boundary,points):
    """A short approach can start just inside the uncertainty band.

    Two outside observations from the same two cameras, or three outside
    observations from one camera with the middle point beyond the full
    margin. This initializes the approach only. Never create a crossing
    from group size or a prediction.
    """
    if t.samples>5 or t.recent<2 or len(t.trail)<2 or len(points)<3:
        return False
    recent=list(t.trail)
    _,old,previous=recent[-2]
    shared=previous & t.cameras
    if not shared or boundary.side(*old,margin=2) is not False or boundary.side(*t.p,margin=2) is not False:
        return False
    if len(shared)<2:
        if t.recent<3 or len(t.trail)<3 or boundary.side(*old) is not False:
            return False
        _,first,sources=recent[-3]
        if not shared & sources or boundary.side(*first,margin=2) is not False:
            return False
    return sum(dist(t.p,p)<2*ISOLATED_RADIUS for p,_ in points)>=3


def skims_edge(t,boundary,now):
    """A shallow, sideways entry needs one more sample beyond this edge."""
    if t.recent<4 or len(t.trail)<5:
        return False
    path=[p for stamp,p,_ in t.trail if now-stamp<=1.]
    if len(path)<5 or boundary.side(*path[-3],margin=0) is True:
        return False
    start=path[0]
    if not crosses_mid_edge(boundary,start,t.p):
        return False
    for a,b in boundary.edges:
        if intersects(a,b,start,t.p):
            length=dist(a,b)
            along=abs(sum((q-p)*(y-x) for p,q,x,y in zip(start,t.p,a,b)))
            normal=abs(cross(a,b,t.p)-cross(a,b,start))
            return (along>max(ISOLATED_RADIUS*length,2*normal)
                    and abs(cross(a,b,t.p))<3*boundary.margin*length)
    return False


def echo(t,others,now,direction,visible):
    """Only a close repeat from a different single view can be an echo.

    Keep simultaneous crossings, independent walkers seen beside each other
    by one camera, and tracks without a jointly sampled approach.
    """
    if len(t.cameras)!=1 or t.staff or t.excluded or t.override:
        return False
    candidate=False
    for q in others:
        if (q is t or q.last_cross is None or q.staff or q.excluded or q.override
                or len(q.cameras)!=1 or not t.cameras.isdisjoint(q.cameras)):
            continue
        stamp,d,p,source=q.last_cross
        if (d!=direction or not 0<now-stamp<=.4 or dist(t.p,p)>RADIUS or source!=q.cameras
                or not all(visible(i,p) and visible(i,t.p) for i in source|t.cameras)):
            continue
        # Moving in opposite directions, or comparing a stationary foot with
        # a moving one, is not good evidence of a delayed duplicate.
        if sum(a*b for a,b in zip(q.velocity,t.velocity))<=0:
            continue
        observed={n:(pos,ids) for n,pos,ids in q.trail if n>=stamp-.8}
        joint=[(dist(pos,observed[n][0]),ids.isdisjoint(observed[n][1]))
               for n,pos,ids in t.trail if n in observed]
        if any(gap<ISOLATED_RADIUS for gap,_ in joint) and all(apart for _,apart in joint):
            if candidate:  # More than one explanation. Keep the walker.
                return False
            candidate=True
    return candidate


def crossing_sample(t,boundary,direction,prior):
    """Locate a slow crossing after confirmation, without predicting a walker.

    Two views must support the last two samples. Look back two observations
    only when the walker was already across but still in the margin. Keep the
    confirmation time when a nearby group makes the ordering ambiguous.
    """
    if t.recent<4 or len(t.trail)<4 or len(t.trail[-2][2] & t.cameras)<2:
        return None
    if any(d==direction and 0<t.seen-at<=OverlapRecovery.WAIT
           and dist(p,t.p)<OverlapRecovery.NEAR for at,d,p in prior):
        return None
    band=False
    for index,(stamp,p,src) in enumerate(reversed(t.trail)):
        if index>=t.recent or t.seen-stamp>MAX_SKIP or boundary.side(*p,margin=0)!=direction:
            break
        if boundary.side(*p) is None:
            band=True
        if index>=2 and band:
            return t.trail[-3][0]
    return None


class Visits(Totals):
    def __init__(self,size,boundary,areas,minimum=5,engaged=30,visible=None,*,refine=True,guard=True,crowd=True,timed=True,spatial=True,linger=True):
        self.crowd=crowd and guard and refine
        self.timed=timed and self.crowd
        self.spatial=spatial and self.timed
        # Earlier trackers stay reproducible for comparisons.
        self.linger=linger and self.spatial
        self.offsets=FloorOffsets()
        self.rejoined=0
        self.crossing_history=deque(maxlen=160)
        self.clock_minutes=deque(maxlen=16)
        self.guard=guard
        self.refine=refine
        self.visible=visible
        self.size=size
        self.boundary=boundary
        self.areas=areas
        self.minimum=minimum
        self.engaged=engaged
        self.items=[]
        self.serial=0
        self.last=None
        self.paired_updates=deque(maxlen=4)
        self.clear_delta()

    def clear_delta(self,minute=0):
        super().__init__()
        self.minute=minute
        self.deferred={}

    def flush(self,key=None):
        self.clear_delta()
        for t in self.items:
            if key is None or key==t.key:
                self.drain(t)

    def drain(self,t,before=float('inf')):
        while t.pending and t.pending[0].now<=before:
            step=t.pending.popleft()
            if step.minute==self.minute:
                totals=self
            else:
                if step.minute not in self.deferred:
                    self.deferred[step.minute]=Totals()
                totals=self.deferred[step.minute]
            self.account(t,step,totals)

    def mark_staff(self,key):
        for t in self.items:
            if t.key==key and self.last-t.seen<.6:
                t.staff=not (t.staff or t.excluded)
                t.override=True
                t.forget_face()
                t.arrived=None
                t.hints=0
                t.hint_at=None
                return
        raise ValueError('That dot is no longer active.')

    def passing(self,now,i,p,j,q):
        # Do not pull an established moving track into a stationary one
        # just because the feet briefly fall within the wider merge radius.
        speeds=[]
        for camera,point in ((i,p),(j,q)):
            likely=[]
            for t in self.items:
                dt=now-t.seen
                if not (0<dt<=.22 and t.recent>=4 and t.cameras=={camera}):
                    continue
                predicted=tuple(x+v*dt for x,v in zip(t.p,t.velocity))
                if dist(point,predicted)<12:
                    likely.append(dist(t.velocity,(0,0)))
            if len(likely)!=1:
                return False
            speeds.append(likely[0])
        return min(speeds)<20 and max(speeds)>80

    def suspect_switch(self,t,p,sources,now,views):
        # A position from a different camera after a short gap could be
        # a different walker. Only split a large, fast and poorly predicted
        # jump in shared space, well away from the corners.
        dt=now-t.seen
        if not (.22<dt<=MAX_SKIP and t.side.inside is not None and not t.side.streak
                and sources.isdisjoint(t.cameras) and dist(t.p,p)>max(ISOLATED_RADIUS,225*dt)):
            return False
        side=self.boundary.side(*p)
        return (side is not None and side!=t.side.inside
                and dist(p,tuple(x+v*dt for x,v in zip(t.p,t.velocity)))>ISOLATED_RADIUS
                and all(self.visible(i,t.p) and self.visible(i,p) for i in views)
                and crosses_mid_edge(self.boundary,t.p,p))

    def settled(self,t,side):
        """Two clear samples on the other side are not enough on the line.

        A walker's recent feet go from one side to the other once, or start
        clearly on the earlier side. Feet that only flicker between the sides
        must have an average depth beyond the margin. This can delay or
        withhold a crossing. It can never create one.
        """
        depths=[d if side else -d for _,d in t.steps]
        margin=self.boundary.margin
        k=(len(depths)+2)//3
        if sum(depths)/len(depths)>margin or sum(depths[:k])/k<-margin:
            return True
        return sum((a>0)!=(b>0) for a,b in zip(depths,depths[1:]))<=1

    def paired_rate_ok(self,now):
        return len(self.paired_updates)==4 and now-self.paired_updates[0]<=3/7

    def update(self,now,views,automatic=False,minute=0,*,aligned=True):
        self.clear_delta(minute)
        if self.last is not None and now<=self.last:
            return
        self.last=now
        self.clock_minutes.append((now,minute))
        while self.crossing_history and now-self.crossing_history[0][0]>OverlapRecovery.WAIT:
            self.crossing_history.popleft()
        # The overlap refinements assume several opportunities to
        # see each walker. At low rates keep the original association rules.
        if len(views)>1:
            self.paired_updates.append(now)
        dense=self.paired_rate_ok(now)
        support=[]
        # A repeated copy of a view is not independent evidence. Ignore marker
        # differences and detection order when checking the camera samples.
        multi=bool(dense and self.refine and self.visible and len(views)>1 and len({
            tuple(sorted(tuple(p) for p,_ in rows)) for rows in views.values()})>1)
        if self.spatial and self.visible:
            views=self.offsets.correct(now,views,self.visible,train=multi and aligned)
        separate=(lambda *args:self.passing(now,*args)) if self.guard and multi else None
        points,uncertain=fuse(views,self.visible,support,separate)
        self.delta['uncertain']+=uncertain
        self.delta['merged']+=sum(map(len,views.values()))-len(points)
        live=[]
        hidden=[]
        for t in self.items:
            age=now-t.seen
            if t.last_cross and now-t.last_cross[0]>.4:
                t.last_cross=None
            self.drain(t,now-SETTLE if age<=GAP+1e-9 else float('inf'))
            if age<=GAP+1e-9:
                live.append(t)
            elif (self.spatial and dense and self.visible and len(views)>=2 and age<=OCCLUSION
                  and can_wait(t)):
                t.hidden=True
                hidden.append(t)
            elif not (t.staff or t.excluded) and not t.visited and t.outside>=1.0:
                self.delta['passers']+=1
            elif t.arrived is not None:
                self.delta['incomplete']+=1
        self.items=live+hidden
        # A one-frame track has no velocity or established side. Give it a
        # shorter claim on a new observation, especially a multi-view one.
        weights=[[t.weight(p,now) for p,_ in points] for t in live]
        # Prefer one strong correspondence over two weak ones. Decay
        # stale claims, so a lost track cannot easily take a live neighbour.
        # Use the original geometric scores for all ambiguity and staff checks.
        ranked=[[w*w*min(1,.22/(now-t.seen)) for w in row] for t,row in zip(live,weights)]
        if multi:
            for t,row in zip(live,ranked):
                if t.samples==1:
                    for j,src in enumerate(support):
                        if now-t.seen>(.3 if len(src)>1 else .5):
                            row[j]=0
        assigned={}
        for i,j in assignment(ranked):
            assigned[j]=live[i]
            if sum(v>.5 for v in weights[i])>1 or sum(w[j]>.5 for w in weights)>1:
                self.delta['uncertain']+=1
                points[j]=(points[j][0],'uncertain')
        returned=set()
        if hidden and multi and aligned:
            for j,t in reconnect(hidden,live,assigned,points,support,now,self.boundary):
                assigned[j]=t
                # The gap adds no path, heat, staff evidence or dwell samples.
                t.last_cell=None
                t.trail.clear()
                t.approach=None
                t.hidden=False
                returned.add(t.key)
                self.rejoined+=1
                self.delta['uncertain']+=1
        updates=[]
        for j,(p,marker) in enumerate(points):
            t=assigned.get(j)
            if t and multi and self.guard and len(points)>1 and self.suspect_switch(t,p,support[j],now,views):
                # Finalize the old track before the next observation can
                # influence its history. Never transfer staff marks or votes.
                self.drain(t)
                if t.arrived is not None:
                    self.delta['incomplete']+=1
                self.items.remove(t)
                self.delta['uncertain']+=1
                t=None
            if t is None:
                if len(self.items)>=160:
                    waiting=next((q for q in self.items if q.hidden),None)
                    if waiting is not None:
                        self.items.remove(waiting)
                        if waiting.arrived is not None:
                            self.delta['incomplete']+=1
                if len(self.items)>=160:
                    self.delta['dropped']+=1
                    continue
                self.serial+=1
                t=Visit(self.serial,p,now,now)
                self.items.append(t)
            dt=now-t.seen
            previous=t.cameras
            before=t.velocity
            recent=t.recent
            t.recent=recent+1 if 0<dt<=.22 else 1
            t.cameras=support[j]
            if dt>0:
                t.velocity=tuple(.7*v+.3*(x-y)/dt for x,y,v in zip(p,t.p,t.velocity))
            old=t.p
            t.p,t.seen=p,now
            t.samples+=1
            if self.linger:
                while t.steps and now-t.steps[0][0]>LINGER:
                    t.steps.popleft()
                t.steps.append((now,self.boundary.depth(*p)))
            if self.crowd and self.visible:
                while t.trail and now-t.trail[0][0]>1.2:
                    t.trail.popleft()
                t.trail.append((now,p,t.cameras))
            if marker=='uncertain' or (t.hint_at is not None and now-t.hint_at>1.5):
                t.hints=0
                t.hint_at=None
            if marker=='review' and not t.staff and (t.hint_at is None or now-t.hint_at>=.2):
                t.hints+=1
                t.hint_at=now
            t.marker=t.marker+1 if marker is True else 0
            if t.marker>=2 or any(kind=='staff' and area.side(*p) is True
                                 for kind,_,area in self.areas):
                if not t.staff and t.arrived is not None:
                    self.delta['incomplete']+=1
                t.staff=True
                t.arrived=None
            if automatic:
                if marker=='uncertain' or dt>MAX_SKIP or (isinstance(marker,Vote)
                        and (marker.slot is None or t.face_slot not in (None,marker.slot))):
                    # A failed comparison or a track switch breaks continuity.
                    self.drain(t)
                t.vote(marker,dt)
            updates.append((t,old,dt,previous,before,recent))
        if automatic:
            # Never let one template exclude two nearby people at once.
            owners=defaultdict(list)
            for t in self.items:
                if t.face_slot is not None and now-t.seen<=MAX_SKIP:
                    owners[t.face_slot].append(t)
            for group in owners.values():
                if len(group)>1:
                    self.delta['uncertain']+=1
                    for t in group:
                        t.forget_face()
                        self.drain(t)
        for t,old,dt,previous,before,recent in updates:
            side=self.boundary.side(*t.p)
            interrupted=False
            cornered=False
            if t.confirming:
                t.confirming=False
                if (dt>.22 or not previous & t.cameras or side!=t.side.candidate
                        or dist(old,t.p)>32+dt*225):
                    # A lone flash after a long gap is insufficient.
                    interrupted=True
                    t.side=Track(0,0)
            if t.key in returned and side!=t.side.inside:
                t.confirming=True
            if multi and dt<=GAP+1e-9 and side is not None and t.side.inside is not None and side!=t.side.inside:
                # A lone return after an obstruction may be a different
                # person already inside. Require a plausible approach or
                # corroboration before carrying an outside state across it.
                lost_approach=(self.spatial and dt>.35 and side and len(t.cameras)==1
                               and (not t.side.streak or recent<3)
                               and (previous.isdisjoint(t.cameras) or (dt<=.5 and dist(old,t.p)>225*dt))
                               and dist(t.p,tuple(x+v*dt for x,v in zip(old,before)))>ISOLATED_RADIUS)
                # One isolated foot in the dead band between two gaps
                # cannot carry a side across a crowd.
                broken_edge=(self.spatial and dt>.35 and recent==1 and len(t.cameras)==1
                             and self.boundary.side(*old) is None and len(t.trail)>=3
                             and self.boundary.side(*t.trail[-3][1])!=side)
                if ((lost_approach or broken_edge) and len(points)>1 and aligned
                        and sum(self.visible(i,old) and self.visible(i,t.p) for i in views)>=2):
                    interrupted=True
                    t.side=Track(0,0)
                    self.delta['uncertain']+=1
                elif (dt>MAX_SKIP and not t.side.streak and len(points)>1
                        and ((self.timed and previous==t.cameras and
                              (recent<3 or self.boundary.side(*old,margin=0)!=t.side.inside)) or
                             (len(previous)==len(t.cameras)==1 and dist(old,t.p)>RADIUS
                              and (recent<3 or dist(t.p,tuple(x+v*dt for x,v in zip(old,before)))>RADIUS)))
                        and all(self.visible(i,old) and self.visible(i,t.p) for i in views)):
                    # Re-establish a side after a disputed long gap.
                    interrupted=True
                    t.side=Track(0,0)
                    self.delta['uncertain']+=1
                elif (t.recent>=3 and t.samples>=5 and not previous.isdisjoint(t.cameras)
                      and self.boundary.side(*old) is None and self.boundary.side(*old,margin=2)==side
                      and (dist(t.p,old)<=dt*80 or
                           (self.timed and len(previous & t.cameras)>=2 and len(t.trail)>=3
                            and self.boundary.side(*t.trail[-3][1],margin=0)==side))):
                    # A slow step or a third consecutive sample across the
                    # line with two corroborating cameras. Require the latest
                    # point to clear the full margin before reporting.
                    t.side.streak=1
            if side is not None:
                t.approach=(now,t.p) if not side else None
            elif (multi and self.guard and t.side.inside is False and not previous.isdisjoint(t.cameras)
                    and corner_entry(t,old,now,self.boundary,points)):
                side=True
                t.side.streak=1
                t.approach=None
                cornered=True
            if self.crowd and multi:
                if t.side.inside is None and side is None and outside_group(t,self.boundary,points):
                    t.side=Track(0,0,inside=False)
                elif (side is not None and t.side.inside is not None and side!=t.side.inside
                      and t.side.streak):
                    if dt>MAX_SKIP and len(points)>1:
                        # A single sample before a long occlusion cannot confirm
                        # a disputed crossing after it. Start a new side estimate.
                        interrupted=True
                        t.side=Track(0,0)
                        self.delta['uncertain']+=1
                    elif side and skims_edge(t,self.boundary,now):
                        t.side.streak=0
            known=t.side.inside
            change=t.side.observe(side)
            # A corner entry beside a second edge has its own clearance check.
            if change is not None and self.linger and not cornered and not self.settled(t,change):
                # Keep the earlier side. The next clear sample can confirm.
                t.side.inside,t.side.candidate,t.side.streak=known,change,1
                change=None
            elif change is not None and self.linger:
                # A quick walk through is not flicker. Start again from here.
                latest=t.steps[-1]
                t.steps.clear()
                t.steps.append(latest)
            if interrupted:
                t.last_cross=None
            if change is not None and self.crowd and multi and not automatic:
                if echo(t,self.items,now,change,self.visible):
                    # Keep the measured new side but never transfer a staff
                    # decision or complete a visit from a disputed crossing.
                    change=None
                    interrupted=True
                    t.last_cross=None
                    self.delta['uncertain']+=1
                else:
                    t.last_cross=(now,change,t.p,t.cameras)
            inside=t.side.inside is True
            if inside:
                t.visited=True
            if side is False and dt<=GAP+1e-9:
                t.outside+=min(dt,.4)
            event=None
            if self.timed and change is not None:
                if multi:
                    at=crossing_sample(t,self.boundary,change,self.crossing_history)
                    if at is not None:
                        event=(at,dict(self.clock_minutes).get(at,minute))
                self.crossing_history.append((now,change,t.p))
            observed_inside=inside and not t.confirming
            step=Step(now,minute,t.p,old,dt if dt<=GAP+1e-9 else 0,observed_inside,change,interrupted,event)
            if automatic and not t.override:
                t.pending.append(step)
                if t.excluded:
                    self.drain(t)
            else:
                self.account(t,step,self)

    def account(self,t,row,out):
        now,p,dt,change=row.now,row.p,row.dt,row.change
        at,minute=row.event or (now,row.minute)
        counts=out if minute==row.minute else self if minute==self.minute else self.deferred.setdefault(minute,Totals())
        if row.interrupted:
            if t.arrived is not None:
                out.delta['incomplete']+=1
                t.arrived=None
            t.last_cell=None
        if t.staff or t.excluded:
            if t.arrived is not None:
                out.delta['incomplete']+=1
                t.arrived=None
            t.last_cell=None
            if change is not None:
                counts.staff_crossings.append((at,change))
                counts.delta['staff_in' if change else 'staff_out']+=1
                if t.excluded:
                    counts.delta['auto_in' if change else 'auto_out']+=1
            return
        if change is not None:
            counts.delta['entered' if change else 'departed']+=1
            counts.crossings.append((at,change))
            # Duplicate vetoes still use confirmation order.
            out.evidence.append((now,change,p))
            if change:
                t.arrived=at
                t.zones.clear()
            elif t.arrived is not None:
                duration=at-t.arrived
                counts.delta['complete']+=1
                counts.delta['seconds']+=duration
                counts.delta['bounce' if duration<self.minimum else 'qualified']+=1
                if duration>=self.engaged:
                    counts.delta['engaged']+=1
                t.arrived=None
        if not row.inside:
            t.last_cell=None
            return
        cell=tuple(max(0,min(n-1,int(x*n/length))) for x,n,length in zip(p,GRID,self.size))
        values=out.heat[cell]
        values[0]+=int(t.last_cell!=cell)
        values[1]+=min(dt,.4)
        if t.last_cell is not None:
            for k in (0,1):
                values[2+k]+=p[k]-row.old[k]
        t.last_cell=cell
        for kind,name,area in self.areas:
            if kind=='product' and area.side(*p) is True:
                out.products[name][0]+=int(name not in t.zones)
                out.products[name][1]+=min(dt,.4)
                t.zones.add(name)

    def live(self,now):
        return [dict(key=t.key,x=round(t.p[0],1),y=round(t.p[1],1),staff=t.staff or t.excluded,automatic=t.excluded,
                     review=bool(not t.staff and t.hints>=2 and now-t.hint_at<=1.5),
                     inside=t.side.inside is True) for t in self.items if now-t.seen<.6 and t.samples>=2]


class OverlapRecovery:
    """Visitor-only second pass over the same points, never over the images.

    Suppress a suggestion if the normal map has already counted a nearby
    crossing or counts one during the wait. Do not extrapolate visit lengths.
    """
    SYNC=.5
    WAIT=.8
    NEAR=170

    def __init__(self,tracker,cameras):
        self.visible=tracker.visible
        self.cameras=tuple(sorted(cameras))
        self.full=deque(maxlen=4)
        self.solo={i:Visits(tracker.size,tracker.boundary,[]) for i in self.cameras}
        self.events=deque()
        self.block=deque()
        self.ready=False
        self.last=None

    def clear(self):
        self.full.clear()
        self.events.clear()
        self.block.clear()
        self.ready=False
        self.last=None
        for tracker in self.solo.values():
            tracker.items.clear()
            tracker.clear_delta()
            tracker.last=None

    def observe(self,now,views,combined,*,aligned=True):
        if self.last is not None and now-self.last>.45:
            self.clear()
        self.last=now
        for i,tracker in self.solo.items():
            tracker.update(now,{i:[(p,False) for p,_ in views.get(i,())]})
        if (aligned and len(self.cameras)>=2 and set(views)==set(self.cameras)
                and not combined.delta.get('dropped') and not any(t.delta.get('dropped') for t in self.solo.values())):
            self.full.append(now)
        else:
            self.full.clear()
        self.ready=len(self.full)==4 and now-self.full[0]<=3/7
        if not self.ready:
            self.events.clear()
            self.block.extend(combined.evidence)
            self.trim(now)
            return []
        for i,tracker in self.solo.items():
            for stamp,direction,p in tracker.evidence:
                self.events.append((stamp,direction,p,i,combined.minute))
        return self.confirm(now,combined.evidence)

    @staticmethod
    def apply(combined,added):
        for stamp,direction,minute in added:
            target=combined if minute==combined.minute else combined.deferred.setdefault(minute,Totals())
            target.crossings.append((stamp,direction))
            target.delta['entered' if direction else 'departed']+=1
            target.delta['recovered_in' if direction else 'recovered_out']+=1

    def trim(self,now):
        # Keep the full veto window for the oldest unresolved event.
        cutoff=now-2*self.WAIT-self.SYNC-.5
        while self.block and self.block[0][0]<cutoff:
            self.block.popleft()

    def confirm(self,now,ordinary):
        self.block.extend(ordinary)
        self.trim(now)
        added=[]
        while self.events and now-self.events[0][0]>=self.SYNC+self.WAIT:
            stamp,direction,p,camera,minute=self.events.popleft()
            cluster=[(stamp,p,camera)]
            for time,d,q,i,_ in self.events:
                if time-stamp>self.SYNC:
                    break
                if d==direction and dist(p,q)<RADIUS:
                    cluster.append((time,q,i))
            seen={i for _,_,i in cluster}
            if len(seen)<2:
                continue
            if len(seen)!=len(cluster):
                # Multiple nearby crossings in one camera are ambiguous.
                # Veto the whole group, including later subsets.
                self.events=deque(row for row in self.events if not (
                    row[0]-stamp<=self.SYNC and row[1]==direction and dist(p,row[2])<RADIUS))
                continue
            # A repeated copy of the same measurement adds no support.
            if len({(t,tuple(q)) for t,q,_ in cluster})<2:
                continue
            if any(dist(a,b)>=RADIUS for _,a,_ in cluster for _,b,_ in cluster):
                continue
            center=tuple(sum(q[k] for _,q,_ in cluster)/len(cluster) for k in (0,1))
            if {i for i in self.cameras if self.visible(i,center)}!=seen:
                continue
            if not all(self.visible(i,q) for i in seen for _,q,_ in cluster):
                continue
            latest=cluster[-1][0]
            if any(d==direction and stamp-self.WAIT<=t<=latest+self.WAIT and
                   dist(center,q)<self.NEAR for t,d,q in self.block):
                continue
            # Use the first observed crossing and its original minute. The
            # confirmation time can be in the next reporting interval.
            added.append((stamp,direction,minute))
            self.block.append((now,direction,center))
            self.events=deque(row for row in self.events if not (
                row[0]<=latest+self.WAIT and row[1]==direction and dist(center,row[2])<self.NEAR))
        return added
