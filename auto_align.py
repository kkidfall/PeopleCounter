"""One-shot local overlap proposals. No frames or feature vectors go to the dashboard."""
from math import hypot
from floor import convex, transform

UNIT=((0,0),(1,0),(1,1),(0,1))


def check_marks(marks):
    try:
        convex(marks)
        for i,(x,y) in enumerate(marks):
            a,b=marks[i-1]
            c,d=marks[(i+1)%4]
            if abs((x-a)*(d-b)-(y-b)*(c-a)) < 18*hypot(c-a,d-b):
                return 'Spread the points further apart or use a less shallow view.'
        transform(UNIT,marks)
    except ValueError:
        return 'Check the order. A, B, C and D must go around the outline.'
    return ''


def features(cv,view,boxes):
    """Compact natural features from the unannotated preview, excluding detected people."""
    import numpy as np
    gray=cv.cvtColor(view,cv.COLOR_BGR2GRAY)
    mask=np.full(gray.shape,255,np.uint8)
    mask[:gray.shape[0]//5]=0
    for l,t,r,b in boxes:
        cv.rectangle(mask,(int(l)-14,int(t)-14),(int(r)+14,int(b)+14),0,-1)
    key,desc=cv.SIFT_create(nfeatures=1400,contrastThreshold=.023).detectAndCompute(gray,mask)
    if desc is None:
        return np.empty((0,2),np.float32),np.empty((0,128),np.uint8)
    return np.float32([p.pt for p in key]),desc.astype(np.uint8)


def stable(cv,first,second):
    """Keep only features still at the same location in a later sample."""
    import numpy as np
    xy,desc=first
    if not len(xy) or not len(second[0]):
        return xy[:0],desc[:0]
    matches=cv.BFMatcher(cv.NORM_L2,crossCheck=True).match(desc,second[1])
    indices=[m.queryIdx for m in matches if m.distance<200 and
             np.linalg.norm(xy[m.queryIdx]-second[0][m.trainIdx])<2.5]
    return xy[indices],desc[indices]


def suggest(first,second,sizes):
    """Fit a plane only where there is distributed, mutual evidence in both views."""
    import cv2 as cv
    import numpy as np
    sparse='Too few stable details in common. Clear the floor or mark a shared patch manually.'
    weak='No reliable overlap found. Try a clearer view or mark a shared patch manually.'
    if min(len(first[0]),len(second[0]))<16:
        raise ValueError(sparse)
    def pairs(a,b):
        return {(m.queryIdx,m.trainIdx) for m,n in cv.BFMatcher(cv.NORM_L2).knnMatch(a,b,k=2)
                if m.distance<.74*n.distance}
    mutual=pairs(first[1],second[1]) & {(j,i) for i,j in pairs(second[1],first[1])}
    # Multiple orientations of the same keypoint must not inflate support.
    seen=set()
    rows=[]
    for i,j in sorted(mutual):
        p,q=first[0][i],second[0][j]
        cells={(k,int(x//8),int(y//8)) for k,(x,y) in enumerate((p,q))}
        if not cells & seen:
            seen.update(cells)
            rows.append((p,q))
    if len(rows)<16:
        raise ValueError(sparse)
    src,dst=np.float32(rows).transpose(1,0,2).copy()
    H,status=cv.findHomography(src,dst,cv.RANSAC,3.0,maxIters=3000,confidence=.999)
    if H is None or not np.isfinite(H).all() or np.linalg.cond(H)>1e8:
        raise ValueError(weak)
    def warp(points,matrix):
        return cv.perspectiveTransform(points.reshape(-1,1,2),matrix).reshape(-1,2)
    err=np.maximum(np.linalg.norm(warp(src,H)-dst,axis=1),
                   np.linalg.norm(warp(dst,np.linalg.inv(H))-src,axis=1))
    good=(status.ravel()>0)&(err<=3)
    count=int(good.sum())
    if count<14 or count<len(rows)*.55 or np.median(err[good])>1.6:
        raise ValueError(weak)
    result=outline(src[good],dst[good],H,sizes)
    return result,dict(matches=count,error=round(float(np.median(err[good])),2))


def outline(a,b,H,sizes):
    import cv2 as cv
    import numpy as np
    weak='The matched floor is too narrow or distorted. Mark a wider shared patch.'
    # Stay inside the support of the fit. Extrapolating to the image edges
    # would project unseen floor and can cross the perspective horizon.
    for cloud,(w,h) in zip((a,b),sizes):
        if cv.contourArea(cv.convexHull(cloud))<.045*w*h:
            raise ValueError('The matching patch is too small. Include more shared floor or mark it manually.')
    hull=cv.convexHull(a,clockwise=False).reshape(-1,2)
    # Reduce the convex hull by discarding the corner with least area loss.
    while len(hull)>4:
        x,y=(np.roll(hull,1,axis=0)-hull).T
        u,v=(np.roll(hull,-1,axis=0)-hull).T
        hull=np.delete(hull,int(np.argmin(abs(x*v-y*u))),axis=0)
    if len(hull)!=4:
        raise ValueError(weak)
    primary=.92*hull+.08*hull.mean(axis=0)
    primary=np.roll(primary,-int(np.argmin(primary.sum(axis=1))),axis=0)
    z=primary@H[2,:2]+H[2,2]
    if not (np.all(z>0) or np.all(z<0)) or np.max(abs(z))>5*np.min(abs(z)):
        raise ValueError(weak)
    result=[]
    for poly,cloud,(w,h) in zip((primary,cv.perspectiveTransform(primary[None],H)[0]),(a,b),sizes):
        marks=[(round(float(x)),round(float(y))) for x,y in poly]
        if (check_marks(marks) or cv.contourArea(poly)<.03*w*h or
                any(not (6<=x<w-6 and 6<=y<h-6) for x,y in marks)):
            raise ValueError(weak)
        # Each proposed corner must have local support beyond an isolated match.
        if any(np.count_nonzero(np.linalg.norm(cloud-p,axis=1)<.18*max(w,h))<2 for p in poly):
            raise ValueError(weak)
        result.append(marks)
    return result
