"""Test an extra crop supported by head detections. Existing local benchmarks only."""
import csv
from pathlib import Path
from collections import Counter
from benchmark_overlap import CLUSTERS
from benchmark_videos import annotations,verify_video,FPS
from benchmark_crowds import write_events
from counter import Polygon,configured_counter
import detector
import head_detector


def focus(detect,image,body,heads):
    # Retain only added bodies supported by a separate nearby head. No estimated feet.
    nearby=[h for h in heads if any(0<abs(h[0]-k[0])<80 and abs(h[1]-k[1])<45 for k in heads)]
    if len(nearby)<2:
        return body
    def supports(h,box):
        x,y=h[:2]
        l,t,r,b=box
        return l-4<=x<=r+4 and t-5<=y<=t+.36*(b-t)
    missing=[h for h in nearby if not any(supports(h,b) for b in body)]
    if not missing:
        return body
    x,y,_,h,_=max(missing,key=lambda h:h[-1])
    width=max(155,int(h*8))
    rect=(max(0,x-width),max(0,y-width//3),min(image.shape[1],x+width),min(image.shape[0],y+width))
    candidates=detector.tile_boxes(detect,image,rect,(0,0,image.shape[1],image.shape[0]))
    return detector.merge_views(body,[b for b in candidates if any(supports(head,b) for head in missing)])


def main():
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    import cv2 as cv
    assert OptInChecker().check(False).name=='DECLINED'
    detect=detector.load()
    heads=head_detector.load()
    out=Path('.local/focus-90.csv')
    with out.open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow('split clip start variant direction grouped visual_frame visual_seconds model_frame model_seconds result'.split())
        for raw in annotations(True):
            if raw['clip'] not in CLUSTERS:
                continue
            begin,end=CLUSTERS[raw['clip']]
            start=max(0,begin-50)
            row=dict(raw,start=start,split='development')
            for direction in ('enter','leave'):
                row[direction]=' '.join(x for x in row[direction].split() if begin<=int(x)<end)
            zone=Polygon(((197,266),(326,266),(334,326),(189,326)))
            counters={k:configured_counter(zone,True,True) for k in ('current','focus','adaptive','classic','classic-focus','classic-adaptive')}
            events={k:{'enter':[],'leave':[]} for k in counters}
            cap=cv.VideoCapture(str(verify_video(row['clip'])),cv.CAP_FFMPEG)
            try:
                assert cap.get(cv.CAP_PROP_FPS)==FPS
                for index in range(end):
                    ok,frame=cap.read()
                    assert ok
                    if index<start:
                        continue
                    image=cv.resize(frame,(720,540))
                    body=detector.detect_region(detect,image,None,True)
                    extra=focus(detect,image,body,heads(image))
                    group=detector.crowded_pass(detect,image,body)
                    for name,box in [('current',body),('focus',extra),('adaptive',group),
                                     ('classic',body),('classic-focus',extra),('classic-adaptive',group)]:
                        counter=counters[name]
                        if name.startswith('classic'):
                            counter.update_boxes(box,mode='classic',inset=.05)
                        else:
                            counter.update_boxes(box,mode='steady',inset=.025)
                        if index>=begin:
                            for inside,*_ in counter.events:
                                events[name]['enter' if inside else 'leave'].append(index)
            finally:
                cap.release()
            for name,e in events.items():
                write_events(writer,row,name,e)
            print(row['clip'],begin,end,events,flush=True)
    with out.open() as f:
        counts=Counter((r['variant'],r['result']) for r in csv.DictReader(f))
    print(counts)


if __name__=='__main__':
    main()
