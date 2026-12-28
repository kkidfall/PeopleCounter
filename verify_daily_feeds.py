"""Start three real file workers from the schedule, never open hardware.

With --lost, one worker is killed. The other two must count the visitor and it must rejoin.
"""
from datetime import datetime, timedelta
from functools import partial
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from devices import CameraMap
from fleet import Fleet
from show_staff import closing_time
from staff_review import descriptor
from venue import DEFAULT
from verify_booth import videos, Preview
from verify_show import FixtureStorage
from verify_workers import wait
from workers import run_feed


def file_worker(files,pipe,name,index,*rest):
    path=Path(files[index])
    if not path.is_file() or path.suffix!='.avi':
        raise RuntimeError('Only generated clips are allowed')
    # File workers deliberately do not extract face features.
    run_feed(pipe,name,str(path),*rest)


def lose_one(f):
    d,v=f.daily,f.venue
    others={i:f.running[i]['id'] for i in (1,3)}
    f.running[2]['process'].kill()
    wait(f,lambda:2 not in f.running and 2 in d.out)
    d.out[2]=(f.clock()+1000,d.out[2][1])
    wait(f,lambda:v.today()['departed']>=1)
    totals=v.today()
    assert totals['entered']==totals['departed']==1 and not totals['auto_in'] and not totals['auto_out'],totals
    assert d.phase=='Counting' and v.staff.automatic and v.expected()==[1,3]
    print('Worker 2 killed. The other two counted one visitor in and out.',flush=True)
    d.out[2]=(0,'')
    wait(f,lambda:2 in d.live and f.clock()-v.samples.get(2,(-1,))[0]<.5)
    assert v.expected()==[1,2,3] and v.staff.automatic
    assert {i:f.running[i]['id'] for i in (1,3)}==others
    print('Worker 2 rejoined the map. Workers 1 and 3 never stopped.',flush=True)


def main():
    import numpy as np
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    assert OptInChecker().check(False).name=='DECLINED'
    os.environ['PEOPLE_COUNTER_WINDOWS_DESKTOP']='1'
    lost='--lost' in sys.argv
    with TemporaryDirectory(dir='.') as temp:
        folder=Path(temp).resolve()
        feeds=list(videos(folder,3 if lost else 1))
        files=[feed['source'] for feed in feeds]
        for i,feed in enumerate(feeds):
            feed['source']=i
        store=FixtureStorage()
        devices=[dict(index=i,key='fixture'+str(i),name='Test') for i in range(3)]
        def open_fleet():
            f=Fleet(folder/'auto.db',dict(feeds=feeds),True)
            f.cameras=CameraMap(f,lambda:devices)
            f.venue.staff.enable_storage(store)
            f.display=Preview()
            return f
        marks=[[130,110],[800,110],[800,450],[130,450]]
        anchors={str(i+1):dict(image=[[x,y+27*i] for x,y in marks],
                  floor=[[x*.75,y*.75] for x,y in marks],size=[960,540]) for i in range(3)}
        today=datetime.now().date()
        tomorrow=today+timedelta(days=1)
        hours=dict(first=str(tomorrow),last=str(tomorrow),days=[['00:00','23:59']]*7)
        # Move the parent clock to tomorrow at noon only after a full reopen.
        import time
        stamp=datetime.combine(tomorrow,datetime.min.time()).timestamp()+12*3600
        start=time.monotonic()
        def clock():
            return stamp+time.monotonic()-start
        class Clock(datetime):
            @classmethod
            def now(cls,tz=None):
                return cls.fromtimestamp(clock(),tz)
        f=open_fleet()
        try:
            for i,device in enumerate(f.cameras.scan(),1):
                f.cameras.bind(i,device)
            v=f.venue
            v.save(dict(DEFAULT,cameras=[1,2,3],anchors=anchors,hours=hours,size=[700,450],
                        boundary=[[345,80],[670,80],[670,410],[345,410]]))
            v.staff.store.add(v.key,closing_time(hours),descriptor(np.random.default_rng(77).integers(0,255,(62,62),np.uint8)))
            f.daily.enable(v.key,v.revision,*f.daily.proposal())
            assert f.daily.armed and not f.running
        finally:
            f.close()
        with patch('fleet.run_feed',partial(file_worker,files)),patch('daily.datetime',Clock),\
             patch('venue.datetime',Clock),patch('daily.time.time',side_effect=clock):
            f=open_fleet()
            try:
                wait(f,lambda:f.daily.phase=='Counting')
                assert len(f.running)==3 and f.venue.staff.automatic
                print('Scheduled start after reopen. Three workers ready, simulated storage unlocked.',flush=True)
                if lost:
                    lose_one(f)
                # A finished clip would start again. Unplug them all instead.
                devices.clear()
                wait(f,lambda:f.daily.phase=='Retrying',timeout=60)
                assert not f.venue.enabled and not f.venue.staff.gallery
                f.daily.disable()
                wait(f,lambda:not f.running)
                totals=f.venue.today()
                print('Scheduled files',totals,flush=True)
                assert lost or totals['entered']==totals['departed']==totals['complete']==1
                assert totals['merged'] and not totals['auto_in'] and not totals['auto_out']
                print('End of file paused group. No camera or biometric comparison. Telemetry declined.')
            finally:
                f.close()


if __name__=='__main__':
    main()
