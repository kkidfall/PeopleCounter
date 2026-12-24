import json
import unittest
from unittest.mock import Mock

from app import Panel
from counter import Gate,configured_counter
from dashboard import booth_profiles
from fleet import Fleet
from monitor import validate_command
from reports import report


class Openings(unittest.TestCase):
    def test_side_direction_jitter_and_exit(self):
        gate=Gate.opening([(350,200),(150,200),(200,340)])
        self.assertTrue(gate.side(220,260))
        self.assertFalse(gate.side(220,160))
        for tracker in ('classic','steady','bytetrack','hybrid','ocsort'):
            c=configured_counter(gate,True,True)
            for y in [156,160,170,184,197,201,205,203,195,220,228,235,226,206,196,178,167]:
                c.update_boxes([(205,y-95,235,y)],(),tracker)
            self.assertEqual((c.entered,c.left),(1,1),tracker)

    def test_around_end_is_not_a_crossing(self):
        g=Gate.opening([(120,200),(300,200),(250,250)])
        for tracker in ('classic','steady','hybrid'):
            c=configured_counter(g,True,True)
            for x,y in [(260,170),(275,170),(290,170),(305,180),(315,195),(315,210),
                        (305,225),(290,230),(275,230),(260,230)]:
                c.update_boxes([(x-20,y-100,x+20,y)],(),tracker)
            self.assertEqual((c.entered,c.left),(0,0),tracker)
        for points in [[],[(1,1),(2,1),(1,45)],[(0,0),(100,0),(40,3)]]:
            with self.assertRaises(ValueError):
                Gate.opening(points)

    def test_opening_edit_preview_persistence_and_report(self):
        p=Panel(Mock(EVENT_LBUTTONDOWN=1,EVENT_LBUTTONUP=4),960,540)
        p.command(validate_command(dict(action='opening',name='Side')))
        self.assertEqual(p.drawing,'Opening · Side')
        for x,y in [(.2,.5),(.6,.5),(.4,.7),(.3,.3)]:
            p.command(('mouse',(x,y,x,y)))
        self.assertEqual(len(p.corners),3)
        p.command(('save',None))
        gate=p.spots.items[2][1].zone
        self.assertTrue(gate.side(300,400))
        p.draw(Mock(),[],'test')
        p.cv.arrowedLine.assert_called_once()
        f=Fleet(':memory:',booth_profiles(),True)
        self.addCleanup(f.close)
        p.spots.add('Unrelated polygon',[(40,42),(240,50),(240,140)])
        p.spots.items[3][1].entered=999
        for i in (1,2):
            p.spots.items[2][1].entered=i
            f.spots.record(i,i,p.spots.snapshot())
            f.spots.record(i,i,p.spots.snapshot())
        self.assertEqual(f.state(1)['openings'],dict(entered=3,departed=0,lines=2,running=0))
        self.assertEqual(Panel(Mock(),960,540,spots=f.spots.load(1)).spots.items[2][1].zone,gate)
        data=report(f,True,dict(format='json',period=1440,location=0))
        rows=json.loads(data['content'])['rows']
        self.assertEqual(sum(r['in'] for r in rows if r['type']=='opening'),3)
        f.spots.record(2,2,(4,[]))
        self.assertEqual(f.state(1)['openings']['entered'],3)
        self.assertEqual(f.state(1)['openings']['lines'],1)
