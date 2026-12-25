"""Compare extra detector passes on the existing corridor and tradeshow footage."""
import csv
from pathlib import Path
from collections import Counter
from benchmark_overlap import CLUSTERS
from benchmark_videos import annotations, verify_video, FPS
from benchmark_crowds import write_events
from counter import Polygon, configured_counter
import detector


def opposite(detect,image,base):
    import cv2 as cv
    w=image.shape[1]
    flipped=[(w-r,t,w-l,b) for l,t,r,b in detect(cv.flip(image,1))]
    extras=detector.merge_views(base,flipped)[len(base):]
    return detector.supported_splits(base,flipped,extras)


def main():
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    import cv2 as cv
    assert OptInChecker().check(False).name=='DECLINED'
    detect=detector.load()
    out=Path('.local/crowd-views.csv')
    modes=('steady','classic','ocsort')
    passes=('base','mirror','sharp')
    with out.open('w',newline='') as f:
        writer=csv.writer(f,lineterminator='\n')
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
            counters={(m,p):configured_counter(zone,True,True) for m in modes for p in passes}
            events={k:{'enter':[],'leave':[]} for k in counters}
            cap=cv.VideoCapture(str(verify_video(row['clip'])),cv.CAP_FFMPEG)
            try:
                assert cap.get(cv.CAP_PROP_FPS)==FPS
                for index in range(end):
                    if index<start:
                        assert cap.grab()
                        continue
                    ok,frame=cap.read()
                    assert ok
                    image=cv.resize(frame,(720,540))
                    base=detector.detect_region(detect,image,None,True)
                    mirrored=opposite(detect,image,base)
                    sharp=detector.enhanced_boxes(detect,image,base,'sharp')
                    for p,boxes in zip(passes,(base,mirrored,sharp)):
                        for m in modes:
                            counter=counters[m,p]
                            counter.update_boxes(boxes,mode=m,inset=counter.booth_inset(m))
                            if index>=begin:
                                for inside,*_ in counter.events:
                                    events[m,p]['enter' if inside else 'leave'].append(index)
            finally:
                cap.release()
            for name,e in events.items():
                write_events(writer,row,'-'.join(name),e)
            f.flush()
    with out.open() as f:
        counts=Counter((r['variant'],r['result']) for r in csv.DictReader(f))
    print(counts)


def tradeshow(crop=False,focus=False,whole=False):
    path=Path('.local/excon-crop-views.csv' if crop else '.local/excon-views.csv')
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    import benchmark_excon as bench
    if focus:
        from health import detection_region
        path=Path('.local/excon-percent-views.csv' if whole else '.local/excon-tenths-views.csv')
        crop=False
    assert OptInChecker().check(False).name=='DECLINED'
    windows,refs=bench.inputs()
    bench.verify(media=True)
    detect=detector.load()
    with path.open('w',newline='') as out:
        log=csv.writer(out,lineterminator='\n')
        log.writerow('zone variant direction reference_frame reference_seconds predicted_frame predicted_seconds result'.split())
        for w in windows:
            passes=('focus',) if focus else ('base','sharp')
            if focus:
                dims=(960,540)
                edges=[round(100*x/n,0 if whole else 1) for x,n in zip(w['region'],dims*2)]
                region=detection_region(dims,dict(focus=edges))
                if not whole:
                    assert region==tuple(w['region'])
                print(w['name'],edges,region,flush=True)
            counters={(m,p):configured_counter(bench.geometry(w),True,True)
                      for p in passes for m in ('classic','steady','ocsort')}
            events={k:{'enter':[],'leave':[]} for k in counters}
            for index,image in bench.aligned(w):
                if crop:
                    x,y,r,b=w['region']
                    image=image[y:b,x:r]
                if focus:
                    base,_=detector.analyse(detect,image,image,'standard',region,True,'steady')
                else:
                    base=detector.detect_region(detect,image,None,True)
                    sharp=detector.enhanced_boxes(detect,image,base,'sharp')
                if crop:
                    def offset(boxes):
                        return [(l+x,t+y,right+x,bottom+y) for l,t,right,bottom in boxes]
                    base,sharp=offset(base),offset(sharp)
                for (mode,style),counter in counters.items():
                    counter.update_boxes(sharp if style=='sharp' else base,mode=mode,inset=counter.booth_inset(mode))
                    for inside,*_ in counter.events:
                        events[mode,style]['enter' if inside else 'leave'].append(index)
            for key,by_dir in events.items():
                for direction,actual in by_dir.items():
                    ref=[int(r['frame']) for r in refs if r['zone']==w['name'] and r['direction']==direction]
                    def seconds(frame):
                        return '' if frame is None else f'{frame/bench.FPS:.3f}'
                    for a,b,outcome in bench.compare(ref,actual,24):
                        log.writerow([w['name'],'-'.join(key),direction,a,seconds(a),b,seconds(b),outcome])
            out.flush()
            print(w['name'],flush=True)
    with path.open() as f:
        print(Counter((r['variant'],r['result']) for r in csv.DictReader(f)))
    assert OptInChecker().check(False).name=='DECLINED'


if __name__=='__main__':
    import sys
    tradeshow('--crop' in sys.argv,'--focus' in sys.argv,'--whole' in sys.argv) if '--tradeshow' in sys.argv else main()
