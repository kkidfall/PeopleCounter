"""Exercise the actual HTTP parser on ephemeral loopback, without any external requests."""
import http.client
import json
import threading
import unittest
from unittest.mock import patch

from dashboard import LoopbackServer
from station import Station
from fleet import Fleet


class LocalOnly(unittest.TestCase):
    def setUp(self):
        srv = self.server = LoopbackServer(0)
        self.addCleanup(srv.server_close)
        self.station = srv.station = Station(':memory:')
        self.addCleanup(self.station.db.close)
        thread = threading.Thread(target=srv.serve_forever, args=(.01,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(srv.shutdown)
        self.host = '127.0.0.1:'+str(srv.server_port)
        self.origin = 'http://'+self.host
        self.key = self.station.start(1)
        self.routes = {'/':None,'/panel.js':None,'/panel.css':None,'/studio.js':None,'/venue':{'action':'history','key':1},'/state?location=1':None,
                       '/devices':None,'/start-selected':{'keys':['one']},
                       '/profile-name':{'id':1,'name':'West'},'/prepare-update':{'confirm':'update'},
                       '/quality':{'location':2,'capture':'4k','analysis':'detail'},
                       '/schedule':{'action':'disable','location':1},
                       '/alignment':{'action':'cancel'},'/report':{'location':1,'period':0,'format':'csv'},
                       '/edit':{'location':1,'id':self.key,'action':'primary'},
                       '/link':{'location':1,'connected':True},'/start':{'id':2},'/stop':{'id':self.key},
                       '/locations':{'name':'North','camera':2},'/quit':{'confirm':'quit'}}

    def test_no_face_enrollment_or_activation_over_http(self):
        from dashboard import booth_profiles
        self.server.native=self.server.desktop=True
        f=self.server.booths=Fleet(':memory:',booth_profiles(),True)
        self.addCleanup(f.close)
        for action in ('enroll','compare','automatic','gallery','show-enroll','show-automatic','show-compare','show-delete','daily-enable','storage-check','backup-folder'):
            status,_=self.send('/venue',dict(action=action,event=1,revision=f.venue.revision),
                               {'X-Station-Mode':'booths'})
            self.assertEqual(status,400)
        self.assertFalse(f.venue.staff.gallery)
        self.assertFalse(f.venue.staff.scanning)

    def test_desktop_picker_and_update_require_idle(self):
        from dashboard import booth_profiles
        from devices import CameraMap
        self.assertEqual(self.send('/prepare-update',{'confirm':'update'})[0],404)
        self.server.desktop = self.server.electron = True
        f = self.server.booths = Fleet(':memory:',booth_profiles(),True,expandable=True)
        self.addCleanup(f.close)
        f.cameras = CameraMap(f,lambda:[dict(name='USB',index=0,key='one')])
        mode = {'X-Station-Mode':'booths'}
        self.assertEqual(self.send('/devices',None,{'X-Station-Read':None})[0],403)
        self.assertEqual(json.loads(self.send('/devices',None,mode)[1])['devices'][0]['profile'],1)
        self.assertEqual(self.send('/prepare-update',{'confirm':'update'})[0],400)
        self.assertFalse(self.server.closing.is_set())
        self.station.stop(self.key)
        self.station.run_pending(None)
        self.assertEqual(self.send('/profile-name',{'id':1,'name':'West'},mode)[0],200)
        with patch.object(f,'start',side_effect=f.cameras.for_start):
            status, result = self.send('/start-selected',{'keys':['one']},mode)
            self.assertEqual(status,200)
            self.assertEqual(json.loads(result)['id']['started'],[1])
        self.assertEqual(self.send('/prepare-update',{'confirm':'update'})[0],200)
        self.assertTrue(self.server.closing.is_set())

    def test_desktop_controls_and_separate_booth_sessions(self):
        from dashboard import booth_profiles
        self.assertEqual(self.send('/quit',{'confirm':'quit'})[0],404)
        self.server.desktop=True
        booths=self.server.booths=Fleet(':memory:',booth_profiles(),True)
        self.addCleanup(booths.close)
        mode={'X-Station-Mode':'booths'}
        self.assertEqual(self.send('/state',None,{'X-Station-Mode':'bad'})[0],400)
        status, data=self.send('/state',None,mode)
        self.assertEqual(status,200)
        state=json.loads(data)
        self.assertTrue(state['desktop'] and state['boothSwitch'])
        self.assertEqual([p['tracker'] for p in state['locations']],['steady','steady'])
        self.assertFalse(booths.running)
        # An active single session blocks a booth Start before any worker is created.
        self.assertEqual(self.send('/start',{'id':1},mode)[0],400)
        self.assertEqual(self.send('/quit',{'confirm':'quit'},{'Origin':None})[0],403)
        self.assertEqual(self.send('/quit',{'confirm':'quit'},{'Origin':'null'})[0],403)
        self.assertEqual(self.send('/quit',{'bad':True},mode)[0],400)
        self.assertFalse(self.server.closing.is_set())
        self.assertEqual(self.send('/quit',{'confirm':'quit'},mode)[0],200)
        self.assertTrue(self.station.active.stop.is_set())
        self.assertTrue(self.server.closing.is_set())
        self.assertEqual(self.send('/start',{'id':2},mode)[0],400)
        self.assertFalse(booths.running)

    def send(self, target, payload, change=None, extra=(), method=None):
        conn = http.client.HTTPConnection(*self.server.server_address, timeout=3)
        self.addCleanup(conn.close)
        method = method or ('POST' if payload else 'GET')
        data = json.dumps(payload).encode() if payload else None
        headers = {'Host':self.host,'Origin':self.origin,'Sec-Fetch-Site':'same-origin'}
        if data:
            headers.update({'Content-Type':'application/json','Content-Length':str(len(data))})
        else:
            headers['X-Station-Read']='1'
        headers.update(change or {})
        conn.putrequest(method,target,skip_host=True,skip_accept_encoding=True)
        for name,value in [*headers.items(),*extra]:
            if value is not None:
                conn.putheader(name,value)
        conn.endheaders(data)
        response = conn.getresponse()
        result = response.read()
        self.assertFalse(any(k.lower().startswith('access-control-') for k in response.headers))
        if response.status in (200,403):
            self.assertEqual(response.getheader('Cross-Origin-Resource-Policy'),'same-origin')
            self.assertEqual(response.getheader('X-Frame-Options'),'DENY')
            self.assertEqual(response.getheader('Cache-Control'),'no-store')
        conn.close()
        return response.status,result

    def test_binding_and_peer(self):
        self.assertEqual(self.server.socket.getsockname(), ('127.0.0.1',self.server.server_port))
        with patch('http.server.ThreadingHTTPServer.server_bind') as parent:
            instance = object.__new__(LoopbackServer)
            instance.server_address = ('0.0.0.0',0)
            with self.assertRaises(ValueError):
                instance.server_bind()
            parent.assert_not_called()

    def test_every_endpoint_rejects_invalid_context(self):
        for route,body in self.routes.items():
            for name, values in {
                'Host':[None,'other.invalid','localhost:'+str(self.server.server_port),
                        '127.0.0.1','127.0.0.1:0',self.host+'.invalid'],
                'Origin':['null','https://other.invalid','http://127.0.0.1:0',
                          self.origin+'.invalid',self.origin+'/',self.origin+' https://other.invalid'],
                'Sec-Fetch-Site':['cross-site','same-site','unknown'],
                'Transfer-Encoding':['chunked']
            }.items():
                for value in values:
                    with self.subTest(route=route,name=name,value=value):
                        self.assertEqual(self.send(route,body,{name:value})[0],403)
            for header in [('Host',self.host),('Origin','https://other.invalid'),
                           ('Sec-Fetch-Site','same-origin')]:
                self.assertEqual(self.send(route,body,extra=[header])[0],403)
            for prefix in ('http://other.invalid','//other.invalid'):
                self.assertEqual(self.send(prefix+route,body)[0],403)
            self.assertEqual(self.send(route,body,{'Origin':'https://other.invalid',
                             'Access-Control-Request-Method':'POST'},method='OPTIONS')[0],403)
        self.assertFalse(self.station.active.stop.is_set())
        self.assertEqual(len(self.station.state(1)['locations']),2)

    def test_csrf_and_valid_controls(self):
        for route,body in self.routes.items():
            if not body:
                continue
            for change in [{'Origin':None},{'Content-Type':'text/plain'},
                           {'Content-Type':'application/x-www-form-urlencoded'},
                           {'Content-Type':'multipart/form-data'},{'Sec-Fetch-Site':'none'}]:
                self.assertEqual(self.send(route,body,change)[0],403)
            for extra in [('Content-Type','text/plain'),('Content-Length','1')]:
                self.assertEqual(self.send(route,body,extra=[extra])[0],403)
            self.assertEqual(self.send(route,None)[0],404)
        self.assertEqual(self.send('/stop',{'id':self.key})[0],200)
        self.station.run_pending(None)
        self.assertEqual(self.send('/locations',self.routes['/locations'])[0],200)
        self.assertEqual(self.send('/start',{'id':2})[0],200)
        self.assertEqual(self.station.active.profile['id'],2)

    def test_browser_reads_and_no_preview(self):
        for path in ['/','/panel.css','/panel.js','/studio.js']:
            self.assertEqual(self.send(path,None,{'Origin':None,'X-Station-Read':None,
                             'Sec-Fetch-Site':'none' if path=='/' else 'same-origin'})[0],200)
        self.assertEqual(self.send('/state',None,{'Origin':None})[0],200)
        self.assertEqual(self.send('/state',None,{'Origin':None,'Sec-Fetch-Site':None,
                         'X-Station-Read':None})[0],403)
        self.assertEqual(self.send('/state',None,extra=[('X-Station-Read','1')])[0],403)
        for path in ['/preview','/models','/../station.py','/.local/counts.sqlite3']:
            self.assertEqual(self.send(path,None)[0],404)

    def test_edits_are_session_scoped_and_never_provide_frames(self):
        body={'id':self.key,'location':1,'action':'add','name':'West'}
        self.assertEqual(self.send('/edit',body)[0],200)
        for changes in [{'location':2},{'id':self.key+1},{'id':True},{'action':'mouse'}]:
            self.assertEqual(self.send('/edit',{**body,**changes})[0],400)
        self.assertEqual(list(self.station.active.commands),[('add','West')])
        self.assertIn('demoScene',json.loads(self.send('/state',None)[1]))
        self.assertNotIn('demoScene',json.loads(self.send('/state?location=2',None)[1]))
        self.assertEqual(self.send('/preview',None)[0],404)
        self.server.demo_only=True
        self.assertEqual(self.send('/locations',{'name':'Hidden','camera':3})[0],400)
        self.station.stop(self.key)
        self.station.run_pending(None)
        self.assertEqual(self.send('/start',{'id':2})[0],400)
        self.assertFalse(self.station.active)

    def test_simulated_management_http(self):
        fleet=self.server.station=Fleet(':memory:')
        self.addCleanup(fleet.close)
        self.assertEqual(self.send('/locations',{'name':'Fail','camera':4})[0],404)
        self.assertEqual(self.send('/start',{'id':1})[0],200)
        self.assertEqual(self.send('/start',{'id':3})[0],200)
        def get(i):
            return json.loads(self.send('/state?location='+str(i),None)[1])
        first=get(1)['active']
        third=get(3)['active']
        self.assertNotEqual(first['id'],third['id'])
        self.assertEqual(self.send('/link',{'location':3,'connected':False})[0],200)
        self.assertEqual(get(3)['active']['status'],'Offline')
        self.assertEqual(self.send('/stop',{'location':3,'id':third['id']})[0],400)
        self.assertEqual(self.send('/link',{'location':4,'connected':True})[0],200)
        self.assertEqual(self.send('/stop',{'location':3,'id':third['id']})[0],200)
        self.assertEqual(get(3)['history'][0]['result'],'Stopped')
        self.assertEqual(get(1)['active']['id'],first['id'])

    def test_agreement_summaries_only(self):
        from pathlib import Path
        cfg=json.loads(Path('benchmark/agreement-example.json').read_text())
        for i,feed in enumerate(cfg['feeds']):
            feed['source']=i
        fleet=self.server.station=Fleet(':memory:',cfg)
        self.addCleanup(fleet.close)
        pair=fleet.pairs[0]
        pair.begin(1,100)
        for cam in pair.ids:
            floor=fleet.floors[cam]
            x,y=floor.reverse(25,70)
            pair.add(cam,101,[(True,x/720,y/540)],101)
            pair.add(cam,102,[],102)
        pair.advance(102)
        status,data=self.send('/state?location=601',None)
        self.assertEqual(status,200)
        state=json.loads(data)
        self.assertEqual(state['agreement'][0]['enter']['paired'],1)
        self.assertEqual(state['agreement'][0]['policy'],'guarded')
        self.assertIn('recovered',state['agreement'][0])
        self.assertNotIn('samples',data.decode())
        self.assertNotIn('verifying',data.decode())
        self.assertTrue(state['locations'][0]['calibrated'])
        self.assertNotIn('boundary_cm',data.decode())
        self.assertNotIn('"source"',data.decode())
        self.assertNotIn('"image"',data.decode())
        pair.key=None

    def test_report_and_schedule_on_demo_session(self):
        status,raw=self.send('/report',dict(location=1,format='json',period=0))
        self.assertEqual(status,200)
        rows=json.loads(json.loads(raw)['id']['content'])['rows']
        self.assertEqual(rows[0]['type'],'sample_camera')
        self.server.demo_only=True
        self.assertEqual(self.send('/report',dict(location=0,format='json',period=0))[0],400)
        self.assertEqual(self.send('/state?location=2',None)[0],400)
        msg=dict(location=1,days=[['09:00','19:00']]*7)
        self.assertEqual(self.send('/schedule',{**msg,'action':'save'})[0],200)
        self.assertEqual(self.send('/schedule',{**msg,'action':'enable'})[0],400)
        self.station.stop(self.key)
        self.station.run_pending(None)
        self.assertEqual(self.send('/schedule',{**msg,'action':'enable'})[0],200)
        self.assertEqual(self.send('/start',dict(id=1))[0],400)
        self.assertTrue(json.loads(self.send('/state',None)[1])['schedule']['enabled'])
        self.assertEqual(self.send('/schedule',dict(location=1,action='disable'))[0],200)
        self.assertFalse(self.station.active)

    def test_inactive_alignment_rejects_phantom_feeds(self):
        from dashboard import booth_profiles
        f=self.server.booths=Fleet(':memory:',booth_profiles(),True)
        self.addCleanup(f.close)
        mode={'X-Station-Mode':'booths'}
        state=json.loads(self.send('/state',None,mode)[1])
        rev=state['alignment']['revision']
        self.assertEqual(self.send('/alignment',dict(action='begin',revision=rev,ids=[1,2]),mode)[0],400)
        self.assertIsNone(f.alignment.draft)
        self.assertFalse(f.running)

    def test_quality_settings_and_no_synthetic_device(self):
        self.assertIsNone(json.loads(self.send('/state',None)[1])['quality'])
        q=dict(location=2,capture='4k',analysis='detail')
        self.assertEqual(self.send('/quality',q)[0],200)
        data=json.loads(self.send('/state?location=2',None)[1])
        self.assertEqual(data['quality'],dict(capture='4k',analysis='detail',device=True,actual=None))
        self.assertEqual(self.station.active.profile['id'],1)
        self.assertEqual(self.send('/quality',dict(q,location=1))[0],400)
        self.server.demo_only=True
        self.assertEqual(self.send('/quality',q)[0],400)
