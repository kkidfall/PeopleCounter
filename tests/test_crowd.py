import unittest

from app import Panel
from benchmark_crowds import grouped
from counter import configured_counter, Polygon, Zone
from fleet import Fleet


class Crowds(unittest.TestCase):
    zone=Polygon(((100,60),(200,60),(200,200),(100,200)))

    def pair(self,crowd,gap):
        c=configured_counter(self.zone,True,crowd)
        for step in range(42):
            x=70+4*step
            points=[(x,110)]
            if not 5<=step<5+gap:
                points.append((x,135))
            c.update(points[::-1] if step%2 else points)
        return c.entered,c.left

    def test_group_occlusion_and_expiration(self):
        self.assertEqual(self.pair(False,12),(1,2))
        self.assertEqual(self.pair(True,12),(2,2))
        self.assertEqual(self.pair(True,13),(1,2))
        self.assertEqual(self.pair(True,0),(2,2))

    def test_no_inferred_exit_or_duplicate_in_merged_box(self):
        c=configured_counter(self.zone,True,True)
        for x in (74,80,90,98,102,97,101,115,121):
            c.update([(x,120)])
        for _ in range(20):
            c.update([])
        self.assertEqual((c.entered,c.left,len(c.tracks)),(1,0,0))

    def test_polygon_only(self):
        self.assertEqual(Panel(None,400,300,self.zone,True,True).counter.max_missed,12)
        self.assertEqual(Panel(None,400,300,self.zone,True).counter.max_missed,8)
        self.assertEqual(configured_counter(Zone(10,10,200,200),True,True).max_missed,4)
        for cfg in [dict(crowd=True),dict(crowd='false',booth=True)]:
            with self.assertRaises(ValueError):
                Fleet(':memory:',{'feeds':[dict(id=1,name='A',source=0,**cfg)]})

    def test_group_definition(self):
        self.assertEqual([grouped([0,20,41],i) for i in range(3)],[True,True,False])
        self.assertTrue(grouped([10,10],0))
