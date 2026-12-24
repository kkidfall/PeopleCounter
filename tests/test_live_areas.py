"""Active camera readiness, per-view area routing and optional local corner refinement."""
from collections import deque
from unittest import TestCase
from unittest.mock import Mock
from app import Panel
from dashboard import booth_profiles
from devices import CameraMap
from fleet import Fleet


class LiveAreas(TestCase):
    def setUp(self):
        config=booth_profiles()
        config['feeds']+=[dict(config['feeds'][0],id=n,source=n-1,name=f'Booth camera {n}') for n in (3,4)]
        f=self.f=Fleet(':memory:',config,True,clock=lambda:100)
        self.addCleanup(f.close)
        f.display=Mock()
        f.cameras=CameraMap(f,lambda:[])
        for i in (1,4):
            f.cameras.bind(i,dict(key='test'+str(i),name='Same model'))
            key=f.db.execute('INSERT INTO runs(location,started) VALUES(?,?)',(i,100)).lastrowid
            f.running[i]=dict(id=key,dims=(960,540),drawing=None,commands=deque(),stop=None,
                              last=100,process=None)
        self.a=f.alignment

    def begin(self,**kw):
        self.a.apply(dict(action='begin',ids=[1,4],revision=self.a.revision,**kw))

    def test_nonconsecutive_pair_and_camera_specific_controls(self):
        f=self.f
        info=f.state(1)
        self.assertEqual(info['alignment']['choices'],[1,4])
        self.assertEqual([p['id'] for p in info['locations'] if p.get('editable')],[1,4])
        self.assertEqual(info['locations'][3]['deviceName'],'Same model')
        f.edit_spot(4,2,('add','Display table'))
        self.assertEqual(list(f.running[4]['commands']),[('add','Display table')])
        self.assertFalse(f.running[1]['commands'])
        with self.assertRaises(ValueError):f.edit_spot(4,1,('primary',None))
        f.running[4]['drawing']='Display table'
        self.assertEqual(f.state(1)['locations'][3]['drawing'],'Display table')
        self.assertEqual(self.a.state()['choices'],[1])
        with self.assertRaises(ValueError):self.begin()

    def test_starting_stale_stopping_and_restarted(self):
        job=self.f.running[4]
        for key,value in [('dims',None),('last',None),('last',90),('stop',99)]:
            with self.subTest(key=key):
                old=job[key]
                job[key]=value
                self.assertEqual(self.a.state()['choices'],[1])
                with self.assertRaises(ValueError):self.begin()
                job[key]=old
        with self.assertRaises(ValueError):self.begin(runs=[1,4])
        with self.assertRaises(ValueError):self.begin(assist='yes')
        self.begin(runs=[1,2],assist=True)
        self.assertTrue(self.a.state()['draft']['assist'])
        self.assertEqual(job['commands'][0],('mark-assisted',self.a.revision))
        with self.assertRaises(ValueError):self.f.edit_spot(4,2,('primary',None))

    def test_snap_ambiguity_radius_and_undo(self):
        panel=Panel(Mock(EVENT_LBUTTONDOWN=1,EVENT_LBUTTONUP=4),960,540)
        panel.command(('mark-assisted','rev'))
        panel.features=[(100,100),(120,140)]
        self.assertEqual(panel.snap((109,100)),(100,100))
        self.assertEqual(panel.snap((110,100)),(110,100))
        panel.features.append((109,100))
        self.assertEqual(panel.snap((104,100)),(104,100))
        panel.command(('mouse',[101/959,100/539]*2))
        self.assertEqual(panel.marks,[(100,100)])
        panel.command(('unmark','rev'))
        self.assertFalse(panel.marks)
        panel.command(('mark','manual'))
        panel.command(('mouse',[101/959,100/539]*2))
        self.assertEqual(panel.marks,[(101,100)])
        self.assertFalse(panel.features)

    def test_synthetic_floor_and_obstructed_corner(self):
        import cv2 as cv
        import numpy as np
        image=np.zeros((540,960,3),np.uint8)
        cv.rectangle(image,(120,70),(600,440),(240,240,240),-1)
        panel=Panel(cv,960,540)
        panel.command(('mark-assisted','rev'))
        panel.floor_features(image,[])
        self.assertEqual(panel.snap((125,72)),(120,70))
        panel.floor_features(image,[(90,25,150,150)])
        self.assertEqual(panel.snap((125,72)),(125,72))
        self.assertEqual(panel.snap((594,438)),(600,440))
