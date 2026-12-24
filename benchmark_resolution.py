"""Camera-free tests of the production detail modes on existing licensed inputs."""
import csv
import hashlib
import time
from collections import Counter
from pathlib import Path

import benchmark_excon as bench
from counter import configured_counter
import detector
from verify_overhead import CASES

MODES=('standard','detail','native')
ROOT=Path(__file__).resolve().parent


def control():
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    if OptInChecker().check(False).name!='DECLINED':
        raise RuntimeError('Telemetry must be declined')


def stills(detect):
    import cv2 as cv
    for line in (ROOT/'tests/overhead.sha256').read_text().splitlines():
        digest,name=line.split()
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest
    for n,(x,y,r,b),expected in CASES[:3]:
        image=cv.imread(str(ROOT/f'tests/overhead-{n}.jpg'))
        top=image.shape[0]-2160 if b>2160 else 0
        frame=image[top:top+2160,:]
        assert frame.shape==(2160,3840,3)
        view=cv.resize(frame,(960,540))
        for mode in MODES:
            start=time.monotonic()
            boxes,_=detector.analyse(detect,frame,view,mode,overlap=True,tracker='steady')
            elapsed=time.monotonic()-start
            selected=[(4*a,4*c+top,4*d,4*e+top) for a,c,d,e in boxes
                      if x<=(a+d)*2<r and y<=4*e+top<b]
            print(n,mode,f'{elapsed*1000:.1f} ms',len(boxes),'in field',len(selected),'expected',expected,selected,flush=True)


def full_size(window):
    import cv2 as cv
    import numpy as np
    cap=cv.VideoCapture(str(bench.MEDIA/f"ex{window['clip']}.webm"),cv.CAP_FFMPEG)
    try:
        assert cap.get(cv.CAP_PROP_FPS)==bench.FPS
        for _ in range(window['start']):
            assert cap.grab()
        # Preserve original context resampling. Register the source independently
        # at its own pixel centres for additional detector passes.
        up=np.array([[2.,0,.5],[0,2.,.5],[0,0,1.]])
        down=np.linalg.inv(up)
        for f,m in enumerate(bench.transforms(window),window['start']):
            ok,frame=cap.read()
            assert ok and frame.shape==(1080,1920,3)
            assert abs(cap.get(cv.CAP_PROP_POS_MSEC)-1000*f/bench.FPS)<1
            mat=np.array(m).reshape(3,3)
            yield f,cv.warpPerspective(frame,up@mat@down,(1920,1080)),cv.warpPerspective(
                cv.resize(frame,(960,540)),mat,(960,540))
    finally:
        cap.release()


def score(w,refs,pred,mode,writer):
    result=Counter()
    for direction in bench.DIRECTIONS:
        ref=[int(r['frame']) for r in refs if r['zone']==w['name'] and r['direction']==direction]
        events=[f for f,d in pred if d==direction]
        for a,b,outcome in bench.compare(ref,events,24):
            result[outcome]+=1
            if b is not None:
                result[direction]+=1
            def secs(f):
                return '' if f is None else f'{f/30:.3f}'
            writer.writerow([w['name'],mode,direction,a,secs(a),b,secs(b),outcome])
    return result


def run(detect,modes):
    windows,refs=bench.inputs()
    bench.verify(media=True)
    with (bench.BENCH/'tracker-predictions.csv').open() as f:
        previous=[r for r in csv.DictReader(f) if r['variant']=='steady' and r['mode']=='full']
    for mode in modes:
        total=Counter()
        with (bench.BENCH/f'resolution-{mode}.csv').open('w',newline='') as output:
            log=csv.writer(output)
            log.writerow(['zone','mode','direction','visual_frame','visual_s','model_frame','model_s','result'])
            for w in windows:
                counter=configured_counter(bench.geometry(w),True,True)
                pred=[]
                secs=0
                for f,frame,view in full_size(w):
                    start=time.monotonic()
                    boxes,weak=detector.analyse(detect,frame,view,mode,overlap=True,tracker='steady')
                    counter.update_boxes(boxes,weak,'steady',counter.booth_inset('steady'))
                    secs+=time.monotonic()-start
                    pred.extend((f,'enter' if inside else 'leave') for inside,_,_ in counter.events)
                if mode=='standard':
                    assert pred==[(int(r['frame']),r['direction']) for r in previous if r['zone']==w['name']]
                result=score(w,refs,pred,mode,log)
                output.flush()
                print(mode,w['name'],dict(result),round((w['stop']-w['start'])/secs,1),'processing fps',flush=True)
                total.update(result)
        print(mode,'total',dict(total),flush=True)


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('modes',nargs='+',choices=(*MODES,'stills'))
    modes=parser.parse_args().modes
    control()
    detect=detector.load()
    if 'stills' in modes:
        stills(detect)
    run(detect,[m for m in modes if m!='stills'])
    control()
