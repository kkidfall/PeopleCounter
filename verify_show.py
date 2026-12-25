"""Accelerated three-day trial. Synthetic textures, views and protected storage."""
from collections import deque
from datetime import datetime,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from dashboard import booth_profiles
from fleet import Fleet
from devices import CameraMap
from staff_review import descriptor
from venue import DEFAULT


class FixtureStorage:
    """In-process fixture only. No Keychain calls, DPAPI, or files."""
    label='Simulated storage'

    def __init__(self):
        self.data={}
        self.reads=0

    def add(self,ref,raw):
        assert ref not in self.data
        self.data[ref]=raw.copy()

    def read(self,ref):
        self.reads+=1
        if ref not in self.data:
            raise OSError('Missing synthetic sample')
        return self.data[ref].copy()

    def remove(self,ref):
        self.data.pop(ref,None)


def run(database,scheduled=False):
    import numpy as np
    rng=np.random.default_rng(731)
    samples=[descriptor(rng.integers(15,230,(62,62),np.uint8)) for _ in range(3)]
    cameras={1:0,2:17,3:-14}
    floor=[[45,40],[590,40],[590,450],[45,450]]
    anchors={str(i):dict(image=[[x+dx,y] for x,y in floor],floor=floor,size=[640,480])
             for i,dx in cameras.items()}
    path=[60,80,105,126,141,155,178,205,228,250,251,255,250,229,200,175,150,124,106,90,68]
    start=datetime(2027,2,15,9)
    deadline=int((start+timedelta(days=2,hours=8)).timestamp())
    plan=dict(DEFAULT,size=[640,480],boundary=[[130,35],[560,35],[560,440],[130,440]],
              cameras=list(cameras),anchors=anchors,
              hours=dict(first='2027-02-15',last='2027-02-17',days=[['09:00','17:00']]*7))
    now=start.timestamp()

    class Clock(datetime):
        @classmethod
        def now(cls,tz=None):
            return cls.fromtimestamp(now,tz)

    store=FixtureStorage()
    def open_fleet():
        f=Fleet(database,booth_profiles(),True,clock=lambda:now,expandable=True)
        if scheduled:
            f.cameras=CameraMap(f,lambda:[dict(index=i-1,key='sim'+str(i),name='Simulated') for i in cameras])
            def start_camera(i,selection=None):
                f.cameras.for_start(i,selection)
                key=f.db.execute('INSERT INTO runs(location,started) VALUES(?,?)',(i,now)).lastrowid
                f.running[i]=dict(id=key,dims=(640,480),commands=deque(),drawing=None,stop=None,last=now,process=None)
                return key
            f.start=start_camera
            f.stop=lambda run,i,**kw:f._finish(i,'Stopped')
        f.venue.staff.enable_storage(store)
        return f

    with patch('venue.time.time',side_effect=lambda:now),patch('venue.datetime',Clock),patch('daily.datetime',Clock):
        for day in range(3):
            now=(start+timedelta(days=day)).timestamp()
            f=open_fleet()
            try:
                if not day:
                    f.add_camera('Side camera',2)
                v=f.venue
                def act(action,**kw):
                    return v.command(dict(action=action,event=v.key,revision=v.revision,**kw))
                for i in cameras:
                    if scheduled:
                        if not day:
                            f.start(i)
                        continue
                    key=f.db.execute('INSERT INTO runs(location,started) VALUES(?,?)',(i,now)).lastrowid
                    f.running[i]=dict(id=key,dims=(640,480),commands=deque(),drawing=None,stop=None,last=now,process=None)
                if not day:
                    act('save',plan=plan)
                if not scheduled or not day:
                    act('start')
                r=v.staff
                assert not r.scanning and not r.gallery and store.reads==day*(2 if scheduled else 1)
                if not day or not scheduled:
                    job=f.running[1]['id']
                if not day:
                    r.request(1,job,'show-enroll',v.revision,deadline)
                    r.receive(1,r.pending[1],now,samples[0].copy())
                assert len(r.saved())==1
                if scheduled:
                    if not day:
                        f.daily.enable(v.key,v.revision,*f.daily.proposal())
                    else:
                        f.daily.tick()
                    assert len(f.running)==3 and f.daily.phase=='Counting'
                else:
                    r.request(1,job,'show-automatic',v.revision,deadline)
                assert r.automatic and store.reads==(day+1)*(2 if scheduled else 1)
                def tick():
                    if scheduled:
                        for name in f.links:
                            f.links[name]=now
                        for run in f.running.values():
                            run['last']=now
                        f.daily.tick()
                    v.tick()
                for slot in range(32):
                    now=(start+timedelta(days=day,minutes=15*slot)).timestamp()
                    for j,x in enumerate(path):
                        now+=.31
                        for i,dx in cameras.items():
                            queries=list(enumerate(samples)) if i==1+slot%3 and 6<=j<=9 else []
                            feet=[(x+dx,y,False) for y in (110,220,330)]
                            v.observe(i,v.revision,now,feet,r.epoch,queries)
                        tick()
                    now+=2.1
                    tick()
                    assert not v.visits.items
                t=v.today()
                assert t['entered']==t['departed']==t['complete']==64
                assert t['auto_in']==t['auto_out']==32
                print('Day',day+1,'visitor',t['entered'],t['departed'],'staff',t['staff_in'],t['staff_out'])
                if day==0 or scheduled and day==1:
                    now=(start+timedelta(days=day,hours=8)).timestamp()
                    tick()
                    if scheduled:
                        assert not f.running and f.daily.armed
                    assert not r.scanning and not r.gallery and store.data
            finally:
                f.running.clear()
                f.close()
        assert store.data
        now=deadline+1
        f=open_fleet()
        try:
            f.daily.tick()
            assert not f.daily.armed
            h=f.venue.history(f.venue.key)
            assert len(h['slots'])==96 and len(h['days'])==3
            assert not store.data and not f.venue.staff.saved()
            assert not f.venue.staff.scanning and not f.venue.staff.gallery
        finally:
            f.close()
    print('One enrollment,', 'one approval and three scheduled starts' if scheduled else 'three manual activations', ', 96 intervals, expired during shutdown. Storage simulated.')


if __name__=='__main__':
    with TemporaryDirectory(dir='.') as folder:
        run(Path(folder)/'show.db')
        run(Path(folder)/'daily.db',True)
