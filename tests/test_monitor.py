import json
from pathlib import Path
import socket
import struct
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from app import Panel
from counter import Gate, Zone, Counter
from dashboard import booth_profiles
from fleet import Fleet
from monitor import Display, validate_command, LIMIT, label_box
from station import Station
from trends import series

west = [(120,120),(360,120),(360,260),(120,260)]
east = [(440,100),(640,100),(670,430),(410,430)]


def add(p,name,polygon):
    p.command(validate_command({'action':'add','name':name}))
    for x,y in polygon:
        p.command(('mouse',(x/959,y/539,x/959,y/539)))
    p.command(('save',None))


class MonitorTests(unittest.TestCase):
    def panel(self,saved=None):
        fake=Mock(EVENT_LBUTTONDOWN=1,EVENT_LBUTTONUP=4)
        return Panel(fake,960,540,spots=saved)

    def test_primary_and_two_simultaneous_areas(self):
        p=self.panel()
        base=p.counter
        add(p,'West',west)
        add(p,'East',east)
        self.assertIs(p.counter,base)
        self.assertEqual(p.spots.items[2][1].zone.vertices,tuple(west))
        for x in range(30,841,18):
            p.draw(Mock(),[(x-10,y-90,x+10,y) for y in (210,360)],'test')
        counters=[p.counter]+[item[1] for item in p.spots.items.values()]
        self.assertEqual([(c.entered,c.left) for c in counters],[(2,2),(1,1),(2,2)])
        p.command(('primary',None))
        p.command(('cancel',None))
        p.command(('mouse',(.1,.1,.6,.7)))
        self.assertEqual(p.counter.zone.left,96)
        self.assertEqual(len(p.spots.items),2)

    def test_jitter_cancel_bad_shape_and_duplicate(self):
        p=self.panel()
        add(p,'West',west)
        add(p,'bad',west[:2])
        self.assertTrue(p.message)
        p.command(('undo',None))
        p.command(('cancel',None))
        p.command(('add','wEST'))
        self.assertTrue(p.message)
        self.assertIsNone(p.corners)
        self.assertEqual(len(p.spots.items),1)
        counter=p.spots.items[2][1]
        for x in [90,95,118,122,115,125,119,131,121,102,101]:
            counter.update([(x,180)])
        self.assertEqual((counter.entered,counter.left),(0,0))
        for i in range(3,LIMIT+1):
            add(p,str(i),east)
        with self.assertRaises(ValueError):
            p.spots.check('excess')
        for bad in [{'action':'mouse'},{'action':'remove','spot':True},{'action':'add','name':' '},
                    {'action':'add','name':'a\nb'},{'action':'key'},{'action':'unexpected'}]:
            with self.assertRaises(ValueError):
                validate_command(bad)

    def test_persistent_layout_and_history_per_camera_and_spot(self):
        with tempfile.TemporaryDirectory(dir='.') as root:
            db=Path(root)/'local.db'
            s=Station(db)
            run=s.start(1)
            p=self.panel()
            add(p,'West',west)
            add(p,'East',east)
            with patch('monitor.time.time',return_value=90000):
                p.spots.items[2][1].entered=3
                s.active.observe(p,demo_time=1)
                s.active.observe(p,demo_time=2)
                p.spots.items[3][1].left=2
                s.active.observe(p,demo_time=3)
            self.assertEqual(s.demo_scene(1)['elapsed'],3)
            self.assertIsNone(s.demo_scene(2))
            s.stop(run)
            s.run_pending(None)
            s.db.close()
            s=Station(db)
            self.addCleanup(s.db.close)
            self.assertFalse(s.state(2)['spots']['history'])
            self.assertEqual(s.state(1)['spots']['history'][0]['entered'],3)
            self.assertEqual(series(s.db,1,15,False,90001,spot=2)[-1][1:],[3,0])
            self.assertEqual(series(s.db,1,60,False,90001,spot=3)[-1][1:],[0,2])
            s.start(1)
            p=self.panel(s.active.saved)
            self.assertEqual(p.spots.items[3][1].zone.vertices,tuple(east))
            self.assertEqual(p.spots.items[2][1].entered,0)
            s.active.observe(p)
            p.command(('remove',2))
            add(p,'West',west)
            s.active.observe(p)
            self.assertEqual([i['id'] for i in s.state(1)['spots']['items']],[3,4])
            self.assertEqual(len(s.state(1)['spots']['history']),5)
            self.assertNotIn('polygon',json.dumps(s.state(1)['spots']))
            with self.assertRaises(ValueError):
                s.edit_spot(1,run,('cancel',None))

    def test_more_devices_persist_without_opening_camera(self):
        with tempfile.TemporaryDirectory(dir='.') as root:
            path=Path(root)/'booths.db'
            fleet=Fleet(path,booth_profiles(),True,expandable=True)
            self.assertEqual(fleet.add_camera('East booth',7),3)
            for pair in [('Third',7),('East booth',6),('Other',0),('Other',True)]:
                with self.assertRaises(ValueError):
                    fleet.add_camera(*pair)
            fleet.close()
            fleet=Fleet(path,booth_profiles(),True,expandable=True)
            self.assertEqual(fleet.feeds[3]['source'],7)
            self.assertEqual(fleet.feeds[3]['name'],'East booth')
            self.assertFalse(fleet.running)
            fleet.close()

    def test_labels_remain_visible_and_separate_at_edges(self):
        p=self.panel()
        for i in range(2,13):
            add(p,f'West {i}',west)
        labels=p.spots.badges((120,123))
        self.assertEqual(len(labels),12)
        self.assertEqual(len(set(item['color'] for item in labels)),12)
        for n,item in enumerate(labels):
            x,y,w,h=item['rect']
            self.assertTrue(0<=x<=960-w and 0<=y<=540-h)
            for other in labels[:n]:
                a,b,c,d=other['rect']
                self.assertTrue(x+w<=a or a+c<=x or y+h<=b or b+d<=y)
        for point in [(0,0),(959,0),(959,539),(0,539)]:
            for width in (302,720,960):
                x,y,w,h=label_box(width,540,point,'界'*32,(123456,789012),[],34)
                self.assertTrue(0<=x<=width-w and 34<=y<=540-h)

    def test_live_overlay_follows_session_across_primary_redraw(self):
        station=Station(':memory:')
        self.addCleanup(station.db.close)
        station.start(1)
        s=station.active
        p=self.panel()
        add(p,'Café entrance',west)
        p.counter.entered=5
        p.spots.items[2][1].left=12
        s.observe(p)
        p.counter=Counter(Zone(50,120,450,370))
        p.counter.left=3
        s.observe(p)
        s.observe(p)
        result=p.spots.badges(s.totals)
        self.assertEqual([(item['name'],item['entered'],item['left']) for item in result],
                         [('Primary',5,3),('Café entrance',0,12)])
        self.assertEqual(result[0]['point'],(50,120))
        self.assertEqual(station.state(1)['active']['entered'],result[0]['entered'])
        p.command(('remove',2))
        p.counter=Counter(Gate((20,240),(460,100)))
        self.assertEqual([i['point'] for i in p.spots.badges(s.totals)],[(460,100)])

    def test_highgui_label_visibility_is_independent_of_counts(self):
        p=self.panel()
        add(p,'West booth',west)
        p.cv.getTextSize.return_value=((110,20),1)
        p.spots.items[2][1].entered=8
        p.spots.annotate(Mock(),(9,4))
        self.assertEqual([call.args[1] for call in p.cv.putText.call_args_list],
                         ['Primary','In 9    Out 4','West booth','In 8    Out 0'])
        p.edit(ord('l'))
        p.cv.putText.reset_mock()
        p.spots.annotate(Mock(),(9,4))
        p.cv.putText.assert_not_called()
        p.edit(ord('L'))
        self.assertTrue(p.labels_visible)
        self.assertEqual(p.spots.items[2][1].entered,8)

    @unittest.skipUnless(hasattr(socket,'AF_UNIX'),'Requires Unix sockets')
    def test_window_is_never_sent_a_picture_it_would_refuse(self):
        # The limits the desktop window enforces before it ends the session.
        source=(Path(__file__).parent.parent/'desktop'/'electron'/'protocol.cjs').read_text()
        self.assertIn('slot>32||run<1||!Number.isSafeInteger(run)||size>2048*1024||extra>32768',source)
        self.assertIn('labels.length>12',source)
        a,b=socket.socketpair()
        b.settimeout(2)
        self.addCleanup(b.close)
        display=Display(a)
        self.addCleanup(display.close)
        many=[{'name':str(n)} for n in range(15)]
        with b.makefile('rb') as stream:
            for labels,expected in (([{'name':'A','point':[float('nan'),1]}],None),
                                    ([{'name':'A','point':[float('inf'),1]}],None),
                                    ([{'name':'A','rect':object()}],None),
                                    ([{'name':'x'*40000}],None),
                                    (many,many[:12])):
                display.push(1,7,b'jpeg',labels)
                slot,run,length,size=struct.unpack('!IQII',stream.read(20))
                self.assertEqual((slot,run,length),(1,7,4))
                self.assertEqual(json.loads(stream.read(size)) if size else None,expected)
                self.assertEqual(stream.read(length),b'jpeg')
            display.push(40,7,b'jpeg')
            display.push(2,7,b'x'*(2048*1024+1))
            time.sleep(.2)
            display.push(1,7,b'next')
            self.assertEqual(stream.read(24),struct.pack('!IQII',1,7,4,0)+b'next')

    @unittest.skipUnless(hasattr(socket,'AF_UNIX'),'Requires Unix sockets')
    def test_native_window_channel(self):
        a,b=socket.socketpair()
        b.settimeout(2)
        self.addCleanup(b.close)
        display=Display(a)
        self.addCleanup(display.close)
        labels=[{'name':'Café','entered':2,'left':1}]
        display.push(2,31,b'abcd',labels)
        with b.makefile('rb') as stream:
            slot,run,length,size=struct.unpack('!IQII',stream.read(20))
            self.assertEqual((slot,run,length),(2,31,4))
            self.assertEqual(json.loads(stream.read(size)),labels)
            self.assertEqual(stream.read(length),b'abcd')
            display.push(2,31,b'')
            self.assertEqual(stream.read(20),struct.pack('!IQII',2,31,0,0))
        b.sendall(b'[2,31,"mouse",0,0,2,1]\n[2,31,"mouse",0,0,1,1]\n[2,31,"key",112]\n')
        b.shutdown(socket.SHUT_WR)
        edits=[]
        display.read(lambda *args:edits.append(args))
        self.assertEqual(edits,[(2,31,('mouse',[0,0,1,1])),(2,31,('key',112))])
