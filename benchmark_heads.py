"""Offline TinyLens evaluation on the original fixed CAVIAR booth."""
import csv
from time import perf_counter
from benchmark_crowds import write_events
from benchmark_overlap import CLUSTERS,cases
from benchmark_videos import BENCH,FPS,verify_video
from counter import Polygon,configured_counter,footpoint
import detector
import head_detector


def project(head):
    # Approximate distance from head centre to floor near this booth at 720x540.
    return head[0],head[1]+90


def fuse(boxes,heads,paired=False):
    points=[footpoint(b,.05) for b in boxes]
    candidates=[]
    for i,(l,t,r,b) in enumerate(boxes):
        for j,(x,y,w,h,s) in enumerate(heads):
            dx=abs(x-(l+r)/2)
            dy=abs(y-(t+.1*(b-t)))
            if dx<=max(14,.7*(r-l)) and dy<=max(16,.32*(b-t)):
                candidates.append((dx+dy*.6,i,j))
    used,matched=set(),set()
    for _,i,j in sorted(candidates):
        if i not in used and j not in matched:
            used.add(i)
            matched.add(j)
    for j,h in enumerate(heads):
        if j in matched:
            continue
        if paired and not any(10<=abs(h[0]-heads[k][0])<=55 and abs(h[1]-heads[k][1])<=35 for k in matched):
            continue
        x,y=project(h)
        if not any(abs(x-u)<10 and abs(y-v)<20 for u,v in points):
            points.append((x,y))
    return points


def evaluate(row,body,head,samples):
    import cv2
    clip=row['clip']
    cap=cv2.VideoCapture(str(verify_video(clip)),cv2.CAP_FFMPEG)
    zone=Polygon(((197,266),(326,266),(334,326),(189,326)))
    counters={k:configured_counter(zone,True,True) for k in ('split','heads','combined','paired','heads55','combined55','paired55')}
    events={k:{'enter':[],'leave':[]} for k in counters}
    times=[0.,0.]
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
            t=perf_counter()
            boxes=detector.detect_region(body,im,None,True)
            mid=perf_counter()
            heads=head(im)
            times[0]+=mid-t
            times[1]+=perf_counter()-mid
            points={'split':[footpoint(b,.05) for b in boxes]}
            for suffix,hs in [('',heads),('55',[h for h in heads if h[4]>=.55])]:
                points['heads'+suffix]=[project(h) for h in hs]
                points['combined'+suffix]=fuse(boxes,hs)
                points['paired'+suffix]=fuse(boxes,hs,True)
            if clip in CLUSTERS and CLUSTERS[clip][0]<=f<CLUSTERS[clip][1]:
                samples.writerow([clip,f,f/FPS]+[sum(100<x<430 and 230<y<365 for x,y in points[k]) for k in counters]+
                                 [' '.join(f'{s:.4f}' for x,y,w,h,s in heads if 100<x<430 and 230<y+90<365)])
            for name,c in counters.items():
                c.update(points[name])
                for inside,*_ in c.events:
                    events[name]['enter' if inside else 'leave'].append(f)
    finally:
        cap.release()
    print(clip,row['start'],times,[(k,len(v['enter']),len(v['leave'])) for k,v in events.items()],flush=True)
    return events


def main():
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    if OptInChecker().check(False).name!='DECLINED':
        raise RuntimeError('Decline telemetry before testing')
    head=head_detector.load()
    body=detector.load()
    with (BENCH/'head-events.csv').open('w',newline='') as out,(BENCH/'head-boxes.csv').open('w',newline='') as counts:
        writer=csv.writer(out)
        samples=csv.writer(counts)
        writer.writerow('split clip start variant direction grouped visual_frame visual_seconds model_frame model_seconds result'.split())
        samples.writerow('clip frame seconds split heads combined paired heads55 combined55 paired55 head_scores'.split())
        for row in cases():
            for variant,events in evaluate(row,body,head,samples).items():
                write_events(writer,row,variant,events)
            out.flush()
            counts.flush()


if __name__=='__main__':
    main()
