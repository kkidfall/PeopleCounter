"""Compare booth settings on the same decoded frames, without recording tracks."""
import csv
from time import perf_counter

from benchmark_videos import BENCH, FPS, annotations, match, verify_video
from counter import Polygon, configured_counter, footpoint
import detector


def combine(primary, secondary):
    """Keep the original boxes. Suppress duplicates across views only."""
    def duplicate(a,b):
        x,y,r,s=a
        l,t,u,v=b
        overlap=max(0,min(r,u)-max(x,l))*max(0,min(s,v)-max(y,t))
        return overlap >= .55*min((r-x)*(s-y),(u-l)*(v-t))
    return primary+[b for b in secondary if not any(duplicate(a,b) for a in primary)]


def augment(detect, image, primary):
    """Second pass with native model aspect ratio, anchored at the top."""
    height,width=image.shape[:2]
    end=round(width*320/544)+1
    if end>=height:
        return primary
    secondary=[box for box in detect(image[:end]) if box[3]<end-2]
    return combine(primary,secondary)


def grouped(ref,i):
    return any(j!=i and abs(t-ref[i])<=20 for j,t in enumerate(ref))


def windows():
    with (BENCH/'crowds.csv').open() as f:
        yield from csv.DictReader(f)
    for r in annotations(True):
        if r['split']=='validation':
            yield dict(r,split='development',start=0,end=r['frames'])


def evaluate(row,detect,regression=False):
    import cv2
    start,end=int(row['start']),int(row['end'])
    cap=cv2.VideoCapture(str(verify_video(row['clip'])),cv2.CAP_FFMPEG)
    if cap.get(cv2.CAP_PROP_FPS)!=FPS:
        raise ValueError('Unexpected FPS')
    zone=Polygon(((197,266),(326,266),(334,326),(189,326)))
    counters={k:configured_counter(zone,True,k=='gap12') for k in ('before','dual','gap12')}
    if regression:
        del counters['dual']
    events={k:{'enter':[],'leave':[]} for k in counters}
    elapsed=[0.,0.]
    try:
        for f in range(end):
            ok,im=cap.read()
            if not ok:
                raise ValueError('Incomplete window')
            if f<start:
                continue
            im=cv2.resize(im,(720,540))
            t=perf_counter()
            primary=detect(im)
            mid=perf_counter()
            dual=None if regression else augment(detect,im,primary)
            elapsed[0]+=mid-t
            elapsed[1]+=perf_counter()-mid
            for name,c in counters.items():
                boxes=dual if name=='dual' else primary
                c.update([footpoint(b,.05) for b in boxes])
                for inside,*_ in c.events:
                    events[name]['enter' if inside else 'leave'].append(f)
    finally:
        cap.release()
    print(row['clip'],start,elapsed,events,flush=True)
    return events


def write_events(writer,row,variant,events):
    for direction,actual in events.items():
        ref=list(map(int,row[direction].split()))
        pairs=dict(match(ref,actual))
        prefix=[row['split'],row['clip'],row['start'],variant,direction]
        for i,a in enumerate(ref):
            b=actual[pairs[i]] if i in pairs else None
            writer.writerow(prefix+[int(grouped(ref,i)),a,a/FPS,b,None if b is None else b/FPS,
                                    'miss' if b is None else 'matched'])
        for j,b in enumerate(actual):
            if j not in pairs.values():
                writer.writerow(prefix+[None,None,None,b,b/FPS,'extra'])
        if not actual and not ref:
            writer.writerow(prefix+[None]*5+['quiet'])


def main():
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    if OptInChecker().check(False).name!='DECLINED':
        raise RuntimeError('Decline telemetry before testing')
    detect=detector.load()
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--regression',action='store_true')
    regression=parser.parse_args().regression
    rows=windows()
    filename='crowd-events.csv'
    if regression:
        filename='crowd-regression.csv'
        rows=(dict(r,start=0,end=r['frames']) for r in annotations(True) if r['split']=='test')
    with (BENCH/filename).open('w',newline='') as out:
        writer=csv.writer(out)
        writer.writerow('split clip start variant direction grouped visual_frame visual_seconds model_frame model_seconds result'.split())
        for row in rows:
            for variant,events in evaluate(row,detect,regression).items():
                write_events(writer,row,variant,events)
            out.flush()


if __name__=='__main__':
    main()

