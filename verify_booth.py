"""Offline positive control for one total using three synthetic file feeds."""
from pathlib import Path
import os
import sys
from tempfile import TemporaryDirectory

from fleet import Fleet
from verify_three import Preview
from verify_workers import wait

SIZE=(960,540)


def videos(folder,cycles=1):
    import cv2 as cv
    import numpy as np
    photo=cv.imread('tests/oval-office.jpg')[65:395,125:395]
    for i in (1,2,3):
        path=folder/f'camera-{i}.avi'
        writer=cv.VideoWriter(str(path),cv.VideoWriter_fourcc(*'MJPG'),12,SIZE)
        assert writer.isOpened()
        try:
            for frame_number in range(155*cycles):
                n=frame_number%155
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
    main_area='--main' in sys.argv
    once='--project' in sys.argv or main_area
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
            for i in ([] if once else ids):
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
            if main_area:
                f.edit_spot(1,runs[1],('primary',None))
                for x,y in [(460,120),(880,120),(880,510),(460,510)]:
                    f.edit_spot(1,runs[1],('mouse',[x/959,y/539]*2))
                f.edit_spot(1,runs[1],('save',None))
                wait(f,lambda:all('Main from #1' in f.display.names.get(i,[]) for i in (2,3)))
                assert f.running[3]['mirrors'][0].partial
                print('Main area saved once. Live badges',f.display.names,flush=True)
            elif once:
                f.edit_spot(1,runs[1],('opening','Front'))
                for x,y in [(460,443),(460,130),(650,300)]:
                    f.edit_spot(1,runs[1],('mouse',[x/959,y/539]*2))
                f.edit_spot(1,runs[1],('save',None))
                wait(f,lambda:all('#1 Front' in f.display.names.get(i,[]) for i in (2,3)))
                assert all(not f.spots.load(i)[1] for i in (2,3))
                print('Saved once. Live badges',f.display.names,flush=True)
            act('booth-start',source='primary' if main_area else 'openings',ids=ids,runs=list(runs.values()),confirmed=True)
            wait(f,lambda:not f.running,timeout=35)
            assert all(f.state(i)['history'][0]['result']=='Finished' for i in ids)
            totals=f.state(1)
            raw,combined=totals['openings'],totals['booth']
            if main_area:
                rows=[f.state(i)['history'][0] for i in ids]
                raw={k:sum(row[k] for row in rows) for k in ('entered','departed')}
            print('Saved camera observations',raw['entered'],raw['departed'])
            print('Combined',combined['entered'],combined['departed'],'merged',combined['merged'],
                  'uncertain',combined['uncertain'],'skipped',combined['skipped'])
            assert (raw['entered'],raw['departed'])==((1,1) if once and not main_area else (3,3))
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
