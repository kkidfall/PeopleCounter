"""Offline geometry, preview, persistence and booth checks for matched boundaries."""
from collections import deque
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from app import Panel
from booth import boundary_events
from counter import Gate, Polygon, Zone, encode_zone
from fleet import Fleet
from projection import clip, overlaps, transform

SIZE=(960,540)
IDENTITY=[[1,0,0],[0,1,0],[0,0,1]]
REFLECT=[[-1,0,959],[0,1,0],[0,0,1]]
POINTS=[(100,120),(640,420),(670,120),(160,390),(410,310)]


def shape(zone):
    return encode_zone(zone,*SIZE)


def mapping(zone,*matrices):
    view=dict(size=SIZE,marks=POINTS)
    return transform(1,2 if isinstance(zone,Gate) else 1,'Front',shape(zone),
                     [(m,view,view) for m in matrices])


def offset(dx):
    return [[1,0,dx],[0,1,0],[0,0,1]]


class EdgeTests(TestCase):
    def test_clip_through_both_edges_and_grazing(self):
        self.assertEqual(clip((-5,50),(1000,50),SIZE),((0,50),(959,50)))
        self.assertIsNone(clip((5,-50),(110,-50),SIZE))
        self.assertIsNone(clip((-20,20),(20,-20),SIZE))
        self.assertIsNone(mapping(Gate((110,160),(160,160)),offset(840)))

    def test_partial_polygon_no_fake_seam(self):
        m=mapping(Zone(60,100,550,360),offset(-300))
        self.assertTrue(m.partial)
        self.assertEqual(len(m.edges),3)
        self.assertTrue(m.zone.side(0,200))
        self.assertIsNone(m.zone.side(250,200))
        self.assertFalse(m.zone.side(280,200))
        self.assertEqual(m.anchor,(0,100))
        self.assertIsNone(mapping(Zone(60,100,550,360),offset(1100)))

    def test_concave_region_can_leave_two_disconnected_pieces(self):
        z=Polygon(((10,20),(600,20),(600,100),(120,100),
                   (120,210),(600,210),(600,310),(10,310)))
        m=mapping(z,offset(-300))
        self.assertEqual(len(m.edges),6)
        self.assertTrue(m.zone.side(3,65))
        self.assertFalse(m.zone.side(3,147))
        self.assertTrue(m.zone.side(3,270))
        self.assertFalse(any(a[0]==b[0]==0 for a,b in m.edges))

    def test_mirrored_direction_perspective_and_two_reflections(self):
        gate=Gate((160,420),(160,80))
        for m in (REFLECT,[[-1,0,959],[0,1,0],[.0002,.0001,1]]):
            mirrored=mapping(gate,m)
            self.assertTrue(mirrored.zone.side(610,180))
            self.assertFalse(mirrored.zone.side(880,180))
        self.assertEqual(mapping(gate,REFLECT,REFLECT).zone,gate)
        self.assertEqual(mapping(gate,[[-1,0,0],[0,-1,0],[0,0,-1]]).zone,gate)

    def test_horizon_and_wrong_plane(self):
        for left,shift in [(220,-300),(780,-760)]:
            with self.assertRaises(ValueError):
                mapping(Zone(left,100,830,400),[[1,0,0],[0,1,0],[1,0,shift]])

    def test_distorted_perspective_projection_keeps_interior(self):
        matrix=[[.84,.08,42],[-.11,.95,83],[.00023,.00013,1]]
        m=mapping(Zone(110,80,710,360),matrix)
        self.assertTrue(m.zone.side(300,240))
        self.assertFalse(m.zone.side(30,230))
        self.assertEqual(len(m.edges),4)
        self.assertNotEqual(m.edges[0][0][1],m.edges[0][1][1])

    def test_bypass_clipped_gate_and_jitter(self):
        gate=mapping(Gate((60,200),(550,200)),offset(-300)).zone
        self.assertEqual(gate.a,(0,200))
        self.assertIsNone(gate.side(275,90))
        p=Panel(Mock(),*SIZE)
        p.command(('mirrors',(mapping(gate,IDENTITY),)))
        events=[]
        for y in (180,181,201,198,205,195,211,215,202,201,193,190):
            p.draw(Mock(),[(20,y-60,65,y)],'file',embedded=True)
            events.extend(boundary_events(p,'openings'))
        self.assertEqual(events,[(True,(42,200)),(False,(42,200))])

    def test_same_and_distinct_openings(self):
        line=Gate((30,130),(650,130))
        self.assertTrue(overlaps(line,Gate((820,136),(310,132))))
        self.assertFalse(overlaps(line,Gate((644,130),(865,130))))
        self.assertFalse(overlaps(line,Gate((200,120),(200,310))))

    def test_badges_and_effective_primary_local_shape_preserved(self):
        p=Panel(Mock(),*SIZE)
        old=p.counter
        m=mapping(Zone(200,100,550,360),offset(-350))
        p.command(('mirrors',(m,)))
        for x in (154,161,197,215,219):
            p.draw(Mock(),[(x-10,100,x+10,200)],'file',embedded=True)
        self.assertEqual(boundary_events(p,'primary'),[(False,(200,200))])
        self.assertEqual(p.spots.badges((0,1))[0]['point'],(0,100))
        self.assertIsNot(p.active_counter,old)
        p.command(('mirrors',()))
        self.assertIs(p.active_counter,old)
        self.assertFalse(p.active_counter.tracks)


class LinkedTests(TestCase):
    def setUp(self):
        temp=TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/'views.db'
        self.config=dict(feeds=[dict(id=i,source=i-1,name=f'Cam {i}') for i in range(1,4)])
        self.f=f=Fleet(self.path,self.config,True,clock=lambda:100)
        self.addCleanup(f.close)
        self.a=f.alignment
        self.original=shape(Zone(120,100,650,400))
        for i in (1,2,3):
            f.db.execute('INSERT INTO runs(id,location,started) VALUES(?,?,50)',(i,i))
            f.running[i]=dict(id=i,dims=SIZE,drawing=None,commands=deque(),stop=None,last=90,process=None,totals=(0,0))
            f._update(i,100,(0,0),self.original,[])
            self.extras(i,[])
        self.match(1,2,90)
        self.match(2,3,145)

    def match(self,i,j,dx):
        self.action('begin',method='landmarks',ids=[i,j],runs=[i,j])
        for cam,d in [(i,0),(j,dx)]:
            self.a.message(cam,'marks',self.a.revision,[(x+d,y) for x,y in POINTS])
        self.action('apply',confirmed=True,count=5)

    def action(self,action,**msg):
        self.a.apply(dict(action=action,revision=self.a.revision,**msg))

    def extras(self,i,rows):
        snapshot=(4,rows)
        self.f.spots.record(i,i,snapshot)
        self.f.projections.spots(i,snapshot)

    def mirrors(self,i):
        return self.f.running[i].get('mirrors',())

    def enable(self,**msg):
        self.action('project-boundary',**dict(dict(camera=1,run=1,spot=1,enabled=True),**msg))

    def test_first_frame_no_projection_then_same_geometry_manual_save(self):
        self.assertTrue(all(not self.mirrors(i) for i in (1,2,3)))
        self.f._update(1,101,(0,0),self.original,[],redrawn=True)
        self.assertEqual(self.mirrors(2)[0].anchor,(210,100))
        self.assertEqual(self.mirrors(3)[0].anchor,(355,100))
        self.assertTrue(self.f.state(1)['locations'][2]['projection']['received'][0]['via'])
        self.f._update(1,102,(0,0),shape(Zone(100,90,770,420)),[],redrawn=True)
        self.assertEqual(self.mirrors(3)[0].anchor,(335,90))
        self.assertTrue(self.mirrors(3)[0].partial)
        self.assertEqual(self.f.projections.local(3)[1][1],self.original)
        self.enable(enabled=False)
        self.assertFalse(self.mirrors(3))

    def test_direct_registration_wins_no_loops_and_unlink(self):
        self.enable()
        self.match(1,3,85)
        self.assertEqual([m.anchor for m in self.mirrors(3)],[(205,100)])
        self.assertFalse(self.mirrors(1))
        self.action('unlink')
        self.assertEqual(self.mirrors(3)[0].anchor,(355,100))
        self.action('unlink')
        self.assertFalse(self.mirrors(3))
        self.assertEqual(self.f.running[3]['commands'][-1],('mirrors',()))

    def test_main_source_switch_and_persistence(self):
        self.enable()
        self.enable(camera=2,run=2)
        self.assertFalse(self.mirrors(2))
        self.assertEqual(self.mirrors(1)[0].origin,2)
        other=Fleet(self.path,self.config,True)
        try:
            self.assertEqual(other.projections.state[3]['received'][0]['camera'],2)
            self.assertFalse(other.projections.state[2]['received'])
        finally:
            other.close()

    def test_stale_run_wrong_slot_and_invalid_types(self):
        for bad in [dict(run=2),dict(spot=57),dict(enabled=1),dict(camera=True),dict(run=True)]:
            with self.assertRaises(ValueError):
                self.enable(**bad)
        self.assertFalse(self.mirrors(2))

    def test_lines_and_extra_polygons_remove_and_reapply(self):
        gate=(2,'Front',shape(Gate((160,440),(160,100))),0,0)
        row=(3,'Display',shape(Polygon(((15,40),(140,40),(130,210)))),0,0)
        self.extras(1,[gate,row])
        self.assertEqual([m.name for m in self.mirrors(3)],['Front','Display'])
        self.assertTrue(self.f.booth.has_gate(3))
        self.assertFalse(self.f.spots.load(3)[1])
        self.extras(2,[(2,'Existing',shape(Gate((250,430),(250,110))),0,0)])
        self.assertEqual([m.name for m in self.mirrors(2)],['Display'])
        self.assertEqual([m.name for m in self.mirrors(3)],['Front','Display'])
        self.extras(2,[])
        self.extras(1,[row])
        self.assertFalse(self.f.booth.has_gate(3))
        self.assertEqual([m.name for m in self.mirrors(3)],['Display'])
        self.extras(1,[])
        self.assertFalse(self.mirrors(2))

    def test_unseen_main_blocks_default_rectangle_in_booth(self):
        self.f._update(1,101,(0,0),shape(Zone(805,100,930,440)),[],redrawn=True)
        self.assertFalse(self.mirrors(3))
        self.assertTrue(self.f.projections.state[3]['missing'])
        with self.assertRaises(ValueError):
            self.action('booth-start',source='primary',ids=[1,2,3],runs=[1,2,3],confirmed=True)

    def test_projected_opening_enables_all_views_and_guards_active_setup(self):
        self.extras(1,[(2,'Front',shape(Gate((230,440),(230,110))),0,0)])
        self.action('booth-start',ids=[1,2,3],runs=[1,2,3],source='openings',confirmed=True)
        self.assertEqual(self.f.state(1)['booth']['live'],[1,2,3])
        with self.assertRaises(ValueError):
            self.enable(spot=2,enabled=False)
        self.f._finish(1,'Stopped')
        self.assertTrue(self.f.booth.has_gate(3))
        self.assertEqual(self.f.state(2)['booth']['live'],[2,3])

    def test_size_change_rejects_projection(self):
        self.enable()
        self.a.message(2,'size',(640,480))
        self.assertFalse(self.mirrors(2))
        self.assertTrue(self.f.projections.state[2]['missing'])
        self.assertFalse(self.mirrors(3))
