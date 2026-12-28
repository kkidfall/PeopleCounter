"""Camera-free event tests. Distances are centimetres."""
import base64
from collections import deque
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock
from xml.etree import ElementTree
import zipfile

from counter import Polygon
from dashboard import Runtime,booth_profiles
from event_report import export
from fleet import Fleet
from health import MapTiming,Processing,foot_samples
from venue import DEFAULT,score,validate,registrations
from visits import Visits,fuse
from booth import fit_points


AREA=[[130,35],[560,35],[560,440],[130,440]]
IMAGE=[[45,40],[590,40],[590,450],[45,450]]
ANCHOR=dict(image=IMAGE,floor=IMAGE,size=[640,480])
PLAN=dict(DEFAULT,size=[640,480],boundary=AREA,cameras=[1],anchors={'1':ANCHOR})
X=[60,80,105,126,141,155,178,205,228,250,251,255,250,229,200,175,150,124,106,90,68]


class VisitsTest(unittest.TestCase):
    def replay(self,people=1,views=3,missing=False,marker=False,areas=()):
        visits=Visits([640,480],Polygon(tuple(map(tuple,AREA)),8),areas,1,2)
        total={}
        for j,x in enumerate(X):
            sample={i:[((x+2*i,110+54*n),marker) for n in range(people) if not (
                 missing and (j in (7,8) or i==0 and 10<=j<=15))] for i in range(views)}
            visits.update(j*.2,sample)
            for k,value in visits.delta.items():
                total[k]=total.get(k,0)+value
        return visits,total

    def test_group_of_three_with_two_missing_samples(self):
        for views in (1,2,3):
            _,t=self.replay(3,views,True)
            self.assertEqual((t['entered'],t['departed'],t['complete'],t['engaged']),(3,3,3,3))
            self.assertEqual(t['merged']>0,views>1)

    def test_school_of_close_tracks_uncertain(self):
        points,ambiguous=fuse({1:[((100,55),False),((121,55),False)],2:[((113,55),False)]})
        self.assertEqual(len(points),2)
        self.assertTrue(ambiguous)

    def test_staff_from_zone_and_colour(self):
        area=Polygon(((20,40),(96,40),(96,210),(20,210)))
        for args in [dict(marker=True),dict(areas=[('staff','Staff',area)])]:
            _,t=self.replay(**args)
            self.assertEqual(t.get('entered',0),0)
            self.assertEqual((t['staff_in'],t['staff_out']),(1,1))

    def test_live_staff_mark_expires_and_not_reused(self):
        visits,_=self.replay()
        key=visits.live(4)[0]['key']
        visits.mark_staff(key)
        self.assertTrue(visits.live(4)[0]['staff'])
        visits.update(6,{})
        self.assertFalse(visits.items)
        with self.assertRaises(ValueError):visits.mark_staff(key)

    def test_pass_and_partial_visit_do_not_invent_exit(self):
        visits=Visits([640,480],Polygon(tuple(map(tuple,AREA)),8),[])
        for n in range(14):
            visits.update(n*.15,{1:[((55,100),False),((80+n*20,230),False)]})
        visits.update(4,{})
        self.assertEqual(visits.delta['passers'],1)
        self.assertEqual(visits.delta['incomplete'],1)
        self.assertFalse(visits.delta['departed'])

    def test_one_direction_one_to_one_score(self):
        r=score([(1,True),(1.2,True),(4,False)],[(1.1,True),(4.2,True),(5.4,False)])
        self.assertEqual((r['matched'],r['extra'],r['missed'],r['f1']),(1,2,2,33.3))

    def test_zero_reference_no_fabricated_score(self):
        self.assertIsNone(score([],[])['f1'])


class EventTest(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory(dir='.')
        self.addCleanup(temp.cleanup)
        self.file=Path(temp.name)/'test.db'
        self.now=10.
        self.f=Fleet(self.file,booth_profiles(),True,clock=lambda:self.now)
        self.addCleanup(self.f.close)
        self.f.db.execute('INSERT INTO runs(id,location,started) VALUES(1,1,10)')
        self.f.running[1]=dict(id=1,dims=(640,480),commands=deque(),drawing=None,stop=None,last=10,process=None)
        self.v=self.f.venue
        self.action('save',plan=PLAN)

    def action(self,action,**fields):
        if self.v.testing and action in ('tap','undo-tap','finish-test'):
            for k in ('id','sequence'):
                fields.setdefault(k,self.v.testing[k])
        return self.v.command(dict(action=action,event=self.v.key,revision=self.v.revision,**fields))

    def replay(self):
        for n,x in enumerate(X):
            self.now=10+n*.18
            self.v.observe(1,self.v.revision,self.now-.13,[(x,110,False)])
            self.v.tick()

    def test_projection_and_grid(self):
        self.assertTrue(all(cell==[1] for cell in self.v.grid))
        self.assertEqual(len(self.v.overlays[1]),4)
        self.assertAlmostEqual(self.v.maps[1].at((400,260))[0],400)

    def test_boundary_strips_require_both_sides_in_one_camera(self):
        m=self.v.maps[1]
        spans=self.v.state()['edgeSpans'][1]
        self.assertIsNone(spans[0])  # y=35, outside approach is above the frame
        self.assertEqual(spans[1],(0,1))
        self.assertIsNone(spans[2])  # bottom row y=480 is outside
        self.assertEqual(spans[3],(0,1))
        self.assertIsNone(m.span((123,90),(123,90)))
        a,b=(100,120),(500,120)
        crop=(180,60,380,200)
        for got,want in [(m.span(a,b,crop),(.2,.7)),(m.span(b,a,crop),(.3,.8))]:
            for x,y in zip(got,want):
                self.assertAlmostEqual(x,y)
        self.assertIsNone(m.span(a,b,(180,110,380,200)))
        self.assertIsNone(m.span(a,b,(180,60,380,130)))

    def test_boundary_span_perspective_matches_pixel_coverage(self):
        m=self.v.maps[1]
        a,b=(100,100),(560,330)
        from math import dist
        nx,ny=(-40*(b[1]-a[1])/dist(a,b),40*(b[0]-a[0])/dist(a,b))
        region=(120,10,540,460)
        for scale in (1,-1):
            m.back=[[scale*c for c in row] for row in [[1,.1,0],[0,1,0],[-.002,.0001,1]]]
            lo,hi=m.span(a,b,region)
            self.assertTrue(0<lo<hi<1)
            for n in range(201):
                t=n/200
                x,y=(r+t*(s-r) for r,s in zip(a,b))
                expected=all(m.visible((x+d*nx,y+d*ny),region) for d in (-1,0,1))
                self.assertEqual(lo<=t<=hi,expected)

    def test_camera_focus_crop_limits_coverage_and_preserves_coordinates(self):
        import numpy as np
        from health import detection_region
        from detector import analyse
        self.f.running.clear()
        opts=dict(camera=1,action='processing',processor='CPU',adaptive=False,lens=0,reconnect=False)
        for bad in ([1.05,4,59,77],[2,4,9,77],[-3,3,66,77],[False,5,88,88],[0,0,1],True):
            with self.assertRaises(ValueError):self.f.health.save(dict(opts,focus=bad))
        self.f.health.save(dict(opts,focus=[25,10,75,90]))
        rect=detection_region((640,480),self.f.health.options[1])
        self.assertEqual(rect,(160,48,480,432))
        self.assertEqual(sum(bool(cell) for cell in self.v.grid),18*16)
        self.assertEqual(self.v.state()['edgeSpans'][1],[None]*4)
        def detect(view):
            self.assertEqual(view.shape,(384,320,3))
            return [(4,6,30,61)]
        image=np.zeros((480,640,3),dtype=np.uint8)
        self.assertEqual(analyse(detect,image,image,region=rect)[0],[(164,54,190,109)])
        self.f.health.save(dict(opts,focus=[31.2,41.7,80.7,94.4]))
        self.assertEqual(detection_region((960,540),self.f.health.options[1]),(300,225,775,510))
        self.f.health.save(dict(opts,focus=None))
        self.assertTrue(all(cell==[1] for cell in self.v.grid))

    def test_linked_camera_and_physical_reverse(self):
        target=[[x+65,y] for x,y in IMAGE]
        views=[dict(size=[640,480],marks=IMAGE),dict(size=[720,480],marks=target)]
        matrices,_=fit_points(views)
        layout=dict(ids=[1,2],views=views,matrices=matrices,landmarks=True)
        maps=registrations(dict(PLAN,cameras=[1,2]),[Mock(layout=layout)])
        self.assertAlmostEqual(maps[2].at((245,50))[0],180)
        self.assertAlmostEqual(maps[2].pixel((180,50))[0],245)

    def test_camera_chain_round_trip_and_two_of_three_return(self):
        from math import dist
        from booth import project
        first=[[1,-.17,200],[.12,.8,24],[0,0,1]]
        second=[[1.45,.15,-45],[-.045,1.1,38],[0,.0005,1]]
        def image(i,p):
            return p if i==1 else project(first if i==2 else second,p)
        def link(i,j):
            views=[dict(size=[960,540],marks=[image(n,p) for p in IMAGE]) for n in (i,j)]
            matrices,_=fit_points(views)
            return Mock(layout=dict(ids=[i,j],views=views,matrices=matrices,landmarks=True))
        for origin in (1,3):
            anchor=dict(size=[960,540],floor=IMAGE,image=[list(image(origin,p)) for p in IMAGE])
            plan=dict(PLAN,cameras=[1,2,3],anchors={str(origin):anchor})
            maps=registrations(plan,[link(1,2),link(2,3)])
            tracker=Visits(plan['size'],Polygon(tuple(map(tuple,AREA)),8),[],visible=lambda i,p:maps[i].visible(p))
            events=[]
            for n,x in enumerate(X):
                views={}
                for i,m in maps.items():
                    rows=views[i]=[]
                    for k in range(3 if n<11 else 2):
                        if k==i-1:
                            continue
                        p=(x,120+75*k)
                        self.assertLess(dist(m.at(m.pixel(p)),p),.001)
                        self.assertLess(dist(m.at(image(i,p)),p),.001)
                        rows.append((m.at(image(i,p)),False))
                tracker.update(n/8,views)
                events.extend(d for _,d in tracker.crossings)
            self.assertEqual(events,[True]*3+[False]*2)

    def test_delayed_sample_counts_once(self):
        self.action('start')
        self.replay()
        totals=self.v.today()
        self.assertEqual((totals['entered'],totals['departed'],totals['complete']),(1,1,1))
        history=self.action('history',key=self.v.key)
        slot=next(iter(history['slots'].values()))
        self.assertTrue(slot['heat'])
        self.assertNotIn('dots',str(history))
        self.action('pause')
        self.action('new',plan=dict(PLAN,name='Other'))
        self.assertEqual(self.v.today()['entered'],0)
        self.action('switch',key=1)
        self.assertEqual(self.v.today()['entered'],1)
        other=Fleet(self.file,booth_profiles(),True)
        try:
            self.assertEqual(other.venue.today(),totals)
            self.assertFalse(other.venue.enabled)
            self.assertEqual(other.venue.visits.items,[])
        finally:
            other.close()

    def test_never_count_same_frame_twice(self):
        self.action('start')
        self.v.observe(1,self.v.revision,10,[(40,40,False)])
        self.v.tick()
        self.now=10.2
        self.v.tick()
        self.assertEqual(self.v.visits.items[0].samples,1)

    def test_many_taps_undo_and_replay_rejection(self):
        self.action('start')
        self.action('test',scenario='groups')
        trial=self.v.state()['trial']
        self.assertEqual(trial['remaining'],600)
        token={k:trial[k] for k in ('id','sequence')}
        self.action('tap',inside=True,count=3,**token)
        with self.assertRaises(ValueError):
            self.action('tap',inside=True,count=3,**token)
        self.action('tap',inside=False,count=5,staff=True)
        self.action('tap',inside=False,count=2)
        info=self.action('undo-tap')
        self.assertEqual(info['totals'],[3,0,0,5])
        self.action('finish-test')
        self.action('test')
        with self.assertRaises(ValueError):
            self.action('tap',inside=True,**token)
        with self.assertRaises(ValueError):
            self.action('undo-tap')
        for n in (0,6,True,1.5,'1'):
            with self.assertRaises(ValueError):
                self.action('tap',inside=False,count=n)

    def test_anonymous_aggregate_trial_history_and_changed_configuration(self):
        import csv,io
        self.action('save',plan=dict(PLAN,name='=example'))
        self.action('start')
        self.action('test',scenario='turns')
        self.action('tap',inside=True,count=2)
        self.action('finish-test')
        state=self.v.state()
        self.assertTrue(state['checkCurrent'])
        self.assertNotIn('_setup',state['check'])
        self.action('pause')
        self.action('save',plan=dict(PLAN,name='=example',boundary=[[160,50],[560,50],[560,420],[160,420]]))
        self.assertFalse(self.v.state()['checkCurrent'])
        rows=self.action('checks')
        self.assertEqual(rows[0]['trial']['scenario'],'Stops and turns')
        data=self.action('export-checks')['content']
        for key in ('anchors','_setup','staff_taps','device','template','ref='):
            self.assertNotIn(key,data)
        records=list(csv.DictReader(io.StringIO(data)))
        self.assertEqual(len(records),4)
        self.assertEqual(records[0]['Event'],"'=example")
        self.assertEqual(records[0]['Observer'],'2')
        self.assertFalse(self.v.history(self.v.key)['slots'])
        self.action('new',plan=PLAN)
        self.assertEqual(self.action('checks'),[])

    def test_history_limit_includes_old_checks_without_claiming_current(self):
        old=score([],[])
        old.update(incoming=score([],[]),outgoing=score([],[]))
        with self.f.db as db:
            db.executemany('INSERT INTO show_checks VALUES(?,?,?)',
                           [(self.v.key,i,json.dumps(old)) for i in range(15)])
        self.assertFalse(self.v.state()['checkCurrent'])
        self.assertEqual([r['stamp'] for r in self.action('checks')],list(range(14,2,-1)))
        self.assertEqual(self.action('export-checks')['content'].count('Legacy'),30)

    def test_interrupted_rehearsal_and_no_stale_observations(self):
        self.action('start')
        self.action('test')
        self.v.observe(1,self.v.revision,self.now-.05,[(70,110,False)])
        self.assertEqual(self.v.samples,{})
        self.action('tap',inside=True)
        self.f._finish(1,'Failed: fixture')
        self.assertIsNone(self.v.testing)
        self.assertEqual(self.v.state()['check']['trial']['reason'],'Camera stopped')
        with self.assertRaises(ValueError):
            self.action('test')

    def overlap_walk(self):
        self.action('save',plan=dict(PLAN,cameras=[1,2],anchors={'1':ANCHOR,'2':ANCHOR}))
        self.f.running[2]=dict(self.f.running[1],id=2,commands=deque())
        self.action('start')
        self.action('test',scenario='overlap')

    def test_timing_warning_appears_in_walk_and_export(self):
        import io,csv
        self.overlap_walk()
        self.now+=.25
        for _ in range(25):
            self.now+=.125
            for i in (1,2):
                self.f.running[i]['last']=self.now
                self.v.observe(i,self.v.revision,self.now-(.19 if i==2 else 0),[])
            self.v.tick()
        timing=self.v.state()['timing']
        self.assertEqual((timing['aligned'],timing['complete'],timing['p95']),(0,8,190))
        self.action('finish-test')
        trial=self.v.state()['check']['trial']
        self.assertEqual((trial['complete'],trial['late'],trial['worst'],trial['eligible']),(25,25,190,0))
        self.assertIsNone(self.v.state()['timing'])
        rows=list(csv.DictReader(io.StringIO(self.action('export-checks')['content'])))
        self.assertEqual([rows[0][k] for k in ('All cameras updated','Updates over 150 ms apart',
                        'Max camera spread ms')],['25','25','190'])
        self.action('pause')
        self.assertIsNone(self.v.state()['timing'])

    def test_read_time_queue_through_the_live_map(self):
        self.overlap_walk()
        start=self.now
        for n in range(27):
            self.now=start+n*.125
            for i,lag in [(1,0),(2,2)]:
                self.f.running[i]['last']=self.now
                if n>=lag:
                    stamp=start+(n-lag)*.125
                    x=70+min(150,(n-lag)*12)
                    self.v.observe(i,self.v.revision,stamp,[(x+i,115,False)])
            self.v.tick()
        timer=self.v.state()['timing']
        self.assertEqual((timer['rawP95'],timer['p95'],timer['behind'][2]),(250,0,250))
        self.assertEqual(timer['synced'],24)
        self.assertEqual(self.v.visits.last,self.now-.25)
        self.assertEqual(len(self.v.testing['actual']),1)
        self.assertTrue(self.v.sync.queues[1])
        self.action('finish-test')
        self.assertFalse(self.v.sync.queues)
        self.assertFalse(self.v.visits.crossing_history)

    def test_recovery_requires_manual_visitor_session(self):
        with self.assertRaises(ValueError):
            self.action('start',recover=True)
        self.overlap_walk()
        self.action('finish-test')
        self.action('pause')
        with self.assertRaises(ValueError):
            self.action('start',recover=1)
        self.action('save',plan=dict(self.v.plan,marker='00abcd'))
        with self.assertRaises(ValueError):
            self.action('start',recover=True)
        self.action('save',plan=dict(self.v.plan,marker=''))
        self.action('start',recover=True)
        self.assertTrue(self.v.state()['recovery'])
        with self.assertRaisesRegex(ValueError,'recovery'):
            self.action('staff',key=1)
        self.v.staff.request(1,1,'enroll',self.v.revision)
        self.assertIn('recovery',self.v.staff.message)
        self.action('pause')
        self.action('start')
        self.assertFalse(self.v.state()['recovery'])

    def recovery_walk(self,tap=False):
        # Each camera sees two inside points in turn. The averaged foot
        # stays in the neutral band, then both cameras lose the pedestrian.
        start=self.now
        samples=[(x,x+2) for x in (55,70,85,100,115)]+[(150,124)]*2+[(124,150)]*2+[None]*15
        for n,row in enumerate(samples):
            self.now=start+(n+1)/8
            for name in self.f.links:
                self.f.links[name]=self.now
            for i in (1,2):
                self.f.running[i]['last']=self.now
                feet=[] if row is None else [(row[i-1],115+2*i,False)]
                self.v.observe(i,self.v.revision,self.now,feet)
            self.v.tick()
            if tap and n==6:
                self.action('tap',inside=True)

    def test_recovery_comparison_and_persistence(self):
        self.overlap_walk()
        self.recovery_walk(tap=True)
        self.action('finish-test')
        result=self.v.state()['check']
        self.assertEqual((result['matched'],result['alternative']['matched']),(0,1))
        self.assertEqual(result['trial']['tracker'],'0.9.12')
        self.assertEqual(result['comparisons'][0]['tracker'],'0.9.11')
        self.assertGreater(result['trial']['eligible'],0)
        self.assertEqual(self.v.today()['entered'],0)
        self.action('pause')
        self.action('start',recover=True)
        self.assertFalse(self.v.state()['checkCurrent'])
        self.action('test',scenario='overlap')
        self.recovery_walk(tap=True)
        self.action('finish-test')
        result=self.v.state()['check']
        self.assertEqual((result['matched'],result['alternative']['matched']),(1,0))
        self.assertEqual(self.v.today()['entered'],0)
        self.recovery_walk()
        self.assertTrue(self.v.state()['recoveryReady'])
        totals=self.v.today()
        self.assertEqual((totals['entered'],totals['recovered_in'],totals['complete']),(1,1,0))
        history=self.v.history(self.v.key)
        from event_report import rows
        header,day,slot=list(rows(self.v.plan,history))
        for row in (day,slot):
            self.assertEqual([row[header.index(k)] for k in ['In','Out','Recovered in','Recovered out']],[1,0,1,0])
        self.now+=.6
        self.assertFalse(self.v.state()['recoveryReady'])

    def test_overlap_visitor_baseline_and_same_taps_per_camera(self):
        import io,csv
        self.overlap_walk()
        self.assertTrue(self.v.state()['trial']['visitorOnly'])
        with self.assertRaises(ValueError):
            self.action('tap',inside=True,staff=True)
        with self.assertRaises(ValueError):
            self.action('staff',key=1)
        for n,x in enumerate(X):
            self.now=10+n*.18
            for i,feet in [(1,[(x,110,False)]),(2,[])]:
                self.f.running[i]['last']=self.now
                self.v.observe(i,self.v.revision,self.now,feet)
            self.v.tick()
            if n in (4,18):
                self.action('tap',inside=n==4)
        self.assertNotIn('comparison',self.v.state()['trial'])
        self.action('finish-test')
        c=self.v.state()['check']
        old,one,two=c['comparisons']
        self.assertEqual([r['matched'] for r in (c,old,one,two)],[2,2,2,0])
        self.assertEqual([r['camera'] for r in (old,one,two)],[None,1,2])
        self.assertEqual((two['incoming']['gained'],two['outgoing']['gained']),(1,1))
        self.assertEqual(self.v.today()['entered'],0)
        self.assertNotIn('actual',str(c))
        self.assertNotIn('comparison',self.v.history(self.v.key))
        rows=list(csv.DictReader(io.StringIO(self.action('export-checks')['content'])))
        self.assertEqual(len(rows),12)
        self.assertEqual([r['View'] for r in rows[::2]],['Combined','Combined','Recovery on','Previous combined','Camera 1','Camera 2'])
        self.assertEqual(rows[-1]['Combined only'],'1')
        self.assertEqual(rows[-1]['Precision percent'],'')
        self.assertEqual(rows[-1]['Recall percent'],'0.0')

    def test_offline_view_does_not_look_like_a_perfect_overlap_check(self):
        self.overlap_walk()
        self.action('finish-test')
        c=self.v.state()['check']
        self.assertIn('Missing paired',c['trial']['reason'])
        self.assertNotIn('comparisons',c)

    def test_incomplete_walk_never_scores_a_comparison(self):
        self.overlap_walk()
        self.action('pause')
        c=self.v.state()['check']
        self.assertTrue(c['trial']['reason'])
        self.assertNotIn('comparisons',c)

    def test_overlap_requires_multiple_mapped_views_without_staff(self):
        self.action('start')
        with self.assertRaisesRegex(ValueError,'two mapped'):
            self.action('test',scenario='overlap')
        self.action('pause')
        self.action('save',plan=dict(PLAN,marker='00ff00',cameras=[1,2],anchors={'1':ANCHOR,'2':ANCHOR}))
        self.f.running[2]=dict(self.f.running[1],id=2,commands=deque())
        self.action('start')
        with self.assertRaisesRegex(ValueError,'visitor-only'):
            self.action('test',scenario='overlap')
        self.assertIsNone(self.v.testing)

    def test_group_comparison_keeps_individual_taps_and_directions(self):
        from venue import trial_score
        truth=[(0,True)]*3+[(5,False),(10,True)]
        result=trial_score(truth,[(0,True)]*2+[(5,False),(10,True)],[],[],
                           {None:(None,[(0,True)]*3+[(5,False)])})
        check=result['comparisons'][0]
        self.assertEqual((check['incoming']['gained'],check['incoming']['lost']),(1,1))
        self.assertEqual((check['outgoing']['gained'],check['outgoing']['lost']),(0,0))

    def test_trial_time_limit_and_invalid_setup(self):
        self.action('start')
        for invalid in (True,'custom',{}):
            with self.assertRaises(ValueError):
                self.action('test',scenario=invalid)
        self.action('test',scenario='empty')
        self.now+=600
        self.f.running[1]['last']=self.now
        for name in self.f.links:
            self.f.links[name]=self.now
        self.v.tick()
        self.assertIsNone(self.v.testing)
        self.assertEqual(self.v.state()['check']['trial']['duration'],600)
        self.assertEqual(self.v.state()['check']['trial']['reason'],'')
        self.assertIsNone(self.v.state()['check']['f1'])

    def test_validation_separate_from_analytics(self):
        self.action('start')
        self.action('test')
        self.replay()
        self.action('tap',inside=False)
        self.action('finish-test')
        result=self.v.state()['check']
        self.assertEqual((result['detected'],result['extra'],result['matched']),(2,1,1))
        self.assertEqual(self.v.today()['entered'],0)

    def test_live_locks_wrong_camera_and_unmapped(self):
        with self.assertRaises(ValueError):self.action('mark',camera=1,run=2)
        self.action('start')
        with self.assertRaises(ValueError):self.action('save',plan=PLAN)
        self.action('pause')
        self.action('save',plan=dict(PLAN,cameras=[1,2]))
        with self.assertRaises(ValueError):self.action('start')

    def test_setup_validation(self):
        for change in (dict(cameras=[True]),dict(cameras=[3]),dict(minimum=-1),dict(marker='zzzzzz'),
                       dict(size=[200,float('nan')]),dict(boundary=[[0,0],[12,0],[12,10]]),
                       dict(areas=[dict(kind='staff',name='Team',points=[[0,1]])]),
                       dict(anchors={'1':dict(ANCHOR,floor=[[1,1]]*4)})):
            with self.assertRaises(ValueError):
                validate(dict(PLAN,**change),self.f.feeds)

    def test_setup_image_order_and_size(self):
        art=base64.b64encode(bytes.fromhex('ffd8ff00')).decode()
        with self.assertRaises(ValueError):self.action('art',chunk=art,offset=1,done=True)
        self.action('art',chunk=art,offset=0,done=True)
        self.assertEqual(self.action('background'),art)
        self.action('new',plan=PLAN)
        self.assertEqual(self.action('background'),'')

    def test_report_formats(self):
        self.action('start')
        self.replay()
        for fmt in ['xlsx','pdf','csv']:
            content=self.action('export',key=1,format=fmt)['content']
            if fmt=='pdf':
                raw=base64.b64decode(content)
                self.assertTrue(raw.startswith(b'%PDF-1.4'))
                self.assertIn(b'/Count 1',raw)
            elif fmt=='xlsx':
                with zipfile.ZipFile(BytesIO(base64.b64decode(content))) as z:
                    self.assertIsNone(z.testzip())
                    for n in z.namelist():ElementTree.fromstring(z.read(n))
            else:
                self.assertIn('Trade show,Day',content)
                self.assertIn('15 min',content)
        with self.assertRaises(ValueError):self.action('export',key=1,format='exe')

    def test_desktop_path_rejects_stale_update(self):
        runtime=Runtime()
        runtime.booths=self.f
        def send(**kw):
            return runtime.pipe_request(dict(mode='booths',path='/venue',body=kw))['status']
        self.assertEqual(send(action='save',event=1,plan=PLAN,revision=0),400)
        self.assertEqual(send(action='history',key=1),200)
        self.assertEqual(send(action='history',key=1,x=' '*14500),400)


    def test_move_and_restore_staff_without_rewriting_observations(self):
        self.action('start')
        self.replay()
        def raw():
            return list(map(tuple,self.f.db.execute('SELECT * FROM show_minutes')))
        baseline=raw()
        for inside,key,staff in [(True,'entered','staff_in'),(False,'departed','staff_out')]:
            history=self.action('history',key=1)
            slot=next(k for k,d in history['slots'].items() if d[key])
            def adjust(undo):
                self.action('correct',inside=inside,slot=slot,undo=undo)
            adjust(False)
            self.assertEqual((self.v.today()[key],self.v.today()[staff]),(0,1))
            self.assertEqual(self.action('history',key=1)['slots'][slot][staff],1)
            with self.assertRaises(ValueError):adjust(False)
            adjust(True)
            self.assertEqual((self.v.today()[key],self.v.today()[staff]),(1,0))
            with self.assertRaises(ValueError):adjust(True)
        self.assertEqual(raw(),baseline)

    def test_pins_and_tracker(self):
        self.action('save',plan=dict(PLAN,pins={'1':[637,480]}))
        self.assertEqual(self.v.plan['pins']['1'],[637,480])
        for pins in ({'2':[1,2]},{'1':[641,480]},{'1':[True,5]}):
            with self.assertRaises(ValueError):self.action('save',plan=dict(PLAN,pins=pins))
        self.assertEqual(self.f.health.tracker(2),'steady')
        settings=dict(camera=2,processor='CPU',adaptive=False,lens=0,reconnect=False)
        self.f.health.save(dict(settings,tracker='classic'))
        self.assertEqual(self.f.health.tracker(2),'classic')
        with self.assertRaises(ValueError):self.f.health.save(dict(settings,tracker='oops'))

    def test_private_enrollment_and_suggestion_only(self):
        import numpy as np
        from staff_review import descriptor
        self.action('start')
        r=self.v.staff
        for action in ('enroll','compare','automatic'):
            with self.assertRaises(ValueError):self.action(action)
        runtime=Runtime()
        runtime.native=runtime.desktop=True
        runtime.booths=self.f
        def command(kind,run=1):
            runtime.window_command(1,run,(kind,self.v.revision))
        command('compare')
        self.assertFalse(r.scanning)
        command('enroll',2)
        self.assertIsNone(r.pending)
        command('enroll')
        ref=descriptor(np.random.default_rng(4).integers(30,220,(62,62),np.uint8))
        r.receive(1,r.pending[1],10,ref)
        self.assertFalse(r.scanning)
        self.assertEqual(r.state()['count'],1)
        command('compare')
        self.assertTrue(r.scanning)
        for n in range(3):
            self.now+=.32
            self.v.observe(1,self.v.revision,self.now,[(100,120,False)],r.epoch,[(0,ref)])
            self.v.tick()
            dot=self.v.state()['dots']
            if n>0:
                self.assertTrue(dot[0]['review'])
                self.assertFalse(dot[0]['staff'])
        self.assertEqual(self.v.today()['staff_in'],0)
        self.action('staff',key=dot[0]['key'])
        self.assertTrue(self.v.state()['dots'][0]['staff'])
        self.assertNotIn('gallery',json.dumps(self.v.state()))
        self.assertNotIn('review',json.dumps(self.action('history',key=1)))
        self.assertFalse(any(isinstance(x,bytes) for t in ('shows','show_minutes','show_checks')
                             for row in self.f.db.execute('SELECT * FROM '+t) for x in row))
        self.action('clear-review')
        self.assertFalse(ref.any())
        self.assertFalse(r.scanning)
        self.assertEqual(r.state()['count'],0)

    def test_stale_enrollment_response_and_expiry(self):
        import numpy as np
        self.action('start')
        r=self.v.staff
        def enroll():
            r.request(1,1,'enroll',self.v.revision)
            return r.pending[1]
        token=enroll()
        self.action('clear-review')
        r.receive(1,token,self.now,None)
        self.assertFalse(r.gallery)
        r.receive(1,enroll(),self.now,np.ones((25,59)))
        self.now+=7201
        self.v.tick()
        self.assertFalse(r.gallery)
        self.f.running[1]['last']=self.now
        self.f.links['This computer']=self.now
        r.receive(1,enroll(),self.now,np.ones((25,59)))
        self.action('pause')
        self.assertFalse(r.gallery)

    def test_review_only_needs_fresh_confirmation_each_time(self):
        import numpy as np
        from staff_review import descriptor
        self.action('start')
        review=self.v.staff
        rng=np.random.default_rng(39)
        ref=descriptor(rng.integers(15,230,(62,62),np.uint8))
        other=descriptor(rng.integers(15,230,(62,62),np.uint8))
        review.request(1,1,'enroll',self.v.revision)
        review.receive(1,review.pending[1],self.now,ref)
        review.request(1,1,'compare',self.v.revision)
        keys=set()
        for _ in range(2):
            for j,x in enumerate(X):
                self.now+=.32
                self.v.observe(1,self.v.revision,self.now,[(x,110,False),(x,260,False)],
                               review.epoch,[(0,ref),(1,other)])
                self.v.tick()
                if j==1:
                    first,second=self.v.state()['dots']
                    self.assertTrue(first['review'])
                    self.assertFalse(first['staff'] or second['review'] or second['staff'])
                    self.assertNotIn(first['key'],keys)
                    keys.add(first['key'])
                    self.action('staff',key=first['key'])
            self.now+=2
            self.v.tick()
            self.assertFalse(self.v.state()['dots'])
        counts=self.v.today()
        self.assertEqual([counts[k] for k in ('staff_in','staff_out','entered','departed')],[2,2,2,2])
        self.v.finish(1)
        self.assertFalse(review.gallery or review.scanning)

    def start_auto(self,hours=12):
        import numpy as np
        from staff_review import descriptor
        self.action('start')
        r=self.v.staff
        rng=np.random.default_rng(35)
        ref=descriptor(rng.integers(15,230,(62,62),np.uint8))
        guest=descriptor(rng.integers(15,230,(62,62),np.uint8))
        runtime=Runtime()
        runtime.native=runtime.desktop=True
        runtime.booths=self.f
        runtime.window_command(1,1,('enroll',self.v.revision,hours))
        r.receive(1,r.pending[1],self.now,ref)
        runtime.window_command(1,1,('automatic',self.v.revision))
        self.assertTrue(r.automatic)
        return r,ref,guest

    def walk(self,queries,epoch=None):
        for j,x in enumerate(X):
            self.now+=.32
            self.v.observe(1,self.v.revision,self.now,[(x,110,False),(x,260,False)],
                           self.v.staff.epoch if epoch is None else epoch,queries(j))
            self.v.tick()
        self.now+=2.2
        self.v.tick()
        self.assertFalse(self.v.visits.items)
        d=self.v.today()
        return [d[k] for k in ('auto_in','auto_out','staff_in','staff_out','entered','departed')]

    def test_returning_staff_automatically_excluded_without_dot_clicks(self):
        r,ref,guest=self.start_auto()
        for n in range(1,4):
            self.assertEqual(self.walk(lambda j:[(0,ref),(1,guest)]),[n]*6)
        self.assertTrue(r.automatic)
        self.assertNotIn(ref.tobytes(),self.file.read_bytes())
        self.v.finish(1)
        self.assertFalse(r.gallery or r.automatic or ref.any())
        self.assertFalse(self.v.enabled)
        self.assertIn('Map paused',r.message)
        self.assertTrue(self.v.state()['exclusionPaused'])

    def test_false_exclusion_reversible_and_bounded(self):
        _,ref,_=self.start_auto()
        self.assertEqual(self.walk(lambda j:[(0,ref)]),[1]*6)
        slots=self.v.history(1)['slots']
        for inside,visitor,staff,auto in [(True,'entered','staff_in','auto_in'),(False,'departed','staff_out','auto_out')]:
            slot=next(k for k,v in slots.items() if v[auto])
            def restore(undo):
                self.action('correct',inside=inside,slot=slot,undo=undo,restore=True)
            for undo,pair in [(False,(2,0)),(True,(1,1))]:
                restore(undo)
                d=self.v.today()
                self.assertEqual((d[visitor],d[staff]),pair)
                self.assertEqual(d[auto],1)
                with self.assertRaises(ValueError):restore(undo)

    def test_late_match_without_moving_crossing_minute(self):
        from staff_review import Vote
        v=Visits([640,480],Polygon(tuple(map(tuple,AREA)),8),[])
        for j,x in enumerate(X[:9]):
            stamp=j*.32
            row=((x,110),Vote(0,stamp) if j>=6 else False)
            v.update(stamp,{1:[row]},automatic=True,minute=60 if j<6 else 120)
        self.assertEqual(v.deferred[60].delta['auto_in'],1)
        self.assertFalse(v.delta['entered'] or v.delta['auto_in'])

    def test_insufficient_stale_and_ambiguous_evidence_remain_visitors(self):
        r,ref,guest=self.start_auto()
        for n,query in enumerate([lambda j:[(0,ref)] if j<2 else [],
                lambda j:[(0,ref),(1,ref)],lambda j:[(0,guest)],lambda j:[],
                lambda j:[(0,ref)]],1):
            self.assertEqual(self.walk(query,r.epoch-1 if n==5 else None),[0]*4+[n*2]*2)
        r.gallery.append(ref.copy())
        self.assertEqual(self.walk(lambda j:[(0,ref)]),[0]*4+[12]*2)

    def test_multiple_views_cannot_vote_three_times_or_disagree(self):
        from staff_review import Vote
        a,b=Vote(1,10),Vote(2,10)
        v=Visits([640,480],Polygon(tuple(map(tuple,AREA)),8),[])
        v.update(10,{i:[((60+i,100),a)] for i in range(3)},True)
        self.assertEqual(len(v.items[0].votes),1)
        v.update(10.3,{1:[((61,100),a)],2:[((60,100),b)]},True)
        self.assertFalse(v.items[0].votes)

    def test_auto_paused_expired_and_stale_request(self):
        r,ref,guest=self.start_auto(8)
        until=r.ends
        self.assertEqual(until,10+8*3600)
        self.action('stop-review')
        self.assertFalse(r.scanning or r.automatic)
        self.now+=5
        self.f.running[1]['last']=self.now
        self.f.links[self.f.feeds[1]['computer']]=self.now
        r.request(1,1,'enroll',self.v.revision,12)
        self.assertIsNone(r.pending)
        r.request(1,1,'enroll',self.v.revision,8)
        r.receive(1,r.pending[1],self.now,guest)
        self.assertEqual(r.ends,until)
        r.request(1,2,'automatic',self.v.revision)
        self.assertFalse(r.automatic)
        r.request(1,1,'automatic',self.v.revision)
        self.assertTrue(r.automatic)
        self.now=until
        self.v.tick()
        self.assertFalse(r.gallery or r.automatic or ref.any() or guest.any())

    def test_sleep_cannot_extend_enrollment_lifetime(self):
        from unittest.mock import patch
        r,ref,_=self.start_auto()
        with patch('staff_review.time.time',return_value=r.wall_end+5):
            self.v.tick()
        self.assertFalse(r.gallery or r.automatic or ref.any())

    def test_private_display_commands_only_allow_supported_shift_lengths(self):
        from monitor import Display
        commands=[]
        lines=[[1,2,'enroll',5,8],[1,2,'automatic',5],[1,2,'automatic',5,12],
               [1,2,'enroll',5,24],[1,2,'enroll',5,True],[1,2,'automatic',False]]
        stream=BytesIO(b''.join((json.dumps(line)+chr(10)).encode() for line in lines))
        Display._read(None,stream,lambda *row:commands.append(row))
        self.assertEqual(commands,[(1,2,('enroll',5,8)),(1,2,('automatic',5))])

    def test_automatic_and_staff_zones_cannot_be_combined(self):
        for details in [dict(marker='ff0000'),dict(areas=[dict(name='Staff',kind='staff',points=AREA)])]:
            self.action('save',plan=dict(PLAN,**details))
            self.action('start')
            r=self.v.staff
            r.gallery.append(Mock())
            r.ends=r.wall_end=1e12
            r.request(1,1,'automatic',self.v.revision)
            self.assertFalse(r.scanning or r.automatic)
            self.action('pause')

    def test_auto_revocation_and_override_on_current_visit(self):
        r,ref,guest=self.start_auto()
        for j,x in enumerate(X[:9]):
            self.now+=.32
            self.v.observe(1,self.v.revision,self.now,[(x,110,False)],r.epoch,
                           [(0,guest if j==3 else ref)])
            self.v.tick()
            t=self.v.visits.items[0]
            if j in (2,6):self.assertTrue(t.excluded)
            if j==3:self.assertFalse(t.excluded)
            if j==6:self.action('staff',key=t.key)
        self.assertTrue(t.override)
        self.assertFalse(t.excluded or t.staff or t.votes)

    def test_flush_on_map_pause_counts_pending_visitors(self):
        r,ref,guest=self.start_auto()
        for x in X[:8]:
            self.now+=.32
            self.v.observe(1,self.v.revision,self.now,[(x,110,False)],r.epoch,[])
            self.v.tick()
        self.assertFalse(self.v.today()['entered'])
        self.action('pause')
        self.assertEqual(self.v.today()['entered'],1)
        self.assertFalse(r.gallery or r.automatic)

    def test_ambiguous_matches_cannot_flag_staff(self):
        v=Visits([640,480],Polygon(tuple(map(tuple,AREA)),8),[])
        for n in range(5):
            v.update(n*.3,{1:[((80,120),False),((104,120),False)],2:[((90,120),'review')]})
        self.assertTrue(v.live(1.2))
        self.assertFalse(any(d['staff'] or d['review'] for d in v.live(1.2)))

    def test_review_does_not_exclude_crossings(self):
        for n,x in enumerate(X):
            if not n:self.action('start')
            self.now+=.3
            self.v.visits.update(self.now,{1:[((x,110),'review')]})
            if self.v.visits.delta:
                self.v.record(1700000000)
        d=next(iter(self.action('history',key=1)['days'].values()))
        self.assertEqual((d['entered'],d['departed'],d['staff_in'],d['staff_out']),(1,1,0,0))


class HealthTest(unittest.TestCase):
    def test_map_timing_warmup_skew_and_expiry(self):
        timer=MapTiming()
        ids=(1,2,3)
        self.assertIsNone(timer.state(0,ids))
        for n in range(21):
            now=n/10
            spread,late=timer.add(now,{1:now,2:now-.15,3:now-(.199 if n==10 else 0)},3)
            self.assertEqual(late,n==10)
            if n<20:
                self.assertIsNone(timer.state(now,ids)['aligned'])
        info=timer.state(2,ids)
        self.assertEqual((info['complete'],info['aligned'],info['late'],info['p95']),(10,9.5,1,150))
        self.assertEqual(info['behind'],{1:0,2:150,3:0})
        self.assertEqual(timer.add(2.1,{1:2.1},3),(None,False))
        info=timer.state(2.1,ids)
        self.assertEqual(info['rates'],{1:10,2:9.5,3:9.5})
        info=timer.state(12,ids)
        self.assertIsNone(info['p95'])
        self.assertEqual(info['behind'],dict.fromkeys(ids))
        self.assertEqual((info['complete'],info['late'],info['aligned']),(0,0,0))
        for n in range(150):
            timer.add(13+n/10,{},3)
        self.assertLessEqual(len(timer.rows),110)
        timer.clear()
        self.assertIsNone(timer.state(30,ids))

    def test_extractor_on_synthetic_textures_and_blank_no_face(self):
        import numpy as np
        from staff_review import Extractor,descriptor,similar
        rng=np.random.default_rng(11)
        x=rng.integers(30,210,(62,62),np.uint8)
        self.assertTrue(similar(descriptor(x),descriptor(x+20)))
        self.assertFalse(similar(descriptor(x),descriptor(rng.integers(30,210,x.shape,np.uint8))))
        self.assertIsNone(descriptor(np.zeros_like(x)))
        a=Extractor()
        blank=np.zeros((640,960,3),np.uint8)
        self.assertIsNone(a.extract(blank,True))
        a.extract=Mock(return_value=descriptor(x))
        self.assertEqual(list(a.queries(blank,(960,640),[(0,0,150,550),(45,0,300,540)],0)),[])
        a.extract.assert_not_called()
        self.assertEqual(len(list(a.queries(blank,(960,640),[(5,10,200,580)],0))),1)

    def test_processing_degrades_and_recovers(self):
        p=Processing(dict(analysis='native',adaptive=True))
        p.tune(4)
        self.assertEqual(p.level,'detail')
        p.tune(5)
        self.assertEqual(p.level,'standard')
        for _ in range(4):p.tune(20)
        self.assertEqual(p.level,'detail')

    def test_covered_view_warns_then_clears_without_marking_a_shift(self):
        import numpy as np
        p=Processing(dict(analysis='standard'))
        clean=np.repeat(np.random.default_rng(7).integers(0,256,(54,96,3),np.uint8),5,axis=0).repeat(5,axis=1)
        for n,expected in enumerate([False,False,False,False,False,False,True,True,False]):
            p.movement(4+n*4,clean if n in (0,3,7,8) else np.full_like(clean,130),[])
            self.assertEqual(p.obstructed,expected)
            self.assertFalse(p.moved)
        for _ in range(3):p.visibility(.5,16)
        self.assertTrue(p.obstructed)

    def test_camera_movement_needs_distributed_background(self):
        import numpy as np
        rng=np.random.default_rng(3)
        for narrow in (True,False):
            p=Processing(dict(analysis='standard'))
            img=rng.integers(0,256,(540,960,3),dtype=np.uint8)
            if narrow:
                img[:,:350]=img[:,610:]=0
            p.movement(10,img,[])
            for now in (14,18):p.movement(now,np.roll(img,28,axis=1),[])
            self.assertEqual(p.moved,not narrow)

    def test_aligned_feature_needs_one_clear_face_and_two_eyes(self):
        from staff_review import Extractor
        import numpy as np
        a=Extractor()
        frame=np.random.default_rng(9).integers(0,255,(220,220,3),np.uint8)
        a.faces=Mock()
        a.eyes=Mock()
        a.faces.detectMultiScale.return_value=[(20,10,160,160)]
        a.eyes.detectMultiScale.return_value=[(30,16,28,22),(100,16,28,22)]
        self.assertEqual(a.extract(frame,True).shape,(25,59))
        a.eyes.detectMultiScale.return_value=[(30,16,28,22)]
        self.assertIsNone(a.extract(frame,True))
        a.faces.detectMultiScale.return_value=[(20,10,160,160),(10,40,20,20)]
        self.assertIsNone(a.extract(frame,True))

    def test_lens_and_uniform(self):
        import numpy as np
        img=np.zeros((112,100,3),np.uint8)
        img[20:52,:,2]=255
        p=Processing(dict(analysis='standard',lens=.2))
        self.assertEqual(p.correct(img).shape,img.shape)
        self.assertTrue(foot_samples(img,[(0,0,100,100)],'ff0000')[0][2])
        self.assertFalse(foot_samples(img,[(0,0,100,100)],'')[0][2])

    def test_only_a_lost_device_with_retry_on_restarts(self):
        f=Fleet(':memory:',booth_profiles(),True,clock=lambda:20)
        self.addCleanup(f.close)
        f.cameras=Mock(bound={1:('bound-key','Camera')})
        f.start=Mock(side_effect=ValueError('missing'))
        h=f.health
        h.save(dict(camera=1,processor='CPU',adaptive=False,lens=0,reconnect=False))
        h.lost(1,dict(start=10),'Failed: input lost')
        self.assertFalse(h.pending)
        h.save(dict(camera=1,processor='CPU',adaptive=False,lens=0,reconnect=True))
        h.lost(1,dict(start=10,stop=11),'Failed: input lost')
        self.assertFalse(h.pending)
        h.lost(1,dict(start=10),'Failed: input lost')
        f.clock=lambda:25
        h.tick()
        f.start.assert_called_once_with(1,selection='bound-key')
        h.save(dict(camera=1,action='cancel-retry'))
        self.assertFalse(h.pending)


class ReviewWorkerTest(unittest.TestCase):
    def test_private_worker_samples_only_after_native_request(self):
        self.check_worker(False)

    def test_live_booth_total_keeps_staff_comparisons_active(self):
        self.check_worker(True)

    def check_worker(self,shared):
        from unittest.mock import patch
        import numpy as np
        import app
        import detector
        from workers import run_feed
        from staff_review import Extractor
        import cv2 as cv
        pending=deque()
        messages=[]
        # There is no decoder or camera in this test. Supply six generated
        # images and handle control messages exactly as the parent would.
        def frames(cv,args,queue,stop):
            for n in range(6):
                if stop.is_set():
                    return
                queue.put((20+n*.4,np.full((540,960,3),90+n,np.uint8)),timeout=1)
        def spec(epoch):
            return ('venue',dict(enabled=True,edges=[],revision=8,marker='',compare=epoch,review_until=30))
        def send(msg):
            messages.append(msg)
            if msg[0]=='size':
                pending.append(spec(None))
                if shared:
                    pending.append(('booth',(1,'primary')))
            if msg[0]=='feet':
                n=sum(p[0]=='feet' for p in messages)
                if n==1:pending.append(('enroll',(123,20.5)))
                if n==2:pending.append(spec(6))
                if n==4:pending.append(spec(None))
                if n==5:pending.append('stop')
        pipe=Mock()
        pipe.poll.side_effect=lambda timeout:bool(pending)
        pipe.recv.side_effect=pending.popleft
        pipe.send.side_effect=send
        synthetic=np.ones((25,59),np.uint8)
        with patch.object(cv,'VideoCapture',side_effect=AssertionError('Unexpected capture')) as camera, \
             patch.object(app,'capture',side_effect=frames),patch.object(detector,'load'), \
             patch.object(detector,'analyse',return_value=([(30,20,194,478)],[])), \
             patch.object(Extractor,'extract',return_value=synthetic) as extract:
            run_feed(pipe,'Fake',0,None,True,native=True)
        camera.assert_not_called()
        self.assertEqual(messages[-1],('end','Stopped'))
        self.assertEqual([m[1] for m in messages if m[0]=='enrolled'],[123])
        self.assertEqual([len(m) for m in messages if m[0]=='feet'],[4,4,6,6,4])
        self.assertEqual(extract.call_count,3)
        self.assertFalse(synthetic.any())
