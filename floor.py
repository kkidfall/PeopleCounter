"""Planar calibration from four corresponding marks. All world distances in cm."""
from math import hypot,isfinite
from counter import Polygon,cross


def number(v):
    return type(v) in (float,int) and abs(v)<=100000 and isfinite(v)


def points(seq):
    if not isinstance(seq,(list,tuple)) or not all(
            isinstance(p,(list,tuple)) and len(p)==2 and all(number(x) for x in p) for p in seq):
        raise ValueError('Expected finite coordinate pairs')
    return tuple(map(tuple,seq))


def convex(quad):
    if len(quad)!=4:
        raise ValueError('Provide four corresponding floor marks')
    turns=[cross(quad[i-2],quad[i-1],quad[i]) for i in range(4)]
    if not (min(turns)>25 or max(turns)<-25):
        raise ValueError('Choose well-separated corners in cyclic order')


def transform(src,dst):
    """Fit eight projective coefficients by pivoted elimination around the first mark."""
    rows=[]
    ox,oy=src[0]
    for (px,py),(u,v) in zip(src,dst):
        x,y=px-ox,py-oy
        rows.extend([[x,y,1,0,0,0,-u*x,-u*y,u],[0,0,0,x,y,1,-v*x,-v*y,v]])
    for col in range(8):
        i=max(range(col,8),key=lambda i:abs(rows[i][col]))
        rows[col],rows[i]=rows[i],rows[col]
        pivot=rows[col][col]
        if abs(pivot)<1e-9:
            raise ValueError('Singular calibration')
        rows[col]=[v/pivot for v in rows[col]]
        for j in range(8):
            if j!=col:
                scale=rows[j][col]
                rows[j]=[a-scale*b for a,b in zip(rows[j],rows[col])]
    a,b,c,d,e,f,g,h=[row[-1] for row in rows]

    def apply(px,py):
        x,y=px-ox,py-oy
        denom=g*x+h*y+1
        if denom<=1e-6:
            return None
        return (a*x+b*y+c)/denom,(d*x+e*y+f)/denom

    for src_point,target in zip(src,dst):
        mapped=apply(*src_point)
        if mapped is None or hypot(mapped[0]-target[0],mapped[1]-target[1])>.001:
            raise ValueError('Unstable floor calibration')
    return apply


class Floor:
    def __init__(self,spec):
        if not isinstance(spec,dict) or not {'size','image','cm','boundary_cm'}<=spec.keys():
            raise ValueError('Missing floor calibration fields')
        dims=spec['size']
        if not isinstance(dims,(list,tuple)) or len(dims)!=2 or not all(type(v)==int and v>0 for v in dims):
            raise ValueError('Specify preview width and height')
        self.size=tuple(dims)
        self.image=points(spec['image'])
        self.cm=points(spec['cm'])
        convex(self.image)
        convex(self.cm)
        self.project=transform(self.image,self.cm)
        self.reverse=transform(self.cm,self.image)
        margin=spec.get('margin_cm',8)
        if not number(margin) or not 0<=margin<=100:
            raise ValueError('Invalid floor margin')
        self.boundary=Polygon(points(spec['boundary_cm']),margin)
        projected=[self.reverse(*p) for p in self.boundary.vertices]
        for p in [*self.image,*projected]:
            if p is None or not (0<=round(p[0])<dims[0] and 0<=round(p[1])<dims[1]):
                raise ValueError('Floor marks and whole boundary must be in view')
        self.preview=Polygon(tuple((round(x),round(y)) for x,y in projected),0)

    def side(self,x,y):
        mapped=self.project(x,y)
        return None if mapped is None else self.boundary.side(*mapped)

    def check_size(self,dims):
        if self.size!=tuple(dims):
            raise ValueError('Recalibrate after changing camera resolution')

    def nearest(self,point):
        x,y=point
        def nearest_on(edge):
            (a,b),(c,d)=edge
            u,v=c-a,d-b
            k=max(0,min(1,((x-a)*u+(y-b)*v)/(u*u+v*v)))
            return a+k*u,b+k*v
        return min(map(nearest_on,self.boundary.edges),key=lambda p:hypot(p[0]-x,p[1]-y))
