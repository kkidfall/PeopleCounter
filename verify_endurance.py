"""Offline, real-time map stability control on three generated local files.

The camera workers and model are real. All three views use the same public
photo at known offsets. This cannot measure crowd accuracy or USB health.
"""
from collections import Counter
import os
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
import time

from fleet import Fleet
from venue import DEFAULT
from verify_booth import videos
from verify_workers import wait

CYCLES=14


class Display:
    def __init__(self):
        self.frames=Counter()

    def push(self,slot,run,jpeg,labels=()):
        if jpeg:
            self.frames[slot]+=1


def main():
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    assert OptInChecker().check(False).name=='DECLINED'
    os.environ['PEOPLE_COUNTER_WINDOWS_DESKTOP']='1'
    with TemporaryDirectory(dir='.') as temp:
        folder=Path(temp).resolve()
        feeds=list(videos(folder,cycles=CYCLES))
        assert len(feeds)==3 and all(Path(f['source']).is_file() and
            Path(f['source']).parent==folder for f in feeds)
        db=folder/'sessions.db'
        config=dict(feeds=feeds)
        ids=[1,2,3]
        f=Fleet(db,config,True)
        f.display=Display()
        try:
            v=f.venue
            marks=[[130,110],[800,110],[800,450],[130,450]]
            anchors={str(i):dict(image=[[x,y+27*(i-1)] for x,y in marks],
                     floor=[[x*.75,y*.75] for x,y in marks],size=[960,540]) for i in ids}
            v.save(dict(DEFAULT,cameras=ids,anchors=anchors,size=[700,450],
                        boundary=[[345,80],[670,80],[670,410],[345,410]]))
            for i in ids:
                f.start(i)
            wait(f,lambda:all(v.ready(i) for i in ids))
            assert all(f.running[i]['process'].is_alive() for i in ids)
            v.start_map(recover=True)
            print('Three concurrent CPU workers using generated videos. Telemetry declined.',flush=True)
            start=time.monotonic()
            timings=[]
            while f.running:
                f.tick()
                elapsed=time.monotonic()-start
                if elapsed>360:
                    raise RuntimeError('Playback timeout')
                if elapsed>=10*(len(timings)+1):
                    info=v.state()['timing']
                    timings.append(info)
                    print(round(elapsed),'s',v.today()['entered'],v.today()['departed'],info,flush=True)
                time.sleep(.01)
            stats=v.history(v.key)
            for i in ids:
                assert f.state(i)['history'][0]['result']=='Finished' and f.display.frames[i]>0
            print('Finished',round(elapsed,2),'s. Preview frames',dict(f.display.frames))
            print('Median aligned updates/s',median(t['aligned'] for t in timings),
                  'over',len(timings),'ten-second readings')
            counts={k:sum(r.get(k,0) for r in stats['slots'].values()) for k in
                    ('entered','departed','complete','merged','uncertain','dropped','recovered_in','recovered_out')}
            print('Expected',CYCLES,'in and out. Observed',counts,flush=True)
        finally:
            f.close()
        other=Fleet(db,config,True)
        try:
            assert other.venue.history(other.venue.key)==stats
            assert not other.running and not other.venue.enabled
            assert OptInChecker().check(False).name=='DECLINED'
            print('Restart verified. No physical device, network feed or staff comparison.')
            assert counts['entered']==counts['departed']==counts['complete']==CYCLES and not counts['dropped']
        finally:
            other.close()


if __name__=='__main__':
    main()
