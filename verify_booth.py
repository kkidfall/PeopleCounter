"""Offline positive control for one total using three synthetic file feeds."""
from pathlib import Path
import os
from tempfile import TemporaryDirectory

from fleet import Fleet
from verify_three import Preview
from verify_workers import wait

SIZE=(960,540)


def videos(folder):
    import cv2 as cv
    import numpy as np
    photo=cv.imread('tests/oval-office.jpg')[65:395,125:395]
    for i in (1,2,3):
        path=folder/f'camera-{i}.avi'
        writer=cv.VideoWriter(str(path),cv.VideoWriter_fourcc(*'MJPG'),12,SIZE)
        assert writer.isOpened()
        try:
            for n in range(155):
                frame=np.zeros((540,960,3),np.uint8)
                x=100+min(500,max(0,min(n-32,129-n)*14))
                y=64+27*(i-1)
                frame[y:y+330,x:x+270]=photo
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
        ids=[1,2,3]
        try:
            for i in ids:
                offset=(i-1)*27
                g=[960,540,'gate',[460,443+offset],[460,130+offset],6]
                f.spots.record(i,0,(3,[(2,'Front',g,0,0)]))
            runs={i:f.start(i) for i in ids}
            wait(f,lambda:len(a.state()['choices'])==3)
            for pair,pts in [([1,2],[(140,90),(710,430),(750,150),(170,380)]),
                             ([2,3],[(245,125),(740,395),(760,190),(240,350),(835,260)])]:
                act('begin',method='landmarks',ids=pair,runs=[runs[i] for i in pair])
                for i in pair:
                    for x,y in pts:
                        f.edit_spot(i,runs[i],('mouse',[x/959,(y+27*(i-1))/539]*2))
                wait(f,lambda:a.fit and a.fit['matches']==len(pts))
                print('Matched',pair,a.fit,flush=True)
                act('apply',count=len(pts),confirmed=True)
            act('booth-start',source='openings',ids=ids,runs=list(runs.values()),confirmed=True)
            wait(f,lambda:not f.running,timeout=35)
            assert all(f.state(i)['history'][0]['result']=='Finished' for i in ids)
            totals=f.state(1)
            raw,combined=totals['openings'],totals['booth']
            print('Raw observations',raw['entered'],raw['departed'])
            print('Combined',combined['entered'],combined['departed'],'merged',combined['merged'],
                  'uncertain',combined['uncertain'],'skipped',combined['skipped'])
            assert (raw['entered'],raw['departed'])==(3,3)
            assert (combined['entered'],combined['departed'],combined['merged'])==(1,1,4)
        finally:
            f.close()
        other=Fleet(db,config,True)
        try:
            assert other.state(3)['booth']==combined
            print('Stored estimate and plans verified')
        finally:
            other.close()


if __name__=='__main__':
    main()
