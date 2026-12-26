"""Exercise the two packaged engines on one disposable synthetic booth database."""
import json
from pathlib import Path
from datetime import datetime,timedelta
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parents[1]
OLD='0.9.14'
NEW='0.9.15'


def engine(version):
    return ROOT/'dist'/version/'People Counter.app/Contents/Resources/engine/bin/python3.12'


def trial(mode,path):
    version=OLD if mode=='seed' else NEW
    assert Path(sys.executable).resolve()==engine(version).resolve()
    assert path.resolve().is_relative_to(ROOT/'build')
    app=engine(version).parents[2]/'app'
    runpy.run_path(str(app/'entry.py'))['disable_telemetry']()
    from dashboard import booth_profiles
    from fleet import Fleet
    from venue import DEFAULT
    from visits import Totals
    from devices import CameraMap
    from show_staff import closing_time
    import numpy as np

    if path.name=='scheduled.db':
        scheduled_trial(mode,path)
        return

    class TestData:
        label='Fixture'
        reads=0
        def add(self,ref,raw):
            assert mode=='seed'
            with (path.parent/'generated-pattern').open('xb') as fp:
                fp.write(raw)

        def read(self,ref):
            self.reads+=1
            return bytearray((path.parent/'generated-pattern').read_bytes())

        def remove(self,ref):
            raise AssertionError('Unexpected removal of a live fixture')

    def unexpected(*args,**kwargs):
        raise AssertionError('Unexpected attempt to access a camera')

    fixture=TestData()
    team=path.name=='team.db'
    pattern=np.zeros((25,59),dtype=np.uint8)
    pattern[:,10]=144
    f=Fleet(path,booth_profiles(),True,expandable=True)
    try:
        assert Path(sys.modules['venue'].__file__).parent==app
        v=f.venue
        f.start=unexpected
        if team:
            f.cameras=CameraMap(f,unexpected)
            v.staff.enable_storage(fixture)
        if mode=='seed':
            box=[[45,40],[590,40],[590,450],[45,450]]
            plan=dict(DEFAULT,name='Demo event',size=[640,480],cameras=[1],boundary=box,
                      pins={'1':[22,65]},anchors={'1':dict(image=box,floor=box,size=[640,480])})
            if team:
                now=datetime.now()
                first=now-timedelta(minutes=5)
                last=now+timedelta(days=2)
                window=[first.strftime('%H:%M'),(now+timedelta(hours=1)).strftime('%H:%M')]
                plan.update(hours=dict(first=str(first.date()),last=str(last.date()),days=[window]*7))
                f.cameras.bind(1,dict(key='generated-device',name='Simulated'))
            v.save(plan)
            if team:
                v.staff.store.add(v.key,closing_time(plan['hours']),pattern)
            t=Totals()
            t.delta.update(entered=15,departed=14,auto_in=1,staff_in=1)
            t.heat[(1,2)]=[4,9.1,0,0]
            t.products['Display']=[4,8.4]
            v.record(1800000000,t)
            slot=next(iter(v.history(1)['slots']))
            v.correct(dict(inside=True,slot=slot,undo=False,restore=True))
            v.correct(dict(inside=False,slot=slot,undo=False))
            # Use the previous package's own check schema. A generated ready
            # camera supplies only the state needed to record a rehearsal.
            import rehearsal
            f.running[1]=dict(id=1,dims=(640,480),drawing=None,stop=None,last=f.clock())
            v.enabled=True
            try:
                v.testing=rehearsal.begin(v,'mixed',1)
                rehearsal.add(v.testing,dict(action='tap',inside=True),f.clock())
                v.testing['actual'].append((f.clock(),True))
                v.end_test()
                assert v.state()['check']['trial']['reason']==''
            finally:
                f.running.pop(1)
                v.enabled=False
            f.health.save(dict(camera=1,processor='CPU',lens=0,adaptive=False,reconnect=False,focus=[15,5,95,95]))
        elif team:
            f.tick()
            assert not f.daily.armed and not f.running and not v.enabled
            assert not fixture.reads and not v.staff.scanning and not v.staff.gallery
            assert v.state()['daily'].get('digest') and not fixture.reads
            samples=v.staff.store.load(v.key)
            assert len(samples)==1 and np.array_equal(pattern,samples[0])
        else:
            from show_staff import WindowsData
            # Empty index. No enrollment, data protection calls, or Keychain access.
            v.staff.enable_storage(WindowsData(path.parent))
            assert not v.staff.saved() and not v.staff.scanning and not v.enabled
            assert not (path.parent/'staff-private').exists()
            assert v.state()['check']['staff']['manual']==0 and not f.daily.armed
        record=dict(plan=v.plan,history=v.history(v.key,True),check=v.state()['check'],
                    profile=f.health.options[1],grid=v.grid)
        row=next(iter(record['history']['slots'].values()))
        assert row['entered']==16 and row['departed']==13
        assert row['restored_in']==1 and row['moved_out']==1 and record['check']['f1']==100
        print(json.dumps(record,sort_keys=True))
    finally:
        f.close()


def scheduled_trial(mode,path):
    # Reopen a previously approved show across packaged versions. All source
    # identities, records and times are generated inside the disposable trial.
    from show_staff import checked_id

    class Records:
        label='Simulated storage'
        reads=0

        def file(self,ref):
            return path.parent/('fixture-'+checked_id(ref))

        def add(self,ref,value):
            assert mode=='seed'
            with self.file(ref).open('xb') as fp:
                fp.write(value)

        def read(self,ref):
            self.reads+=1
            return bytearray(self.file(ref).read_bytes())

        def remove(self,ref):
            self.file(ref).unlink(missing_ok=True)

    kit=runpy.run_path(str(ROOT/'desktop/rehearse_schedule.py'))
    count=lambda:len(list(path.parent.glob('fixture-*')))
    print(json.dumps(kit['run'](mode,path,Records(),count)))


if __name__=='__main__':
    if len(sys.argv)==1:
        with TemporaryDirectory(dir=ROOT/'build') as folder:
            def inspect(version,mode,name='fixture.db'):
                return json.loads(subprocess.check_output([engine(version),'-I','-S','-B',__file__,
                                                          mode,str(Path(folder)/name)]))
            def carried(record):
                # 0.9.15 gives a plan saved by 0.9.14 an empty list of object placements. Nothing else may change.
                assert 'objects' not in record['plan']
                return dict(record,plan=dict(record['plan'],objects={}))
            old=inspect(OLD,'seed')
            assert carried(old)==inspect(NEW,'open')==inspect(NEW,'reopen')
            team=inspect(OLD,'seed','team.db')
            assert carried(team)==inspect(NEW,'open','team.db')==inspect(NEW,'reopen','team.db')
            for mode,phase in runpy.run_path(str(ROOT/'desktop/rehearse_schedule.py'))['PHASES'].items():
                assert inspect(OLD if mode=='seed' else NEW,mode,'scheduled.db')==phase
            print('Existing approval preserved. Skip, wait, missing device, three simulated cameras, staff startup, recovery and expiry passed.')
            print('Existing generated enrollment preserved. No approval, unlock, device access or automatic start on migration.')
            print('Packaged',OLD,'to',NEW,'and reopen passed. Map, coverage, focus, counts, corrections, heat, products and legacy score identical.')
    else:
        trial(sys.argv[1],Path(sys.argv[2]))
