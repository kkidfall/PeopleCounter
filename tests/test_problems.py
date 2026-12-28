import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import problems
from alerts import Alerts
from dashboard import Runtime, booth_profiles
from fleet import Fleet
from test_alerts import KEY, code
from test_venue import PLAN


class Report(unittest.TestCase):
    def test_personal_details_are_left_out(self):
        with TemporaryDirectory(dir='.') as folder:
            folder=Path(folder)
            (folder/'engine.log').write_text(
                'Traceback File "/Users/jane.doe/app/fleet.py", line 3\n'
                r'File "C:\Users\Jane Doe\AppData\Local\PeopleCounter\fleet.py"'+'\n'
                'opening rtsp://admin:hunter2@192.168.1.20:554/stream1\n'
                'peer 10.0.0.7 mail jane@example.com\n'
                'Camera Zanzibar Door failed at Zephyr Expo\n'+code()+'\nKeyError: 5\n',encoding='utf-8')
            (folder/'crash.log').write_bytes(b'x'*(problems.TAIL+500)+b'\nlast line \xff\n')
            server=Runtime()
            f=server.booths=Fleet(':memory:',booth_profiles(),True)
            self.addCleanup(f.close)
            with patch.object(Alerts,'work',lambda self:None):
                server.alerts=Alerts(f)
            server.alerts.command(dict(action='pair',code=code()))
            f.rename_camera(1,'Zanzibar Door') if f.expandable else f.feeds[1].update(name='Zanzibar Door')
            f.venue.save(dict(PLAN,name='Zephyr Expo',brand='Quibble Ltd'))
            with f.db as db:
                db.execute("INSERT INTO runs(location,started,result) VALUES(1,1,'Failed: Zanzibar Door is gone')")
            r=problems.build(server,folder)
        text=r['content']
        self.assertEqual(r['format'],'txt')
        for secret in ('jane','Jane','hunter2','192.168','10.0.0.7','example.com','Zanzibar','Zephyr','Quibble',KEY,code()):
            self.assertNotIn(secret,text)
        for useful in ('KeyError: 5','fleet.py','Camera 1: ','GameReady: on','last line','earlier lines left out','WINDOW.LOG','(none)'):
            self.assertIn(useful,text)
        json.dumps(r)

    def test_needs_the_booth_cameras(self):
        server=Runtime()
        with self.assertRaises(ValueError):
            problems.build(server)

    def test_version(self):
        self.assertEqual(problems.version(),'development')


if __name__=='__main__':
    unittest.main()
