"""Synthetic observations only. A box's bottom is just below the measured foot."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from app import Panel
from counter import Polygon, configured_counter
from fleet import Fleet
from passage import confirmations
from steady import obscured

AREA = Polygon(((100, 180), (280, 180), (280, 320), (100, 320)))


def person(x, y=245, height=120, width=44):
    bottom = y + round(.025*height)
    return (x-width//2, bottom-height, x+width//2, bottom)


class SteadyTests(unittest.TestCase):
    def setUp(self):
        self.c = configured_counter(AREA, True, True)

    def step(self, *boxes):
        return self.c.update_boxes(boxes, (), 'steady', self.c.booth_inset('steady'))

    def walk(self, xs):
        for x in xs:
            self.step(person(x))

    def totals(self):
        return self.c.entered, self.c.left

    def test_stopping_at_boundary_then_turning_away(self):
        self.walk([68, 75, 82, 90, 97] + [98, 102, 99, 103]*12)
        self.walk([106, 108, 105, 97, 93, 88, 81, 75])
        self.assertEqual(self.totals(), (0, 0))

    def test_stop_turn_exit_reenter_and_duplicate_box(self):
        self.walk(range(65, 146, 5))
        original = self.c.visible[0]
        for i in range(60):
            self.step(person(145, 245 + i % 3, width=36 + i % 10))
        self.step(person(148, 235), person(145))
        self.step(person(143))
        self.assertIs(self.c.visible[0], original)
        self.walk(range(140, 40, -5))
        self.assertEqual(self.totals(), (1, 1))
        self.walk(range(45, 150, 5))
        self.assertEqual(self.totals(), (2, 1))

    def test_stopped_and_temporarily_lost(self):
        self.walk([55, 65, 75, 85, 95])
        track = self.c.visible[0]
        for _ in range(9):
            self.step()
            self.assertFalse(self.c.events)
        self.walk([95, 94, 92, 89, 86])
        self.assertIs(self.c.visible[0], track)
        self.assertEqual(self.totals(), (0, 0))
        self.walk(range(88, 150, 4))
        self.assertEqual(self.totals(), (1, 0))

    def test_furniture_hides_legs_then_reappearance(self):
        self.walk([150]*10)
        first = self.c.visible[0]
        # The upper body stays in place. Truncation moves the apparent
        # foot outside for long enough to fool a simple debounce.
        for _ in range(10):
            self.step((128,128,172,175))
            self.assertTrue(self.c.visible[0].hidden)
            self.assertFalse(self.c.events)
        self.walk([150]*10)
        self.assertIs(self.c.visible[0], first)
        self.assertEqual(self.totals(), (0, 0))
        self.walk(range(150, 35, -5))
        self.assertEqual(self.totals(), (0, 1))

    def test_cross_in_gap_requires_fresh_evidence_and_expires(self):
        for frames, expected in ((5, 1), (13, 0)):
            self.setUp()
            self.walk([80]*6+[86, 92])
            for _ in range(frames):
                self.step()
            self.walk([109, 112])
            self.assertEqual(self.totals(), (0, 0))
            self.walk([115]*10)
            self.assertEqual(self.totals(), (expected, 0))

    def test_occluded_and_missing_share_a_budget(self):
        self.walk([95]*5)
        for _ in range(8):
            self.step((73,128,117,180))
            self.step()
        self.walk([111]*12)
        self.assertEqual(self.totals(), (0, 0))

    def test_foreground_overlap_cannot_establish_a_false_baseline(self):
        small = person(110, 220, height=80)
        foreground = person(118, 295, height=165, width=80)
        self.assertTrue(obscured(small, (110,220), [small, foreground]))
        for _ in range(12):
            self.step(small, foreground)
        self.assertIsNone(self.c.visible[0].inside)
        # By the time the person becomes visible, the feet are outside.
        for x in range(94, 45, -3):
            self.step(person(x, 220, height=80))
        self.assertEqual(self.totals(), (0, 0))

    def test_three_parallel_walkers_and_reordered_boxes(self):
        for i in range(75):
            boxes = [person(54+i*4, y, height=95) for y in (193, 245, 300)]
            self.step(*(boxes if i%2 else boxes[::-1]))
        self.assertEqual(self.totals(), (3, 3))

    def test_calibrated_margin_and_secondary_support(self):
        floor = SimpleNamespace(side=Mock(return_value=None), project=lambda x,y:(x,y))
        self.c.floor = floor
        self.assertEqual(self.c.booth_inset('steady'), .05)
        self.walk(range(65, 150, 4))
        self.assertTrue(floor.side.called)
        self.assertIsNone(self.c.visible[0].inside)
        self.step((124, 128, 168, 170))
        self.assertTrue(self.c.visible[0].hidden)
        self.assertEqual(confirmations(self.c, 1.0), [])

    def test_opt_in_feed_and_panel_use_same_footpoint(self):
        config = {'feeds': [dict(id=1, name='Booth', source=0, tracker='steady',
                                 booth=True, crowd=True, overlap=True)]}
        fleet = Fleet(':memory:', config)
        self.addCleanup(fleet.close)
        self.assertEqual(fleet.feeds[1]['tracker'], 'steady')
        # No worker or source is started. Mock only the drawing layer.
        cv = Mock()
        panel = Panel(cv, 400, 350, AREA, True, True, 'steady')
        panel.draw(Mock(), [person(150)], 'local test')
        self.assertEqual(panel.counter.visible[0].y, 245)
        self.assertEqual(panel.counter.booth_inset('classic'), .05)
