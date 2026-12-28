"""Extra counting areas share detections. Only geometry and totals go to SQLite."""
import json
from datetime import datetime,timedelta
from math import hypot
import socket
import struct
import threading
import time
import unicodedata

from counter import Gate, Polygon, configured_counter, decode_zone, encode_zone

LIMIT = 12
# What the desktop window accepts for one picture: desktop/electron/protocol.cjs.
LABEL_BYTES,FRAME_BYTES,SLOTS = 32768,2048*1024,32
# OpenCV uses BGR. Keep the outline and its matching label together.
PRIMARY_COLOR = (164,230,67)
COLORS = [(255,188,80),(120,189,255),(232,120,229),(114,232,205),
          (159,125,255),(220,215,100),(255,165,177),(116,224,255),
          (115,240,167),(244,138,118),(195,129,249)]


def anchor(zone):
    if hasattr(zone,"anchor"):
        return zone.anchor
    if isinstance(zone, Gate):
        points=(zone.a,zone.b)
    elif isinstance(zone, Polygon):
        points=zone.vertices
    else:
        return zone.left,zone.top
    return min(points,key=lambda p:(p[1],p[0]))


def label_box(width,height,point,name,counts,placed,top):
    """Prefer the space just above a corner. Keep adjacent labels separated."""
    units=sum(2 if unicodedata.east_asian_width(c) in 'WF' else 1 for c in name)
    digits=sum(max(2,len(str(v))) for v in counts)
    w=min(width-8, max(158+(digits-4)*11, 24+units*11))
    h=min(56,height-top-4)
    x,y=point
    def fit(l,t):
        return max(4,min(l,width-4-w)),max(top,min(t,height-4-h))
    def free(l,t):
        return all(l+w+4<=a or a+c+4<=l or t+h+4<=b or b+d+4<=t
                   for a,b,c,d in placed)
    preferred=fit(x,y-h-7)
    if free(*preferred):
        return *preferred,w,h
    # Search along the edges of already placed badges before covering one.
    xs={preferred[0],4,width-w-4}
    ys={preferred[1],top,height-h-4}
    for a,b,c,d in placed:
        xs.update((a+c+4,a-w-4))
        ys.update((b+d+4,b-h-4))
    candidates={(l,t) for l in xs for t in ys if (l,t)==fit(l,t) and free(l,t)}
    def distance(pos):
        l,t=pos
        return (max(l-x,0,x-l-w)**2+max(t-y,0,y-t-h)**2,
                abs(l-x)+abs(t-preferred[1]),t,l)
    return *min(candidates,key=distance,default=preferred),w,h


def draw_gate(cv,view,gate,color,glyphs=None):
    a,b=gate.a,gate.b
    x,y=(a[0]+b[0])//2,(a[1]+b[1])//2
    dx,dy=b[0]-a[0],b[1]-a[1]
    k=28/hypot(dx,dy)
    end=round(x-k*dy),round(y+k*dx)
    cv.line(view,a,b,color,3)
    cv.arrowedLine(view,(x,y),end,color,3,tipLength=.36)
    if glyphs is not None:
        glyphs.append(('IN',end[0]+4,end[1]))
    else:
        cv.putText(view,'IN',(end[0]+4,end[1]),cv.FONT_HERSHEY_SIMPLEX,.48,color,2,cv.LINE_AA)


def validate_command(message):
    if not isinstance(message, dict):
        raise ValueError('Invalid edit')
    action = message.get('action')
    if action in ('add','opening'):
        name = message.get('name')
        if not isinstance(name,str) or not name.strip() or len(name)>32 or not name.isprintable():
            raise ValueError('Choose a name of 1 to 32 characters.')
        return action, name.strip()
    if action == 'remove':
        key = message.get('spot')
        if type(key) is not int or not 1 <= key < 2**63:
            raise ValueError('Choose a spot.')
        return action, key
    if action in ('primary','undo','save','cancel','clear'):
        return action, None
    raise ValueError('Unknown edit')


class Spots:
    def __init__(self, panel, saved=None):
        self.panel = panel
        self.next_id, rows = saved or (2, [])
        self.items = {}
        for key,name,geometry in rows:
            zone = decode_zone(geometry, panel.width, panel.height)
            self.items[key] = (name,self.make(zone))

    def make(self, zone):
        return configured_counter(zone, self.panel.booth, self.panel.crowd)

    def check(self, name):
        if len(self.items)>=LIMIT-1:
            raise ValueError('Up to 12 spots per feed')
        if name.casefold() in {'primary', *(v[0].casefold() for v in self.items.values())}:
            raise ValueError('Choose another spot name')

    def add(self, name, corners, opening=False):
        self.check(name)
        zone=Gate.opening(corners) if opening else Polygon(tuple(corners))
        self.items[self.next_id] = name, self.make(zone)
        self.next_id += 1

    def snapshot(self):
        p = self.panel
        return self.next_id, [(key,name,encode_zone(c.zone,p.width,p.height),c.entered,c.left)
                              for key,(name,c) in self.items.items()]

    def draw(self, view, boxes, weak):
        p = self.panel
        cv = p.cv
        for key,(_,c) in self.items.items():
            c.update_boxes(boxes,weak,p.tracker,c.booth_inset(p.tracker) if p.booth else 0)
            if not p.marking and not p.show_shared:
                ink=COLORS[(key-2)%len(COLORS)]
                if isinstance(c.zone,Gate):
                    draw_gate(cv,view,c.zone,ink,p.glyphs)
                else:
                    for a,b in c.zone.edges:
                        cv.line(view,a,b,ink,2)
        for m,c in p.mirrors.items():
            if m.key==1:
                continue
            c.update_boxes(boxes,weak,p.tracker,c.booth_inset(p.tracker) if p.booth else 0)
            if not p.marking and not p.show_shared:
                ink=COLORS[(m.key-2)%len(COLORS)]
                if isinstance(m.zone,Gate):
                    draw_gate(cv,view,m.zone,ink,p.glyphs)
                else:
                    for a,b in m.edges:
                        cv.line(view,a,b,ink,2)
        for j,(_,c) in enumerate(p.shared):
            c.update_boxes(boxes,weak,p.tracker,c.booth_inset(p.tracker))
            if p.marking or not p.show_shared:
                continue
            for a,b in c.zone.edges:
                cv.line(view,a,b,PRIMARY_COLOR if j==0 else COLORS[j-1],2)

    def badges(self, totals):
        p = self.panel
        main=p.mirrored_main
        entries=[(f'Main from #{main.origin}' if main else 'Primary',main or p.counter.zone,*totals,PRIMARY_COLOR)]
        entries.extend((name,c.zone,c.entered,c.left,COLORS[(key-2)%len(COLORS)])
                       for key,(name,c) in self.items.items())
        entries.extend((f'#{m.origin} {m.name}'[:32],m,c.entered,c.left,COLORS[(m.key-2)%len(COLORS)])
                       for m,c in p.mirrors.items() if m.key!=1)
        # Local additions can arrive one frame before the manager removes a mirror.
        entries=entries[:LIMIT]
        if p.marking:
            return [dict(glyphs=p.glyphs,hint=p.message)] if p.web_labels else []
        if p.show_shared:
            entries=[(name,c.zone,c.entered,c.left,PRIMARY_COLOR if j==0 else COLORS[j-1])
                     for j,(name,c) in enumerate(p.shared)]
        # Stable between crossings. Recompute only for changes that affect layout.
        top = 34 if p.message or p.corners is not None else 4
        layout=(top,tuple((name,anchor(zone),max(2,len(str(i)))+max(2,len(str(o))))
                          for name,zone,i,o,_ in entries))
        if getattr(self,'layout',None)!=layout:
            self.positions=[]
            for name,zone,i,o,_ in entries:
                self.positions.append(label_box(p.width,p.height,anchor(zone),name,
                                                (i,o),self.positions,top))
            self.layout=layout
        badges=[dict(name=name,entered=i,left=o,color=color[::-1],point=anchor(zone),rect=rect)
                for (name,zone,i,o,color),rect in zip(entries,self.positions)]
        if badges and getattr(p,'web_labels',False):
            badges[0]['glyphs']=list(p.glyphs)
            badges[0]['hint']=p.message or ('Click corners, then Save' if p.corners is not None else '')
        return badges

    def annotate(self, view, totals):
        """HighGUI desktop previews. The Mac window renders the same data at Retina scale."""
        if not self.panel.labels_visible:
            return
        cv=self.panel.cv
        font=cv.FONT_HERSHEY_SIMPLEX
        labels=self.badges(totals)
        for item in labels:
            x,y,w,h=item['rect']
            a,b=item['point']
            cv.line(view,(a,b),(max(x,min(a,x+w)),max(y,min(b,y+h))),item['color'][::-1],2,cv.LINE_AA)
        for key,item in enumerate(labels,1):
            x,y,w,h=item['rect']
            color=item['color'][::-1]
            cv.rectangle(view,(x,y),(x+w,y+h),(34,27,14),-1)
            cv.rectangle(view,(x,y),(x+4,y+h),color,-1)
            name=''.join(c for c in unicodedata.normalize('NFKD',item['name']) if not unicodedata.combining(c))
            if not name.isascii():
                name=f'Spot #{key}'
            text=f"In {item['entered']}    Out {item['left']}"
            for line,dy,ink in ((name,22,color),(text,46,(252,252,252))):
                pixels=cv.getTextSize(line,font,1,1)[0][0]
                scale=min(.62,(w-20)/max(1,pixels))
                cv.putText(view,line,(x+12,y+dy),font,scale,ink,1,cv.LINE_AA)


class SpotStore:
    """One per station DB. IDs never get recycled after a spot is removed."""
    def __init__(self, db):
        self.db = db
        db.executescript("""
            CREATE TABLE IF NOT EXISTS openings(location INTEGER,spot INTEGER,PRIMARY KEY(location,spot));
            CREATE TABLE IF NOT EXISTS spot_layouts(location INTEGER PRIMARY KEY, layout TEXT);
            CREATE TABLE IF NOT EXISTS spot_counts(location INTEGER, run INTEGER, spot INTEGER,
              name TEXT, entered INTEGER, departed INTEGER, started REAL, PRIMARY KEY(location,run,spot));
            CREATE TABLE IF NOT EXISTS spot_minutes(location INTEGER, spot INTEGER, stamp INTEGER,
              entered INTEGER, departed INTEGER, PRIMARY KEY(location,spot,stamp));
        """)

    def load(self, location):
        row=self.db.execute('SELECT layout FROM spot_layouts WHERE location=?',(location,)).fetchone()
        return json.loads(row[0]) if row else [2,[]]

    def record(self, location, run, snapshot):
        next_id, rows=snapshot
        layout = [next_id,[row[:3] for row in rows]]
        with self.db as db:
            now=time.time()
            db.execute('INSERT OR REPLACE INTO spot_layouts VALUES(?,?)',(location,json.dumps(layout)))
            for key,name,geometry,entered,left in rows:
                if len(geometry)>2 and geometry[2]=='gate':
                    db.execute('INSERT OR IGNORE INTO openings VALUES(?,?)',(location,key))
                prior=db.execute('SELECT entered,departed FROM spot_counts WHERE location=? AND run=? AND spot=?',
                                 (location,run,key)).fetchone() or (0,0)
                inc,out=entered-prior[0],left-prior[1]
                if min(inc,out)<0:
                    raise ValueError('Spot totals decreased within a session')
                if inc or out:
                    db.execute('''INSERT INTO spot_minutes VALUES(?,?,?,?,?)
                        ON CONFLICT(location,spot,stamp) DO UPDATE SET
                        entered=entered+excluded.entered,departed=departed+excluded.departed''',
                        (location,key,int(now)//60*60,inc,out))
                db.execute('''INSERT INTO spot_counts VALUES(?,?,?,?,?,?,?)
                    ON CONFLICT(location,run,spot) DO UPDATE SET
                    entered=excluded.entered, departed=excluded.departed''',
                    (location,run,key,name,entered,left,now))

    def opening_totals(self,locations):
        # Count archived lines in today's totals even after they are removed.
        start=datetime.now().replace(hour=0,minute=0,second=0,microsecond=0)
        times=(start.timestamp(),(start+timedelta(days=1)).timestamp())
        entered=departed=running=lines=0
        for profile in locations:
            i=profile['id']
            keys={row[0] for row in self.db.execute('SELECT spot FROM openings WHERE location=?',(i,))}
            if not keys:
                continue
            count=sum(k in keys for k,_,_ in self.load(i)[1])
            lines+=count
            if profile['status']=='Counting':
                running+=count
            totals=self.db.execute('''SELECT sum(entered),sum(departed) FROM spot_minutes
                JOIN openings USING(location,spot) WHERE location=? AND stamp>=? AND stamp<?''',(i,*times)).fetchone()
            entered+=totals[0] or 0
            departed+=totals[1] or 0
        if lines or entered or departed:
            return dict(entered=entered,departed=departed,lines=lines,running=running)

    def state(self, location, run, history):
        keys = [row['id'] for row in history[:20]]
        values=[]
        if keys:
            args=','.join('?' for _ in keys)
            rows=self.db.execute(f'''SELECT run,spot,name,entered,departed,started FROM spot_counts
                WHERE location=? AND run IN ({args}) ORDER BY run DESC,spot''',(location,*keys))
            values=[dict(row) for row in rows]
        current={r['spot']:dict(r) for r in self.db.execute(
            'SELECT spot,entered,departed FROM spot_counts WHERE location=? AND run=?',(location,run))}
        return dict(items=[dict(id=k,name=name,opening=len(g)>2 and g[2]=='gate',entered=current.get(k,{}).get('entered'),
                                departed=current.get(k,{}).get('departed'))
                           for k,name,g in self.load(location)[1]], history=values)


def send_command(queue, command):
    if len(queue)>=96:
        raise ValueError('Wait for the preview to catch up.')
    queue.append(command)


def jpeg(cv, view, panel):
    # Use a copy only for the private native monitor. No photos on disk. cameraview.py may send a small copy if that is switched on.
    if not panel.web_labels and (panel.corners is not None or panel.message):
        view = view.copy()
        text = panel.message or 'Click corners, then Save'
        cv.putText(view,text,(12,26),cv.FONT_HERSHEY_SIMPLEX,.57,(12,20,25),4,cv.LINE_AA)
        cv.putText(view,text,(12,26),cv.FONT_HERSHEY_SIMPLEX,.57,(160,240,250),1,cv.LINE_AA)
    ok, data = cv.imencode('.jpg',view,[cv.IMWRITE_JPEG_QUALITY,83])
    return data.tobytes() if ok else b''


class Display:
    """Mac-only inherited duplex Unix socket. No address, listener or frame API."""
    def __init__(self, channel):
        if channel.family != socket.AF_UNIX or channel.type != socket.SOCK_STREAM:
            raise ValueError('Private window connection required')
        self._start(channel)

    def _start(self, channel):
        self.channel = channel
        self.cv = threading.Condition()
        self.latest = {}
        self.closed = False
        threading.Thread(target=self._write,daemon=True).start()

    def push(self, slot, run, frame, labels=()):
        with self.cv:
            if not self.closed:
                self.latest[slot] = run,frame,labels
                self.cv.notify()

    def _write(self):
        while True:
            with self.cv:
                self.cv.wait_for(lambda:self.closed or self.latest)
                if self.closed:
                    return
                slot = next(iter(self.latest))
                run,frame,labels = self.latest.pop(slot)
            # The window ends the session on a picture it cannot read. Send the
            # picture without labels, or skip it, rather than anything it refuses.
            metadata=b''
            if labels:
                try:
                    metadata=json.dumps(list(labels)[:LIMIT],ensure_ascii=False,allow_nan=False).encode('utf8')
                except (TypeError,ValueError):
                    metadata=b''
                if len(metadata)>LABEL_BYTES:
                    metadata=b''
            if not 0<=slot<=SLOTS or len(frame)>FRAME_BYTES:
                continue
            try:
                self.channel.sendall(struct.pack('!IQII',slot,run,len(frame),len(metadata))+metadata+frame)
            except OSError:
                self.close()
                return

    def read(self, command):
        with self.channel.makefile('rb') as stream:
            self._read(stream,command)

    def _read(self,stream,command,request=None):
        while line := stream.readline(32768 if request else 4096):
            if not line.endswith(b'\n'):
                break
            try:
                event=json.loads(line)
                if isinstance(event,dict) and request is not None:
                    self.reply(request,event)
                    if self.stopping:
                        return
                    continue
                slot,run,kind,*payload = event
                if type(slot)!=int or type(run)!=int or run<1:
                    continue
                if kind=='mouse' and len(payload)==4 and all(type(x) in (float,int) and 0<=x<=1 for x in payload):
                    command(slot,run,('mouse',payload))
                elif (kind in ('enroll','compare','automatic') and 1<=len(payload)<=2
                      and type(payload[0])==int and payload[0]>0 and
                      (len(payload)==1 or kind=='enroll' and type(payload[1])==int and payload[1] in (2,8,12))):
                    command(slot,run,(kind,*payload))
                elif (kind=='storage-check' and slot==0 and len(payload)==1
                      and type(payload[0])==int and payload[0]>0):
                    command(slot,run,(kind,*payload))
                elif (kind=='backup-folder' and slot==0 and len(payload)==1
                      and isinstance(payload[0],str) and 0<len(payload[0])<=1024 and payload[0].isprintable()):
                    command(slot,run,(kind,*payload))
                elif (kind=='daily-enable' and slot==0 and len(payload)==3 and type(payload[0])==int
                      and payload[0]>0 and isinstance(payload[1],str) and len(payload[1])==64
                      and isinstance(payload[2],str) and 0<len(payload[2])<=330):
                    command(slot,run,(kind,*payload))
                elif (kind in ('show-enroll','show-automatic','show-compare','show-delete')
                      and len(payload)==2 and all(type(n)==int for n in payload)
                      and payload[0]>0 and (kind=='show-delete' and slot==0 and 0<=payload[1]<2**53
                      or kind!='show-delete' and slot>0 and 0<payload[1]<2**38)):
                    command(slot,run,(kind,*payload))
                elif kind=='key' and len(payload)==1 and payload[0] in (8,13,27,99,110,112,114,127):
                    command(slot,run,('key',payload[0]))
            except (ValueError,TypeError,OverflowError):
                continue

    def close(self):
        with self.cv:
            self.closed = True
            self.latest.clear()
            self.cv.notify_all()
        try:
            self.channel.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.channel.close()


class PipeDisplay(Display):
    """Electron transport. Only the parent process inherits the opposite pipe ends."""
    def __init__(self,reader,writer):
        self.reader=reader
        self.writer=writer
        self.stopping=False
        self.write_lock=threading.Lock()
        self._start(self)

    def sendall(self,data):
        with self.write_lock:
            self.writer.write(data)
            self.writer.flush()

    def reply(self,request,event):
        seq=event.get('seq')
        if type(seq)!=int or not 1<=seq<=0x7fffffff:
            return
        try:
            result=request(event)
            payload=json.dumps(result,ensure_ascii=False,allow_nan=False).encode()
            if len(payload)>32*1024*1024:
                raise ValueError('Reply too large.')
        except Exception:
            result={'status':500,'data':{'error':'Cannot complete this command. Try a smaller report or restart.'}}
            payload=json.dumps(result).encode()
        if event.get('path') in ('/prepare-update','/quit') and result['status']==200:
            self.stopping=True
        # Reserved slot for a reply. The same mutex protects the JPEG writer.
        self.sendall(struct.pack('!IQII',0xffffffff,seq,len(payload),0)+payload)

    def read(self,command,request=None):
        self._read(self.reader,command,request)

    def close(self):
        with self.cv:
            self.closed=True
            self.latest.clear()
            self.cv.notify_all()
