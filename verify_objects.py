"""Offline positive control: two file feeds matched by details on objects give one total.

Both videos are drawn from one imaginary room, so the same ten details and the same
walker appear in each view as two real cameras would see them. No shared surface is marked.
"""
from pathlib import Path
import os
from tempfile import TemporaryDirectory

from fleet import Fleet
from verify_three import Preview
from verify_workers import wait

SIZE=(960,540)
FOCAL=572.
DETAILS=[(.6,2.6,.4),(3.4,2.5,.5),(1.2,4.5,1.9),(2.9,4.6,1.8),(2.,3.9,.3),
         (.9,3.6,1.5),(3.2,3.7,1.4),(2.1,5.2,1.1),(1.5,2.4,1.),(2.7,2.8,1.9)]


class View:
    def __init__(self,position,target):
        import numpy as np
        self.c=np.array(position,float)
        z=np.array(target,float)-self.c
        z/=np.linalg.norm(z)
        right=np.cross(z,(0,0,1))
        right/=np.linalg.norm(right)
        self.R=np.array([right,np.cross(z,right),z])

    def pixel(self,point):
        import numpy as np
        x,y,z=self.R@(np.array(point,float)-self.c)
        return FOCAL*x/z+SIZE[0]/2,FOCAL*y/z+SIZE[1]/2


def views():
    return {1:View((1.2,0,1.),(2,3.,.9)),2:View((2.8,0,1.),(2,3.,.9))}


def videos(folder):
    import cv2 as cv
    import numpy as np
    photo=cv.imread('tests/oval-office.jpg')[65:395,125:395]
    for i,view in views().items():
        path=folder/f'camera-{i}.avi'
        writer=cv.VideoWriter(str(path),cv.VideoWriter_fourcc(*'MJPG'),12,SIZE)
        assert writer.isOpened()
        try:
            for n in range(155):
                x=1.1+min(1.8,max(0,min(n-32,129-n)*.055))
                (u,top),(_,bottom)=view.pixel((x,3.,1.7)),view.pixel((x,3.,0))
                h=round(bottom-top)
                w=round(h*photo.shape[1]/photo.shape[0])
                left,top=round(u-w/2),round(top)
                frame=np.zeros((SIZE[1],SIZE[0],3),np.uint8)
                assert left>=0 and top>=0 and left+w<=SIZE[0] and top+h<=SIZE[1]
                frame[top:top+h,left:left+w]=cv.resize(photo,(w,h))
                writer.write(frame)
        finally:
            writer.release()
        yield dict(id=i,name=f'File {i}',source=str(path),booth=True,crowd=True,tracker='steady')


def main():
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    assert OptInChecker().check(False).name=='DECLINED'
    os.environ['PEOPLE_COUNTER_WINDOWS_DESKTOP']='1'
    with TemporaryDirectory(dir='.') as temp:
        folder=Path(temp).resolve()
        config={'feeds':list(videos(folder))}
        db=folder/'totals.db'
        f=Fleet(db,config,True)
        f.display=Preview()
        a=f.alignment
        def act(action,**fields):
            a.apply(dict(action=action,revision=a.revision,**fields))
        ids=[1,2]
        try:
            for i,view in views().items():
                # Each camera has its own opening line where the walker passes the middle of the room.
                x=round(view.pixel((2.,3.,0))[0])
                f.spots.record(i,0,(3,[(2,'Front',[960,540,'gate',[x,500],[x,110],6],0,0)]))
            runs={i:f.start(i) for i in ids}
            wait(f,lambda:len(a.state()['choices'])==2)
            act('begin',method='landmarks',ids=ids,runs=[runs[i] for i in ids])
            for i,view in views().items():
                for detail in DETAILS:
                    x,y=view.pixel(detail)
                    assert 20<x<SIZE[0]-20 and 20<y<SIZE[1]-20
                    f.edit_spot(i,runs[i],('mouse',[x/959,y/539]*2))
            wait(f,lambda:a.fit and a.fit['matches']==len(DETAILS))
            print('Matched',ids,a.fit,flush=True)
            assert a.fit['model']=='Objects' and not a.matrices
            act('apply',count=len(DETAILS),confirmed=True)
            assert a.state()['plan']['objects'] and not f.projections.targets
            act('booth-start',source='openings',ids=ids,runs=list(runs.values()),confirmed=True)
            wait(f,lambda:not f.running,timeout=35)
            assert all(f.state(i)['history'][0]['result']=='Finished' for i in ids)
            totals=f.state(1)
            raw,combined=totals['openings'],totals['booth']
            print('Saved camera observations',raw['entered'],raw['departed'])
            print('Combined',combined['entered'],combined['departed'],'merged',combined['merged'],
                  'uncertain',combined['uncertain'],'skipped',combined['skipped'])
            assert (raw['entered'],raw['departed'])==(2,2)
            assert (combined['entered'],combined['departed'],combined['merged'])==(1,1,2)
            assert combined['objects']
        finally:
            f.close()
        other=Fleet(db,config,True)
        try:
            assert other.state(2)['booth']==combined
            print('Stored estimate and object match verified')
        finally:
            other.close()


if __name__=='__main__':
    main()
