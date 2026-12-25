"""Offline updater for the Apple Silicon ZIP. No self-download or shell."""
import ctypes
import hashlib
import http.client
import os
from pathlib import Path
import plistlib
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import zipfile

BUNDLE = 'People Counter.app'
IDENTIFIER = 'local.peoplecounter.desktop'
LAUNCHER = 'Contents/MacOS/PeopleCounter'
MAX_SIZE = 1024 * 1024 * 1024


class UpdateError(Exception):
    pass


def version(info):
    value = info.get('CFBundleShortVersionString')
    if (info.get('CFBundleIdentifier') != IDENTIFIER or
            info.get('CFBundleExecutable') != 'PeopleCounter' or
            not isinstance(value,str) or not re.fullmatch(r'(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}',value)):
        raise UpdateError('Choose an official project build of People Counter for Apple Silicon.')
    return tuple(map(int,value.split('.')))


def check_zip(file, expected, current):
    if not re.fullmatch('[0-9a-fA-F]{64}',expected):
        raise UpdateError('Enter a trusted SHA-256 checksum.')
    with file.open('rb') as stream:
        if hashlib.file_digest(stream,'sha256').hexdigest() != expected.lower():
            raise UpdateError('The SHA-256 does not match. The app was left unchanged.')
    with zipfile.ZipFile(file) as z:
        seen=set()
        total=0
        for item in z.infolist():
            name=item.filename
            total+=item.file_size
            if (not name.startswith(BUNDLE+'/Contents/') or set(name.split('/')) & {'','..','.'}
                    or any(c in name for c in ('\\',':','\0')) or name.casefold() in seen
                    or not stat.S_ISREG(item.external_attr>>16) or item.flag_bits & 1
                    or total>MAX_SIZE or len(seen)>=20000):
                raise UpdateError('Unexpected archive layout. Use the original Mac ZIP.')
            seen.add(name.casefold())
        info=z.getinfo(BUNDLE+'/Contents/Info.plist')
        if info.file_size>65536:
            raise UpdateError('Invalid app metadata.')
        release=version(plistlib.loads(z.read(info)))
        if release<=current:
            raise UpdateError('Choose a newer version of People Counter.')
        with z.open(BUNDLE+'/'+LAUNCHER) as binary:
            if binary.read(8)!=bytes.fromhex('cffaedfe0c000001'):
                raise UpdateError('This update needs an Apple Silicon launcher.')
        return release


def stop_backend(pid):
    if pid<=1:
        raise UpdateError('Close and reopen People Counter first.')
    os.kill(pid,0)
    conn=http.client.HTTPConnection('127.0.0.1',8766,timeout=5)
    try:
        conn.request('POST','/prepare-update',b'{"confirm":"update"}',
                     {'Content-Type':'application/json','Origin':'http://127.0.0.1:8766'})
        if conn.getresponse().status!=200:
            raise UpdateError('Stop all sessions and disable schedules before updating.')
    finally:
        conn.close()
    for _ in range(150):
        try:
            os.kill(pid,0)
        except ProcessLookupError:
            return
        time.sleep(.1)
    raise UpdateError('The old counter is still running. Close it and try again.')


def swap(a,b):
    # Darwin sys/stdio.h. RENAME_SWAP exchanges two existing directories atomically.
    rename=ctypes.CDLL(None,use_errno=True).renamex_np
    rename.argtypes=[ctypes.c_char_p,ctypes.c_char_p,ctypes.c_uint]
    if rename(os.fsencode(a),os.fsencode(b),2):
        raise UpdateError('Cannot exchange apps here. Use a writable local folder on this Mac.')


def copy_quarantine(source,target):
    # macOS Python does not supply the Linux os.*xattr API. Keep the system
    # download marker, even if an archiver omits it from the extracted folder.
    tool='/usr/bin/xattr'
    attr='com.apple.quarantine'
    if attr in subprocess.check_output([tool,source],text=True).splitlines():
        value=subprocess.check_output([tool,'-px',attr,source],text=True)
        subprocess.run([tool,'-wx',attr,''.join(value.split()),target],check=True)


def install(live,source,expected,stop):
    if sys.platform!='darwin' or live.is_symlink() or live.suffix!='.app':
        raise UpdateError('Open People Counter from a writable local folder on your Mac.')
    current=version(plistlib.loads((live/'Contents/Info.plist').read_bytes()))
    if source.is_symlink() or not source.is_file() or source.suffix.lower()!='.zip' or source.stat().st_size>MAX_SIZE:
        raise UpdateError('Select the original local Mac release ZIP.')
    from runpy import run_path
    mark_backup=run_path(str(Path(__file__).with_name('housekeeping.py')))['mac_backup']
    prefix='People Counter backup '+'.'.join(map(str,current))+'-'
    work=Path(tempfile.mkdtemp(prefix=prefix,dir=live.parent))
    candidate=work/BUNDLE
    staged=work/'update.zip'
    # Cleanup only failed staging. Keep the immediate rollback after a successful exchange.
    try:
        subprocess.run(['/usr/bin/ditto','--qtn',source,staged],check=True)
        copy_quarantine(source,staged)
        release=check_zip(staged,expected,current)
        subprocess.run(['/usr/bin/ditto','-x','-k','--qtn',staged,work],check=True)
        copy_quarantine(staged,candidate)
        if (version(plistlib.loads((candidate/'Contents/Info.plist').read_bytes()))!=release or
                not os.access(candidate/LAUNCHER,os.X_OK)):
            raise UpdateError('Incomplete Mac app.')
        subprocess.run(['/usr/bin/codesign','--verify',candidate],check=True)
        staged.unlink()
        stop()
        swap(live,candidate)
    except Exception:
        shutil.rmtree(work,ignore_errors=True)
        raise
    try:
        mark_backup(live,candidate,current,release)
    except Exception:
        pass  # A failed housekeeping pass must never discard the new backup.
    return candidate


if __name__=='__main__':
    try:
        bundle=Path(__file__).resolve().parents[3]
        install(bundle,Path(sys.argv[1]),sys.argv[2],lambda:stop_backend(int(sys.argv[3])))
    except UpdateError as exc:
        print(exc)
        sys.exit(1)
    except Exception:
        print('Update failed. Check the original ZIP, available space and folder permissions.')
        sys.exit(1)
