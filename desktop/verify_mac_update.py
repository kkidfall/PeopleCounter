"""Offline replacement check. Never targets an installed or working app."""
from pathlib import Path
import plistlib
import runpy
import subprocess
import sys
import tempfile
import hashlib

ROOT=Path(__file__).resolve().parents[1]
dist=ROOT/'dist'
release=dist/'0.9.14'
name='PeopleCounter-macOS-arm64.zip'
helper=release/'People Counter.app/Contents/Resources/app/mac_update.py'
if not helper.is_file() or helper.read_bytes()!=(ROOT/'desktop/mac_update.py').read_bytes():
    raise RuntimeError('Extract the current Mac ZIP in the project first')
update=runpy.run_path(str(helper))
digest=(release/(name+'.sha256')).read_text().split()[0]


def version(bundle):
    return plistlib.loads((bundle/'Contents/Info.plist').read_bytes())['CFBundleShortVersionString']


def launcher_hash(bundle):
    return hashlib.sha256((bundle/update['LAUNCHER']).read_bytes()).hexdigest()


with tempfile.TemporaryDirectory(dir=ROOT/'build') as folder:
    folder=Path(folder)
    old=dist/'0.9.13'/name
    assert hashlib.sha256(old.read_bytes()).hexdigest()==Path(str(old)+'.sha256').read_text().split()[0]
    subprocess.run(['/usr/bin/ditto','-x','-k',old,folder],check=True)
    live=folder/update['BUNDLE']
    assert version(live)=='0.9.13'
    original=launcher_hash(live)

    def busy():
        raise update['UpdateError']('active')

    try:
        update['install'](live,release/name,digest,busy)
    except update['UpdateError'] as error:
        assert str(error)=='active',error
    else:
        raise AssertionError('Busy session did not block replacement')
    assert launcher_hash(live)==original and list(folder.iterdir())==[live]
    backup=update['install'](live,release/name,digest,lambda:None)
    assert version(live)=='0.9.14' and version(backup)=='0.9.13'
    assert (backup.parent/'.people-counter-rollback.json').is_file()
    assert launcher_hash(backup)==original and launcher_hash(live)==launcher_hash(release/live.name)
    subprocess.run(['/usr/bin/codesign','--verify',live],check=True)
    subprocess.run([live/update['LAUNCHER'],'--self-test'],check=True,timeout=90,cwd=folder)
    print('Disposable Mac copy verified. Mock busy refusal, idle swap, old launcher preserved, new self-test passed.')
