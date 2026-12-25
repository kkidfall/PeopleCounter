"""Crash one disposable file worker. No physical cameras, staff or network sources."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from fleet import Fleet
from verify_booth import videos
from verify_endurance import Display
from verify_workers import wait


def main():
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    assert OptInChecker().check(False).name=='DECLINED'
    os.environ['PEOPLE_COUNTER_WINDOWS_DESKTOP']='1'
    with TemporaryDirectory(dir='.') as tmp:
        folder=Path(tmp).resolve()
        config=dict(feeds=list(videos(folder,cycles=2)))
        assert len(config['feeds'])==3 and all(Path(i['source']).is_file() and
            Path(i['source']).parent==folder for i in config['feeds'])
        db=folder/'sessions.db'
        f=Fleet(db,config,True)
        f.display=Display()
        try:
            ids={i:f.start(i) for i in (1,2,3)}
            wait(f,lambda:all(f.running[i]['last'] and f.display.frames[i] for i in ids))
            before=f.display.frames.copy()
            f.running[2]['process'].kill()
            wait(f,lambda:2 not in f.running)
            assert f.state(2)['history'][0]['result']=='Failed: worker exited'
            new=f.start(2)
            assert new!=ids[2]
            wait(f,lambda:all(f.display.frames[i]>before[i]+3 for i in ids))
            assert all(f.running[i]['id']==ids[i] for i in (1,3))
            print('Worker 2 exited and restarted manually. Uninterrupted runs 1 and 3.',
                  dict(before),'->',dict(f.display.frames))
        finally:
            f.close()
        other=Fleet(db,config,True)
        try:
            assert not other.running
            history=other.state(2)['history']
            assert len(history)==2 and history[1]['result']=='Failed: worker exited'
            assert OptInChecker().check(False).name=='DECLINED'
            print('Failure and restart history intact after reopen. Telemetry declined.')
        finally:
            other.close()


if __name__=='__main__':
    main()
