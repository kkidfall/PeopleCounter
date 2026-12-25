"""Local event enrollment. Only opaque references and lifecycle metadata enter SQLite."""
from datetime import datetime, timedelta
from pathlib import Path
import ctypes as ct
import hashlib
import hmac
import re
import struct
import sys
import time
import uuid

from operating import calendar_day

# One 25 x 59 texture descriptor. The envelope binds the record to this event
# and original deadline even if the local index is damaged or files are mixed.
HEADER=struct.Struct('>4sQQ16s')
SIZE=HEADER.size+25*59+32


def closing_time(hours):
    """Return the last scheduled closing time, including overnight sessions."""
    if not hours or not hours['last']:
        return 0
    end=calendar_day(hours['last'])
    for back in range(7):
        day=end-timedelta(days=back)
        if day.isoformat()<hours['first']:
            break
        window=hours['days'][day.weekday()]
        if window:
            begin,close=window
            if close<begin:
                day+=timedelta(days=1)
            return int(datetime.fromisoformat(f'{day}T{close}').timestamp())
    return -1


def checked_id(ref):
    if not isinstance(ref,str) or not re.fullmatch('[a-f0-9]{32}',ref):
        raise ValueError('Invalid enrollment reference.')
    return ref


class WindowsData:
    """Windows DPAPI, current user. Never set CRYPTPROTECT_LOCAL_MACHINE."""
    label='Windows user protection'

    def __init__(self,folder):
        self.folder=Path(folder)/'staff-private'

    @staticmethod
    def transform(value,protect):
        class Blob(ct.Structure):
            _fields_=[('size',ct.c_uint32),('data',ct.c_void_p)]
        lib=ct.WinDLL('crypt32',use_last_error=True)
        fn=lib.CryptProtectData if protect else lib.CryptUnprotectData
        fn.argtypes=[ct.POINTER(Blob),ct.c_void_p,ct.c_void_p,ct.c_void_p,
                     ct.c_void_p,ct.c_uint32,ct.POINTER(Blob)]
        fn.restype=ct.c_int
        free=ct.WinDLL('kernel32').LocalFree
        free.argtypes=[ct.c_void_p]
        free.restype=ct.c_void_p
        src=(ct.c_ubyte*len(value)).from_buffer(value)
        incoming=Blob(len(value),ct.addressof(src))
        result=Blob()
        if not fn(ct.byref(incoming),None,None,None,None,1,ct.byref(result)):
            raise OSError('Windows data protection unavailable.')
        try:
            if not 0<result.size<=16384 or not result.data:
                raise ValueError('Invalid protected sample.')
            return bytearray((ct.c_ubyte*result.size).from_address(result.data))
        finally:
            if result.data:
                ct.memset(result.data,0,result.size)
                free(result.data)

    def path(self,ref):
        if self.folder.is_symlink():
            raise OSError('Invalid protected data directory.')
        return self.folder/(checked_id(ref)+'.bin')

    def add(self,ref,raw):
        path=self.path(ref)
        sealed=self.transform(raw,True)
        self.folder.mkdir(mode=0o700,exist_ok=True)
        with path.open('xb') as stream:
            stream.write(sealed)

    def read(self,ref):
        path=self.path(ref)
        if path.is_symlink() or not 0<path.stat().st_size<=16384:
            raise ValueError('Invalid protected data.')
        with path.open('rb') as f:
            data=bytearray(f.read(16385))
        if len(data)>16384:
            raise ValueError('Invalid protected data.')
        return self.transform(data,False)

    def remove(self,ref):
        self.path(ref).unlink(missing_ok=True)


class MacData:
    """One non-synchronizing SecItem per sample. No login or service secret."""
    label='Mac login Keychain'

    def __init__(self):
        self.cf=ct.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
        self.sec=ct.CDLL('/System/Library/Frameworks/Security.framework/Security')
        p,n=ct.c_void_p,ct.c_long
        for lib,symbol,args,result in (
            (self.cf,'CFStringCreateWithCString',[p,ct.c_char_p,ct.c_uint32],p),
            (self.cf,'CFDictionaryCreateMutable',[p,n,p,p],p),
            (self.cf,'CFDictionarySetValue',[p,p,p],None),
            (self.cf,'CFDataCreate',[p,p,n],p),
            (self.cf,'CFDataGetLength',[p],n),
            (self.cf,'CFDataGetBytePtr',[p],p),
            (self.cf,'CFRelease',[p],None),
            (self.sec,'SecItemAdd',[p,p],ct.c_int32),
            (self.sec,'SecItemCopyMatching',[p,ct.POINTER(p)],ct.c_int32),
            (self.sec,'SecItemDelete',[p],ct.c_int32)):
            fn=getattr(lib,symbol)
            fn.argtypes,fn.restype=args,result

    def _call(self,action,query,out):
        if action=='add':
            return self.sec.SecItemAdd(query,None)
        if action=='read':
            return self.sec.SecItemCopyMatching(query,ct.byref(out))
        return self.sec.SecItemDelete(query)

    def _item(self,ref,action,data=None):
        checked_id(ref)
        owned=[]
        def retain(value):
            if not value:
                raise OSError('Keychain metadata unavailable.')
            owned.append(value)
            return value
        def key(name):
            return ct.c_void_p.in_dll(self.sec,'kSec'+name)
        def string(value):
            return retain(self.cf.CFStringCreateWithCString(None,value.encode('ascii'),0x08000100))
        out=ct.c_void_p()
        try:
            # Keep all keys and values alive until the synchronous call returns.
            q=retain(self.cf.CFDictionaryCreateMutable(None,0,None,None))
            def put(name,value):
                self.cf.CFDictionarySetValue(q,key(name),value)
            put('Class',key('ClassGenericPassword'))
            put('AttrService',string('local.peoplecounter.desktop.event-template.1'))
            put('AttrAccount',string(ref))
            put('AttrSynchronizable',ct.c_void_p.in_dll(self.cf,'kCFBooleanFalse'))
            if action=='add':
                put('AttrLabel',string('People Counter - temporary event sample'))
                buf=(ct.c_ubyte*len(data)).from_buffer(data)
                put('ValueData',retain(self.cf.CFDataCreate(None,buf,len(data))))
            elif action=='read':
                put('ReturnData',ct.c_void_p.in_dll(self.cf,'kCFBooleanTrue'))
                put('MatchLimit',key('MatchLimitOne'))
            rc=self._call(action,q,out)
            if rc and not (action=='remove' and rc==-25300):
                raise OSError('Keychain operation unavailable.')
            if action=='read':
                if not out.value or self.cf.CFDataGetLength(out)!=SIZE:
                    raise ValueError('Invalid Keychain sample.')
                return bytearray((ct.c_ubyte*SIZE).from_address(self.cf.CFDataGetBytePtr(out)))
        finally:
            if out.value:
                self.cf.CFRelease(out)
            for obj in reversed(owned):
                self.cf.CFRelease(obj)

    def add(self,ref,raw):
        self._item(ref,'add',raw)

    def read(self,ref):
        return self._item(ref,'read')

    def remove(self,ref):
        self._item(ref,'remove')


def native_store(folder):
    if sys.platform=='win32':
        return WindowsData(folder)
    if sys.platform=='darwin':
        return MacData()
    return None


def valid_feature(feature):
    import numpy as np
    return (isinstance(feature,np.ndarray) and feature.shape==(25,59) and feature.dtype==np.uint8
            and (feature.sum(axis=1)==144).all())


class Enrollments:
    """A write-ahead deletion marker survives a crash or unavailable OS storage."""
    def __init__(self,db,backend):
        self.db=db
        self.backend=backend
        self.next_check=0
        self.retry=0
        self.warning=''
        with db:
            db.execute('''CREATE TABLE IF NOT EXISTS event_enrollment(
                id INTEGER PRIMARY KEY AUTOINCREMENT,event INTEGER,ref TEXT UNIQUE,
                deadline INTEGER,active INTEGER)''')
        self.sweep(force=True)

    def rows(self,event):
        return self.db.execute('SELECT id,ref,deadline FROM event_enrollment WHERE event=? AND active=1 ORDER BY id',
                               (event,)).fetchall()

    def sweep(self,force=False):
        now=time.time()
        if not force and now<self.next_check:
            return
        self.next_check=now+1
        if self.db.execute('SELECT 1 FROM event_enrollment WHERE active=1 AND deadline<=? LIMIT 1',(now,)).fetchone():
            with self.db as db:
                db.execute('UPDATE event_enrollment SET active=0 WHERE active=1 AND deadline<=?',(now,))
        if now<self.retry and not force:
            return
        self.warning=''
        for key,ref in self.db.execute('SELECT id,ref FROM event_enrollment WHERE active=0').fetchall():
            try:
                self.backend.remove(ref)
            except (ValueError,OSError):
                self.warning='Deletion pending. Check protected storage access. The app will retry.'
                self.retry=now+60
                continue
            with self.db as db:
                db.execute('DELETE FROM event_enrollment WHERE id=?',(key,))

    def shorten(self,event,deadline):
        # Caller commits the plan and its earlier end in one transaction.
        if deadline:
            self.db.execute('UPDATE event_enrollment SET deadline=min(deadline,?) WHERE event=?',
                            (deadline,event))

    def retire(self,event,sample=0):
        with self.db as db:
            db.execute('UPDATE event_enrollment SET active=0 WHERE event=? AND (?=0 OR id=?)',
                       (event,sample,sample))
        self.sweep(force=True)

    def probe(self):
        # Random, throwaway record. Never read a team template or expose a
        # caller-selected reference. Leave a cleanup marker on interruption.
        ref=uuid.uuid4().hex
        value=bytearray(b'PC-TEST-'+bytes.fromhex(ref)).ljust(SIZE,b'\x97')
        with self.db as db:
            db.execute('INSERT INTO event_enrollment(event,ref,deadline,active) VALUES(0,?,0,0)',(ref,))
        try:
            self.backend.add(ref,value)
            result=self.backend.read(ref)
            try:
                if not hmac.compare_digest(result,value):
                    raise ValueError('Protected test record changed.')
            finally:
                result[:]=bytes(len(result))
        finally:
            value[:]=bytes(len(value))
            self.sweep(force=True)
        if self.db.execute('SELECT 1 FROM event_enrollment WHERE ref=?',(ref,)).fetchone():
            raise OSError('Test record cleanup pending.')

    def add(self,event,deadline,feature):
        if not valid_feature(feature) or deadline<=time.time():
            raise ValueError('Invalid sample or deadline.')
        ref=uuid.uuid4().hex
        raw=bytearray(HEADER.pack(b'PCS1',event,deadline,bytes.fromhex(ref)))
        raw.extend(memoryview(feature).cast('B'))
        raw.extend(hashlib.sha256(raw).digest())
        try:
            with self.db as db:
                db.execute('INSERT INTO event_enrollment(event,ref,deadline,active) VALUES(?,?,?,0)',
                           (event,ref,deadline))
            self.backend.add(ref,raw)
            if deadline<=time.time():
                raise ValueError('Event ended during enrollment.')
            with self.db as db:
                db.execute('UPDATE event_enrollment SET active=1 WHERE ref=?',(ref,))
        finally:
            raw[:]=bytes(len(raw))
            self.sweep(force=True)

    def load(self,event):
        import numpy as np
        gallery=[]
        try:
            for _,ref,deadline in self.rows(event):
                if deadline<=time.time():
                    raise ValueError('Enrollment expired.')
                raw=self.backend.read(checked_id(ref))
                try:
                    if len(raw)!=SIZE or not hmac.compare_digest(hashlib.sha256(memoryview(raw)[:-32]).digest(),raw[-32:]):
                        raise ValueError('Damaged sample.')
                    tag,show,end,identifier=HEADER.unpack_from(raw)
                    if tag!=b'PCS1' or show!=event or end<deadline or identifier.hex()!=ref:
                        raise ValueError('Mismatched sample.')
                    feature=np.frombuffer(raw,dtype=np.uint8,count=25*59,offset=HEADER.size).reshape(25,59).copy()
                    gallery.append(feature)
                    if not valid_feature(feature):
                        raise ValueError('Invalid template.')
                finally:
                    raw[:]=bytes(len(raw))
            return gallery
        except Exception:
            for sample in gallery:
                sample.fill(0)
            raise
