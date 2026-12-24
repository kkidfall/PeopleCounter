"""Offline comparison of two same-frame enhancements against 12-frame crowd mode."""
import csv
from time import perf_counter

from benchmark_crowds import windows, write_events
from benchmark_videos import BENCH,FPS,annotations,verify_video
from counter import Polygon, configured_counter, footpoint
import detector

# Source-frame intervals with three or more walkers. End exclusive.
CLUSTERS={'ThreePastShop1':(1128,1210),'ThreePastShop2':(516,605),
          'OneStopMoveEnter1':(905,1000)}


def cases():
    for r in annotations(True):
        if r['clip'] in CLUSTERS:
            yield dict(r,split='development',start=0,end=r['frames'])
    for r in windows():
        if r['split']!='development':
            yield r
    for r in annotations(True):
        if r['clip'] not in CLUSTERS:
            yield dict(r,split='other',start=0,end=r['frames'])


def evaluate(row,detect,samples,variants):
    import cv2
    clip=row['clip']
    cap=cv2.VideoCapture(str(verify_video(clip)),cv2.CAP_FFMPEG)
    zone=Polygon(((197,266),(326,266),(334,326),(189,326)))
    counters={k:configured_counter(zone,True,True) for k in variants}
    events={k:{'enter':[],'leave':[]} for k in counters}
    times=dict.fromkeys(counters,0.)
    try:
        if cap.get(cv2.CAP_PROP_FPS)!=FPS:
            raise ValueError('Unexpected FPS')
        for f in range(int(row['end'])):
            ok,im=cap.read()
            if not ok:
                raise ValueError('Incomplete window')
            if f<int(row['start']):
                continue
            im=cv2.resize(im,(720,540))
            start=perf_counter()
            primary=detect(im)
            times['gap12']+=perf_counter()-start
            for name,c in counters.items():
                boxes=primary
                if name!='gap12':
                    start=perf_counter()
                    boxes=detector.enhanced_boxes(detect,im,primary,name)
                    times[name]+=perf_counter()-start
                pts=[footpoint(b,.05) for b in boxes]
                c.update(pts)
                if clip in CLUSTERS and CLUSTERS[clip][0]<=f<CLUSTERS[clip][1]:
                    samples.writerow([clip,f,f/FPS,name,sum(100<x<430 and 230<y<365 for x,y in pts)])
                for inside,*_ in c.events:
                    events[name]['enter' if inside else 'leave'].append(f)
    finally:
        cap.release()
    print(clip,row['start'],times,events,flush=True)
    return events


def main():
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    if OptInChecker().check(False).name!='DECLINED':
        raise RuntimeError('Decline telemetry before testing')
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--split-only',action='store_true')
    split=parser.parse_args().split_only
    variants=('gap12','split') if split else ('gap12','sharp','contrast')
    prefix='split' if split else 'overlap'
    detect=detector.load()
    with (BENCH/f'{prefix}-events.csv').open('w',newline='') as out, (BENCH/f'{prefix}-boxes.csv').open('w',newline='') as counts:
        writer=csv.writer(out)
        samples=csv.writer(counts)
        writer.writerow('split clip start variant direction grouped visual_frame visual_seconds model_frame model_seconds result'.split())
        samples.writerow('clip frame seconds variant boxes_near_zone'.split())
        for row in cases():
            for variant,events in evaluate(row,detect,samples,variants).items():
                write_events(writer,row,variant,events)
            out.flush()
            counts.flush()


if __name__=='__main__':
    main()
