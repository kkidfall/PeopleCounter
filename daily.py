"""One desktop-approved booth schedule. Called under the fleet lock."""
from datetime import date, datetime, timedelta
import hashlib
import hmac
import json
import time
import uuid

from operating import occurrence
from show_staff import SIZE, checked_id, closing_time


def next_open(hours,now,skip):
    if not hours or not hours['first'] or not hours['last']:
        return ''
    first=max(now.date(),date.fromisoformat(hours['first']))
    for offset in range(8):
        day=first+timedelta(days=offset)
        key=day.isoformat()
        if key>hours['last']:
            break
        window=hours['days'][day.weekday()]
        if window and key!=skip and (day>now.date() or now.strftime('%H:%M')<window[0]):
            return key+' '+window[0]
    return ''


def receipt(ref,digest):
    # The same fixed-size OS storage envelope as a sample, with a distinct tag.
    return bytearray(b'PCD1'+bytes.fromhex(checked_id(ref))+bytes.fromhex(digest)).ljust(SIZE,b'\0')


# The steady clock that times staff matching can reach closing shortly before
# the wall clock that schedules the shift. Seconds to treat as the same close.
EARLY=60
# Seconds a started camera has to show a usable preview.
OPENING=25


class Daily:
    def __init__(self,fleet):
        self.f=fleet
        self.v=fleet.venue
        self.ref=self.digest=self.skip=self.day=self.closed=''
        self.jobs={}
        self.begun={}
        # Cameras contributing to the map now. A lost one is retried on its own.
        self.live=set()
        self.out={}
        self.tries={}
        self.noted=set()
        # Cameras that moved. A restart would take the new view as correct, so they
        # stay out, also after a restart of the app, until startup is enabled again.
        self.held={}
        self.phase='Off'
        self.message=''
        self.alert=False
        self.retry=0
        self.shift_end=0
        self.attempts=0
        fleet.db.executescript("""
        CREATE TABLE IF NOT EXISTS daily_start(
          id INTEGER PRIMARY KEY CHECK(id=1), event INTEGER, ref TEXT, digest TEXT, skipped TEXT);
        CREATE TABLE IF NOT EXISTS daily_log(event INTEGER, stamp INTEGER, message TEXT);
        CREATE TABLE IF NOT EXISTS daily_held(camera INTEGER PRIMARY KEY, reason TEXT);
        """)

    @property
    def armed(self):
        return bool(self.ref)

    def restore(self):
        # Called only after the native desktop has attached protected storage.
        row=self.f.db.execute('SELECT event,ref,digest,skipped FROM daily_start').fetchone()
        if row:
            event,self.ref,self.digest,self.skip=row
            self.held=dict(tuple(r) for r in self.f.db.execute('SELECT camera,reason FROM daily_held'))
            if event!=self.v.key:
                self.disable('Event changed. Daily startup disabled.')
            else:
                self.phase='Checking'

    def log(self,message):
        with self.f.db as db:
            db.execute('INSERT INTO daily_log VALUES(?,?,?)',(self.v.key,int(time.time()),message))
            db.execute('DELETE FROM daily_log WHERE rowid NOT IN (SELECT rowid FROM daily_log ORDER BY rowid DESC LIMIT 100)')

    def proposal(self):
        f,v=self.f,self.v
        p=v.plan
        hours=p['hours']
        if not v.staff.store or not f.cameras or f.simulated:
            raise ValueError('Use the Windows or Mac desktop app with protected storage.')
        if not hours or not hours['first'] or not hours['last'] or closing_time(hours)<=time.time():
            raise ValueError('Save first and last dates with at least one upcoming or open shift.')
        if not v.visits or not v.maps or set(v.maps)!=set(p['cameras']):
            raise ValueError('Map every assigned camera and draw the booth perimeter.')
        if any(i not in f.cameras.bound or type(f.feeds[i]['source'])!=int for i in v.maps):
            raise ValueError('Connect and start each mapped local webcam once to confirm its device.')
        if f.schedule.armed or f.health.pending or set(f.running)-set(v.maps):
            raise ValueError('Stop other cameras, individual schedules and pending retries first.')
        if f.alignment.draft or v.mark or v.staff.pending or (v.testing and not self.armed):
            raise ValueError('Finish setup, enrollment and manual checks first.')
        if p['marker'] or any(z['kind']=='staff' for z in p['areas']):
            raise ValueError('Remove the shirt filter and staff-only zones first.')
        team=[tuple(row) for row in v.staff.saved()]
        if not team:
            raise ValueError('In Settings, enroll staff for the whole tradeshow first.')
        if any(row[2]!=closing_time(hours) for row in team):
            raise ValueError('Saved samples must cover the final closing. Retention cannot extend automatically.')
        views=[(i,f.cameras.bound[i][0],v.maps[i].size,v.maps[i].forward,
                f.quality.options(i),f.health.options.get(i)) for i in sorted(v.maps)]
        # A plan with no object placements reads as it did before they existed, so an approval
        # given by an earlier version stays valid after an update.
        saved=p if p.get('objects') else {k:x for k,x in p.items() if k!='objects'}
        payload=json.dumps([v.key,saved,views,team],sort_keys=True,separators=(',',':'))
        digest=hashlib.sha256(payload.encode()).hexdigest()
        windows=', '.join(day+' '+'-'.join(w) for day,w in zip('Mon Tue Wed Thu Fri Sat Sun'.split(),
                                                               hours['days']) if w)
        ids=', '.join('#'+str(i) for i in sorted(v.maps))
        prompt=(f"Event #{v.key}  |  {hours['first']} to {hours['last']} (local)\n{windows}\n"
                f"Cameras {ids}  |  {len(team)} saved staff samples")
        return digest,prompt

    def enable(self,event,revision,digest,prompt):
        """Only the private native command may call this after a user confirmation."""
        if self.armed or (event,revision)!=(self.v.key,self.v.revision):
            return
        try:
            if self.proposal()!=(digest,prompt):
                raise ValueError('Setup changed. Check the saved hours and try again.')
        except ValueError as exc:
            self.message=str(exc)
            return
        store=self.v.staff.store
        ref=uuid.uuid4().hex
        try:
            # A crash before commit leaves an inactive record for normal cleanup.
            with self.f.db as db:
                db.execute('INSERT INTO event_enrollment(event,ref,deadline,active) VALUES(0,?,0,0)',(ref,))
            store.backend.add(ref,receipt(ref,digest))
            with self.f.db as db:
                db.execute('INSERT INTO daily_start VALUES(1,?,?,?,?)',(event,ref,digest,''))
                db.execute('DELETE FROM daily_held')
                db.execute('DELETE FROM event_enrollment WHERE ref=?',(ref,))
        except (OSError,ValueError):
            self.message='Could not protect the schedule approval. Check local storage.'
            store.sweep(force=True)
            return
        self.ref,self.digest,self.skip=ref,digest,''
        self.held={}
        self.jobs={i:j['id'] for i,j in self.f.running.items()}
        self.phase='Waiting'
        self.message=''
        self.alert=False
        self.log('Daily startup enabled')
        self.pause_map()
        self.tick()

    def pause_map(self):
        if self.v.enabled:
            if self.v.testing:
                self.v.end_test('Scheduled group paused')
            self.v.enabled=False
            self.v.refresh()

    def stop_group(self):
        self.pause_map()
        for i,run in self.jobs.items():
            if self.f.running.get(i,{}).get('id')==run:
                self.f.stop(run,i,scheduled=True)
        for group in (self.jobs,self.begun,self.live,self.out,self.tries,self.noted):
            group.clear()
        self.shift_end=0
        self.day=''
        self.retry=self.attempts=0

    def disable(self,reason='Daily startup disabled.'):
        if not self.armed:
            return
        with self.f.db as db:
            db.execute('DELETE FROM daily_start')
            db.execute('DELETE FROM daily_held')
            db.execute('INSERT INTO event_enrollment(event,ref,deadline,active) VALUES(0,?,0,0)',(self.ref,))
        self.ref=self.skip=self.digest=''
        self.held={}
        self.stop_group()
        self.phase='Off'
        self.message=reason
        self.alert=reason not in ('Daily startup disabled.','Show ended. Daily startup finished.')
        self.log(reason)
        self.v.staff.store.sweep(force=True)

    def stop_today(self):
        key=occurrence(self.v.plan['hours'],datetime.now())
        if not self.armed or not key:
            raise ValueError('No scheduled shift is open.')
        with self.f.db as db:
            db.execute('UPDATE daily_start SET skipped=?',(key,))
        self.skip=key
        self.stop_group()
        self.phase='Stopped today'
        self.message='The next scheduled day is still enabled.'
        self.log('Stopped for this shift')

    def recover(self,reason):
        n,noted=self.attempts+1,set(self.noted)
        self.stop_group()
        # A long outage must not fill the activity list with the same lines.
        self.attempts,self.noted=n,noted
        self.retry=self.f.clock()+min(60,n*10)
        first,self.phase=self.phase,'Retrying'
        self.message=reason
        if n==1:
            self.log(reason if first=='Starting' and not noted else 'No camera left to count. Retrying')

    def launch(self,i):
        try:
            self.jobs[i]=self.f.start(i,selection=self.f.cameras.bound[i][0])
            self.begun[i]=self.f.clock()
        except (ValueError,OSError):
            self.lose(i,f'Camera #{i} is not connected or could not start.')

    def drop(self,i):
        run=self.jobs.pop(i,None)
        self.live.discard(i)
        self.begun.pop(i,None)
        job=self.f.running.get(i)
        if job and job['id']==run and job['stop'] is None:
            self.f.stop(run,i,scheduled=True)

    def lose(self,i,reason):
        """Leave one camera out and try it again later. The others carry on."""
        self.drop(i)
        n=self.tries[i]=self.tries.get(i,0)+1
        self.out[i]=(self.f.clock()+min(60,n*10),reason)
        if i not in self.noted:
            self.noted.add(i)
            self.log(reason)

    def hold(self,i):
        reason=f'Camera #{i} moved or changed size.'
        self.drop(i)
        self.out.pop(i,None)
        self.held[i]=reason
        with self.f.db as db:
            db.execute('INSERT OR REPLACE INTO daily_held VALUES(?,?)',(i,reason))
        self.log(reason+' Left out until daily startup is enabled again')
        if not set(self.v.maps)-set(self.held):
            self.disable(f'Check camera #{i} position and size. Daily startup disabled.')

    def recheck(self,i):
        """Start a camera that was put back. Its view is compared with the saved one again."""
        if type(i)!=int or i not in self.held:
            raise ValueError('That camera is not waiting for a check.')
        with self.f.db as db:
            db.execute('DELETE FROM daily_held WHERE camera=?',(i,))
        del self.held[i]
        self.f.health.shifted.discard(i)
        if self.phase=='Counting':
            self.out[i]=(self.f.clock(),f'Checking camera #{i}.')
        self.log(f'Checking camera #{i} again')

    def check_cameras(self):
        f,v=self.f,self.v
        counting=self.phase=='Counting'
        for i,run in list(self.jobs.items()):
            job=f.running.get(i,{})
            if job.get('id')!=run:
                # It may have reported a move in the moment before it was lost.
                if i in f.health.shifted:
                    self.hold(i)
                else:
                    self.lose(i,f'Camera #{i} stopped. Check its connection.')
            elif job['stop'] is not None:
                self.lose(i,f'Camera #{i} stopped. Check its connection.')
            elif (job.get('quality') or {}).get('moved') or (
                    job.get('dims') and tuple(job['dims'])!=tuple(v.maps[i].size)):
                self.hold(i)
            elif v.ready(i):
                if counting and i not in self.live:
                    self.live.add(i)
                    if i in self.noted:
                        self.noted.discard(i)
                        self.log(f'Camera #{i} is counting again')
                if i in self.live and f.clock()-self.begun[i]>60:
                    self.tries.pop(i,None)
            elif i in self.live or f.clock()-self.begun[i]>OPENING:
                self.lose(i,f'No usable preview from camera #{i}.')
            if not self.armed:
                return
        if counting:
            for i,(due,_) in list(self.out.items()):
                if due<=f.clock() and i not in f.running:
                    del self.out[i]
                    self.launch(i)

    def verify(self):
        try:
            raw=self.v.staff.store.backend.read(checked_id(self.ref))
            try:
                return hmac.compare_digest(raw,receipt(self.ref,self.digest))
            finally:
                raw[:]=bytes(len(raw))
        except (ValueError,OSError):
            return False

    def tick(self):
        if not self.armed:
            return
        f,v=self.f,self.v
        now=datetime.now()
        hours=v.plan['hours']
        if not hours or time.time()>=closing_time(hours):
            self.disable('Show ended. Daily startup finished.')
            return
        day=occurrence(hours,now)
        if self.day and self.day!=day:
            self.stop_group()
            self.log('Shift closed')
        if not day or day in (self.skip,self.closed):
            if self.jobs or self.retry:
                self.stop_group()
            self.phase='Stopped today' if day and day==self.skip else 'Waiting'
            self.message=''
            return
        if self.retry>f.clock():
            return
        if not self.day:
            try:
                digest,_=self.proposal()
            except ValueError as exc:
                self.disable(str(exc))
                return
            if digest!=self.digest or not self.verify():
                self.disable('Approval or setup changed or locked. Check it and enable daily startup again.')
                return
            if day!=occurrence(hours,datetime.now()):
                self.stop_group()
                return
            self.day=day
            self.phase='Starting'
            self.message=''
            self.begun={i:f.clock() for i in self.jobs}
            for i in v.maps:
                if i not in self.jobs and i not in self.held:
                    self.launch(i)
        self.check_cameras()
        if not self.armed:
            return
        if not (self.live if self.phase=='Counting' else self.jobs):
            self.recover(' '.join(reason for _,reason in self.out.values()) or 'Check the cameras.')
            return
        if self.phase=='Counting':
            if not v.staff.automatic or not v.enabled:
                if self.shift_end and time.time()>=self.shift_end-EARLY:
                    # Matching expired at this shift's end. Close as usual and
                    # keep the approval. Do not reopen for the last moments.
                    self.closed=day
                    self.stop_group()
                    self.phase='Waiting'
                    self.log('Shift closed')
                else:
                    self.disable('Staff matching stopped. Check enrollment before restarting.')
            return
        if day!=occurrence(hours,datetime.now()):
            self.stop_group()
            return
        if not all(v.ready(i) for i in self.jobs):
            return
        try:
            v.start_map(cameras=self.jobs)
        except ValueError:
            self.recover('Check the mapped cameras and preview sizes.')
            return
        i=next(iter(self.jobs))
        self.shift_end=closing_time(dict(hours,last=day))
        v.staff.request(i,self.jobs[i],'show-automatic',v.revision,closing_time(hours))
        if not v.staff.automatic:
            self.disable('Could not unlock the whole team. Check protected storage and enable again.')
            return
        if day!=occurrence(hours,datetime.now()):
            self.stop_group()
            return
        self.phase='Counting'
        self.live=set(self.jobs)
        self.noted-=self.live
        self.message=''
        self.retry=self.attempts=0
        self.log('Cameras, map and staff exclusion started'+(
            f' with {len(self.live)} of {len(v.maps)} cameras' if len(self.live)<len(v.maps) else ''))

    def state(self):
        now=datetime.now()
        hours=self.v.plan['hours']
        day=occurrence(hours,now) if hours else None
        data=dict(armed=self.armed,alert=self.alert,phase=self.phase,message=self.message,
                  next=next_open(hours,now,self.skip),canStop=bool(self.armed and day and day!=self.skip),
                  retry=max(0,round(self.retry-self.f.clock())))
        if self.armed:
            data['cameras']=[len(self.live),len(self.v.maps)]
            data['out']=[dict(camera=i,held=True,reason=reason+' Put it back, then choose Check again. If it has to stay where it is, disable daily startup and match it again.',retry=None)
                         for i,reason in self.held.items()]
            if self.phase=='Counting':
                data['out']+=[dict(camera=i,reason=reason,retry=max(0,round(due-self.f.clock())))
                              for i,(due,reason) in self.out.items()]
                data['out']+=[dict(camera=i,reason=f'Reconnecting camera #{i}.',retry=None)
                              for i in self.jobs if i not in self.live]
            data['recent']=[list(row) for row in self.f.db.execute(
                'SELECT stamp,message FROM daily_log WHERE event=? ORDER BY rowid DESC LIMIT 4',(self.v.key,))]
        else:
            try:
                data['digest'],data['prompt']=self.proposal()
            except ValueError as exc:
                data['needs']=str(exc)
        return data
