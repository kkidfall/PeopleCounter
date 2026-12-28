"""Unexpected errors leave a local record and do not stop every camera.

No device enumeration or capture. Workers and the monotonic clock are test doubles.
"""
import sqlite3
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock,Mock,patch

import faults
from dashboard import Runtime,booth_profiles
from fleet import Fleet


def fail(error=RuntimeError('unexpected')):
    try:
        raise error
    except Exception:
        return faults.record('test step')


class Log(TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.addCleanup(faults.stop)
        faults.stop()
        self.path=faults.start(self.folder.name)

    def test_entry_has_step_error_and_traceback_only(self):
        self.assertTrue(fail(ValueError('Non-monotone totals')))
        text=self.path.read_text(encoding='utf-8')
        self.assertIn('test step  ValueError: Non-monotone totals',text)
        self.assertIn('test_faults.py',text)
        self.assertIn('in fail',text)
        self.assertEqual(faults.recent[-1]['where'],'test step')

    def test_repeats_are_counted_not_written(self):
        now=[0.]
        def again():
            try:
                raise KeyError('same')
            except KeyError:
                return faults.record('loop',clock=lambda:now[0])
        self.assertTrue(again())
        size=self.path.stat().st_size
        for _ in range(500):
            now[0]+=.035
            self.assertFalse(again())
        self.assertEqual(self.path.stat().st_size,size)
        now[0]+=faults.REPEAT
        self.assertTrue(again())
        self.assertIn('(and 500 more since the last entry)',self.path.read_text(encoding='utf-8'))

    def test_long_messages_are_cut_and_the_file_is_bounded(self):
        self.assertTrue(fail(ValueError('x'*5000)))
        self.assertLess(self.path.stat().st_size,2000)
        self.path.write_bytes(b'.'*(faults.LIMIT+1))
        self.assertTrue(fail(OSError('disk')))
        self.assertLess(self.path.stat().st_size,2000)
        self.assertEqual(self.path.with_name('engine.log.1').stat().st_size,faults.LIMIT+1)

    def test_recording_never_raises(self):
        self.assertFalse(faults.record('nothing being handled'))
        faults.start(Path(self.folder.name)/'missing'/'folder')
        self.assertFalse(fail())
        faults.stop()
        self.assertTrue(fail())

    def test_workers_inherit_the_log_through_the_environment(self):
        import os
        self.assertEqual(os.environ[faults.ENV],str(self.path))
        faults.stop()
        self.assertNotIn(faults.ENV,os.environ)


    def test_a_native_crash_leaves_its_code_location(self):
        import subprocess,sys
        root=str(Path(faults.__file__).parent)
        code='import faults,faulthandler\nfaults.trace("camera worker 1")\ndef decode():\n    faulthandler._sigabrt()\ndecode()'
        done=subprocess.run([sys.executable,'-B','-c',code],cwd=root,capture_output=True)
        self.assertNotEqual(done.returncode,0)
        text=self.path.with_name(faults.CRASHES).read_text(encoding='utf-8')
        self.assertIn('started  camera worker 1',text)
        self.assertIn('Fatal Python error: Aborted',text)
        self.assertIn('in decode',text)

    def test_the_crash_file_is_bounded_and_off_without_a_folder(self):
        crashes=self.path.with_name(faults.CRASHES)
        crashes.write_bytes(b'.'*(faults.LIMIT+1))
        faults.start(self.folder.name)
        self.assertFalse(crashes.exists())
        self.assertTrue(crashes.with_name('crash.log.1').exists())
        faults.stop()
        faults.trace('engine')
        self.assertFalse(crashes.exists())

    def test_a_vanished_worker_is_noted_with_its_exit_code(self):
        f=Fleet(':memory:',booth_profiles(),True)
        self.addCleanup(f.close)
        pipe=Mock()
        pipe.poll.return_value=True
        pipe.recv.side_effect=EOFError()
        with patch('fleet.mp.get_context') as ctx:
            ctx.return_value.Pipe.return_value=(pipe,Mock())
            process=ctx.return_value.Process.return_value
            process.is_alive.return_value=False
            process.exitcode=3221225477
            f.start(1)
            f.tick()
        self.assertIn('camera 1  Failed: worker exited · worker exit code 3221225477 (0xc0000005)',
                      self.path.read_text(encoding='utf-8'))


class Guarded(TestCase):
    def setUp(self):
        self.addCleanup(faults.stop)
        faults.stop()

    def test_isolated_error_continues_and_persistent_error_stops(self):
        now=[0.]
        guard=faults.Guard(lambda:now[0],patience=10)
        broken=Mock(side_effect=RuntimeError('step'))
        self.assertFalse(guard.run('step',broken))
        now[0]=9
        self.assertFalse(guard.run('step',broken))
        self.assertTrue(guard.run('step',Mock()))
        now[0]=30
        self.assertFalse(guard.run('step',broken))
        now[0]=39.9
        self.assertFalse(guard.run('step',broken))
        now[0]=40
        with self.assertRaises(RuntimeError):
            guard.run('step',broken)

    def test_interrupts_are_not_swallowed(self):
        with self.assertRaises(KeyboardInterrupt):
            faults.Guard().run('step',Mock(side_effect=KeyboardInterrupt()))


class Engine(TestCase):
    def setUp(self):
        self.addCleanup(faults.stop)
        faults.stop()
        self.now=100.
        self.f=Fleet(':memory:',booth_profiles(),True,clock=lambda:self.now)
        self.addCleanup(self.f.close)

    def pipes(self,*parents):
        ctx=patch('fleet.mp.get_context').start()
        self.addCleanup(patch.stopall)
        ctx.return_value.Pipe.side_effect=[(p,Mock()) for p in parents]
        ctx.return_value.Process.return_value.is_alive.return_value=False

    def test_one_failed_step_does_not_stop_the_others(self):
        with patch.object(self.f.venue,'tick',side_effect=sqlite3.OperationalError('database is locked')) as venue, \
                patch.object(self.f.booth,'advance') as booth, patch.object(self.f.health,'tick') as health:
            self.f.tick()
            self.assertEqual((venue.call_count,booth.call_count,health.call_count),(1,1,1))
            self.assertEqual(faults.recent[-1]['where'],'floor map')
            self.assertIn('database is locked',faults.recent[-1]['error'])
            # The same step failing on every attempt stops the engine as before.
            self.now+=9.9
            self.f.tick()
            self.now+=.1
            with self.assertRaises(sqlite3.OperationalError):
                self.f.tick()
        self.f.tick()

    def test_a_recovered_step_starts_a_fresh_allowance(self):
        with patch.object(self.f.daily,'tick',side_effect=[RuntimeError('once'),None,RuntimeError('later')]):
            self.f.tick()
            self.now+=60
            self.f.tick()
            self.now+=60
            self.f.tick()
        # The third call failed 120 s after the first without stopping the engine.
        self.assertEqual(self.f.guard.since,{'daily startup':220.})

    def test_one_camera_error_leaves_the_other_running(self):
        first,second=Mock(),Mock()
        first.poll.return_value=True
        first.recv.return_value=('frame',self.now,(3,1),None,[])
        second.poll.side_effect=[True,False]
        # Totals can never go down. This used to end the whole engine.
        second.recv.return_value=('frame',self.now,(-1,0),None,[])
        self.pipes(first,second)
        self.f.start(1)
        self.f.start(2)
        self.f.tick()
        self.assertEqual(list(self.f.running),[1])
        self.assertEqual(self.f.state(2)['history'][0]['result'],'Failed: internal error')
        self.assertEqual(self.f.state(1)['active']['entered'],3)
        self.assertEqual(faults.recent[-1]['where'],'camera 2')

    def test_a_camera_is_dropped_even_when_closing_it_fails(self):
        pipe=Mock()
        pipe.poll.return_value=True
        pipe.recv.side_effect=RuntimeError('bad message')
        self.pipes(pipe)
        self.f.start(1)
        process=self.f.running[1]['process']
        process.is_alive.return_value=True
        with patch.object(self.f.venue,'finish',side_effect=sqlite3.OperationalError('disk full')):
            self.f.tick()
        self.assertFalse(self.f.running)
        process.kill.assert_called_once()
        self.assertEqual([row['where'] for row in faults.recent],['camera 1','camera 1 close'])
        self.f.tick()


class Desktop(TestCase):
    def setUp(self):
        self.addCleanup(faults.stop)
        faults.stop()
        self.server=Runtime()
        self.server.station=MagicMock()

    def test_a_failed_window_command_does_not_close_the_app(self):
        with patch.object(self.server,'window_command',side_effect=TypeError('bad command')):
            self.server.safe_command(0,1,('key',13))
        self.assertFalse(self.server.closing.is_set())
        self.assertEqual(faults.recent[-1]['where'],'window command')

    def test_a_failed_desktop_request_gets_an_answer(self):
        with patch('dashboard.DesktopRequest.execute',side_effect=KeyError('state')):
            reply=self.server.pipe_request(dict(path='/state',mode='booths'))
        self.assertEqual(reply['status'],500)
        self.assertFalse(self.server.closing.is_set())

    def test_schedules_that_keep_failing_close_the_app(self):
        self.server.booths=None
        self.server.station.schedule.armed=True
        self.server.station.schedule.tick.side_effect=RuntimeError('schedule')
        clock=iter([0.,5.,10.])
        guard=faults.Guard(lambda:next(clock))
        with patch.object(self.server.closing,'wait',return_value=False), \
                patch.object(faults,'Guard',return_value=guard):
            self.server.scheduler()
        self.assertTrue(self.server.closing.is_set())
        self.assertEqual(self.server.station.schedule.tick.call_count,3)
        self.server.station.active.stop.set.assert_called_once()
