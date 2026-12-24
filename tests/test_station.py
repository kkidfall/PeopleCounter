import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from app import Panel
from counter import Counter, Zone
from dashboard import LoopbackServer
from station import Station


class Sessions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir='.')
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/'test.db'
        self.s = Station(self.path)
        self.addCleanup(lambda: self.s.db.close())

    def test_resume_and_reset(self):
        key = self.s.add('Door', 1)
        self.s.start(key)
        zone = Zone(100,100,350,400)
        def run(args, session):
            self.assertEqual(args.camera, 1)
            panel = Panel(None,960,540,zone)
            panel.counter.entered = 2
            session.observe(panel)
            session.observe(panel)
            self.assertEqual(self.s.state(key)['active']['status'],'Online')
            with patch('station.time.monotonic',return_value=session.last+6):
                self.assertEqual(self.s.state(key)['active']['status'],'Offline')
            panel.counter = Counter(zone)
            panel.counter.left = 1
            session.observe(panel)
            self.s.stop(session.key)
            self.assertTrue(session.stop.is_set())
        self.s.run_pending(run)
        self.s.db.close()
        self.s = Station(self.path)
        history = self.s.state(key)['history']
        self.assertEqual((history[0]['entered'],history[0]['departed']), (2,1))
        self.assertEqual(self.s.state(1)['history'],[])
        self.s.start(key)
        self.assertEqual(self.s.active.zone(960,540),zone)
        self.s.db.close()
        self.s = Station(self.path)
        self.assertEqual(self.s.state(key)['history'][0]['result'],'Interrupted')

    def test_stop_before_start_and_stale_stop(self):
        first = self.s.start(1)
        with self.assertRaises(ValueError):
            self.s.start(2)
        self.s.stop(first)
        self.s.run_pending(lambda *_: self.fail('Cancelled session ran'))
        self.s.start(2)
        with self.assertRaises(ValueError):
            self.s.stop(first)
        self.assertFalse(self.s.active.stop.is_set())

    def test_bad_profile_and_failure(self):
        for name,index in [('Demo',1),(' ',1),('Bad',-1),('X',True)]:
            with self.assertRaises(ValueError):
                self.s.add(name,index)
        self.s.start(1)
        def fail(*_):
            raise ImportError('Simulated failure')
        with patch('builtins.print'):
            self.s.run_pending(fail)
        self.assertIsNone(self.s.active)
        self.assertIn('Failed',self.s.state(1)['history'][0]['result'])

    def test_pages(self):
        for i in range(21):
            self.s.stop(self.s.start(1))
            self.s.run_pending(None)
        self.assertTrue(self.s.state(1)['more'])
        self.assertEqual(len(self.s.state(1,20)['history']),1)

    def test_http(self):
        with LoopbackServer(0) as server:
            server.station = self.s
            thread = threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                def request(path, body=None, origin=None, host=None):
                    conn = http.client.HTTPConnection(*server.server_address,timeout=3)
                    headers = {'Content-Type':'application/json','X-Station-Read':'1'}
                    if origin:
                        headers['Origin']=origin
                    if host:
                        headers['Host']=host
                    conn.request('POST' if body else 'GET',path,json.dumps(body) if body else None,headers)
                    rep=conn.getresponse()
                    result=rep.status,rep.read()
                    conn.close()
                    return result
                origin='http://127.0.0.1:'+str(server.server_port)
                for path in ('/','/panel.js','/panel.css','/state'):
                    self.assertEqual(request(path)[0],200)
                self.assertEqual(request('/preview')[0],404)
                self.assertEqual(request('/state',host='wrong.invalid')[0],403)
                for wrong in (None,'https://wrong.invalid'):
                    self.assertEqual(request('/start',{'id':1},wrong)[0],403)
                self.assertEqual(request('/start',{'id':1},origin)[0],200)
                key=json.loads(request('/state')[1])['active']['id']
                self.assertEqual(request('/stop',{'id':key},origin)[0],200)
                self.assertTrue(self.s.active.stop.is_set())
            finally:
                server.shutdown()
                thread.join()
