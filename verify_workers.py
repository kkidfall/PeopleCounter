"""Concurrent CPU integration test. Local MJPEG files, no device input."""
from pathlib import Path
import json
import multiprocessing
import os
import tempfile
import time

from fleet import Fleet


def wait(f,predicate,timeout=25):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        f.tick()
        if predicate():
            return
        time.sleep(.02)
    raise RuntimeError([f.state(i)['history'] for i in f.feeds])


def main():
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    if OptInChecker().check(False).name!='DECLINED':
        raise RuntimeError('Test telemetry must be declined')
    # Exercise the packaged Windows preview guard on any development OS.
    os.environ['PEOPLE_COUNTER_WINDOWS_DESKTOP']='1'
    import cv2
    import numpy as np
    with tempfile.TemporaryDirectory(dir='.') as tmp:
        folder=Path(tmp).resolve()
        image=cv2.imread('tests/oval-office.jpg')
        feeds=[]
        for i in (1,2,3,4):
            path=folder/f'clip{i}.avi'
            zone=[960,540,'polygon',[[380,60],[850,60],[880,500],[380,500]],6] if i==1 else [960,540,80,60,320,500,6]
            feeds.append(dict(id=i,name=f'File {i}',source=str(path),zone=zone))
            if i==4:
                path.write_bytes(b'invalid test input')
                continue
            writer=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*'MJPG'),15,(960,540))
            assert writer.isOpened()
            for n in range(180):
                frame=np.zeros((540,960,3),dtype=np.uint8)
                x=min(290,max(0,(n-15)*8))
                frame[45:480,x:x+655]=image
                writer.write(frame)
            writer.release()
        db=folder/'test.sqlite3'
        config={'feeds':feeds,'routes':[dict(source=2,target=1,minimum=0,maximum=2)]}
        class TestDisplay:
            def __init__(self):
                self.frames={1:0,2:0,3:0,4:0}
                self.labels={}
                self.ended=set()
            def push(self,slot,run,data,labels=()):
                if not data:
                    self.ended.add(slot)
                    return
                assert slot not in self.ended
                self.labels[slot]={item['name']:(item['entered'],item['left']) for item in labels}
                if self.frames[slot]==0:
                    decoded=cv2.imdecode(np.frombuffer(data,np.uint8),cv2.IMREAD_COLOR)
                    assert decoded.shape[:2]==(540,960)
                self.frames[slot]+=1
        f=Fleet(db,config,edit=True)
        f.display=TestDisplay()
        for i in (1,2):
            layout=[3,[[2,'Extra', [960,540,'polygon',[[380,60],[850,60],[880,500],[380,500]],6]]]]
            f.db.execute('INSERT INTO spot_layouts VALUES(?,?)',(i,json.dumps(layout)))
        f.db.commit()
        try:
            a,b,c,bad=[f.start(i) for i in (1,2,3,4)]
            wait(f,lambda:4 not in f.running and all(f.running[i]['last'] for i in (1,2,3)))
            print('Concurrent workers',[(j['process'].pid,j['process'].is_alive()) for j in f.running.values()])
            f.edit_spot(2,b,('add','Third'))
            for x,y in [(.1,.15),(.33,.15),(.33,.9),(.1,.9)]:
                f.edit_spot(2,b,('mouse',[x,y,x,y]))
            f.edit_spot(2,b,('save',None))
            wait(f,lambda:len(f.state(2)['spots']['items'])==2)
            wait(f,lambda:f.running[1]['totals'][0]>0 and f.running[2]['totals'][1]>0)
            print('Concurrent totals',f.running[1]['totals'],f.running[2]['totals'])
            wait(f,lambda: f.association.stats[0]['possible']>0)
            print('Local cross-feed candidates',f.association.stats)
            wait(f,lambda:all(f.state(i)['spots']['items'][0]['entered'] for i in (1,2)))
            print('Concurrent previews',f.display.frames,'Spot totals',[f.state(i)['spots']['items'] for i in (1,2)])
            assert min(f.display.frames[i] for i in (1,2,3))>2
            wait(f,lambda: all(f.display.labels[i]['Primary']==f.running[i]['totals'] and
                               f.display.labels[i]['Extra']==(1,0) for i in (1,2)))
            assert 'Third' in f.display.labels[2] and 'Third' not in f.display.labels[1]
            print('Matching live overlays',f.display.labels)
            f.stop(a,1)
            wait(f,lambda:1 not in f.running)
            stamp=f.running[2]['last']
            wait(f,lambda:f.running[2]['last']>stamp)
            f.stop(b,2)
            wait(f,lambda:2 not in f.running)
            stamp=f.running[3]['last']
            wait(f,lambda:f.running[3]['last']>stamp)
            f.stop(c,3)
            wait(f,lambda:not f.running)
            assert f.display.ended=={1,2,3,4}
        finally:
            f.close()
        f=Fleet(db,config,edit=True)
        try:
            rows=[f.state(i)['history'][0] for i in (1,2,3,4)]
            print('Reopened histories',rows)
            assert rows[0]['entered']==1 and rows[0]['departed']==0
            assert rows[1]['departed']==1 and rows[1]['entered']==0
            assert rows[2]['departed']==1 and rows[2]['entered']==0
            assert rows[3]['result'].startswith('Failed')
            assert [r['entered'] for r in f.state(1)['spots']['history']]==[1]
            assert len(f.state(2)['spots']['history'])==2
        finally:
            f.close()


if __name__=='__main__':
    multiprocessing.freeze_support()
    main()
