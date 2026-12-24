"""Two simultaneous views of a shared booth, without identities or saved positions."""
from dataclasses import dataclass
from math import hypot

from floor import number
from tracking import assignment


@dataclass
class Crossing:
    camera: int
    stamp: float
    inside: bool
    x: float
    y: float
    index: int = 0
    sustained: bool = False
    reversal: bool = False


def distance(a,b):
    return hypot(a.x-b.x,a.y-b.y)


def blank():
    return dict(estimate=0,upper=0,paired=0,single=0,ambiguous=0)


class Agreement:
    """Resolve time/position components only after both cameras have advanced."""
    def __init__(self,spec,floors):
        self.name=spec['name']
        ids=spec['cameras']
        if not isinstance(self.name,str) or not self.name.strip() or len(self.name)>50:
            raise ValueError('Choose a shared booth name')
        if not isinstance(ids,list) or len(ids)!=2 or not all(type(i)==int and i in floors for i in ids) or ids[0]==ids[1]:
            raise ValueError('Choose two distinct calibrated cameras')
        self.ids=tuple(ids)
        if floors[ids[0]].boundary!=floors[ids[1]].boundary:
            raise ValueError('Both cameras need the same ordered booth boundary and margin')
        self.floors=floors
        self.policy=spec.get('policy','union')
        if self.policy not in ('union','assist','guarded'):
            raise ValueError('Expected union, assist or guarded')
        self.snap=spec.get('boundary_match',False)
        if type(self.snap)!=bool:
            raise ValueError('boundary_match must be boolean')
        self.window=spec.get('seconds',.45)
        self.radius=spec.get('radius_cm',50)
        if not number(self.window) or not .05<=self.window<=2 or not number(self.radius) or not 1<=self.radius<=300:
            raise ValueError('Check agreement time and distance')
        # Wait a little longer to veto isolated, late copies. This never
        # increases the matching or scoring tolerance.
        self.settle=self.window*1.5 if self.policy=='guarded' else self.window
        self.key=None
        self.reset()

    def reset(self):
        self.until=-1
        self.last={}
        self.recent_primary={}
        self.pending=[]
        self.skipped=0
        self.held=0
        self.added=0
        self.recovered=0
        self.counts={'enter':blank(),'leave':blank()}

    def begin(self,key,now):
        self.reset()
        self.key=key
        self.until=now

    def drop(self,now,n=0):
        self.skipped+=len(self.pending)+n
        self.pending.clear()
        self.recent_primary.clear()
        self.until=now+self.settle

    def add(self,i,stamp,events,now,confirmed=()):
        if self.key is None or i not in self.ids:
            return
        if stamp<self.until:
            self.skipped+=len(events)
            return
        if stamp<=self.last.get(i,-1) or now-stamp>2 or stamp>now+.1 or len(self.pending)+len(events)>128:
            self.drop(now,len(events))
            return
        self.last[i]=stamp
        floor=self.floors[i]
        w,h=floor.size
        secondary=self.policy=='guarded' and i==self.ids[1]
        if secondary and confirmed:
            for e in self.pending:
                if e.camera==i and (e.stamp,e.index) in confirmed and stamp-e.stamp<=self.window:
                    e.sustained=True
        for index,(inside,u,v) in enumerate(events):
            xy=floor.project(w*u,h*v)
            if xy is None:
                self.skipped+=1
            else:
                if self.snap:
                    xy=floor.nearest(xy)
                e=Crossing(i,stamp,inside,*xy,index)
                if secondary:
                    # Reject repeats before they can link unrelated bursts,
                    # consume a primary match or mark an opposite reversal.
                    if any(other.camera==i and other.inside==inside and
                           stamp-other.stamp<=min(.2,self.window) and distance(other,e)<15
                           for other in self.pending):
                        self.held+=1
                        continue
                    for other in self.pending:
                        if (other.camera==i and other.inside!=inside
                            and 0<stamp-other.stamp<=min(.32,self.window) and distance(other,e)<=50):
                            other.reversal=e.reversal=True
                self.pending.append(e)

    def matches(self,a,b):
        return (a.camera!=b.camera and a.inside==b.inside and abs(a.stamp-b.stamp)<=self.window
                and (self.policy!='union' or distance(a,b)<=self.radius))

    def connected(self,a,b):
        # Include both cameras' same-direction neighbours. A lagging
        # primary walker must also consume a place in the group budget.
        if self.policy=='guarded':
            return a.inside==b.inside and abs(a.stamp-b.stamp)<=self.window
        return self.matches(a,b)

    def isolated(self,y,component):
        return not any(z is not y and abs(y.stamp-z.stamp)<=self.window and
                       (z.camera==self.ids[0] or (distance(y,z)>=25 and not z.reversal))
                       for z in component)

    def late_copy(self,y):
        recent=self.recent_primary.get(y.inside)
        return ((recent is not None and abs(recent-y.stamp)<=self.settle) or
                any(x.camera==self.ids[0] and x.inside==y.inside and
                    abs(x.stamp-y.stamp)<=self.settle for x in self.pending))

    def guarded(self,a,b,d):
        """Retain primary counts. Look for independent evidence of extra walkers."""
        def order(e):
            return e.stamp,e.x,e.y,e.index
        a.sort(key=order)
        n=len(a)+len(b)
        b.sort(key=order)

        def reward(x,y):
            if not self.matches(x,y):
                return 0
            gap=distance(x,y)/self.radius
            delay=abs(x.stamp-y.stamp)/self.window
            # Maximize one-to-one matches, then matches within the radius.
            # Among equivalent choices prefer spatial agreement to timing.
            return n+1+int(gap<=1)-(.75*min(1,gap)+.25*delay)/n

        pairs=assignment([[reward(x,y) for y in b] for x in a])
        aligned=[b[j] for i,j in pairs if distance(a[i],b[j])<=self.radius and not b[j].reversal]
        used={j for i,j in pairs}
        occupied=[b[j] for j in used]
        extra=[]
        for j in sorted(range(len(b)),key=lambda k:not b[k].sustained):
            y=b[j]
            if j in used or (y.reversal and not y.sustained):
                continue
            if any(abs(y.stamp-z.stamp)<=self.window and distance(y,z)<25 for z in occupied):
                continue
            nearby=any(self.matches(x,y) for x in a)
            if not nearby and self.isolated(y,b) and self.late_copy(y):
                continue
            group=nearby and any(abs(y.stamp-z.stamp)<=self.window and
                                 distance(y,z)<=2*self.radius for z in aligned)
            if not group and not y.sustained:
                continue
            # A chain of bursts must not count more than the larger view
            # where a primary could still account for this observation.
            if nearby and len(a)+len(extra)>=len(b):
                continue
            tag='supplement' if group else 'sustained'
            self.recovered+=int(not group)
            occupied.append(y)
            extra.append((y,tag))
        self.held+=len(b)-len(aligned)-len(extra)
        self.added+=len(extra)
        d['paired']+=len(aligned)
        d['single']+=len(a)-len(aligned)
        d['ambiguous']+=int(bool(b) and (n>2 or not aligned))
        d['estimate']+=len(a)+len(extra)
        d['upper']+=n-int(n==2 and len(aligned)==1)
        return [(x,'primary') for x in a]+extra

    def assist(self,a,b,d):
        # Link contemporaneous bursts. Only accept new secondary evidence when
        # a close pair anchors a second, spatially distinct walker in that view.
        def reward(x,y):
            if not self.matches(x,y):
                return 0
            return 1-(abs(x.stamp-y.stamp)/self.window+min(1,distance(x,y)/self.radius))/(2*(len(a)+len(b)))

        pairs=assignment([[reward(x,y) for y in b] for x in a])
        aligned=[j for i,j in pairs if distance(a[i],b[j])<=self.radius]
        matched={j for i,j in pairs}
        extra=[y for j,y in enumerate(b) if j not in matched and
               any(abs(y.stamp-b[k].stamp)<=self.window and distance(y,b[k])>=25 and
                   any(self.matches(x,y) for x in a) for k in aligned)]
        self.held+=len(b)-len(aligned)-len(extra)
        self.added+=len(extra)
        d['paired']+=len(aligned)
        d['single']+=len(a)-len(aligned)
        if a and b and (len(a)+len(b)>2 or not aligned):
            d['ambiguous']+=1
        d['estimate']+=len(a)+len(extra)
        d['upper']+=len(a)+len(b)-(1 if len(a)==len(b)==len(aligned)==1 else 0)
        return [(x,'primary') for x in a]+[(y,'supplement') for y in extra]

    def advance(self,now,closing=False):
        resolved=[]
        if not self.pending:
            return resolved
        if now-min(e.stamp for e in self.pending)>6:
            self.drop(now)
            return resolved
        watermark=min(self.last.get(i,-1) for i in self.ids)
        unseen=set(range(len(self.pending)))
        keep=[]
        while unseen:
            component=[self.pending[unseen.pop()]]
            for e in component:
                adjacent=[j for j in unseen if self.connected(e,self.pending[j])]
                for j in adjacent:
                    component.append(self.pending[j])
                    unseen.remove(j)
            # Only an uncorroborated, sustained secondary track needs the
            # additional veto interval. Never extend normal matching.
            deadline=max(e.stamp+self.window for e in component)
            if self.policy=='guarded':
                for e in component:
                    if e.sustained and self.isolated(e,component):
                        deadline=max(deadline,e.stamp+self.settle)
            if deadline>watermark:
                if closing:
                    self.skipped+=len(component)
                else:
                    keep.extend(component)
                continue
            d=self.counts['enter' if component[0].inside else 'leave']
            n=len(component)
            a,b=([e for e in component if e.camera==cam] for cam in self.ids)
            if self.policy=='guarded':
                resolved.extend(self.guarded(a,b,d))
                for x in a:
                    self.recent_primary[x.inside]=max(x.stamp,self.recent_primary.get(x.inside,-1))
            elif self.policy=='assist':
                resolved.extend(self.assist(a,b,d))
            elif n<=2:
                resolved.append(((a or b)[0],'paired' if n==2 else 'single'))
                d['paired' if n==2 else 'single']+=1
                d['estimate']+=1
                d['upper']+=1
            else:
                # A competing observation may be a duplicate or a separate crossing.
                # Maximize cardinality before minimizing timing and ground separation.
                def reward(x,y):
                    if not self.matches(x,y):
                        return 0
                    return 1-(abs(x.stamp-y.stamp)/self.window+hypot(x.x-y.x,x.y-y.y)/self.radius)/(2*n)
                pairs=assignment([[reward(x,y) for y in b] for x in a])
                matched={j for i,j in pairs}
                resolved.extend((e,'ambiguous') for e in a)
                resolved.extend((e,'ambiguous') for j,e in enumerate(b) if j not in matched)
                d['ambiguous']+=1
                d['estimate']+=n-len(pairs)
                d['upper']+=n
        self.pending=keep
        oldest=min((e.stamp for e in keep),default=watermark)
        self.recent_primary={k:v for k,v in self.recent_primary.items() if v+self.settle>=oldest}
        return resolved

    def summary(self):
        return dict(name=self.name,cameras=self.ids,active=self.key is not None,
                    policy=self.policy,held=self.held,added=self.added,recovered=self.recovered,
                    pending=len(self.pending),skipped=self.skipped,
                    enter=self.counts['enter'].copy(),leave=self.counts['leave'].copy())
