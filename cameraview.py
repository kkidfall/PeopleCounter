"""Optional camera pictures in GameReady. Off until switched on at this computer.

Pictures leave this computer only while a signed-in person has the cameras open
there. Every few seconds this asks whether anyone is looking. If so it sends a
small still of each running camera, every two seconds, until they stop. Nothing
is kept here, and GameReady holds only the latest still of each camera.
"""
import base64
import threading
import time

import faults

ASK=5            # seconds between asking whether anyone is looking
IDLE=30          # the same while no camera is running
SHOW=2           # seconds between pictures while they are
WIDTH=640
LARGEST=90000    # bytes in one picture
MOST=32
PATH='/functions/v1/counter-live'


def shrink(data,width=WIDTH):
    """The preview, small enough to send. None if it cannot be read."""
    import cv2 as cv
    import numpy as np
    view=cv.imdecode(np.frombuffer(data,np.uint8),cv.IMREAD_COLOR)
    if view is None:
        return None
    h,w=view.shape[:2]
    if w>width:
        view=cv.resize(view,(width,max(1,round(h*width/w))),interpolation=cv.INTER_AREA)
    for quality in (60,40,20):
        ok,out=cv.imencode('.jpg',view,[cv.IMWRITE_JPEG_QUALITY,quality])
        if ok and len(out)<=LARGEST:
            return out.tobytes()
    return None


class CameraView:
    def __init__(self,fleet,send,clock=time.monotonic):
        self.f=fleet
        self.send=send
        self.clock=clock
        self.link=None      # (address, key) while switched on
        self.ended=threading.Event()
        self.change=threading.Event()
        self.failing=False
        self.thread=threading.Thread(target=self.work,daemon=True)
        self.thread.start()

    def use(self,link):
        """Switch on with a pairing, or off with None."""
        self.link=(link[0].rsplit('/functions/',1)[0]+PATH,link[1]) if link else None
        if not link:
            self.look(False)
        self.change.set()

    def look(self,on):
        """The fleet keeps the newest preview of each camera only while someone is looking."""
        with self.f.lock:
            if not on:
                self.f.shots=None
            elif self.f.shots is None:
                self.f.shots={}

    @property
    def watched(self):
        return self.f.shots is not None

    def pictures(self):
        with self.f.lock:
            now=self.f.clock()
            shots=[(i,self.f.feeds[i]['name'],data) for i,(stamp,data) in sorted((self.f.shots or {}).items())
                   if i in self.f.running and now-stamp<5][:MOST]
        rows=[]
        for i,name,data in shots:
            small=shrink(data)
            if small:
                rows.append(dict(id=i,name=name[:60],jpeg=base64.b64encode(small).decode()))
        return rows

    def once(self):
        """One question, with pictures if someone was looking. Returns the seconds to wait."""
        link=self.link
        if not link:
            return None
        rows=self.pictures() if self.watched else []
        if link!=self.link:
            # Switched off while the pictures were being made.
            return 0
        try:
            code,reply=self.send(*link,dict(v=1,cameras=rows),15)
        except OSError:
            code,reply=None,{}
        if link!=self.link:
            return 0
        if code==200 and reply.get('ok') is True:
            self.failing=False
            before=self.watched
            self.look(reply.get('watch') is True)
            return (SHOW if before else .5) if self.watched else ASK if self.f.running else IDLE
        self.look(False)
        if not self.failing and code is not None:
            faults.note('camera view',f'GameReady answered {code}')
        self.failing=True
        return 300 if code in (400,401,404,413) else 30

    def work(self):
        while not self.ended.is_set():
            self.change.clear()
            try:
                wait=self.once()
            except Exception as exc:
                self.look(False)
                faults.record('camera view',exc)
                wait=60
            self.change.wait(wait)

    def close(self):
        self.link=None
        self.ended.set()
        self.look(False)
        self.change.set()
