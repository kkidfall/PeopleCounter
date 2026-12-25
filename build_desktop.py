"""Offline packaging recipe. Requires a separately prepared native build environment."""
import hashlib
import importlib.metadata as metadata
import platform
from pathlib import Path
import shutil
import subprocess
import sys

import detector

ROOT = Path(__file__).resolve().parent


def resources():
    for file in ('index.html', 'panel.css', 'panel.js', 'studio.js'):
        yield ROOT / 'web' / file, 'web'
    for ext in detector.DIGESTS:
        yield detector.MODEL.with_suffix(ext), 'models'


def main():
    system = platform.system()
    if system not in ('Windows', 'Linux') or platform.machine().lower() not in ('amd64', 'x86_64'):
        raise SystemExit('Run on a native x64 Windows or Linux builder.')
    if sys.version_info[:2] != (3,11) or sys.prefix == sys.base_prefix:
        raise SystemExit('Use a dedicated Python 3.11 build environment.')
    detector.verify()
    for line in (ROOT/'requirements.txt').read_text().splitlines():
        name, version = line.split('==')
        if metadata.version(name) != version:
            raise SystemExit(f'Expected {line}')
    metadata.version('pyinstaller')
    dist = ROOT/'dist'
    target = dist/'PeopleCounter'
    if target.exists():
        raise SystemExit('Move the previous dist/PeopleCounter directory before rebuilding.')
    work = ROOT/'build'
    work.mkdir(exist_ok=True)
    command = [sys.executable, '-m', 'PyInstaller', '--onedir', '--console',
               '--name', 'PeopleCounter', '--specpath', str(work), '--distpath',str(dist),
               '--workpath',str(work/'work'), '--collect-all', 'openvino',
               '--collect-all', 'openvino_telemetry', '--collect-all', 'cv2']
    for path, folder in resources():
        command.extend(['--add-data', f'{path}:{folder}'])
    subprocess.run(command+[str(ROOT/'dashboard.py')], cwd=ROOT, check=True)
    # Source, references, local databases and the developer environment stay out.
    shutil.copyfile(ROOT/'SOURCES.md',target/'SOURCES.md')
    shutil.copyfile(ROOT/'QUICKSTART.txt',target/'QUICKSTART.txt')
    for extra in ('MULTI.md', 'TRACKING.md', 'feeds.example.json'):
        shutil.copyfile(ROOT/extra,target/extra)
    archive = Path(shutil.make_archive(str(dist/f'PeopleCounter-{system}-x64-test'),
                                      'zip' if system=='Windows' else 'gztar', dist,target.name))
    with archive.open('rb') as stream:
        digest = hashlib.file_digest(stream,'sha256').hexdigest()
    archive.with_name(archive.name+'.sha256').write_text(f'{digest}  {archive.name}\n')
    print('Internal test archive only. Complete the release checks before distribution.')


if __name__ == '__main__':
    main()
