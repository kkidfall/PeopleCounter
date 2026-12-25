"""Offline CAVIAR map replay, two independent angles on the same source clock."""
import argparse
from collections import Counter
import csv
import json

from benchmark_pairs import CHECK, WINDOWS, PLANE, IMAGES
from benchmark_videos import annotations, verify_video, BENCH, FPS, match
from counter import Polygon
from health import foot_samples
from overlap_scores import clusters
from venue import Map, fit
from visits import Visits, OverlapRecovery

CACHE=BENCH.parent/'.local/map-pairs.json'
STEP=3
CASES={'front':(1,), 'corridor':(2,), 'both':(1,2)}


def windows():
    for row in annotations(True):
        clip=row['clip']
        if clip in WINDOWS:
            start,end,lag=WINDOWS[clip]
            for a,b in [(lag,start),(start,end),(end,int(row['frames']))]:
                yield row,a,b,lag
    with (BENCH/'crowds.csv').open() as f:
        for row in csv.DictReader(f):
            if row['clip'] in CHECK:
                yield row,int(row['start']),int(row['end']),CHECK[row['clip']]


def infer():
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    import cv2 as cv
    import detector
    if OptInChecker().check(False).name!='DECLINED':
        raise RuntimeError('Telemetry must be declined')
    detect=detector.load()
    frames={}
    for row,start,end,lag in windows():
        clip=row['clip']
        print(clip,start,end,flush=True)
        pair=frames[f'{clip}-{start}']=[]
        for suffix,offset in [('',0),('cor',lag)]:
            cap=cv.VideoCapture(str(verify_video(clip+suffix)),cv.CAP_FFMPEG)
            try:
                if cap.get(cv.CAP_PROP_FPS)!=FPS:
                    raise RuntimeError('Unexpected input frame rate')
                for _ in range(start-offset):
                    if not cap.grab():
                        raise RuntimeError('Unexpected EOF during preroll')
                view=[]
                for _ in range(start,end):
                    ok,image=cap.read()
                    if not ok:
                        raise RuntimeError('Short stream')
                    image=cv.resize(image,(720,540))
                    boxes=detector.detect_region(detect,image,None,True)
                    view.append([(x,y) for x,y,_ in foot_samples(image,boxes,'')])
                pair.append(view)
            finally:
                cap.release()
        if OptInChecker().check(False).name!='DECLINED':
            raise RuntimeError('Unexpected telemetry status')
        CACHE.write_text(json.dumps(frames))


def project(pair):
    result=[]
    maps={}
    for i,view in enumerate(pair,1):
        m=Map(*fit(dict(size=[720,540],image=IMAGES[i],floor=PLANE),[300,150]),i)
        maps[i]=m
        result.append([[(p,False) for xy in frame if (p:=m.at(xy)) and
                        -150<=p[0]<=450 and -150<=p[1]<=300] for frame in view])
    return result,maps


class RecoveryReplay(Visits):
    """Manual visitor-only session with recovery enabled on all supplied views."""
    def update(self,now,views):
        if not hasattr(self,'backup'):
            self.backup=OverlapRecovery(self,views)
        super().update(now,views)
        self.backup.apply(self,self.backup.observe(now,views,self))


def replay(data,start,end,case,phase,factory=Visits,calibrated=True,step=STEP,rate=None):
    pair,maps=data
    t=factory([300,150],Polygon(tuple(map(tuple,PLANE)),8),[])
    if calibrated:
        t.visible=lambda i,p:maps[i].visible(p)
    hits={'enter':[],'leave':[]}
    # Alternate timings reuse only real source frames. Select the last
    # available source sample at each simulated map update.
    if rate:
        samples=((start+phase+n*FPS//rate,(start+phase)/FPS+n/rate)
                 for n in range((end-start-phase)*rate//FPS+1))
    else:
        samples=((f,f/FPS) for f in range(start+phase,end,step))
    for frame,now in samples:
        if frame>=end:
            break
        t.update(now,{i:pair[i-1][frame-start] for i in CASES[case]})
        for stamp,enter in t.crossings:
            hits['enter' if enter else 'leave'].append(int(stamp*FPS+1e-7) if rate else round(stamp*FPS))
    return {d:sorted(values) for d,values in hits.items()}


def score(cache,factory=Visits,calibrated=True,step=STEP,cases=CASES,rate=None):
    for row,start,end,lag in windows():
        clip=row['clip']
        frames=cache[f'{clip}-{start}']
        assert len(frames)==2 and all(len(v)==end-start for v in frames)
        pair=project(frames)
        for case in cases:
            for phase in range(step):
                for d,hits in replay(pair,start,end,case,phase,factory,calibrated,step,rate).items():
                    ref=sorted(n for n in map(int,row[d].split()) if start<=n<end)
                    grouped=clusters(ref)
                    matches=dict(match(ref,hits,20))
                    def record(a,b,status,group=''):
                        return [clip,start,end,lag,phase,case,d,group,a,seconds(a),b,seconds(b),status]
                    for j,n in enumerate(ref):
                        if j in matches:
                            yield record(n,hits[matches[j]],'matched',int(j in grouped))
                        else:
                            yield record(n,None,'miss',int(j in grouped))
                    for k,n in enumerate(hits):
                        if k not in matches.values():
                            yield record(None,n,'extra')


def seconds(frame):
    return '' if frame is None else f'{frame/FPS:.3f}'


COLUMNS='clip start end lag phase case direction group3 visual_frame visual_time model_frame model_time result'.split()


def report(version):
    from functools import partial
    if version in ('97','98'):
        factory=partial(RecoveryReplay,crowd=False,guard=version=='98')
    else:
        factory=partial(Visits,crowd=False,refine=version in ('96','98-standard'),guard=version=='98-standard')
    rows=list(score(json.loads(CACHE.read_text()),factory,calibrated=version!='94'))
    print('Version',version,flush=True)
    path=BENCH/('map-pairs.csv' if version=='95' else f'map-pairs-{version}.csv')
    with path.open('w',newline='') as out:
        writer=csv.writer(out,lineterminator='\n')
        writer.writerow(COLUMNS)
        writer.writerows(rows)
    for case in CASES:
        sub=[r for r in rows if r[5]==case]
        counts=Counter(r[-1] for r in sub)
        print(case,counts,round(200*counts['matched']/(len(sub)+counts['matched']),1),
              '3+',Counter(r[-1] for r in sub if r[7]==1))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--replay',action='store_true')
    if not parser.parse_args().replay:
        infer()
    report('94')
    report('95')
    report('96')
    report('97')
    report('98-standard')
    report('98')
