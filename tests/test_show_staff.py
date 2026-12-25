"""Only generated data. Never touch a user's OS storage, cameras or enrollment."""
from collections import deque
from datetime import datetime
from io import BytesIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from dashboard import booth_profiles,Runtime
from fleet import Fleet
from monitor import Display
from show_staff import closing_time,MacData,WindowsData,SIZE
from staff_review import descriptor
from venue import trial_score
from verify_show import FixtureStorage
from test_venue import PLAN,X


class EventEnrollment(unittest.TestCase):
    def setUp(self):
        import numpy as np
        folder=TemporaryDirectory(dir='.')
        self.addCleanup(folder.cleanup)
        self.db=Path(folder.name)/'fixture.db'
        self.clock=5
        self.end=int(time.time())+86400*3
        self.store=FixtureStorage()
        self.f=Fleet(self.db,booth_profiles(),True,clock=lambda:self.clock)
        self.f.db.execute('INSERT INTO runs(id,location,started) VALUES(1,1,5)')
        self.f.running[1]=dict(id=1,dims=(640,480),commands=deque(),drawing=None,stop=None,last=5,process=None)
        self.addCleanup(self.f.close)
        self.v=self.f.venue
        self.r=self.v.staff
        self.r.enable_storage(self.store)
        self.act('save',plan=PLAN)
        self.act('start')
        rng=np.random.default_rng(533)
        self.samples=[descriptor(rng.integers(0,245,(62,62),np.uint8)) for _ in range(2)]
        self.runtime=Runtime()
        self.runtime.booths=self.f
        self.runtime.native=self.runtime.desktop=True

    def act(self,action,**data):
        if self.v.testing and action in ('tap','undo-tap','finish-test'):
            for k in ('id','sequence'):
                data.setdefault(k,self.v.testing[k])
        return self.v.command(dict(action=action,event=self.v.key,revision=self.v.revision,**data))

    def send(self,kind,value=None,rev=None):
        event=[0 if kind=='show-delete' else 1,1,kind,rev or self.v.revision,self.end if value is None else value]
        Display._read(None,BytesIO((json.dumps(event)+chr(10)).encode()),self.runtime.window_command)

    def add(self,index=0):
        self.send('show-enroll')
        self.assertTrue(self.r.pending)
        sample=self.samples[index].copy()
        self.r.receive(1,self.r.pending[1],self.clock,sample)
        self.assertFalse(sample.any())

    def test_storage_probe_native_confirmation_and_no_access_to_team(self):
        self.add()
        team=self.store.data.copy()
        def send(slot=0,revision=None):
            event=[slot,self.v.key,'storage-check',revision or self.v.revision]
            Display._read(None,BytesIO((json.dumps(event)+chr(10)).encode()),self.runtime.window_command)
        self.runtime.native=False
        send()
        self.runtime.native=True
        send(slot=1)
        send(revision=self.v.revision+1)
        self.assertEqual(self.store.reads,0)
        with patch.object(self.store,'read',wraps=self.store.read) as reads:
            send()
            self.assertEqual(reads.call_count,1)
            self.assertNotIn(reads.call_args.args[0],team)
        self.assertEqual(team,self.store.data)
        self.assertIn('Passed',self.r.state()['storageCheck'])
        self.assertFalse(self.r.gallery or self.r.scanning)

    def test_storage_probe_handles_damage_and_retries_failed_removal(self):
        with patch.object(self.store,'read',return_value=bytearray(b'bad')):
            self.r.check_storage(self.v.key,self.v.revision)
        self.assertIn('failed',self.r.storage_check)
        self.assertFalse(self.store.data)
        with patch.object(self.store,'remove',side_effect=OSError('locked')):
            self.r.check_storage(self.v.key,self.v.revision)
            self.assertIn('failed',self.r.storage_check)
            self.assertTrue(self.r.store.warning)
            self.assertFalse(self.r.saved())
        self.r.store.sweep(force=True)
        self.assertFalse(self.store.data)

    def test_no_activation_or_loading_without_permission(self):
        self.send('show-enroll',rev=self.v.revision-1)
        self.send('show-enroll',int(time.time())-1)
        self.send('show-enroll',True)
        self.runtime.native=False
        self.send('show-enroll')
        self.assertFalse(self.r.pending)
        self.runtime.native=True
        self.add()
        self.r.request(1,1,'automatic',self.v.revision)
        self.send('show-automatic',self.end+1)
        self.send('show-compare',self.end-1)
        self.send('show-enroll',self.end+1000)
        self.assertFalse(self.r.pending or self.r.gallery or self.store.reads)
        self.send('show-compare')
        self.assertTrue(self.r.gallery and self.r.scanning and not self.r.automatic)
        self.act('stop-review')
        self.assertFalse(self.r.gallery)
        self.send('show-automatic')
        self.assertTrue(self.r.automatic)
        self.act('clear-review')
        self.assertFalse(self.r.gallery or self.r.scanning)
        self.assertEqual(len(self.store.data),1)

    def test_stale_incoming_sample_is_erased_after_cancellation(self):
        self.send('show-enroll')
        token=self.r.pending[1]
        self.act('clear-review')
        feature=self.samples[0].copy()
        self.assertTrue(feature.any())
        self.r.receive(1,token,self.clock,feature)
        self.assertFalse(feature.any())
        self.assertFalse(self.r.saved())

    def test_event_isolation_no_template_in_history_or_exports(self):
        self.add()
        self.send('show-automatic')
        self.assertTrue(self.r.automatic)
        self.act('pause')
        self.assertFalse(self.r.gallery)
        data=json.dumps([self.v.state(),self.act('history',key=1),
                         self.act('export',key=1,format='csv')])
        self.assertNotIn(next(iter(self.store.data)),data)
        self.assertNotIn(self.samples[0].tobytes(),self.db.read_bytes())
        self.act('new',plan=PLAN)
        self.assertFalse(self.r.saved())
        self.assertEqual(len(self.store.data),1)
        self.act('switch',key=1)
        self.assertTrue(self.r.saved())
        self.assertFalse(self.r.gallery or self.r.scanning)
        self.act('start')
        self.v.finish(1)
        self.assertEqual(self.r.state()['deadline'],self.end)

    def test_single_withdrawal_without_cameras_and_stale_commands(self):
        self.add()
        self.add(1)
        self.send('show-automatic')
        old=list(self.r.gallery)
        one,two=self.r.state()['samples']
        self.send('show-delete',one,rev=self.v.revision-1)
        self.assertTrue(self.r.scanning)
        self.send('show-delete',one)
        self.assertFalse(self.r.scanning or any(a.any() for a in old))
        self.assertEqual(self.r.state()['samples'],[two])
        self.send('show-automatic')
        self.assertTrue((self.r.gallery[0]==self.samples[1]).all())
        self.act('pause')
        self.f.running.clear()
        self.send('show-delete',0)
        self.assertFalse(self.store.data or self.r.saved())

    def test_store_failure_no_memory_fallback_and_cleanup_retry(self):
        with patch.object(self.store,'add',side_effect=OSError):
            self.add()
        self.assertFalse(self.r.saved() or self.r.gallery or self.store.data)
        self.add()
        self.send('show-automatic')
        with patch.object(self.store,'remove',side_effect=OSError):
            self.send('show-delete',0)
            self.assertTrue(self.r.state()['purgeWarning'])
            self.assertFalse(self.r.saved() or self.r.gallery or self.r.automatic)
        self.r.store.sweep(force=True)
        self.assertFalse(self.r.state()['purgeWarning'] or self.store.data)

    def test_swapped_missing_and_damaged_templates_disable_whole_set(self):
        self.add()
        self.add(1)
        a,b=self.store.data
        orig=self.store.data[b]
        for invalid in (self.store.data[a],orig[:-1],bytearray(SIZE),None):
            if invalid is None:self.store.data.pop(b)
            else:self.store.data[b]=invalid
            self.send('show-automatic')
            self.assertFalse(self.r.gallery or self.r.automatic)
            self.assertIn('unlock',self.r.message)

    def test_deadline_expires_while_running_and_in_another_event(self):
        self.add()
        self.send('show-automatic')
        with patch('time.time',return_value=self.end):
            self.v.tick()
        self.assertFalse(self.store.data or self.r.scanning or self.r.gallery)
        self.end+=86400
        self.add()
        self.act('pause')
        self.act('new',plan=PLAN)
        with patch('time.time',return_value=self.end+10):
            self.v.tick()
        self.assertFalse(self.store.data)

    def test_shortening_event_cannot_be_reversed(self):
        from datetime import timedelta
        self.add()
        self.act('pause')
        day=(datetime.now()+timedelta(days=1)).date().isoformat()
        hours=dict(first='',last=day,days=[['09:00','17:00']]*7)
        self.act('save',plan=dict(PLAN,hours=hours))
        self.assertEqual(self.r.state()['deadline'],closing_time(hours))
        self.act('save',plan=PLAN)
        self.assertEqual(self.r.state()['deadline'],closing_time(hours))
        self.act('start')
        self.send('show-automatic',closing_time(hours))
        self.assertTrue(self.r.automatic)

    def test_overnight_and_disabled_last_day(self):
        hours=dict(first='2027-02-15',last='2027-02-17',days=[None,['21:00','03:15']]+[None]*5)
        self.assertEqual(closing_time(hours),datetime(2027,2,17,3,15).timestamp())
        hours['first']='2027-02-17'
        self.assertLess(closing_time(hours),0)
        hours['last']=''
        self.assertEqual(closing_time(hours),0)

    def test_expired_while_enrolling_never_commits(self):
        self.send('show-enroll')
        with patch('time.time',return_value=self.end+1):
            self.r.receive(1,self.r.pending[1],self.clock,self.samples[0].copy())
        self.assertFalse(self.r.gallery or self.store.data)

    def test_separate_staff_validation_stays_out_of_event_totals(self):
        self.add()
        self.send('show-automatic')
        self.act('test')
        for j,x in enumerate(X):
            self.clock+=.32
            self.f.running[1]['last']=self.clock
            for link in self.f.links:
                self.f.links[link]=self.clock
            self.v.observe(1,self.v.revision,self.clock,[(x,110,False)],self.r.epoch,[(0,self.samples[0])])
            self.v.tick()
            if j in (5,18):self.act('tap',inside=j==5,staff=True)
        with self.assertRaises(ValueError):self.act('tap',inside=True,staff='yes')
        self.act('finish-test')
        result=self.v.state()['check']
        self.assertEqual(result['staff']['matched'],2)
        self.assertEqual(result['classification']['isolated'],2)
        self.assertFalse(self.v.history(1)['days'])

    def test_swaps_are_visible_but_groups_are_uncertain(self):
        report=trial_score([(1,True),(7,False)],[(4,False),(7,False)],
                           [(4,False),(7.2,False)],[(1,True),(7.1,False)])
        self.assertEqual(report['classification'],dict(guest_as_staff=1,staff_as_guest=1,isolated=2,ambiguous=2))

    def test_dpapi_adapter_only_writes_sealed_bytes(self):
        disk=WindowsData(self.db.parent)
        key='a'*32
        with patch.object(disk,'transform',return_value=bytearray(b'sealed fixture')) as fn:
            disk.add(key,bytearray(b'generated sample'))
            self.assertTrue(fn.call_args.args[1])
            self.assertEqual(disk.path(key).read_bytes(),b'sealed fixture')
            disk.read(key)
            self.assertFalse(fn.call_args.args[1])
        with self.assertRaises(ValueError):disk.remove('../unsafe')
        disk.remove(key)
        disk.remove(key)

    @unittest.skipUnless(sys.platform=='darwin','Requires Core Foundation')
    def test_mac_native_query_builder_never_calls_keychain(self):
        mac=MacData()
        key='b'*32
        with patch.object(mac,'_call',return_value=0) as stub:
            mac.add(key,bytearray(SIZE))
            self.assertEqual(stub.call_args.args[0],'add')
            with self.assertRaises(ValueError):mac.read(key)
            stub.return_value=-25300
            mac.remove(key)
            with self.assertRaises(OSError):mac.read(key)
            with self.assertRaises(ValueError):mac.remove('invalid')
