"""One text file with the logs and the state of the cameras, to send when asking for help.

It holds no pictures, staff samples, visitor counts, event or camera names,
stream addresses or alert keys. The person saves the file and decides who gets it.
"""
import json
import os
from pathlib import Path
import platform
import plistlib
import re
import shutil
import sys
import time

import faults

LOGS=('engine.log','crash.log','window.log')
TAIL=96*1024


def version():
    """The packaged version. The engine itself is only told by the files around it."""
    here=Path(__file__).resolve()
    for folder in list(here.parents)[:4]:
        try:
            file=folder/'resources'/'app'/'package.json'
            if file.is_file():
                return str(json.loads(file.read_text(encoding='utf-8'))['version'])[:20]
            file=folder/'Info.plist'
            if file.is_file():
                return str(plistlib.loads(file.read_bytes())['CFBundleShortVersionString'])[:20]
        except (OSError,ValueError,KeyError,plistlib.InvalidFileException):
            pass
    return 'development'


def clean(text,names=()):
    """Take out what identifies a person, a network or an event."""
    text=re.sub(r'\b[a-zA-Z][a-zA-Z0-9+.-]{1,15}://[^\s\'"<>]+','(address removed)',text)
    text=re.sub(r'GR1-[\w-]+','(key removed)',text)
    text=re.sub(r'(?<![\w.+-])[\w.+-]+@[\w-]+\.[\w.-]+','(email removed)',text)
    text=re.sub(r'(?i)([a-z]:)?([\\/]+)(users|home)([\\/]+)[^\\/\r\n]+',r'\1\2\3\4(user)',text)
    text=re.sub(r'\b\d{1,3}(\.\d{1,3}){3}\b','(IP address removed)',text)
    user=os.environ.get('USERNAME') or os.environ.get('USER') or ''
    for name in sorted({n for n in (*names,user) if n and len(n)>2},key=len,reverse=True):
        text=re.sub(r'(?i)(?<!\w)'+re.escape(name)+r'(?!\w)','(name removed)',text)
    return text


def tail(path):
    try:
        with open(path,'rb') as file:
            size=file.seek(0,os.SEEK_END)
            file.seek(max(0,size-TAIL))
            text=file.read().decode('utf-8','replace')
        return ('(earlier lines left out)\n' if size>TAIL else '')+text
    except OSError:
        return '(none)\n'


def camera_lines(f):
    now=f.clock()
    for i in f.feeds:
        job=f.running.get(i)
        q=(job or {}).get('quality') or {}
        last=f.db.execute('SELECT result FROM runs WHERE location=? ORDER BY id DESC LIMIT 1',(i,)).fetchone()
        parts=['not running' if not job else 'starting' if job['last'] is None else f'last picture {now-job["last"]:.1f} s ago']
        if job:
            parts.append(f'on for {now-job["start"]:.0f} s' if job.get('start') is not None else '')
        for key in ('width','height','fps','processor','level','moved','obstructed','background','view'):
            if key in q:
                parts.append(f'{key} {q[key]}')
        parts.append(f'last session: {last[0]}' if last else 'never run')
        if i in f.health.pending:
            parts.append(f'retry {f.health.pending[i][1]} waiting')
        if i in f.health.exhausted:
            parts.append('gave up retrying')
        parts.append('view saved '+time.strftime('%Y-%m-%d %H:%M',time.localtime(f.views.stamps[i]))
                     if i in f.views.stamps else 'no saved view')
        size=f.venue.maps[i].size if i in f.venue.maps else None
        parts.append(f'on the map at {size[0]} x {size[1]}' if size else 'not on the map')
        yield f'Camera {i}: '+', '.join(p for p in parts if p)


def build(server,folder=None):
    f=server.booths
    if f is None:
        raise ValueError('Open the booth cameras first.')
    folder=Path(folder or (faults._path.parent if faults._path else '.'))
    lines=['People Counter problem report',time.strftime('%Y-%m-%d %H:%M:%S %z'),'',
           'Left out: pictures, staff samples, visitor counts, event and camera names, addresses and keys.','',
           f'Version {version()}',f'System {platform.system()} {platform.release()} {platform.machine()}',
           f'Python {sys.version.split()[0]}']
    try:
        lines.append(f'Free space {shutil.disk_usage(folder).free/1e9:.1f} GB')
    except OSError:
        pass
    with f.lock:
        names=[row['name'] for row in f.feeds.values()]
        for name,raw in f.db.execute('SELECT name,plan FROM shows'):
            plan=json.loads(raw)
            names+=[name,plan.get('brand',''),*(a.get('name','') for a in plan.get('areas',[]))]
        names+=[label for _,label in (f.cameras.bound.values() if f.cameras else ())]
        # Defaults say nothing about the person, and removing them makes the logs harder to read.
        names=[n for n in names if not re.fullmatch(r'(?i)booth camera \d+|trade show|camera|event|booth|counter|people counter',n or '')]
        d,v,b=f.daily,f.venue,f.booth
        lines+=['','CAMERAS',*camera_lines(f),'','COUNTING',
                f'Map: {"on" if v.enabled else "off"}, {len(v.maps)} of {len(v.plan["cameras"])} cameras mapped, '
                f'perimeter {"drawn" if v.plan["boundary"] else "not drawn"}, hours {"set" if v.plan["hours"] else "not set"}',
                f'Booth total: {"on" if b.key else "off"}'+(f', {b.error}' if b.error else ''),
                'Camera matches: '+(', '.join('+'.join(map(str,link.layout['ids']))+(f' ({link.warning})' if link.warning else '')
                                              for link in f.alignment.links.values()) or 'none'),
                f'Staff matching: {"automatic" if v.staff.automatic else "review" if v.staff.scanning else "off"}',
                f'Daily startup: {d.phase}'+(f', {d.message}' if d.message else ''),
                *(f'  left out: {reason}' for reason in d.held.values()),
                *(f'  trying again: {reason}' for _,reason in d.out.values()),
                f'Computer sleep held off: {server.awake.state}',
                f'Automatic backup: {"on" if f.backups.folder else "off"}'+(f', {f.backups.error}' if f.backups.error else ''),
                f'GameReady: {server.alerts.summary() if getattr(server,"alerts",None) else "off"}',
                '','DAILY STARTUP LOG',
                *(time.strftime('%Y-%m-%d %H:%M:%S',time.localtime(stamp))+'  '+message for stamp,message in
                  f.db.execute('SELECT stamp,message FROM daily_log ORDER BY rowid DESC LIMIT 60'))]
    for name in LOGS:
        lines+=['',name.upper(),tail(folder/name).rstrip()]
    return dict(format='txt',content=clean('\n'.join(lines)+'\n',names))
