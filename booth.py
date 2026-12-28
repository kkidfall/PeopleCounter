"""Temporary crossing positions, local camera registration and one booth-wide estimate."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from itertools import combinations
import json
from math import dist, hypot, isfinite
import time

from counter import Gate, Polygon, cross
from tracking import assignment


WINDOW=.8
MAX_DELAY=1.2
LIMIT=128


def project(matrix,point):
    x,y=point
    u,v,z=matrix
    def value(row):
        return row[0]*x+row[1]*y+row[2]
    w=value(z)
    if abs(w)<1e-8:
        return None
    return value(u)/w,value(v)/w


def fit_points(views):
    """Correspondences are indexed by click number. They never define a polygon."""
    import cv2 as cv
    import numpy as np
    a,b=[v['marks'] for v in views]
    if len(a)!=len(b) or not 3<=len(a)<=5:
        raise ValueError('Match 3 to 5 numbered points in both cameras.')
    bad='Spread the points out across the floor. Avoid a straight line or repeated locations.'
    for pts in (a,b):
        if any(dist(p,q)<10 for p,q in combinations(pts,2)):
            raise ValueError(bad)
        areas=[abs(cross(p,q,r))/max(dist(p,q),dist(q,r),dist(r,p)) for p,q,r in combinations(pts,3)]
        if max(areas)<18 or len(pts)==4 and min(areas)<5:
            raise ValueError(bad)
    if len(a)==5 and not any(
            all(abs(cross(pts[i],pts[j],pts[k]))>=5*max(dist(pts[i],pts[j]),dist(pts[j],pts[k]),dist(pts[k],pts[i]))
                for pts in (a,b) for i,j,k in combinations(indices,3))
            for indices in combinations(range(5),4)):
        raise ValueError(bad)
    try:
        if len(a)==3:
            H=np.vstack((cv.getAffineTransform(np.float32(a),np.float32(b)),[0,0,1]))
        else:
            H,_=cv.findHomography(np.float64(a),np.float64(b),0)
        if H is None or not np.isfinite(H).all() or np.linalg.cond(H)>1e9:
            raise ValueError(bad)
        matrices=[H.tolist(),np.linalg.inv(H).tolist()]
    except (cv.error,np.linalg.LinAlgError) as exc:
        raise ValueError(bad) from exc
    errors=[]
    for i,M in enumerate(matrices):
        pts=views[i]['marks']
        z=[M[2][0]*x+M[2][1]*y+M[2][2] for x,y in pts]
        if min(z)<=0<=max(z) or max(map(abs,z))>12*min(map(abs,z)):
            raise ValueError('Unstable projection. Check each matching number and use floor points only.')
        for p,q in zip(pts,views[1-i]['marks']):
            r=project(M,p)
            if r is None or not all(map(isfinite,r)):
                raise ValueError(bad)
            error=dist(q,r)
            if error>max(6,.012*hypot(*views[1-i]['size'])):
                raise ValueError('The numbered points disagree. Check the same detail in both cameras.')
            errors.append(error)
    return matrices,dict(matches=len(a),model='Affine' if len(a)==3 else 'Perspective',
                         error=round(max(errors),1))


class Maps:
    """Prefer a direct registration. Otherwise compose two through the middle view.

    A pair matched by objects has no point-to-point mapping. Its crossings are compared
    along sight lines instead, and it cannot stand in as a middle view.
    """
    def __init__(self,ids,layouts):
        self.ids=tuple(ids)
        self.sizes={}
        self.routes={}
        self.lines={}
        self.apart=[]
        self.approximate=False
        for layout in layouts:
            i,j=layout['ids']
            if i not in ids or j not in ids:
                continue
            for camera,view in zip((i,j),layout['views']):
                size=tuple(view['size'])
                if self.sizes.setdefault(camera,size)!=size:
                    raise ValueError('A camera has two preview sizes. Realign the affected pairs.')
            if layout.get('fundamental'):
                F=layout['fundamental']
                self.lines[i,j]=F
                self.lines[j,i]=[list(row) for row in zip(*F)]
                continue
            matrices=layout.get('matrices')
            if not matrices:
                matrices,_=fit_points(layout['views'])
            self.approximate |= len(layout['views'][0]['marks'])==3
            self.routes[i,j]=[matrices[0]]
            self.routes[j,i]=[matrices[1]]
        linked={k:{k} for k in ids}
        for i,j in list(self.routes)+list(self.lines):
            if i in linked and j in linked and linked[i] is not linked[j]:
                linked[i]|=linked[j]
                for k in linked[i]:
                    linked[k]=linked[i]
        for i,j in combinations(ids,2):
            if (i,j) in self.routes or (i,j) in self.lines:
                continue
            middle=next((k for k in ids if (i,k) in self.routes and (k,j) in self.routes),None)
            if middle is None:
                if self.lines and len(linked[ids[0]])==len(ids):
                    # Every camera is matched to another, but this pair shares no direct match.
                    self.apart.append((i,j))
                    continue
                raise ValueError('Connect the selected cameras first. For example, match 1 + 2 and 2 + 3.')
            self.routes[i,j]=self.routes[i,middle]+self.routes[middle,j]
            self.routes[j,i]=self.routes[j,middle]+self.routes[middle,i]

    def transfer(self,i,j,p):
        for matrix in self.routes[i,j]:
            p=project(matrix,p)
            if p is None or not all(map(isfinite,p)):
                return None
        return p

    def gap(self,a,b):
        """Score a possible common point. Perspective can magnify a small foot error."""
        i,j=a.camera,b.camera
        if (i,j) in self.lines:
            from sightline import trail_gap
            return trail_gap(self.lines[i,j],a.trail,b.trail,(self.sizes[i],self.sizes[j]))
        if (i,j) not in self.routes:
            return float('inf')
        p,q=a.point,b.point
        r=self.transfer(j,i,q)
        s=self.transfer(i,j,p)
        if r is None or s is None:
            return float('inf')
        u=.05*hypot(*self.sizes[i])
        v=.05*hypot(*self.sizes[j])
        worst=max(dist(p,r)/u,dist(q,s)/v)
        if worst<=1 or worst>4:
            return worst
        # Try a shared location under independent errors in the two views.
        # This preserves the same 5% separation limit for equal-scale views.
        # Score only actual projections, and flag such matches as uncertain.
        best=worst
        for src,dst,x,y,target,scale,other in ((i,j,p,r,q,u,v),(j,i,q,s,p,v,u)):
            for t in (0,.5,1):
                for k in (0,.5,1):
                    candidate=(x[0]+t*(y[0]-x[0]),x[1]+k*(y[1]-x[1]))
                    shift=dist(x,candidate)/scale
                    if shift>.71:
                        continue
                    mapped=self.transfer(src,dst,candidate)
                    if mapped is not None:
                        best=min(best,2**.5*hypot(shift,dist(mapped,target)/other))
        return best

    def magnified(self,a,b):
        if (a.camera,b.camera) not in self.routes:
            return False
        return any(dist(self.transfer(x.camera,y.camera,x.point),y.point)>.05*hypot(*self.sizes[y.camera])
                   for x,y in ((a,b),(b,a)))


def boundary_events(panel,source,trail=None):
    """Send only crossing coordinates, snapped to the counted exterior edge.

    With trail, each crossing also carries that person's recent head positions,
    which is what cameras matched by objects compare.
    """
    if source=='primary':
        counters=[panel.active_counter]
    else:
        counters=[c for _,c in panel.spots.items.values() if isinstance(c.zone,Gate)]
        counters.extend(c for c in panel.mirrors.values() if isinstance(c.zone,Gate))
    result=[]
    for counter in counters:
        zone=counter.zone
        if not counter.events:
            continue
        if source=='primary' and panel.mirrored_main:
            edges=panel.mirrored_main.edges
        elif isinstance(zone,Gate):
            edges=[(zone.a,zone.b)]
        elif isinstance(zone,Polygon):
            edges=zone.edges
        else:
            l,t,r,b=zone.left,zone.top,zone.right,zone.bottom
            corners=[(l,t),(r,t),(r,b),(l,b),(l,t)]
            edges=list(zip(corners,corners[1:]))
        for inside,x,y in counter.events:
            def nearest(edge):
                (u,v),(s,t)=edge
                dx,dy=s-u,t-v
                k=max(0,min(1,((x-u)*dx+(y-v)*dy)/(dx*dx+dy*dy)))
                return u+k*dx,v+k*dy
            snapped=min(map(nearest,edges),key=lambda p:dist((x,y),p))
            result.append((inside,snapped,trail(x,y)) if trail else (inside,snapped))
    return result


@dataclass(frozen=True)
class Event:
    camera:int
    stamp:float
    inside:bool
    point:tuple
    trail:tuple=()


def groups(events,maps):
    """One observation per camera. Every member must agree with every other member."""
    by_camera={i:[] for i in maps.ids}
    for e in events:
        by_camera[e.camera].append(e)
    result=[]
    uncertain=set()
    for i in sorted(maps.ids,key=lambda k:(-len(by_camera[k]),k)):
        candidates=sorted(by_camera[i],key=lambda e:(e.stamp,e.point))
        if not candidates:
            continue
        def score(group,e):
            if e.inside!=group[0].inside:
                return 0
            delay=max(abs(e.stamp-p.stamp) for p in group)
            if delay>WINDOW:
                return 0
            gap=max(maps.gap(p,e) for p in group)
            if gap>1:
                return 0
            return len(events)+1-.7*gap-.3*delay/WINDOW
        weights=[[score(g,e) for e in candidates] for g in result]
        matched=set()
        for r,c in assignment(weights):
            if (sum(map(bool,weights[r]))>1 or sum(bool(row[c]) for row in weights)>1
                    or any(maps.magnified(x,candidates[c]) for x in result[r])):
                uncertain.add(r)
            result[r].append(candidates[c])
            matched.add(c)
        result.extend([e] for j,e in enumerate(candidates) if j not in matched)
    return [(g,n in uncertain) for n,g in enumerate(result)]


class Booth:
    def __init__(self,fleet):
        self.f=fleet
        self.pending=[]
        self.last={}
        self.skipped=0
        self.maps=self.key=self.source=None
        self.error=''
        db=fleet.db
        db.executescript("""
        CREATE TABLE IF NOT EXISTS booth_plans(id INTEGER PRIMARY KEY, ids TEXT, source TEXT,
            started REAL, ended REAL);
        CREATE TABLE IF NOT EXISTS booth_minutes(plan INTEGER, stamp INTEGER, entered INTEGER,
            departed INTEGER, merged INTEGER, uncertain INTEGER, PRIMARY KEY(plan,stamp));
        CREATE INDEX IF NOT EXISTS booth_time ON booth_minutes(stamp);
        """)
        row=db.execute('SELECT id,ids,source FROM booth_plans WHERE ended IS NULL').fetchone()
        if row:
            self.key,ids,self.source=row
            try:
                self.maps=self.mapping(json.loads(ids))
            except ValueError as exc:
                self.error=str(exc)

    def mapping(self,ids):
        return Maps(ids,[link.layout for link in self.f.alignment.links.values()])

    def configure(self,msg):
        a=self.f.alignment
        if self.key or a.draft:
            raise ValueError('Finish alignment or stop the current booth total first.')
        ids=msg.get('ids')
        source=msg.get('source')
        if (not isinstance(ids,list) or not 2<=len(ids)<=3 or
                not all(type(i)==int and i in a.eligible() and a.ready(i) for i in ids)
                or len(set(ids))!=len(ids) or source not in ('primary','openings')):
            raise ValueError('Select two or three live cameras and a boundary type.')
        runs=msg.get('runs')
        if (not isinstance(runs,list) or not all(type(x)==int for x in runs)
                or runs!=[self.f.running[i]['id'] for i in ids] or msg.get('confirmed') is not True):
            raise ValueError('Check the running camera views and confirm the exterior boundaries.')
        maps=self.mapping(ids)
        for i in ids:
            if tuple(self.f.running[i]['dims'])!=maps.sizes[i]:
                raise ValueError('Preview size changed. Realign the affected views.')
            if source=='primary' and self.f.projections.state.get(i,{}).get('missing'):
                raise ValueError(f'Check the projected main area on camera {i} or use opening lines.')
            if source=='openings' and not self.has_gate(i):
                raise ValueError(f'Add an opening line to camera {i} first.')
        with self.f.db as db:
            self.key=db.execute('INSERT INTO booth_plans(ids,source,started) VALUES(?,?,?)',
                                (json.dumps(ids),source,time.time())).lastrowid
        self.source,self.maps=source,maps
        self.skipped=0
        for i in ids:
            self.attach(i)

    def has_gate(self,i):
        return (any(g[2]=='gate' for _,_,g in self.f.spots.load(i)[1]) or
                any(isinstance(m.zone,Gate) for m in self.f.running.get(i,{}).get('mirrors',())))

    def attach(self,i):
        if self.includes(i) and tuple(self.f.running[i]['dims'])==self.maps.sizes[i]:
            self.f.alignment.send(i,'booth',(self.key,self.source))

    def includes(self,i):
        return bool(self.maps and i in self.maps.ids)

    def moved(self,i):
        # Matches and boundaries describe where the camera used to point.
        return bool(((self.f.running.get(i) or {}).get('quality') or {}).get('moved'))

    def checking(self,i):
        return ((self.f.running.get(i) or {}).get('quality') or {}).get('view')=='checking'

    def stop(self):
        if not self.key:
            raise ValueError('No active booth total.')
        if self.maps and any(self.f.running.get(i,{}).get('drawing') for i in self.maps.ids):
            raise ValueError('Save or cancel open drawings before pausing.')
        self.advance(True)
        if self.maps:
            for i in self.maps.ids:
                self.f.alignment.send(i,'booth',None)
        with self.f.db as db:
            db.execute('UPDATE booth_plans SET ended=? WHERE id=?',(time.time(),self.key))
        self.key=self.source=self.maps=None
        self.last.clear()
        self.error=''

    def receive(self,i,key,stamp,events):
        if key!=self.key or not self.includes(i):
            return
        if self.moved(i) or self.checking(i) or self.source=='primary' and self.f.projections.state.get(i,{}).get('missing'):
            return
        now=self.f.clock()
        if stamp<=self.last.get(i,-1) or now-stamp>MAX_DELAY or stamp>now+.1 or len(events)+len(self.pending)>LIMIT:
            self.skipped+=len(events)
            return
        self.last[i]=stamp
        self.pending.extend(Event(i,stamp,d,xy,tuple(map(tuple,rest[0])) if rest else ())
                            for d,xy,*rest in events)

    def finish(self,i):
        self.last.pop(i,None)
        if self.includes(i) and not any(c in self.f.running for c in self.maps.ids):
            self.advance(True)

    def advance(self,close=False):
        if not self.pending:
            return []
        now=self.f.clock()
        cutoff=now-WINDOW-MAX_DELAY
        if not close and min(e.stamp for e in self.pending)>cutoff:
            return []
        wall=time.time()
        keep=[]
        settled=[]
        with self.f.db as db:
            for group,uncertain in groups(self.pending,self.maps):
                first=min(e.stamp for e in group)
                if not close and first>cutoff:
                    keep.extend(group)
                    continue
                settled.append((first,group[0].inside,len(group),uncertain))
                minute=int(wall-(now-first))//60*60
                direction=int(group[0].inside)
                db.execute("""INSERT INTO booth_minutes VALUES(?,?,?,?,?,?)
                    ON CONFLICT(plan,stamp) DO UPDATE SET entered=entered+excluded.entered,
                    departed=departed+excluded.departed,merged=merged+excluded.merged,
                    uncertain=uncertain+excluded.uncertain""",
                    (self.key,minute,direction,1-direction,len(group)-1,int(uncertain)))
        self.pending=keep
        return settled

    def state(self,locations):
        start=datetime.now().replace(hour=0,minute=0,second=0,microsecond=0)
        counts=self.f.db.execute("""SELECT sum(entered),sum(departed),sum(merged),sum(uncertain)
            FROM booth_minutes WHERE stamp>=? AND stamp<?""",
            (start.timestamp(),(start+timedelta(days=1)).timestamp())).fetchone()
        ids=list(self.maps.ids) if self.maps else []
        live=[]
        issues=[]
        for p in locations:
            i=p['id']
            if i not in ids:
                continue
            job=self.f.running.get(i)
            if p['status']!='Counting' or not job or not job.get('dims'):
                issues.append(f'Camera {i} unavailable')
            elif tuple(job['dims'])!=self.maps.sizes[i]:
                issues.append(f'Camera {i} needs realignment')
            elif self.moved(i):
                issues.append(f'Camera {i} may have moved and is left out of this total. '
                              'Put it back or match it again, then restart it')
            elif self.checking(i):
                issues.append(f'Camera {i} is being compared with its saved view')
            elif self.source=='primary' and self.f.projections.state.get(i,{}).get('missing'):
                issues.append(f'Camera {i} needs a visible main boundary')
            elif self.source=='openings' and not self.has_gate(i):
                issues.append(f'Camera {i} needs an opening line')
            else:
                live.append(i)
        if self.maps:
            issues.extend(f'Cameras {i} + {j} are not matched, so their crossings stay separate'
                          for i,j in self.maps.apart)
        return dict(enabled=bool(self.key),ids=ids,source=self.source,live=live,
                    objects=bool(self.maps and self.maps.lines),
                    approximate=bool(self.maps and self.maps.approximate),warning=self.error or ' · '.join(issues),
                    pending=len(self.pending),skipped=self.skipped,entered=counts[0] or 0,departed=counts[1] or 0,
                    merged=counts[2] or 0,uncertain=counts[3] or 0)
