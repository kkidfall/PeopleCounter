"""Counts only. These tests never open hardware or load the detector."""
from collections import deque
import csv
from datetime import datetime
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock,patch

from app import Panel
from dashboard import booth_profiles
from fleet import Fleet
from operating import check_hours,occurrence
from reports import report
from station import Station


def monday():
    return dict(location=1,days=[['09:00','17:00']]+[None]*6)


class Hours(unittest.TestCase):
    def setUp(self):
        self.s=Station(':memory:')
        self.addCleanup(self.s.db.close)
        self.schedule=self.s.schedule

    def test_clock_edges_and_overnight(self):
        h=check_hours(dict(days=[None]*6+[['20:30','02:00']],first='2026-12-13',last='2026-12-20'))
        for day,expected in [('2026-12-06 23:00',None),('2026-12-20 20:29',None),
                             ('2026-12-20 20:30','2026-12-20'),('2026-12-21 01:59','2026-12-20'),
                             ('2026-12-21 02:00',None),('2026-12-27 22:00',None)]:
            self.assertEqual(occurrence(h,datetime.fromisoformat(day)),expected)

    def test_validation_and_stale_saves(self):
        for change in [dict(days=[]),dict(days=[None]*7),dict(days=[['25:00','11:00']]*7),
                       dict(days=[['18:00','18:00']]*7),dict(first='2026-02-31'),
                       dict(days=[['00:00','12:00']]+[None]*5+[['20:00','04:00']]),
                       dict(days=[True]*7),dict(last='2024-01-01',first='2026-01-01')]:
            with self.assertRaises(ValueError):
                check_hours({**monday(),**change})
        self.schedule.change(dict(action='save',**monday()))
        with self.assertRaises(ValueError):
            self.schedule.change(dict(action='enable',first='2026-01-01',**monday()))
        with self.assertRaises(ValueError):
            self.schedule.change({**monday(),'action':'enable','location':True})

    def test_start_end_and_manual_stop_no_restart(self):
        for action in ('save','enable'):
            self.schedule.change(dict(action=action,**monday()))
        self.schedule.tick(datetime(2026,12,21,8,59))
        self.assertIsNone(self.s.active)
        self.schedule.tick(datetime(2026,12,21,9))
        key=self.s.active.key
        self.schedule.tick(datetime(2026,12,21,16,59))
        self.assertFalse(self.s.active.stop.is_set())
        self.schedule.tick(datetime(2026,12,21,17))
        self.assertTrue(self.s.active.stop.is_set())
        self.s.run_pending(None)
        self.schedule.tick(datetime(2026,12,28,14))
        self.assertNotEqual(key,self.s.active.key)
        self.s.stop(self.s.active.key)
        self.s.run_pending(None)
        self.schedule.tick(datetime(2026,12,28,15))
        self.assertIsNone(self.s.active)
        self.assertIn('early',self.schedule.state(1)['status'])

    def test_reopen_saved_hours_starts_disarmed(self):
        with TemporaryDirectory(dir='.') as folder:
            path=Path(folder)/'sessions.db'
            s=Station(path)
            for action in ('save','enable'):
                s.schedule.change(dict(action=action,**monday()))
            s.db.close()
            s=Station(path)
            try:
                self.assertFalse(s.schedule.armed)
                self.assertEqual(s.schedule.state(1)['plan'],check_hours(monday()))
                s.schedule.tick(datetime(2026,12,21,10))
                self.assertIsNone(s.active)
            finally:
                s.db.close()

    def test_multiple_scheduled_slots_and_disable(self):
        fleet=Fleet(':memory:')
        self.addCleanup(fleet.close)
        for i in (1,2):
            for action in ('save','enable'):
                fleet.schedule.change({**monday(),'location':i,'action':action})
        fleet.schedule.tick(datetime(2026,12,21,10))
        self.assertEqual(set(fleet.running),{1,2})
        fleet.schedule.change(dict(action='disable',location=1))
        self.assertEqual(set(fleet.running),{2})
        fleet.schedule.tick(datetime(2026,12,21,17))
        self.assertFalse(fleet.running)


class Reports(unittest.TestCase):
    def setUp(self):
        s=self.s=Station(':memory:')
        self.addCleanup(s.db.close)
        self.loc=s.add('=HYPERLINK("bad")',4)
        t=datetime(2026,12,21,10,14).timestamp()
        with patch('time.time',return_value=t):
            key=s.start(self.loc)
            s.spots.record(self.loc,key,[3,[[2,'@command',[],4,1]]])
        with s.db as db:
            db.executemany('INSERT INTO changes VALUES(?,?,?,?,?)',[(key,t,1,0,0),(key,t+60,2,1,0)])
            db.execute('UPDATE sessions SET entered=3,departed=1 WHERE id=?',(key,))

    def data(self,**changes):
        return report(self.s,False,{**dict(location=self.loc,period=0,format='csv'),**changes})

    def test_csv_safe_names_and_json_numeric(self):
        rows=list(csv.DictReader(io.StringIO(self.data()['content'])))
        self.assertEqual([r['type'] for r in rows],['camera','spot'])
        self.assertTrue(rows[0]['location'].startswith("'="))
        self.assertTrue(rows[1]['area'].startswith("'@"))
        other=json.loads(self.data(format='json')['content'])['rows']
        self.assertEqual([r['in'] for r in other],[3,4])
        self.assertEqual(other[1]['area'],'@command')
        self.assertNotIn('geometry',other[1])
        self.assertNotIn('camera_index',other[1])

    def test_interval_bucket_and_inclusive_dates(self):
        for period,n in [(15,3),(60,2),(1440,2)]:
            data=self.data(period=period,first='2026-12-21',last='2026-12-21')
            self.assertEqual(data['count'],n)
            self.assertEqual(sum(int(r['in']) for r in csv.DictReader(io.StringIO(data['content']))
                                 if r['type']=='camera'),3)
        self.assertEqual(self.data(last='2026-12-20')['count'],0)
        for msg in [dict(period=12),dict(location=True),dict(first='xxx'),dict(format='html')]:
            with self.assertRaises(ValueError):
                self.data(**msg)
        with self.assertRaises(ValueError):
            report(self.s,False,dict(location=0,period=0,format='json'),True)

    def test_fleet_report_counts_and_no_urls(self):
        fleet=Fleet(':memory:')
        self.addCleanup(fleet.close)
        fleet.start(1)
        fleet._update(1,fleet.clock()+1,(10,5),None,[])
        for period in (0,60):
            data=report(fleet,True,dict(location=0,period=period,format='json'))
            self.assertEqual(json.loads(data['content'])['rows'][0]['in'],10)
            self.assertNotIn('source',data['content'])


class Shared(unittest.TestCase):
    def setUp(self):
        self.f=Fleet(':memory:',booth_profiles(),True,clock=lambda:100)
        self.f.display=Mock()
        self.addCleanup(self.f.close)
        self.a=self.f.alignment
        for i in (1,2):
            self.f.running[i]=dict(id=i,dims=(960,540),drawing=None,commands=deque(),stop=None,
                                  last=100,process=None)
        self.marks=[[(150,120),(720,120),(850,440),(90,440)],
                    [(810,140),(220,100),(120,460),(900,420)]]

    def act(self,action,**kw):
        self.a.apply(dict(action=action,revision=self.a.revision,**kw))

    def align(self):
        self.act('begin',ids=[1,2])
        for i,v in enumerate(self.marks,1):
            self.a.message(i,'marks',self.a.revision,v)
        self.act('apply',width=400,depth=300)

    def test_project_to_opposite_angles_without_replacing_primary(self):
        self.align()
        self.act('add',name='Table',vertices=[[25,25],[160,25],[140,140],[25,160]])
        self.assertEqual(len(self.a.pairs),2)
        for i in (1,2):
            p=Panel(Mock(EVENT_LBUTTONDOWN=1,EVENT_LBUTTONUP=4),960,540)
            original=p.counter
            for cmd in self.f.running[i]['commands']:
                p.command(cmd)
            self.assertEqual(p.shared[0][1].zone.vertices,tuple(self.marks[i-1]))
            c=p.shared[1][1]
            for image,cm in zip(c.zone.vertices,c.floor.boundary.vertices):
                self.assertLess(max(abs(a-b) for a,b in zip(c.floor.project(*image),cm)),1.1)
            p.command(('mouse',[.1,.1,.2,.3]))
            self.assertIs(p.counter,original)
            self.assertEqual([r['name'] for r in p.spots.badges((5,8))],['Whole booth','Table'])
        self.act('remove',index=1)
        self.assertEqual(len(self.a.pairs),1)
        self.act('unlink')
        self.assertIsNone(self.a.layout)
        self.assertFalse(self.a.locked(1))

    def test_marking_undo_bad_calibration_and_stop(self):
        self.act('begin',ids=[1,2])
        p=Panel(Mock(EVENT_LBUTTONDOWN=1,EVENT_LBUTTONUP=4),960,540)
        p.command(self.f.running[1]['commands'].popleft())
        for x,y in self.marks[0]:
            p.command(('mouse',[x/959,y/539]*2))
        self.assertEqual(p.marks,self.marks[0])
        self.act('undo',camera=1)
        p.command(self.f.running[1]['commands'].popleft())
        self.assertEqual(len(p.marks),3)
        self.a.message(1,'marks','old',self.marks[0])
        self.assertEqual(self.a.state()['draft']['counts'],[0,0])
        with self.assertRaises(ValueError):
            self.act('apply',width=400,depth=300)
        self.f._finish(1,'Failed')
        self.assertIsNone(self.a.draft)
        self.assertFalse(self.a.locked(2))

    def test_stale_edit_invalid_spot_and_late_events(self):
        old=self.a.revision
        self.align()
        gen=self.a.generation
        with self.assertRaises(ValueError):
            self.a.apply(dict(action='unlink',revision=old))
        for v in [[(1,1),(50,50),(60,50),(5,70),(50,0)],[(0,0),(401,10),(2,40)],[(0,0)]*3]:
            with self.assertRaises(ValueError):
                self.act('add',name='Invalid',vertices=v)
        self.assertEqual(self.a.generation,gen)
        self.a.message(1,'projected',gen-1,100,[([(True,.3,.3)],[])])
        self.assertFalse(self.a.pairs[0].pending)
        self.f._finish(2,'Failed')
        self.assertFalse(self.a.generation)
        self.assertFalse(self.a.locked(1))

    def test_shared_crossing_saved_once_and_guarded(self):
        self.align()
        for i in (1,2):
            floor=self.a.pairs[0].floors[i]
            x,y=floor.reverse(0,160)
            self.a.message(i,'projected',self.a.generation,100,[([(True,x/960,y/540)],[])])
        self.f.clock=lambda:101
        for i in (1,2):
            self.a.message(i,'projected',self.a.generation,101,[([],[])])
        self.f.end_pair(self.a.pairs[0])
        self.a.generation=None
        data=report(self.f,True,dict(location=0,format='json',period=0))
        self.assertEqual(data['count'],1)
        row=json.loads(data['content'])['rows'][0]
        self.assertEqual((row['in'],row['paired_in']),(1,1))
        self.assertNotIn('marks',data['content'])
        from trends import series
        area=self.a.pairs[0].area_id
        series1=series(self.f.db,1,60,True,spot=-area)
        series2=series(self.f.db,2,60,True,spot=-area)
        self.assertEqual(series1,series2)
        self.assertEqual(sum(r[1] for r in series1),1)
        for location in (0,1,2):
            data=report(self.f,True,dict(location=location,format='json',period=15))
            self.assertEqual(data['count'],1)
            row=json.loads(data['content'])['rows'][0]
            self.assertEqual((row['type'],row['area_id'],row['in']),('shared_estimate',area,1))

    def test_changed_dimensions_do_not_reuse_plan(self):
        self.align()
        self.a.deactivate()
        self.f.running[2]['dims']=(720,540)
        self.a.activate()
        self.assertFalse(self.a.generation)
        self.assertTrue(self.a.warning)
