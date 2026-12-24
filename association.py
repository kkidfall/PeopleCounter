"""Short-lived crossing candidates only. No appearance descriptors or global identities."""
from dataclasses import dataclass
from math import hypot, isfinite


@dataclass(frozen=True)
class Route:
    source: int
    target: int
    minimum: float
    maximum: float
    # For overlapping fields, map normalized source feet into the target view.
    affine: tuple | None = None
    radius: float = .08
    source_entering: bool = False
    target_entering: bool = True

    def __post_init__(self):
        if self.source==self.target or not 0<=self.minimum<=self.maximum<=20:
            raise ValueError('Choose different feeds and a time window within 0–20 seconds')
        if type(self.source_entering)!=bool or type(self.target_entering)!=bool:
            raise ValueError('Direction flags must be boolean')
        if self.affine is not None:
            if len(self.affine)!=6 or not all(isfinite(v) for v in self.affine) or not 0<self.radius<=1:
                raise ValueError('Invalid overlap calibration')

    def matches(self,a,b):
        if not self.minimum<=b.time-a.time<=self.maximum:
            return False
        if self.affine is None:
            return True
        u,v,w,x,y,z=self.affine
        return hypot(u*a.x+v*a.y+w-b.x,x*a.x+y*a.y+z-b.y)<=self.radius


@dataclass(eq=False)
class Observation:
    feed: int
    time: float
    entering: bool
    x: float
    y: float


class Associations:
    """Finalize after the window for competing arrivals has closed."""
    def __init__(self,routes):
        self.routes=routes
        self.window=max((r.maximum for r in routes),default=0)
        self.events=[]
        self.stats=[dict(source=r.source,target=r.target,possible=0,ambiguous=0,
                         unmatched=0,geometry=r.affine is not None) for r in routes]
        self.dropped=0

    def clear(self):
        self.events.clear()

    def add(self,feed,stamp,events,now):
        if not self.routes:
            return
        for entering,x,y in events:
            if now-stamp>2 or stamp>now+.1 or len(self.events)>=1024:
                self.dropped+=1
                # Never infer a unique handoff by silently dropping competitors.
                self.clear()
                self.block_until=now+2*self.window+2
                continue
            if now>=getattr(self,'block_until',-1):
                self.events.append(Observation(feed,stamp,entering,x,y))

    def advance(self,now):
        # Keep history for twice the window so both sides can see competing events.
        due=[b for b in self.events if not getattr(b,'done',False) and now-b.time>=self.window+2]
        for b in due:
            b.done=True
            candidates=[]
            relevant=[]
            for i,r in enumerate(self.routes):
                if (b.feed,b.entering)!=(r.target,r.target_entering):
                    continue
                relevant.append(i)
                for a in self.events:
                    if (a.feed,a.entering)==(r.source,r.source_entering) and r.matches(a,b):
                        candidates.append((i,a))
            for i in relevant:
                matches=[a for j,a in candidates if i==j]
                if not matches:
                    self.stats[i]['unmatched']+=1
                    continue
                a=matches[0]
                rivals=any(other is not b and (a.feed,a.entering)==(r.source,r.source_entering)
                           and (other.feed,other.entering)==(r.target,r.target_entering) and r.matches(a,other)
                           for r in self.routes for other in self.events)
                label='possible' if len(candidates)==1 and not rivals else 'ambiguous'
                self.stats[i][label]+=1
        self.events=[e for e in self.events if now-e.time<=2*self.window+2]
