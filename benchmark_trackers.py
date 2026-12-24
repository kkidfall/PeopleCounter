"""Compare each tracker on identical frames. No video downloads or image output."""
import csv
from time import perf_counter

from benchmark_crowds import write_events
from benchmark_overlap import cases
from benchmark_heads import fuse
from benchmark_videos import BENCH,FPS,verify_video
from counter import Polygon,configured_counter
import detector
import head_detector
from benchmark_videos import CAVIAR_MODES as MODES


def evaluate(row,detect,heads):
    import cv2
    cap=cv2.VideoCapture(str(verify_video(row['clip'])),cv2.CAP_FFMPEG)
    zone=Polygon(((197,266),(326,266),(334,326),(189,326)))
    counters={k+suffix:configured_counter(zone,True,True)
              for k in MODES for suffix in ('','_heads')}
    events={k:{'enter':[],'leave':[]} for k in counters}
    elapsed=dict.fromkeys(counters,0.)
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
            strong,weak=detector.tracking_boxes(detect,im,overlap=True)
            hs=[h for h in heads(im) if h[4]>=.55]
            assisted=with_heads(strong,hs)
            for name,c in counters.items():
                start=perf_counter()
                key=name.removesuffix('_heads')
                c.update_boxes(strong if name==key else assisted,weak,key,.05)
                elapsed[name]+=perf_counter()-start
                for inside,*_ in c.events:
                    events[name]['enter' if inside else 'leave'].append(f)
    finally:
        cap.release()
    print(row['clip'],row['start'],[(k,len(v['enter']),len(v['leave'])) for k,v in events.items()],flush=True)
    return events,elapsed


def with_heads(boxes,hs):
    # An estimated box for association only, retaining the previous head test's
    # exact 90 px projection. No projection is applied to a live feed.
    return boxes+[(x-20,y-95,x+20,y+5) for x,y in fuse(boxes,hs)[len(boxes):]]


def main():
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    if OptInChecker().check(False).name!='DECLINED':
        raise RuntimeError('Decline telemetry before testing')
    detect=detector.load()
    head=head_detector.load()
    timing={}
    n=0
    temp=BENCH/'tracker-events.tmp'
    with temp.open('w',newline='') as out:
        writer=csv.writer(out)
        writer.writerow('split clip start variant direction grouped visual_frame visual_seconds model_frame model_seconds result'.split())
        for row in cases():
            events,times=evaluate(row,detect,head)
            n+=int(row['end'])-int(row['start'])
            for variant,result in events.items():
                write_events(writer,row,variant,result)
                timing[variant]=timing.get(variant,0)+times[variant]
            out.flush()
    print(n,'frames, mean tracker ms per frame',{k:round(v*1000/n,3) for k,v in timing.items()})
    temp.replace(BENCH/'tracker-events.csv')
    from tracker_scores import report
    report()


if __name__=='__main__':
    main()
