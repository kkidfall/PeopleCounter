"""Offline three-camera integration using moving test patches from a licensed still."""
from pathlib import Path
import json
import tempfile
from fleet import Fleet
from verify_quality import image
from benchmark_resolution import control
from verify_workers import wait
from reports import report


def main():
    import cv2 as cv
    import numpy as np
    control()
    # Simulated lateral motion, no real booth footage. See tests/PHOTO.md, image 7.
    patch=image(7)[240:670,568:880]
    feeds=[]
    with tempfile.TemporaryDirectory(dir='.') as tmp:
        root=Path(tmp).resolve()
        for i in (1,2,3):
            path=root/f'opening{i}.avi'
            writer=cv.VideoWriter(str(path),cv.VideoWriter_fourcc(*'MJPG'),15,(1920,1080))
            assert writer.isOpened()
            for j in range(75):
                frame=np.full((1080,1920,3),65,np.uint8)
                x=480+min(max(0,j-10),50)*18
                if i==2:
                    x=1920-x
                frame[300:730,x-156:x+156]=patch
                writer.write(frame)
            writer.release()
            feeds.append(dict(id=i,name=f'Opening {i}',source=str(path),analysis='detail',
                         booth=True,crowd=True,tracker='steady',overlap=True))
        class Display:
            def __init__(self):
                self.frames={i:0 for i in (1,2,3)}
            def push(self,i,key,jpg,labels=()):
                if jpg:
                    self.frames[i]+=1
                    assert len(labels)==2
        f=Fleet(root/'counts.sqlite3',dict(feeds=feeds),edit=True)
        f.display=Display()
        try:
            for i in (1,2,3):
                # Top to bottom reversed so IN is to the right.
                layout=[3,[[2,'ABC'[i-1],[960,540,'gate',[480,440],[480,110],6]]]]
                f.db.execute('INSERT INTO spot_layouts VALUES(?,?)',(i,json.dumps(layout)))
                f.db.commit()
                f.start(i)
            wait(f,lambda:f.state(1)['openings'] and f.state(1)['openings']['running']==3)
            print('All three lines live')
            wait(f,lambda:not f.running,timeout=60)
            for i in (1,2,3):
                state=f.state(i)
                assert state['history'][0]['result']=='Finished'
                print(i,state['spots']['history'][0])
            rows=json.loads(report(f,True,dict(format='json',location=0,period=0))['content'])['rows']
            print('Total',state['openings'],'preview frames',f.display.frames)
            assert [(r['in'],r['out']) for r in rows if r['type']=='opening']==[(1,0),(0,1),(1,0)]
            assert state['openings']==dict(entered=2,departed=1,lines=3,running=0)
        finally:
            f.close()
        control()


if __name__=='__main__':
    main()
