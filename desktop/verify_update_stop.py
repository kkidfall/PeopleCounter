"""Check the updater's real idle check and shutdown against an isolated packaged engine."""
import http.client
import json
import os
from pathlib import Path
import runpy
import socket
import subprocess
import sys
import tempfile
import threading
import time

root=Path(__file__).resolve().parents[1]
resources=Path(sys.executable).resolve().parents[2]
if resources.name!='Resources' or not resources.is_relative_to(root):
    raise SystemExit('Use the extracted project Mac Python.')
entry=resources/'app/entry.py'
update=runpy.run_path(str(entry.with_name('mac_update.py')))


def api(path,data=None):
    conn=http.client.HTTPConnection('127.0.0.1',8766,timeout=5)
    try:
        conn.request('POST' if data else 'GET',path,body=json.dumps(data) if data else None,
                     headers={'Origin':'http://127.0.0.1:8766','Content-Type':'application/json','X-Station-Read':'1'})
        res=conn.getresponse()
        assert res.status==200,res.status
        return json.loads(res.read())
    finally:
        conn.close()


with tempfile.TemporaryDirectory(dir=root/'build') as home, tempfile.TemporaryDirectory(dir=root/'build') as temp:
    host,child=socket.socketpair()
    proc=subprocess.Popen([sys.executable,'-I','-S','-B',entry,'--native-window'],stdin=child,
                          stdout=subprocess.PIPE,cwd=home,env=dict(os.environ,HOME=home,TMPDIR=temp))
    child.close()
    try:
        assert proc.stdout.readline()==b'PC_READY\n'
        waiter=threading.Thread(target=proc.wait,daemon=True)
        waiter.start()
        profile=api('/state')['locations'][0]
        assert profile['camera'] is None and profile['name']=='Demo'
        run=api('/start',{'id':profile['id']})['id']
        try:
            update['stop_backend'](proc.pid)
        except update['UpdateError'] as error:
            assert 'Stop all sessions' in str(error)
        else:
            raise RuntimeError('Update was allowed during a demo')
        assert api('/state')['active']['id']==run
        api('/stop',{'id':run})
        for _ in range(80):
            if api('/state')['active'] is None:
                break
            time.sleep(.05)
        update['stop_backend'](proc.pid)
        waiter.join(timeout=1)
        assert proc.returncode==0,proc.returncode
        print('Real packaged update handoff passed. Active demo blocked. Idle backend exited cleanly.')
    finally:
        host.close()
        if proc.poll() is None:
            proc.terminate()
            proc.wait(8)
