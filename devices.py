"""Read local video device metadata without opening a camera or saving serial numbers."""
import ctypes as ct
import hashlib
from pathlib import Path
import sys
import uuid


def _windows():
    from windows_devices import discover
    return discover(_directshow)


def _directshow():
    # Match OpenCV CAP_DSHOW's ICreateDevEnum / IEnumMoniker traversal. Never
    # assume that PnP, browser and DirectShow lists have the same order.
    ole = ct.OleDLL('ole32')
    ole.CoUninitialize.restype=ole.CoTaskMemFree.restype=None
    oleaut = ct.WinDLL('oleaut32')
    ptr = ct.c_void_p
    out = ct.POINTER(ptr)
    def guid(text):
        return (ct.c_ubyte*16).from_buffer_copy(uuid.UUID(text).bytes_le)
    def call(obj, slot, types=(), args=()):
        table = ct.cast(obj, ct.POINTER(ct.POINTER(ptr))).contents
        status = ct.WINFUNCTYPE(ct.c_long, ptr, *types)(table[slot])(obj,*args)
        if status < 0:
            raise OSError('DirectShow enumeration failed')
        return status
    def release(obj):
        if obj:
            call(obj,2)
    def read(bag, field):
        # A VARIANT is 24 bytes on x64. VT_BSTR's pointer starts at offset 8.
        v = (ct.c_uint64*3)()
        try:
            call(bag,3,(ct.c_wchar_p,ptr,ptr),(field,v,None))
            return ct.wstring_at(v[1]) if v[0] & 0xffff == 8 and v[1] else ''
        except OSError:
            return ''
        finally:
            oleaut.VariantClear(ct.byref(v))
    initialized=False
    try:
        ole.CoInitializeEx(None,0)
        initialized=True
    except OSError as error:
        # OpenCV may already own a single-threaded COM apartment on this thread.
        if (getattr(error,'winerror',0) or 0) & 0xffffffff != 0x80010106:
            raise
    dev, enum = ptr(),ptr()
    rows=[]
    try:
        ole.CoCreateInstance(guid('62be5d10-60eb-11d0-bd3b-00a0c911ce86'),None,1,
                             guid('29840822-5b84-11d0-bd3b-00a0c911ce86'),ct.byref(dev))
        category=guid('860bb310-5d01-11d0-bd3b-00a0c911ce86')
        if call(dev,3,(ptr,out,ct.c_uint),(category,ct.byref(enum),0)):
            return []
        for index in range(100):
            mon,bag=ptr(),ptr()
            if call(enum,3,(ct.c_uint,out,ptr),(1,ct.byref(mon),None)):
                break
            try:
                iid=guid('55272a00-42cb-11ce-8135-00aa004bb851')
                call(mon,9,(ptr,ptr,ptr,out),(None,None,iid,ct.byref(bag)))
                label=read(bag,'FriendlyName') or read(bag,'Description')
                path=read(bag,'DevicePath')
                if not path:
                    display=ptr()
                    try:
                        call(mon,20,(ptr,ptr,out),(None,None,ct.byref(display)))
                        if display:
                            path=ct.wstring_at(display)
                    finally:
                        ole.CoTaskMemFree(display)
                rows.append((index,label,path))
            except OSError:
                # An unreadable device must not shift later camera indices.
                continue
            finally:
                release(bag)
                release(mon)
        return rows
    finally:
        release(enum)
        release(dev)
        if initialized:
            ole.CoUninitialize()


def _mac():
    # Same video + muxed list and uniqueID ordering as OpenCV 4.11.
    framework=ct.CDLL('/System/Library/Frameworks/AVFoundation.framework/AVFoundation')
    objc=ct.CDLL('/usr/lib/libobjc.A.dylib')
    p=ct.c_void_p
    objc.objc_getClass.restype=objc.sel_registerName.restype=p
    send=ct.CFUNCTYPE(p,p,p,p)(('objc_msgSend',objc))
    def msg(obj,op,arg=None):
        return send(obj,objc.sel_registerName(op),arg)
    def string(obj,op):
        raw=msg(msg(obj,op),b'UTF8String')
        return ct.string_at(raw).decode('utf8','replace') if raw else ''
    pool=msg(objc.objc_getClass(b'NSAutoreleasePool'),b'new')
    try:
        device=objc.objc_getClass(b'AVCaptureDevice')
        rows=[]
        for media in ('AVMediaTypeVideo','AVMediaTypeMuxed'):
            arr=msg(device,b'devicesWithMediaType:',p.in_dll(framework,media))
            for i in range(msg(arr,b'count') or 0):
                item=msg(arr,b'objectAtIndex:',i)
                rows.append((string(item,b'uniqueID'),string(item,b'localizedName')))
        return [(i,name,uid) for i,(uid,name) in enumerate(sorted(rows))]
    finally:
        msg(pool,b'drain')


def _linux():
    rows=[]
    for node in Path('/sys/class/video4linux').glob('video[0-9]*'):
        try:
            i=int(node.name[5:])
            if (node/'index').read_text().strip()!='0' or not (Path('/dev')/node.name).exists():
                continue
            name=(node/'name').read_text().strip()
            rows.append((i,name,str((node/'device').resolve())+'/'+name))
        except (OSError,ValueError):
            continue
    return sorted(rows)


class Inventory(list):
    report = None


def inventory():
    try:
        rows=(_windows if sys.platform=='win32' else _mac if sys.platform=='darwin' else _linux)()
    except (OSError,AttributeError,ValueError) as error:
        raise ValueError('Could not read local camera names. Reconnect the devices and refresh.') from error
    devices=Inventory()
    devices.report=getattr(rows,'report',None)
    for index,label,path in rows:
        if not path or not 0<=index<=99:
            continue
        key=hashlib.sha256((sys.platform+'\0'+path).encode('utf8')).hexdigest()
        name=' '.join((label or 'Video device').split())[:90]
        devices.append(dict(key=key,name=name,index=index,**getattr(rows,'details',{}).get(index,{})))
    if len({d['key'] for d in devices})!=len(devices):
        raise ValueError('The driver returned duplicate identifiers. Reconnect one camera at a time.')
    return devices


def resolve(key,rows=None):
    for d in inventory() if rows is None else rows:
        if d['key']==key:
            return d
    raise ValueError('Camera disconnected or changed. Refresh the camera list.')


class CameraMap:
    """Links a booth's historical profile to hardware independently of its current index."""
    def __init__(self, fleet, scan=inventory):
        self.fleet=fleet
        self.scan=scan
        with fleet.db as db:
            db.execute('CREATE TABLE IF NOT EXISTS camera_map(feed INTEGER PRIMARY KEY, device TEXT UNIQUE, label TEXT)')
            self.bound={i:(key,label) for i,key,label in db.execute('SELECT * FROM camera_map')}

    def describe(self, rows):
        result=[]
        for d in rows:
            i=next((n for n,(key,_) in self.bound.items() if key==d['key']),None)
            if not i:
                i=next((n for n,f in self.fleet.feeds.items()
                        if n not in self.bound and f['source']==d['index']),None)
            result.append(dict(d,profile=i))
        return result

    def bind(self,i,d):
        other=next((n for n,(key,_) in self.bound.items() if key==d['key']),None)
        if (other and i!=other) or (i in self.bound and self.bound[i][0]!=d['key']):
            raise ValueError('This device is already linked to a different profile. Refresh cameras.')
        if i not in self.bound:
            with self.fleet.db as db:
                db.execute('INSERT INTO camera_map VALUES(?,?,?)',(i,d['key'],d['name']))
            self.bound[i]=(d['key'],d['name'])

    def for_start(self,i,selection=None):
        rows=self.scan()
        if i in self.bound:
            d=resolve(self.bound[i][0],rows)
        else:
            d=next((d for d in self.describe(rows) if d['profile']==i),None)
        if d is None or selection is not None and selection!=d['key']:
            raise ValueError('Device list changed. Refresh and select the camera again.')
        self.bind(i,d)
        return d

    def create(self,name,d):
        used={v['source'] for v in self.fleet.feeds.values()}
        source=d['index'] if d['index'] not in used else next(n for n in range(100) if n not in used)
        i=self.fleet.add_camera(name,source)
        self.bind(i,d)
        return i

    def add_selected(self,name,key):
        with self.fleet.lock:
            d=resolve(key,self.describe(self.scan()))
            if d['profile'] is not None:
                raise ValueError('This camera already has a profile. Select it to change the name.')
            return self.create(name,d)

    def start_selected(self,keys):
        f=self.fleet
        if (not isinstance(keys,list) or not 1<=len(keys)<=8 or
            not all(isinstance(k,str) for k in keys) or len(set(keys))!=len(keys)):
            raise ValueError('Select one to eight different cameras.')
        with f.lock:
            rows=self.describe(self.scan())
            picks=[resolve(key,rows) for key in keys]
            if len(f.feeds)+sum(d['profile'] is None for d in picks)>8:
                raise ValueError('Up to eight booth profiles are supported.')
            if any(d['profile'] in f.running or d['profile'] in f.schedule.armed for d in picks):
                raise ValueError('Deselect running or scheduled cameras first.')
            starts=[]
            for d in picks:
                i=d['profile']
                if i is None:
                    names={v['name'].casefold() for v in f.feeds.values()}
                    name=next(f'Booth camera {n}' for n in range(1,100) if f'booth camera {n}' not in names)
                    i=self.create(name,d)
                starts.append((i,d['key']))
            errors=[]
            started=[]
            for i,key in starts:
                try:
                    f.start(i,selection=key)
                    started.append(i)
                except ValueError as exc:
                    errors.append(f'{f.feeds[i]["name"]} · {exc}')
            return dict(started=started,errors=errors)
