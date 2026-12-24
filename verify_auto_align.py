"""Exercise both local workers and the real markerless workflow with artificial file inputs."""
import os
from pathlib import Path
import tempfile
from math import dist
import runpy
import sys

from auto_align import UNIT
from floor import transform
from fleet import Fleet
from verify_workers import wait


class Preview:
    def __init__(self):
        self.active=set()

    def push(self,slot,run,jpeg,labels=()):
        if jpeg and any(v.get('name')=='Shared overlap' for v in labels):
            self.active.add(slot)


def test_files():
    import cv2 as cv
    os.environ['PEOPLE_COUNTER_WINDOWS_DESKTOP']='1'
    views=runpy.run_path('tests/test_auto_align.py')['views']
    a,b,H=views()
    with tempfile.TemporaryDirectory(dir='.') as work:
        feeds=[]
        for i,frame in enumerate((a,b),1):
            path=Path(work).resolve()/f'{i}.avi'
            writer=cv.VideoWriter(str(path),cv.VideoWriter_fourcc(*'MJPG'),10,(960,540))
            assert writer.isOpened()
            for _ in range(120):
                writer.write(frame)
            writer.release()
            feeds.append(dict(id=i,source=str(path),name='View '+str(i),booth=True,crowd=True,tracker='steady'))
        db=Path(work)/'history.db'
        f=Fleet(db,{'feeds':feeds},True)
        f.display=Preview()
        try:
            runs=[f.start(i) for i in (1,2)]
            w=f.alignment
            wait(f,lambda:len(w.state()['choices'])==2)
            w.apply(dict(action='begin',revision=w.revision,ids=[1,2],runs=runs,automatic=True))
            wait(f,lambda:w.fit or w.warning)
            assert w.fit,w.warning
            views=w.draft['views']
            print('Two synthetic feeds, automatic proposal',w.fit,[v['marks'] for v in views])
            point=transform(UNIT,views[0]['marks'])(.5,.5)
            f.edit_spot(1,runs[0],('mouse',[point[0]/959,point[1]/539]*2))
            wait(f,lambda:w.hints[0].startswith('Check the same'))
            u,v,z=H@[*point,1]
            error=dist(transform(UNIT,views[1]['marks'])(.5,.5),(u/z,v/z))
            print('Held-out center error',round(error,2),'px')
            assert error<2
            w.apply(dict(action='apply',revision=w.revision,confirmed=True))
            wait(f,lambda:len(f.display.active)==2)
            print('Shared outline activated in both workers')
        finally:
            f.close()
        restored=Fleet(db,{'feeds':feeds},True)
        try:
            assert restored.alignment.layout['relative']
            print('Restored shared patch from disk')
        finally:
            restored.close()


def test_caviar():
    from benchmark_pairs import WINDOWS
    from benchmark_videos import verify_video
    from auto_align import features,stable,suggest
    import cv2 as cv
    import detector
    detect=detector.load()
    for clip,(start,_,offset) in WINDOWS.items():
        samples=[]
        for i in (0,1):
            cap=cv.VideoCapture(str(verify_video(clip+('cor' if i else ''))),cv.CAP_FFMPEG)
            try:
                for _ in range(start-i*offset):
                    assert cap.grab()
                scans=[]
                for j in range(16):
                    ok,raw=cap.read()
                    assert ok
                    if j in (0,15):
                        img=cv.resize(raw,(720,540))
                        boxes,weak=detector.analyse(detect,raw,img,'standard',None,False,'steady')
                        scans.append(features(cv,img,[*boxes,*weak]))
                samples.append(stable(cv,*scans))
            finally:
                cap.release()
        try:
            marks,fit=suggest(*samples,[(720,540)]*2)
            print(clip,'Review manually',marks,fit)
        except ValueError as error:
            print(clip,'Abstained',error)


def test_excon():
    # Single-camera control only. Compare overlapping crops with a known warp.
    import cv2 as cv
    import numpy as np
    import detector
    from auto_align import features,stable,suggest
    from benchmark_excon import verify,inputs,aligned
    verify(media=True)
    detect=detector.load()
    for window in inputs()[0]:
        samples=[[],[]]
        source=np.float32([[240,0],[959,0],[959,539],[240,539]])
        dest=np.float32([[20,20],[925,5],[950,520],[30,490]])
        H=cv.getPerspectiveTransform(source,dest)
        frames=aligned(window)
        try:
            for n,(_,view) in enumerate(frames):
                if n not in (0,17):
                    continue
                for i,img in enumerate((cv.resize(view[:,:720],(960,540)),cv.warpPerspective(view,H,(960,540)))):
                    strong,weak=detector.analyse(detect,img,img,'standard',None,False,'steady')
                    samples[i].append(features(cv,img,[*strong,*weak]))
                if n==17:
                    break
        finally:
            frames.close()
        try:
            (a,b),fit=suggest(*[stable(cv,*s) for s in samples],[(960,540)]*2)
            check=[]
            for u in (.2,.5,.8):
                for v in (.2,.5,.8):
                    x,y=transform(UNIT,a)(u,v)
                    j,k,z=H@[(x+.5)*.75-.5,y,1]
                    check.append(dist(transform(UNIT,b)(u,v),(j/z,k/z)))
            print(window['name'],fit,'max 9-point error',round(max(check),2),'px')
        except ValueError as error:
            print(window['name'],'Abstained',error)


if __name__=='__main__':
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    assert OptInChecker().check(False).name=='DECLINED'
    test_files()
    if '--caviar' in sys.argv:
        test_caviar()
    if '--excon' in sys.argv:
        test_excon()
