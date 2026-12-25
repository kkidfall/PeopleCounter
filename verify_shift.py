"""Accelerated offline counting control. All positions and textures are synthetic."""
from collections import deque
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from dashboard import booth_profiles
from fleet import Fleet
from staff_review import descriptor
from venue import DEFAULT


def simulate(database,automatic,*,hours=8):
    import numpy as np
    rng=np.random.default_rng(912)
    samples=[descriptor(rng.integers(15,230,(62,62),np.uint8)) for _ in range(3)]
    offsets={1:0,2:17,3:-14}
    floor=[[45,40],[590,40],[590,450],[45,450]]
    anchors={str(i):dict(image=[[x+dx,y] for x,y in floor],floor=floor,size=[640,480])
             for i,dx in offsets.items()}
    path=[60,80,105,126,141,155,178,205,228,250,251,255,250,229,200,175,150,124,106,90,68]
    plan=dict(DEFAULT,size=[640,480],boundary=[[130,35],[560,35],[560,440],[130,440]],
              cameras=list(offsets),anchors=anchors)
    now=10.
    start=datetime.now().replace(hour=8,minute=0,second=0,microsecond=0).timestamp()
    def fleet():
        return Fleet(database,booth_profiles(),True,clock=lambda:now,expandable=True)
    f=fleet()
    try:
        f.add_camera('Side camera',2)
        for i in offsets:
            key=f.db.execute('INSERT INTO runs(location,started) VALUES(?,?)',(i,start)).lastrowid
            f.running[i]=dict(id=key,dims=(640,480),commands=deque(),drawing=None,stop=None,last=now,process=None)
        v=f.venue
        def act(action,**kw):
            v.command(dict(action=action,event=v.key,revision=v.revision,**kw))
        act('save',plan=plan)
        act('start')
        r=v.staff
        if automatic:
            run=f.running[1]['id']
            r.request(1,run,'enroll',v.revision,8)
            r.receive(1,r.pending[1],now,samples[0])
            r.request(1,run,'automatic',v.revision)
            assert r.automatic
        if automatic:
            # Align the synthetic wall clock with the session that began above.
            r.wall_end=start+hours*3600
        with patch('venue.time.time',side_effect=lambda:start+now-10):
            for slot in range(hours*4):
                now=10.+slot*900
                for j,x in enumerate(path):
                    now+=.31
                    for i,dx in offsets.items():
                        # Only one view has a usable forward-facing observation.
                        queries=list(enumerate(samples)) if automatic and i==1+slot%3 and 6<=j<=9 else []
                        feet=[(x+dx,y,False) for y in (110,220,330)]
                        v.observe(i,v.revision,now,feet,r.epoch,queries)
                    v.tick()
                now+=2.1
                v.tick()
                assert not v.visits.items and r.automatic==automatic
            now=10+hours*3600
            v.tick()
            assert not (r.gallery or r.scanning or r.automatic)
            assert not automatic or not samples[0].any()
        history=v.history(v.key)
        assert len(history['slots'])==hours*4
        for slot in history['slots'].values():
            assert slot['entered']==slot['departed']==slot['complete']==3-int(automatic)
            assert slot['staff_in']==slot['staff_out']==slot['auto_in']==slot['auto_out']==int(automatic)
        totals=next(iter(history['days'].values()))
    finally:
        f.running.clear()
        f.close()
    other=fleet()
    try:
        assert not other.venue.staff.gallery and not other.venue.enabled
        assert other.venue.history(other.venue.key)==history
    finally:
        other.close()
    print('Auto',automatic,{key:int(totals[key]) for key in
          ('entered','departed','staff_in','staff_out','complete','uncertain','merged')})


if __name__=='__main__':
    with TemporaryDirectory(dir='.') as folder:
        for mode in (False,True):
            simulate(Path(folder)/f'{mode}.db',mode)
        print('Accelerated 12-hour visitor-only rehearsal')
        simulate(Path(folder)/'long.db',False,hours=12)
