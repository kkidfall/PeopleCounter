import unittest
from types import SimpleNamespace

from app import Panel, HEADER, demo_boxes
from counter import Counter, Zone
from detector import boxes


class Counts(unittest.TestCase):
    def setUp(self):
        self.c = Counter(Zone(100, 100, 300, 300))

    def walk(self, *xs):
        for x in xs:
            self.c.update([(x, 200)])

    def check(self, entered, left):
        self.assertEqual((self.c.entered, self.c.left), (entered, left))

    def test_round_trip_and_reentry(self):
        self.walk(60, 80, 100, 120, 140, 125, 88, 80, 111, 130)
        self.check(2, 1)

    def test_initial_inside_and_disappearance(self):
        self.walk(160, 165, 170)
        for _ in range(5):
            self.c.update([])
        self.walk(90, 88)
        self.check(0, 0)

    def test_jitter_and_single_false_detection(self):
        self.walk(80, 80, 94, 104, 99, 106, 120, 100, 115, 90, 80)
        self.check(0, 0)

    def test_short_gap(self):
        self.walk(80, 85)
        self.c.update([])
        self.walk(115, 120)
        self.check(1, 0)

    def test_opposite_directions_and_reordered_detections(self):
        for i in range(6):
            pair = [(60+15*i, 135), (215, 265+15*i)]
            self.c.update(pair if i%2 else pair[::-1])
        self.check(1, 1)

    def test_distant_new_person(self):
        self.walk(50, 60, 240, 240)
        self.check(0, 0)

    def test_no_baseline(self):
        self.walk(90, 115, 120)
        self.check(0, 0)

    def test_clip_and_filter(self):
        rows = [(0, 1, .8, -.1, .2, .5, 1.1), (0, 1, .1, 0, 0, 1, 1),
                (0, 2, .9, 0, 0, 1, 1), (-1, 1, .9, 0, 0, 1, 1)]
        self.assertEqual(list(boxes(rows, 100, 80)), [(0, 16, 50, 79)])

    def test_drag_reverse_and_reject_tiny_area(self):
        p = Panel(SimpleNamespace(EVENT_LBUTTONDOWN=1, EVENT_LBUTTONUP=4), 960, 540)
        p.counter.entered = 4
        p.mouse(1, 50, HEADER+50, 0, None)
        p.mouse(4, 55, HEADER+55, 0, None)
        self.assertEqual(p.counter.entered, 4)
        p.mouse(1, 300, HEADER+300, 0, None)
        p.mouse(4, 100, HEADER+100, 0, None)
        self.assertEqual(p.counter.zone, self.c.zone)
        self.assertEqual(p.counter.entered, 0)

    def test_demo_cycle(self):
        self.c = Panel(None, 960, 540).counter
        for i in range(361):
            self.c.update([((l+r)//2, b) for l, t, r, b in demo_boxes(i/30)])
        self.check(4, 4)


if __name__ == '__main__':
    unittest.main()
