"""Camera pictures for GameReady, with a stand-in at the other end."""
import base64
import unittest
from unittest.mock import patch

import cameraview
from cameraview import ASK,IDLE,SHOW,CameraView,shrink
from dashboard import booth_profiles
from fleet import Fleet

LINK=('https://abcdefghijklmnop.supabase.co/functions/v1/counter-report','k'*43)


def picture(w=960,h=540):
    import cv2 as cv
    import numpy as np
    return cv.imencode('.jpg',np.random.default_rng(1).integers(0,255,(h,w,3),np.uint8))[1].tobytes()


class Pictures(unittest.TestCase):
    def setUp(self):
        mock=patch.object(CameraView,'work',lambda self:None)
        mock.start()
        self.addCleanup(mock.stop)
        self.now=100.
        self.answer=200,dict(ok=True,watch=False)
        self.sent=[]
        self.f=Fleet(':memory:',booth_profiles(),True,clock=lambda:self.now)
        self.addCleanup(self.f.close)
        self.addCleanup(self.f.running.clear)
        self.f.running.update({1:{},2:{}})
        self.v=CameraView(self.f,self.send)

    def send(self,url,key,body,timeout):
        self.sent.append((url,body['cameras']))
        if isinstance(self.answer,Exception):
            raise self.answer
        return self.answer

    def test_nothing_is_asked_or_kept_while_switched_off(self):
        self.assertIsNone(self.v.once())
        self.assertEqual((self.sent,self.f.shots),([],None))

    def test_pictures_go_only_while_someone_looks(self):
        self.v.use(LINK)
        self.assertEqual(self.v.once(),ASK)
        self.assertEqual(self.sent,[(LINK[0].replace('counter-report','counter-live'),[])])
        self.assertIsNone(self.f.shots)
        with patch.dict(self.f.running,clear=True):
            self.assertEqual(self.v.once(),IDLE)
        self.answer=200,dict(ok=True,watch=True)
        self.assertLess(self.v.once(),1)
        self.f.shots[1]=self.now,picture()
        self.f.shots[2]=self.now-9,picture()
        self.f.shots[3]=self.now,b'not a picture'
        self.assertEqual(self.v.once(),SHOW)
        rows=self.sent[-1][1]
        self.assertEqual([(r['id'],r['name']) for r in rows],[(1,'Booth camera 1')])
        self.assertTrue(base64.b64decode(rows[0]['jpeg']).startswith(b'\xff\xd8\xff'))
        self.answer=200,dict(ok=True,watch=False)
        self.v.once()
        self.assertIsNone(self.f.shots)

    def test_switching_off_or_losing_the_link_drops_the_pictures(self):
        for answer in (OSError(),(401,{}),(500,{}),(200,{})):
            self.v.use(LINK)
            self.answer=200,dict(ok=True,watch=True)
            self.v.once()
            self.assertEqual(self.f.shots,{})
            self.answer=answer
            self.assertGreaterEqual(self.v.once(),30)
            self.assertIsNone(self.f.shots)
        self.v.look(True)
        self.v.use(None)
        self.assertIsNone(self.f.shots)

    def test_switching_off_while_pictures_are_made_sends_none(self):
        self.v.use(LINK)
        self.v.look(True)
        self.f.shots[1]=self.now,picture()
        with patch.object(cameraview,'shrink',side_effect=lambda data:self.v.use(None) or b'x'):
            self.v.once()
        self.assertEqual(self.sent,[])

    def test_size(self):
        import cv2 as cv
        import numpy as np
        small=shrink(picture(1920,1080))
        self.assertLessEqual(len(small),cameraview.LARGEST)
        self.assertEqual(cv.imdecode(np.frombuffer(small,np.uint8),1).shape[:2],(360,640))
        self.assertIsNone(shrink(b'junk'))


if __name__=='__main__':
    unittest.main()
