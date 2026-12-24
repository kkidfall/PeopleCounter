"""No camera access. Fixture names are deliberately identical across devices."""
import json
import os
from pathlib import Path
from queue import Queue
import sys
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

import app
import dashboard
import devices
from windows_devices import discover

BASE=Path(__file__).resolve().parents[1]
GUID1='{65e8773d-8f56-11d0-a3b9-00a0c9223196}'
GUID2='{e5323777-f976-4f5b-9b55-b94699c46e44}'


def path(token,guid=GUID1):
    return '\\\\?\\usb#vid_1234&pid_5678&mi_00#private-'+token+'#'+guid+'\\global'


class WindowsDesktop(unittest.TestCase):
    def test_two_identical_usb_and_one_mf_only(self):
        direct=[(i,'USB Video Device',path(k)) for i,k in enumerate(['one','two'])]
        mf=[(i,'Integrated webcam' if not i else 'USB Video Device',path(k,GUID2).upper())
            for i,k in enumerate(['builtin','two','one'])]
        system=[(path(k,GUID2),'USB Video Device','Vendor 4K Model 200','Vendor') for k in ['one','two']]
        result=discover(lambda:direct,lambda:mf,lambda:system)
        with patch.object(sys,'platform','win32'),patch('devices._windows',return_value=result):
            cams=devices.inventory()
        self.assertEqual(len(cams),3)
        self.assertEqual(len(set(d['key'] for d in cams)),3)
        self.assertEqual([d['name'] for d in cams],['Vendor 4K Model 200']*2+['Integrated webcam'])
        self.assertEqual([d['backend'] for d in cams],['dshow','dshow','msmf'])
        self.assertEqual([d['index'] for d in cams],[0,1,2])
        self.assertEqual([d['captureIndex'] for d in cams],[0,1,0])
        self.assertIn('USB 1234:5678',cams[1]['modelInfo'])
        self.assertNotIn('private-',json.dumps([cams,cams.report]))
        self.assertEqual(cams.report['unavailable'],[])
        self.assertEqual([c['count'] for c in cams.report['checks']],[2,3,2])

    def test_driver_failure_and_os_only_camera_explained(self):
        result=discover(Mock(side_effect=OSError('no device service')),
                        lambda:[(1,'One',path('one'))],
                        lambda:[(path('two'),'Missing capture source','Bus model','')])
        self.assertEqual(len(result),1)
        self.assertIsNone(result.report['checks'][0]['count'])
        self.assertIn('Bus model',result.report['unavailable'][0])
        self.assertNotIn('private-',str(result.report))

    def test_backend_and_real_driver_index_rechecked_before_read(self):
        cv=Mock()
        args=SimpleNamespace(stream=None,device_key='test',camera=2)
        source=dict(index=2,backend='msmf',captureIndex=0)
        after=dict(index=2,backend='dshow',captureIndex=0)
        with patch.object(sys,'platform','win32'),patch('devices.resolve',side_effect=[source,after]):
            app.capture(cv,args,Queue(),threading.Event())
        cv.VideoCapture.assert_called_once_with(0,cv.CAP_MSMF)
        cv.VideoCapture.return_value.read.assert_not_called()
        cv.VideoCapture.return_value.release.assert_called_once()

    def test_windows_desktop_refuses_missing_preview_pipe(self):
        with patch.object(sys,'platform','win32'):
            with self.assertRaisesRegex(RuntimeError,'preview channel'):
                dashboard.main(desktop_data=BASE)
        with patch.dict(os.environ,PEOPLE_COUNTER_WINDOWS_DESKTOP='1'):
            cv=Mock()
            with self.assertRaisesRegex(RuntimeError,'Private preview'):
                app.preview_window(cv,'unused')
            cv.namedWindow.assert_not_called()

    def test_windows_video_has_no_baked_in_header_or_label_text(self):
        with patch.dict(os.environ,PEOPLE_COUNTER_WINDOWS_DESKTOP='1'):
            cv=Mock()
            panel=app.Panel(cv,960,540,app.Gate((40,100),(300,100)))
            image=object()
            self.assertIs(panel.draw(image,[],'Booth camera',embedded=True),image)
            badges=panel.spots.badges((3,1))
            self.assertEqual(badges[0]['glyphs'][0][0],'IN')
            self.assertEqual(badges[0]['entered'],3)
            panel.marking='corners'
            panel.marks=[(100,150)]
            panel.draw(image,[],'Booth camera',embedded=True)
            self.assertEqual(panel.spots.badges((3,1))[0]['glyphs'][0][0],'A')
            cv.putText.assert_not_called()
            cv.copyMakeBorder.assert_not_called()
            cv.imshow.assert_not_called()

    def test_setup_starts_the_version_it_installed(self):
        setup=(BASE/'desktop/setup.nsi').read_text()
        self.assertIn(r'ExecShell "open" "$INSTDIR\People Counter.exe"',setup)
        self.assertIn(r'$SMPROGRAMS\People Counter ${VERSION}.lnk',setup)
        self.assertIn(r'$DESKTOP\People Counter ${VERSION}.lnk',setup)
        self.assertNotIn('pythonw',setup)
