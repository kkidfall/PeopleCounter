"""No drivers, frames or physical devices required."""
import io
from pathlib import Path
from queue import Queue
import struct
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from app import capture
from dashboard import booth_profiles
from devices import CameraMap, inventory
from fleet import Fleet
from monitor import PipeDisplay


class CameraTests(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(key=k, name=name, index=i) for i,(k,name) in enumerate(
            [('builtin','Integrated'),('left','USB 4K'),('right','USB 4K')])]
        self.fleet = self.new_fleet(':memory:')

    def new_fleet(self, file):
        f = Fleet(file, booth_profiles(), True, expandable=True)
        self.addCleanup(f.close)
        f.cameras = CameraMap(f, lambda: self.rows)
        f.start = Mock(side_effect=f.cameras.for_start)
        return f

    def test_driver_identifiers_are_private_and_duplicates_rejected(self):
        rows = [(0,'  USB  4K ','secretA'),(2,'USB 4K','secretB')]
        with patch('devices.sys.platform','win32'), patch('devices._windows',return_value=rows):
            devices = inventory()
            self.assertNotIn('secret',str(devices))
            self.assertEqual([d['name'] for d in devices],['USB 4K']*2)
            self.assertNotEqual(devices[0]['key'],devices[1]['key'])
            rows.append((3,'Other','secretA'))
            with self.assertRaises(ValueError):
                inventory()

    def test_batch_and_device_reorder_survive_restart(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        file = Path(tmp.name)/'counts.db'
        f = self.new_fleet(file)
        self.assertEqual(f.cameras.start_selected(['right','left','builtin']),
                         {'started':[3,2,1], 'errors':[]})
        f.rename_camera(1,'Desk')
        f.rename_camera(3,'Open C')
        with self.assertRaises(ValueError):
            f.rename_camera(2,'open c')
        f.close()
        self.rows[0]['index'], self.rows[2]['index'] = 2,0
        other = self.new_fleet(file)
        self.assertEqual(other.feeds[1]['name'],'Desk')
        self.assertEqual(other.feeds[3]['name'],'Open C')
        self.assertEqual(other.cameras.for_start(3)['index'],0)
        self.assertEqual(other.cameras.for_start(1)['index'],2)
        self.rows.pop()
        with self.assertRaisesRegex(ValueError,'disconnected'):
            other.cameras.for_start(3)
        self.rows.append(dict(key='replacement',index=0,name='USB 4K'))
        self.assertIsNone(other.cameras.describe(self.rows)[-1]['profile'])
        self.assertEqual(other.cameras.start_selected(['replacement'])['started'],[4])

    def test_stale_pick_rejected_before_start(self):
        for keys in ([], 'left', ['left','left'], ['builtin',{}], ['builtin','gone']):
            with self.assertRaises(ValueError):
                self.fleet.cameras.start_selected(keys)
        self.fleet.start.assert_not_called()
        with self.assertRaises(ValueError):
            self.fleet.cameras.for_start(1,'right')

    def test_selecting_a_new_profile_binds_hardware_immediately(self):
        cameras = self.fleet.cameras
        with self.assertRaises(ValueError):
            cameras.add_selected('Wrong','builtin')
        self.assertEqual(cameras.add_selected('Open A','right'),3)
        self.rows[2]['index'] = 8
        self.assertEqual(cameras.for_start(3)['index'],8)
        with self.assertRaises(ValueError):
            cameras.add_selected('Other','right')

    def test_one_start_fails_independently(self):
        self.fleet.start.side_effect = [ValueError('busy'), 9, 10]
        result = self.fleet.cameras.start_selected(['builtin','left','right'])
        self.assertEqual(result['started'],[2,3])
        self.assertIn('busy',result['errors'][0])

    def test_backend_checked_again_after_open(self):
        cv = Mock()
        data = SimpleNamespace(stream=None,device_key='left',camera=0)
        with patch('sys.platform','win32'),patch('devices.resolve',side_effect=[{'index':2},{'index':1}]):
            capture(cv,data,Queue(),threading.Event())
        cv.VideoCapture.assert_called_once_with(2,cv.CAP_DSHOW)
        cv.VideoCapture.return_value.read.assert_not_called()
        cv.VideoCapture.return_value.release.assert_called_once()

    def test_private_duplex_channel(self):
        stream = io.BytesIO(b'[1,4,"key",112]\n[1,4,"mouse",0,1,2,3]\n[1,4,"mouse",0,1,.2,.5]\n[3,5,"mouse",0,1,0.2,0.5]\n')
        written = threading.Event()
        sink = io.BytesIO()
        sink.flush = written.set
        display = PipeDisplay(stream,sink)
        self.addCleanup(display.close)
        actions = []
        display.read(lambda *args:actions.append(args))
        self.assertEqual(actions,[(1,4,('key',112)),(3,5,('mouse',[0,1,.2,.5]))])
        display.push(2,3,b'data',['A'])
        self.assertTrue(written.wait(2))
        self.assertEqual(sink.getvalue(),struct.pack('!IQII',2,3,4,5)+b'["A"]data')
