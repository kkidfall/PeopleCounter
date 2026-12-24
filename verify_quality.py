"""Controlled resolution comparison. Only licensed local inputs. No camera or web access."""
from pathlib import Path
import csv
import hashlib
import tempfile
import time
import json
from collections import Counter
import detector
import benchmark_resolution as bench
from benchmark_excon import BENCH
from fleet import Fleet
from verify_workers import wait


def image(index):
    import cv2 as cv
    name=f'tests/overhead-{index}.jpg'
    data=(bench.ROOT/name).read_bytes()
    assert hashlib.sha256(data).hexdigest()+'  '+name in (bench.ROOT/'tests/overhead.sha256').read_text()
    return cv.imread(str(bench.ROOT/name))


def targets():
    """Same single pedestrian repeated as three non-overlapping targets at each scale."""
    import cv2 as cv
    import numpy as np
    # Unaltered public reference photo, single visible walker. Box used to locate
    # the subject within the source patch comes from the recorded positive control.
    patch=image(7)[240:670,568:880]
    frame=np.zeros((2160,3840,3),np.uint8)
    ref=[]
    for n,height in enumerate((240,160,96,64)):
        ratio=height/316
        tile=cv.resize(patch,(round(312*ratio),round(430*ratio)),interpolation=cv.INTER_AREA)
        h,w=tile.shape[:2]
        cx,cy=[(1020,430),(2620,860),(1440,1510),(3220,1860)][n]
        for k in (-1,0,1):
            x,y=cx+k*w-w//2,cy-h//2
            frame[y:y+h,x:x+w]=tile
            ref.append((height,x+51*ratio,y+50*ratio,x+252*ratio,y+366*ratio))
    return frame,ref


def match(ref,boxes):
    candidates=[]
    for j,(a,b,c,d) in enumerate(boxes):
        for i,(_,x,y,u,v) in enumerate(ref):
            area=max(0,min(c,u)-max(a,x))*max(0,min(d,v)-max(b,y))
            iou=area/((c-a)*(d-b)+(u-x)*(v-y)-area)
            if iou>=.5:
                candidates.append((-iou,i,j))
    used,found=set(),set()
    for _,i,j in sorted(candidates):
        if i not in found and j not in used:
            found.add(i)
            used.add(j)
    return Counter(ref[i][0] for i in found),len(boxes)-len(used)


def compare(detect):
    import cv2 as cv
    full,ref=targets()
    results=[]
    for size in (1920,3840):
        frame=full if size==3840 else cv.resize(full,(1920,1080),interpolation=cv.INTER_AREA)
        view=cv.resize(frame,(960,540))
        for mode in bench.MODES:
            before=time.monotonic()
            boxes,_=detector.analyse(detect,frame,view,mode,overlap=True,tracker='steady')
            elapsed=time.monotonic()-before
            counts,extra=match(ref,[tuple(4*z for z in box) for box in boxes])
            row=[size,mode,*[counts[h] for h in (240,160,96,64)],sum(counts.values()),extra,round(elapsed*1000)]
            print(row,flush=True)
            results.append(row)
    with (BENCH/'resolution-targets.csv').open('w',newline='') as f:
        log=csv.writer(f)
        log.writerow(['width','mode','h240','h160','h96','h64','matched','extra','milliseconds'])
        log.writerows(results)


def verify_workers():
    import cv2 as cv
    # Exercise two real worker processes using UHD MJPEG with a stationary test
    # pattern. This checks decoding, statistics, timing and IPC, not live USB.
    frame,_=targets()
    with tempfile.TemporaryDirectory(dir='.') as tmp:
        root=Path(tmp).resolve()
        feeds=[]
        for i,mode in enumerate(('detail','native'),1):
            path=root/f'uhd-{i}.avi'
            writer=cv.VideoWriter(str(path),cv.VideoWriter_fourcc(*'MJPG'),6,(3840,2160))
            assert writer.isOpened()
            for _ in range(12):
                writer.write(frame)
            writer.release()
            feeds.append(dict(id=i,name=f'UHD {i}',source=str(path),analysis=mode,
                         booth=True,crowd=True,tracker='steady',overlap=True))
        f=Fleet(root/'test.sqlite3',dict(feeds=feeds))
        try:
            f.start(1)
            f.start(2)
            seen={}
            def ready():
                for i in list(f.running):
                    info=f.quality.state(i)['actual']
                    if info and info['fps'] is not None:
                        seen[i]=info
                return len(seen)==2 or not f.running
            wait(f,ready,timeout=50)
            print('Two UHD workers',seen,flush=True)
            assert set(seen)=={1,2}
            for item in seen.values():
                assert (item['width'],item['height'])==(3840,2160)
            wait(f,lambda:not f.running,timeout=60)
            for i in (1,2):
                record=f.state(i)['history'][0]
                assert record['result']=='Finished' and record['entered']==record['departed']==0,record
        finally:
            f.close()


if __name__=='__main__':
    bench.control()
    compare(detector.load())
    verify_workers()
    bench.control()
    print('Completed offline quality checks')
