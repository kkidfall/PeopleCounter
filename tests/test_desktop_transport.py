"""No listener or driver required to exercise the private Windows engine API."""
import io
import json
import struct
import unittest
from unittest.mock import Mock, patch

import dashboard
from desktop import entry
from devices import CameraMap
from fleet import Fleet
from monitor import PipeDisplay
from station import Station


class DesktopChannel(unittest.TestCase):
    def setUp(self):
        server=self.server=dashboard.Runtime()
        server.desktop=server.native=server.electron=True
        server.station=Station(':memory:')
        self.addCleanup(server.station.db.close)
        f=server.booths=Fleet(':memory:',dashboard.booth_profiles(),True,expandable=True)
        self.addCleanup(f.close)
        rows=[dict(name=name,key=str(i),index=i) for i,name in enumerate(('Integrated','USB 4K','USB 4K'))]
        f.cameras=CameraMap(f,lambda:rows)
        f.start=Mock(side_effect=f.cameras.for_start)

    def command(self,path,body=None,mode='booths'):
        return self.server.pipe_request(dict(mode=mode,path=path,body=body))

    def test_window_selection_and_readiness(self):
        self.assertFalse(hasattr(self.server,'socket'))
        state=self.command('/state')['data']
        self.assertTrue(state['embedded'] and state['devicePicker'] and state['native'])
        self.assertEqual(len(state['locations']),2)
        self.assertEqual(len(self.command('/devices')['data']['devices']),3)
        result=self.command('/start-selected',{'keys':['0','1','2']})
        self.assertEqual(result['data']['id']['started'],[1,2,3])
        self.assertEqual(len(self.command('/state')['data']['locations']),3)
        self.assertEqual(self.server.booths.start.call_count,3)
        self.assertEqual(self.command('/start-selected',{'keys':['2']},'single')['status'],404)

    def test_command_validation_no_content_or_frame_endpoints(self):
        for path in ['/', '/panel.js','/panel.css','//other','http://127.0.0.1:8766/','/frame','/feed','/../secret']:
            self.assertNotEqual(self.command(path)['status'],200)
        self.assertEqual(self.command('/state',mode='other')['status'],400)
        self.assertEqual(self.command('/stop',[])['status'],400)
        self.assertEqual(self.command('/start',{'id':1,'name':'x'*1025})['status'],400)
        self.assertEqual(self.command('/start',{'id':1})['status'],400)
        self.server.booths.start.assert_not_called()

    def test_window_command_sequence(self):
        queries=[dict(seq=i+1,mode='booths',path=path,body=body) for i,(path,body) in enumerate([
            ('/state',None),('/devices',None),('/quit',dict(confirm='quit'))])]
        raw=b''.join(json.dumps(q).encode()+b'\n' for q in queries)
        sink=io.BytesIO()
        display=PipeDisplay(io.BytesIO(raw),sink)
        self.addCleanup(display.close)
        display.read(self.server.window_command,self.server.pipe_request)
        sink.seek(0)
        for seq in (1,2,3):
            slot,run,size,extra=struct.unpack('!IQII',sink.read(20))
            self.assertEqual((slot,run,extra),(0xffffffff,seq,0))
            self.assertEqual(json.loads(sink.read(size))['status'],200)
        self.assertTrue(self.server.closing.is_set())
        self.assertEqual(sink.read(),b'')

    def test_existing_database_in_use_blocks_legacy_overlap(self):
        import ctypes
        from pathlib import Path
        api=Mock()
        api.CreateFileW.side_effect=[123,ctypes.c_void_p(-1).value]
        with patch.object(ctypes,'WinDLL',create=True,return_value=api), \
             patch.object(ctypes,'get_last_error',create=True,return_value=32):
            with self.assertRaises(SystemExit) as exc:
                entry.check_data_available(Path('example'))
            self.assertEqual(exc.exception.code,49)
        api.CloseHandle.assert_called_once_with(123)
