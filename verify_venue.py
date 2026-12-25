"""Offline full inference through the event map. Use project fixtures only."""
from pathlib import Path
import os
from tempfile import TemporaryDirectory

from fleet import Fleet
from verify_booth import videos,Preview
from verify_workers import wait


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
        ids=[1,2,3]
        def act(action,**fields):
            a.apply(dict(action=action,revision=a.revision,**fields))
        def event(action,**fields):
            return f.venue.command(dict(action=action,event=f.venue.key,revision=f.venue.revision,**fields))
        try:
            runs={i:f.start(i) for i in ids}
            wait(f,lambda:len(a.state()['choices'])==3)
            marks=[(130,110),(800,110),(800,450),(130,450)]
            for pair in ([1,2],[2,3]):
                act('begin',method='landmarks',ids=pair,runs=[runs[i] for i in pair])
                for i in pair:
                    for x,y in marks:
                        f.edit_spot(i,runs[i],('mouse',[x/959,(y+27*(i-1))/539]*2))
                wait(f,lambda:a.fit and a.fit['matches']==4)
                act('apply',count=4,confirmed=True)
            event('save',plan=dict(f.venue.plan,cameras=ids,size=[700,450],
                                    boundary=[[345,80],[670,80],[670,410],[345,410]],
                                    areas=[dict(name='Display',kind='product',points=[[400,120],[620,120],[620,400],[400,400]])]))
            event('mark',camera=1,run=runs[1])
            for x,y in marks:
                f.edit_spot(1,runs[1],('mouse',[x/959,y/539]*2))
            wait(f,lambda:len(f.venue.mark['image'])==4)
            event('register',camera=1,run=runs[1],image=f.venue.mark['image'],
                  floor=[[x*.75,y*.75] for x,y in marks])
            assert set(f.venue.maps)==set(ids)
            event('start')
            wait(f,lambda:not f.running,timeout=45)
            totals=f.venue.today()
            print('Three local file workers on one plan',totals)
            for i in ids:
                assert f.state(i)['history'][0]['result']=='Finished'
            assert totals['entered']==totals['departed']==totals['complete']==1
            assert totals['merged']>0
            stats=event('history',key=f.venue.key)
            assert any(r['heat'] and r['products'] for r in stats['slots'].values())
            event('pause')
        finally:
            f.close()
        other=Fleet(db,config,True)
        try:
            assert other.venue.today()==totals
            assert not other.venue.enabled and not other.running
            assert len(other.venue.maps)==3
            print('Verified restart, saved mappings, product visits and grid history')
        finally:
            other.close()


if __name__=='__main__':
    main()
