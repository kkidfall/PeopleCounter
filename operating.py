"""Local weekly hours. The on/off switch and ownership of runs live in memory."""
from datetime import date, datetime, timedelta
import json
import re


def calendar_day(value):
    if not isinstance(value,str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}',value):
        raise ValueError('Use a calendar date.')
    day=date.fromisoformat(value)
    if not 1971<=day.year<=9998:
        raise ValueError('Date outside supported range.')
    return day


def check_hours(data):
    days=data.get('days')
    if not isinstance(days,list) or len(days)!=7 or not any(days):
        raise ValueError('Select at least one day.')
    for window in days:
        if window is None:
            continue
        if (not isinstance(window,list) or len(window)!=2 or
                any(not isinstance(x,str) or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',x)
                    for x in window) or window[0]==window[1]):
            raise ValueError('Each day needs a different start and end time.')
    for i,window in enumerate(days):
        following=days[(i+1)%7]
        if window and following and window[1]<window[0] and following[0]<window[1]:
            raise ValueError('Overnight hours overlap the next day.')
    first,last=data.get('first',''),data.get('last','')
    for day in first,last:
        if day!='':
            calendar_day(day)
    if first and last and first>last:
        raise ValueError('Choose an end date on or after the first day.')
    return dict(days=days,first=first,last=last)


def occurrence(hours, now):
    """Return the start day, even during the next morning of a night shift."""
    current=now.strftime('%H:%M')
    today=now.date()
    for day in (today,today-timedelta(days=1)):
        key=day.isoformat()
        if key<hours['first'] or hours['last'] and key>hours['last']:
            continue
        interval=hours['days'][day.weekday()]
        if interval:
            start,end=interval
            if day==today and current>=start and (end<start or current<end):
                return key
            if day<today and end<start and current<end:
                return key
    return None


class Weekly:
    def __init__(self,station,multi):
        self.station=station
        self.multi=multi
        self.armed={}
        self.saved={}
        db=station.db
        db.execute('CREATE TABLE IF NOT EXISTS hours(location INTEGER PRIMARY KEY, plan TEXT)')
        for key,plan in db.execute('SELECT location,plan FROM hours'):
            self.saved[key]=check_hours(json.loads(plan))

    def active(self,i):
        s=self.station
        if self.multi:
            return s.running.get(i,{}).get('id')
        if s.active and s.active.profile['id']==i:
            return s.active.key

    def stop_owned(self,i,job):
        if job['run'] and job['run']==self.active(i):
            if self.multi:
                self.station.stop(job['run'],i)
            else:
                self.station.stop(job['run'])
        job['run']=None

    def change(self,msg):
        s=self.station
        i,action=msg.get('location'),msg.get('action')
        with s.lock:
            table='feeds' if self.multi else 'locations'
            if (type(i)!=int or not 0<i<2**63 or (self.multi and i not in s.feeds)
                    or not s.db.execute(f'SELECT id FROM {table} WHERE id=?',(i,)).fetchone()):
                raise ValueError('Choose an existing location.')
            if action=='disable':
                if i in self.armed:
                    self.stop_owned(i,self.armed[i])
                    del self.armed[i]
                return
            if i in self.armed:
                raise ValueError('Disable the schedule before editing it.')
            if action=='save':
                plan=check_hours(msg)
                with s.db as db:
                    db.execute('INSERT OR REPLACE INTO hours VALUES(?,?)',(i,json.dumps(plan)))
                self.saved[i]=plan
            elif action=='enable':
                if i not in self.saved or self.saved[i]!=check_hours(msg):
                    raise ValueError('Save your hours before enabling them.')
                if self.active(i) or not self.multi and (s.active or self.armed):
                    raise ValueError('Stop the current session or disable the other schedule first.')
                self.armed[i]=dict(day=None,run=None,status='Waiting for scheduled hours')
            else:
                raise ValueError('Unknown schedule action.')

    def tick(self,now=None):
        now=now or datetime.now()
        with self.station.lock:
            for i,job in self.armed.items():
                key=occurrence(self.saved[i],now)
                try:
                    if not key or key!=job['day']:
                        self.stop_owned(i,job)
                        if key and self.active(i):
                            job['status']='Waiting for the previous session to stop'
                            continue
                    if not key:
                        job['status']='Outside scheduled hours'
                    elif key!=job['day']:
                        # Attempt once. A manual stop or device failure must not reopen a camera.
                        job['day']=key
                        job['run']=self.station.start(i)
                        job['status']='Scheduled session'
                    elif job['run'] and job['run']!=self.active(i):
                        job.update(run=None,status='Session ended early. Waiting for the next shift.')
                except ValueError:
                    job['status']='Could not start or stop. Check the camera and session history.'

    def state(self,i):
        return dict(plan=self.saved.get(i),enabled=i in self.armed,
                    status=self.armed.get(i,{}).get('status','Off'),
                    enabledIds=list(self.armed),local=datetime.now().astimezone().strftime('%a %H:%M %Z'))
