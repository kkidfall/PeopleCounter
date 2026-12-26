"""Local desktop people counter. No server or automatic downloads."""
import argparse
import os
from collections import deque
from math import cos, pi
from queue import Queue, Empty, Full
import threading
import time
from urllib.parse import urlsplit

from counter import Zone, Polygon, Gate, configured_counter
import detector
from quality import SIZES, ANALYSES, Rate, request_size
from monitor import PRIMARY_COLOR, Spots, jpeg, draw_gate

TITLE = 'People Counter'
HEADER = 90
W, H = 960, 540
DEMO = dict(width=W, height=H, lanes=[215,365], amplitude=386, period=12)
MINT, GOLD, WHITE = PRIMARY_COLOR, (90, 183, 255), (245, 240, 230)


def options():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--camera', type=int, help='local camera index, e.g. 0')
    source.add_argument('--stream', help='direct RTSP, HTTP or HTTPS stream')
    source.add_argument('--demo', action='store_true', help='synthetic tracks without a model')
    parser.add_argument('--capture',choices=SIZES,default='auto',help='Request a webcam resolution')
    parser.add_argument('--analysis',choices=ANALYSES,default='standard',help='Source detail for detection')
    args = parser.parse_args()
    if args.camera is None and args.capture!='auto':
        parser.error('Only webcams accept a capture resolution')
    if args.demo and args.analysis!='standard':
        parser.error('The demo uses synthetic tracks')
    if args.camera is not None and args.camera < 0:
        parser.error('Use a nonnegative camera index')
    if args.stream is not None:
        url = urlsplit(args.stream)
        if url.scheme not in ('rtsp', 'http', 'https') or not url.hostname:
            parser.error('Provide a direct rtsp://, http:// or https:// URL')
    return args


def capture(cv, args, frames, stop):
    # Read continuously so slow inference does not build up a video backlog.
    cap = None
    try:
        if args.stream:
            cap = cv.VideoCapture(args.stream, cv.CAP_FFMPEG, [
                cv.CAP_PROP_OPEN_TIMEOUT_MSEC, 8000, cv.CAP_PROP_READ_TIMEOUT_MSEC, 5000])
        else:
            import sys
            key=getattr(args,'device_key',None)
            if key:
                from devices import resolve
                device=resolve(key)
                index=device.get('captureIndex',device['index'])
                # Each Windows API has its own numbering. A missing device or
                # changed backend must never silently open the next camera.
                if sys.platform=='win32':
                    backend=cv.CAP_MSMF if device.get('backend')=='msmf' else cv.CAP_DSHOW
                else:
                    backend=cv.CAP_AVFOUNDATION if sys.platform=='darwin' else cv.CAP_V4L2
                cap=cv.VideoCapture(index,backend)
                after=resolve(key)
                if (after.get('captureIndex',after['index'])!=index
                        or after.get('backend')!=device.get('backend')):
                    return
            else:
                cap=cv.VideoCapture(args.camera)
            request_size(cv,cap,getattr(args,'capture','auto'))
        while not stop.is_set():
            ok, image = cap.read()
            if not ok:
                break
            if frames.full():
                try:
                    frames.get_nowait()
                except Empty:
                    pass
            frames.put_nowait((time.monotonic(),image))
    except ValueError:
        # A device can disappear or change order during driver startup.
        if not getattr(args,'device_key',None):
            raise
    finally:
        if cap is not None:
            cap.release()
        while not stop.is_set():
            try:
                frames.put(None,timeout=.1)
                break
            except Full:
                continue


def demo_boxes(seconds):
    for y, sign in zip(DEMO['lanes'], (1, -1)):
        x = int(W/2 + sign * DEMO['amplitude'] * cos(seconds*2*pi/DEMO['period']))
        yield (x-26, y-124, x+26, y)


class Panel:
    def __init__(self, cv, width, height, zone=None, booth=False, crowd=False, tracker="classic", floor=None, spots=None):
        self.tracker=tracker
        self.floor=floor
        if floor:
            floor.check_size((width,height))
            zone=floor.preview
        self.web_labels = os.environ.get('PEOPLE_COUNTER_WINDOWS_DESKTOP')=='1'
        self.glyphs = [] if self.web_labels else None
        self.cv = cv
        self.width, self.height = width, height
        self.booth = booth
        self.crowd = crowd
        self.counter = configured_counter(zone or Zone(width//4, height//5, 3*width//4, 4*height//5),booth,crowd)
        self.counter.floor=floor
        self.start = self.end = None
        self.message = ''
        self.corners = None
        self.new_name = None
        self.opening = False
        self.spots = Spots(self,spots)
        self.marking = None
        self.projections = {}
        self.mirrors = {}
        self.venue = None
        self.focus = None
        self.mirrored_main = None
        self.primary_edited = False
        self.numbered = self.walking = self.landmarks = False
        self.booth_total = None
        self.motion = None
        self.assist = False
        self.automatic = False
        self.probe=self.dot=self.ray=None
        self.mark_limit=5
        self.probing=False
        self.pinned=False
        self.features = []
        self.marks = []
        self.shared = []
        self.labels_visible = True
        self.targets = []
        self.selected = None
        self.trail = deque(maxlen=30)

    @property
    def drawing(self):
        if self.corners is not None:
            return ('Opening · ' if self.opening else '')+(self.new_name or 'Primary')

    def select(self,x,y):
        hits=[track for (l,t,r,b),track in self.targets if l<=x<=r and t<=y<=b]
        self.trail.clear()
        self.selected = hits[0] if len(hits)==1 else None
        self.message = ('Overlapping boxes - choose again after separation' if len(hits)>1
                        else 'Following locally   C clear' if hits else '')

    @property
    def show_shared(self):
        return bool(self.shared and not self.booth_total)

    @property
    def active_counter(self):
        return self.mirrors[self.mirrored_main] if self.mirrored_main else self.counter

    def command(self, command):
        action,value = command
        if action=='venue':
            self.venue=value
            return
        if action=='mirrors':
            previous=self.active_counter
            self.mirrors={m:self.mirrors.get(m) or configured_counter(m.zone,self.booth,self.crowd)
                          for m in value}
            self.mirrored_main=next((m for m in value if m.key==1),None)
            if self.active_counter is not previous:
                self.active_counter.tracks.clear()
                self.selected=None
                self.trail.clear()
            return
        if action=='booth':
            self.booth_total=value
            return
        if action in ('project','unproject'):
            if action=='unproject':
                self.projections.pop(value,None)
            else:
                from floor import Floor
                key,secondary,specs,ids=value
                areas=[]
                for name,spec in specs:
                    floor=Floor(spec)
                    floor.check_size((self.width,self.height))
                    c=configured_counter(floor.preview,True,True)
                    c.floor=floor
                    areas.append((name,c))
                self.projections[key]=(secondary,areas,ids)
            self.shared=[]
            for _,areas,ids in self.projections.values():
                prefix=f'{ids[0]}+{ids[1]} · ' if len(self.projections)>1 else ''
                self.shared.extend((prefix+name,c) for name,c in areas)
            if not self.marking:
                self.message=''
            return
        if action in ('mark','mark-assisted','find-overlap','walk','five','landmarks'):
            self.corners=self.new_name=self.start=None
            self.marking=value
            self.assist=action=='mark-assisted'
            self.automatic=action in ('find-overlap','walk')
            self.landmarks=action=='landmarks'
            self.numbered=self.landmarks or action=='five'
            self.walking=action=='walk'
            self.motion=None
            if self.walking:
                from walk_align import Motion
                self.motion=Motion()
                self.last_step=-1
            self.probe=self.dot=self.ray=None
            self.mark_limit=5
            self.probing=False
            self.pinned=False
            self.message=''
            self.features=[]
            self.marks=[]
            self.select(-1,-1)
            return
        if action=='stop-walk':
            if self.marking==value:
                self.motion=None
            return
        if action=='dot':
            token,point=value
            if (self.automatic or self.landmarks) and token==self.marking:
                self.dot=point
                self.ray=None
            return
        if action=='ray':
            # Object matches place a detail somewhere along a line in the other view.
            token,ends=value
            if self.landmarks and token==self.marking:
                self.ray=ends
                self.dot=None
            return
        if action=='mark-limit':
            token,limit=value
            if self.landmarks and token==self.marking:
                self.mark_limit=limit
            return
        if action=='probe-mode':
            token,enabled=value
            if self.landmarks and token==self.marking:
                self.probing=enabled
                if not enabled:
                    self.dot=self.ray=None
            return
        if action=='pinned':
            # Saved details shown by number while they are marked on the booth map. Not editable here.
            token,marks=value
            if self.landmarks and token==self.marking:
                self.marks=[tuple(p) for p in marks]
                self.pinned=True
            return
        if action=='suggest':
            token,marks=value
            if self.automatic and token==self.marking:
                self.marks=marks
            return
        if action=='unmark':
            if not self.automatic and not self.pinned and value==self.marking and self.marks:
                self.marks.pop()
                self.dot=self.ray=None
            return
        if (self.marking or self.show_shared) and action not in ('mouse','key','clear'):
            return
        if action=='mouse':
            x,y,u,v = value
            self.mouse(self.cv.EVENT_LBUTTONDOWN,round(x*(self.width-1)),round(y*(self.height-1))+HEADER,0,None)
            self.mouse(self.cv.EVENT_LBUTTONUP,round(u*(self.width-1)),round(v*(self.height-1))+HEADER,0,None)
        elif action=='key':
            self.edit(value)
        elif action in ('add','opening'):
            if self.floor:
                self.message='Calibrated floor is locked'
                return
            try:
                self.spots.check(value)
            except ValueError as exc:
                self.message=str(exc)
                return
            self.select(-1,-1)
            self.start=None
            self.corners=[]
            self.new_name=value
            self.opening=action=='opening'
        elif action=='remove':
            self.spots.items.pop(value,None)
        elif action=='primary':
            self.command(('cancel',None))
            self.edit(112)
        elif action=='cancel':
            self.corners=self.new_name=self.start=None
            self.message=''
        else:
            self.edit({'save':13,'undo':8,'clear':99}[action])

    def edit(self,key):
        if (self.marking or self.show_shared) and key not in (76,108,67,99):
            if self.marking and not self.automatic and not self.pinned and key in (8,127) and self.marks:
                self.marks.pop()
                self.dot=self.ray=None
            return
        if key in (76,108):
            self.labels_visible = not self.labels_visible
        elif key in (67,99):
            self.select(-1,-1)
        elif key in (78,110):
            self.command(('add',f'Spot {self.spots.next_id}'))
        elif key==27:
            self.command(('cancel',None))
        elif key in (82,114):
            self.counter = configured_counter(self.counter.zone,self.booth,self.crowd)
            self.counter.floor=self.floor
            self.message=''
        elif key in (80,112):
            self.select(-1,-1)
            self.start = None
            if self.floor:
                self.message='Calibrated area locked. Edit boundary_cm in your feed file.'
                return
            self.new_name=None
            self.opening=False
            self.corners = [] if self.corners is None else None
            self.message = ''
        elif self.corners is not None:
            if key in (8,127) and self.corners:
                self.corners.pop()
                self.message = ''
            elif key in (10,13):
                try:
                    if self.new_name:
                        self.spots.add(self.new_name,self.corners,self.opening)
                        self.new_name=None
                    else:
                        self.counter = configured_counter(Polygon(tuple(self.corners)), self.booth, self.crowd)
                        self.primary_edited=True
                    self.corners = None
                    self.message = ''
                except ValueError as error:
                    self.message = str(error)+'  |  Backspace to undo'

    def rectangle(self):
        x, y = self.start
        a, b = self.end
        return min(x, a), min(y, b), max(x, a), max(y, b)

    def snap(self,point):
        """Prefer a single nearby corner. A tie leaves the operator's click intact."""
        x,y=point
        near=sorted(((a-x)**2+(b-y)**2,(a,b)) for a,b in self.features
                    if abs(a-x)<=10 and abs(b-y)<=10)
        if not near or near[0][0]>81 or (len(near)>1 and near[1][0]**.5-near[0][0]**.5<3):
            return point
        return near[0][1]

    def floor_features(self,view,boxes):
        # Before annotations, retain only corner coordinates from the latest preview.
        cv=self.cv
        self.features=[]
        if not self.marking or not self.assist or len(self.marks)>=4:
            return
        corners=cv.goodFeaturesToTrack(cv.cvtColor(view,cv.COLOR_BGR2GRAY),600,.04,6)
        if corners is not None:
            for xy in corners:
                x,y=map(int,xy[0])
                if not any(l-4<=x<=r+4 and t-4<=y<=b+4 for l,t,r,b in boxes):
                    self.features.append((x,y))

    def mouse(self, event, x, y, flags, param):
        y -= HEADER
        point = max(0, min(self.width-1, x)), max(0, min(self.height-1, y))
        if self.marking:
            if self.pinned:
                return
            testing=self.landmarks and (self.probing or len(self.marks)==self.mark_limit)
            if (self.automatic or testing) and self.marks and event==self.cv.EVENT_LBUTTONDOWN and 0<=y<self.height:
                self.probe=point
            limit=self.mark_limit if self.landmarks else 5 if self.numbered else 4
            if (not self.automatic and not testing and event==self.cv.EVENT_LBUTTONDOWN and 0<=y<self.height and 0<=x<self.width
                    and len(self.marks)<limit):
                self.marks.append(self.snap(point) if self.assist else point)
            return
        if self.corners is not None:
            if event == self.cv.EVENT_LBUTTONDOWN and 0<=y<self.height and 0<=x<self.width:
                if len(self.corners)<(3 if self.opening else 64):
                    self.corners.append(point)
                    self.message = ''
            return
        if event == self.cv.EVENT_LBUTTONDOWN and y >= 0:
            self.start = self.end = point
            self.message = ''
        elif self.start:
            self.end = point
            if event == self.cv.EVENT_LBUTTONUP:
                l, t, r, b = self.rectangle()
                if max(r-l,b-t)<=5:
                    self.select(*point)
                elif self.show_shared:
                    self.message="Shared plan active"
                elif self.floor:
                    self.message='Calibrated area locked. Edit boundary_cm in your feed file.'
                elif min(r-l, b-t) >= 40:
                    self.counter = configured_counter(Zone(l,t,r,b),self.booth,self.crowd)
                    self.primary_edited=True
                    self.message = ''
                else:
                    self.message = 'Too small. Drag at least 40 x 40 pixels.'
                self.start = None

    def draw(self, view, boxes, mode, weak=(), embedded=False):
        cv = self.cv
        if self.assist:
            self.floor_features(view,boxes)
        if self.web_labels:
            self.glyphs.clear()
        c = self.active_counter
        inset=c.booth_inset(self.tracker) if self.booth and isinstance(c.zone,Polygon) else 0
        points=c.update_boxes(boxes,weak,self.tracker,inset)
        for (l,t,r,b),p in zip(boxes,points):
            cv.rectangle(view, (l, t), (r, b), WHITE, 1)
            cv.circle(view, p, 5, GOLD, -1)
        self.targets = list(zip(boxes,c.visible))
        if self.selected is not None:
            if not any(t is self.selected for t in c.tracks):
                self.selected = None
                self.trail.clear()
                self.message = 'Track lost. Click a box to select again.'
            elif self.selected.missed or getattr(self.selected,'weak',0) or getattr(self.selected,'hidden',0):
                self.message = 'Detection uncertain   C clear'
            else:
                self.message = 'Following locally   C clear'
                self.trail.append((int(self.selected.x),int(self.selected.y)))
                for a,b in zip(self.trail,list(self.trail)[1:]):
                    cv.line(view,a,b,GOLD,2)
                for (l,t,r,b),track in self.targets:
                    if track is self.selected:
                        cv.rectangle(view,(l,t),(r,b),GOLD,3)
        z = c.zone
        if self.marking:
            self.message=('Click floor corner '+'ABCD'[len(self.marks)] if len(self.marks)<4
                          else 'A - D marked. Check the same order on both cameras.')
            if self.numbered:
                self.message=(f'Click floor point {len(self.marks)+1}' if len(self.marks)<4 else
                              'Click point 5 inside the outline' if len(self.marks)==4 else 'Check point 5 in alignment')
            if self.landmarks:
                full=len(self.marks)>=self.mark_limit
                self.message=('Click any detail to see where it lands in the other view' if self.probing or full and self.mark_limit>5
                              else f'Click matching point {len(self.marks)+1}   |   the same detail in both views' if len(self.marks)<3
                              else f'{len(self.marks)} points   |   Save or add another' if not full
                              else 'Click another detail to check the mapping')
            if self.pinned:
                self.message='Mark these numbered details on the booth map'
            if self.automatic:
                self.message=('Click a floor detail inside A-D to compare' if self.marks else
                              'Walk a wide loop in both cameras' if self.motion else 'See alignment panel')
            if self.automatic or self.landmarks:
                if self.ray:
                    cv.line(view,*self.ray,(30,24,16),5,cv.LINE_AA)
                    cv.line(view,*self.ray,(255,210,10),2,cv.LINE_AA)
                if self.dot:
                    cv.circle(view,self.dot,11,(30,24,16),5,cv.LINE_AA)
                    cv.circle(view,self.dot,11,WHITE,2,cv.LINE_AA)
                    cv.circle(view,self.dot,4,(255,210,10),-1,cv.LINE_AA)
            for j,(x,y) in enumerate(self.marks):
                if not self.landmarks and (0<j<4 or j==0 and len(self.marks)>=4):
                    cv.line(view,self.marks[(j-1)%4],(x,y),GOLD,2)
                cv.circle(view,(x,y),6,MINT if j==4 and not self.landmarks else GOLD,-1)
                text=str(j+1) if self.numbered else 'ABCD'[j]
                label=(max(4,min(x+6,self.width-24)),max(24,y-6))
                if self.web_labels:
                    self.glyphs.append((text,*label))
                else:
                    for color,weight in [((15,25,30),5),(WHITE,2)]:
                        cv.putText(view,text,label,cv.FONT_HERSHEY_SIMPLEX,.72,color,weight,cv.LINE_AA)
        elif self.show_shared:
            if not self.selected and not self.message:
                self.message='Shared plan   |   Labels show this camera only'
        elif self.mirrored_main:
            for a,b in self.mirrored_main.edges:
                cv.line(view,a,b,MINT,2)
        elif isinstance(z,Gate):
            draw_gate(cv,view,z,MINT,self.glyphs)
        elif isinstance(z,Polygon):
            for a,b in z.edges:
                cv.line(view,a,b,MINT,2)
        else:
            cv.rectangle(view, (z.left, z.top), (z.right, z.bottom), MINT, 2)
        self.spots.draw(view,boxes,weak)
        if self.focus and not self.marking:
            x,y,r,b=self.focus
            for a in range(x,r,16):
                for row in (y,b-1):
                    cv.line(view,(a,row),(min(a+8,r-1),row),GOLD,2,cv.LINE_AA)
            for a in range(y,b,16):
                for col in (x,r-1):
                    cv.line(view,(col,a),(col,min(a+8,b-1)),GOLD,2,cv.LINE_AA)
        if self.venue and not self.marking:
            inks={'boundary':(255,185,40),'product':(227,135,218),'staff':(50,160,247)}
            for kind,a,b in self.venue['edges']:
                cv.line(view,a,b,inks[kind],3,cv.LINE_AA)
        if self.corners is not None and self.opening:
            for p in self.corners[:2]:
                cv.circle(view,p,4,GOLD,-1)
            if len(self.corners)==3:
                try:
                    draw_gate(cv,view,Gate.opening(self.corners),GOLD,self.glyphs)
                    self.message='Arrow points IN. Save or undo.'
                except ValueError as error:
                    self.message=str(error)+'  |  Undo'
            elif len(self.corners)==2:
                cv.line(view,*self.corners,GOLD,2)
                self.message='Click inside the booth to set IN'
            else:
                self.message='Click both ends of the opening'
        elif self.corners:
            for p in self.corners:
                cv.circle(view,p,4,GOLD,-1)
            for a,b in zip(self.corners,self.corners[1:]):
                cv.line(view,a,b,GOLD,2)
        if self.start:
            l, t, r, b = self.rectangle()
            cv.rectangle(view, (l, t), (r, b), GOLD, 2)
        if embedded:
            return view
        screen = cv.copyMakeBorder(view, HEADER, 0, 0, max(0, W-self.width),
                                   cv.BORDER_CONSTANT, value=(37, 29, 21))

        def label(x, y, text, color, scale):
            cv.putText(screen, text, (x, y), cv.FONT_HERSHEY_SIMPLEX,
                       scale, color, 2 if scale > .7 else 1, cv.LINE_AA)

        if self.show_shared:
            c=self.shared[0][1]
        label(20, 39, f'Entering  {c.entered}', MINT, .92)
        label(320, 39, f'Leaving  {c.left}', GOLD, .92)
        label(720, 37, mode, WHITE, .58)
        label(20, 71, self.message or ('Click corners   Enter save   Backspace undo   P cancel' if self.corners is not None
                                      else 'Click to follow   Drag rectangle   P Primary   N Add spot   L Labels   R Reset   Q Quit'),
              WHITE, .53)
        return screen


def require_display(connected):
    if not connected and os.environ.get('PEOPLE_COUNTER_WINDOWS_DESKTOP')=='1':
        raise RuntimeError('Private preview unavailable. Reopen the Windows desktop app.')


def preview_window(cv, title):
    require_display(False)
    # Keep inference and saved polygons at the original resolution.
    cv.namedWindow(title, cv.WINDOW_NORMAL | cv.WINDOW_KEEPRATIO | cv.WINDOW_GUI_NORMAL)
    cv.resizeWindow(title, 1200, round((H+HEADER)*1200/W))


def run(args, session=None):
    import cv2 as cv
    import numpy as np
    detect = None if args.demo else detector.load()
    display = session.station.display if session else None
    require_display(display)
    sent = 0
    rate=Rate()
    frames, stop = Queue(1), threading.Event()
    thread = None
    panel = None
    started = last = time.monotonic()
    if not display:
        preview_window(cv,TITLE)
        waiting = np.full((H+HEADER, W, 3), (37, 29, 21), dtype=np.uint8)
        cv.putText(waiting, 'Waiting for video...   Q  Quit', (36, 75),
                   cv.FONT_HERSHEY_SIMPLEX, .8, WHITE, 2, cv.LINE_AA)
        cv.imshow(TITLE, waiting)
    try:
        if not args.demo:
            thread = threading.Thread(target=capture, args=(cv, args, frames, stop), daemon=True)
            thread.start()
        while True:
            if session and session.stop.is_set():
                break
            if args.demo:
                view = np.full((H, W, 3), (56, 46, 35), dtype=np.uint8)
                elapsed = time.monotonic()-started
                boxes = list(demo_boxes(elapsed))
                mode = 'DEMO'
            else:
                try:
                    frame = frames.get(timeout=.03)
                except Empty:
                    if time.monotonic()-last > 12:
                        raise RuntimeError('Source timed out. Check the camera or stream.')
                    if not display and time.monotonic()-last > 1:
                        cv.imshow(TITLE, waiting)
                    if not display and quit_requested(cv, panel):
                        break
                    continue
                if frame is None:
                    raise RuntimeError('Cannot read source. Check permissions, URL and codec.')
                _,frame=frame
                h, w = frame.shape[:2]
                scale = min(W/w, H/h)
                view = cv.resize(frame, (round(w*scale), round(h*scale)))
                analysis=getattr(args,'analysis','standard')
                boxes,_=detector.analyse(detect,frame,view,analysis)
                status=rate.observe(frame)
                if status:
                    if session:
                        with session.station.lock:
                            session.quality=status
                    else:
                        print(f"Input {w} x {h}   {analysis}   Processing {status['fps'] or '...'} fps",flush=True)
                mode = 'STREAM' if args.stream else f'CAMERA {args.camera}'
            height, width = view.shape[:2]
            if panel is None:
                panel = Panel(cv, width, height, session.zone(width, height) if session else None,
                              spots=session.saved if session else None)
                if not display:
                    cv.setMouseCallback(TITLE, panel.mouse)
            elif (width, height) != (panel.width, panel.height):
                raise RuntimeError('Source aspect ratio changed. Restart and redraw the area.')
            if time.monotonic()-last > 1:
                panel.counter.tracks.clear()
                for _,counter in panel.spots.items.values():
                    counter.tracks.clear()
            last = time.monotonic()
            if session:
                while session.commands:
                    panel.command(session.commands.popleft())
            if args.demo:
                for (l,t,r,b),color in zip(boxes,[(245,206,112),(103,182,255)]):
                    x=(l+r)//2
                    cv.circle(view,(x,t+14),13,color,-1)
                    cv.line(view,(x,t+42),(x,b-51),color,29)
                    for side in (-1,1):
                        cv.line(view,(x,t+38),(x+side*20,b-50),color,10)
                        cv.line(view,(x,b-54),(x+side*13,b-7),color,12)
            rendered=panel.draw(view, boxes, mode, embedded=bool(display))
            if session:
                session.observe(panel, demo_time=elapsed if args.demo else None)
            totals=session.totals if session else (panel.counter.entered,panel.counter.left)
            if display:
                if last-sent>=.075:
                    display.push(0,session.key,jpeg(cv,view,panel),panel.spots.badges(totals))
                    sent=last
            else:
                panel.spots.annotate(rendered[HEADER:,:panel.width],totals)
                cv.imshow(TITLE,rendered)
            if display and args.demo:
                session.stop.wait(.033)
            elif not display and quit_requested(cv, panel, 33 if args.demo else 1):
                break
    finally:
        stop.set()
        if not display:
            cv.destroyAllWindows()
        if thread:
            thread.join(timeout=9)
            if thread.is_alive():
                raise TimeoutError('Camera driver did not close. Restart the app.')


def quit_requested(cv, panel, delay=1):
    key = cv.waitKey(delay) & 255
    if panel:
        panel.edit(key)
    return key in (27, ord('q'), ord('Q')) or cv.getWindowProperty(TITLE, cv.WND_PROP_VISIBLE) < 1


if __name__ == '__main__':
    try:
        run(options())
    except (ImportError, ValueError, RuntimeError, OSError) as error:
        raise SystemExit(str(error)) from None
