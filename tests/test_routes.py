import unittest
from association import Associations, Route


class Routes(unittest.TestCase):
    def run_case(self,events,route=None):
        a=Associations([route or Route(1,2,1,4)])
        for feed,t,x in events:
            a.add(feed,t,[(feed==2,x,.5)],t)
        a.advance(20)
        self.assertEqual(a.events,[])
        return a.stats[0]

    def test_nonoverlap(self):
        a=Associations([Route(1,2,1,4)])
        a.add(1,0,[(False,.1,.4)],0)
        a.add(2,2,[(True,.9,.4)],2)
        a.advance(4)
        self.assertEqual(a.stats[0]['possible'],0)
        a.advance(9)
        self.assertEqual(a.stats[0]['possible'],1)
        a.advance(20)
        self.assertEqual(a.stats[0]['possible'],1)

    def test_overlap_geometry(self):
        r=Route(1,2,0,1,affine=(-1,0,1,0,1,0),radius=.06)
        events=[(1,0,.2),(1,0,.7),(2,.2,.8),(2,.3,.3)]
        self.assertEqual(self.run_case(events,r)['possible'],2)
        self.assertEqual(self.run_case([(1,0,.2),(2,.2,.4)],r)['unmatched'],1)

    def test_many_to_one(self):
        s=self.run_case([(1,0,.4),(1,.5,.6),(2,2,.5)])
        self.assertEqual((s['ambiguous'],s['possible']),(1,0))

    def test_one_to_many(self):
        s=self.run_case([(1,0,.4),(2,2,.5),(2,3,.5)])
        self.assertEqual((s['ambiguous'],s['possible']),(2,0))

    def test_crowd(self):
        s=self.run_case([(1,0,.5)]*12+[(2,2,.4)]*10)
        self.assertEqual((s['ambiguous'],s['possible']),(10,0))

    def test_missing_and_outside_window(self):
        self.assertEqual(self.run_case([(2,1,.3)])['unmatched'],1)
        self.assertEqual(self.run_case([(1,0,.2),(2,6,.3)])['unmatched'],1)
        self.assertEqual(self.run_case([(1,0,.2)])['possible'],0)

    def test_competing_routes_and_late_packet(self):
        a=Associations([Route(1,2,0,2),Route(3,2,0,2)])
        for feed in [1,3,2]:
            a.add(feed,1,[(feed==2,.5,.5)],1)
        a.advance(6)
        self.assertEqual([r['ambiguous'] for r in a.stats],[1,1])
        a.add(1,0,[(False,0,0)],12)
        self.assertEqual(a.dropped,1)
        self.assertFalse(a.events)
