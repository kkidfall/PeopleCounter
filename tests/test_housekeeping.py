"""All files and registry values are disposable test doubles."""
import ctypes
import hashlib
import os
from pathlib import Path
import plistlib
import sys
import tempfile
import unittest
from unittest.mock import patch, MagicMock

from desktop.housekeeping import APP, STAMP, inspect_package, mac_backup, retire_package, windows_close


def write(file,data=b'app'):
    file.parent.mkdir(parents=True,exist_ok=True)
    file.write_bytes(data)


def package(root,mac_version=None):
    base=root
    payload=['app/entry.py']
    if mac_version:
        base=root/'Contents/Resources'
        write(root/'Contents/Info.plist',plistlib.dumps(dict(CFBundleIdentifier='local.peoplecounter.desktop',
              CFBundleShortVersionString=mac_version)))
        write(root/'Contents/MacOS/PeopleCounter')
        write(root/'Contents/_CodeSignature/CodeResources')
    else:
        payload.append('People Counter.exe')
        write(root/'Uninstall.exe')
    for name in payload:
        write(base/name)
    sha=hashlib.sha256(b'app').hexdigest()
    write(base/'SHA256SUMS',''.join(sha+'  '+n+'\n' for n in payload).encode())
    return root


class Retention(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir='.')
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name).resolve()

    def backup(self,n):
        live=self.path/APP
        live.mkdir(exist_ok=True)
        v=f'0.9.{n}'
        folder=self.path/('People Counter backup '+v+'-ab12cd34')
        mac_backup(live,package(folder/APP,v),(0,9,n),(0,9,n+1))
        self.assertTrue((folder/STAMP).exists())
        return folder

    def test_mac_only_enrolled_unchanged_backup_retires(self):
        legacy=self.path/'People Counter backup 0.9.9-abc12345'
        package(legacy/APP,'0.9.9')
        changed=self.backup(10)
        write(changed/APP/'Contents/MacOS/PeopleCounter',b'changed')
        old=self.backup(11)
        recent=self.backup(12)
        self.assertTrue(legacy.exists() and changed.exists() and recent.exists())
        self.assertFalse(old.exists())

    def test_windows_inventory_and_links(self):
        root=package(self.path/'installed')
        seal=inspect_package(root)[0]
        note=root/'personal.txt'
        write(note)
        with self.assertRaises(ValueError):
            retire_package(root,seal)
        note.unlink()
        note.symlink_to(root/'app/entry.py')
        with self.assertRaises(ValueError):
            retire_package(root,seal)
        note.unlink()
        write(root/'Uninstall.exe',b'changed')
        with self.assertRaises(ValueError):
            retire_package(root,seal)
        self.assertTrue((root/'People Counter.exe').exists())

    def test_windows_keeps_current_previous_and_unregistered(self):
        reg=MagicMock(KEY_READ=1,KEY_WOW64_32KEY=2)
        home=self.path/'home'
        home.mkdir()
        def path(v):
            return self.path/'Programs'/('PeopleCounter-'+v)
        def query(key,name):
            if name=='Current':
                return (str(current),)
            v=key.split('-')[-1]
            return (v if name=='DisplayVersion' else '"'+str(path(v)/'Uninstall.exe')+'"',)
        reg.OpenKey.side_effect=lambda u,k,*args:MagicMock(__enter__=lambda self:k)
        reg.QueryValueEx.side_effect=query
        package(path('0.9.8'))
        with patch.dict(os.environ,LOCALAPPDATA=str(self.path)),patch.dict(sys.modules,winreg=reg), \
                patch.object(ctypes,'windll',MagicMock(),create=True):
            for v in ['0.9.9','0.9.10','0.9.11']:
                current=package(path(v))
                windows_close(current,home)
                windows_close(current,home)
        self.assertFalse(path('0.9.9').exists())
        reg.DeleteKeyEx.assert_called_once()
        for v in ['0.9.8','0.9.10','0.9.11']:
            self.assertTrue(path(v).exists())
