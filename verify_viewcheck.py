"""Restart real file workers on the same view and on a shifted one. No camera hardware.

A camera moved while the app was closed must be noticed at the next start.
"""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from fleet import Fleet
from verify_three import Preview
from verify_workers import wait

SIZE=(960,540)
SHIFT={1:0,2:60}


def clips(folder):
    """Two cameras in one furnished scene. The second start sees camera 2 pushed 60 pixels."""
    import cv2 as cv
    import numpy as np
    rng=np.random.default_rng(7)
    scene=np.full((700,1200,3),170,np.uint8)
    for _ in range(170):
        x,y=int(rng.integers(0,1150)),int(rng.integers(0,650))
        w,h=(int(n) for n in rng.integers(18,120,2))
        cv.rectangle(scene,(x,y),(x+w,y+h),tuple(int(c) for c in rng.integers(20,235,3)),-1)
    for start in (0,1):
        for i,push in SHIFT.items():
            path=folder/f'start-{start}-camera-{i}.avi'
            out=cv.VideoWriter(str(path),cv.VideoWriter_fourcc(*'MJPG'),12,SIZE)
            assert out.isOpened()
            left=80+(i-1)*40+push*start
            for n in range(480):
                noise=rng.integers(0,7,(SIZE[1],SIZE[0],1),np.uint8)
                out.write(cv.add(scene[60:60+SIZE[1],left:left+SIZE[0]],np.repeat(noise,3,2)))
            out.release()


def main():
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    assert OptInChecker().check(False).name=='DECLINED'
    os.environ['PEOPLE_COUNTER_WINDOWS_DESKTOP']='1'
    with TemporaryDirectory(dir='.') as temp:
        folder=Path(temp).resolve()
        clips(folder)
        db=folder/'views.db'
        def open_with(start):
            f=Fleet(db,dict(feeds=[dict(id=i,name=f'File {i}',source=str(folder/f'start-{start}-camera-{i}.avi'),
                                        booth=True,crowd=True) for i in SHIFT]),True)
            f.display=Preview()
            return f
        view=lambda f,i:((f.running.get(i) or {}).get('quality') or {}).get('view')
        f=open_with(0)
        try:
            for i in SHIFT:
                f.views.redrawn(i)
                f.start(i)
            wait(f,lambda:set(f.views.saved)==set(SHIFT))
        finally:
            f.close()
        print('First start: both views saved.',flush=True)
        f=open_with(0)
        try:
            for i in SHIFT:
                f.start(i)
            wait(f,lambda:all(view(f,i)=='same' for i in SHIFT))
            assert not any(f.running[i]['quality']['moved'] for i in SHIFT)
        finally:
            f.close()
        print('Restart in the same place: both accepted.',flush=True)
        f=open_with(1)
        try:
            for i in SHIFT:
                f.start(i)
            wait(f,lambda:view(f,1)=='same' and view(f,2)=='moved')
            assert f.running[2]['quality']['moved'] and not f.running[1]['quality']['moved']
            print('Restart after camera 2 was pushed: only camera 2 is named as moved.',flush=True)
            f.health.save(dict(action='accept-view',camera=2))
            assert not f.running[2]['quality']['moved']
            wait(f,lambda:2 in f.views.saved and not f.running[2]['quality']['moved'])
            assert 2 not in f.health.shifted
        finally:
            f.close()
        f=open_with(1)
        try:
            f.start(2)
            wait(f,lambda:view(f,2)=='same')
        finally:
            f.close()
        print('Use this view: camera 2 is accepted in its new place, also after a restart.',flush=True)


if __name__=='__main__':
    main()
