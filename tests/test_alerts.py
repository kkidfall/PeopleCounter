"""The alert sender against a stand-in for GameReady. Nothing here leaves the computer."""
import base64
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import re
import threading
import time
import unittest
from unittest.mock import patch

import alerts
from alerts import Alerts, HOLD, parse, post, snapshot
from cameraview import CameraView
from dashboard import booth_profiles
from fleet import Fleet

KEY='k'*43
URL='https://abcdefghijklmnop.supabase.co/functions/v1/counter-report'


def code(url=URL,key=KEY):
    return 'GR1-'+base64.urlsafe_b64encode(json.dumps(dict(u=url,k=key)).encode()).decode().rstrip('=')


class Pairing(unittest.TestCase):
    def test_a_whole_code_works_even_with_line_breaks(self):
        text=code()
        self.assertEqual(parse(text),(URL,KEY))
        self.assertEqual(parse(f' {text[:30]}\n{text[30:]} '),(URL,KEY))

    def test_a_code_cannot_point_at_another_service(self):
        for bad in ('',None,'GR1-','GR1-%%%',code()[:-9],code('http'+URL[5:]),code('https://evil.example/functions/v1/counter-report'),
                    code('https://abcdefghijklmnop.supabase.co.evil.example/functions/v1/counter-report'),
                    code('https://abcdefghijklmnop.supabase.co@evil.example/functions/v1/counter-report'),
                    code('https://user@abcdefghijklmnop.supabase.co/functions/v1/counter-report'),
                    code('https://abcdefghijklmnop.supabase.co:8443/functions/v1/counter-report'),
                    code(URL+'?to=x'),code(URL.replace('counter-report','other')),code(key='short'),code(key='k'*42+'\n'),
                    'GR1-'+base64.urlsafe_b64encode(b'[1]').decode()):
            with self.subTest(bad=bad),self.assertRaisesRegex(ValueError,'pairing code'):
                parse(bad)


class Network(unittest.TestCase):
    def setUp(self):
        case=self
        self.reply=200,b'{"ok":true,"name":"Booth PC","phones":2}',{}
        self.got=[]
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                case.got.append((self.path,self.headers['x-counter-key'],json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
                status,body,headers=case.reply
                self.send_response(status)
                for k,v in headers.items():
                    self.send_header(k,v)
                self.end_headers()
                self.wfile.write(body)
            def log_message(self,*args):
                pass
        self.server=HTTPServer(('127.0.0.1',0),Handler)
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url=f'http://127.0.0.1:{self.server.server_port}/x'

    def test_replies(self):
        self.assertEqual(post(self.url,KEY,dict(v=1)),(200,dict(ok=True,name='Booth PC',phones=2)))
        self.assertEqual(self.got,[('/x',KEY,dict(v=1))])
        self.reply=401,b'{}',{}
        self.assertEqual(post(self.url,KEY,{}),(401,{}))
        # The key must not follow a redirect.
        self.reply=302,b'',{'Location':self.url+'/elsewhere'}
        self.assertEqual(post(self.url,KEY,{}),(302,{}))
        self.assertEqual(len(self.got),3)
        self.reply=200,b'<html>',{}
        self.assertEqual(post(self.url,KEY,{}),(0,{}))
        self.reply=200,b'[]',{}
        self.assertEqual(post(self.url,KEY,{}),(200,{}))

    def test_no_connection(self):
        self.server.shutdown()
        self.server.server_close()
        with self.assertRaises(OSError):
            post(self.url,KEY,{},1)


class Sender(unittest.TestCase):
    def setUp(self):
        self.now=1000.
        self.answer=200,dict(ok=True,name='Booth PC',phones=1)
        self.sent=[]
        # The tests deliver by hand, so the background thread stays out of it.
        for kind in (Alerts,CameraView):
            mock=patch.object(kind,'work',lambda self:None)
            mock.start()
            self.addCleanup(mock.stop)
        self.f=Fleet(':memory:',booth_profiles(),True,clock=lambda:self.now)
        self.addCleanup(self.f.close)
        self.addCleanup(self.f.running.clear)
        self.a=Alerts(self.f,self.send,lambda:self.now,lambda:self.now)
        self.a.command(dict(action='pair',code=code()))

    def send(self,url,key,body,timeout):
        json.dumps(body)
        if isinstance(self.answer,Exception):
            raise self.answer
        self.sent.append(body)
        return self.answer

    def run_camera(self,i,age=0,**quality):
        with self.f.db as db:
            key=db.execute('INSERT INTO runs(location,started) VALUES(?,?)',(i,self.now)).lastrowid
        self.f.running[i]=dict(id=key,stop=None,last=self.now-age,start=self.now-60,quality=quality,process=None,drawing=None)

    def fail(self,i,result='Failed: no pictures'):
        self.f.running.pop(i,None)
        with self.f.db as db:
            db.execute('INSERT INTO runs(location,started,result) VALUES(?,?,?)',(i,self.now,result))

    def step(self,seconds,keep=()):
        """Time passes in half seconds, as the scheduler does."""
        for _ in range(int(seconds*2)):
            self.now+=.5
            for i in keep:
                if i in self.f.running:
                    self.f.running[i]['last']=self.now
            self.a.tick()

    def texts(self):
        return [(a['kind'],a['text']) for a in self.a.queue]

    def test_a_lost_camera_is_told_once_and_then_its_recovery(self):
        self.run_camera(1)
        self.run_camera(2)
        self.step(5,(1,2))
        self.fail(1)
        self.step(HOLD-1,(2,))
        self.assertEqual(self.texts(),[])
        self.step(600,(2,))
        self.assertEqual(self.texts(),[('camera','Booth camera 1 (camera 1) stopped. The app is trying to reconnect it.')])
        self.assertEqual(self.a.status['cameras'],[1,2])
        self.run_camera(1)
        self.step(HOLD+2,(1,2))
        self.assertEqual(self.texts()[1:],[('recovered','Booth camera 1 (camera 1) is working again.')])

    def test_a_short_dropout_stays_quiet(self):
        self.run_camera(1)
        self.run_camera(2)
        self.step(5,(1,2))
        for _ in range(5):
            self.step(HOLD-8,(2,))
            self.step(5,(1,2))
        self.assertEqual(self.texts(),[])

    def test_a_flapping_camera_does_not_repeat(self):
        self.run_camera(1)
        self.run_camera(2)
        self.step(HOLD+10,(2,))
        self.assertEqual(len(self.texts()),1)
        for _ in range(6):
            self.step(5,(1,2))
            self.step(HOLD+5,(2,))
        self.assertEqual(len(self.texts()),1)

    def test_everything_stopping_is_one_message(self):
        self.run_camera(1)
        self.run_camera(2)
        self.step(5,(1,2))
        self.step(HOLD+10)
        self.assertEqual(self.texts(),[('counting','Counting has stopped. No camera is working.')])
        self.assertFalse(self.a.status['counting'])
        self.assertTrue(self.a.status['watch'])

    def test_stopping_by_hand_is_not_a_problem(self):
        self.run_camera(1)
        self.run_camera(2)
        self.step(5,(1,2))
        self.f.running[1]['stop']=self.now
        self.step(1,(2,))
        self.fail(1,'Stopped')
        self.fail(2,'Stopped')
        self.step(120)
        self.assertEqual(self.texts(),[])
        self.assertEqual((self.a.status['watch'],self.a.status['counting']),(False,False))

    def test_moved_and_covered_cameras(self):
        self.run_camera(1,moved=True)
        self.run_camera(2,obstructed=True,view='unsure')
        self.step(HOLD+1,(1,2))
        texts=sorted(t for _,t in self.texts())
        self.assertEqual(len(texts),3)
        self.assertIn('has moved',texts[0])
        self.assertTrue(all(kind in ('camera','moved') for kind,_ in self.texts()))

    def test_daily_startup(self):
        d=self.f.daily
        with patch.object(type(d),'armed',property(lambda self:True),create=True):
            d.phase='Waiting'
            self.step(1)
            self.assertFalse(self.a.status['watch'])
            d.phase='Counting'
            self.run_camera(1)
            d.out={2:(0,'Camera #2 stopped.')}
            self.step(HOLD+1,(1,))
            self.assertEqual(self.texts(),[('camera','Booth camera 2 (camera 2) stopped. The app keeps trying to reconnect it.')])
            d.phase,d.out='Retrying',{}
            self.f.running.clear()
            self.step(HOLD+1)
            self.assertEqual(self.texts()[-1][0],'counting')
        d.phase,d.alert,d.message='Off',True,'The plan changed.'
        self.f.running.clear()
        self.step(HOLD+1)
        self.assertIn(('counting','Daily startup turned itself off. The plan changed.'),self.texts())

    def test_delivery_and_failures(self):
        self.a.tick()
        self.answer=OSError()
        self.a.add('test','x')
        self.a.deliver()
        self.assertEqual(len(self.a.queue),1)
        self.assertTrue(self.a.state()['problem'])
        self.answer=200,dict(ok=True,name='Booth PC',phones=1)
        self.a.deliver()
        self.assertEqual((len(self.a.queue),self.a.state()['name'],self.a.state()['phones'],self.a.state()['message']),(0,'Booth PC',1,'Test sent.'))
        self.answer=401,{}
        self.a.deliver()
        self.assertIn('no longer knows',self.a.message)
        self.assertGreater(self.a.retry,self.now+3600)
        self.a.command(dict(action='pair',code=code()))
        self.assertEqual(self.a.retry,0)
        self.a.add('camera','old')
        self.now+=alerts.KEEP+1
        self.answer=200,dict(ok=True)
        self.a.deliver()
        self.assertEqual(self.sent[-1]['alerts'],[])

    def test_the_message_matches_the_agreed_form(self):
        self.run_camera(1,moved=True)
        with self.f.db as db:
            db.execute("UPDATE runs SET result='x'")
        for n in range(12):
            self.a.add('camera','é'*400)
        self.step(HOLD+1,(1,))
        self.a.deliver()
        body=self.sent[-1]
        self.assertEqual(set(body),{'v','app','state','alerts','counts','pictures'})
        self.assertEqual(set(body['state']),{'counting','watch','cameras','note'})
        self.assertEqual(len(body['alerts']),10)
        self.assertLessEqual(len(alerts.encode(body)),alerts.LIMIT)
        for a in body['alerts']:
            self.assertEqual(set(a),{'id','kind','text','at'})
            self.assertRegex(a['id'],r'^[0-9a-f]{32}$')
            self.assertLessEqual(len(a['text']),200)
            self.assertIs(type(a['at']),int)
        self.assertEqual(len(self.a.queue),3)

    def test_totals_are_sent_unless_switched_off(self):
        self.run_camera(1)
        stamp=int(time.time())//60*60
        with self.f.db as db:
            db.executemany('INSERT INTO increments VALUES(?,?,?,?)',[(1,stamp,5,2),(2,stamp,3,1)])
        self.step(1,(1,))
        self.a.deliver()
        c=self.sent[-1]['counts']
        self.assertEqual((c['entered'],c['departed'],[(r['id'],r['entered'],r['departed']) for r in c['cameras']]),(8,3,[(1,5,2),(2,3,1)]))
        self.assertIn('twice',c['note'])
        self.assertLessEqual(self.a.due-self.now,alerts.COUNTS)
        self.assertFalse(self.sent[-1]['pictures'])
        self.a.command(dict(action='share',counts=False,pictures=False))
        self.a.deliver()
        self.assertIsNone(self.sent[-1]['counts'])
        for bad in (dict(),dict(counts=1,pictures=False),dict(counts=True)):
            with self.assertRaises(ValueError):
                self.a.command(dict(action='share',**bad))

    def test_an_alert_goes_out_even_if_the_totals_fail(self):
        self.run_camera(1)
        self.step(1,(1,))
        self.a.add('camera','x')
        with patch.object(self.f,'state',side_effect=RuntimeError):
            self.a.deliver()
        self.assertEqual((self.sent[-1]['counts'],len(self.sent[-1]['alerts'])),(None,1))

    def test_pictures_need_their_own_switch_and_a_new_pairing_clears_it(self):
        self.assertIsNone(self.a.view.link)
        self.a.command(dict(action='share',counts=True,pictures=True))
        self.assertEqual(self.a.view.link,(URL.replace('counter-report','counter-live'),KEY))
        self.assertTrue(self.a.state()['pictures'])
        self.a.command(dict(action='pair',code=code(key='z'*43)))
        self.assertIsNone(self.a.view.link)
        self.a.command(dict(action='share',counts=True,pictures=True))
        self.a.command(dict(action='remove'))
        self.assertIsNone(self.a.view.link)
        self.assertEqual(self.f.db.execute('SELECT pictures FROM alert_share').fetchone()[0],0)

    def test_the_last_message_still_holds_the_totals_but_ends_the_pictures(self):
        self.run_camera(1)
        self.step(1,(1,))
        self.a.command(dict(action='share',counts=True,pictures=True))
        self.a.close()
        self.a.finish()
        self.assertIsNotNone(self.sent[-1]['counts'])
        self.assertFalse(self.sent[-1]['pictures'])

    def test_long_alerts_in_any_language_fit(self):
        self.a.tick()
        for _ in range(10):
            self.a.add('camera','😀'*300)
        while self.a.queue:
            before=len(self.a.queue)
            self.a.deliver()
            self.assertLess(len(self.a.queue),before)
            self.assertLessEqual(len(alerts.encode(self.sent[-1])),alerts.LIMIT)
        self.assertEqual(sum(len(b['alerts']) for b in self.sent),10)

    def test_closing_while_counting(self):
        self.run_camera(1)
        self.step(2,(1,))
        self.a.close()
        self.a.finish()
        body=self.sent[-1]
        self.assertEqual((body['state']['watch'],[a['kind'] for a in body['alerts']]),(False,['counting']))

    def test_closing_when_idle_and_a_dead_connection(self):
        self.step(1)
        self.answer=OSError()
        self.a.close()
        begun=time.monotonic()
        self.a.finish()
        self.assertLess(time.monotonic()-begun,3)
        self.assertEqual(self.texts(),[])

    def test_removing_the_link_forgets_the_key(self):
        self.a.command(dict(action='remove'))
        self.assertIsNone(self.f.db.execute('SELECT * FROM alert_link').fetchone())
        self.a.tick()
        self.a.deliver()
        self.assertEqual(self.sent,[])
        with self.assertRaises(ValueError):
            self.a.command(dict(action='test'))
        self.assertFalse(self.a.state()['on'])

    def test_state_never_shows_the_key(self):
        self.assertNotIn(KEY,json.dumps(self.a.state()))


class Worker(unittest.TestCase):
    def test_the_thread_sends_a_test(self):
        got=threading.Event()
        def send(url,key,body,timeout):
            if any(a['kind']=='test' for a in body['alerts']):
                got.set()
            return 200,dict(ok=True,phones=0)
        f=Fleet(':memory:',booth_profiles(),True)
        self.addCleanup(f.close)
        a=Alerts(f,send)
        a.command(dict(action='pair',code=code()))
        a.command(dict(action='test'))
        a.tick()
        self.assertTrue(got.wait(5))
        a.close()
        a.finish()
        a.thread.join(5)
        self.assertFalse(a.thread.is_alive())


if __name__=='__main__':
    unittest.main()
