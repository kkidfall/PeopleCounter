"""Optional link to GameReady. Off until someone pastes a pairing code.

It sends whether counting is on, how many cameras are live, a short text when
something goes wrong and, unless switched off, today's totals. The texts and
totals name the cameras. It never sends event names or anything about staff
matching. Pictures have their own switch, off at first. See cameraview.py.

GameReady notices a computer that falls silent, because a computer without power
or internet cannot report that itself. So a status goes out regularly.
"""
import base64
from collections import deque
from datetime import datetime
import json
import re
import ssl
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit
import uuid

from cameraview import CameraView,MOST
import faults
from headline import camera_totals
from problems import version

HOLD=20          # seconds a problem lasts before it is sent, and is gone before it counts as over
BEAT=60
IDLE=300
KEEP=3600        # an older unsent alert would only confuse
LIMIT=15000      # bytes in one message
COUNTS=30        # seconds between totals while counting
PATH='/functions/v1/counter-report'


def parse(code):
    """The address and key in a pairing code."""
    try:
        text=''.join(str(code).split())
        if not text.startswith('GR1-') or len(text)>700:
            raise ValueError
        raw=text[4:]
        data=json.loads(base64.b64decode(raw+'='*(-len(raw)%4),altchars=b'-_',validate=True))
        url,key=data['u'],data['k']
        parts=urlsplit(url)
        # A mistyped or forged code must not send anything to another service.
        if (parts.scheme!='https' or not re.fullmatch(r'[a-z0-9]{8,40}\.supabase\.co',parts.netloc) or parts.path!=PATH
                or parts.query or parts.fragment or not re.fullmatch(r'[A-Za-z0-9_-]{43}',key)):
            raise ValueError
        return url,key
    except (ValueError,KeyError,TypeError):
        raise ValueError('That is not a GameReady pairing code. Copy the whole code, starting with GR1-.') from None


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None


def encode(body):
    return json.dumps(body,ensure_ascii=False).encode(errors='replace')


def post(url,key,body,timeout=15):
    """Returns (status, reply). Raises OSError without a connection."""
    request=urllib.request.Request(url,encode(body),method='POST',
        headers={'Content-Type':'application/json','x-counter-key':key,'User-Agent':'PeopleCounter'})
    opener=urllib.request.build_opener(NoRedirect,urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    try:
        with opener.open(request,timeout=timeout) as reply:
            data=json.loads(reply.read(20000))
            return reply.status,data if isinstance(data,dict) else {}
    except urllib.error.HTTPError as exc:
        exc.close()
        return exc.code,{}
    except ValueError:
        return 0,{}


def snapshot(f,was):
    """What to report now: (counting expected, cameras live, cameras wanted, problems).

    was holds the cameras that have run and were not stopped by hand.
    """
    d,v,now=f.daily,f.venue,f.clock()
    name=lambda i:f'{f.feeds[i]["name"]} (camera {i})'
    problems={}
    live=set()
    shift=d.armed and d.phase in ('Starting','Counting','Retrying')
    for i in f.feeds:
        job=f.running.get(i)
        if job:
            if job['stop'] is not None:
                continue
            if job['last'] is None:
                if i in was and not shift:
                    problems['camera',i]=f'{name(i)} stopped and has not come back yet.'
                continue
            was.add(i)
            if now-job['last']>5:
                problems['camera',i]=f'{name(i)} has stopped sending pictures.'
                continue
            live.add(i)
            q=job.get('quality') or {}
            if q.get('moved'):
                problems['moved',i]=f'{name(i)} has moved. It is left out of the count until it is put back or matched again.'
            elif q.get('view')=='unsure':
                problems['moved',i]=f'{name(i)} looks different from when it was set up. Check that it points the right way.'
            if q.get('obstructed'):
                problems['view',i]=f'{name(i)} is covered or too dark.'
        elif i in was and not shift:
            last=f.db.execute('SELECT result FROM runs WHERE location=? ORDER BY id DESC LIMIT 1',(i,)).fetchone()
            if last and last[0].startswith('Failed'):
                problems['camera',i]=(f'{name(i)} stopped and could not be restarted. Check its cable, then start it again.'
                                      if i in f.health.exhausted or not f.health.retries(i) else
                                      f'{name(i)} stopped. The app is trying to reconnect it.')
            else:
                was.discard(i)
    wanted=set(v.maps) if shift else {i for i in was if i in f.feeds}
    if shift:
        for i in d.held:
            problems['moved',i]=f'{name(i)} has moved or changed. It is left out of the count until it is checked at the computer.'
        if d.phase=='Counting':
            for i in d.out:
                problems['camera',i]=f'{name(i)} stopped. The app keeps trying to reconnect it.'
        if d.phase=='Retrying':
            problems={k:t for k,t in problems.items() if k[0]!='camera'}
            problems['counting',0]='Counting has stopped. No camera is working. The app keeps trying to reconnect them.'
    elif d.alert:
        problems['counting',0]='Daily startup turned itself off. '+d.message
    if v.exclusion_paused and not v.enabled:
        problems['counting',1]='Map counting is paused because a camera stopped. It has to be restarted at the computer.'
    if wanted and not live and not shift and any(k[0]=='camera' for k in problems):
        problems={k:t for k,t in problems.items() if k[0]!='camera'}
        problems['counting',0]='Counting has stopped. No camera is working.'
    if f.backups.error:
        problems['backup',0]=f.backups.error
    return bool(shift or wanted),live&wanted if wanted else live,wanted,problems


class Alerts:
    def __init__(self,fleet,send=post,clock=time.monotonic,wall=time.time):
        self.f=fleet
        self.send=send
        self.clock=clock
        self.wall=wall
        self.lock=threading.Lock()
        self.wake=threading.Event()
        self.closing=False
        self.ended=threading.Event()
        self.last=None
        self.queue=deque(maxlen=50)
        self.was=set()
        self.seen={}      # problem: first seen
        self.told={}      # problem: when it was last there, after sending it
        self.status=None
        self.sent=None
        self.due=0
        self.retry=0
        self.name=self.message=''
        self.phones=None
        self.failing=False
        fleet.db.execute('CREATE TABLE IF NOT EXISTS alert_link(id INTEGER PRIMARY KEY CHECK(id=1), url TEXT, key TEXT, name TEXT)')
        fleet.db.execute('CREATE TABLE IF NOT EXISTS alert_share(id INTEGER PRIMARY KEY CHECK(id=1), counts INTEGER, pictures INTEGER)')
        fleet.db.commit()
        row=fleet.db.execute('SELECT counts,pictures FROM alert_share').fetchone()
        self.counts,self.pictures=map(bool,row or (True,False))
        self.last_totals=None
        row=fleet.db.execute('SELECT url,key,name FROM alert_link').fetchone()
        self.link=(row[0],row[1]) if row else None
        if row:
            self.name=row[2]
        self.view=CameraView(fleet,send)
        self.view.use(self.link if self.pictures else None)
        self.thread=threading.Thread(target=self.work,daemon=True)
        self.thread.start()

    def command(self,msg):
        """From the page, with the fleet locked."""
        action=msg.get('action')
        if action=='pair':
            self.link=self.save(*parse(msg.get('code')))
            self.queue.clear()
            self.seen.clear()
            self.told.clear()
            self.phones=None
            self.message='Connecting…'
            self.failing=False
            # Another account may be at the other end now, so pictures start off again.
            self.share(True,False)
        elif action=='share' and self.link:
            counts,pictures=msg.get('counts'),msg.get('pictures')
            if type(counts)!=bool or type(pictures)!=bool:
                raise ValueError('Choose what to share.')
            self.share(counts,pictures)
        elif action=='remove':
            with self.f.db as db:
                db.execute('DELETE FROM alert_link')
            self.link=None
            self.share(True,False)
            self.queue.clear()
            self.name=self.message=''
            self.failing=False
            return True
        elif action=='test' and self.link:
            self.add('test','Test from People Counter. Phone alerts are working.')
            self.message='Sending the test…'
        else:
            raise ValueError('Connect GameReady first.')
        self.retry=self.due=0
        self.wake.set()
        return True

    def share(self,counts,pictures):
        with self.f.db as db:
            db.execute('INSERT OR REPLACE INTO alert_share VALUES(1,?,?)',(counts,pictures))
        self.counts,self.pictures=counts,pictures
        self.view.use(self.link if pictures else None)

    def report_totals(self):
        try:
            return self.totals()
        except Exception as exc:
            # An alert must go out even if the totals cannot be read.
            faults.record('totals for GameReady',exc)
            return None

    def totals(self):
        """Today's main number and each camera's own, as the page shows them."""
        with self.f.lock:
            if self.closing or not self.counts:
                return self.last_totals if self.counts else None
            state=self.f.state(next(iter(self.f.feeds)))
            today={i:(entered,departed) for i,entered,departed in camera_totals(self.f.db)}
        best=state['headline']
        if best is None:
            return None
        rows=[dict(id=p['id'],name=p['name'][:60],status=p['status'],entered=today.get(p['id'],(0,0))[0],
                   departed=today.get(p['id'],(0,0))[1]) for p in state['locations'][:MOST]]
        self.last_totals=dict(day=datetime.now().date().isoformat(),entered=best['entered'],departed=best['departed'],
                              note=best['note'][:200],cameras=rows)
        return self.last_totals

    def save(self,url,key,name=''):
        with self.f.db as db:
            db.execute('INSERT OR REPLACE INTO alert_link VALUES(1,?,?,?)',(url,key,name))
        self.name=name
        return url,key

    def add(self,kind,text):
        with self.lock:
            self.queue.append(dict(id=uuid.uuid4().hex,kind=kind,text=' '.join(text.split())[:200],at=int(self.wall())))

    def tick(self):
        """Called about twice a second by the scheduler thread. Never waits for the network."""
        with self.f.lock:
            if not self.link:
                return
            watch,live,wanted,problems=snapshot(self.f,self.was)
        now=self.clock()
        for key,text in problems.items():
            first=self.seen.setdefault(key,now)
            if key in self.told:
                self.told[key]=now
            elif now-first>=HOLD:
                self.told[key]=now
                self.add('camera' if key[0]=='view' else key[0],text)
        for key in list(self.seen):
            if key not in problems and key not in self.told:
                del self.seen[key]
        for key,last in list(self.told.items()):
            if key in problems or now-last<HOLD:
                continue
            del self.told[key]
            self.seen.pop(key,None)
            # Nothing to celebrate when the camera was simply switched off.
            if key[0]=='counting' and watch and live:
                self.add('recovered','Counting is running again.')
            elif key[0] in ('camera','moved','view') and key[1] in live and watch:
                self.add('recovered',f'{self.f.feeds[key[1]]["name"]} (camera {key[1]}) is working again.')
            elif key[0]=='backup' and self.f.backups.folder:
                self.add('recovered','The automatic backup is working again.')
        note='' if not self.told else next(iter(problems.values()),'')[:200]
        self.status=dict(counting=bool(live),watch=watch,cameras=[len(live),max(len(wanted),len(live))],note=note)
        if self.queue or self.status!=self.sent or now>=self.due:
            self.wake.set()

    def body(self):
        with self.lock:
            while self.queue and self.wall()-self.queue[0]['at']>KEEP:
                self.queue.popleft()
            batch=list(self.queue)[:10]
        body=dict(v=1,app=version(),state=self.status or dict(counting=False,watch=False,cameras=[0,0],note=''),
                  alerts=batch,counts=self.report_totals(),pictures=self.pictures and not self.closing)
        # The rest goes with the next message.
        while len(batch)>1 and len(encode(body))>LIMIT:
            batch.pop()
        return body

    def deliver(self,timeout=15):
        """One attempt, on the network thread."""
        link=self.link
        if not link:
            return
        body=self.body()
        try:
            code,reply=self.send(*link,body,timeout)
        except OSError as exc:
            code,reply=None,{}
            if not self.failing:
                faults.note('phone alerts','No connection: '+type(exc).__name__)
        if link!=self.link:
            return
        now=self.clock()
        if code==200 and reply.get('ok') is True:
            sent={a['id'] for a in body['alerts']}
            with self.lock:
                self.queue=deque((a for a in self.queue if a['id'] not in sent),maxlen=50)
            self.sent=body['state']
            self.due=now+((COUNTS if self.counts else BEAT) if body['state']['watch'] else IDLE)
            self.retry=0
            self.failing=False
            phones=reply.get('phones')
            self.phones=phones if type(phones)==int and phones>=0 else None
            tested=any(a['kind']=='test' for a in body['alerts'])
            self.message='Test sent.' if tested else '' if self.message!='Test sent.' else self.message
            name=reply.get('name')
            if isinstance(name,str) and name[:60]!=self.name and not self.closing:
                with self.f.lock:
                    if link==self.link:
                        self.save(*link,name[:60])
            return
        if code is not None and not self.failing:
            faults.note('phone alerts',f'GameReady answered {code}')
        self.failing=True
        if code==401:
            # Asking again cannot help. Pairing again resets this.
            self.retry=now+86400
            self.message='GameReady no longer knows this computer. Make a new pairing code there and paste it here.'
        elif code in (400,413):
            with self.lock:
                self.queue.clear()
            self.retry=now+IDLE
            self.message='GameReady did not accept the last message. Update People Counter and GameReady.'
        else:
            self.retry=now+(BEAT if code==429 else 30)
            self.message='Cannot reach GameReady. Alerts will be sent when the internet is back.'

    def work(self):
        while not self.closing:
            self.wake.wait(5)
            if self.closing:
                return
            wait=self.retry-self.clock()
            if not self.link or self.status is None or wait>0:
                self.wake.clear()
                if wait>0:
                    self.ended.wait(min(1,wait))
                continue
            self.wake.clear()
            if not (self.queue or self.status!=self.sent or self.clock()>=self.due):
                continue
            try:
                self.deliver()
            except Exception as exc:
                self.retry=self.clock()+BEAT
                faults.record('phone alerts',exc)
            # A flapping camera changes the status often. Do not send every change.
            self.ended.wait(1.5 if self.queue else 3)

    def close(self):
        """Tell GameReady that this silence is on purpose. finish() ends the attempt."""
        if self.link:
            # The database closes before the last message goes out.
            self.report_totals()
        self.closing=True
        self.view.close()
        self.ended.set()
        self.wake.set()
        if not self.link or self.status is None:
            return
        if self.status['counting']:
            self.add('counting','People Counter was closed while it was counting.')
        self.status=dict(counting=False,watch=False,cameras=[0,self.status['cameras'][1]],note='')
        self.last=threading.Thread(target=self.quietly,daemon=True)
        self.last.start()

    def finish(self,seconds=4):
        if self.last:
            self.last.join(seconds)

    def quietly(self):
        try:
            self.deliver(3)
        except Exception as exc:
            faults.record('phone alerts',exc)

    def summary(self):
        return 'off' if not self.link else 'on'+(f', {self.message}' if self.message else '')

    def state(self):
        return dict(on=bool(self.link),name=self.name,phones=self.phones,message=self.message,
                    counts=self.counts,pictures=self.pictures,watched=self.view.watched,
                    problem=self.failing,ok=self.sent is not None and not self.failing)
