import json
import unittest
from types import SimpleNamespace

from app import Panel, HEADER
from counter import Polygon, Counter, encode_zone, decode_zone


class Shapes(unittest.TestCase):
    def setUp(self):
        self.zone = Polygon(((50,50),(250,50),(250,120),(140,120),(140,240),(50,240)))

    def test_concavity_and_edges(self):
        for z in (self.zone, Polygon(self.zone.vertices[::-1])):
            self.assertFalse(z.side(170,160))
            self.assertTrue(z.side(90,150))
            for p in [(140,120),(146,155),(136,124),(50,200),(245,100)]:
                self.assertIsNone(z.side(*p))
        self.assertEqual(self.zone,decode_zone(json.loads(json.dumps(encode_zone(self.zone,300,300))),300,300))

    def test_invalid(self):
        for pts in [((0,0),(10,10)), ((0,0),(120,110),(0,90),(90,0)),
                    ((0,0),(100,0),(0,0)), ((10,10),(12,11),(12,16))]:
            with self.assertRaises(ValueError):
                Polygon(pts)

    def test_jitter_then_crossing(self):
        c=Counter(self.zone)
        for x in (170,160,144,135,142,134,140,117,110,134,144,152,164):
            c.update([(x,165)])
        self.assertEqual((c.entered,c.left),(1,1))

    def test_edit(self):
        panel=Panel(SimpleNamespace(EVENT_LBUTTONDOWN=1),300,300)
        panel.edit(112)
        for x,y in self.zone.vertices:
            panel.mouse(1,x,y+HEADER,0,None)
        panel.edit(13)
        self.assertEqual(panel.counter.zone,self.zone)
        panel.edit(112)
        panel.edit(13)
        self.assertEqual(panel.counter.zone,self.zone)
