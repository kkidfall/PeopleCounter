import unittest
from station_lab import StationLab
from dashboard import booth_profiles
from fleet import Fleet


class StationLabTest(unittest.TestCase):
    def test_station_commands_cannot_start_a_local_feed(self):
        f=Fleet(':memory:',booth_profiles(),True)
        self.addCleanup(f.close)
        def cmd(command,station=None,serial=None):
            return f.venue.command(dict(action='station-lab',event=f.venue.key,revision=f.venue.revision,
                                        command=command,station=station,serial=serial))
        first,other=cmd('open')
        self.assertEqual(other['entered'],0)
        self.assertTrue(cmd('start',other['id'],0)[1]['running'])
        for target in (1,'1','local',None,other['id']):
            with self.assertRaises(ValueError):
                cmd('stop',target,0)
        self.assertFalse(cmd('stop',other['id'],1)[1]['running'])
        self.assertEqual(cmd('close'),[])
        with self.assertRaises(ValueError):cmd('read')
        self.assertFalse(f.running or f.venue.enabled or f.daily.armed)
        self.assertFalse(f.venue.history(f.venue.key)['slots'])

    def test_outage_freezes_snapshot_then_reconciles(self):
        lab=StationLab(0)
        first=lab.snapshot(0)[0]
        lab.act(0,'sim-1','disconnect',0)
        with self.assertRaises(ValueError):lab.act(3,'sim-1','stop',1)
        late=lab.snapshot(40)[0]
        self.assertEqual(late['bars'],first['bars'])
        self.assertFalse(late['online'])
        lab.act(41,'sim-1','reconnect',1)
        after=lab.snapshot(41)[0]
        self.assertGreater(after['entered'],first['entered'])
        self.assertEqual(after['entered'],sum(n for _,n,_ in after['bars']))
        self.assertTrue(after['online'])
        self.assertLessEqual(len(lab.snapshot(86400)[0]['bars']),96)
