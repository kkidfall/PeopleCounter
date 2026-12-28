"""Booth-wide registration, association, history and controller checks."""
from collections import deque
from math import dist
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from app import Panel
from booth import Event, Maps, boundary_events, fit_points, groups, project
from dashboard import booth_profiles
from fleet import Fleet
from reports import report
from trends import series


SIZE=(960,540)
# Deliberately unordered. The fifth point is outside the first four.
POINTS=[(130,130),(600,400),(650,110),(220,395),(825,260)]
M=[[.84,.08,42],[-.11,.95,83],[.00023,.00013,1]]
N=[[-.87,.04,870],[.12,1.1,7],[.0001,.0003,1]]


def views(a,b):
    return [dict(size=SIZE,marks=points) for points in (a,b)]


def shifted(points,m):
    return [project(m,p) for p in points]


def registration(first,second,matrix):
    return dict(ids=[first,second],views=views(POINTS,shifted(POINTS,matrix)))


def evidence(camera,x,t=10,inside=True):
    p=(x,250)
    if camera>=2:
        p=project(M,p)
    if camera==3:
        p=project(N,p)
    return Event(camera,t,inside,p)


class ProjectionTests(TestCase):
    def test_scattered_points_and_perspective(self):
        for n in (3,4,5):
            src=POINTS[:n]
            target=shifted(src,M)
            matrices,fit=fit_points(views(src,target))
            self.assertEqual(fit['matches'],n)
            self.assertEqual(fit['model'],'Affine' if n==3 else 'Perspective')
            for p,q in zip(src,target):
                self.assertLess(dist(project(matrices[0],p),q),.01)
                self.assertLess(dist(project(matrices[1],q),p),.01)
            if n>3:
                self.assertLess(dist(project(matrices[0],(340,211)),project(M,(340,211))),.01)

    def test_bad_points_rejected(self):
        for pts in [POINTS[:2],[(12,60),(40,59),(85,60)],POINTS[:3]+[POINTS[1]]]:
            with self.assertRaises(ValueError):
                fit_points(views(pts,pts))
        with self.assertRaises(ValueError):
            fit_points(views(POINTS,POINTS[:4]+[(10,21)]))

    def test_dots_do_not_draw_a_boundary(self):
        cv=Mock(EVENT_LBUTTONDOWN=1,EVENT_LBUTTONUP=4)
        panel=Panel(cv,*SIZE)
        panel.command(('landmarks','test'))
        for x,y in POINTS:
            panel.command(('mouse',[x/959,y/539]*2))
        panel.draw(Mock(),[],'test')
        self.assertEqual(panel.marks,POINTS)
        cv.line.assert_not_called()
        self.assertFalse(panel.shared)

    def test_exterior_gate_and_primary_do_not_mix(self):
        panel=Panel(Mock(),*SIZE)
        panel.spots.add('Side',[(80,140),(870,140),(220,320)],True)
        panel.spots.add('Display',[(200,110),(320,210),(100,300)])
        for _,counter in panel.spots.items.values():
            counter.events=[(True,355,172)]
        panel.counter.events=[(False,500,150)]
        self.assertEqual(boundary_events(panel,'openings'),[(True,(355,140))])
        self.assertFalse(boundary_events(panel,'primary')[0][0])


class MatchTests(TestCase):
    def setUp(self):
        self.maps=Maps([1,2,3],[registration(1,2,M),registration(2,3,N)])

    def resolve(self,events):
        return groups(events,self.maps)

    def test_three_copies_one_count_even_in_reverse_arrival_order(self):
        for order in [(1,2,3),(3,1,2),(3,2,1)]:
            found=self.resolve([evidence(i,200+3*i,10+.18*i) for i in order])
            self.assertEqual(len(found),1)
            self.assertEqual(len(found[0][0]),3)

    def test_middle_view_missing_but_transitive_projection_works(self):
        self.assertEqual(len(self.resolve([evidence(3,320),evidence(1,320)])),1)
        with self.assertRaises(ValueError):
            Maps([1,2,3],[registration(1,2,M)])

    def test_distant_unsynchronized_or_reverse_direction(self):
        for other in [evidence(2,410),evidence(3,210,10.9),evidence(2,210,10.2,False)]:
            self.assertEqual(len(self.resolve([evidence(1,210),other])),2)

    def test_three_shoulder_to_shoulder_with_one_hidden(self):
        events=[evidence(i,x,10+.02*i) for i in (1,2,3) for x in (300,322,350) if (i,x)!=(2,322)]
        resolved=self.resolve(events)
        self.assertEqual(sorted(len(g) for g,u in resolved),[2,3,3])
        self.assertTrue(any(u for g,u in resolved))
        for group,_ in resolved:
            self.assertEqual(len(group),len(set(e.camera for e in group)))

    def test_perspective_uncertainty_and_magnified_error(self):
        # A modest error in a foreshortened view appears 4x larger in its partner.
        maps=Maps([1,2],[registration(1,2,[[.25,0,100],[0,1,0],[0,0,1]])])
        a=Event(1,10,True,(300,200))
        b=Event(2,10,True,(195,200))
        self.assertEqual(groups([a,b],maps),[([a,b],True)])
        far=Event(2,10,True,(295,200))
        self.assertEqual(len(groups([a,far],maps)),2)

    def test_chain_does_not_merge_endpoints_far_apart(self):
        self.assertEqual(len(self.resolve([evidence(i,300,10+.5*i) for i in (1,2,3)])),2)
        self.assertEqual(len(self.resolve([evidence(1,310),evidence(1,310),evidence(3,310)])),2)


class BoothTests(TestCase):
    def setUp(self):
        folder=TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(folder.cleanup)
        self.path=Path(folder.name)/'booth.db'
        self.cfg=booth_profiles()
        self.cfg['feeds'].append(dict(self.cfg['feeds'][0],id=3,source=2,name='Side'))
        self.now=10
        self.f=f=Fleet(self.path,self.cfg,True,clock=lambda:self.now)
        self.addCleanup(f.close)
        self.a=f.alignment
        f.display=Mock()
        for i in (1,2,3):
            f.db.execute('INSERT INTO runs(id,location,started) VALUES(?,?,100)',(i,i))
            f.running[i]=dict(id=i,dims=SIZE,drawing=None,commands=deque(),stop=None,last=10,process=None)
        self.start=dict(ids=[1,2,3],runs=[1,2,3],source='primary',confirmed=True)

    def action(self,action,**values):
        self.a.apply(dict(revision=self.a.revision,action=action,**values))

    def link(self,i,j,m,n):
        self.action('begin',ids=[i,j],runs=[i,j],method='landmarks')
        pts=POINTS[:n]
        for cam,marks in zip((i,j),(pts,shifted(pts,m))):
            self.a.message(cam,'marks',self.a.revision,marks)
        self.assertIsNotNone(self.a.state()['draft']['fit'])
        with self.assertRaises(ValueError):
            self.action('apply',confirmed=True,count=n-1)
        self.action('apply',confirmed=True,count=n)
        self.assertFalse(self.a.locked(i))
        self.assertFalse(self.a.pairs)

    def test_daily_total_graph_reports_and_restart(self):
        self.link(1,2,M,4)
        with self.assertRaises(ValueError):self.action('booth-start',**self.start)
        self.link(2,3,N,5)
        self.action('booth-start',**self.start)
        b=self.f.booth
        for i in (1,2,3):
            p=evidence(i,225).point
            b.receive(i,b.key,10,[(True,p),(False,p)])
        self.assertEqual(self.f.state(1)['booth']['pending'],6)
        self.now=12.3
        b.advance()
        item=self.f.state(2)['booth']
        self.assertEqual((item['entered'],item['departed'],item['merged']),(1,1,4))
        chart=series(self.f.db,3,1440,True,spot=1)
        self.assertEqual(chart[-1][1:],[1,1])
        for period in (0,15,60,1440):
            data=report(self.f,True,dict(format='json',location=0,period=period))
            totals=[r for r in json.loads(data['content'])['rows'] if r['type']=='booth_total']
            self.assertEqual([(r['in'],r['out']) for r in totals],[(1,1)])
        self.f._finish(2,'Failed')
        self.assertIn('unavailable',self.f.state(1)['booth']['warning'])
        for i in (1,3):
            b.receive(i,b.key,12.3,[(True,evidence(i,250).point)])
        self.f._finish(3,'Stopped')
        self.f._finish(1,'Stopped')
        other=Fleet(self.path,self.cfg,True)
        try:
            state=other.state(3)['booth']
            self.assertTrue(state['enabled'])
            self.assertEqual(state['entered'],2)
            self.assertEqual(state['merged'],5)
            self.assertEqual(state['live'],[])
        finally:
            other.close()

    def test_a_bumped_camera_is_left_out_and_named_beside_the_total(self):
        self.link(1,2,M,4)
        self.link(2,3,N,5)
        self.action('booth-start',**self.start)
        b=self.f.booth
        self.f.running[2]['quality']=dict(moved=True)
        # The same visitor, seen by the bumped camera somewhere else.
        for i in (1,2,3):
            x,y=evidence(i,225).point
            b.receive(i,b.key,10,[(True,(x+220,y+90) if i==2 else (x,y))])
        self.now=12.3
        b.advance()
        state=self.f.state(1)['booth']
        self.assertEqual(state['entered'],1)
        self.assertEqual(state['live'],[1,3])
        self.assertIn('Camera 2 may have moved',state['warning'])
        self.f.running[2]['quality']=dict(moved=False)
        self.assertEqual(self.f.state(1)['booth']['live'],[1,2,3])
        self.assertFalse(self.f.state(1)['booth']['warning'])

    def test_upgrade_old_pair_without_connecting_the_points(self):
        self.action('begin',ids=[1,2],method='manual')
        quad=[POINTS[n] for n in (0,2,1,3)]
        for i in (1,2):
            self.a.message(i,'marks',self.a.revision,quad)
        self.action('apply',width=800,depth=400)
        self.assertTrue(self.a.locked(1))
        with self.assertRaises(ValueError):self.action('reuse')
        self.action('reuse',confirmed=True)
        self.assertFalse(self.a.locked(1))
        self.assertTrue(self.a.state()['plan']['landmarks'])
        self.assertEqual(len(self.a.links),1)
        self.assertEqual(self.f.db.execute('SELECT count(*) FROM comparisons WHERE ended IS NOT NULL').fetchone()[0],1)

    def test_pause_unlink_and_stale_events(self):
        self.link(1,2,M,3)
        self.link(2,3,N,4)
        with self.assertRaises(ValueError):
            self.action('booth-start',**dict(self.start,source='openings'))
        with self.assertRaises(ValueError):
            self.action('booth-start',**dict(self.start,runs=[1,3,2]))
        self.action('booth-start',**self.start)
        with self.assertRaises(ValueError):self.action('unlink')
        b=self.f.booth
        self.assertTrue(self.f.state(1)['booth']['approximate'])
        b.receive(1,b.key,8,[(True,(41,42))])
        b.receive(2,b.key+1,10,[(True,(41,42))])
        self.assertEqual(b.skipped,1)
        self.assertFalse(b.pending)
        self.action('booth-stop')
        self.action('unlink')
        self.assertEqual(len(self.a.links),1)
