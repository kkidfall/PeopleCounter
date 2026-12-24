"""Offline three-worker smoke test. Uses a moving public still, not physical cameras."""
from math import cos, sin, tau
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from fleet import Fleet
from verify_workers import wait


class Preview:
    def __init__(self):
        self.names={}

    def push(self,slot,run,jpeg,labels=()):
        self.names[slot]=[label.get('name') for label in labels] if jpeg else []


def videos(folder):
    import cv2 as cv
    import numpy as np
    image=cv.imread('tests/oval-office.jpg')[65:395,125:395]
    for i in (1,2,3):
        path=folder/f'view{i}.avi'
        writer=cv.VideoWriter(str(path),cv.VideoWriter_fourcc(*'MJPG'),10,(960,540))
        assert writer.isOpened()
        try:
            for n in range(190):
                frame=np.zeros((540,960,3),dtype=np.uint8)
                t=tau*n/65
                x=round(302+260*cos(t))+30*(i==3)
                y=round(84+80*sin(t))+27*(i>1)
                frame[y:y+330,x:x+270]=image
                writer.write(frame)
        finally:
            writer.release()
        yield dict(id=i,name=f'View {i}',source=str(path),booth=True,crowd=True,tracker='steady')


def main():
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    assert OptInChecker().check(False).name=='DECLINED'
    os.environ['PEOPLE_COUNTER_WINDOWS_DESKTOP']='1'
    with TemporaryDirectory(dir='.') as work:
        folder=Path(work).resolve()
        db=folder/'history.db'
        config={'feeds':list(videos(folder))}
        f=Fleet(db,config,True)
        f.display=Preview()
        a=f.alignment
        def act(action,**options):
            a.apply(dict(action=action,revision=a.revision,**options))
        try:
            runs={i:f.start(i) for i in (1,2,3)}
            wait(f,lambda:len(a.state()['choices'])==3)
            print('All three file workers running',flush=True)
            act('begin',ids=[1,2],runs=[runs[1],runs[2]],method='walk')
            try:
                wait(f,lambda:a.fit or not a.walk,timeout=12)
            except RuntimeError:
                print(a.hints,a.warning,[sum(bool(p) for t,p in s) for s in a.walk.series],a.walk.matches()[:4])
                act('finish-walk')
            assert a.fit,a.warning
            print('Moving photo proposal',a.fit,flush=True)
            act('apply',confirmed=True)
            wait(f,lambda:all('Shared overlap' in f.display.names.get(i,[]) for i in (1,2)))
            act('choose',key=0)
            act('begin',ids=[2,3],runs=[runs[2],runs[3]],method='points')
            # Independent second patch and scripted corresponding clicks.
            for i in (2,3):
                for x,y in [(90,100),(520,100),(520,450),(90,450),(305,275)]:
                    f.edit_spot(i,runs[i],('mouse',[(x+(i-2)*30)/959,(y)/539]*2))
            wait(f,lambda:a.fit)
            print('Five-point check',a.fit,flush=True)
            act('apply',confirmed=True)
            wait(f,lambda:len(f.display.names.get(2,[]))==2 and
                 all(p['ready'] for p in f.state(2)['agreement']))
            assert all(l.generation for l in a.links.values())
            print('Simultaneous labels',f.display.names,flush=True)
            f.stop(runs[1],1)
            wait(f,lambda:1 not in f.running and f.display.names.get(2)==['Shared overlap'])
            assert [p['active'] for p in a.state()['plans']]==[False,True]
            print('Pair 2 + 3 remained active after stopping camera 1')
        finally:
            f.close()
        restored=Fleet(db,config,True)
        try:
            assert [p['ids'] for p in restored.alignment.state()['plans']]==[[1,2],[2,3]]
            assert all(p['history'] for p in restored.state(2)['agreement'])
            print('Restored both plans and comparison histories')
        finally:
            restored.close()


if __name__=='__main__':
    main()
