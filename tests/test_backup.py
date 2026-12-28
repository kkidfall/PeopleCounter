"""Automatic copies in temporary folders. They must restore with the ordinary command."""
from datetime import datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch

import backup
import event_archive
from dashboard import booth_profiles
from fleet import Fleet
from test_venue import PLAN

HOURS=dict(first='2027-02-15',last='2027-02-17',days=[['09:00','17:00']]*7)


class BackupTest(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory(dir='.')
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.stick=self.root/'stick'
        self.stick.mkdir()
        self.at=datetime(2027,2,15,10).timestamp()
        self.steady=0.
        case=self
        class Clock(datetime):
            @classmethod
            def now(cls,tz=None):
                return cls.fromtimestamp(case.at,tz)
        mock=patch('backup.datetime',Clock)
        mock.start()
        self.addCleanup(mock.stop)
        self.f=self.open()

    def open(self):
        f=Fleet(self.root/'booths.db',booth_profiles(),True,clock=lambda:self.steady)
        self.addCleanup(lambda:f.close() if f is self.f else None)
        f.venue.save(dict(PLAN,name='Spring / Show: 1',hours=HOURS))
        return f

    def visit(self,n=1,camera=False):
        f=self.f
        stamp=int(self.at)//60*60
        with f.db as db:
            if camera:
                db.execute('INSERT OR REPLACE INTO increments VALUES(1,?,?,0)',(stamp,n))
            else:
                db.execute('INSERT OR REPLACE INTO show_minutes VALUES(?,?,?,?,?)',
                           (f.venue.key,stamp,json.dumps(dict(entered=n,departed=0)),'{}','{}'))

    def tick(self,seconds=31):
        self.steady+=seconds
        b=self.f.backups
        b.tick()
        if b.job:
            b.job['thread'].join(5)
            b.settle()

    def names(self,folder=None):
        return sorted(p.name for p in (folder or self.stick).iterdir())

    def test_a_day_is_saved_at_closing_and_restores(self):
        b=self.f.backups
        self.visit(7)
        self.visit(9,camera=True)
        self.tick()
        self.assertFalse(b.state()['folder'])
        b.choose(str(self.stick))
        self.tick(0)
        first=self.names()
        self.assertEqual(first,['People Counter - Counts - 2027-02-15.csv','People Counter - Spring  Show 1 #1 - 2027-02-15.json'])
        # Still open. Later visits wait for closing time.
        self.at+=3600
        self.visit(5)
        self.visit(4,camera=True)
        self.tick()
        archive=self.stick/first[1]
        before=archive.read_bytes()
        self.at=datetime(2027,2,15,17,1).timestamp()
        self.tick()
        self.assertEqual(self.names(),first)
        self.assertNotEqual(archive.read_bytes(),before)
        self.assertIn('"4"',(self.stick/first[0]).read_text())
        data=json.loads(archive.read_text())
        self.assertEqual(data['format'],event_archive.FORMAT)
        with patch.object(b,'start') as start:
            self.tick()
            start.assert_not_called()
        old=self.f.venue.key
        event_archive.restore(self.f.venue,data['payload'])
        self.assertNotEqual(self.f.venue.key,old)
        rows=[json.loads(r[0]).get('entered') for r in self.f.db.execute(
            'SELECT totals FROM show_minutes WHERE event=? ORDER BY stamp',(self.f.venue.key,))]
        self.assertEqual(rows,[7,5])

    def test_a_missing_stick_is_reported_and_retried(self):
        b=self.f.backups
        b.choose(str(self.stick))
        self.tick(0)
        self.assertEqual(self.names(),[])
        self.stick.rmdir()
        self.visit()
        self.at=datetime(2027,2,15,18).timestamp()
        self.tick()
        self.assertIn('USB stick',b.error)
        self.stick.mkdir()
        self.tick(60)
        self.assertTrue(b.error)
        self.tick(backup.RETRY)
        self.assertEqual((b.error,len(self.names())),('',1))
        self.assertTrue(b.state()['last'])

    def test_files_from_another_computer_are_kept(self):
        name='People Counter - Spring  Show 1 #1 - 2027-02-15.json'
        (self.stick/name).write_text('theirs')
        self.visit()
        b=self.f.backups
        b.choose(str(self.stick))
        self.tick(0)
        self.visit(2)
        b.now()
        b.settle(5)
        self.assertEqual((self.stick/name).read_text(),'theirs')
        self.assertEqual(self.names(),[name.replace('.json',' (2).json'),name])

    def test_a_failed_copy_leaves_the_earlier_one(self):
        self.visit()
        b=self.f.backups
        b.choose(str(self.stick))
        self.tick(0)
        file=self.stick/self.names()[0]
        good=file.read_bytes()
        self.visit(8)
        with patch('backup.os.fsync',side_effect=OSError(28,'full')):
            b.now()
            b.settle(5)
        self.assertTrue(b.error)
        self.assertEqual((file.read_bytes(),self.names()),(good,[file.name]))

    def test_closing_saves_an_unfinished_day_and_it_is_saved_again_later(self):
        b=self.f.backups
        b.choose(str(self.stick))
        self.tick(0)
        self.visit(3)
        self.f.close()
        self.assertEqual(len(self.names()),1)
        self.f=Fleet(self.root/'booths.db',booth_profiles(),True,clock=lambda:self.steady)
        self.assertEqual(self.f.backups.folder,str(self.stick))
        self.at+=600
        self.visit(4)
        self.at=datetime(2027,2,15,17,1).timestamp()
        with patch.object(self.f.backups,'start') as start:
            self.f.backups.tick()
            start.assert_called_once()

    def test_a_stalled_stick_does_not_hold_up_counting_or_closing(self):
        self.visit()
        release=threading.Event()
        b=self.f.backups
        with patch('backup.write',side_effect=lambda *a:release.wait(10) and 'x'):
            b.choose(str(self.stick))
            b.tick()
            self.assertTrue(b.state()['busy'])
            with self.assertRaisesRegex(ValueError,'already'):
                b.now()
            other=self.root/'other'
            other.mkdir()
            job=b.job
            b.choose(str(other))
            release.set()
            job['thread'].join(5)
        self.tick(0)
        self.tick(1)
        self.assertEqual(len(self.names(other)),1)


if __name__=='__main__':
    unittest.main()
