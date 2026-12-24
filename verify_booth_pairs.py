"""Local CAVIAR regression. Output time evidence only. Block external network before running."""
from collections import deque
import csv
from app import Panel
from benchmark_pairs import IMAGES,WINDOWS,CHECK
from benchmark_videos import annotations,FPS,BENCH,match
from booth import boundary_events
from counter import Polygon
from dashboard import booth_profiles
from fleet import Fleet
from verify_walk import stream


def run(clip,window,row,detect):
    size=(720,540)
    start,end,_=window
    refs=[[int(x) for x in row[k].split() if start<=int(x)<end] for k in ('enter','leave')]
    now=0
    f=Fleet(':memory:',booth_profiles(),True,clock=lambda:now)
    try:
        a=f.alignment
        b=f.booth
        ids=[1,2]
        panels={}
        for i in ids:
            panels[i]=Panel(None,*size,Polygon(tuple(map(tuple,IMAGES[i]))),True,True,'steady')
            f.running[i]=dict(id=i,dims=size,drawing=None,commands=deque(),stop=None,last=0,process=None)
        a.apply(dict(action='begin',revision=a.revision,ids=ids,method='landmarks'))
        for i in ids:
            a.message(i,'marks',a.revision,[IMAGES[i][n] for n in (0,2,1,3)])
        a.apply(dict(action='apply',revision=a.revision,confirmed=True,count=4))
        a.apply(dict(action='booth-start',revision=a.revision,source='primary',ids=ids,runs=ids,confirmed=True))
        settled=[]
        for now,boxes in stream(clip,detect,overlap=True,window=window):
            for i,strong in enumerate(boxes,1):
                p=panels[i]
                p.counter.update_boxes(strong,(),p.tracker,p.counter.booth_inset(p.tracker))
                events=boundary_events(p,'primary')
                if events:
                    b.receive(i,b.key,now,events)
            settled.extend(b.advance())
        settled.extend(b.advance(True))
        counts=b.state([])
        raw=[(p.counter.entered,p.counter.left) for p in panels.values()]
        actual=[sorted(start+round(t*FPS) for t,d,n,u in settled if d==direction) for direction in (True,False)]
        hits=[len(match(ref,pred,20)) for ref,pred in zip(refs,actual)]
        print(clip,start,'visual',list(map(len,refs)),'raw',raw,'combined',counts['entered'],counts['departed'],
              'merged',counts['merged'],'uncertain',counts['uncertain'],'skipped',counts['skipped'],'matched',hits,flush=True)
        print('Front clock frames at 25 fps, IN then OUT',actual)
        assert list(map(len,actual))==[counts['entered'],counts['departed']]
    finally:
        f.close()


if __name__=='__main__':
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    assert OptInChecker().check(False).name=='DECLINED'
    import detector
    detect=detector.load()
    for name,window in WINDOWS.items():
        run(name,window,next(r for r in annotations(True) if r['clip']==name),detect)
    with (BENCH/'crowds.csv').open() as file:
        for row in csv.DictReader(file):
            name=row['clip']
            if name in CHECK:
                run(name,(int(row['start']),int(row['end']),CHECK[name]),row,detect)
