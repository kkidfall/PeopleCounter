import itertools
import unittest
from unittest.mock import Mock

from counter import Counter,Zone
from detector import boxes,tracking_boxes
from tracking import assignment,iou,MODES,Motion


def box(x,y=150):
    return (x-20,y-80,x+20,y)


class TrackingTests(unittest.TestCase):
    def test_global_assignment_and_missing_matches(self):
        for scores in ([],[[]],[[0,0],[0,0]],[[.8,.7],[.7,0]],[[.4],[.6],[.9]],[[1,1,0],[1,0,1]]):
            pairs=assignment(scores)
            self.assertEqual(len({i for i,j in pairs}),len(pairs))
            self.assertEqual(len({j for i,j in pairs}),len(pairs))
            self.assertTrue(all(scores[i][j]>0 for i,j in pairs))
            n=len(scores)
            m=len(scores[0]) if scores else 0
            best=max(sum(scores[i][j] for i,j in enumerate(p) if j<m)
                     for p in itertools.permutations(range(m+n),n))
            self.assertAlmostEqual(sum(scores[i][j] for i,j in pairs),best)

    def test_thresholds_and_region(self):
        rows=[(0,1,score,.1,.2,.6,.8) for score in [.149,.15,.54,.55,.9]]
        self.assertEqual(len(list(boxes(rows,100,100))),2)
        self.assertEqual(len(list(boxes(rows,100,100,.15,.55))),2)
        detect=Mock()
        detect.bands.return_value=([(1,2,7,8)],[(3,4,8,9)])
        from unittest.mock import MagicMock
        frame=MagicMock(shape=(80,100,3))
        self.assertEqual(tracking_boxes(detect,frame,(10,20,40,50)), ([(11,22,17,28)],[(13,24,18,29)]))
        detect.bands.assert_called_once()

    def counter(self):
        return Counter(Zone(100,50,250,300,4),max_missed=12)

    def test_weak_never_seeds_or_counts(self):
        for mode in MODES:
            c=self.counter()
            for x in range(50,180,5):
                c.update_boxes([], [box(x)],mode)
            self.assertFalse(c.tracks)
            for x in (65,72,79,86):
                c.update_boxes([box(x)],[],mode)
            t=c.visible[0]
            for x in range(93,126,7):
                c.update_boxes([], [box(x)],mode)
            self.assertEqual(c.entered,0)
            if mode in ('bytetrack','hybrid'):
                self.assertEqual(t.weak,5)
            for x in (128,135):
                c.update_boxes([box(x)],[],mode)
            self.assertEqual(c.entered,1)
            self.assertIs(t,c.visible[0])

    def test_expire_even_with_low_scores(self):
        for mode in ('bytetrack','hybrid'):
            c=self.counter()
            for _ in range(3):
                c.update_boxes([box(70)],[],mode)
            for _ in range(13):
                c.update_boxes([], [box(70)],mode)
            self.assertEqual(c.tracks,[])

    def test_two_opposing_and_third_traveller(self):
        for mode in MODES:
            c=self.counter()
            for i in range(51):
                row=[box(50+5*i,90),box(300-5*i,170),box(50+5*i,250)]
                if i%2:
                    row.reverse()
                c.update_boxes(row,[],mode)
            self.assertEqual((c.entered,c.left),(3,3),mode)

    def test_oc_recovery_uses_last_observed_box(self):
        c=self.counter()
        for x in (40,55,70,85):
            c.update_boxes([box(x)],[],'ocsort')
        t=c.visible[0]
        for _ in range(6):
            c.update_boxes([],[],'ocsort')
        c.update_boxes([box(88)],[],'ocsort')
        self.assertIs(c.visible[0],t)
        self.assertEqual(c.entered,0)
        self.assertLess(abs(t.motion.velocity[0]),5)

    def test_filter_and_overlap(self):
        k=Motion(box(10))
        k.update(box(10),box(30),4,True)
        self.assertGreater(iou(k.box(1),box(35)),.8)
        self.assertEqual(iou(box(0),box(80)),0)
