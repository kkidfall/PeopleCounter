"""Separate local simulation and concurrent input modes. No remote transport."""
import json
import multiprocessing as mp
import sqlite3
import threading
import time

from association import Route, Associations
from workers import check_source, run_feed
from floor import Floor
from agreement import Agreement
from alignment import Alignment
from booth import Booth
from projection import Projections
from venue import Venue
from daily import Daily
from health import Health
from viewcheck import Views
from backup import Backups
from headline import camera_totals,choose
from operating import Weekly
from quality import Quality,check
from tracking import MODES
from collections import deque
from monitor import SpotStore, send_command
import faults


DEMO = [
    dict(id=1,computer='North PC',name='Main entrance'),
    dict(id=2,computer='North PC',name='Shop floor'),
    dict(id=3,computer='South PC',name='Side entrance'),
    dict(id=4,computer='South PC',name='Collection desk')
]


class Fleet:
    def __init__(self,path,config=None,edit=False,clock=time.monotonic,expandable=False):
        self.clock = clock
        self.guard = faults.Guard(clock)
        self.simulated = config is None
        self.edit = edit
        self.display = None
        self.cameras = None
        self.expandable=expandable
        self.lock = threading.RLock()
        self.feeds = {}
        self.floors = {}
        self.running = {}
        self.disconnected = set()
        self.links = {}
        self.db = sqlite3.connect(path,check_same_thread=False)
        self.shots = None    # the newest previews, only while someone looks. See cameraview.py.
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS comparisons(id INTEGER PRIMARY KEY, booth TEXT,
          first INTEGER, second INTEGER, started REAL, ended REAL, summary TEXT);
        UPDATE comparisons SET ended=strftime('%s','now') WHERE ended IS NULL;
        CREATE TABLE IF NOT EXISTS shared_areas(id INTEGER PRIMARY KEY, name TEXT, first INTEGER, second INTEGER);
        CREATE TABLE IF NOT EXISTS shared_sessions(run INTEGER PRIMARY KEY, area INTEGER);
        CREATE INDEX IF NOT EXISTS runs_by_area ON shared_sessions(area,run);
        CREATE TABLE IF NOT EXISTS shared_minutes(area INTEGER, stamp INTEGER, entered INTEGER,
          departed INTEGER, PRIMARY KEY(area,stamp));
        CREATE TABLE IF NOT EXISTS feeds(id INTEGER PRIMARY KEY,computer TEXT,name TEXT,zone TEXT);
        CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY, location INTEGER,started REAL,
          ended REAL,entered INTEGER DEFAULT 0,departed INTEGER DEFAULT 0,result TEXT DEFAULT 'Running');
        CREATE TABLE IF NOT EXISTS increments(location INTEGER,stamp INTEGER,entered INTEGER,
          departed INTEGER, PRIMARY KEY(location,stamp));
        CREATE INDEX IF NOT EXISTS runs_by_feed ON runs(location,id);
        UPDATE runs SET result='Interrupted' WHERE result='Running';
        """)
        entries = DEMO if self.simulated else list(config['feeds'])
        if expandable:
            self.db.execute('CREATE TABLE IF NOT EXISTS booth_devices(id INTEGER PRIMARY KEY, name TEXT, camera INTEGER UNIQUE)')
            for row in self.db.execute('SELECT * FROM booth_devices ORDER BY id'):
                entries.append(dict(entries[0],id=row['id'],name=row['name'],source=row['camera']))
        self.spots=SpotStore(self.db)
        if not entries or len(entries)>32:
            raise ValueError('Choose 1–32 feeds')
        for entry in entries:
            i = entry['id']
            if type(i)!=int or i<=0 or i in self.feeds:
                raise ValueError('Each feed needs a unique positive integer ID')
            if not self.simulated:
                if any(type(entry.get(k,False)) is not bool for k in ('booth','crowd','overlap')):
                    raise ValueError('Booth, crowd and overlap settings must be booleans')
                if entry.get('crowd') and not entry.get('booth'):
                    raise ValueError('Crowd mode requires booth mode')
                if entry.get('overlap') and not entry.get('crowd'):
                    raise ValueError('Overlap mode requires crowd mode')
                if entry.get('tracker','classic') not in MODES:
                    raise ValueError('Unknown tracker')
                if 'floor' in entry:
                    if 'zone' in entry:
                        raise ValueError('Use the calibrated floor boundary instead of zone')
                    self.floors[i]=Floor(entry['floor'])
                check_source(entry['source'])
                capture,_=check(entry.get('capture','auto'),entry.get('analysis','standard'))
                if capture!='auto' and type(entry['source']) is not int:
                    raise ValueError('Capture size is a local camera setting.')
                if any(f['source']==entry['source'] for f in self.feeds.values()):
                    raise ValueError('Duplicate source')
            computer = entry['computer'] if self.simulated else 'This computer'
            name = entry['name']
            if not isinstance(name,str) or not name.strip() or len(name)>50:
                raise ValueError('Invalid location')
            prior = self.db.execute('SELECT * FROM feeds WHERE id=?',(i,)).fetchone()
            if prior and expandable:
                name=entry['name']=prior['name']
            if prior and (prior['computer'],prior['name'])!=(computer,name):
                raise ValueError('Use a fresh ID for a new camera or location')
            self.db.execute('INSERT OR IGNORE INTO feeds(id,computer,name) VALUES(?,?,?)',(i,computer,name))
            self.feeds[i]=dict(entry,computer=computer)
            self.links[computer]=clock()
        routes=[Route(1,2,.25,2.5)] if self.simulated else [Route(**r) for r in config.get('routes',[])]
        for route in routes:
            self._feed(route.source)
            self._feed(route.target)
        self.association=Associations(routes)
        defaults=dict(policy='guarded',boundary_match=True,seconds=.8,radius_cm=75)
        self.pairs=[] if self.simulated else [
            Agreement({**defaults,**spec},self.floors) for spec in config.get('agreement',[])]
        if len(set(p.name for p in self.pairs))!=len(self.pairs) or len(set(frozenset(p.ids) for p in self.pairs))!=len(self.pairs):
            raise ValueError('Give each camera pair one distinct booth name')
        self.schedule=Weekly(self,True)
        self.quality=Quality(self,True)
        self.alignment=Alignment(self)
        self.booth=Booth(self)
        self.projections=Projections(self)
        self.health=Health(self)
        self.views=Views(self)
        self.venue=Venue(self)
        self.daily=Daily(self)
        self.backups=Backups(self.venue)
        self.db.commit()

    def add_camera(self,name,camera):
        if (not self.expandable or type(camera)!=int or not 0<=camera<=99
                or not isinstance(name,str) or not name.isprintable() or not 1<=len(name.strip())<=50):
            raise ValueError('Provide a name and camera index from 0 to 99.')
        name=name.strip()
        with self.lock, self.db as db:
            if len(self.feeds)>=8:
                raise ValueError('The desktop supports up to eight camera slots.')
            if any(f['name'].casefold()==name.casefold() or f['source']==camera for f in self.feeds.values()):
                raise ValueError('Choose a different name and an unused camera index.')
            i=max(self.feeds)+1
            feed=dict(self.feeds[1],id=i,name=name,source=camera)
            db.execute('INSERT INTO booth_devices VALUES(?,?,?)',(i,name,camera))
            db.execute('INSERT INTO feeds(id,computer,name) VALUES(?,?,?)',(i,feed['computer'],name))
            self.feeds[i]=feed
            return i

    def rename_camera(self,i,name):
        if not self.expandable or not isinstance(name,str) or not name.isprintable() or not 1<=len(name.strip())<=50:
            raise ValueError('Use a name with 1 to 50 printable characters.')
        with self.lock, self.db as db:
            feed=self._feed(i)
            name=name.strip()
            if any(n!=i and f['name'].casefold()==name.casefold() for n,f in self.feeds.items()):
                raise ValueError('Another profile already uses that name.')
            if i in self.running or i in self.schedule.armed:
                raise ValueError('Stop this feed and disable its schedule before renaming.')
            db.execute('UPDATE feeds SET name=? WHERE id=?',(name,i))
            db.execute('UPDATE booth_devices SET name=? WHERE id=?',(name,i))
            feed['name']=name

    def _feed(self,i):
        if type(i)!=int or i not in self.feeds:
            raise ValueError('Unknown camera')
        return self.feeds[i]

    def _online(self,i):
        name=self._feed(i)['computer']
        return name not in self.disconnected and self.clock()-self.links[name]<5

    def link(self,i,connected):
        if not self.simulated or type(connected)!=bool:
            raise ValueError('Simulation only')
        with self.lock:
            name=self._feed(i)['computer']
            if any(name in (self.feeds[r.source]['computer'],self.feeds[r.target]['computer'])
                   for r in self.association.routes):
                self.association.clear()
            if connected:
                self.disconnected.discard(name)
            else:
                self.disconnected.add(name)
            self.tick()

    def start(self,i,selection=None):
        with self.lock:
            feed=self._feed(i)
            if not self._online(i) or i in self.running:
                raise ValueError('Camera offline or already running')
            device=self.cameras.for_start(i,selection) if self.cameras else None
            with self.db as db:
                key=db.execute('INSERT INTO runs(location,started) VALUES(?,?)',(i,time.time())).lastrowid
            now=self.clock()
            job=self.running[i]=dict(id=key,start=now,last=None,stop=None,process=None,totals=(0,0),
                                     commands=deque(),drawing=None)
            if self.simulated:
                job['last']=now
                return key
            parent=child=None
            try:
                saved=self.db.execute('SELECT zone FROM feeds WHERE id=?',(i,)).fetchone()[0]
                boundary=json.loads(saved) if saved and not feed.get('reset_zone') else feed.get('zone')
                ctx=mp.get_context('spawn')
                parent,child=ctx.Pipe()
                options=self.quality.options(i)
                options.update(self.health.options.get(i,{}))
                options['view']=self.views.expected(i,options.get('lens'))
                if device:
                    options['device_key']=device['key']
                args=(child,str(i)+' '+feed['name'],device['index'] if device else feed['source'],boundary,self.edit,
                      feed.get('region'),feed.get('booth',False),feed.get('crowd',False),
                      feed.get('overlap',False),self.health.tracker(i),feed.get('floor'),
                      any(p.ids[1]==i and p.policy=='guarded' for p in self.pairs),
                      self.spots.load(i) if i not in self.floors and not feed.get('reset_zone') else None,
                      self.display is not None,options)
                proc=ctx.Process(target=run_feed,args=args,daemon=True)
                proc.start()
                job.update(process=proc,pipe=parent)
                child.close()
                self.health.pending.pop(i,None)
                self.health.exhausted.discard(i)
                for pair in self.pairs:
                    if i in pair.ids and all(cam in self.running for cam in pair.ids):
                        self.begin_pair(pair)
            except Exception:
                if job['process'] is None:
                    for endpoint in (parent,child):
                        if endpoint is not None:
                            endpoint.close()
                # The retry loop owns the attempt budget, including spawn failures.
                job['retrying_start']=True
                self._finish(i,'Failed: startup')
                raise ValueError('Worker startup failed') from None
            return key

    def begin_pair(self,pair):
        with self.db as db:
            uid=db.execute('INSERT INTO comparisons(booth,first,second,started) VALUES(?,?,?,?)',
                           (pair.name,*pair.ids,time.time())).lastrowid
            pair.begin(uid,self.clock())
            if getattr(pair,'area_id',None):
                db.execute('INSERT INTO shared_sessions VALUES(?,?)',(uid,pair.area_id))
            db.execute('UPDATE comparisons SET summary=? WHERE id=?',(json.dumps(pair.summary()),uid))

    def advance_pair(self,pair,closing=False):
        now=self.clock()
        resolved=pair.advance(now,closing)
        if resolved and getattr(pair,'area_id',None):
            # Use the observation minute even when matching finishes in the next one.
            wall=time.time()
            self.db.executemany("""INSERT INTO shared_minutes VALUES(?,?,?,?)
                ON CONFLICT(area,stamp) DO UPDATE SET
                entered=entered+excluded.entered,departed=departed+excluded.departed""",
                [(pair.area_id,int(wall-(now-event.stamp))//60*60,int(event.inside),int(not event.inside))
                 for event,_ in resolved])

    def end_pair(self,pair):
        self.advance_pair(pair,True)
        key=pair.key
        pair.key=None
        with self.db as db:
            db.execute('UPDATE comparisons SET ended=?,summary=? WHERE id=?',
                       (time.time(),json.dumps(pair.summary()),key))

    def edit_spot(self, location, run, command):
        with self.lock:
            job=self.running.get(location)
            if (self.simulated or not self.edit or location in self.floors or not job
                    or job['id']!=run or job['stop'] is not None):
                raise ValueError('Select a running, editable preview.')
            if (self.venue.mark and location in self.venue.mark.get('objects',{}).get('ids',[self.venue.mark['camera']])
                    and command[0] not in ('mouse','key')):
                raise ValueError('Finish the floor marks first.')
            if self.alignment.locked(location) and command[0] not in ('mouse','key','clear'):
                raise ValueError('Unlink cameras to edit individual spots.')
            send_command(job['commands'],command)

    def stop(self,key,location=None,*,scheduled=False):
        with self.lock:
            self._feed(location)
            job=self.running.get(location)
            if not job or job['id']!=key or not scheduled and not self._online(location):
                raise ValueError('Offline or stale session')
            if self.simulated:
                self.tick()
                self._finish(location,'Stopped')
            elif job['stop'] is None:
                job['stop']=self.clock()
                try:
                    job['pipe'].send('stop')
                except (BrokenPipeError,OSError):
                    pass

    def _finish(self,i,result):
        job=self.running.pop(i)
        self.health.lost(i,job,result)
        self.venue.finish(i)
        self.booth.finish(i)
        self.alignment.finish(i)
        self.projections.refresh()
        if self.display:
            self.display.push(i,job['id'],b'')
        for pair in self.pairs:
            if i in pair.ids and pair.key is not None:
                self.end_pair(pair)
        if any(i in (r.source,r.target) for r in self.association.routes):
            self.association.clear()
        code=None
        if job['process']:
            p=job['process']
            job['pipe'].close()
            p.join(.15)
            if p.is_alive():
                p.terminate()
                p.join(.3)
            if p.is_alive():
                p.kill()
                p.join()
            code=p.exitcode
            p.close()
        with self.db as db:
            db.execute('UPDATE runs SET ended=?,result=? WHERE id=?',(time.time(),result,job['id']))
        if result.startswith('Failed'):
            # A worker ended by native code cannot report why. Its exit code can.
            faults.note(f'camera {i}',result+('' if type(code) is not int else
                        f' · worker exit code {code}'+(f' ({code:#x})' if code>=2**31 else '')))

    def _update(self,i,stamp,totals,area,events,proof=(),redrawn=False):
        job=self.running[i]
        if job['last'] is not None and stamp<=job['last']:
            return
        job['last']=stamp
        if job.get('area') is not None and job['area']!=area:
            self.association.clear()
        self.association.add(i,stamp,events,self.clock())
        for pair in self.pairs:
            pair.add(i,stamp,events,self.clock(),proof)
        if redrawn or job['totals']!=totals or job.get('area')!=area:
            with self.db as db:
                db.execute('UPDATE runs SET entered=?,departed=? WHERE id=?',(*totals,job['id']))
                delta=tuple(a-b for a,b in zip(totals,job['totals']))
                if min(delta)<0:
                    raise ValueError('Non-monotone totals')
                if any(delta):
                    db.execute('''INSERT INTO increments VALUES(?,?,?,?)
                        ON CONFLICT(location,stamp) DO UPDATE SET
                        entered=entered+excluded.entered,departed=departed+excluded.departed''',
                        (i,int(time.time())//60*60,*delta))
                if area and i not in self.floors:
                    db.execute('UPDATE feeds SET zone=? WHERE id=?',(json.dumps(area),i))
            job.update(totals=totals,area=area)
            if redrawn:
                self.projections.saved(i,1)
                self.views.redrawn(i)
            elif area and i in self.projections.targets and not job.get('area_ready'):
                self.projections.refresh()
            job['area_ready']=True

    def tick(self):
        with self.lock:
            now=self.clock()
            for name in self.links:
                if name not in self.disconnected:
                    self.links[name]=now
            for i,job in list(self.running.items()):
                if self.simulated:
                    if self._online(i):
                        elapsed=now-job['start']
                        counts=(int(elapsed/(2+i*.4)),int(elapsed/(3+i*.65)))
                        events=[(j==0,.5,.5) for j in range(2) if counts[j]-job['totals'][j]==1
                                and now-job['last']<2]
                        self._update(i,now,counts,None,events)
                    continue
                pipe=job['pipe']
                try:
                    while job['commands'] and job['stop'] is None:
                        try:
                            pipe.send(job['commands'].popleft())
                        except OSError:
                            # A paired worker may have already sent its final
                            # totals and closed while we queued an unlink.
                            job['commands'].clear()
                            break
                    # A busy feed cannot monopolize the coordinator, starve
                    # other views, or postpone stop and schedule checks.
                    for _ in range(64):
                        if not pipe.poll():
                            break
                        msg=pipe.recv()
                        if msg[0]=='feet':
                            try:
                                self.venue.observe(i,*msg[1:])
                            finally:
                                if len(msg)==6:
                                    for _,feature in msg[5]:
                                        feature.fill(0)
                                del msg
                            continue
                        if msg[0]=='enrolled':
                            self.venue.staff.receive(i,*msg[1:])
                            del msg
                            continue
                        if msg[0]=='marks' and self.venue.mark and msg[1]==self.venue.mark['token']:
                            if self.venue.mark['camera']==i and 'objects' not in self.venue.mark:
                                self.venue.mark['image']=[list(p) for p in msg[2]]
                            continue
                        if msg[0]=='quality':
                            if msg[1].get('renewed',0)<job.get('renewals',0):
                                continue
                            if msg[1].get('view')=='same' and job.pop('shifted',None):
                                self.health.shifted.discard(i)
                            job['quality']={**msg[1],'moved':True} if job.get('shifted') else msg[1]
                            continue
                        if msg[0]=='view':
                            self.views.receive(i,msg[1])
                            continue
                        if msg[0]=='preview':
                            if self.display:
                                self.display.push(i,job['id'],msg[1],msg[2])
                            if self.shots is not None and msg[1]:
                                self.shots[i]=self.clock(),msg[1]
                            continue
                        if msg[0] in ('size','marks','features','probe','step','projected'):
                            self.alignment.message(i,*msg)
                            continue
                        if msg[0]=='booth-events':
                            self.booth.receive(i,*msg[1:])
                            continue
                        if msg[0]=='spots':
                            before=[row[2] for row in self.spots.load(i)[1]]
                            self.spots.record(i,job['id'],msg[1])
                            if before!=[row[2] for row in self.spots.load(i)[1]]:
                                self.views.redrawn(i)
                            job['drawing']=msg[2]
                            self.projections.spots(i,msg[1])
                            continue
                        if msg[0]=='end':
                            self._finish(i,msg[1])
                            break
                        self._update(i,*msg[1:])
                except (EOFError,OSError):
                    if i in self.running:
                        self._finish(i,'Failed: worker exited')
                except Exception:
                    # One camera's unexpected error must not stop the others.
                    faults.record(f'camera {i}')
                    self._abandon(i,job)
                if i in self.running:
                    if job['stop'] is not None and now-job['stop']>3:
                        self._finish(i,'Stopped: forced')
                    elif now-(job['last'] or job['start'])>25:
                        self._finish(i,'Failed: timeout')

            for name,step in (('daily startup',self.daily.tick),('camera health',self.health.tick),
                              ('floor map',self.venue.tick),('automatic backup',self.backups.tick),('booth total',self.booth.advance),
                              ('alignment walk',self._check_walk),('shared areas',self._advance_pairs)):
                self.guard.run(name,step)

    def _check_walk(self):
        if self.alignment.walk:
            self.alignment.check_walk()

    def _advance_pairs(self):
        self.association.advance(self.clock())
        for pair in self.pairs+self.alignment.pairs:
            if pair.key is None:
                continue
            prior=pair.summary()
            self.advance_pair(pair)
            if pair.summary()!=prior:
                with self.db as db:
                    db.execute('UPDATE comparisons SET summary=? WHERE id=?',
                               (json.dumps(pair.summary()),pair.key))

    def _abandon(self,i,job):
        """Close one feed after an unexpected error, even if closing fails too."""
        try:
            if i in self.running:
                self._finish(i,'Failed: internal error')
        except Exception:
            faults.record(f'camera {i} close')
            self.running.pop(i,None)
            try:
                if job['process'] and job['process'].is_alive():
                    job['process'].kill()
            except (ValueError,OSError):
                pass

    def state(self,location,offset=0):
        with self.lock:
            self._feed(location)
            locations=[]
            active=None
            for i,f in self.feeds.items():
                job=self.running.get(i)
                online=self._online(i)
                status='Stopped'
                row=None
                if job:
                    status=('Stopping' if job['stop'] is not None else 'Starting' if job['last'] is None
                            else 'Stalled' if self.clock()-job['last']>5 else 'Counting')
                    row=dict(self.db.execute('SELECT * FROM runs WHERE id=?',(job['id'],)).fetchone())
                    if not online:
                        status='Offline'
                    row.update(name=f['name'],status=status)
                locations.append(dict(id=i,name=f['name'],computer=f['computer'],online=online,
                                      tracker=self.health.tracker(i),calibrated=i in self.floors,
                                      camera=i,status=status if online else 'Offline',
                                      seen=round(self.clock()-self.links[f['computer']]),
                                      entered=row['entered'] if row else None,departed=row['departed'] if row else None))
                locations[-1]['run']=row['id'] if row else None
                if self.edit and not self.simulated:
                    locations[-1]['health']=self.health.state(i)
                if job and self.edit and not self.simulated and i not in self.floors:
                    locations[-1].update(drawing=job['drawing'],locked=self.alignment.locked(i),
                                         projection=self.projections.state.get(i),
                                         editable=bool(job.get('dims') and status=='Counting' and online))
                if self.cameras:
                    mapping=self.cameras.bound.get(i)
                    if mapping:
                        locations[-1].update(deviceKey=mapping[0],deviceName=mapping[1])
                    last=self.db.execute('SELECT result FROM runs WHERE location=? ORDER BY id DESC LIMIT 1',(i,)).fetchone()
                    if not job and last and last[0].startswith('Failed'):
                        locations[-1]['status']='Failed'
                if i==location:
                    active=row
            rows=[dict(r) for r in self.db.execute('SELECT * FROM runs WHERE location=? ORDER BY id DESC LIMIT 21 OFFSET ?',(location,offset))]
            booths=[]
            for pair in self.pairs+self.alignment.pairs:
                if location not in pair.ids:
                    continue
                d=pair.summary()
                d['ready']=pair.key is not None and all(
                    cam in pair.last and self.clock()-pair.last[cam]<2 for cam in pair.ids)
                d['area']=getattr(pair,'area_id',None)
                previous=self.db.execute('''SELECT c.started,c.summary FROM comparisons c
                    LEFT JOIN shared_sessions a ON a.run=c.id WHERE c.booth=? AND c.first=?
                    AND c.second=? AND a.area IS ? AND c.ended IS NOT NULL AND c.summary IS NOT NULL
                    ORDER BY c.id DESC LIMIT 5''',(pair.name,*pair.ids,d['area'])).fetchall()
                d['history']=[dict(started=r[0],**json.loads(r[1])) for r in previous]
                booths.append(d)
            spots=None
            if self.edit and not self.simulated and location not in self.floors:
                spots=self.spots.state(location,active['id'] if active else None,rows)
                spots['locked']=self.alignment.locked(location)
                spots['drawing']=self.running[location]['drawing'] if active else None
            venue=booth=openings=total=None
            if self.edit and not self.simulated:
                venue=self.venue.state()
                booth=self.booth.state(locations)
                openings=self.spots.opening_totals(locations)
                total=choose(venue,booth,openings,camera_totals(self.db))
            return dict(venue=venue,booth=booth,openings=openings,headline=total,
                        agreement=booths,alignment=self.alignment.state(),mode='simulation' if self.simulated else 'feeds',locations=locations,spots=spots,
                        routes=[r.copy() for r in self.association.stats],
                        dropped=self.association.dropped,active=active,history=rows[:20],more=len(rows)>20)

    def close(self):
        with self.lock:
            if self.venue.testing:
                self.venue.end_test('App closed')
            self.venue.staff.clear()
            for i in list(self.running):
                self._finish(i,'Interrupted')
            try:
                self.backups.close()
            except Exception as exc:
                # Closing must finish and release the database.
                faults.record('backup at closing',exc)
            self.db.close()
