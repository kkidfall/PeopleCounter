"""The computer stays awake only while something needs it. No real power request is made."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock,patch

from awake import RETRY,Awake
from dashboard import Runtime,booth_profiles
from fleet import Fleet


class Requests(TestCase):
    def test_held_once_and_released_once(self):
        backend=Mock()
        backend.hold.return_value=True
        a=Awake(lambda:backend)
        for needed in (False,True,True,True):
            a.update(needed)
        self.assertIs(a.state,True)
        a.update(False)
        a.update(False)
        self.assertIsNone(a.state)
        self.assertEqual((backend.hold.call_count,backend.release.call_count),(1,1))

    def test_a_refusal_is_reported_and_tried_again_later(self):
        now=[0.]
        backend=Mock()
        backend.hold.side_effect=[False,OSError('policy'),True]
        a=Awake(lambda:backend,lambda:now[0])
        for expected in (False,False,True):
            a.update(True)
            a.update(True)
            self.assertIs(a.state,expected)
            now[0]+=RETRY
        self.assertEqual(backend.hold.call_count,3)

    def test_a_system_without_support_says_so(self):
        a=Awake(lambda:None)
        a.update(True)
        self.assertIs(a.state,False)

    def test_windows_request_keeps_the_system_but_not_the_screen_awake(self):
        import awake
        kernel=Mock()
        kernel.SetThreadExecutionState.return_value=0x80000000
        with patch.object(awake.sys,'platform','win32'),patch.object(awake.ct,'WinDLL',lambda name:kernel,create=True):
            a=Awake()
            a.update(True)
            a.update(False)
        self.assertEqual([c.args[0] for c in kernel.SetThreadExecutionState.call_args_list],[0x80000001,0x80000000])


class Needed(TestCase):
    def setUp(self):
        self.r=Runtime()
        self.f=Fleet(':memory:',booth_profiles(),True)
        self.addCleanup(self.f.close)
        self.r.station=None
        self.r.booths=self.f

    def test_cameras_retries_and_schedules_need_it(self):
        self.assertFalse(self.r.busy())
        self.f.running[1]={}
        self.assertTrue(self.r.busy())
        self.f.running.clear()
        self.f.health.pending[1]=(1.,1,'usb')
        self.assertTrue(self.r.busy())
        self.f.health.pending.clear()
        with patch.object(type(self.f.daily),'armed',True):
            self.assertTrue(self.r.busy())
        with patch.object(self.f.schedule,'armed',{1}):
            self.assertTrue(self.r.busy())
        self.assertFalse(self.r.busy())

    def test_single_camera_counts_but_the_demo_does_not(self):
        self.r.booths=None
        for camera,expected in ((0,True),(None,False)):
            self.r.station=SimpleNamespace(schedule=SimpleNamespace(armed=set()),
                                           active=SimpleNamespace(profile=dict(camera=camera)))
            self.assertEqual(self.r.busy(),expected)
