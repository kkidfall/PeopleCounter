"""Synthetic, marker-free views. No physical camera, local footage or network."""
from collections import deque
from math import dist
from unittest import TestCase
from unittest.mock import Mock
import json

from auto_align import features, stable, suggest, check_marks, UNIT
from dashboard import booth_profiles
from fleet import Fleet
from floor import transform

SIZE=(960,540)


def views(shift=530,seed=100):
    import cv2 as cv
    import numpy as np
    rng=np.random.default_rng(seed)
    floor=np.full((640,2000,3),150,np.uint8)
    for _ in range(2800):
        x,y=(int(n) for n in rng.integers([0,0],[2000,640]))
        shade=int(rng.integers(20,240))
        cv.circle(floor,(x,y),int(rng.integers(2,13)),(shade,)*3,-1,cv.LINE_AA)
    A=np.float32([[0,0],[959,0],[959,539],[0,539]])
    B=np.float32([[35,22],[902,42],[946,521],[15,490]])
    b=cv.getPerspectiveTransform(A+np.float32([shift,0]),B)
    return floor[:540,:960].copy(),cv.warpPerspective(floor,b,SIZE),b


def scan(frame,mask=()):
    import cv2 as cv
    return stable(cv,features(cv,frame,mask),features(cv,frame,mask))


class AutoAlign(TestCase):
    @classmethod
    def setUpClass(cls):
        a,b,cls.H=views()
        cls.samples=[scan(a),scan(b)]

    def setUp(self):
        f=self.f=Fleet(':memory:',booth_profiles(),True,clock=lambda:100)
        self.addCleanup(f.close)
        f.display=Mock()
        for i in (1,2):
            f.running[i]=dict(id=i,dims=SIZE,drawing=None,commands=deque(),stop=None,last=100,process=None)
        self.a=f.alignment

    def act(self,action,**kw):
        self.a.apply(dict(action=action,revision=self.a.revision,**kw))

    def begin(self):
        self.act('begin',ids=[1,2],runs=[1,2],automatic=True)
        for i in (1,2):
            self.assertEqual(self.f.running[i]['commands'].popleft(),('find-overlap',self.a.revision))
            self.a.message(i,'features',self.a.revision,self.samples[i-1])

    def test_partial_oblique_overlap_and_cross_view_probe(self):
        self.begin()
        a=self.a
        self.assertIsNone(a.samples)
        self.assertIsNone(a.layout)
        self.assertGreaterEqual(a.state()['draft']['fit']['matches'],14)
        marks=[v['marks'] for v in a.draft['views']]
        self.assertTrue(all(x>=530 for x,y in marks[0]))
        self.assertTrue(all(x<500 for x,y in marks[1]))
        p=transform(UNIT,marks[0])(.28,.61)
        a.message(1,'probe',a.revision,p)
        def last(i):return self.f.running[i]['commands'][-1][1][1]
        q=self.H@[*p,1]
        self.assertLess(dist(q[:2]/q[2],last(2)),2)
        a.message(2,'probe',a.revision,last(2))
        self.assertLess(dist(last(1),p),2)
        a.message(1,'probe',a.revision,(10,10))
        self.assertIn('inside',a.warning)
        with self.assertRaises(ValueError):self.act('apply',confirmed=False)
        self.act('apply',confirmed=True)
        self.assertTrue(a.state()['active'])
        self.assertTrue(a.layout['relative'])
        self.assertEqual(a.layout['areas'][0]['name'],'Shared overlap')
        self.act('add',name='Counter',vertices=[[30,15],[85,15],[85,90],[30,90]])
        self.assertEqual(len(a.pairs),2)
        layout=json.loads(self.f.db.execute('SELECT layout FROM alignment').fetchone()[0])
        self.assertEqual(set(layout),{'ids','views','relative','areas','width','depth'})
        self.assertTrue(all(set(v)=={'marks','size'} for v in layout['views']))

    def test_blank_masked_disjoint_and_clustered_rejected(self):
        import cv2 as cv
        import numpy as np
        a,b,_=views(shift=1000)
        for sample in (scan(b),scan(np.full_like(a,125)),scan(a,[(0,0,960,540)]),
                       scan(a,[(0,0,800,540),(0,0,960,425)])):
            with self.assertRaises(ValueError):suggest(self.samples[0],sample,[SIZE,SIZE])
        self.assertEqual(len(stable(cv,self.samples[0],features(cv,b,[]))[0]),0)

    def test_failed_retry_manual_fallback_and_late_messages(self):
        a=self.a
        self.begin()
        token=a.revision
        self.act('retry')
        a.message(1,'features',token,self.samples[0])
        self.assertEqual(a.samples,{})
        a.message(1,'features',a.revision,None)
        a.message(2,'features',a.revision,None)
        self.assertTrue(a.warning)
        self.assertIsNone(a.fit)
        with self.assertRaises(ValueError):self.act('apply',confirmed=True)
        self.act('manual')
        self.assertFalse(a.automatic)
        self.assertTrue(a.assist)
        self.assertEqual(a.state()['draft']['counts'],[0,0])
        self.act('cancel')
        self.assertIsNone(a.samples)

    def test_timeout_and_invalid_choices(self):
        for options in [dict(automatic='yes'),dict(automatic=True,assist=True)]:
            with self.assertRaises(ValueError):self.act('begin',ids=[1,2],**options)
        self.act('begin',ids=[1,2],automatic=True)
        self.a.message(1,'features',self.a.revision,self.samples[0])
        self.a.started=85
        self.a.state()
        self.assertIsNone(self.a.samples)
        self.assertIn('timed out',self.a.warning)
        self.assertTrue(check_marks([(10,10),(500,10),(10,400),(500,400)]))
        self.assertTrue(check_marks([(10,10),(500,10),(500,13),(10,13)]))
