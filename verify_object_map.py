"""Offline positive control: two file feeds matched by objects place a walker on the booth map.

Uses the imaginary room from verify_objects. Six of the ten matched details are marked on the
plan. Nothing at ground level is marked, and the walker's position comes from the top of the
detected box in both views.
"""
from pathlib import Path
import os
from tempfile import TemporaryDirectory

from fleet import Fleet
from verify_objects import DETAILS, SIZE, videos, views
from verify_three import Preview
from verify_workers import wait

ROOM=[400,560]                                      # cm
BOOTH=[[200,160],[390,160],[390,360],[200,360]]     # the walker crosses its left edge at x = 2 m
MARKED=(1,2,3,5,7,9)
WALK=(110,290,260)                                  # from x, to x, at y, in cm on a plan seen from above


def main():
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    assert OptInChecker().check(False).name=='DECLINED'
    os.environ['PEOPLE_COUNTER_WINDOWS_DESKTOP']='1'
    with TemporaryDirectory(dir='.') as temp:
        folder=Path(temp).resolve()
        config={'feeds':list(videos(folder))}
        db=folder/'event.db'
        f=Fleet(db,config,True)
        f.display=Preview()
        a=f.alignment
        ids=[1,2]
        def act(action,**fields):
            a.apply(dict(action=action,revision=a.revision,**fields))
        def event(action,**fields):
            return f.venue.command(dict(action=action,event=f.venue.key,revision=f.venue.revision,**fields))
        try:
            runs={i:f.start(i) for i in ids}
            wait(f,lambda:len(a.state()['choices'])==2)
            act('begin',method='landmarks',ids=ids,runs=[runs[i] for i in ids])
            for i,view in views().items():
                for detail in DETAILS:
                    x,y=view.pixel(detail)
                    f.edit_spot(i,runs[i],('mouse',[x/959,y/539]*2))
            wait(f,lambda:a.fit and a.fit['matches']==len(DETAILS))
            assert a.fit['model']=='Objects'
            act('apply',count=len(DETAILS),confirmed=True)
            event('save',plan=dict(f.venue.plan,cameras=ids,size=ROOM,boundary=BOOTH))
            assert not f.venue.maps
            event('place',pair=ids,runs=[runs[i] for i in ids])
            mark=f.venue.mark
            floor={str(n):[round(DETAILS[n-1][0]*100,1),round(ROOM[1]-DETAILS[n-1][1]*100,1)] for n in MARKED}
            event('register',camera=mark['camera'],run=mark['run'],floor=floor)
            state=f.venue.state()
            assert set(state['maps'])==set(ids) and state['pairs'][0]['placed']
            print('Placed by objects',state['maps'][1]['fit'],flush=True)
            event('start')
            dots=[]
            def finished():
                dots.extend((d['x'],d['y']) for d in f.venue.state()['dots'])
                return not f.running
            wait(f,finished,timeout=45)
            totals=f.venue.today()
            for i in ids:
                assert f.state(i)['history'][0]['result']=='Finished'
            assert dots
            xs,ys=zip(*dots)
            print('Walker on the plan: x',round(min(xs)),'to',round(max(xs)),'cm, y',round(min(ys)),'to',round(max(ys)),
                  'cm. True path: x',WALK[0],'to',WALK[1],'at y',WALK[2])
            print('Map totals',{k:totals[k] for k in ('entered','departed','complete')})
            assert abs(min(xs)-WALK[0])<45 and abs(max(xs)-WALK[1])<45
            assert all(abs(y-WALK[2])<45 for y in ys)
            assert totals['entered']==totals['departed']==1
            event('pause')
        finally:
            f.close()
        other=Fleet(db,config,True)
        try:
            assert other.venue.today()==totals
            assert set(other.venue.maps)==set(ids) and other.venue.pairs
            print('Verified restart with the saved object placement')
        finally:
            other.close()


if __name__=='__main__':
    main()
