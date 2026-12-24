"""No video or network. Exercise real alignment controllers, storage and panel commands."""
from collections import deque
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from app import Panel
from dashboard import booth_profiles
from fleet import Fleet
from floor import transform
from auto_align import UNIT
from walk_align import Motion,Walk,five_points


SIZE=(960,540)
A=[(120,100),(610,130),(660,400),(85,450)]
B=[(800,455),(170,390),(300,95),(750,180)]
C=[(530,80),(915,95),(900,430),(405,385)]


def marks(quad):
    return [*quad,tuple(map(round,transform(UNIT,quad)(.45,.55)))]


def config():
    cfg=booth_profiles()
    cfg['feeds'].append(dict(cfg['feeds'][0],id=3,source=2,name='Third angle'))
    return cfg


def path(n):
    angle=math.tau*n/48
    return .5+.43*math.cos(angle),.5+.39*math.sin(angle)


class WalkChecks(TestCase):
    def test_loop_and_missing_observations(self):
        walk=Walk(0)
        for n in range(48):
            for i,quad in enumerate((A,B)):
                point=transform(UNIT,quad)(*path(n))
                walk.add(i,.15*n+.025*i,None if i and n%7==0 else point)
        quads,fit=walk.solve([SIZE,SIZE])
        self.assertGreaterEqual(fit['matches'],20)
        self.assertLess(fit['error'],.1)
        source=transform(UNIT,A)(.46,.58)
        uv=transform(quads[0],UNIT)(*source)
        self.assertLess(math.dist(transform(UNIT,quads[1])(*uv),transform(UNIT,B)(.46,.58)),2)

    def test_bad_timing_and_no_reuse(self):
        walk=Walk(0)
        walk.add(0,0,(30,30))
        walk.add(0,.1,(90,90))
        walk.add(1,.05,(120,100))
        walk.add(0,1,(130,130))
        walk.add(1,1.4,(180,180))
        walk.add(0,31,(150,150))
        walk.add(1,31,(190,190))
        self.assertEqual(len(walk.matches()),1)
        with self.assertRaises(ValueError):walk.solve([SIZE,SIZE])

    def test_straight_line_or_different_paths(self):
        for straight in (True,False):
            walk=Walk(0)
            for n in range(48):
                for i,quad in enumerate((A,B)):
                    point=(70+n*11,250+i*20) if straight else transform(UNIT,quad)(*path(n*(1+i)))
                    walk.add(i,.15*n,point)
            with self.assertRaises(ValueError):walk.solve([SIZE,SIZE])

    def test_only_a_single_distinct_mover(self):
        for dx,expected in [(0,None),(40,(180,290))]:
            m=Motion()
            m.observe(0,[(100,100,180,300)],SIZE)
            self.assertEqual(m.observe(.35,[(100+dx,100,180+dx,300)],SIZE),expected)
        m=Motion()
        m.observe(0,[(100,100,180,300),(530,100,610,300)],SIZE)
        self.assertIsNone(m.observe(.4,[(140,100,220,300),(570,100,650,300)],SIZE))
        self.assertIsNone(m.observe(.9,[(150,100,230,539)],SIZE))

    def test_independent_fifth_point(self):
        a,b=[dict(marks=marks(q),size=SIZE) for q in (A,B)]
        self.assertLess(five_points([a,b])['error'],2)
        b['marks'][4]=(339,222)
        with self.assertRaisesRegex(ValueError,'off by'):five_points([a,b])
        b['marks'][4]=(12,40)
        with self.assertRaisesRegex(ValueError,'inside'):five_points([a,b])


class PairChecks(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.db=Path(tmp.name)/'pairs.sqlite3'
        f=self.f=Fleet(self.db,config(),True,clock=lambda:100)
        self.addCleanup(f.close)
        self.a=f.alignment
        self.panels={}
        f.display=Mock()
        for i in (1,2,3):
            self.panels[i]=Panel(Mock(EVENT_LBUTTONDOWN=1,EVENT_LBUTTONUP=4),*SIZE)
            f.db.execute('INSERT INTO runs(id,location,started) VALUES(?,?,100)',(i,i))
            f.running[i]=dict(id=i,dims=SIZE,drawing=None,commands=deque(),stop=None,last=100,process=None)

    def act(self,action,**kw):
        self.a.apply(dict(action=action,revision=self.a.revision,**kw))
        for i,job in self.f.running.items():
            while job['commands']:
                self.panels[i].command(job['commands'].popleft())

    def mark(self,i,quad):
        panel=self.panels[i]
        for x,y in marks(quad):
            panel.command(('mouse',[x/959,y/539]*2))
        self.assertEqual(panel.marks,marks(quad))
        self.a.message(i,'marks',self.a.revision,panel.marks.copy())

    def link(self,ids,views):
        self.act('begin',ids=ids,runs=ids,method='points')
        for i,q in zip(ids,views):
            self.mark(i,q)
        self.assertTrue(self.a.state()['draft']['fit'])
        self.act('apply',confirmed=True)

    def test_three_pairs_independent_worker_state_and_unlink(self):
        self.link([1,2],[A,B])
        first=self.a.generation
        p=self.panels[2]
        original=p.shared[0][1]
        self.assertEqual(len(self.a.layout['views'][0]['marks']),4)
        self.act('choose',key=0)
        self.assertTrue(self.a.locked(2))
        self.link([2,3],[C,A])
        second=self.a.generation
        self.link([1,3],[C,B])
        self.assertEqual(len(self.a.pairs),3)
        self.assertEqual(len(self.f.state(2)['agreement']),2)
        self.assertIs(p.shared[0][1],original)
        self.assertEqual(set(p.projections),{first,second})
        self.assertEqual(len({item[0] for item in p.shared}),2)
        self.assertTrue(all(len(p.projections)==2 for p in self.panels.values()))
        with self.assertRaises(ValueError):self.act('begin',ids=[3,2],method='walk')
        self.a.message(3,'projected',first,100,[([(True,.2,.3)],[])])
        self.assertFalse(self.a.pairs[0].pending)
        self.a.message(2,'projected',first,100,[([(True,.2,.3)],[])])
        self.assertTrue(self.a.pairs[0].pending)
        self.assertFalse(self.a.pairs[1].pending)
        key=self.a.selected
        self.act('unlink')
        self.assertNotIn(key,self.a.links)
        self.assertEqual(set(p.projections),{first,second})
        self.assertIs(p.shared[0][1],original)
        self.f._finish(1,'Finished')
        self.assertFalse(self.a.locked(1))
        self.assertTrue(self.a.locked(2))
        self.assertTrue(self.a.locked(3))
        self.assertEqual(self.a.links[2].generation,second)

    def test_restart_and_unique_areas(self):
        self.link([1,2],[A,B])
        self.link([2,3],[A,C])
        keys=[p.area_id for p in self.a.pairs]
        self.assertEqual(len(set(keys)),2)
        self.act('choose',key=1)
        self.act('add',name='Table',vertices=[[32,25],[90,30],[98,100],[32,110]])
        self.assertEqual(len(self.a.pairs),3)
        self.assertEqual(len(self.panels[2].shared),3)
        other=Fleet(self.db,config(),True)
        try:
            self.assertEqual([l.layout['ids'] for l in other.alignment.links.values()],[[1,2],[2,3]])
            self.assertEqual([p.area_id for p in other.alignment.pairs if p.name=='Shared overlap'],keys)
        finally:other.close()

    def test_invalid_fifth_point_blocks_save_and_undo(self):
        self.act('begin',ids=[1,3],method='points')
        self.mark(1,A)
        self.mark(3,C)
        bad=marks(C)
        bad[-1]=(16,50)
        self.a.message(3,'marks',self.a.revision,bad)
        self.assertIn('inside',self.a.state()['draft']['issue'])
        with self.assertRaises(ValueError):self.act('apply',confirmed=True)
        self.act('undo',camera=3)
        self.assertEqual(len(self.panels[3].marks),4)
        self.act('cancel')
        self.assertFalse(self.a.links)

    def test_walk_review_and_cancel_discard_evidence(self):
        self.act('begin',ids=[2,3],method='walk')
        for n in range(48):
            for i,quad in zip([2,3],[A,B]):
                self.a.message(i,'step',self.a.revision,(100+n*.15,transform(UNIT,quad)(*path(n))))
        self.act('finish-walk')
        self.assertIsNone(self.a.walk)
        self.assertIsNone(self.panels[3].motion)
        self.assertTrue(self.a.fit)
        self.assertIsNone(self.a.layout)
        with self.assertRaises(ValueError):self.act('apply')
        self.act('apply',confirmed=True)
        data=self.f.db.execute('SELECT layout FROM alignment').fetchone()[0]
        self.assertEqual(set(json.loads(data)),{'views','areas','ids','width','depth','relative'})
        self.act('begin',ids=[1,3],method='walk')
        self.act('cancel')
        self.assertIsNone(self.a.walk)
        self.assertIsNone(self.panels[1].motion)
        self.assertTrue(self.panels[3].shared)
