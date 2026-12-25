"""Feet that jitter on the perimeter must not count as visits."""
import random
import unittest

from counter import Polygon
from visits import Visits

AREA=Polygon(((200,200),(800,200),(800,600),(200,600)),8)


def tracker(cameras=2,**options):
    return Visits([1000,800],AREA,[],visible=lambda i,p:True,**options)


def play(t,paths,rate=10):
    """One list of floor points per camera. None is a missed detection."""
    events=[]
    for n,points in enumerate(zip(*paths)):
        t.update(1+n/rate,{i:[(p,False)] if p else [] for i,p in enumerate(points,1)})
        events.extend(direction for _,direction in t.crossings)
    return events


def standing(seed,depth,jitter,cameras=2,seconds=60):
    r=random.Random(seed)
    return [[(500+r.gauss(0,jitter),200+depth+r.gauss(0,jitter)) for _ in range(seconds*10)]
            for _ in range(cameras)]


def walk(ys,x=500,shift=6):
    return [[(x+shift*i,y) for y in ys] for i in range(2)]


class Lingering(unittest.TestCase):
    def test_depth_is_signed_distance_to_the_nearest_edge(self):
        self.assertEqual(AREA.depth(500,230),30)
        self.assertEqual(AREA.depth(500,170),-30)
        self.assertEqual(AREA.depth(215,400),15)
        self.assertAlmostEqual(AREA.depth(170,160),-50)
        for p in ((500,230),(500,170),(500,205),(170,160),(790,590)):
            side=AREA.side(*p)
            self.assertEqual(side,None if abs(AREA.depth(*p))<=AREA.margin else AREA.depth(*p)>0)

    def test_someone_standing_on_the_line_is_not_counted(self):
        before=after=0
        for seed in range(6):
            paths=standing(seed,0,8)
            before+=len(play(tracker(linger=False),paths))
            after+=len(play(tracker(),paths))
        # Six simulated minutes with 8 cm of foot jitter in two views.
        self.assertGreater(before,20)
        self.assertEqual(after,0)

    def test_someone_standing_just_inside_or_outside_stays_put(self):
        for depth in (-15,15):
            self.assertFalse(play(tracker(),standing(3,depth,8)))

    def test_a_walk_in_and_out_still_counts_once_each(self):
        ys=[100+12*n for n in range(26)]+[400]*15+[400-12*n for n in range(26)]
        for options in ({},{'linger':False}):
            self.assertEqual(play(tracker(**options),walk(ys)),[True,False])

    def test_a_short_step_inside_still_counts(self):
        ys=[120+12*n for n in range(9)]+[225]*12+[216-12*n for n in range(9)]
        self.assertEqual(play(tracker(),walk(ys)),[True,False])

    def test_a_fast_walker_is_not_delayed(self):
        ys=[80+25*n for n in range(14)]
        stamps=[]
        for options in ({},{'linger':False}):
            t=tracker(**options)
            for n,points in enumerate(zip(*walk(ys))):
                t.update(1+n/10,{i:[(p,False)] for i,p in enumerate(points,1)})
                stamps.extend(stamp for stamp,_ in t.crossings)
        self.assertEqual(len(stamps),2)
        self.assertEqual(stamps[0],stamps[1])

    def test_arriving_and_stopping_on_the_line_counts_at_most_one_visit(self):
        r=random.Random(11)
        approach=[100+12*n for n in range(9)]
        ys=approach+[200]*300+approach[::-1]
        paths=[[(500+r.gauss(0,6),y+r.gauss(0,6)) for y in ys] for _ in range(2)]
        events=play(tracker(),paths)
        self.assertLessEqual(len(events),2)
        self.assertLessEqual(events.count(True),1)

    def test_earlier_trackers_are_unchanged_for_comparisons(self):
        self.assertTrue(tracker().linger)
        for options in ({'spatial':False},{'timed':False},{'crowd':False},{'guard':False},{'refine':False}):
            self.assertFalse(tracker(**options).linger)
        paths=standing(0,0,8)
        self.assertEqual(play(tracker(spatial=False,linger=True),paths),play(tracker(spatial=False),paths))


if __name__=='__main__':
    unittest.main()
