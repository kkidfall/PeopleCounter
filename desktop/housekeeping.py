"""Retire only app-created rollback copies with unchanged contents. No executable launch."""
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import stat

VERSION = r'(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}'
APP = 'People Counter.app'
STAMP = '.people-counter-rollback.json'


def version(value):
    if not re.fullmatch(VERSION,value):
        raise ValueError('Invalid version')
    return tuple(map(int,value.split('.')))


def local(path):
    info=path.lstat()
    if (stat.S_ISLNK(info.st_mode) or getattr(info,'st_file_attributes',0)&0x400
            or not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode))):
        raise ValueError('Unexpected link or file type')
    return info


def check_tree(path):
    for p in (path,*path.parents):
        local(p)


def digest(file):
    local(file)
    with file.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def inspect_package(root,mac=False):
    """Require the full packaged file set. Preserve user additions, links and changes."""
    check_tree(root)
    disk=local(root).st_dev
    files={}
    directories=[]
    def scan(folder):
        for path in folder.iterdir():
            info=local(path)
            if info.st_dev!=disk:
                raise ValueError('Nested filesystem')
            if stat.S_ISDIR(info.st_mode):
                scan(path)
            else:
                files[path.relative_to(root).as_posix()]=info
        directories.append(folder)
    scan(root)
    prefix='Contents/Resources/' if mac else ''
    manifest=prefix+'SHA256SUMS'
    extras={manifest}
    if mac:
        extras.update(('Contents/Info.plist','Contents/MacOS/PeopleCounter','Contents/_CodeSignature/CodeResources'))
    else:
        extras.add('Uninstall.exe')
    if not extras<=files.keys():
        raise ValueError('Incomplete package')
    expected={}
    for line in (root/manifest).read_text(encoding='utf-8').splitlines():
        value,name=line.split('  ',1)
        expected[prefix+name]=value
    if prefix+'app/entry.py' not in expected or files.keys()!=expected.keys()|extras:
        raise ValueError('Modified installation')
    actual={n:digest(root/n) for n in extras}
    actual['directories']=sorted(p.relative_to(root).as_posix() for p in directories)
    for name,checksum in expected.items():
        if digest(root/name)!=checksum:
            raise ValueError('Modified payload')
    return actual,files,directories


def retire_package(path,seal,mac=False):
    actual,files,dirs=inspect_package(path,mac)
    if actual!=seal:
        raise ValueError('Changed rollback')
    for name,info in files.items():
        current=local(path/name)
        if not os.path.samestat(current,info) or current.st_mtime_ns!=info.st_mtime_ns:
            raise ValueError('Installation changed')
    # A locked Windows executable must stop retirement before any other deletion.
    first='Contents/MacOS/PeopleCounter' if mac else 'People Counter.exe'
    if first not in files:
        raise ValueError('Missing launcher')
    for name in [first,*sorted(files.keys()-{first})]:
        (path/name).unlink()
    for folder in dirs:
        folder.rmdir()


def mac_backup(live,backup,previous,new):
    """Only a successful swap can enroll a backup. Keep the one just created."""
    if live.name!=APP or live.parent!=backup.parent.parent or backup.name!=APP:
        return
    if previous>=new or not live.is_dir():
        return
    seal,_,_=inspect_package(backup,True)
    record=dict(before=list(previous),after=list(new),seal=seal)
    with (backup.parent/STAMP).open('x',encoding='utf-8') as file:
        json.dump(record,file)
    for folder in live.parent.glob('People Counter backup *'):
        match=re.fullmatch(r'People Counter backup ('+VERSION+r')-[a-z0-9_]{8}',folder.name)
        if folder==backup.parent or not match or version(match[1])>=previous:
            continue
        try:
            local(folder)
            if {p.name for p in folder.iterdir()}!={APP,STAMP}:
                continue
            stamp=folder/STAMP
            local(stamp)
            old=json.loads(stamp.read_text(encoding='utf-8'))
            if old['before']!=list(version(match[1])) or old['after']>list(previous):
                continue
            target=folder/APP
            local(target)
            local(target/'Contents')
            info=target/'Contents/Info.plist'
            local(info)
            meta=plistlib.loads(info.read_bytes())
            if meta.get('CFBundleIdentifier')!='local.peoplecounter.desktop' or meta.get('CFBundleShortVersionString')!=match[1]:
                continue
            retire_package(target,old['seal'],True)
            stamp.unlink()
            folder.rmdir()
        except (ValueError,OSError,KeyError,TypeError,plistlib.InvalidFileException):
            continue


def windows_close(root,home):
    """Enroll only stock per-user NSIS installs after a normal desktop session."""
    import winreg
    import ctypes
    programs=Path(os.environ['LOCALAPPDATA'])/'Programs'
    if root.parent!=programs or not root.name.startswith('PeopleCounter-'):
        return
    check_tree(root)
    check_tree(home)
    current=root.name.removeprefix('PeopleCounter-')
    version(current)
    settings=r'Software\LocalPeopleCounter'
    uninstall='Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\LocalPeopleCounter-'
    user=winreg.HKEY_CURRENT_USER
    def value(key,name):
        with winreg.OpenKey(user,key,0,winreg.KEY_READ|winreg.KEY_WOW64_32KEY) as handle:
            return winreg.QueryValueEx(handle,name)[0]
    def registered(v):
        path=programs/('PeopleCounter-'+v)
        local(path)
        return (value(uninstall+v,'DisplayVersion')==v and
                value(uninstall+v,'UninstallString')=='"'+str(path/'Uninstall.exe')+'"')
    if value(settings,'Current')!=str(root) or not registered(current):
        return
    folder=home/'managed-versions'
    folder.mkdir(exist_ok=True)
    local(folder)
    def links(v):
        for number in (2,16):  # current user's Start Menu Programs and Desktop
            text=ctypes.create_unicode_buffer(260)
            if ctypes.windll.shell32.SHGetFolderPathW(None,number,None,0,text)==0:
                directory=Path(text.value)
                check_tree(directory)
                yield directory/('People Counter '+v+'.lnk')
    receipt=folder/(current+'.json')
    if not receipt.exists():
        seal,_,_=inspect_package(root)
        with receipt.open('x',encoding='utf-8') as f:
            json.dump(dict(seal=seal,links=[digest(p) for p in links(current) if p.is_file()]),f)
    else:
        return
    prior=[]
    for f in folder.glob('*.json'):
        if re.fullmatch(VERSION,f.stem) and version(f.stem)<version(current):
            try:
                if registered(f.stem):
                    prior.append(f.stem)
            except (ValueError,OSError):
                continue
    for v in sorted(prior,key=version)[:-1]:
        try:
            stamp=folder/(v+'.json')
            local(stamp)
            old=json.loads(stamp.read_text(encoding='utf-8'))
            if not registered(v) or value(settings,'Current')!=str(root):
                continue
            retire_package(programs/('PeopleCounter-'+v),old['seal'])
            winreg.DeleteKeyEx(user,uninstall+v,winreg.KEY_WOW64_32KEY)
            for link in links(v):
                if link.is_file() and digest(link) in old['links']:
                    link.unlink()
            stamp.unlink()
        except (ValueError,OSError,KeyError,TypeError):
            continue
