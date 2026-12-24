"""Windows driver metadata only. Never activates a media source or reads a frame."""
import ctypes as ct
import re
import uuid


class Scan(list):
    """Index/name/identity rows plus public metadata, never a raw device path in JSON."""
    def __init__(self):
        super().__init__()
        self.details = {}
        self.report = {'checks': [], 'unavailable': []}


def guid(text):
    return (ct.c_ubyte*16).from_buffer_copy(uuid.UUID(text).bytes_le)


def media_foundation():
    """Same source filter and ordering as OpenCV's CAP_MSMF."""
    ole = ct.OleDLL('ole32')
    ole.CoTaskMemFree.restype = ole.CoUninitialize.restype = None
    plat = ct.OleDLL('mfplat')
    mf = ct.OleDLL('mf')
    ptr = ct.c_void_p

    def method(obj, slot, *types):
        table = ct.cast(obj, ct.POINTER(ct.POINTER(ptr))).contents
        return ct.WINFUNCTYPE(ct.c_long, ptr, *types)(table[slot])

    def release(obj):
        if obj:
            method(obj, 2)(obj)

    def string(obj, key):
        value = ptr()
        size = ct.c_uint()
        try:
            # IMFAttributes::GetAllocatedString
            hr = method(obj, 13, ptr, ptr, ptr)(obj, guid(key), ct.byref(value), ct.byref(size))
            return ct.wstring_at(value, size.value) if hr>=0 and value else ''
        finally:
            if value:
                ole.CoTaskMemFree(value)

    attrs, sources, count = ptr(), ct.POINTER(ptr)(), ct.c_uint()
    started = initialized = False
    rows = []
    try:
        try:
            ole.CoInitializeEx(None,0)
            initialized = True
        except OSError as e:
            if (getattr(e,'winerror',0) or 0) & 0xffffffff != 0x80010106:
                raise
        plat.MFStartup(0x20070,0)
        started = True
        plat.MFCreateAttributes(ct.byref(attrs),1)
        # IMFAttributes::SetGUID(MF_DEVSOURCE_ATTRIBUTE_SOURCE_TYPE, ...VIDCAP_GUID)
        if method(attrs,24,ptr,ptr)(attrs,guid('c60ac5fe-252a-478f-a0ef-bc8fa5f7cad3'),
                                    guid('8ac3587a-4ae7-42d8-99e0-0a6013eef90f'))<0:
            raise OSError('Media Foundation filter failed')
        mf.MFEnumDeviceSources(attrs,ct.byref(sources),ct.byref(count))
        for i in range(count.value):
            obj=ptr(sources[i])
            name=string(obj,'60d0e559-52f8-4fa2-bbce-acdb34a8ec01')
            link=string(obj,'58f0aad8-22bf-4f8a-bb3d-d2c4978c6e2f')
            rows.append((i,name,link))
        return rows
    finally:
        if sources:
            for i in range(count.value):
                release(ptr(sources[i]))
            ole.CoTaskMemFree(sources)
        release(attrs)
        if started:
            plat.MFShutdown()
        if initialized:
            ole.CoUninitialize()


def camera_interfaces():
    """Query present KSCATEGORY_VIDEO_CAMERA interfaces and device properties."""
    cfg = ct.WinDLL('cfgmgr32')
    category = guid('e5323777-f976-4f5b-9b55-b94699c46e44')
    size = ct.c_ulong()
    # A hot-plug can invalidate the initial size.
    for _ in range(3):
        if cfg.CM_Get_Device_Interface_List_SizeW(ct.byref(size),category,None,0):
            raise OSError('Could not size device list')
        buf = ct.create_unicode_buffer(size.value+1)
        if not cfg.CM_Get_Device_Interface_ListW(category,None,buf,size.value,0):
            break
    else:
        raise OSError('Could not read device list')

    def prop(function, obj, fmt, pid):
        key=(ct.c_uint32*5).from_buffer_copy(uuid.UUID(fmt).bytes_le+pid.to_bytes(4,'little'))
        value=ct.create_unicode_buffer(2048)
        kind=ct.c_uint()
        length=ct.c_uint(ct.sizeof(value))
        if not function(obj,key,ct.byref(kind),value,ct.byref(length),0) and kind.value==18:
            return value.value
        return ''

    rows=[]
    for path in filter(None,buf[:].split('\0')):
        node=ct.c_ulong()
        instance=prop(cfg.CM_Get_Device_Interface_PropertyW,path,'78c34fc8-104a-4aca-9ea4-524d52996e57',256)
        name=model=maker=''
        if instance and not cfg.CM_Locate_DevNodeW(ct.byref(node),instance,0):
            device=cfg.CM_Get_DevNode_PropertyW
            standard='a45c254e-df1c-4efd-8020-67d146a850e0'
            model=prop(device,node,'540b947e-8b40-45bc-a8a2-6a0b894cbda2',4)
            name=prop(device,node,standard,14) or prop(device,node,standard,2)
            maker=prop(device,node,standard,13)
        rows.append((path,name,model,maker))
    return rows


def identity(path):
    # Interface class GUIDs can differ for the same Plug and Play instance.
    # Keep instance/port and interface suffix. Never deduplicate by product name.
    value=path.casefold().removeprefix('@device:pnp:')
    return re.sub(r'#\{[0-9a-f-]{36}\}(?:\\global)?$', '', value)


def clean(value):
    return ' '.join(value.split())[:90]


def describe(path, name, bus=None):
    friendly,model,maker=bus or ('','','')
    usb=re.search(r'vid_([0-9a-f]{4})&pid_([0-9a-f]{4})',path,re.I)
    driver=clean(name or friendly)
    label=clean(model) or driver or 'Video device'
    extra=[]
    if driver and driver.casefold()!=label.casefold():
        extra.append(driver)
    if maker and clean(maker).casefold() not in label.casefold() and maker.lower() not in ('microsoft','(standard system devices)'):
        extra.append(clean(maker))
    if usb:
        extra.append('USB '+':'.join(usb.groups()).upper())
    return label,' · '.join(extra)


def discover(dshow, msmf=media_foundation, interfaces=camera_interfaces):
    result=Scan()
    def read(name, function):
        try:
            rows=function()
            size=len(rows)
        except (OSError,AttributeError,ValueError):
            rows=[]
            size=None
        result.report['checks'].append(dict(name=name,count=size))
        return rows

    direct=read('DirectShow',dshow)
    media=read('Media Foundation',msmf)
    devices=read('Windows devices',interfaces)
    props={identity(path):(name,model,maker) for path,name,model,maker in devices}
    seen=set()
    # Preserve the original DirectShow indices and keys. MF-only sources get
    # separate logical slots even when a DirectShow source has the same index.
    used={i for i,_,_ in direct}
    for backend,rows in [('dshow',direct),('msmf',media)]:
        for index,name,path in rows:
            token=identity(path)
            if not token or not 0<=index<=99:
                result.report['unavailable'].append(clean(name) or 'Unknown source')
                continue
            if token in seen:
                continue
            label,extra=describe(path,name,props.get(token))
            slot=index
            if backend=='msmf':
                if slot in used:
                    slot=next((n for n in range(100) if n not in used),None)
                if slot is None:
                    result.report['unavailable'].append(label)
                    continue
                used.add(slot)
            seen.add(token)
            result.append((slot,label,path))
            result.details[slot]=dict(backend=backend,captureIndex=index,modelInfo=extra)
    for path,name,model,maker in devices:
        if identity(path) not in seen:
            label,extra=describe(path,name,(name,model,maker))
            result.report['unavailable'].append(' · '.join(filter(None,(label,extra))))
    return result
