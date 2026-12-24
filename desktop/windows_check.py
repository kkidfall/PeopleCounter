"""Local Windows test kit. Only request the built-in synthetic demo on fresh data."""
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import threading


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def verify_files(root):
    count=0
    for line in (root/'SHA256SUMS').read_text(encoding='utf-8').splitlines():
        expected, name=line.split('  ',1)
        with (root/name).open('rb') as file:
            require(hashlib.file_digest(file,'sha256').hexdigest()==expected,
                    'Package mismatch. Extract a fresh copy of the ZIP.')
        count+=1
    cfg=json.loads((root/'resources/app/package.json').read_text(encoding='utf-8'))
    require(cfg['desktopProtocol']==2 and count>0,'Incompatible package')
    print('People Counter',cfg['version'],'- verified',count,'files',flush=True)


def check_channel(child):
    def receive(size):
        data=child.stdout.read(size)
        require(len(data)==size,'Early engine exit. Check Windows runtime prerequisites.')
        return data

    hello=b'PC_DESKTOP_2\n'
    require(receive(len(hello))==hello,'Missing private handshake')
    seq=0
    sessions=[]

    def packet():
        slot,run,size,extra=struct.unpack('!IQII',receive(20))
        require(size<=32*1024*1024 and extra<=32768,'Invalid response length')
        labels=receive(extra)
        data=receive(size)
        if slot==0xffffffff:
            require(run==seq and not extra,'Unexpected reply')
            reply=json.loads(data)
            require(reply['status']==200,'Engine refused test request')
            return reply['data']
        if size:
            require(slot==0 and data.startswith(b'\xff\xd8') and json.loads(labels)[0]['name']=='Primary',
                    'Expected the labeled synthetic preview')
            sessions.append(run)
        return None

    def call(mode,path,body=None):
        nonlocal seq
        seq+=1
        child.stdin.write(json.dumps(dict(seq=seq,mode=mode,path=path,body=body)).encode()+b'\n')
        child.stdin.flush()
        while (response:=packet()) is None:
            pass
        return response

    state=call('booths','/state')
    require(all(state.get(k) for k in ('native','embedded','devicePicker','boothSwitch')),
            'Embedded camera controls missing')
    print('Private engine and camera picker ready',flush=True)
    inventory=call('booths','/devices')
    print('Selectable video sources:',len(inventory['devices']),flush=True)
    report=inventory.get('report') or {}
    for check in report.get('checks',[]):
        print(check['name'],check['count'] if check['count'] is not None else 'unavailable')
    print('Unmatched interfaces:',len(report.get('unavailable',[])),flush=True)
    # Never start a booth, saved profile, or physical input.
    require(call('single','/state?location=1').get('demoScene'),'Synthetic scene missing')
    run=call('single','/start',{'id':1})['id']
    while len(sessions)<12:
        require(packet() is None,'Unexpected response')
    require(set(sessions)=={run},'Mixed preview sessions')
    call('single','/stop',{'id':run})
    call('single','/quit',{'confirm':'quit'})
    print('Received',len(sessions),'labeled demo frames. No camera opened.',flush=True)


def check_engine(cmd,root,env):
    with subprocess.Popen(cmd,cwd=root,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as child:
        watchdog=threading.Timer(80,child.kill)
        watchdog.start()
        try:
            check_channel(child)
            require(child.wait(timeout=15)==0,'Engine shutdown failed')
        finally:
            watchdog.cancel()
            if child.poll() is None:
                child.kill()


def main():
    require(sys.platform=='win32','Use this kit on Windows x64.')
    base=Path(__file__).resolve().parent
    root=base/'Counter'
    verify_files(root)
    cmd=[str(root/'engine/python.exe'),'-I','-S','-B','-X','utf8',str(root/'app/entry.py')]
    with tempfile.TemporaryDirectory(dir=base) as folder:
        env=os.environ.copy()
        env.update(LOCALAPPDATA=folder,APPDATA=folder,TEMP=folder,TMP=folder)
        cpu=subprocess.run(cmd+['--self-test'],cwd=root,env=env,timeout=110,stdout=subprocess.PIPE,
                           stdin=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        require(cpu.returncode==0 and b'telemetry DECLINED' in cpu.stdout,
                'CPU check failed. Check media and Visual C++ prerequisites.')
        print('CPU blank-image test passed. Telemetry declined.',flush=True)
        check_engine(cmd+['--electron-window'],root,env)
    print('Checks complete. The actual window and camera feeds still need separate verification.')


if __name__=='__main__':
    try:
        main()
    except Exception as exc:
        print('Check failed:',str(exc) if type(exc) is RuntimeError else type(exc).__name__)
        sys.exit(1)
