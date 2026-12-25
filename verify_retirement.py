"""Exercise rollback cleanup with disposable copies of full packages, entirely offline."""
from pathlib import Path
import plistlib
from runpy import run_path
import shutil
from tempfile import TemporaryDirectory
import sys

from build_installers import DIST,ROOT,VERSION
from build_retention import APP


def check(stage):
    stage=stage.resolve()
    build=ROOT/'build'
    assert stage.parent.parent==build and stage.name=='payload'
    assert stage.parent.name.startswith('windows-')
    mac=DIST/APP
    helper=mac/'Contents/Resources/app/housekeeping.py'
    assert (stage/'app/housekeeping.py').read_bytes()==helper.read_bytes()==(ROOT/'desktop/housekeeping.py').read_bytes()
    api=run_path(str(helper))
    version=api['version']
    current=version(VERSION)
    older=[]
    for path in (ROOT/'dist').iterdir():
        if path.is_symlink() or not (path/APP).is_dir():
            continue
        try:
            number=version(path.name)
        except ValueError:
            continue
        if number<current:
            older.append((number,path))
    older.sort()
    if len(older)<2:
        print('Skip full rollback rotation. Fewer than two old Mac fixtures available.')
        return
    with TemporaryDirectory(dir=build) as work:
        folder=Path(work)
        live=shutil.copytree(mac,folder/APP,symlinks=True)
        folders=[]
        for (before,p),after in zip(older[-2:],(older[-1][0],current)):
            work=folder/('People Counter backup '+p.name+'-ab123xyz')
            candidate=shutil.copytree(p/APP,work/APP,symlinks=True)
            meta=plistlib.loads((candidate/'Contents/Info.plist').read_bytes())
            assert meta['CFBundleShortVersionString']==p.name
            api['mac_backup'](live,candidate,before,after)
            assert (work/api['STAMP']).is_file()
            folders.append(work)
        assert not folders[0].exists() and (folders[1]/APP).is_dir()
        api['inspect_package'](folders[1]/APP,True)
        api['inspect_package'](live,True)
        print('Mac package copies verified. Retired',older[-2][1].name,'and kept',older[-1][1].name,'with',VERSION)
        # The real Windows uninstaller is generated on installation. Never execute it here.
        target=shutil.copytree(stage,folder/'WindowsFixture',symlinks=True)
        with (target/'Uninstall.exe').open('xb') as output:
            output.write(b'fixture')
        seal,files,_=api['inspect_package'](target)
        note=target/'my-test-file.txt'
        with note.open('x') as output:
            output.write('retain the whole tree')
        try:
            api['retire_package'](target,seal)
        except ValueError:
            pass
        else:
            raise AssertionError('Extra file did not protect the package')
        assert note.exists() and (target/'People Counter.exe').exists()
        note.unlink()
        api['retire_package'](target,seal)
        assert not target.exists()
        print('Windows staging copy with mock uninstaller.',len(files),'files verified. Extra file protected the tree.')


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Run with assertions enabled')
    check(Path(sys.argv[1]))
