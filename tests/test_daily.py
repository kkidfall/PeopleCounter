"""Private scheduler exercised with a clock, mock devices and disposable storage."""
from collections import deque
from datetime import datetime
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from dashboard import Runtime, Station, booth_profiles
from devices import CameraMap
from fleet import Fleet
from monitor import Display
from show_staff import closing_time
from staff_review import descriptor
from test_venue import PLAN, ANCHOR
from verify_show import FixtureStorage


class DailyTest(unittest.TestCase):
    # Seconds the steady clock has gained on the wall clock.
    drift=0.

    def setUp(self):
        import numpy as np
        folder=TemporaryDirectory(dir='.')
        self.addCleanup(folder.cleanup)
        self.db=Path(folder.name)/'test.db'
        self.store=FixtureStorage()
        self.hardware=[dict(index=i,key='test'+str(i),name='Virtual') for i in range(3)]
        self.now=datetime(2027,2,14,15).timestamp()
        case=self
        class Clock(datetime):
            @classmethod
            def now(cls,tz=None):
                return cls.fromtimestamp(case.now,tz)
        for mock in [patch('daily.datetime',Clock),patch('venue.datetime',Clock),
                     patch('daily.time.time',side_effect=lambda:self.now)]:
            mock.start()
            self.addCleanup(mock.stop)
        self.s=Runtime()
        self.s.desktop=self.s.native=True
        self.s.station=Station(':memory:')
        self.addCleanup(self.s.station.db.close)
        self.open()
        self.addCleanup(lambda:self.f.close())
        self.f.add_camera('Side',2)
        self.hours=dict(first='2027-02-15',last='2027-02-17',days=[['09:00','17:00']]*7)
        self.v.save(dict(PLAN,hours=self.hours,cameras=[1,2,3],anchors={str(i):ANCHOR for i in (1,2,3)}))
        for i in self.v.maps:
            self.start(i)
        self.v.start_map()
        r=self.v.staff
        self.assertFalse(self.v.open_now())
        r.request(1,self.f.running[1]['id'],'show-enroll',self.v.revision,closing_time(self.hours))
        sample=descriptor(np.random.default_rng(8).integers(0,255,(62,62),np.uint8))
        r.receive(1,r.pending[1],self.now,sample)
        self.assertEqual(len(r.saved()),1)
        self.assertFalse(r.scanning)

    def open(self):
        self.s.booths=self.f=Fleet(self.db,booth_profiles(),True,clock=lambda:self.now+self.drift,expandable=True)
        self.f.cameras=CameraMap(self.f,lambda:self.hardware)
        self.f.start=self.start
        self.f.stop=lambda run,i,**kw:self.f._finish(i,'Stopped')
        self.v=self.f.venue
        self.d=self.f.daily
        self.v.staff.enable_storage(self.store)

    def start(self,i,selection=None):
        dev=self.f.cameras.for_start(i,selection)
        with self.f.db as db:
            key=db.execute('INSERT INTO runs(location,started) VALUES(?,?)',(i,self.now)).lastrowid
        self.f.running[i]=dict(id=key,dims=(640,480),last=self.f.clock(),commands=deque(),drawing=None,
                               process=None,stop=None,device=dev['index'])
        return key

    def advance(self,day=15,hour=9,minute=0,second=0.):
        self.now=datetime(2027,2,day,hour,minute).timestamp()+second
        for name in self.f.links:
            self.f.links[name]=self.f.clock()
        for job in self.f.running.values():
            job['last']=self.f.clock()
        self.d.tick()
        self.v.tick()

    def enable(self,**override):
        state={**self.d.state(),**override}
        cmd=[0,self.v.key,'daily-enable',self.v.revision,state['digest'],state['prompt']]
        Display._read(None,BytesIO((json.dumps(cmd)+'\n').encode()),self.s.window_command)

    def api(self,path,**kw):
        return self.s.pipe_request(dict(mode='booths',path=path,body=kw))['status']

    def act(self,action):
        return self.api('/venue',action=action,revision=self.v.revision,event=self.v.key)

    def test_armed_observer_check_survives_only_with_complete_camera_group(self):
        self.enable()
        self.advance()
        self.assertTrue(self.v.staff.automatic)
        self.assertEqual(self.act('test'),200)
        def cmd(action,**kwargs):
            return self.api('/venue',action=action,event=self.v.key,revision=self.v.revision,
                            id=self.v.testing['id'],sequence=self.v.testing['sequence'],**kwargs)
        self.assertEqual(cmd('tap',inside=True,count=4),200)
        self.assertEqual(cmd('undo-tap'),200)
        self.assertEqual(cmd('tap',inside=True,count=3),200)
        self.f._finish(2,'Failed: unplugged')
        self.d.tick()
        self.assertIsNone(self.v.testing)
        self.assertEqual(self.v.state()['check']['trial']['reason'],'Camera stopped')
        self.assertEqual(self.d.phase,'Retrying')
        self.advance(minute=1)
        self.assertTrue(self.v.staff.automatic and self.v.enabled)
        self.assertEqual(self.act('export-checks'),200)
        self.assertFalse(self.v.history(1)['days'])

    def test_auto_opens_closes_restarts_and_final_deletion(self):
        self.enable()
        self.assertTrue(self.d.armed)
        self.assertFalse(self.f.running)
        self.assertEqual(self.d.state()['next'],'2027-02-15 09:00')
        for day in range(15,18):
            self.advance(day,8,59)
            self.assertFalse(self.v.enabled)
            self.advance(day)
            self.assertTrue(self.v.staff.automatic)
            self.assertEqual(len(self.f.running),3)
            self.f.close()
            self.open()
            self.advance(day,13)
            self.assertTrue(self.v.staff.automatic)
            self.advance(day,17)
            self.assertFalse(self.f.running or self.v.enabled or self.v.staff.gallery)
            self.assertEqual(self.d.armed,day!=17)
        self.assertFalse(self.store.data)

    def test_reject_forged_confirmation_and_http_action(self):
        self.enable(prompt='different dates')
        self.enable(digest='0'*64)
        self.s.native=False
        self.enable()
        self.assertFalse(self.d.armed)
        self.assertNotEqual(self.act('daily-enable'),200)
        self.assertFalse(self.d.armed)
        self.s.native=True
        self.enable()
        for path in ['/prepare-update','/start-selected','/alignment','/quality','/start']:
            self.assertNotEqual(self.api(path,confirm='update'),200)
        self.assertFalse(self.s.closing.is_set())
        self.assertNotEqual(self.act('save'),200)
        self.assertEqual(self.act('daily-disable'),200)
        self.assertFalse(self.d.armed)
        self.assertEqual(len(self.store.data),1)

    def test_manual_stop_survives_restart_until_next_open(self):
        self.enable()
        self.advance()
        self.assertEqual(self.api('/stop',id=self.f.running[2]['id'],location=2),200)
        self.f.close()
        self.open()
        self.advance(15,11)
        self.assertFalse(self.f.running)
        self.assertEqual(self.d.phase,'Stopped today')
        self.advance(16)
        self.assertTrue(self.v.staff.automatic)
        self.assertEqual(self.act('clear-review'),200)
        self.advance(16,13)
        self.assertFalse(self.v.enabled or self.v.staff.automatic or self.f.running)

    def test_lock_failure_no_partial_counts(self):
        self.enable()
        self.store.data.pop(self.v.staff.saved()[0][1])
        self.advance()
        self.assertFalse(self.d.armed or self.v.enabled or self.f.running or self.v.staff.gallery)
        self.assertIn('unlock',self.d.message)

    def test_changed_device_order_and_missing_camera(self):
        self.enable()
        missing=self.hardware.pop()
        self.advance()
        self.assertEqual(self.d.phase,'Retrying')
        self.assertFalse(self.f.running)
        self.hardware.insert(0,missing)
        for i,dev in enumerate(self.hardware):
            dev['index']=i
        self.advance(15,9,1)
        self.assertEqual(self.f.running[3]['device'],0)
        self.assertTrue(self.v.staff.automatic)
        self.f._finish(2,'Failed: disconnected')
        self.advance(15,9,2)
        self.assertFalse(self.f.running or self.v.enabled)
        self.advance(15,9,3)
        self.assertTrue(self.v.staff.automatic)
        self.f.running[3]['quality']=dict(moved=True)
        self.advance(15,9,4)
        self.assertFalse(self.d.armed or self.v.enabled or self.f.running)

    def test_start_failure_rolls_back_earlier_workers(self):
        self.enable()
        def broken(i,selection):
            if i==2:
                raise ValueError('no permission')
            return self.start(i,selection)
        self.f.start=broken
        self.advance()
        self.assertEqual(self.d.phase,'Retrying')
        self.assertFalse(self.f.running or self.v.enabled)
        self.advance(15,18)
        self.assertFalse(self.f.running)
        self.assertEqual(self.d.phase,'Waiting')

    def test_no_counting_until_every_feed_ready(self):
        self.enable()
        def slow(i,selection):
            key=self.start(i,selection)
            if i==3:
                self.f.running[3]['dims']=None
            return key
        self.f.start=slow
        self.advance()
        self.assertEqual(self.d.phase,'Starting')
        self.assertFalse(self.v.enabled or self.v.staff.gallery)
        self.f.running[3]['dims']=(640,480)
        self.d.tick()
        self.assertTrue(self.v.staff.automatic)

    def test_revocation_and_changed_approval_fail_closed(self):
        self.enable()
        self.store.data[self.d.ref][1]^=1
        self.advance()
        self.assertFalse(self.d.armed or self.f.running)
        self.enable()
        self.assertTrue(self.v.staff.automatic)
        self.s.window_command(0,self.v.key,('show-delete',self.v.revision,0))
        self.assertFalse(self.d.armed or self.f.running or self.store.data)

    def test_approval_from_before_object_placements_survives_the_update(self):
        # A plan saved and approved by 0.9.14 has no list of object placements. Opening it adds an empty one.
        del self.v.plan['objects']
        self.enable()
        approved=self.d.digest
        with self.f.db as db:
            plan=json.loads(db.execute('SELECT plan FROM shows WHERE id=?',(self.v.key,)).fetchone()[0])
            plan.pop('objects',None)
            db.execute('UPDATE shows SET plan=? WHERE id=?',(json.dumps(plan),self.v.key))
        self.f.close()
        self.open()
        self.assertEqual(self.v.plan['objects'],{})
        self.advance()
        self.assertTrue(self.d.armed)
        self.assertEqual(set(self.f.running),{1,2,3})
        self.assertEqual(self.d.digest,approved)
        # Placing a pair by objects is a setup change like any other.
        with patch.dict(self.v.plan,objects={'1-2':dict(match='abc',floor={'1':[10,10]})}):
            self.assertNotEqual(self.d.proposal()[0],approved)

    def test_schedule_change_in_database_invalidates_approval(self):
        self.enable()
        with self.f.db as db:
            self.v.plan['hours']['days'][0]=['08:00','19:00']
            db.execute('UPDATE shows SET plan=?',(json.dumps(self.v.plan),))
        self.f.close()
        self.open()
        self.advance(15,8)
        self.assertFalse(self.f.running or self.d.armed)

    def test_overnight_skip_and_disabled_day(self):
        self.hours['days']=[['19:00','04:00'],None,['09:00','17:00']]+[None]*4
        self.v.save(dict(self.v.plan,hours=self.hours))
        self.enable()
        self.advance(15,19)
        self.assertTrue(self.v.staff.automatic)
        self.advance(16,1)
        self.assertTrue(self.v.staff.automatic)
        self.d.stop_today()
        self.assertEqual(self.d.skip,'2027-02-15')
        self.assertEqual(self.d.state()['next'],'2027-02-17 09:00')
        self.advance(16,9)
        self.assertFalse(self.f.running)
        self.advance(17)
        self.assertTrue(self.v.staff.automatic)

    def test_steady_clock_ahead_of_wall_clock_closes_the_shift_and_keeps_approval(self):
        self.enable()
        for day,drift in ((15,.5),(16,20.)):
            self.advance(day)
            self.assertEqual(self.d.phase,'Counting')
            self.assertTrue(self.v.staff.automatic)
            # Matching is timed on the steady clock, which reaches closing first.
            self.drift+=drift
            self.advance(day,16,59,59.6)
            self.advance(day,16,59,59.7)
            self.assertTrue(self.d.armed)
            self.assertEqual((self.d.phase,self.d.message),('Waiting',''))
            self.assertFalse(self.f.running or self.v.enabled or self.v.staff.gallery)
            # The last moments of the shift do not start the cameras again.
            self.advance(day,16,59,59.9)
            self.advance(day,17,0,1.)
            self.assertFalse(self.f.running)
            self.assertEqual(self.d.phase,'Waiting')
            self.assertEqual(len(self.store.data),2)
        log=[row[0] for row in self.f.db.execute('SELECT message FROM daily_log')]
        self.assertEqual(log.count('Shift closed'),2)
        self.assertFalse(any('stopped' in row for row in log))
        self.advance(17)
        self.assertEqual(self.d.phase,'Counting')
        self.assertEqual(len(self.f.running),3)

    def test_matching_that_stops_well_before_closing_still_revokes(self):
        self.enable()
        self.advance()
        # Ten minutes is not drift. The wall clock was changed, or matching failed.
        self.drift=600.
        self.advance(15,16,50,1.)
        self.advance(15,16,50,2.)
        self.assertFalse(self.d.armed or self.f.running)
        self.assertEqual(self.d.message,'Staff matching stopped. Check enrollment before restarting.')
        self.assertTrue(self.d.alert)

    def test_worker_comparison_deadline_is_todays_close(self):
        self.enable()
        self.advance()
        close=datetime(2027,2,15,17).timestamp()
        for job in self.f.running.values():
            self.assertEqual(job['venue']['wall_end'],close)
            self.assertEqual(job['venue']['review_until'],close)
        self.assertGreater(self.v.staff.saved()[0][2],close)

    def test_disallow_short_retention_or_individual_schedule(self):
        self.f.schedule.armed[1]={}
        self.assertNotIn('digest',self.d.state())
        self.f.schedule.armed.clear()
        with self.f.db as db:
            db.execute('UPDATE event_enrollment SET deadline=deadline-60')
        self.assertNotIn('digest',self.d.state())
        self.assertFalse(self.d.armed)

    def test_protected_approval_write_failure(self):
        with patch.object(self.store,'add',side_effect=OSError('access denied')):
            self.enable()
        self.assertFalse(self.d.armed)
        self.assertFalse(self.f.db.execute('SELECT * FROM daily_start').fetchall())
        self.assertEqual(len(self.store.data),1)
        self.assertIn('storage',self.d.message)

    def test_timeout_cancels_entire_start(self):
        self.enable()
        def slow(i,selection):
            key=self.start(i,selection)
            self.f.running[i]['dims']=None
            return key
        self.f.start=slow
        self.advance()
        self.advance(15,9,1)
        self.assertEqual(self.d.phase,'Retrying')
        self.assertFalse(self.f.running or self.v.enabled)
        self.assertEqual(self.act('daily-stop'),200)
        self.advance(15,9,3)
        self.assertFalse(self.f.running or self.v.enabled)

    def test_no_permission_in_layout_history_or_public_state(self):
        self.enable()
        data=json.dumps([self.d.state(),self.v.state(),self.v.history(self.v.key)])
        self.assertNotIn(self.d.ref,data)
        self.assertNotIn(self.d.digest,data)
        self.assertNotIn(self.v.staff.saved()[0][1],data)
        self.assertNotIn('daily',self.v.plan)
