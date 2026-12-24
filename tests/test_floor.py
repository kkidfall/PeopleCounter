import json
import unittest
from pathlib import Path

from agreement import Agreement
from app import Panel
from benchmark_pairs import setup
from counter import configured_counter
from floor import Floor


class FloorTests(unittest.TestCase):
    def setUp(self):
        self.floors=setup()
        self.a,self.b=self.floors.values()
        self.spec=json.loads(Path('benchmark/agreement-example.json').read_text())['feeds'][0]['floor']
        self.p=Agreement(dict(name='booth',cameras=[1,2],seconds=.5,radius_cm=40),self.floors)
        self.p.begin(1,0)

    def test_reverse_and_margin(self):
        for cal in self.floors.values():
            for x,y in [(0,0),(145,60),(300,150),(350,140)]:
                u,v=cal.project(*cal.reverse(x,y))
                self.assertAlmostEqual(u,x)
                self.assertAlmostEqual(v,y)
            self.assertIsNone(cal.side(*cal.reverse(4,55)))
            self.assertTrue(cal.side(*cal.reverse(20,55)))
            self.assertFalse(cal.side(*cal.reverse(-20,55)))
            self.assertEqual(cal.nearest((140,180)),(140,150))

    def test_calibrated_crossing_and_jitter(self):
        for cal in self.floors.values():
            c=configured_counter(cal.preview,True,True)
            c.floor=cal
            for x in (-50,-20,0,3,-5,5,2,30,50,85,115,145,185,225,260,290,320,340):
                c.update([cal.reverse(x,65)])
            self.assertEqual((c.entered,c.left),(1,1))

    def test_bad_config(self):
        for changes in [dict(image=[[1,1]]*4),dict(cm=[[0,0],[1,1],[5,0],[0,2]]),
                        dict(size=[20,20]),dict(margin_cm=float('nan')),
                        dict(boundary_cm=[[0,0],[1,2],[3,1]])]:
            with self.assertRaises(ValueError):
                Floor(dict(self.spec,**changes))
        with self.assertRaises(ValueError):
            Panel(None,640,480,floor=self.a)
        panel=Panel(None,720,540,floor=self.a)
        panel.edit(ord('p'))
        self.assertIsNone(panel.corners)
        self.assertIs(panel.counter.floor,self.a)

    def add(self,cam,stamp,events):
        floor=self.floors[cam]
        observations=[]
        for d,x,y in events:
            u,v=floor.reverse(x,y)
            observations.append((d,u/720,v/540))
        self.p.add(cam,stamp,observations,stamp)

    def finish(self):
        self.add(1,3,[])
        self.add(2,3,[])
        return self.p.advance(3)

    def test_pair_single_opposite_and_time(self):
        self.add(2,1.2,[(True,24,60),(False,10,50)])
        self.add(1,1,[(True,12,60),(True,12,130)])
        self.add(1,2,[(True,12,60)])
        self.assertEqual(self.p.advance(2),[])
        resolved=self.finish()
        self.assertEqual(len(resolved),4)
        self.assertEqual(self.p.counts['enter']['paired'],1)
        self.assertEqual(self.p.counts['enter']['single'],2)
        self.assertEqual(self.p.counts['leave']['single'],1)
        self.assertEqual(self.p.advance(4),[])

    def test_competition_and_components(self):
        self.add(1,1,[(True,10,30),(True,10,52),(True,10,125)])
        self.add(2,1,[(True,10,39),(True,10,130)])
        self.finish()
        self.assertEqual(self.p.counts['enter'],dict(estimate=3,upper=4,paired=1,single=0,ambiguous=1))

    def test_no_match_on_expiry_or_incomplete_window(self):
        self.add(1,1,[(True,10,35)])
        self.assertEqual(self.p.advance(8),[])
        self.assertEqual(self.p.skipped,1)
        self.assertFalse(self.p.pending)
        self.add(2,9,[(True,10,35)])
        self.p.advance(9,closing=True)
        self.assertEqual(self.p.skipped,2)
        self.assertFalse(self.p.pending)

    def test_invalid_pairs(self):
        for changes in [dict(cameras=[1,1]),dict(cameras=[1,5]),dict(seconds=3),dict(radius_cm=-1)]:
            with self.assertRaises(ValueError):
                Agreement(dict(dict(cameras=[1,2],name='A'),**changes),self.floors)
        with self.assertRaises(ValueError):
            Agreement(dict(cameras=[1,2],name='A'),{1:self.a,2:Floor(dict(self.spec,margin_cm=15))})

    def test_assist_requires_primary_support_and_separation(self):
        self.p=Agreement(dict(name='assist',policy='assist',cameras=[1,2],seconds=.5,
                              radius_cm=25,boundary_match=True),self.floors)
        self.p.begin(1,0)
        self.add(1,1,[(True,10,20)])
        self.add(2,1.1,[(True,9,20),(True,9,24),(True,9,70),(True,9,115),(False,9,50)])
        self.finish()
        self.assertEqual(self.p.counts['enter']['estimate'],3)
        self.assertEqual(self.p.counts['leave']['estimate'],0)
        self.assertEqual(self.p.added,2)
        self.assertEqual(self.p.held,2)

    def test_assist_ignores_unrelated_passage(self):
        self.p=Agreement(dict(name='assist',policy='assist',cameras=[1,2],radius_cm=20),self.floors)
        self.p.begin(1,0)
        self.add(1,1,[(True,10,20)])
        self.add(2,1.1,[(True,290,20),(True,290,95)])
        self.finish()
        self.assertEqual(self.p.counts['enter']['estimate'],1)
        self.assertEqual(self.p.held,2)

    def test_overload_clears_ambiguous_data(self):
        self.add(1,1,[(True,10,20)]*128)
        self.add(2,1.1,[(True,10,20)])
        self.assertFalse(self.p.pending)
        self.assertEqual(self.p.skipped,129)

    def test_calibration_writes_only_to_new_file(self):
        from calibrate import specification, write_config
        from tempfile import TemporaryDirectory
        cfg={'feeds':[dict(name='A',id=1,source=0,zone=[10,20],reset_zone=True)]}
        spec=specification((720,540),self.spec['image'],300,150)
        with TemporaryDirectory(dir='.') as folder:
            path=Path(folder)/'new.json'
            write_config(cfg,1,spec,path)
            with self.assertRaises(FileExistsError):
                write_config(cfg,1,spec,path)
            data=json.loads(path.read_text())['feeds'][0]
            self.assertTrue(data['booth'])
            self.assertNotIn('zone',data)
            self.assertEqual(data['floor'],spec)
            self.assertIn('zone',cfg['feeds'][0])
