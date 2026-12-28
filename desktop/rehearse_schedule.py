"""Disposable cross-process schedule test, with a clock and three fake devices."""
from collections import deque
from datetime import datetime
from unittest.mock import patch

PHASES={'seed':'Stopped today','skipped':'Stopped today','before':'Waiting',
        'missing':'Counting','opening':'Counting','expired':'Off'}


def run(mode,path,store,record_count):
    if not __debug__:
        raise RuntimeError('Run the kit with checks enabled.')
    from dashboard import booth_profiles
    from devices import CameraMap
    from fleet import Fleet
    from show_staff import closing_time
    from venue import DEFAULT
    import numpy as np

    when={'seed':(15,9),'skipped':(15,11),'before':(16,8),'missing':(16,9),'opening':(16,10),'expired':(17,17)}
    now=datetime(2027,2,*when[mode]).timestamp()
    class Clock(datetime):
        @classmethod
        def now(cls,tz=None):
            return cls.fromtimestamp(now,tz)

    with patch('venue.time.time',return_value=now),patch('venue.datetime',Clock),patch('daily.datetime',Clock):
        f=Fleet(path,booth_profiles(),True,clock=lambda:now,expandable=True)
        devices=[dict(index=i,key=f'fixture-{i}',name='Generated') for i in range(3)]
        if mode=='missing':
            devices.pop()
        f.cameras=CameraMap(f,lambda:devices)
        starts=[]
        def start(i,selection=None):
            starts.append(i)
            f.cameras.for_start(i,selection)
            run=f.db.execute('INSERT INTO runs(location,started) VALUES(?,?)',(i,now)).lastrowid
            f.running[i]=dict(id=run,dims=(640,480),commands=deque(),drawing=None,
                              stop=None,last=now,process=None)
            return run
        f.start=start
        f.stop=lambda run,i,**kw:f._finish(i,'Stopped')
        try:
            v=f.venue
            v.staff.enable_storage(store)
            if mode=='seed':
                f.add_camera('Side',2)
                box=[[45,40],[590,40],[590,450],[45,450]]
                hours=dict(first='2027-02-15',last='2027-02-17',days=[['09:00','17:00']]*7)
                anchors={str(i):dict(image=box,floor=box,size=[640,480]) for i in (1,2,3)}
                for i in (1,2,3):
                    start(i)
                v.save(dict(DEFAULT,size=[640,480],cameras=[1,2,3],boundary=box,hours=hours,anchors=anchors))
                v.start_map()
                pattern=np.zeros((25,59),dtype=np.uint8)
                pattern[:,10]=144
                v.staff.store.add(v.key,closing_time(hours),pattern)
                f.daily.enable(v.key,v.revision,*f.daily.proposal())
                assert f.daily.phase=='Counting' and v.staff.automatic
                f.daily.stop_today()
                starts.clear()
            f.daily.tick()
            if mode=='opening':
                assert sorted(starts)==[1,2,3] and v.enabled and v.staff.automatic
                assert store.reads==2 and f.daily.phase=='Counting'
                # A live feed disappears. The others must keep counting with staff
                # exclusion on, and the lost one must come back by itself.
                f._finish(2,'Failed: simulated loss')
                f.daily.tick()
                assert set(f.running)=={1,3} and v.enabled and v.staff.gallery
                assert f.daily.phase=='Counting' and v.staff.automatic
                now+=11
                for name in f.links:
                    f.links[name]=now
                for job in f.running.values():
                    job['last']=now
                f.daily.tick()
                f.daily.tick()
                assert sorted(starts)==[1,2,2,3] and set(f.running)==f.daily.live=={1,2,3}
                assert v.staff.automatic and f.daily.phase=='Counting' and store.reads==2
            elif mode=='missing':
                # One camera is unplugged at opening. The other two count.
                assert set(f.running)=={1,2} and v.enabled and v.staff.automatic
                assert store.reads==2 and [row['camera'] for row in f.daily.state()['out']]==[3]
            else:
                assert not starts and not f.running and not v.enabled and not v.staff.scanning
                assert not v.staff.gallery
                if mode!='seed':
                    assert store.reads==0
            assert f.daily.armed==(mode!='expired')
            assert record_count()==(0 if mode=='expired' else 2)
            return f.daily.phase
        finally:
            f.close()
