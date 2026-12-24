import tempfile
from pathlib import Path
import unittest
from fleet import Fleet


class Management(unittest.TestCase):
    def setUp(self):
        self.now=100
        self.f=Fleet(':memory:',clock=lambda:self.now)
        self.addCleanup(self.f.close)

    def test_concurrent_and_isolated(self):
        a,b=self.f.start(1),self.f.start(2)
        self.now+=20
        self.f.tick()
        self.assertEqual(self.f.state(1)['active']['entered'],8)
        self.assertEqual(self.f.state(2)['active']['entered'],7)
        with self.assertRaises(ValueError):
            self.f.stop(a,2)
        self.f.stop(a,1)
        self.assertIsNone(self.f.state(1)['active'])
        self.assertEqual(self.f.state(1)['history'][0]['result'],'Stopped')
        self.assertEqual(self.f.state(2)['active']['id'],b)

    def test_loss_and_snapshot_recovery(self):
        run=self.f.start(3)
        self.f.link(3,False)
        self.now+=30
        self.f.tick()
        self.assertEqual(self.f.state(3)['active']['entered'],0)
        self.assertFalse(self.f.state(4)['locations'][3]['online'])
        with self.assertRaises(ValueError):
            self.f.stop(run,3)
        with self.assertRaises(ValueError):
            self.f.start(4)
        self.f.link(4,True)
        self.assertEqual(self.f.state(3)['active']['entered'],9)
        self.f.tick()
        self.assertEqual(self.f.state(3)['active']['entered'],9)

    def test_persistence(self):
        with tempfile.TemporaryDirectory(dir='.') as tmp:
            path=Path(tmp)/'counts.db'
            f=Fleet(path,clock=lambda:self.now)
            key=f.start(1)
            self.now+=20
            f.tick()
            f.stop(key,1)
            f.close()
            f=Fleet(path)
            self.assertEqual(f.state(1)['history'][0]['entered'],8)
            self.assertFalse(f.state(2)['history'])
            f.close()
