"""Project saved floor boundaries onto matched previews without copying local layouts."""
from dataclasses import dataclass
import json
from math import dist, isfinite

from booth import project
from counter import Gate, Polygon, cross, decode_zone
from monitor import LIMIT


def clip(a,b,size):
    """Clip each true edge separately. Never close a polygon along the image crop."""
    start,end=0.,1.
    for x,y,n in zip(a,b,size):
        if x==y:
            if not 0<=x<=n-1:
                return None
            continue
        lo,hi=sorted((-x/(y-x),(n-1-x)/(y-x)))
        start,end=max(start,lo),min(end,hi)
        if end<=start:
            return None
    p,q=[tuple(round(x+(y-x)*t) for x,y in zip(a,b)) for t in (start,end)]
    return (p,q) if p!=q else None


@dataclass(frozen=True)
class Mirror:
    origin:int
    key:int
    name:str
    zone:Polygon | Gate
    edges:tuple
    partial:bool

    @property
    def anchor(self):
        return min((p for edge in self.edges for p in edge),key=lambda p:(p[1],p[0]))


def transform(origin,key,name,geometry,route):
    """A route contains the forward matrix and corresponding source/target views per hop."""
    size=tuple(geometry[:2])
    zone=decode_zone(geometry,*size)
    gate=isinstance(zone,Gate)
    if gate:
        vertices=[zone.a,zone.b]
    elif isinstance(zone,Polygon):
        vertices=zone.vertices
    else:
        l,t,r,b=zone.left,zone.top,zone.right,zone.bottom
        vertices=[(l,t),(r,t),(r,b),(l,b)]
    for matrix,src,dst in route:
        if size!=tuple(src['size']):
            raise ValueError('Preview size changed')
        size=tuple(dst['size'])
        h=matrix[2]
        def depth(p):
            return h[0]*p[0]+h[1]*p[1]+h[2]
        reference=depth(src['marks'][0])
        # The plane beyond the horizon can fold back into the frame.
        if any(depth(p)*reference<=0 or abs(depth(p))<.01*abs(reference) for p in vertices):
            raise ValueError('Boundary crosses the perspective limit')
        vertices=[project(matrix,p) for p in vertices]
        if any(p is None or not all(isfinite(x) and abs(x)<1e6 for x in p) for p in vertices):
            raise ValueError('Unstable projection')
        if gate:
            # A mirrored view swaps the positive half-plane of a directed line.
            a,b,c=matrix
            determinant=a[0]*(b[1]*c[2]-b[2]*c[1])-a[1]*(b[0]*c[2]-b[2]*c[0])+a[2]*(b[0]*c[1]-b[1]*c[0])
            if determinant*reference<0:
                vertices.reverse()
    partial=any(x<-.001 or x>n-1+.001 for p in vertices for x,n in zip(p,size))
    if gate:
        line=clip(*vertices,size)
        if not line or dist(*line)<20:
            return None
        mapped=Gate(*line,zone.margin)
        edges=(line,)
    else:
        mapped=Polygon(tuple(vertices),zone.margin)
        edges=tuple(edge for a,b in mapped.edges if (edge:=clip(a,b,size)))
        if not edges:
            return None
    return Mirror(origin,key,name,mapped,edges,partial)


def overlaps(a,b):
    """Avoid counting an opening twice if a local or earlier line covers it."""
    length=dist(a.a,a.b)
    if any(abs(cross(a.a,a.b,p))>12*length for p in (b.a,b.b)):
        return False
    along=sorted(sum((v-x)*(y-x) for x,y,v in zip(a.a,a.b,p))/length for p in (b.a,b.b))
    return min(length,along[1])-max(0,along[0])>10


def routes(links):
    direct={}
    for link in links:
        layout=link.layout
        # Object matches relate a point to a line, so a drawing cannot be copied across them.
        if not layout.get('landmarks') or not layout.get('matrices'):
            continue
        i,j=layout['ids']
        a,b=layout['views']
        forward,back=layout['matrices']
        a,b=dict(a,camera=i),dict(b,camera=j)
        direct[i,j]=[(forward,a,b)]
        direct[j,i]=[(back,b,a)]
    result=direct.copy()
    for (i,k),first in direct.items():
        for (middle,j),second in direct.items():
            if k==middle and i!=j:
                result.setdefault((i,j),first+second)
    return result


class Projections:
    """Only explicit source IDs persist. Local geometry stays in the existing tables."""
    def __init__(self,fleet):
        self.f=fleet
        self.f.db.execute('''CREATE TABLE IF NOT EXISTS boundary_sources(
            origin INTEGER, spot INTEGER, PRIMARY KEY(origin,spot))''')
        self.refresh()

    def local(self,i):
        items={k:(name,g) for k,name,g in self.f.spots.load(i)[1]}
        row=self.f.db.execute('SELECT zone FROM feeds WHERE id=?',(i,)).fetchone()
        if row and row[0]:
            items[1]=('Main area',json.loads(row[0]))
        return items

    def set_source(self,i,key,enabled):
        with self.f.db as db:
            if enabled:
                if key==1:
                    # The latest main drawing owns the connected views. Keep all originals.
                    for j in self.targets.get(i,[]):
                        db.execute('DELETE FROM boundary_sources WHERE origin=? AND spot=1',(j,))
                db.execute('INSERT OR IGNORE INTO boundary_sources VALUES(?,?)',(i,key))
            else:
                db.execute('DELETE FROM boundary_sources WHERE origin=? AND spot=?',(i,key))

    def toggle(self,msg):
        i,k,run,enabled=[msg.get(x) for x in ('camera','spot','run','enabled')]
        a=self.f.alignment
        if (any(type(x)!=int for x in (i,k,run)) or type(enabled)!=bool
                or i not in self.targets or not a.ready(i) or a.locked(i)
                or run!=self.f.running[i]['id'] or k not in self.local(i)):
            raise ValueError('Check the live camera and saved boundary.')
        if self.f.booth.key:
            raise ValueError('Pause the booth total before changing projected boundaries.')
        self.set_source(i,k,enabled)
        self.refresh()

    def saved(self,i,key):
        if i in self.targets:
            self.set_source(i,key,True)
            self.refresh()

    def spots(self,i,snapshot):
        job=self.f.running[i]
        shapes={key:geometry for key,_,geometry,_,_ in snapshot[1]}
        old=job.get('spot_shapes')
        job['spot_shapes']=shapes
        if old==shapes or i not in self.targets:
            return
        if old is not None:
            for key in old.keys()-shapes.keys():
                self.set_source(i,key,False)
            for key,g in shapes.items():
                if old.get(key)!=g:
                    self.set_source(i,key,True)
        self.refresh()

    def refresh(self):
        f=self.f
        paths=routes(f.alignment.links.values())
        self.targets={}
        for i,j in paths:
            self.targets.setdefault(i,[]).append(j)
        local={i:self.local(i) for i in self.targets}
        sources=[tuple(row) for row in f.db.execute(
            'SELECT origin,spot FROM boundary_sources ORDER BY spot,origin')]
        # Unlinked cameras must not unexpectedly resume projecting old boundaries.
        eligible=set(f.alignment.eligible())
        for i,k in sources:
            if i in eligible and k not in local.get(i,{}):
                self.set_source(i,k,False)
        state=self.state={}
        mirrors={i:[] for i in self.targets}
        for i,items in local.items():
            state[i]=dict(sent=[],received=[],warnings=[],missing=False)
            for key,(name,g) in sorted(items.items()):
                state[i]['sent'].append(dict(spot=key,name=name,enabled=(i,key) in sources,views=[]))
        main_sources={i for i,k in sources if k==1 and k in local.get(i,{})}
        for i,k in sources:
            if k not in local.get(i,{}):
                continue
            name,g=local[i][k]
            item=next(row for row in state[i]['sent'] if row['spot']==k)
            for j in self.targets[i]:
                route=paths[i,j]
                warning=''
                try:
                    for _,src,dst in route:
                        for view in (src,dst):
                            dims=f.running.get(view['camera'],{}).get('dims')
                            if dims and tuple(dims)!=tuple(view['size']):
                                raise ValueError('Preview size changed')
                    m=transform(i,k,name,g,route)
                    if m is None:
                        warning='No visible edge'
                    elif k==1 and (j in main_sources or any(x.key==1 for x in mirrors[j])):
                        warning='Choose one main area'
                    elif k!=1 and len(local[j].keys()-{1})+sum(x.key!=1 for x in mirrors[j])>=LIMIT-1:
                        warning='Spot limit reached'
                    elif isinstance(m.zone,Gate):
                        gates=[decode_zone(v,*v[:2]) for _,v in local[j].values() if v[2]=='gate']
                        gates.extend(x.zone for x in mirrors[j] if isinstance(x.zone,Gate))
                        if any(overlaps(line,m.zone) for line in gates):
                            warning='Opening already covered'
                except ValueError as exc:
                    warning=str(exc)
                if warning:
                    state[i]['warnings'].append(f'{name} → #{j} · {warning}')
                    if k==1:
                        state[j]['missing']=True
                        state[j]['warnings'].append(f'Main area from #{i} unavailable · {warning}')
                    continue
                mirrors[j].append(m)
                item['views'].append(j)
                state[j]['received'].append(dict(camera=i,spot=k,name=name,partial=m.partial,via=len(route)==2))
        for i,job in f.running.items():
            if not job.get('dims'):
                continue
            specs=tuple(mirrors.get(i,()))
            if specs!=job.get('mirrors',()):
                f.alignment.send(i,'mirrors',specs)
                job['mirrors']=specs
