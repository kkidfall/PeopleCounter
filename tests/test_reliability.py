"""No device enumeration or capture. Workers and monotonic clock are test doubles."""
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock,patch

from dashboard import booth_profiles
from devices import CameraMap
from fleet import Fleet
from health import DEFAULT


class Reliability(TestCase):
    def setUp(self):
        self.now=100.
        self.f=Fleet(':memory:',booth_profiles(),True,clock=lambda:self.now)
        self.addCleanup(self.f.close)
        rows=[dict(key=k,name='Identical USB',index=i) for i,k in enumerate(('left','right'))]
        self.f.cameras=CameraMap(self.f,lambda:rows)
        self.f.cameras.for_start(1)
        self.h=self.f.health
        self.h.options[1]=dict(DEFAULT,reconnect=True)
        self.h.lost(1,dict(start=self.now),'Failed: input lost')

    def test_bounded_backoff_on_broken_spawn(self):
        self.assertEqual(self.h.pending[1],(103.,1,'left'))
        with patch('fleet.mp.get_context') as ctx:
            proc=ctx.return_value.Process.return_value
            proc.start.side_effect=OSError('spawn failed')
            parents=[]
            def endpoints():
                pair=Mock(),Mock()
                parents.extend(pair)
                return pair
            ctx.return_value.Pipe.side_effect=endpoints
            for delay in (3,6,12,24,30):
                self.now+=delay
                self.f.tick()
            self.now+=100
            self.f.tick()
            self.assertEqual(proc.start.call_count,5)
            self.assertTrue(all(p.close.called for p in parents))
        self.assertFalse(self.f.running or self.h.pending)
        self.assertTrue(self.h.state(1)['exhausted'])
        self.h.save(dict(action='cancel-retry',camera=1))
        self.assertFalse(self.h.state(1)['exhausted'])

    def test_cancel_on_device_or_schedule_change(self):
        with patch.object(self.f,'start') as start:
            self.now+=5
            self.f.cameras.bound[1]=('changed','Identical USB')
            self.h.tick()
            self.assertFalse(self.h.pending)
            self.h.lost(1,dict(start=self.now),'Failed: input lost')
            self.now+=5
            with patch.object(type(self.f.daily),'armed',True):
                self.h.tick()
            self.assertFalse(self.h.pending)
            start.assert_not_called()

    def test_busy_camera_cannot_starve_others_or_timeout(self):
        first,second=Mock(),Mock()
        first.poll.return_value=True
        first.recv.return_value=('preview',b'mock',[])
        second.poll.return_value=True
        second.recv.side_effect=EOFError()
        with patch('fleet.mp.get_context') as ctx:
            ctx.return_value.Pipe.side_effect=[(first,Mock()),(second,Mock())]
            ctx.return_value.Process.return_value.is_alive.return_value=False
            self.f.start(1)
            self.f.start(2)
            self.f.tick()
            self.assertEqual(first.recv.call_count,64)
            self.assertEqual(list(self.f.running),[1])
            self.assertEqual(self.f.state(2)['history'][0]['result'],'Failed: worker exited')
            self.f.running[1]['stop']=self.now
            self.now+=4
            self.f.tick()
            self.assertFalse(self.f.running)
            # Only the lost camera comes back. The one stopped by hand stays off.
            self.assertEqual(list(self.h.pending),[2])
            self.assertEqual(self.f.state(1)['history'][0]['result'],'Stopped: forced')


class RetryDefault(TestCase):
    def fleet(self,path=':memory:'):
        f=Fleet(path,booth_profiles(),True,clock=lambda:100.)
        self.addCleanup(f.close)
        f.cameras=CameraMap(f,lambda:[dict(key='left',name='USB',index=0)])
        return f

    def test_on_unless_someone_turned_it_off(self):
        import json
        with TemporaryDirectory() as folder:
            path=folder+'/booth.db'
            f=self.fleet(path)
            self.assertTrue(f.health.state(1)['options']['reconnect'])
            # Saved by an earlier version, where off was only the default.
            old=dict(processor='CPU',adaptive=False,lens=0,reconnect=False,tracker='profile',focus=None)
            with f.db as db:
                db.execute('INSERT INTO processing VALUES(1,?)',(json.dumps(old),))
            f=self.fleet(path)
            self.assertTrue(f.health.state(1)['options']['reconnect'])
            # A daily approval covers this row, so it must read back unchanged.
            self.assertEqual(f.health.options[1],old)
            f.health.save(dict(old,camera=1))
            f.cameras.for_start(1)
            for g in (f,self.fleet(path)):
                self.assertFalse(g.health.state(1)['options']['reconnect'])
                self.assertIn(1,g.cameras.bound)
                g.health.lost(1,dict(start=100.),'Failed: input lost')
                self.assertFalse(g.health.pending)

    def test_files_and_streams_can_still_be_saved(self):
        cfg=booth_profiles()
        cfg['feeds'][0]['source']='rtsp://camera.invalid/live'
        f=Fleet(':memory:',cfg,True)
        self.addCleanup(f.close)
        f.cameras=CameraMap(f,lambda:[])
        shown=f.health.state(1)['options']
        self.assertFalse(shown['reconnect'])
        f.health.save(dict(shown,camera=1))

    def test_an_automatic_restart_keeps_the_moved_warning(self):
        f=self.fleet()
        f.cameras.for_start(1)
        now=[100.]
        f.clock=lambda:now[0]
        pipe=Mock()
        pipe.poll.side_effect=lambda *_:bool(messages)
        pipe.recv.side_effect=lambda:messages.pop(0)
        messages=[]
        with patch('fleet.mp.get_context') as ctx:
            ctx.return_value.Pipe.side_effect=lambda *a,**k:(pipe,Mock())
            ctx.return_value.Process.return_value.is_alive.return_value=False
            f.health.lost(1,dict(start=now[0],quality=dict(moved=True)),'Failed: input lost')
            now[0]+=4
            f.health.tick()
            messages.append(('quality',dict(fps=30,moved=False)))
            f.tick()
            self.assertTrue(f.running[1]['quality']['moved'])
            self.assertTrue(f.booth.moved(1))
            f._finish(1,'Stopped')
            f.start(1)
            messages.append(('quality',dict(fps=30,moved=False)))
            f.tick()
            self.assertFalse(f.booth.moved(1))
