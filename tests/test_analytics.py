import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch

from app import HEADER, Panel
from benchmark_videos import match
from counter import Counter, Gate, Polygon, decode_zone, encode_zone
from fleet import Fleet
from trends import series


class Analytics(unittest.TestCase):
    def test_subsecond_polls_use_identical_bucket_edges(self):
        f=Fleet(':memory:')
        self.addCleanup(f.close)
        now=datetime(2026,12,22,14,51,20).timestamp()
        for period in (15,60):
            start=series(f.db,1,period,True,now)
            for fraction in (.0000008,.3333332,.4999997):
                self.assertEqual(series(f.db,1,period,True,now+fraction),start)

    def test_one_to_one(self):
        self.assertEqual(match([504,509],[91,513,516,677]),((0,1),(1,2)))
        self.assertEqual(match([284,294],[299]),((1,0),))
        self.assertEqual(match([1],[22]),())

    def test_directed_gate(self):
        z=Gate((280,110),(100,110))
        self.assertTrue(z.side(175,75))
        self.assertFalse(z.side(175,130))
        self.assertIsNone(z.side(60,140))
        self.assertIsNone(z.side(150,114))
        self.assertEqual(z,decode_zone(encode_zone(z,400,300),400,300))

    def test_booth_sides_and_passer(self):
        c=Counter(Polygon(((100,80),(210,80),(240,220),(70,220))))
        for p in [(50,150),(65,150),(120,150),(140,130),(150,90),(150,65),(150,50)]:
            c.update([p])
        self.assertEqual((c.entered,c.left),(1,1))
        for x in range(150,310,10):
            c.update([(x,50)])
        self.assertEqual((c.entered,c.left),(1,1))

    def test_select_track_and_clear(self):
        p=Panel(SimpleNamespace(EVENT_LBUTTONDOWN=1,EVENT_LBUTTONUP=4),400,300)
        p.counter.update([(100,140),(205,140)])
        p.targets=list(zip([(80,60,120,140),(175,60,235,140)],p.counter.visible))
        for action in [1,4]:
            p.mouse(action,100,HEADER+90,0,None)
        p.counter.update([(200,140),(105,140)])
        self.assertIs(p.selected,p.counter.visible[1])
        p.targets.append(((80,60,120,140),p.counter.visible[0]))
        p.select(100,90)
        self.assertIsNone(p.selected)
        p.select(210,100)
        p.edit(ord('c'))
        self.assertIsNone(p.selected)

    def test_graph_buckets(self):
        f=Fleet(':memory:')
        self.addCleanup(f.close)
        now=datetime(2026,4,13,12,5).timestamp()
        f.db.executemany('INSERT INTO increments VALUES(?,?,?,?)',[
            (1,now,2,1),(1,now-900,4,6),(1,now-86400,7,3),(2,now,100,100)])
        self.assertEqual(series(f.db,1,15,True,now)[-2][1:],[4,6])
        self.assertEqual(series(f.db,1,60,True,now)[-1][1:],[2,1])
        self.assertEqual(series(f.db,1,1440,True,now)[-1][1:],[6,7])
        self.assertEqual(series(f.db,1,1440,True,now)[-2][1:],[7,3])
        self.assertEqual(series(f.db,1,60,True,now,1)[-1][1:],[7,3])
        with self.assertRaises(ValueError):
            series(f.db,1,0,True,now)

    def test_increment_dedup(self):
        f=Fleet(':memory:',clock=lambda:100)
        self.addCleanup(f.close)
        f.start(1)
        with patch('fleet.time.time',return_value=1800):
            for t,totals in [(101,(1,1)),(101,(1,1)),(102,(3,1))]:
                f._update(1,t,totals,None,[])
        self.assertEqual(series(f.db,1,15,True,1801)[-1][1:],[3,1])
