"""Offline cross-assembly. Requires only verified local inputs and native packaging tools."""
import argparse
import base64
import csv
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import plistlib
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import zipfile

from build_desktop import ROOT, resources
import detector
from desktop.fetch import DOWNLOADS, LOCK, verify
from desktop.icon import icon

HERE = ROOT/'desktop'
VERSION = '0.9.17'
WIN_SETUP = f'PeopleCounter-{VERSION}-win-x64.exe'
ELECTRON = 'electron-v45.8.2-win32-x64.zip'
ELECTRON_SHA = '995589212d0daceb6e37e828dcc565765c343aba9bf2b7acbc4f912c8b1be3b3'
ELECTRON_FILES = ('main.cjs','preload.cjs','protocol.cjs','bundle.cjs')
DIST = ROOT/'dist'/VERSION
MODULES = ('quality alignment operating reports agreement app association calibrate counter dashboard detector devices fleet floor auto_align walk_align booth projection venue visits spatial rehearsal health staff_review show_staff daily event_report event_archive station_lab monitor faults awake viewcheck headline backup alerts cameraview problems sightline placement '
           'passage station steady tracking trends windows_devices workers').split()
OMIT = {'site-packages','__pycache__','ensurepip','venv','idlelib','turtledemo','tkinter','test'}


def digest(file):
    with file.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def transfer(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    with dst.open('xb') as out:
        shutil.copyfileobj(src, out)
    dst.chmod(0o644)


def copy(src, dst):
    with src.open('rb') as stream:
        transfer(stream, dst)


def allowed(name):
    path = PurePosixPath(name)
    if (not path.parts or '..' in path.parts or path.is_absolute() or
            any(c in name for c in ('\\', ':', '\n', '\r', '"', '$', '\x00'))):
        raise ValueError(f'Unexpected archive path {name!r}')
    return path


def unpack_zip(file, dest):
    with zipfile.ZipFile(file) as archive:
        for item in archive.infolist():
            path = allowed(item.filename)
            if item.is_dir():
                continue
            if stat.S_ISLNK(item.external_attr >> 16) or path.parts[0].endswith('.data'):
                raise ValueError('Unexpected wheel layout')
            with archive.open(item) as stream:
                transfer(stream, dest/path)


def linux_engine(file, dest):
    with tarfile.open(file, 'r:gz') as archive:
        for item in archive:
            path = allowed(item.name)
            if not item.isfile() or path.parts[0]!='python':
                continue
            relative = path.relative_to('python')
            if relative.parts[:2] == ('lib','python3.11'):
                if OMIT.intersection(relative.parts) or relative.name.startswith('_tkinter'):
                    continue
            elif str(relative) not in ('bin/python3.11','lib/libpython3.11.so.1.0',
                                       'lib/libpython3.so','lib/libncursesw.so.6'):
                continue
            with archive.extractfile(item) as stream:
                transfer(stream,dest/relative)
    (dest/'bin/python3.11').chmod(0o755)


def mac_engine(dest, packages):
    if (sys.platform != 'darwin' or platform.machine() != 'arm64'
            or sys.version_info[:3] != (3,12,14) or
            Path(sys.prefix).resolve() != ROOT/'.venv-mac-retry'):
        raise ValueError('Use the verified local .venv-mac-retry Python 3.12.14 for this Mac test.')
    binary = Path(sys.executable).resolve()
    copy(binary, dest/'bin/python3.12')
    (dest/'bin/python3.12').chmod(0o755)
    std = Path(sys.base_prefix)/'lib/python3.12'
    for folder, dirs, files in os.walk(std):
        dirs[:] = [d for d in dirs if d not in OMIT and not d.startswith('config-')]
        for name in files:
            if name.endswith('.py') or name in ('LICENSE.txt','codex-rejected-cas.pem') or (name.endswith('.so') and not name.startswith('_tkinter')):
                file = Path(folder)/name
                copy(file, dest/'lib/python3.12'/file.relative_to(std))
    # Select files from the five installed distribution manifests. Do not
    # copy the managed environment, executable entry points or its site packages.
    site = Path(sys.prefix)/'lib/python3.12/site-packages'
    for line in (ROOT/'requirements.txt').read_text().splitlines():
        name, version = line.split('==')
        if name=='openvino':
            version = '2026.5.1'
        record = site/(name.replace('-','_')+'-'+version+'.dist-info')/'RECORD'
        with record.open() as f:
            for name, checksum, length in csv.reader(f):
                if name.startswith('../../../bin/') or name.endswith('.pyc'):
                    continue
                rel = allowed(name)
                src = site/rel
                if src.is_symlink():
                    raise ValueError('Unexpected symlink in wheel')
                if checksum:
                    expected = 'sha256='+base64.urlsafe_b64encode(bytes.fromhex(digest(src))).decode().rstrip('=')
                    if checksum != expected or src.stat().st_size != int(length):
                        raise ValueError('Installed file changed '+name)
                elif src != record:
                    raise ValueError('Unverified package file '+name)
                copy(src,packages/rel)


def windows_shell(dest):
    directory=DOWNLOADS.parent/'electron'
    checksum=ELECTRON_SHA+' *'+ELECTRON
    if checksum not in (directory/'SHASUMS256.txt').read_text().splitlines():
        raise ValueError('Electron release checksum mismatch')
    with zipfile.ZipFile(verify(directory/ELECTRON,ELECTRON_SHA)) as runtime:
        for item in runtime.infolist():
            rel=allowed(item.filename)
            if item.is_dir() or str(rel)=='resources/default_app.asar':
                continue
            if stat.S_ISLNK(item.external_attr>>16):
                raise ValueError('Unexpected Electron symlink')
            with runtime.open(item) as src:
                transfer(src,dest/('People Counter.exe' if str(rel)=='electron.exe' else rel))
    application=dest/'resources/app'
    for name in ELECTRON_FILES:
        copy(HERE/'electron'/name,application/name)
    (application/'package.json').write_text(json.dumps(dict(name='people-counter',
        productName='People Counter',version=VERSION,main='main.cjs',private=True,
        desktopProtocol=2,payload={p.relative_to(dest/'app').as_posix():digest(p)
            for p in sorted((dest/'app').rglob('*')) if p.is_file()})))


def stage(system, dest):
    detector.verify()
    engine, packages, app = dest/'engine',dest/'packages',dest/'app'
    if system == 'mac':
        mac_engine(engine, packages)
    else:
        entries = json.loads(LOCK.read_text())[system]
        pins = (ROOT/'requirements.txt').read_text().splitlines()
        if len(entries) != 1+len(pins):
            raise ValueError('Expected a Python runtime and all pinned wheels')
        for i, item in enumerate(entries):
            file = verify(DOWNLOADS/allowed(item['file']), item['sha256'])
            if not i:
                if system == 'linux':
                    linux_engine(file, engine)
                else:
                    unpack_zip(file, engine)
            else:
                name, version = pins[i-1].split('==')
                if not file.name.startswith(name.replace('-','_')+'-'+version+'-'):
                    raise ValueError('Production pins changed')
                unpack_zip(file, packages)
    for module in MODULES:
        copy(ROOT/(module+'.py'), app/(module+'.py'))
    for src, folder in resources():
        copy(src, app/folder/src.name)
    for name in ('entry.py','port-busy.html'):
        copy(HERE/name, app/name)
    if system in ('mac','windows'):
        for name in ('github_updates.py','housekeeping.py'):
            copy(HERE/name,app/name)
        copy(ROOT/'GITHUB-UPDATES.md',dest/'GITHUB-UPDATES.md')
    policy = app/'policy'/('Intel Corporation' if system=='windows' else 'intel')
    policy.mkdir(parents=True)
    (policy/'openvino_telemetry').write_text('0\n')
    for name in ('TRACKING.md','MULTI.md','SOURCES.md','STUDIO.md','feeds.example.json'):
        copy(ROOT/name,dest/name)
    if system=='mac':
        copy(HERE/'mac_update.py',app/'mac_update.py')
    copy(HERE/'QUICKSTART.txt',dest/'QUICKSTART.txt')
    ext = {'windows':'ico','linux':'png','mac':'icns'}[system]
    (dest/('counter.'+ext)).write_bytes(icon(system))
    if system=='windows':
        windows_shell(dest)
    if system == 'linux':
        copy(HERE/'PeopleCounter',dest/'PeopleCounter')
        (dest/'PeopleCounter').chmod(0o755)
    # Preserve the upstream notices alongside the modules and supply the
    # model's Apache 2.0 text with the attribution in SOURCES.md.
    copy(next(packages.glob('openvino-*.dist-info/**/LICENSE')),dest/'MODEL-LICENSE.txt')
    (dest/'SHA256SUMS').write_text(''.join(
        f'{digest(p)}  {p.relative_to(dest).as_posix()}\n' for p in sorted(dest.rglob('*')) if p.is_file()))


def windows(work):
    target = work/'payload'
    stage('windows',target)
    commands = []
    for path in sorted(target.rglob('*'),reverse=True):
        rel = str(path.relative_to(target)).replace('/','\\')
        op = 'Delete' if path.is_file() else 'RMDir'
        commands.append(f'{op} "$INSTDIR\\{rel}"')
    remove = work/'remove.nsh'
    remove.write_text('\n'.join(commands)+'\n')
    outfile = work/WIN_SETUP
    subprocess.run(['makensis','-V2','-DVERSION='+VERSION,'-DOUTFILE='+str(outfile),'-DPAYLOAD='+str(target),
                    '-DREMOVE_LIST='+str(remove),str(HERE/'setup.nsi')],check=True)
    return outfile


def tar_gz(folder, output):
    def control(info):
        info.uid = info.gid = 0
        info.uname = info.gname = 'root'
        info.mode = 0o755 if info.isdir() or info.mode & 0o111 else 0o644
        return info
    with tarfile.open(output,'w:gz',format=tarfile.GNU_FORMAT,compresslevel=5) as tar:
        tar.add(folder,arcname='.',filter=control)


def debian_archive(output, control, data):
    # Debian 2.0 is a portable ar container with three ordered members.
    with output.open('xb') as stream:
        stream.write(b'!<arch>\n')
        for name, src in [('debian-binary',None),('control.tar.gz',control),('data.tar.gz',data)]:
            size = src.stat().st_size if src else 4
            header = f'{name:<16}{0:<12}{0:<6}{0:<6}{"100644":<8}{size:<10}`\n'
            stream.write(header.encode('ascii'))
            if src:
                with src.open('rb') as f:
                    shutil.copyfileobj(f,stream)
            else:
                stream.write(b'2.0\n')
            if size % 2:
                stream.write(b'\n')


def linux(work):
    root = work/'root'
    target = root/'opt/people-counter'
    stage('linux',target)
    copy(HERE/'people-counter.desktop',root/'usr/share/applications/people-counter.desktop')
    control = work/'control'
    control.mkdir()
    size = sum((p.stat().st_size+1023)//1024 for p in root.rglob('*') if p.is_file())
    (control/'control').write_text(f"""Package: people-counter
Version: {VERSION}
Architecture: amd64
Section: utils
Priority: optional
Maintainer: Local Test Build <local@localhost.invalid>
Installed-Size: {size}
Depends: libc6 (>= 2.35), libcrypt1, libgcc-s1, libstdc++6, libgl1, libglib2.0-0, libx11-6, libxext6, libxrender1, libxcb1, libsm6, libice6, libxkbcommon0, libfontconfig1, libdbus-1-3, libzstd1, zlib1g, xdg-utils
Description: Local webcam and booth counter (test build)
 Desktop dashboard for anonymous entries and exits on this computer.
""")
    tar_gz(control,work/'control.tar.gz')
    tar_gz(root,work/'data.tar.gz')
    outfile = work/f'people-counter_{VERSION}_amd64.deb'
    debian_archive(outfile,work/'control.tar.gz',work/'data.tar.gz')
    return outfile


def mac(work):
    # Add the .app suffix inside the archive only. A Finder-managed project
    # can otherwise attach bundle metadata while the build is still in flight.
    bundle = work/'bundle'
    contents = bundle/'Contents'
    stage('mac',contents/'Resources')
    (contents/'MacOS').mkdir()
    subprocess.run(['clang','-Os','-arch','arm64','-mmacosx-version-min=14.0',
                    '-fmodules-cache-path='+str(work/'modules'),str(HERE/'launch.m'),
                    '-fobjc-arc','-framework','Cocoa','-framework','WebKit','-framework','UniformTypeIdentifiers',
                    '-o',str(contents/'MacOS/PeopleCounter')],check=True)
    info = dict(CFBundleDisplayName='People Counter',CFBundleName='People Counter',
                CFBundleExecutable='PeopleCounter',CFBundleIdentifier='local.peoplecounter.desktop',
                CFBundleVersion='33',CFBundleShortVersionString=VERSION,CFBundlePackageType='APPL',
                CFBundleIconFile='counter.icns',LSMinimumSystemVersion='14.0',
                NSHighResolutionCapable=True,
                NSAppTransportSecurity={'NSExceptionDomains': {
                    '127.0.0.1': {'NSExceptionAllowsInsecureHTTPLoads': True}}},
                NSCameraUsageDescription='Count entries and exits using a local camera you start. Nothing is sent unless you connect GameReady.')
    (contents/'Info.plist').write_bytes(plistlib.dumps(info))
    # Finder can add FinderInfo to a newly created .app folder. Only clear
    # that resource metadata from this newly assembled bundle's top level.
    if 'com.apple.FinderInfo' in subprocess.check_output(['xattr',str(bundle)],text=True).splitlines():
        subprocess.run(['xattr','-d','com.apple.FinderInfo',str(bundle)], check=True)
    subprocess.run(['codesign','--sign','-','--timestamp=none',str(bundle)],check=True)
    subprocess.run(['codesign','--verify',str(bundle)],check=True)
    return bundle


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('platform',choices=['windows','linux','mac'])
    system = parser.parse_args().platform
    build = ROOT/'build'
    build.mkdir(exist_ok=True)
    DIST.mkdir(parents=True,exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=system+'-',dir=build))
    print('Private staging directory',work,flush=True)
    os.environ.update(TMPDIR=str(work),CLANG_MODULE_CACHE_PATH=str(work/'modules'))
    result = {'linux':linux,'windows':windows,'mac':mac}[system](work)
    if result.is_dir():
        out = work/'PeopleCounter-macOS-arm64.zip'
        with zipfile.ZipFile(out,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=5) as archive:
            for path in sorted(result.rglob('*')):
                if path.is_file():
                    archive.write(path, Path('People Counter.app')/path.relative_to(result))
        result = out
    target = DIST/result.name
    if target.exists():
        raise FileExistsError('Move prior build before replacing '+str(target))
    result.rename(target)
    checksum = digest(target)
    (DIST/(target.name+'.sha256')).write_text(checksum+'  '+target.name+'\n')
    print(target,checksum)


if __name__=='__main__':
    main()
