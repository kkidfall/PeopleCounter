"""Offline control and geometry tests. No video devices, native libraries or detector."""
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from threading import Event
import unittest
from unittest.mock import Mock, call

import app
from dashboard import booth_profiles
import detector
from fleet import Fleet
from quality import Rate,request_size
from station import Station


class Frame:
    def __init__(self,w,h,x=0,y=0):
        self.shape=(h,w,3)
        self.x,self.y=x,y
    def __getitem__(self,rect):
        y,x=rect
        return Frame(x.stop-x.start,y.stop-y.start,self.x+x.start,self.y+y.start)


class QualityTests(unittest.TestCase):
    def test_all_pixels_and_native_tile_size(self):
        for w,h in [(3840,2160),(1920,1080),(721,1025),(1440,2560),(545,320)]:
            rects=detector.tiles(w,h,'native')
            self.assertTrue(all(0<=l<r<=w and 0<=t<b<=h and r-l<=544 and b-t<=320
                                for l,t,r,b in rects))
            xs=set((l,r) for l,_,r,_ in rects)
            ys=set((t,b) for _,t,_,b in rects)
            self.assertEqual(len(xs)*len(ys),len(set(rects)))
            for length,intervals in [(w,xs),(h,ys)]:
                end=0
                for a,b in sorted(intervals):
                    self.assertLessEqual(a,end)
                    end=b
                self.assertEqual(end,length)
        self.assertEqual(len(detector.tiles(3840,2160,'native')),90)
        self.assertEqual(len(detector.tiles(3840,2160,'detail')),4)
        self.assertEqual(detector.tiles(544,320,'native'),[])
        with self.assertRaises(ValueError):
            detector.tiles(7680,4320,'native')

    def test_original_pixels_and_seam_merging(self):
        sizes=[]
        def d(frame):
            h,w,_=frame.shape
            sizes.append((w,h))
            if w==960:
                return []
            return [(x-frame.x,1000-frame.y,x+100-frame.x,1180-frame.y)
                    for x in (1750,1840,1930)]
        result,_=detector.analyse(d,Frame(3840,2160),Frame(960,540),'detail')
        self.assertEqual(sizes,[(960,540)]+[(2304,1404)]*4)
        self.assertEqual(len(result),3)
        self.assertEqual(result[1],(460,250,485,295))

    def test_cut_boxes_skipped_real_edges_kept(self):
        d=lambda frame:[(0,0,20,48),(60,50,99,98)]
        self.assertEqual(detector.tile_boxes(d,Frame(200,200),(0,0,100,100),(0,0,200,200)),[(0,0,20,48)])
        self.assertEqual(detector.tile_boxes(d,Frame(200,200),(100,100,200,200),(0,0,200,200)),[(160,150,199,198)])

    def test_region_offsets_and_weak_duplicate(self):
        d=Mock(return_value=[(240,120,320,240)])
        d.bands.return_value=([],[(60,30,80,60)])
        boxes,weak=detector.analyse(d,Frame(3840,2160),Frame(960,540),'detail',
                                     (80,50,560,350),False,'hybrid')
        self.assertIn((140,80,160,110),boxes)
        self.assertFalse(weak)
        self.assertTrue(all(80<=x<r<=560 and 50<=y<b<=350 for x,y,r,b in boxes))

    def test_negotiation_and_actual_rate(self):
        cv=Mock(CAP_PROP_FRAME_WIDTH=3,CAP_PROP_FRAME_HEIGHT=4,error=RuntimeError)
        cap=Mock()
        cap.set.side_effect=[False,RuntimeError('unsupported')]
        request_size(cv,cap,'auto')
        self.assertFalse(cap.set.called)
        request_size(cv,cap,'4k')
        self.assertEqual(cap.set.call_args_list,[call(3,3840),call(4,2160)])
        meter=Rate(clock=iter([0,.5,1,1.2]).__next__)
        first=meter.observe(Frame(1920,1080))
        self.assertEqual(first,dict(width=1920,height=1080,fps=None))
        self.assertIsNone(meter.observe(Frame(1920,1080)))
        self.assertEqual(meter.observe(Frame(1920,1080))['fps'],2.)
        self.assertIsNone(meter.observe(Frame(1280,720))['fps'])

    def test_live_reader_drops_old_frames_and_releases(self):
        stop=Event()
        cv=Mock(CAP_PROP_FRAME_WIDTH=3,CAP_PROP_FRAME_HEIGHT=4)
        cap=cv.VideoCapture.return_value
        def read():
            stop.set()
            return True,'new'
        cap.read.side_effect=read
        frames=Queue(1)
        frames.put((0,'old'))
        app.capture(cv,SimpleNamespace(camera=99,stream=None,capture='1080p'),frames,stop)
        self.assertEqual(frames.get_nowait()[1],'new')
        cap.release.assert_called_once()
        cap.set.assert_has_calls([call(3,1920),call(4,1080)])

    def test_single_profile_save_and_protection(self):
        s=Station(':memory:')
        self.addCleanup(s.db.close)
        settings=dict(location=2,capture='4k',analysis='native')
        s.quality.save(settings)
        self.assertIsNone(s.quality.state(1))
        for bad in [{'location':1},{'location':True},{'capture':[]},{'analysis':'8k'}]:
            with self.assertRaises(ValueError):
                s.quality.save({**settings,**bad})
        s.start(2)
        with self.assertRaises(ValueError):
            s.quality.save(settings)
        runner=Mock()
        s.run_pending(runner)
        self.assertEqual(runner.call_args.args[0].capture,'4k')
        self.assertEqual(runner.call_args.args[0].analysis,'native')

    def test_per_camera_persistence_and_armed_lock(self):
        with TemporaryDirectory(dir='.') as folder:
            path=Path(folder)/'settings.db'
            f=Fleet(path,booth_profiles(),True)
            f.quality.save(dict(location=1,capture='4k',analysis='detail'))
            f.close()
            f=Fleet(path,booth_profiles(),True)
            try:
                self.assertEqual(f.quality.options(1),dict(capture='4k',analysis='detail'))
                self.assertEqual(f.quality.options(2),dict(capture='auto',analysis='standard'))
                f.schedule.armed[1]={}
                with self.assertRaises(ValueError):
                    f.quality.save(dict(location=1,capture='auto',analysis='standard'))
            finally:
                f.close()

    def test_file_setting_cannot_modify_resolution(self):
        with TemporaryDirectory(dir='.') as folder:
            file=Path(folder)/'test.avi'
            file.touch()
            f=Fleet(':memory:',dict(feeds=[dict(id=1,name='Clip',source=str(file),analysis='native')]))
            self.addCleanup(f.close)
            self.assertFalse(f.quality.state(1)['device'])
            with self.assertRaises(ValueError):
                f.quality.save(dict(location=1,capture='4k',analysis='detail'))
