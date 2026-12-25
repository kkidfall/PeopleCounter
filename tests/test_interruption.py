"""Abrupt process loss with generated trajectories and an unfinished SQLite transaction."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from fleet import Fleet
from test_venue import ANCHOR,PLAN,X


def run_until_interruption(path):
    import os
    # Use the built-in simulation so start() can never open a physical device.
    now=10.
    f=Fleet(path,clock=lambda:now)
    assert f.simulated
    cameras=[1,2,3]
    for i in cameras:
        f.start(i)
        f.running[i]['dims']=(640,480)
    v=f.venue
    v.save(dict(PLAN,cameras=cameras,anchors={str(i):ANCHOR for i in cameras}))
    v.start_map()
    for x in X:
        now+=.3
        for i in cameras:
            f.links[f.feeds[i]['computer']]=now
            f.running[i]['last']=now
            v.observe(i,v.revision,now,[(x,110,False),(x,220,False),(x,330,False)])
        v.tick()
    now+=2
    v.tick()
    for i in cameras:
        f._update(i,now,(3,3),None,[])
    assert not f.db.in_transaction
    f.db.execute('PRAGMA cache_size=1')
    f.db.execute('BEGIN IMMEDIATE')
    f.db.execute('UPDATE runs SET entered=999,departed=999')
    f.db.execute('DELETE FROM increments')
    # Deliberately skip Python shutdown, application cleanup and connection.close().
    os._exit(73)


class InterruptedEngine(unittest.TestCase):
    def test_three_open_runs_and_incomplete_write(self):
        with tempfile.TemporaryDirectory(dir='.') as temp:
            path=Path(temp).resolve()/'interrupt.db'
            cmd="""import sys,runpy
from pathlib import Path
base=Path(sys.argv[1])
if (base/'entry.py').is_file() and (base.parent/'packages').is_dir():
    runpy.run_path(str(base/'entry.py'))['disable_telemetry']()
sys.path[:0]=sys.argv[1:3]
from test_interruption import run_until_interruption
run_until_interruption(sys.argv[3])"""
            import fleet
            proc=subprocess.run([sys.executable,'-B','-c',cmd,Path(fleet.__file__).resolve().parent,
                                 Path(__file__).resolve().parent,path],timeout=20,capture_output=True)
            self.assertEqual(proc.returncode,73,proc.stderr.decode(errors='replace'))
            for attempt in range(2):
                f=Fleet(path)
                try:
                    self.assertEqual(f.db.execute('PRAGMA integrity_check').fetchone()[0],'ok')
                    self.assertFalse(f.running or f.venue.enabled or f.venue.staff.automatic or f.daily.armed)
                    for i in (1,2,3):
                        rows=f.state(i)['history']
                        self.assertEqual(len(rows),1)
                        self.assertEqual([rows[0][k] for k in ('entered','departed','result')],
                                         [3,3,'Interrupted'])
                    row=f.db.execute('SELECT SUM(entered),SUM(departed) FROM increments').fetchone()
                    self.assertEqual(tuple(row),(9,9))
                    slots=f.venue.history(f.venue.key)['slots'].values()
                    self.assertEqual([sum(s.get(k,0) for s in slots) for k in ('entered','departed','complete')],
                                     [3,3,3])
                finally:
                    f.close()
