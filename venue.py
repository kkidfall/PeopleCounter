"""Event floor plans and aggregate-only local analytics."""
from collections import defaultdict
from datetime import datetime
from math import dist, isfinite
import json
import base64
import time
import shutil
import rehearsal
import event_archive

from booth import fit_points, project
from placement import MINIMUM as PLACED, build, fingerprint, key as pair_key
from sightline import LIMIT as DETAILS
from counter import Polygon
from floor import points
from operating import check_hours, occurrence
from projection import clip, routes
from visits import Visits, GRID, OverlapRecovery
from staff_review import StaffReview
from show_staff import closing_time
from health import detection_region,MapTiming,SampleSync

DEFAULT=dict(name='Trade show',size=[1219.2,670.5],boundary=[],areas=[],anchors={},pins={},objects={},cameras=[],
             minimum=5,engaged=30,marker='',hours=None,brand='People Counter')
LIMIT=8
STATS=('entered departed staff_in staff_out moved_in moved_out auto_in auto_out restored_in restored_out '
       'passers complete seconds bounce qualified engaged incomplete merged uncertain dropped').split()


def interval(stamp):
    dt=datetime.fromtimestamp(stamp)
    return dt.strftime('%Y-%m-%d %H:')+f'{dt.minute//15*15:02d}'


def label(v):
    if not isinstance(v,str) or not v.strip() or not v.isprintable() or len(v)>55:
        raise ValueError('Use a short, printable name.')
    return v.strip()


def check(v):
    if not v:
        raise ValueError('Check the floor plan, camera selection and event settings.')


def coords(raw,size,pad=0):
    check(isinstance(raw,list) and len(raw)<=36)
    pts=points(raw)
    check(all(-pad<=x<=s+pad for p in pts for x,s in zip(p,size)))
    return [list(p) for p in pts]


def fit(anchor,size):
    dims=anchor.get('size')
    check(isinstance(dims,list) and len(dims)==2 and all(type(n)==int and 32<=n<=2048 for n in dims))
    marks=coords(anchor.get('image'),dims)
    floor=coords(anchor.get('floor'),size)
    check(4<=len(marks)==len(floor)<=5)
    views=[dict(size=dims,marks=marks),dict(size=size,marks=floor)]
    matrices,quality=fit_points(views)
    quality['error']=round(max(dist(project(matrices[0],p),q) for p,q in zip(marks,floor)),1)
    return dict(size=dims,image=marks,floor=floor),matrices,quality


def validate(data,feeds):
    check(isinstance(data,dict))
    # Plans saved before cameras could be placed by objects have no entry for them.
    plan={'objects':{},**data}
    check(set(plan)==set(DEFAULT))
    for key in ['name','brand']:
        plan[key]=label(plan[key])
    size=plan['size']
    check(isinstance(size,list) and len(size)==2 and
          all(type(n) in (int,float) and 150<=n<=5000 for n in size))
    check(all(type(plan[k])==int for k in ('minimum','engaged')) and
          0<=plan['minimum']<=plan['engaged']<=7200)
    color=plan['marker']
    check(isinstance(color,str) and (not color or len(color)==6 and all(c in '0123456789abcdefABCDEF' for c in color)))
    cams=plan['cameras']
    check(isinstance(cams,list) and len(cams)<=LIMIT and all(type(i)==int and i in feeds for i in cams)
          and len(set(cams))==len(cams))
    check(isinstance(plan['pins'],dict) and set(plan['pins']).issubset(map(str,cams)))
    plan['pins']={k:coords([v],size)[0] for k,v in plan['pins'].items()}
    plan['boundary']=coords(plan['boundary'],size)
    if plan['boundary']:
        Polygon(points(plan['boundary']),8)
    areas=plan['areas']
    check(isinstance(areas,list) and len(areas)<=10)
    plan['areas']=[]
    for row in areas:
        check(isinstance(row,dict) and row.get('kind') in ('product','staff'))
        name=label(row.get('name'))
        check(all(a['name'].casefold()!=name.casefold() for a in plan['areas']))
        vertices=coords(row.get('points'),size)
        Polygon(points(vertices),4)
        plan['areas'].append(dict(kind=row['kind'],name=name,points=vertices))
    check(isinstance(plan['anchors'],dict))
    plan['anchors']={}
    for i,anchor in data['anchors'].items():
        check(i in map(str,cams) and isinstance(anchor,dict))
        plan['anchors'][i]=fit(anchor,size)[0]
    marked=plan['objects']
    check(isinstance(marked,dict) and len(marked)<=LIMIT)
    plan['objects']={}
    for name,entry in marked.items():
        check(isinstance(name,str) and isinstance(entry,dict) and set(entry)=={'floor','match'})
        ids=name.split('-')
        check(len(ids)==2 and all(x.isdigit() and len(x)<6 for x in ids) and name==pair_key(map(int,ids)))
        floor,match=entry['floor'],entry['match']
        check(isinstance(floor,dict) and PLACED<=len(floor)<=DETAILS and
              all(isinstance(k,str) and k.isdigit() and 1<=int(k)<=DETAILS and str(int(k))==k for k in floor))
        check(isinstance(match,str) and len(match)==12 and all(c in '0123456789abcdef' for c in match))
        if all(int(x) in cams for x in ids):
            plan['objects'][name]=dict(match=match,floor={k:coords([floor[k]],size)[0] for k in sorted(floor,key=int)})
    if plan['hours'] is not None:
        check(isinstance(plan['hours'],dict))
        plan['hours']=check_hours(plan['hours'])
    check(len(json.dumps(plan,ensure_ascii=False).encode())<10500)
    return plan


def multiply(a,b):
    return [[sum(x*y for x,y in zip(row,col)) for col in zip(*b)] for row in a]


def safe_map(h,p,ref):
    z=h[2]
    if sum(v*x for v,x in zip(z,(*p,1)))*sum(v*x for v,x in zip(z,(*ref,1)))<=0:
        return None
    q=project(h,p)
    return q if q and all(isfinite(x) and abs(x)<1e6 for x in q) else None


class Map:
    def __init__(self,anchor,matrices,quality,origin):
        self.size=anchor['size']
        self.image=anchor['image'][0]
        self.floor=anchor['floor'][0]
        self.forward,self.back=matrices
        self.origin=origin
        self.quality=quality

    def at(self,p):
        return safe_map(self.forward,p,self.image)

    def pixel(self,p):
        return safe_map(self.back,p,self.floor)

    def visible(self,p,region=None):
        q=self.pixel(p)
        x,y,r,b=region or (0,0,*self.size)
        return bool(q and x<=q[0]<r and y<=q[1]<b)

    def span(self,a,b,region=None,pad=40):
        """Fractional interval with 40 cm of approach on both sides of an edge.

        Clip both parallel segments before perspective division. The reference
        point selects the physical side of the horizon. All half-planes are
        convex, so both endpoints of each cross-section imply the whole strip.
        """
        length=dist(a,b)
        if not length:
            return None
        nx,ny=(a[1]-b[1])*pad/length,(b[0]-a[0])*pad/length
        left,top,right,bottom=region or (0,0,*self.size)
        z=self.back[2]
        ref=z[0]*self.floor[0]+z[1]*self.floor[1]+z[2]
        if not ref:
            return None
        def limits(point,side):
            x,y=point[0]+side*nx,point[1]+side*ny
            u,v,w=((r*x+s*y+t)/ref for r,s,t in self.back)
            return w-1e-9,u-left*w,right*w-u,v-top*w,bottom*w-v
        lo,hi=0.,1.
        for side in (-1,1):
            for k,(x,y) in enumerate(zip(limits(a,side),limits(b,side))):
                # The right and bottom pixel bounds are exclusive.
                if max(x,y)<0 or (k in (2,4) and max(x,y)<=1e-9):
                    return None
                if x<0:
                    lo=max(lo,-x/(y-x))
                elif y<0:
                    hi=min(hi,x/(x-y))
                if hi-lo<1e-9:
                    return None
        return lo,hi

    def overlay(self,plan):
        edges=[]
        for kind,pts in [('boundary',plan['boundary'])]+[(v['kind'],v['points']) for v in plan['areas']]:
            for a,b in zip(pts,pts[1:]+pts[:1]):
                p,q=self.pixel(a),self.pixel(b)
                if p and q and (edge:=clip(p,q,self.size)):
                    edges.append((kind,*edge))
        return edges


class Rows(list):
    """Map positions from one camera read, with the box tops that pairs placed by objects need."""
    def __init__(self,*rows):
        super().__init__(*rows)
        self.heads=[]


class PairMap:
    """One camera of a pair placed on the map by objects.

    The pair works out positions together. A person both cameras see is located in space.
    A person only this camera sees is placed where its line of sight meets head level.
    """
    overlay=Map.overlay

    def __init__(self,place,camera):
        self.place=place
        self.which=place.ids.index(camera)
        self.partner=place.ids[1-self.which]
        self.size=list(place.sizes[self.which])
        # Stands in for a floor map's matrix wherever a setup is fingerprinted: the match and its plan marks.
        self.forward=place.name
        self.origin=camera
        self.quality=dict(place.quality,partner=self.partner)
        self.other=None

    def at(self,p):
        return None

    def pixel(self,p):
        """Where a map position appears in this camera at head level."""
        return self.place.pixel(p,self.which)

    def inside(self,p,which,region):
        q=self.place.pixel(p,which)
        x,y,r,b=region or (0,0,*self.place.sizes[which])
        return bool(q and x<=q[0]<r and y<=q[1]<b)

    def visible(self,p,region=None):
        """Whether this camera can place a person here, with its partner or by itself."""
        return bool(self.inside(p,self.which,region) and
                    (self.inside(p,1-self.which,self.other) or self.place.alone(p,self.which)))

    def span(self,a,b,region=None,pad=40):
        steps=[k/24 for k in range(25)]
        seen=[k for k in steps if self.visible((a[0]+(b[0]-a[0])*k,a[1]+(b[1]-a[1])*k),region)]
        return (seen[0],seen[-1]) if len(seen)>1 else None


def object_link(links,ids):
    return next((x for x in links if x.layout.get('objects') and sorted(x.layout['ids'])==sorted(ids)),None)


def registrations(plan,links):
    links=list(links)
    maps={}
    for key,anchor in plan['anchors'].items():
        i=int(key)
        maps[i]=Map(*fit(anchor,plan['size']),i)
    paths=routes(links)
    # An anchored camera can place its matched neighbours on the same floor.
    for j in plan['cameras']:
        if j in maps:
            continue
        for i in sorted(map(int,plan['anchors']),key=lambda i:len(paths.get((i,j),[])) or 10):
            if (i,j) not in paths:
                continue
            source=maps[i]
            forward,back=source.forward,source.back
            size=tuple(source.size)
            for h,src,dst in paths[i,j]:
                if size!=tuple(src['size']):
                    break
                size=tuple(dst['size'])
                back=multiply(h,back)
                # Append the inverse of this exact hop on the right. For an
                # A → B → C chain the floor transform acts on C → B first.
                inverse=paths[dst['camera'],src['camera']][0][0]
                forward=multiply(forward,inverse)
            else:
                image=paths[i,j][-1][2]['marks'][0]
                floor=project(forward,image)
                if floor and all(map(isfinite,floor)):
                    maps[j]=Map(dict(size=list(size),image=[image],floor=[floor]),(forward,back),
                                dict(model='Linked',matches=len(paths[i,j]),error=None),i)
                    break
    # Pairs matched by objects, with some of their details marked on this map.
    for name,entry in plan.get('objects',{}).items():
        link=object_link(links,map(int,name.split('-')))
        if not link or fingerprint(link.layout)!=entry['match']:
            continue
        try:
            place=build(link.layout,entry['floor'],plan['size'])
        except ValueError:
            continue
        # A camera that already has its own map keeps it and only lends its view to the pair.
        for i in place.ids:
            if i not in maps:
                maps[i]=PairMap(place,i)
    return maps


def matched_taps(truth,actual):
    # Keep separate slots for people tapped as one group. The earliest
    # available same-direction match leaves later events for later taps.
    hits=set()
    for direction in (True,False):
        events=iter(sorted(stamp for stamp,d in actual if d==direction))
        event=next(events,None)
        for stamp,key in sorted((s,i) for i,(s,d) in enumerate(truth) if d==direction):
            while event is not None and event<stamp-1.25:
                event=next(events,None)
            if event is None:
                break
            if event<=stamp+1.25:
                hits.add(key)
                event=next(events,None)
    return hits


def score(truth,actual):
    matched=len(matched_taps(truth,actual))
    return dict(manual=len(truth),detected=len(actual),matched=matched,missed=len(truth)-matched,
                extra=len(actual)-matched,f1=round(200*matched/(len(actual)+len(truth)),1) if actual or truth else None)


def trial_score(manual,actual,staff_taps,staff_actual,comparison=None,alternative=None):
    def breakdown(taps,events):
        result=score(taps,sorted(events))
        for direction,name in [(True,'incoming'),(False,'outgoing')]:
            result[name]=score([x for x in taps if x[1]==direction],
                               sorted(x for x in events if x[1]==direction))
        return result
    result=breakdown(manual,actual)
    result['staff']=breakdown(staff_taps,staff_actual)
    if comparison:
        current=matched_taps(manual,actual)
        result['comparisons']=[]
        candidates=list(comparison.items())
        if alternative is not None:
            candidates.append(('alternative',(None,alternative)))
        for camera,(_,events) in candidates:
            reference=matched_taps(manual,events)
            stats=breakdown(manual,events)
            stats.update(camera=camera,tracker='0.9.11' if camera is None else '0.9.12')
            for direction,name in [(True,'incoming'),(False,'outgoing')]:
                keys={i for i,(_,d) in enumerate(manual) if d==direction}
                stats[name].update(gained=len((current-reference)&keys),lost=len((reference-current)&keys))
            if camera=='alternative':
                result['alternative']=stats
            else:
                result['comparisons'].append(stats)
    # A same-direction tap and detection must be each other's only candidate
    # to attribute an apparent class error. Crowded times can be ambiguous.
    from bisect import bisect_left,bisect_right
    mix=dict(guest_as_staff=0,staff_as_guest=0,ambiguous=0,isolated=0)
    for direction in (True,False):
        def series(guests,team):
            return sorted((stamp,role) for role,rows in enumerate((guests,team))
                          for stamp,inside in rows if inside==direction)
        taps=series(manual,staff_taps)
        events=series(actual,staff_actual)
        def candidates(rows,stamp):
            return range(bisect_left(rows,(stamp-1.25,)),bisect_right(rows,(stamp+1.25,2)))
        for stamp,role in taps:
            hits=candidates(events,stamp)
            if not hits:
                continue
            if len(hits)!=1 or len(candidates(taps,events[hits[0]][0]))!=1:
                mix['ambiguous']+=1
                continue
            mix['isolated']+=1
            if events[hits[0]][1]!=role:
                mix['staff_as_guest' if role else 'guest_as_staff']+=1
    result['classification']=mix
    return result


class Venue:
    def __init__(self,f):
        self.f=f
        db=f.db
        db.executescript("""
        CREATE TABLE IF NOT EXISTS shows(id INTEGER PRIMARY KEY,name TEXT,plan TEXT,selected INT);
        CREATE TABLE IF NOT EXISTS show_minutes(event INT,stamp INT,totals TEXT,heat TEXT,products TEXT,
           PRIMARY KEY(event,stamp));
        CREATE TABLE IF NOT EXISTS show_background(event INTEGER PRIMARY KEY, data TEXT);
        CREATE TABLE IF NOT EXISTS show_checks(event INT,stamp INT,result TEXT);
        CREATE TABLE IF NOT EXISTS show_adjustments(event INT,stamp INT,moved_in INT,moved_out INT,
           PRIMARY KEY(event,stamp));
        CREATE TABLE IF NOT EXISTS show_restored(event INT,stamp INT,restored_in INT,restored_out INT,
           PRIMARY KEY(event,stamp));
        CREATE TABLE IF NOT EXISTS head_levels(name TEXT PRIMARY KEY,level REAL);
        """)
        row=db.execute('SELECT id,plan FROM shows WHERE selected=1').fetchone()
        if row:
            self.key,self.plan=row[0],{'pins':{},'objects':{},**json.loads(row[1])}
        else:
            self.plan=json.loads(json.dumps(DEFAULT))
            self.key=db.execute('INSERT INTO shows(name,plan,selected) VALUES(?,?,1)',
                                (self.plan['name'],json.dumps(self.plan))).lastrowid
        event_archive.initialize(db)
        self.lab=None
        self.report_due=0
        self.storage=db.execute('PRAGMA database_list').fetchone()[2]
        self.mark=None
        self.upload=""
        self.enabled=False
        self.testing=None
        self.trial_id=int(time.time()*1000)
        self.revision=0
        self.staff=StaffReview(self)
        self.refresh()

    def refresh(self):
        if self.testing:
            self.end_test('Map changed')
        self.staff.clear()
        self.exclusion_paused=False
        self.revision+=1
        self.upload=""
        self.import_buffer=bytearray()
        self.coverage_sample=None
        self.samples={}
        self.sync=SampleSync()
        self.timing=MapTiming()
        self.last=-1
        self.started=None
        self.maps=registrations(self.plan,self.f.alignment.links.values())
        self.visits=None
        self.recovery=None
        self.cached_day=None
        p=self.plan
        regions=self.regions={i:detection_region(m.size,self.f.health.options.get(i,{}),self.f.feeds[i].get('region'))
                              for i,m in self.maps.items() if i in self.f.feeds}
        self.pairs={i:m for i,m in self.maps.items() if isinstance(m,PairMap)}
        self.head_cameras={i for m in self.pairs.values() for i in m.place.ids}
        self.levels={}
        self.level_due=0
        for m in self.pairs.values():
            m.other=regions.get(m.partner)
            place=m.place
            if place.name not in self.levels:
                row=self.f.db.execute('SELECT level FROM head_levels WHERE name=?',(place.name,)).fetchone()
                if row and place.seed is None:
                    place.seed=row[0]
                self.levels[place.name]=place.level()
        if p['boundary']:
            self.visits=Visits(p['size'],Polygon(points(p['boundary']),8),
                     [(z['kind'],z['name'],Polygon(points(z['points']),3)) for z in p['areas']],
                     p['minimum'],p['engaged'],visible=lambda i,p:self.maps[i].visible(p,regions.get(i)))
        self.survey()
        self.attach()

    def survey(self):
        """What each camera covers on the plan and where the plan's edges fall in its preview."""
        p,regions=self.plan,self.regions
        self.overlays={i:m.overlay(p) for i,m in self.maps.items()}
        boundary=p['boundary']
        self.edge_spans={i:[m.span(a,b,regions.get(i)) for a,b in zip(boundary,boundary[1:]+boundary[:1])]
                         for i,m in self.maps.items()}
        self.grid=[]
        w,h=p['size']
        for y in range(GRID[1]):
            for x in range(GRID[0]):
                point=((x+.5)*w/GRID[0],(y+.5)*h/GRID[1])
                self.grid.append([i for i,m in self.maps.items() if m.visible(point,regions.get(i))])

    def keep_levels(self):
        """Store the usual head level of each placed pair so a restart places single views at once."""
        now=self.f.clock()
        if now<self.level_due:
            return
        self.level_due=now+5
        changed=False
        for place in {id(m.place):m.place for m in self.pairs.values()}.values():
            level,old=place.level(),self.levels.get(place.name)
            if level is not None and (old is None or abs(level-old)>=3):
                with self.f.db as db:
                    db.execute('INSERT OR REPLACE INTO head_levels VALUES(?,?)',(place.name,level))
                self.levels[place.name]=level
                changed=True
        if changed:
            # Single-camera coverage and the head-height outline both depend on this level.
            self.survey()
            self.attach()

    def attach(self):
        for i,job in self.f.running.items():
            if not job.get('dims'):
                continue
            m=self.maps.get(i)
            valid=m and tuple(job['dims'])==tuple(m.size)
            spec=None
            if valid:
                spec=dict(edges=self.overlays[i],enabled=self.enabled,marker=self.plan['marker'],revision=self.revision,
                          heads=i in self.head_cameras,
                          compare=self.staff.epoch if self.staff.scanning else None,
                          review_until=self.staff.ends if self.staff.scanning else 0,
                          wall_end=self.staff.wall_end if self.staff.scanning else 0)
            if job.get('venue')!=spec:
                self.f.alignment.send(i,'venue',spec)
                job['venue']=spec

    def stop_mark(self):
        if self.mark:
            for i in self.mark.get('objects',{}).get('ids',[self.mark['camera']]):
                self.f.alignment.send(i,'mark',None)
            self.mark=None

    def finish(self,i):
        if i in self.maps and self.recovery:
            self.recovery.clear()
        if i in self.maps and self.testing:
            self.end_test('Camera stopped')
        if i in self.maps and (self.staff.gallery or self.staff.pending):
            auto=self.staff.automatic
            others=any(j!=i and j in self.maps and job['stop'] is None for j,job in self.f.running.items())
            if auto and self.f.daily.armed and others:
                # Staff exclusion stays on in the other views, so totals are not mixed.
                pass
            else:
                self.staff.clear('A mapped camera stopped. Matching is off. Working samples cleared.')
                if auto and not self.f.daily.armed:
                    # Do not silently mix excluded and unfiltered totals.
                    self.enabled=False
                    self.refresh()
                    self.exclusion_paused=True
                    self.staff.message='Camera stopped. Map paused. Check all cameras, restart the map and resume staff exclusion.'
                else:
                    self.attach()
        if self.mark and i in self.mark.get('objects',{}).get('ids',[self.mark['camera']]):
            self.stop_mark()
        self.samples.pop(i,None)
        self.sync.queues.pop(i,None)
        if self.visits and i in self.maps:
            self.visits.offsets.clear()

    def observe(self,i,rev,stamp,feet,epoch=None,queries=()):
        if not self.enabled or rev!=self.revision or i not in self.maps:
            return
        if self.started is not None and stamp<self.started:
            return
        if stamp<=self.samples.get(i,(-1,))[0] or not 0<=self.f.clock()-stamp<SampleSync.MAX_AGE:
            return
        view=self.maps[i]
        projected=Rows()
        self.staff.expire()
        possible=self.staff.matches(epoch,queries,stamp)
        for n,(x,y,marker,*head) in enumerate(feet[:80]):
            flag=marker or possible.get(n,False)
            if len(head)==2 and i in self.head_cameras:
                projected.heads.append((*head,flag))
            p=view.at((x,y))
            if p and all(-150<=c<=edge+150 for c,edge in zip(p,self.plan['size'])):
                projected.append((p,flag))
        self.samples[i]=stamp,projected
        self.sync.add(i,stamp,projected)

    def open_now(self):
        return self.enabled and (self.plan['hours'] is None or bool(occurrence(self.plan['hours'],datetime.now())))

    def tick(self):
        self.staff.expire()
        if self.f.clock()>=self.report_due:
            more=event_archive.generate(self,datetime.now())
            self.report_due=self.f.clock()+(.5 if more else 30)
        if self.f.daily.armed and not self.staff.automatic:
            return
        if not self.enabled:
            return
        now=self.f.clock()
        if self.testing:
            reason=self.interruption()
            if reason or now-self.testing['start']>=rehearsal.LIMIT:
                self.end_test(reason)
        if now-self.last<.10:
            return
        if not self.open_now():
            self.clear_tracks()
            self.last=now
            return
        cameras=self.expected()
        batch=self.sync.take(now,len(cameras),self.last)
        if batch is None:
            return
        selected,raw=batch
        fresh={i:row for i,(_,row) in selected.items()}
        # Cameras placed by objects work out positions with their partner: in space where
        # both see a head, and from one line of sight at head level where only one does.
        located={}
        for i,m in self.pairs.items():
            if i not in fresh:
                continue
            place=m.place
            if id(place) not in located:
                views=[fresh.get(k) for k in place.ids]
                located[id(place)]=place.locate(*[v.heads if isinstance(v,Rows) else None for v in views],
                                                max(selected[k][0] for k in place.ids if k in selected))
        for i,m in self.pairs.items():
            if i in fresh:
                fresh[i]=located[id(m.place)][m.which]
        if self.pairs:
            self.keep_levels()
        if not fresh and (not self.visits.items or now-self.last<SampleSync.MAX_AGE):
            return
        stamps={i:s for i,(s,_) in selected.items()}
        # Only the frame read time is available locally. Do not let a late
        # partial update rewind the map after the other cameras moved on.
        observed=max(stamps.values(),default=now-SampleSync.MAX_AGE)
        if self.visits.last is not None and observed<=self.visits.last:
            return
        self.last=now
        spread,late=self.timing.add(now,stamps,len(cameras),raw)
        stamp=int(time.time()-(now-observed))//60*60
        if not self.testing and fresh:
            self.record_coverage(stamp,fresh)
        aligned=spread is not None and not late and all(self.ready(i) for i in cameras)
        self.visits.update(observed,fresh,self.staff.automatic,stamp,aligned=aligned)
        if self.recovery and rehearsal.mode(self)!='Off':
            self.recovery=None
        if self.testing and self.testing['comparison']:
            rehearsal.compare_views(self.testing,observed,fresh,self.visits,bool(self.recovery),spread,late)
        elif self.recovery:
            if all(self.ready(i) for i in self.maps):
                added=self.recovery.observe(observed,fresh,self.visits,aligned=not late)
                self.recovery.apply(self.visits,added)
            else:
                self.recovery.clear()
        self.commit_counts()

    def expected(self):
        """Cameras to wait for. Daily startup carries on without one that failed."""
        daily=self.f.daily
        return [i for i in self.maps if not daily.armed or i in daily.live]

    def record_coverage(self,stamp,fresh):
        # A cell was potentially visible at least once in this minute.
        # Exclude obstructed views. Do not infer that a silent cell was empty.
        ids=frozenset(i for i in fresh if self.ready(i) and not
                      (self.f.running[i].get('quality') or {}).get('obstructed'))
        if not ids or self.coverage_sample==(stamp,ids):
            return
        self.coverage_sample=stamp,ids
        mask=''.join('0' if ids.isdisjoint(cell) else '1' for cell in self.grid)
        with self.f.db as db:
            old=db.execute('SELECT mask FROM show_coverage WHERE event=? AND stamp=?',(self.key,stamp)).fetchone()
            if old:
                mask=''.join(map(max,mask,old[0]))
                if mask==old[0]:
                    return
            db.execute("INSERT OR IGNORE INTO show_minutes VALUES(?,?,'{}','{}','{}')",(self.key,stamp))
            db.execute('INSERT OR REPLACE INTO show_coverage VALUES(?,?,?)',(self.key,stamp,mask))
            event_archive.dirty(db,self.key,stamp)

    def flush_pending(self,key=None):
        v=self.visits
        if not v or not any(t.pending for t in v.items):
            return
        v.flush(key)
        self.commit_counts()

    def commit_counts(self):
        v=self.visits
        for stamp,totals in [*v.deferred.items(),(v.minute,v)]:
            if self.testing:
                self.testing['actual'].extend(totals.crossings)
                self.testing['staff_actual'].extend(totals.staff_crossings)
            elif any(totals.delta.values()) or totals.heat:
                self.record(stamp,totals)

    def record(self,stamp,totals_for_minute=None):
        v=totals_for_minute or self.visits
        db=self.f.db
        old=db.execute('SELECT totals,heat,products FROM show_minutes WHERE event=? AND stamp=?',
                       (self.key,stamp)).fetchone()
        totals,heat,products=map(json.loads,old) if old else ({},{},{})
        for k,n in v.delta.items():
            totals[k]=totals.get(k,0)+n
        for rows,target in ((v.heat,heat),(v.products,products)):
            for key,values in rows.items():
                k=str(key[0]+key[1]*GRID[0]) if rows is v.heat else key
                target[k]=[round(a+b,3) for a,b in zip(values,target.get(k,[0]*len(values)))]
        with db:
            db.execute('INSERT OR REPLACE INTO show_minutes VALUES(?,?,?,?,?)',
                       (self.key,stamp,*map(json.dumps,(totals,heat,products))))
            event_archive.dirty(db,self.key,stamp)
        self.cached_day=None

    def adjusted(self,key,start=0,end=2**53,detail=False):
        # Keep the original minute totals intact so that every correction can be undone.
        columns='heat,products' if detail else 'NULL,NULL'
        rows=self.f.db.execute(f'''SELECT stamp,totals,{columns},moved_in,moved_out,restored_in,restored_out
          FROM show_minutes LEFT JOIN show_adjustments USING(event,stamp)
          LEFT JOIN show_restored USING(event,stamp) WHERE event=? AND stamp>=? AND stamp<? ORDER BY stamp''',
          (key,start,end))
        for stamp,raw,heat,products,mi,mo,ri,ro in rows:
            t=json.loads(raw)
            for n,visitor,staff,restored in ((ri,'entered','staff_in','restored_in'),(ro,'departed','staff_out','restored_out')):
                if n:
                    t[visitor]=t.get(visitor,0)+n
                    t[staff]-=n
                    t[restored]=n
            for n,visitor,staff,moved in ((mi,'entered','staff_in','moved_in'),(mo,'departed','staff_out','moved_out')):
                if n:
                    t[visitor]-=n
                    t[staff]=t.get(staff,0)+n
                    t[moved]=n
            yield stamp,t,heat,products

    def correct(self,msg):
        slot=msg.get('slot')
        check(isinstance(slot,str) and len(slot)==16 and type(msg.get('inside'))==bool and type(msg.get('undo'))==bool)
        day=datetime.strptime(slot,'%Y-%m-%d %H:%M').replace(hour=0,minute=0)
        check(1971<=day.year<=9998)
        from datetime import timedelta
        lo=day.timestamp()
        hi=(day+timedelta(days=1)).timestamp()
        visitor,moved=('entered','moved_in') if msg['inside'] else ('departed','moved_out')
        restore=msg.get('restore',False)
        check(type(restore)==bool)
        automatic,recovered=('auto_in','restored_in') if msg['inside'] else ('auto_out','restored_out')
        for stamp,t,_,_ in self.adjusted(self.key,lo,hi):
            if interval(stamp)!=slot:
                continue
            if restore:
                available=(t.get(recovered,0) if msg['undo'] else t.get(automatic,0)-t.get(recovered,0))
                if available<=0:
                    continue
                edits=[t.get('restored_in',0),t.get('restored_out',0)]
                query='INSERT OR REPLACE INTO show_restored VALUES(?,?,?,?)'
            else:
                available=t.get(moved,0) if msg['undo'] else t.get(visitor,0)-t.get(recovered,0)
                if available<=0:
                    continue
                edits=[t.get('moved_in',0),t.get('moved_out',0)]
                query='INSERT OR REPLACE INTO show_adjustments VALUES(?,?,?,?)'
            edits[0 if msg['inside'] else 1]+= -1 if msg['undo'] else 1
            with self.f.db as db:
                db.execute(query,(self.key,stamp,*edits))
                event_archive.dirty(db,self.key,stamp)
                self.report_due=0
            self.cached_day=None
            return True
        raise ValueError('No eligible crossing for that interval and direction.')

    def history(self,key,detail=False):
        days={}
        slots={}
        for stamp,t,heat,products in self.adjusted(key,detail=detail):
            dt=datetime.fromtimestamp(stamp)
            day=dt.date().isoformat()
            bucket=interval(stamp)
            for dest,index in ((days,day),(slots,bucket)):
                r=dest.setdefault(index,dict.fromkeys(STATS,0))
                for field,n in t.items():
                    r[field]=r.get(field,0)+n
            if detail:
                for field,values in [('heat',heat),('products',products)]:
                    field_map=slots[bucket].setdefault(field,{})
                    for k,nums in json.loads(values).items():
                        field_map[k]=[round(a+b,2) for a,b in zip(nums,field_map.get(k,[0]*len(nums)))]
        if detail:
            for stamp,mask in self.f.db.execute('SELECT stamp,mask FROM show_coverage WHERE event=?',(key,)):
                slot=slots.get(interval(stamp))
                if slot is not None:
                    prior=slot.get('coverage')
                    if prior!=mask:
                        slot['coverage']=mask if prior is None else ''.join(map(max,prior,mask))
        return dict(days=days,slots=slots)

    def today(self):
        day=datetime.now().date()
        if self.cached_day!=day:
            start=datetime.combine(day,datetime.min.time()).timestamp()
            totals=dict.fromkeys(STATS,0)
            for _,t,_,_ in self.adjusted(self.key,start):
                for k,n in t.items():
                    totals[k]=totals.get(k,0)+n
            self.cached_day=day
            self.totals=totals
        return self.totals

    def clear_tracks(self):
        if self.recovery:
            self.recovery.clear()
        self.visits.items.clear()
        self.visits.offsets.clear()
        self.visits.rejoined=0
        self.visits.paired_updates.clear()
        self.visits.crossing_history.clear()
        self.visits.clock_minutes.clear()
        self.visits.last=None
        self.samples.clear()
        self.sync.clear()
        self.timing.clear()
        # Ignore in-flight observations from the preceding run.
        self.started=self.f.clock()

    def interruption(self):
        if not self.open_now():
            return 'Outside hours'
        if not all(self.ready(i) for i in self.maps):
            return 'Camera unavailable'
        if rehearsal.mode(self)!=self.testing['mode']:
            return 'Staff settings changed'
        return ''

    def end_test(self,reason=''):
        check(self.testing)
        reason=reason or self.interruption()
        self.flush_pending()
        t=self.testing
        if not reason and t['comparison'] and t['seen']!=set(self.maps):
            reason='Missing paired updates from one or more cameras'
        result=trial_score(t['manual'],t['actual'],t['staff_taps'],t['staff_actual'],
                           None if reason else t['comparison'],t['alternative'])
        result.update(trial=rehearsal.meta(t,self,reason),_setup=t['setup'])
        with self.f.db as db:
            db.execute('INSERT INTO show_checks VALUES(?,?,?)',(self.key,int(time.time()),json.dumps(result)))
        self.testing=None
        self.clear_tracks()

    def save(self,plan,new=False):
        plan=validate(plan,self.f.feeds)
        with self.f.db as db:
            if new:
                db.execute('UPDATE shows SET selected=0')
                self.key=db.execute('INSERT INTO shows(name,plan,selected) VALUES(?,?,1)',
                                   (plan['name'],json.dumps(plan))).lastrowid
            else:
                db.execute('UPDATE shows SET name=?,plan=? WHERE id=?',(plan['name'],json.dumps(plan),self.key))
                if self.plan['brand']!=plan['brand'] or self.plan['name']!=plan['name']:
                    db.execute('UPDATE show_reports SET generated=NULL,document=NULL WHERE event=?',(self.key,))
                    self.report_due=0
                if self.staff.store:
                    self.staff.store.shorten(self.key,closing_time(plan['hours']))
        if self.staff.store:
            self.staff.store.sweep(force=True)
        self.plan=plan
        self.refresh()

    def start_map(self,recover=False,cameras=None):
        # Only daily startup passes cameras. It may open while one of them is out.
        check(type(recover)==bool)
        if recover and (len(self.maps)<2 or self.f.daily.armed or rehearsal.mode(self)!='Off'):
            raise ValueError('Recovery requires at least two mapped cameras, manual startup and staff features off.')
        if recover and self.pairs:
            raise ValueError('Overlap recovery is not available with cameras placed by objects.')
        if not self.visits or not self.maps or set(self.maps)!=set(self.plan['cameras']):
            raise ValueError('Map each camera and draw the booth perimeter first.')
        if not all(self.ready(i) for i in (self.maps if cameras is None else cameras)):
            raise ValueError('Start all mapped feeds and check preview size and camera position.')
        self.enabled=True
        self.refresh()
        if recover:
            self.recovery=OverlapRecovery(self.visits,self.maps)

    def command(self,msg):
        action=msg.get('action')
        f=self.f
        if action in ('history','export'):
            key=msg.get('key')
            check(type(key)==int and 0<key<2**53)
            row=f.db.execute('SELECT plan FROM shows WHERE id=?',(key,)).fetchone()
            check(row)
            plan=json.loads(row[0])
            if action=='export':
                from event_report import export
                return export(plan,self.history(key),msg.get('format'))
            return dict(plan=plan,localDay=datetime.now().date().isoformat(),reports=event_archive.dates(f.db,key),**self.history(key,True))
        if (type(msg.get('revision'))!=int or type(msg.get('event'))!=int
                or msg['revision']!=self.revision or msg['event']!=self.key):
            raise ValueError('The event changed. Reload its current setup.')
        if action=='station-lab':
            from station_lab import StationLab
            cmd=msg.get('command')
            if cmd=='open':
                if not self.lab:
                    self.lab=StationLab(f.clock())
            elif cmd=='close':
                self.lab=None
                return []
            elif not self.lab:
                raise ValueError('Start the station simulation first.')
            elif cmd!='read':
                self.lab.act(f.clock(),msg.get('station'),cmd,msg.get('serial'))
            return self.lab.snapshot(f.clock())
        if action=='day-report':
            return event_archive.document(f.db,self.key,msg.get('day'))
        if action=='archive':
            return event_archive.encode(self)
        if action=='backup-now':
            f.backups.now()
            return True
        if action=='backup-off':
            f.backups.off()
            return True
        if action in ('checks','export-checks'):
            return rehearsal.history(self,action=='export-checks')
        if f.daily.armed:
            if action=='daily-disable':
                f.daily.disable()
                return True
            if action=='daily-recheck':
                f.daily.recheck(msg.get('camera'))
                return True
            if action in ('daily-stop','pause','stop-review','clear-review'):
                f.daily.stop_today()
                return True
            if action not in ('correct','test','tap','undo-tap','finish-test','background','staff'):
                raise ValueError('Disable daily startup in Events before changing setup.')
        if action=='background':
            row=f.db.execute('SELECT data FROM show_background WHERE event=?',(self.key,)).fetchone()
            return row[0] if row else ''
        if action=='art':
            chunk=msg.get('chunk')
            check(isinstance(chunk,str) and len(chunk)<=11500 and type(msg.get('offset'))==int)
            if msg['offset']==0:
                self.upload=''
            check(len(self.upload)==msg['offset'] and len(self.upload)+len(chunk)<=1500000)
            self.upload+=chunk
            if msg.get('done') is True:
                if self.upload:
                    check(base64.b64decode(self.upload,validate=True).startswith(bytes.fromhex('ffd8ff')))
                with f.db as db:
                    db.execute('INSERT OR REPLACE INTO show_background VALUES(?,?)',(self.key,self.upload))
                self.upload=''
            return True
        if action=='staff':
            if self.recovery:
                raise ValueError('Restart the map without overlap recovery before marking staff.')
            if self.testing and self.testing['comparison']:
                raise ValueError('Finish the overlap check before marking staff.')
            check(self.enabled and type(msg.get('key'))==int)
            self.flush_pending(msg['key'])
            self.visits.mark_staff(msg['key'])
            return True
        if action=='clear-review':
            self.staff.clear('Team locked. Matching is off.' if self.staff.saved() else 'Matching off. All samples cleared.')
            self.attach()
            return True
        if action=='stop-review':
            check(self.staff.scanning)
            self.staff.stop()
            self.attach()
            return True
        if action=='correct':
            return self.correct(msg)
        if action=='test':
            check(self.open_now() and not self.testing)
            self.trial_id+=1
            trial=rehearsal.begin(self,msg.get('scenario','mixed'),self.trial_id)
            self.flush_pending()
            self.clear_tracks()
            self.testing=trial
            return True
        if action in ('tap','undo-tap','finish-test'):
            t=self.testing
            if not t or any(type(msg.get(k))!=int or msg[k]!=t[k] for k in ('id','sequence')):
                raise ValueError('This check has changed. Review the observer tally before continuing.')
            if action=='finish-test':
                self.end_test()
                return True
            check(self.open_now())
            rehearsal.add(t,msg,f.clock())
            return rehearsal.live(t,f.clock())
        if action=='pause':
            if self.testing:
                self.end_test('Map paused')
            self.enabled=False
            self.refresh()
            return True
        if self.enabled or f.alignment.draft:
            raise ValueError('Pause map counting and finish any pair alignment first.')
        if self.mark:
            i=self.mark['camera']
            check(msg.get('run')==self.mark['run'] and msg.get('camera')==i)
            if action=='cancel':
                self.stop_mark()
            elif action=='undo':
                f.alignment.send(i,'unmark',self.mark['token'])
            elif 'objects' in self.mark:
                pair=self.mark['objects']
                if action=='register':
                    link=object_link(f.alignment.links.values(),pair['ids'])
                    floor=msg.get('floor')
                    check(link and fingerprint(link.layout)==pair['match'] and isinstance(floor,dict)
                          and all(isinstance(k,str) and k.isdigit() and 1<=int(k)<=pair['count'] for k in floor))
                    if len(floor)<PLACED:
                        raise ValueError(f'Mark at least {PLACED} of the numbered details on the map.')
                    name=pair_key(pair['ids'])
                    plan=validate(dict(self.plan,objects={**self.plan['objects'],name:dict(floor=floor,match=pair['match'])}),
                                  f.feeds)
                    # Raises with the detail to check when the marks and the camera match disagree.
                    build(link.layout,plan['objects'][name]['floor'],plan['size'])
                    self.save(plan)
                    self.stop_mark()
                elif action!='undo':
                    raise ValueError('Finish or cancel the map marks first.')
            elif action=='register':
                check(self.mark['image']==msg.get('image'))
                anchor=dict(size=self.mark['size'],image=self.mark['image'],floor=msg.get('floor'))
                plan=dict(self.plan,anchors={**self.plan['anchors'],str(i):anchor})
                self.save(plan)
                f.views.renew(i)
                self.stop_mark()
            else:
                raise ValueError('Finish or cancel the camera marks first.')
            return True
        if action=='import-archive':
            chunk=msg.get('chunk')
            check(type(chunk)==str and chunk.isascii() and 0<len(chunk)<=11000 and type(msg.get('offset'))==int)
            if msg['offset']==0:
                self.import_buffer.clear()
            check(len(self.import_buffer)==msg['offset'] and len(self.import_buffer)+len(chunk)<=event_archive.MAX_PACKED)
            self.import_buffer.extend(chunk.encode('ascii'))
            if msg.get('done') is True:
                payload,self.import_buffer=self.import_buffer,bytearray()
                result=event_archive.restore(self,payload)
                self.report_due=0
                return result
            return True
        if action=='start':
            self.start_map(msg.get('recover',False))
        elif action=='mark':
            i=msg.get('camera')
            check(type(i)==int and i in self.plan['cameras'] and f.alignment.ready(i)
                  and not f.alignment.locked(i) and f.running[i]['id']==msg.get('run'))
            self.mark=dict(token=str(time.monotonic_ns()),camera=i,run=msg['run'],image=[],
                           size=list(f.running[i]['dims']))
            f.alignment.send(i,'landmarks',self.mark['token'])
        elif action=='place':
            ids=msg.get('pair')
            check(isinstance(ids,list) and len(ids)==2 and all(type(i)==int for i in ids))
            link=object_link(f.alignment.links.values(),ids)
            check(link and all(i in self.plan['cameras'] and f.alignment.ready(i) and not f.alignment.locked(i) for i in ids))
            ids=list(link.layout['ids'])
            check(msg.get('runs')==[f.running[i]['id'] for i in ids])
            views=link.layout['views']
            if any(tuple(f.running[i]['dims'])!=tuple(view['size']) for i,view in zip(ids,views)):
                raise ValueError('A preview changed size since these cameras were matched. Match them again.')
            token=str(time.monotonic_ns())
            self.mark=dict(token=token,camera=ids[0],run=f.running[ids[0]]['id'],image=[],size=list(views[0]['size']),
                           objects=dict(ids=ids,count=len(views[0]['marks']),match=fingerprint(link.layout)))
            for i,view in zip(ids,views):
                f.alignment.send(i,'landmarks',token)
                f.alignment.send(i,'pinned',(token,[[round(x),round(y)] for x,y in view['marks']]))
        elif action=='switch':
            key=msg.get('key')
            check(type(key)==int and 0<key<2**53)
            with f.db as db:
                row=db.execute('SELECT plan FROM shows WHERE id=?',(key,)).fetchone()
                check(row)
                plan=validate({'pins':{},'objects':{},**json.loads(row[0])},f.feeds)
                db.execute('UPDATE shows SET selected=(id=?)',(key,))
            self.key=key
            self.plan=plan
            self.refresh()
        elif action in ('save','new'):
            self.save(msg.get('plan'),action=='new')
        else:
            raise ValueError('Unknown event command.')
        return True

    def ready(self,i):
        job=self.f.running.get(i,{})
        return bool(self.f.alignment.ready(i) and tuple(job['dims'])==tuple(self.maps[i].size)
                    and not (job.get('quality') or {}).get('moved')
                    # Asked at each start until it is known. See viewcheck.py.
                    and (job.get('quality') or {}).get('view')!='checking')

    def state(self):
        dots=self.visits.live(self.f.clock()) if self.enabled else []
        latest=self.f.db.execute('SELECT result FROM show_checks WHERE event=? ORDER BY rowid DESC LIMIT 1',
                                 (self.key,)).fetchone()
        last=json.loads(latest[0]) if latest else None
        same=bool(last and last.pop('_setup',None)==rehearsal.setup(self))
        space=None
        if self.storage:
            try:
                space=round(shutil.disk_usage(self.storage).free/1e9,1)
            except OSError:
                pass
        recovery=self.testing['backup'] if self.testing and self.testing['comparison'] else self.recovery
        matched=[]
        for link in self.f.alignment.links.values():
            if link.layout.get('objects'):
                ids=list(link.layout['ids'])
                entry=self.plan['objects'].get(pair_key(ids))
                current=bool(entry and entry['match']==fingerprint(link.layout))
                matched.append(dict(ids=ids,count=len(link.layout['views'][0]['marks']),marked=len(entry['floor']) if current else 0,
                                    stale=bool(entry and not current),
                                    placed=any(m.place.ids==ids for m in self.pairs.values()),
                                    level=any(m.place.ids==ids and m.place.level() is not None for m in self.pairs.values())))
        return dict(backup=self.f.backups.state(),daily=self.f.daily.state(),recovery=bool(self.recovery),edgeSpans=self.edge_spans,
                    rejoined=self.visits.rejoined if self.open_now() and self.visits else 0,
                    offsets=self.visits.offsets.summary() if self.open_now() and self.visits else [],
                    timing=self.timing.state(self.f.clock(),self.maps) if self.open_now() else None,
                    recoveryReady=bool(recovery and recovery.ready and self.f.clock()-recovery.last<.45),
                    space=space,event=self.key,revision=self.revision,plan=self.plan,enabled=self.enabled,pairs=matched,
                    active=self.open_now(),mark=self.mark,grid=self.grid,shape=GRID,dots=dots,
                    today=self.today(),review=self.staff.state(),exclusionPaused=self.exclusion_paused,testing=len(self.testing['manual'])+len(self.testing['staff_taps']) if self.testing else None,
                    trial=rehearsal.live(self.testing,self.f.clock()) if self.testing else None,
                    check=last,checkCurrent=same,
                    events=[dict(id=i,name=n) for i,n in self.f.db.execute('SELECT id,name FROM shows ORDER BY id DESC')],
                    maps={i:dict(origin=m.origin,fit=m.quality,ready=self.ready(i),
                                 visible=any(e[0]=='boundary' for e in self.overlays[i])) for i,m in self.maps.items()})
