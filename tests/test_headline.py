import unittest
from datetime import datetime
from headline import choose, camera_totals
from dashboard import booth_profiles
from fleet import Fleet


def venue(on=False,entered=0,departed=0,staff=0,automatic=False):
    return dict(enabled=on,today=dict(entered=entered,departed=departed,staff_in=staff,staff_out=0),
                review=dict(automatic=automatic))


def booth(on=False,entered=0,departed=0):
    return dict(enabled=on,entered=entered,departed=departed)


class Headline(unittest.TestCase):
    def pick(self,*args):
        r=choose(*args)
        return r['source'],r['entered'],r['paused'],[o['label'] for o in r['others']]

    def test_nothing_yet(self):
        self.assertEqual(self.pick(venue(),booth(),None,[]),(None,0,False,[]))

    def test_the_running_and_most_complete_total_wins(self):
        cams=[(1,9,8),(2,7,7)]
        lines=dict(entered=14,departed=1,running=2)
        self.assertEqual(self.pick(venue(True,0),booth(True,10),lines,cams),
                         ('map',0,False,['Booth total','Opening lines added together','Cameras added together']))
        self.assertEqual(self.pick(venue(False,4),booth(True,10),None,cams)[:3],('booth',10,False))
        self.assertEqual(self.pick(venue(False,4),booth(False,10),None,cams)[:3],('map',4,True))
        self.assertEqual(self.pick(venue(),booth(),lines,cams)[:3],('lines',14,False))
        self.assertEqual(self.pick(venue(),booth(),None,cams)[:3],('cameras',16,False))
        self.assertEqual(self.pick(venue(),booth(),None,cams[:1]),('cameras',9,False,[]))

    def test_the_note_says_whether_staff_are_included(self):
        self.assertIn('staff are left out',choose(venue(True,5,automatic=True),None,None,[])['note'])
        self.assertNotIn('staff',choose(venue(True,5),None,None,[])['note'])
        self.assertIn('Staff are included',choose(None,booth(True,5),None,[])['note'])
        self.assertIn('counts twice',choose(None,None,None,[(1,1,1),(2,1,1)])['note'])

    def test_state_uses_today_only(self):
        f=Fleet(':memory:',booth_profiles(),True)
        self.addCleanup(f.close)
        now=int(datetime.now().timestamp())//60*60
        with f.db as db:
            db.executemany('INSERT INTO increments VALUES(?,?,?,?)',[(1,now,3,1),(2,now,2,0),(1,now-172800,50,50)])
        self.assertEqual(camera_totals(f.db),[(1,3,1),(2,2,0)])
        self.assertEqual(f.state(1)['headline']['entered'],5)


if __name__=='__main__':
    unittest.main()
