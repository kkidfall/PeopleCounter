"""Offline artifact audit for the current private desktop builds. No installers executed."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import tarfile
import zipfile

from build_installers import DIST, HERE, ROOT, MODULES, VERSION, WIN_SETUP, ELECTRON_FILES, digest, resources
from desktop.fetch import verify, DOWNLOADS, LOCK


def manifest(data):
    entries = {}
    for line in data.decode().splitlines():
        h, name = line.split('  ',1)
        if (name in entries or '..' in Path(name).parts or name.startswith('/')
                or name.startswith(('.local/','references/','app/__pycache__/','app/benchmark/','app/tests/'))):
            raise ValueError(name)
        if name.endswith(('.webm','.sqlite3','.mpg','.onnx')):
            raise ValueError('Unexpected recording or local data '+name)
        entries[name] = h
    for name in ('STUDIO.md','SOURCES.md'):
        assert entries[name]==digest(ROOT/name)
    for name in ('haarcascade_frontalface_default.xml','haarcascade_eye.xml'):
        assert 'packages/cv2/data/'+name in entries
    for module in MODULES:
        assert digest(ROOT/(module+'.py')) == entries['app/'+module+'.py']
    for name in ('entry.py','port-busy.html'):
        assert digest(HERE/name) == entries['app/'+name]
    for src, dest in resources():
        assert digest(src) == entries['app/'+dest+'/'+src.name]
    return entries


def check_wheels(entries, target):
    # NumPy includes a compiled template helper and OpenVINO ships a tools
    # directory. Check every byte against the verified wheels, by path.
    expected = {}
    for item in json.loads(LOCK.read_text())[target][1:]:
        with zipfile.ZipFile(verify(DOWNLOADS/item['file'],item['sha256'])) as z:
            for member in z.infolist():
                if not member.is_dir():
                    expected['packages/'+member.filename] = hashlib.sha256(z.read(member)).hexdigest()
    assert expected == {k:v for k,v in entries.items() if k.startswith('packages/')}


def windows(stage):
    # No Windows execution on a Mac. Check the compiled installer format
    # and the staging tree that was passed to NSIS.
    data = (DIST/WIN_SETUP).read_bytes()
    assert data[:2]==b'MZ' and b'NullsoftInst' in data
    assert (stage/'packages/openvino/libs/openvino_intel_cpu_plugin.dll').is_file()
    for name in ELECTRON_FILES:
        verify(stage/'resources/app'/name,digest(HERE/'electron'/name))
    package=json.loads((stage/'resources/app/package.json').read_text())
    for name in ('github_updates.py','housekeeping.py'):
        assert digest(HERE/name)==package['payload'][name]
    assert package['version']==VERSION and package['desktopProtocol']==2
    assert package['payload']=={p.relative_to(stage/'app').as_posix():digest(p)
                                for p in (stage/'app').rglob('*') if p.is_file()}
    assert not (stage/'resources/default_app.asar').exists()
    assert (stage/'LICENSES.chromium.html').is_file() and (stage/'LICENSE').is_file()
    exe = (stage/'People Counter.exe').read_bytes()
    pe = int.from_bytes(exe[60:64],'little')
    assert exe[pe:pe+6] == b'PE\0\0\x64\x86'
    entries = manifest((stage/'SHA256SUMS').read_bytes())
    check_wheels(entries, 'windows')
    for name, sha in entries.items():
        verify(stage/name,sha)
    print('NSIS header and x64 staging tree verified',len(entries),'files')


def mac():
    with zipfile.ZipFile(DIST/'PeopleCounter-macOS-arm64.zip') as z:
        prefix = 'People Counter.app/Contents/'
        assert all(n.startswith(prefix) for n in z.namelist())
        assert not z.testzip()
        for n in ('MacOS/PeopleCounter','Resources/engine/bin/python3.12'):
            assert (z.getinfo(prefix+n).external_attr>>16)&0o111
        entries = manifest(z.read(prefix+'Resources/SHA256SUMS'))
        for name in ('github_updates.py','housekeeping.py'):
            assert entries['app/'+name]==digest(HERE/name)
        assert entries['app/mac_update.py']==digest(HERE/'mac_update.py')
        for name, sha in entries.items():
            assert hashlib.sha256(z.read(prefix+'Resources/'+name)).hexdigest()==sha,name
        print('Mac ZIP and executable modes verified',len(entries),'files')


def linux():
    with (DIST/f'people-counter_{VERSION}_amd64.deb').open('rb') as f:
        assert f.read(8)==b'!<arch>\n'
        for name in ('debian-binary','control.tar.gz','data.tar.gz'):
            header=f.read(60)
            assert header[:16].strip().decode()==name
            size=int(header[48:58])
            data=f.read(size)
            f.read(size%2)
            if name=='debian-binary':
                assert data==b'2.0\n'
                continue
            with tarfile.open(fileobj=io.BytesIO(data),mode='r:gz') as tf:
                if name=='control.tar.gz':
                    assert b'Architecture: amd64' in tf.extractfile('./control').read()
                    continue
                prefix='./opt/people-counter/'
                entries=manifest(tf.extractfile(prefix+'SHA256SUMS').read())
                check_wheels(entries,'linux')
                for member in tf:
                    assert not member.name.startswith('/') and '..' not in Path(member.name).parts
                    assert member.isfile() or member.isdir()
                    if member.isdir():
                        continue
                    stream=tf.extractfile(member)
                    if member.name=='./usr/share/applications/people-counter.desktop':
                        assert stream.read()==(HERE/'people-counter.desktop').read_bytes()
                        continue
                    assert member.name.startswith(prefix)
                    path=member.name.removeprefix(prefix)
                    if path in ('PeopleCounter','engine/bin/python3.11'):
                        assert member.mode==0o755
                    if path!='SHA256SUMS':
                        assert hashlib.sha256(stream.read()).hexdigest()==entries.pop(path),path
                assert not entries
        assert not f.read()
        print('All Debian archive members, file hashes and executable modes verified')


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Run verification without -O')
    parser=argparse.ArgumentParser()
    parser.add_argument('windows_stage',type=Path)
    args=parser.parse_args()
    for checksum in DIST.glob('*.sha256'):
        verify(checksum.with_suffix(''),checksum.read_text().split()[0])
    windows(args.windows_stage)
    linux()
    mac()
