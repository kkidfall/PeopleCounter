"""Assemble a private camera-free Windows diagnostic kit from verified staging."""
from pathlib import Path
import hashlib
import sys
import zipfile

from build_installers import DIST, VERSION, HERE, digest
from verify_installers import windows,manifest


def assemble(stage):
    windows(stage)
    entries=manifest((stage/'SHA256SUMS').read_bytes())
    entries['SHA256SUMS']=digest(stage/'SHA256SUMS')
    files={'Counter/'+k:stage/k for k in entries}
    for name in ('Check-Windows.cmd','windows_check.py','rehearse_schedule.py','WINDOWS-TEST.md'):
        files[name]=HERE/name
    kit=DIST/f'PeopleCounter-{VERSION}-windows-check.zip'
    with zipfile.ZipFile(kit,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=2) as z:
        for name,file in files.items():
            z.write(file,name)
    with zipfile.ZipFile(kit) as z:
        assert z.namelist()==list(files)
        for name,file in files.items():
            with z.open(name) as entry:
                expected=entries[name[8:]] if name.startswith('Counter/') else digest(file)
                assert hashlib.file_digest(entry,'sha256').hexdigest()==expected
    check=digest(kit)
    Path(str(kit)+'.sha256').write_text(f'{check}  {kit.name}\n')
    print(kit.name,len(files),'files verified',check)


if __name__=='__main__':
    assemble(Path(sys.argv[1]))
