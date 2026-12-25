"""Validate an original local ZIP, including every embedded Mach-O, before release.

Use the native macOS verification services. Preserve the original archive
and installed app. Extract into a fresh directory without a Finder-managed
.app suffix, so folder metadata is never part of the archive check.
"""
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

from mac_update import BUNDLE, check_zip

ROOT=Path(__file__).resolve().parents[1]
MAGICS={bytes.fromhex(x) for x in (
    'cffaedfe','feedfacf','cafebabe','bebafeca','cafebabf','bfbafeca','cefaedfe','feedface')}


def validate(archive):
    digest=Path(str(archive)+'.sha256').read_text().split()[0]
    check_zip(archive,digest,(0,0,0))
    with tempfile.TemporaryDirectory(dir=ROOT/'build') as work, zipfile.ZipFile(archive) as z:
        bundle=Path(work)/'bundle'
        natives=[]
        for entry in z.infolist():
            rel=Path(entry.filename).relative_to(BUNDLE)
            path=bundle/rel
            path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('xb') as dest,z.open(entry) as src:
                head=src.read(4)
                dest.write(head)
                while chunk:=src.read(1024*1024):
                    dest.write(chunk)
            path.chmod(entry.external_attr>>16 & 0o777)
            if head in MAGICS:
                natives.append(path)
        if not any(p.name.startswith('libopenvino.') for p in natives):
            raise RuntimeError('Missing OpenVINO library')
        failures=[]
        for target in [bundle,*natives]:
            options=['--deep'] if target==bundle else []
            result=subprocess.run(['/usr/bin/codesign','--verify','--strict',*options,target],
                                  capture_output=True,text=True)
            if result.returncode:
                failures.append((target.relative_to(bundle),result.stderr.strip()))
        if failures:
            for path,why in failures:
                print(path,why,file=sys.stderr)
            raise RuntimeError('Use native signature services and investigate all failures before release.')
        print('Strict bundle verification passed and',len(natives),'individual Mach-O signatures passed.')
        print('Local validation only. Distribution signing and notarization remain separate.')


if __name__=='__main__':
    if sys.platform!='darwin':
        raise SystemExit('Run on macOS.')
    validate(ROOT/'dist'/sys.argv[1]/'PeopleCounter-macOS-arm64.zip')
