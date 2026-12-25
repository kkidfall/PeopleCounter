"""Load only the documented Open Model Zoo FP16 files."""
import hashlib
from pathlib import Path

MODEL = Path(__file__).resolve().parent / 'models' / 'person-detection-retail-0013'
DIGESTS = {
    '.xml': '99ad3d4580a0123bef05ff77b6f46ccec16de974d1f5699fb94cd842e3242c6aa641f4977f9a5bb2f0fab42fe51cbb63',
    '.bin': 'a67422e3b5ec76057651d2a0237eab862de00e968c7eef1e5f333849ae64f91900bcd30a23e1b7dbaa07313e358759b9',
}


def verify():
    for extension, expected in DIGESTS.items():
        path = MODEL.with_suffix(extension)
        if not path.is_file() or hashlib.sha384(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f'Missing or incorrect FP16 model file: {path}. See README.md')


def boxes(rows, width, height, minimum=.55, maximum=None):
    for index, label, score, x1, y1, x2, y2 in rows:
        if index < 0:
            break
        if label != 1 or score < minimum or (maximum is not None and score >= maximum):
            continue
        left, top = max(0, int(x1*width)), max(0, int(y1*height))
        right, bottom = min(width-1, int(x2*width)), min(height-1, int(y2*height))
        if left < right and top < bottom:
            yield left, top, right, bottom


def load(processor="CPU"):
    verify()
    import openvino as ov
    import cv2
    core=ov.Core()
    available=core.available_devices
    chosen='GPU' if processor in ('AUTO','GPU') and any(d.split('.')[0]=='GPU' for d in available) else 'CPU'
    try:
        net=core.compile_model(str(MODEL.with_suffix('.xml')),chosen)
    except RuntimeError:
        if chosen=='CPU':
            raise
        chosen='CPU'
        net=core.compile_model(str(MODEL.with_suffix('.xml')),chosen)

    def infer(frame):
        blob = cv2.dnn.blobFromImage(frame, size=(544, 320))
        rows = net([blob])[net.output(0)].reshape(-1, 7)
        return rows,frame.shape[1],frame.shape[0]

    def detect(frame):
        return list(boxes(*infer(frame)))

    def bands(frame):
        args=infer(frame)
        return list(boxes(*args)),list(boxes(*args,minimum=.15,maximum=.55))

    detect.bands=bands
    detect.processor=chosen
    detect.available=available

    return detect


if __name__ == '__main__':
    try:
        verify()
    except ValueError as error:
        raise SystemExit(str(error)) from None
    print('Both FP16 files verified')


def detect_region(detect, image, region=None, overlap=False):
    def run(view):
        primary=detect(view)
        return enhanced_boxes(detect,view,primary,'split') if overlap else primary

    if region is None:
        return run(image)
    x,y,r,b=region
    h,w=image.shape[:2]
    if not (0<=x<r<=w and 0<=y<b<=h):
        raise ValueError('Invalid detection region for the current preview size')
    return [(l+x,t+y,right+x,bottom+y)
            for l,t,right,bottom in run(image[y:b,x:r])]


def merge_views(primary, secondary):
    """Match boxes across passes once, retaining the original coordinates on ties."""
    candidates=[]
    for i,(l,t,r,b) in enumerate(primary):
        for j,(x,y,u,v) in enumerate(secondary):
            # Box bottoms are noisier than horizontal centres for walking people.
            distance=abs(l+r-x-u)/2 + .4*abs(b-v)
            if distance < .65*max(r-l,u-x) and max(l,x)<min(r,u) and max(t,y)<min(b,v):
                candidates.append((distance,i,j))
    used,matched=set(),set()
    for _,i,j in sorted(candidates):
        if i not in used and j not in matched:
            used.add(i)
            matched.add(j)
    return primary+[box for j,box in enumerate(secondary) if j not in matched]


def enhanced_boxes(detect,image,primary,method):
    import cv2
    if method in ('contrast','split'):
        equalize=cv2.createCLAHE(5,(8,8))
        view=cv2.merge([equalize.apply(x) for x in cv2.split(image)])
    elif method=='sharp':
        view=cv2.addWeighted(image,3,cv2.GaussianBlur(image,(0,0),5),-2,0)
    else:
        raise ValueError('Unknown enhancement')
    secondary=detect(view)
    combined=merge_views(primary,secondary)
    if method!='split':
        return combined
    return supported_splits(primary,secondary,combined[len(primary):])


def supported_splits(primary,secondary,extra):
    """Only add people that the second pass saw alongside another overlapping box."""
    def adjacent(box):
        l,t,r,b=box
        return any(box!=other and max(l,other[0])<min(r,other[2])
                   and max(t,other[1])<min(b,other[3]) for other in secondary)
    return primary+[box for box in extra if adjacent(box)]


def tracking_boxes(detect,image,region=None,overlap=False):
    """One primary inference, with optional contrast pass for strong detections."""
    weak=[]
    def run(view):
        primary,low=detect.bands(view)
        weak.extend(low)
        return enhanced_boxes(detect,view,primary,'split') if overlap else primary
    strong=detect_region(run,image,region)
    if region:
        x,y=region[:2]
        weak=[(l+x,t+y,r+x,b+y) for l,t,r,b in weak]
    return strong,weak


def axis_tiles(length, span):
    """Evenly cover an axis. Keep at least 25% overlap between adjacent tiles."""
    from math import ceil
    if span >= length:
        return [(0,length)]
    steps=ceil((length-span)/(.75*span))
    starts=[round(i*(length-span)/steps) for i in range(steps+1)]
    return [(a,a+span) for a in starts]


def tiles(width,height,analysis):
    """Source pixels, with exclusive right and bottom. Bound work above UHD."""
    if analysis=='detail':
        tw=max(544,round(width*.60))
        th=max(320,round(height*.65))
    elif analysis=='native':
        tw,th=544,320
        if width>4096 or height>4096 or width*height>4096*2304:
            raise ValueError('Native analysis supports up to 4096 × 2304 pixels.')
    else:
        raise ValueError('Unknown analysis mode')
    return [(l,t,r,b) for t,b in axis_tiles(height,th) for l,r in axis_tiles(width,tw)
            if (l,t,r,b)!=(0,0,width,height)]


def tile_boxes(detect,source,rect,target):
    """Ignore detections cut off by an internal seam. Keep true image edges."""
    h,w=source.shape[:2]
    l,t,r,b=rect
    x,y,u,v=target
    found=[]
    for left,top,right,bottom in detect(source[t:b,l:r]):
        # A partially visible torso can look like a second, shorter person.
        if ((l and left<=3) or (t and top<=3) or (r<w and right>=r-l-4)
                or (b<h and bottom>=b-t-4)):
            continue
        a=x+int((left+l)*(u-x)/w)
        c=x+int((right+l)*(u-x)/w)
        d=y+int((top+t)*(v-y)/h)
        e=y+int((bottom+t)*(v-y)/h)
        if a<c and d<e:
            found.append((a,d,c,e))
    return found


def analyse(detect,frame,view,analysis='standard',region=None,overlap=False,tracker='classic'):
    """Keep the context pass, then use source detail without changing tracking coordinates."""
    if tracker in ('bytetrack','hybrid'):
        strong,weak=tracking_boxes(detect,view,region,overlap)
    else:
        strong,weak=detect_region(detect,view,region,overlap),()
    if analysis=='standard':
        return strong,weak
    vh,vw=view.shape[:2]
    h,w=frame.shape[:2]
    target=region or (0,0,vw,vh)
    x,y,u,v=target
    source=frame[round(y*h/vh):round(v*h/vh),round(x*w/vw):round(u*w/vw)]
    sh,sw=source.shape[:2]
    for rect in tiles(sw,sh,analysis):
        extras=tile_boxes(detect,source,rect,target)
        if extras:
            strong=merge_views(strong,extras)
    if weak:
        weak=merge_views(strong,weak)[len(strong):]
    return strong,weak


def crowded_pass(detect,view,boxes):
    """One contextual rescan around a cluster of small bodies. Require neighbouring support."""
    h,w=view.shape[:2]
    candidates=[b for b in boxes if b[3]-b[1]<h*.37]
    if len(candidates)<2:
        return boxes
    def neighbours(b):
        l,t,r,y=b
        return [p for p in candidates if abs((p[0]+p[2]-l-r)/2)<y-t and abs(p[3]-y)<.55*(y-t)]
    cluster=max(map(neighbours,candidates),key=len)
    if len(cluster)<2:
        return boxes
    x=sum((b[0]+b[2])//2 for b in cluster)//len(cluster)
    y=sum((b[1]+b[3])//2 for b in cluster)//len(cluster)
    radius=max(110,max(b[3]-b[1] for b in cluster))
    crop=(max(0,x-radius*2),max(0,y-radius),min(w,x+radius*2),min(h,y+radius))
    extra=tile_boxes(detect,view,crop,(0,0,w,h))
    merged=merge_views(boxes,extra)
    return supported_splits(boxes,extra,merged[len(boxes):])
