"""Exercise a private Mac build over loopback, with synthetic sources only."""
from contextlib import contextmanager
import http.client
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
EXE=Path(sys.argv[1]).resolve()
if not EXE.is_relative_to(ROOT) or EXE.name != 'PeopleCounter':
    raise SystemExit('Pass the launcher inside the locally extracted test build')


def request(path, data=None, headers=None, expected=200):
    c=http.client.HTTPConnection('127.0.0.1',8766,timeout=3)
    try:
        h={'Origin':'http://127.0.0.1:8766','X-Station-Read':'1','Content-Type':'application/json'}
        h.update(headers or {})
        c.request('POST' if data else 'GET',path,body=json.dumps(data) if data else None,headers=h)
        r=c.getresponse()
        raw=r.read()
        if r.status!=expected:
            raise RuntimeError((r.status,path,raw[:180]))
        return json.loads(raw) if r.getheader('Content-Type').startswith('application/json') else raw
    finally:
        c.close()


@contextmanager
def launch(home,*args):
    env=dict(os.environ,HOME=home,TMPDIR=home)
    proc=subprocess.Popen([str(EXE),'--no-browser',*args],cwd=home,env=env,stdout=subprocess.PIPE,text=True)
    try:
        if '127.0.0.1:8766' not in proc.stdout.readline():
            raise RuntimeError('App did not bind the test port')
        yield
        request('/quit',{'confirm':'quit'})
        if proc.wait(timeout=15) != 0:
            raise RuntimeError('Abnormal exit')
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=10)


with tempfile.TemporaryDirectory(dir=ROOT/'.local/packaging') as home:
    with launch(home):
        assert b'People Counter' in request('/')
        assert b'booths' in request('/panel.js')
        state=request('/state')
        assert state['desktop'] and state['active'] is None and state['demoScene']['elapsed'] is None
        assert not state['history'] and not state['spots']['items']
        default=state['locations'][0]
        if default['camera'] is not None or default['name']!='Demo':
            raise RuntimeError('Demo profile missing')
        multi=request('/state',headers={'X-Station-Mode':'booths'})
        assert multi['alignment']['plan'] is None and not multi['schedule']['enabled']
        assert b'floorPlan' in request('/') and b'saveCounts' in request('/panel.js')
        assert len(multi['locations'])==2 and all(x['status']=='Stopped' for x in multi['locations'])
        assert multi['devicePicker']
        assert request('/profile-name',{'name':'QA booth','id':1},{'X-Station-Mode':'booths'})['id']
        request('/profile-name',{'name':'QA booth','id':2},{'X-Station-Mode':'booths'},400)
        request('/quit',{'confirm':'quit'},{'Origin':'null'},403)
        print('Dashboard, stopped booth slots, invalid origin rejection OK')
        key=request('/start',{'id':default['id']})['id']
        for _ in range(100):
            time.sleep(.1)
            current=request('/state')['active']
            if current is None or current['entered'] and current['departed']:
                break
        if current is None or not current['entered'] or not current['departed']:
            raise RuntimeError('Synthetic preview failed '+str(request('/state')['history'][:1]))
        assert request('/state')['demoScene']['elapsed']>0
        request('/edit',{'location':default['id'],'id':key,'action':'add','name':'West'})
        for _ in range(25):
            if request('/state')['spots']['drawing']=='West':
                break
            time.sleep(.05)
        assert request('/state')['spots']['drawing']=='West'
        request('/edit',{'location':default['id'],'id':key,'action':'cancel'})
        request('/stop',{'id':key})
        for _ in range(50):
            time.sleep(.1)
            if request('/state')['active'] is None:
                break
    with launch(home):
        assert request('/state',headers={'X-Station-Mode':'booths'})['locations'][0]['name']=='QA booth'
        history=request('/state')['history'][0]
        assert history['id']==key and history['result']=='Stopped'
        print('Demo preview and restart persistence',history['entered'],'in',history['departed'],'out')
        for fmt in ('csv','json'):
            report=request('/report',{'location':1,'period':0,'format':fmt})['id']
            assert report['count']==1 and 'sample_camera' in report['content']
        # Choose a synthetic shift spanning now, including around midnight.
        from datetime import datetime,timedelta
        now=datetime.now()
        start=now-timedelta(minutes=3)
        end=now+timedelta(minutes=3)
        hours={'location':1,'days':[None]*7}
        hours['days'][start.weekday()]=[start.strftime('%H:%M'),end.strftime('%H:%M')]
        for action in ('save','enable'):
            request('/schedule',{**hours,'action':action})
        for _ in range(60):
            time.sleep(.1)
            state=request('/state')
            if state['active'] and state['active']['status']=='Online':
                break
        assert state['active'] and state['active']['location']==1 and state['active']['status']=='Online'
        request('/schedule',{'action':'disable','location':1})
        for _ in range(50):
            time.sleep(.1)
            if request('/state')['active'] is None:
                break
        assert request('/state')['active'] is None
        print('CSV, JSON and scheduled demo start/stop OK')
    with launch(home,'--demo'):
        state=request('/state')
        assert state['mode']=='simulation'
        request('/stop',{'id':state['active']['id'],'location':1})
        assert request('/state')['active'] is None
        print('Fleet simulation start/stop OK')
    print('All three processes quit cleanly.')
