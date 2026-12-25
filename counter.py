"""Frame coordinates in pixels, origin at top left."""
from dataclasses import dataclass
from math import hypot


@dataclass(frozen=True)
class Zone:
    left: int
    top: int
    right: int
    bottom: int
    margin: int = 6

    def __post_init__(self):
        if self.margin < 0 or min(self.right-self.left, self.bottom-self.top) <= 2*self.margin:
            raise ValueError("Draw a larger area")

    def side(self, x, y):
        distance = min(x-self.left, self.right-x, y-self.top, self.bottom-y)
        if abs(distance) <= self.margin:
            return None
        return distance > 0


@dataclass
class Track:
    x: float
    y: float
    vx: float = 0
    vy: float = 0
    missed: int = 0
    inside: bool | None = None
    streak: int = 0
    candidate: bool | None = None

    def observe(self, side):
        # Only two definite samples can establish or change a person's side.
        if side is None or side == self.inside:
            self.streak = 0
            return None
        if self.inside is None and self.streak and self.candidate != side:
            self.streak = 0
        self.candidate = side
        self.streak += 1
        if self.streak < 2:
            return None
        previous, self.inside = self.inside, side
        self.streak = 0
        return side if previous is not None else None


class Counter:
    def __init__(self, zone, radius=85, max_missed=4):
        self.zone = zone
        self.radius = 38 if isinstance(zone,Gate) else radius
        self.max_missed = 8 if isinstance(zone,Gate) else max_missed
        self.entered = self.left = 0
        self.tracks = []
        self.events = []

    floor = None

    def side(self,x,y):
        return self.floor.side(x,y) if self.floor else self.zone.side(x,y)

    def observed_side(self, track):
        if isinstance(self.zone,Gate) and not self.zone.spans(track.x,track.y):
            # A bypass around an endpoint breaks continuity between sides.
            track.inside=track.candidate=None
            track.streak=0
            return None
        return self.side(track.x,track.y)

    def booth_inset(self, mode):
        # Keep calibrated world coordinates and existing profiles unchanged.
        return .025 if mode == 'steady' and self.floor is None else .05

    def update_boxes(self,boxes,weak=(),mode='classic',inset=0):
        points=[footpoint(box,inset) for box in boxes]
        if mode=='classic':
            self.update(points)
        elif mode=='steady':
            import steady
            steady.update(self, boxes, points)
        else:
            import tracking
            if mode not in tracking.MODES:
                raise ValueError('Unknown tracker')
            tracking.update(self,boxes,points,weak,[footpoint(box,inset) for box in weak],mode)
        return points

    def update(self, points):
        """Match feet one-to-one using predicted distance. Age missing tracks."""
        self.events = []
        self.visible = [None]*len(points)
        pairs = []
        for i, t in enumerate(self.tracks):
            dt = t.missed + 1
            for j, (x, y) in enumerate(points):
                distance = hypot(x-t.x-t.vx*dt, y-t.y-t.vy*dt)
                if distance <= self.radius:
                    pairs.append((distance + 5*t.missed, i, j))
        used, assigned = set(), set()
        for _, i, j in sorted(pairs):
            if i in used or j in assigned:
                continue
            used.add(i)
            assigned.add(j)
            t = self.tracks[i]
            self.visible[j] = t
            x, y = points[j]
            dt = t.missed + 1
            t.vx = (t.vx + (x-t.x)/dt)/2
            t.vy = (t.vy + (y-t.y)/dt)/2
            t.x, t.y, t.missed = x, y, 0
            event = t.observe(self.observed_side(t))
            if event is not None:
                self.events.append((event, x, y))
            if event is True:
                self.entered += 1
            elif event is False:
                self.left += 1
        for i, t in enumerate(self.tracks):
            if i not in used:
                t.missed += 1
                t.streak = 0
        self.tracks = [t for t in self.tracks if t.missed <= self.max_missed]
        for j, point in enumerate(points):
            if j not in assigned:
                t = Track(*point)
                t.observe(self.side(*point))
                self.tracks.append(t)
                self.visible[j] = t


def cross(a, b, p):
    return (b[0]-a[0])*(p[1]-a[1]) - (b[1]-a[1])*(p[0]-a[0])


def intersects(a,b,c,d):
    for k in (0,1):
        if max(min(a[k],b[k]), min(c[k],d[k])) > min(max(a[k],b[k]), max(c[k],d[k])):
            return False
    return cross(a,b,c)*cross(a,b,d) <= 0 and cross(c,d,a)*cross(c,d,b) <= 0


@dataclass(frozen=True)
class Polygon:
    vertices: tuple
    margin: int = 6

    @property
    def edges(self):
        return tuple(zip(self.vertices,self.vertices[1:]+self.vertices[:1]))

    def __post_init__(self):
        v = self.vertices
        if not 3 <= len(v) <= 64 or len(set(v)) != len(v) or self.margin < 0:
            raise ValueError('Choose 3 to 64 different corners')
        edges = self.edges
        if abs(sum(cross((0,0),a,b) for a,b in edges)) < 800:
            raise ValueError('Draw a larger polygon')
        for i,(a,b) in enumerate(edges):
            if cross(v[i-1],a,b)==0:
                raise ValueError('Remove straight or folded corners')
            for j,(c,d) in enumerate(edges[:i]):
                if j != i-1 and not (j==0 and i==len(v)-1) and intersects(a,b,c,d):
                    raise ValueError('Edges must not cross')

    def side(self,x,y,margin=None):
        inside = False
        if margin is None:
            margin = self.margin
        for (ax,ay),(bx,by) in self.edges:
            dx,dy = bx-ax, by-ay
            u = max(0,min(1,((x-ax)*dx+(y-ay)*dy)/(dx*dx+dy*dy)))
            if hypot(x-ax-u*dx,y-ay-u*dy) <= margin:
                return None
            if (ay>y) != (by>y) and x < ax+(y-ay)*dx/dy:
                inside = not inside
        return inside

    def depth(self,x,y):
        """Signed distance to the nearest edge. Positive is inside."""
        inside = False
        nearest = float('inf')
        for (ax,ay),(bx,by) in self.edges:
            dx,dy = bx-ax, by-ay
            u = max(0,min(1,((x-ax)*dx+(y-ay)*dy)/(dx*dx+dy*dy)))
            nearest = min(nearest,hypot(x-ax-u*dx,y-ay-u*dy))
            if (ay>y) != (by>y) and x < ax+(y-ay)*dx/dy:
                inside = not inside
        return nearest if inside else -nearest


def encode_zone(zone,width,height):
    from dataclasses import astuple
    if isinstance(zone,Gate):
        return [width,height,'gate',zone.a,zone.b,zone.margin]
    if isinstance(zone,Polygon):
        return [width,height,'polygon',zone.vertices,zone.margin]
    return [width,height,*astuple(zone)]


def decode_zone(data,width,height):
    w,h,*edges=data
    if (w,h)!=(width,height):
        raise ValueError('Saved area resolution changed. Reset the area first.')
    if edges[0]=='gate':
        return Gate(tuple(edges[1]),tuple(edges[2]),edges[3])
    if edges[0]=='polygon':
        return Polygon(tuple(tuple(p) for p in edges[1]), edges[2])
    return Zone(*edges)


@dataclass(frozen=True)
class Gate:
    """Directed doorway segment. Positive cross product is the inside."""
    a: tuple
    b: tuple
    margin: int = 6

    def __post_init__(self):
        if hypot(self.a[0]-self.b[0],self.a[1]-self.b[1])<20 or self.margin<0:
            raise ValueError('Invalid doorway segment')

    @classmethod
    def opening(cls,marks):
        if len(marks)!=3:
            raise ValueError('Click both ends and a point inside the booth')
        a,b,inside=marks
        gate=cls(a,b)
        if abs(cross(a,b,inside))<=gate.margin*hypot(b[0]-a[0],b[1]-a[1]):
            raise ValueError('Pick a point farther inside the booth')
        return gate if cross(a,b,inside)>0 else cls(b,a)

    def spans(self,x,y):
        dx,dy=self.b[0]-self.a[0],self.b[1]-self.a[1]
        return 0 <= (x-self.a[0])*dx+(y-self.a[1])*dy <= dx*dx+dy*dy

    def side(self,x,y):
        length=hypot(self.b[0]-self.a[0],self.b[1]-self.a[1])
        distance=cross(self.a,self.b,(x,y))/length
        if not self.spans(x,y) or abs(distance)<=self.margin:
            return None
        return distance>0


def footpoint(box, inset=0):
    l,t,r,b=box
    if not 0<=inset<=.2:
        raise ValueError('Foot inset must be between 0 and 0.2')
    return ((l+r)//2,b-round((b-t)*inset))


def configured_counter(zone, booth=False, crowd=False):
    if booth and isinstance(zone, Polygon):
        return Counter(Polygon(zone.vertices,4),radius=45,max_missed=12 if crowd else 8)
    return Counter(zone)
