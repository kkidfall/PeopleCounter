"""Local four-mark floor setup. Writes a new JSON configuration, never an image."""
import json
from pathlib import Path

from floor import Floor,number
from workers import check_source


def specification(size,corners,width,depth):
    if not all(number(v) and v>0 for v in (width,depth)):
        raise ValueError('Enter two positive dimensions in cm')
    world=[[0,0],[width,0],[width,depth],[0,depth]]
    spec=dict(size=list(size),image=list(corners),cm=world,boundary_cm=world,margin_cm=8)
    Floor(spec)
    return spec


def write_config(config,feed_id,spec,path):
    Floor(spec)
    updated=dict(config,feeds=[])
    for feed in config['feeds']:
        if feed['id']==feed_id:
            feed=dict(feed,booth=True,floor=spec)
            feed.pop('zone',None)
            feed.pop('reset_zone',None)
        updated['feeds'].append(feed)
    if sum(f['id']==feed_id for f in updated['feeds'])!=1:
        raise ValueError('Expected one matching feed')
    with Path(path).open('x',encoding='utf-8') as out:
        json.dump(updated,out,indent=2)
        out.write('\n')


def frame(cv,source):
    from app import W,H
    check_source(source)
    if type(source) is int:
        cap=cv.VideoCapture(source)
    elif Path(source).is_file():
        cap=cv.VideoCapture(source,cv.CAP_FFMPEG)
    else:
        raise ValueError('For calibration use a local file or local camera index')
    try:
        ok,img=cap.read()
        if not ok:
            raise ValueError('No calibration frame')
        h,w=img.shape[:2]
        scale=min(W/w,H/h)
        return cv.resize(img,(round(w*scale),round(h*scale)))
    finally:
        cap.release()


def run(path,args):
    import cv2 as cv
    key,width,depth,output=args
    key,width,depth=int(key),float(width),float(depth)
    config=json.loads(path.read_text(encoding='utf-8'))
    feeds=[f for f in config['feeds'] if f['id']==key]
    if len(feeds)!=1 or Path(output).exists():
        raise ValueError('Choose one configured camera and a new output filename')
    image=frame(cv,feeds[0]['source'])
    h,w=image.shape[:2]
    name='Floor calibration'
    corners=[]
    targets=[(0,0),(width,0),(width,depth),(0,depth)]
    message=''
    def click(event,x,y,flags,param):
        nonlocal message
        if event==cv.EVENT_LBUTTONDOWN and len(corners)<4 and 0<=x<w and 0<=y<h:
            corners.append([x,y])
            message=''
    cv.namedWindow(name,cv.WINDOW_AUTOSIZE)
    cv.setMouseCallback(name,click)
    try:
        while True:
            view=image.copy()
            for i,p in enumerate(corners):
                cv.circle(view,p,5,(30,190,250),-1)
                cv.putText(view,str(i+1),p,0,.65,(0,255,255),2)
                if i:
                    cv.line(view,corners[i-1],p,(60,250,150),2)
            if len(corners)==4:
                cv.line(view,corners[-1],corners[0],(60,250,150),2)
                prompt='Enter to write new feed file'
            else:
                x,y=targets[len(corners)]
                prompt=f'Click mark {len(corners)+1} at ({x:g}, {y:g}) cm'
            view=cv.copyMakeBorder(view,0,75,0,max(0,720-w),cv.BORDER_CONSTANT,value=(45,36,25))
            cv.putText(view,message or prompt,(10,h+26),0,.57,(190,250,190),1,cv.LINE_AA)
            cv.putText(view,'Backspace undo    Esc cancel    Use the same physical order on both cameras',
                       (10,h+57),0,.5,(235,235,235),1,cv.LINE_AA)
            cv.imshow(name,view)
            k=cv.waitKey(50)&255
            if k in (27,113) or cv.getWindowProperty(name,cv.WND_PROP_VISIBLE)<1:
                return
            if k in (8,127) and corners:
                corners.pop()
                message=''
            elif k in (10,13) and len(corners)==4:
                try:
                    spec=specification((w,h),corners,width,depth)
                except ValueError as exc:
                    message=str(exc)
                    continue
                write_config(config,key,spec,output)
                print('Saved',output)
                return
    finally:
        cv.destroyAllWindows()
