"""Exercise minute history, corrections and reporting with disposable local databases."""
import base64
from datetime import datetime,timedelta
import json
from pathlib import Path
import tempfile
import unittest
import zlib

from dashboard import booth_profiles
from fleet import Fleet
from test_venue import PLAN
from venue import trial_score
from visits import Totals
import event_archive


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory(dir='.')
        self.addCleanup(folder.cleanup)
        self.file=Path(folder.name)/'show.db'
        self.f=Fleet(self.file,booth_profiles(),True)
        self.addCleanup(self.f.close)
        self.v=self.f.venue
        self.v.save(PLAN)
        self.now=datetime(2026,4,6,16)
        self.stamp=int(self.now.timestamp())
        self.slot=self.now.strftime('%Y-%m-%d %H:%M')
        self.day=self.slot[:10]
        self.id=self.v.key
        totals=Totals()
        totals.delta.update(entered=4,departed=1,staff_out=2,auto_out=1,complete=1,seconds=67)
        totals.heat[(10,4)]=[4,4.123,-34,5]
        totals.products['Table']=[3,31.]
        self.v.record(self.stamp,totals)
        with self.f.db as db:
            db.execute('INSERT INTO show_coverage VALUES(?,?,?)',(self.id,self.stamp,'1'*720))
            result=trial_score([(1.,True)],[(1.,True)],[],[])
            result['_setup']='private'
            db.execute('INSERT INTO show_checks VALUES(?,?,?)',(self.id,self.stamp,json.dumps(result)))

    def command(self,action,**data):
        return self.v.command(dict(event=self.v.key,revision=self.v.revision,action=action,**data))

    def restore(self,payload):
        for i in range(0,len(payload),200):
            self.command('import-archive',offset=i,chunk=payload[i:i+200],done=i+200>=len(payload))

    def test_automatic_close_and_edited_report(self):
        self.v.save(dict(PLAN,hours=dict(days=[['09:00','17:00']]*7)))
        self.assertFalse(event_archive.generate(self.v,self.now))
        end=self.now+timedelta(hours=1)
        self.assertTrue(event_archive.generate(self.v,end))
        result=self.command('day-report',day=self.day)
        self.assertTrue(base64.b64decode(result['content']).startswith(b'%PDF-'))
        self.assertFalse(event_archive.generate(self.v,end))
        self.command('correct',slot=self.slot,inside=True,undo=False)
        with self.assertRaises(ValueError):self.command('day-report',day=self.day)
        self.assertTrue(event_archive.generate(self.v,end))
        self.assertNotEqual(result,self.command('day-report',day=self.day))
        self.assertEqual(self.command('history',key=self.id)['reports'],[self.day])

    def test_overnight_and_next_open_catch_up(self):
        self.assertFalse(event_archive.closed(self.day,dict(days=[['15:00','01:00']]*7),self.now))
        self.assertFalse(event_archive.generate(self.v,self.now))
        self.assertTrue(event_archive.generate(self.v,self.now+timedelta(days=1)))
        self.assertFalse(event_archive.generate(self.v,self.now+timedelta(days=2)))

    def test_history_archive_is_independent_with_undoable_edits(self):
        for inside in (True,False):
            self.command('correct',slot=self.slot,inside=inside,undo=False,restore=not inside)
        raw=self.command('archive')
        state=json.loads(zlib.decompress(base64.b64decode(raw['payload'])))
        self.assertEqual(set(state),{'plan','image','checks','minutes'})
        self.assertNotIn('private',str(state))
        self.restore(raw['payload'])
        self.assertNotEqual(self.v.key,self.id)
        original=self.v.history(self.id,True)
        self.assertEqual(original,self.v.history(self.v.key,True))
        self.assertEqual(original['slots'][self.slot]['coverage'],'1'*720)
        self.assertFalse(self.v.state()['checkCurrent'])
        self.assertEqual(self.v.state()['check']['matched'],1)
        self.assertFalse(self.v.enabled or self.f.daily.armed or self.v.staff.automatic)
        self.command('correct',slot=self.slot,inside=True,undo=True)
        self.assertEqual(self.v.history(self.v.key)['days'][self.day]['entered'],4)
        self.assertEqual(self.v.history(self.id)['days'][self.day]['entered'],3)

    def test_restore_overlap_check_and_export(self):
        counts=[(0,True),(2,False)]
        result=trial_score(counts,counts,[],[],{1:(None,counts),None:(None,[])},counts)
        result['trial']=dict(duration=3,mode='Off',paired=12,scenario='Camera overlap',
                             reason='',recovery=False,tracker='0.9.8',worst=42)
        with self.f.db as db:
            db.execute('INSERT INTO show_checks VALUES(?,?,?)',(self.id,self.stamp,json.dumps(result)))
        self.restore(self.command('archive')['payload'])
        import rehearsal
        self.assertEqual(self.v.state()['check']['alternative']['matched'],2)
        self.assertIn('Recovery on',rehearsal.history(self.v,True)['content'])

    def test_malformed_archives_never_replace_or_partially_import(self):
        raw=self.command('archive')['payload']
        for mutate in (lambda x:x['minutes'].append(x['minutes'][0]),
                       lambda x:x['minutes'][0][1].update(entered=-1),
                       lambda x:x['minutes'][0][2].update({'999':[0,0,0,0]}),
                       lambda x:x['minutes'][0].__setitem__(4,6),
                       lambda x:x['minutes'][0].__setitem__(8,'101'),
                       lambda x:x['plan'].update(cameras=[99]),
                       lambda x:x['checks'][0][1].update(comparisons=[x['checks'][0][1]['staff']]),
                       lambda x:x['checks'][0][1].update(trial={'reason':[]}),
                       lambda x:x['checks'][0][1]['outgoing'].update(missed=1),
                       lambda x:x.update(approvals=['forbidden'])):
            data=json.loads(zlib.decompress(base64.b64decode(raw)))
            mutate(data)
            with self.assertRaises(ValueError):
                self.restore(base64.b64encode(zlib.compress(json.dumps(data).encode())).decode())
        with self.assertRaises(ValueError):self.restore(raw[:-5])
        with self.assertRaises(ValueError):self.command('import-archive',offset=999,chunk='abc')
        self.assertEqual(self.v.key,self.id)
        self.assertEqual(self.f.db.execute('SELECT count(*) FROM shows').fetchone()[0],1)

    def test_coverage_is_historical_and_skips_obstructed_views(self):
        self.f.running[1]={'quality':{'obstructed':True}}
        try:
            self.v.ready=lambda i:True
            self.v.record_coverage(self.stamp+900,{1:[]})
            self.assertEqual(len(self.v.history(self.id,True)['slots']),1)
            self.f.running[1]['quality']['obstructed']=False
            self.v.record_coverage(self.stamp+900,{1:[]})
        finally:
            self.f.running.clear()
        rows=self.v.history(self.id,True)['slots']
        self.assertEqual(len(rows),2)
        self.assertEqual(list(rows.values())[1]['coverage'],'1'*720)
