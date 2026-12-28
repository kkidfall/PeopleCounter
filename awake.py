"""Ask the operating system not to sleep while cameras count or a schedule is waiting.

The screen may still turn off. The request belongs to this process, so it ends with the
app even after a crash. It cannot stop a closed lid, the power button or an empty battery.
"""
import ctypes as ct
import sys
import time

# Seconds before a refused request is tried again.
RETRY=60
REASON=b'People Counter is counting or waiting for a schedule'


class _Windows:
    CONTINUOUS=0x80000000
    SYSTEM=0x00000001

    def __init__(self):
        self.call=ct.WinDLL('kernel32').SetThreadExecutionState
        self.call.argtypes=[ct.c_uint]
        self.call.restype=ct.c_uint

    # The request belongs to the calling thread and lasts until that thread changes it.
    def hold(self):
        return self.call(self.CONTINUOUS|self.SYSTEM)!=0

    def release(self):
        return self.call(self.CONTINUOUS)!=0


class _Mac:
    UTF8=0x08000100

    def __init__(self):
        self.kit=ct.CDLL('/System/Library/Frameworks/IOKit.framework/IOKit')
        self.cf=ct.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
        self.cf.CFStringCreateWithCString.argtypes=[ct.c_void_p,ct.c_char_p,ct.c_uint32]
        self.cf.CFStringCreateWithCString.restype=ct.c_void_p
        self.cf.CFRelease.argtypes=[ct.c_void_p]
        self.cf.CFRelease.restype=None
        self.kit.IOPMAssertionCreateWithName.argtypes=[ct.c_void_p,ct.c_uint32,ct.c_void_p,ct.POINTER(ct.c_uint32)]
        self.kit.IOPMAssertionCreateWithName.restype=ct.c_int
        self.kit.IOPMAssertionRelease.argtypes=[ct.c_uint32]
        self.kit.IOPMAssertionRelease.restype=ct.c_int
        self.key=None

    def hold(self):
        texts=[self.cf.CFStringCreateWithCString(None,s,self.UTF8)
               for s in (b'PreventUserIdleSystemSleep',REASON)]
        try:
            key=ct.c_uint32()
            if not all(texts) or self.kit.IOPMAssertionCreateWithName(texts[0],255,texts[1],ct.byref(key)):
                return False
            self.key=key.value
            return True
        finally:
            for text in texts:
                if text:
                    self.cf.CFRelease(text)

    def release(self):
        key,self.key=self.key,None
        return key is None or self.kit.IOPMAssertionRelease(key)==0


def system():
    kind={'win32':_Windows,'darwin':_Mac}.get(sys.platform)
    try:
        return kind() if kind else None
    except (OSError,AttributeError):
        return None


class Awake:
    """Call update from one long-lived thread only. It never raises."""
    def __init__(self,backend=system,clock=time.monotonic):
        self.make=backend
        self.clock=clock
        self.backend=None
        self.ready=False
        self.held=False
        # None: not needed. True: held. False: needed, but the system did not accept it.
        self.state=None
        self.retry=0

    def update(self,needed):
        try:
            if not needed:
                self.state=None
                self.retry=0
                if self.held:
                    self.held=False
                    self.backend.release()
                return
            if self.held or self.state is False and self.clock()<self.retry:
                return
            if not self.ready:
                self.backend=self.make()
                self.ready=True
            self.held=bool(self.backend and self.backend.hold())
        except Exception:
            self.held=False
        self.state=self.held if needed else None
        if self.state is False:
            self.retry=self.clock()+RETRY
