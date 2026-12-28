"""A camera moved while it was off must be noticed at its next start."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from unittest.mock import Mock, patch

import cv2 as cv
import numpy as np

from dashboard import booth_profiles
from devices import CameraMap
from fleet import Fleet
from health import Processing
from viewcheck import details, pack, shift, unpack

OPTIONS=dict(analysis='standard')


def scene(seed=3,size=(960,540)):
    """A static booth with shelves, prints and lettering all over the view."""
    rng=np.random.default_rng(seed)
    w,h=size
    view=np.full((h,w,3),190,np.uint8)
    for _ in range(170):
        x,y=int(rng.integers(0,w-60)),int(rng.integers(0,h-50))
        a,b=int(rng.integers(12,75)),int(rng.integers(10,60))
        cv.rectangle(view,(x,y),(x+a,y+b),tuple(int(c) for c in rng.integers(0,255,3)),-1)
    for k in range(40):
        cv.putText(view,'Stand '+str(k*37),(int(rng.integers(0,w-90)),int(rng.integers(20,h))),
                   cv.FONT_HERSHEY_SIMPLEX,.6,(20,20,20),2)
    return view


def move(view,x=0,y=0):
    h,w=view.shape[:2]
    return cv.warpAffine(view,np.float32([[1,0,x],[0,1,y]]),(w,h),borderMode=cv.BORDER_REPLICATE)


def saved(view):
    return pack((view.shape[1],view.shape[0]),0,*details(view,[]))


class Compare(unittest.TestCase):
    def measure(self,before,after):
        found=details(after,[])
        return shift(unpack(json.loads(json.dumps(saved(before)))),found,(after.shape[1],after.shape[0])) if found else None

    def test_same_view_in_other_light_and_with_people_in_front(self):
        view=scene()
        dark=np.clip(view*.6,0,255).astype(np.uint8)
        busy=view.copy()
        for x in (100,420,700):
            busy[150:520,x:x+110]=(40,60,120)
        for now in (view,dark,busy,move(view,4,3)):
            self.assertLess(self.measure(view,now),14)

    def test_moved_view(self):
        view=scene()
        for x,y in ((22,0),(-60,20),(0,45),(180,10)):
            self.assertGreater(self.measure(view,move(view,x,y)),14)

    def test_a_different_place_or_a_dark_room_is_unknown_and_not_moved(self):
        view=scene()
        for now in (scene(77),scene(12),np.zeros_like(view),np.full_like(view,120)):
            self.assertIsNone(self.measure(view,now))

    def test_unreadable_saved_views_are_refused(self):
        good=saved(scene())
        for bad in ({},None,{**good,'desc':'x'},{**good,'points':good['points'][:-1]},{**good,'size':[960]}):
            with self.assertRaises(ValueError):
                unpack(bad)


class Worker(unittest.TestCase):
    def run_for(self,p,view,start,seconds):
        for t in range(1000+start,1000+start+seconds,3):
            p.movement(t,view,[])

    def test_first_view_is_saved_once_and_then_only_when_renewed(self):
        p=Processing(OPTIONS)
        self.run_for(p,scene(),0,3)
        first,p.fresh=p.fresh,None
        self.assertTrue(first)
        self.run_for(p,scene(),3,30)
        self.assertIsNone(p.fresh)
        self.run_for(p,move(scene(),60),40,9)
        self.assertTrue(p.moved)
        p.renew()
        self.run_for(p,move(scene(),60),50,6)
        self.assertFalse(p.moved)
        self.assertNotEqual(p.fresh['points'],first['points'])

    def test_a_restart_finds_out_whether_the_camera_moved_while_off(self):
        view=saved(scene())
        p=Processing(dict(OPTIONS,view=view))
        self.assertEqual(p.view,'checking')
        self.run_for(p,scene(),0,3)
        self.assertEqual((p.view,p.moved,p.fresh),('same',False,None))
        p=Processing(dict(OPTIONS,view=view))
        self.run_for(p,move(scene(),40,10),0,6)
        self.assertEqual((p.view,p.moved,p.fresh),('moved',True,None))

    def test_an_unknown_answer_keeps_being_asked(self):
        p=Processing(dict(OPTIONS,view=saved(scene())))
        self.run_for(p,np.zeros_like(scene()),0,12)
        self.assertEqual(p.view,'checking')
        self.run_for(p,np.zeros_like(scene()),12,6)
        self.assertEqual((p.view,p.moved),('unsure',False))
        self.run_for(p,scene(),20,3)
        self.assertEqual(p.view,'same')

    def test_a_damaged_record_is_replaced(self):
        p=Processing(dict(OPTIONS,view=dict(size=[1,2])))
        self.run_for(p,scene(),0,3)
        self.assertIsNone(p.view)
        self.assertTrue(p.fresh)


class Store(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory(dir='.')
        self.addCleanup(folder.cleanup)
        self.path=Path(folder.name)/'test.db'
        self.f=self.fleet()
        self.view=saved(scene())

    def fleet(self):
        f=Fleet(self.path,booth_profiles(),True)
        self.addCleanup(f.close)
        f.cameras=CameraMap(f,lambda:[dict(index=0,key='a',name='Virtual')])
        return f

    def test_a_camera_that_is_not_set_up_can_be_aimed_freely(self):
        v=self.f.views
        v.receive(1,self.view)
        self.assertIsNone(v.expected(1))
        v.redrawn(1)
        self.assertNotIn(1,v.saved)
        v.receive(1,self.view)
        self.assertEqual(v.expected(1),self.view)
        self.assertEqual(self.fleet().views.expected(1),self.view)
        # A lens correction changes where everything appears.
        self.assertIsNone(v.expected(1,.1))

    def test_a_match_decides_and_drawing_on_it_does_not_renew(self):
        v=self.f.views
        self.f.alignment.links[1]=Mock(layout=dict(ids=[1,2]))
        v.receive(1,self.view)
        v.redrawn(1)
        self.assertEqual(v.expected(1),self.view)

    def test_reports_from_before_a_renewal_are_ignored(self):
        messages=[]
        pipe=Mock()
        pipe.poll.side_effect=lambda *_:bool(messages)
        pipe.recv.side_effect=lambda:messages.pop(0)
        f=self.f
        with patch('fleet.mp.get_context') as ctx:
            ctx.return_value.Pipe.side_effect=lambda *a,**k:(pipe,Mock())
            ctx.return_value.Process.return_value.is_alive.return_value=False
            f.cameras.for_start(1)
            f.start(1)
            def report(**kw):
                messages.append(('quality',dict(fps=30,moved=False,view=None,renewed=0)|kw))
                f.tick()
                return f.booth.moved(1)
            with self.assertRaisesRegex(ValueError,'Start this camera'):
                f.health.save(dict(action='accept-view',camera=2))
            self.assertTrue(report(moved=True,view='moved'))
            f.health.save(dict(action='accept-view',camera=1))
            self.assertFalse(f.booth.moved(1))
            self.assertFalse(report(moved=True,view='moved'))
            messages.append(('view',self.view))
            self.assertFalse(report(renewed=1))
            self.assertEqual(f.views.saved[1],self.view)
            self.assertTrue(report(renewed=1,moved=True))
            # The restarted worker compared the views itself, so its answer settles it.
            f.running[1]['shifted']=True
            f.health.shifted.add(1)
            self.assertTrue(report(renewed=1,view='checking'))
            self.assertFalse(report(renewed=1,view='same'))
            self.assertFalse(f.health.shifted)

    def test_crossings_wait_for_the_answer(self):
        self.f.running[1]=dict(id=1,process=None,stop=None,quality=dict(view='checking'))
        self.assertTrue(self.f.booth.checking(1))
        self.f.running[1]['quality']=dict(view='unsure')
        self.assertFalse(self.f.booth.checking(1))
        self.f.running.clear()


if __name__=='__main__':
    unittest.main()
