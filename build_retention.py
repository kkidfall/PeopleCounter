"""Local build receipts. Only unchanged outputs named by a verified build can retire."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile

ROOT = Path(__file__).resolve().parent
PUBLIC = '0.9.14'
# benchmark_floor.py --previous loads the 0.9.3 tracker.
PINS = {PUBLIC, '0.9.3'}
APP = 'People Counter.app'
MAC = 'PeopleCounter-macOS-arm64.zip'


def number(version):
    if not re.fullmatch(r'(?:0|[1-9]\d{0,4})(?:\.(?:0|[1-9]\d{0,4})){2}', version):
        raise ValueError('Invalid release number')
    return tuple(map(int, version.split('.')))


def names(version):
    number(version)
    return (MAC, f'PeopleCounter-{version}-win-x64.exe',
            f'people-counter_{version}_amd64.deb', f'PeopleCounter-{version}-windows-check.zip')


def output(root, version, rel):
    # Never accept arbitrary paths from a receipt, even a syntactically valid one.
    allowed = {*names(version), APP}
    if number(version) < (0, 6, 0):
        allowed.add('PeopleCounter-Setup.exe')
    if version == '0.6.2':
        allowed.add('PeopleCounter-0.6.2-Windows-test.zip')
    path = root / rel
    if rel not in {f'dist/{version}/{n}' for n in allowed} and not re.fullmatch(
            r'build/(windows|mac|linux)-[a-z0-9_]{8}', rel):
        raise ValueError(f'Unmanaged output {rel}')
    for p in (path, *path.parents):
        if p == root:
            break
        if p.is_symlink() or p.is_mount():
            raise ValueError(f'Linked or mounted output {p.name}')
    return path


def inventory(path):
    """Fingerprint names and contents. Never follow links or remove an unknown file."""
    h = hashlib.sha256()
    size = 0
    files, dirs = [], []
    device = path.lstat().st_dev

    def visit(p):
        nonlocal size
        meta = p.lstat()
        if meta.st_dev != device or p.is_symlink():
            raise ValueError(f'Unexpected link or volume at {p.name}')
        if stat.S_ISDIR(meta.st_mode):
            for child in sorted(p.iterdir()):
                visit(child)
            dirs.append(p)
        elif stat.S_ISREG(meta.st_mode) and meta.st_nlink == 1:
            if p.name.lower().endswith(('.sqlite', '.sqlite3', '.db', '.mov', '.mp4', '.webm',
                                        '.avi', '.mpg', '.key', '.p12', '.log', '.env')):
                raise ValueError(f'Unexpected local data {p.name}')
            files.append((p, meta))
            size += meta.st_size
            with p.open('rb') as stream:
                h.update(hashlib.file_digest(stream, 'sha256').digest())
        else:
            raise ValueError(f'Unexpected file type {p.name}')
        h.update(str(p.relative_to(path)).encode() + b'\0')

    visit(path)
    return {'sha':h.hexdigest(), 'bytes':size}, files, dirs


def package_hash(file):
    expected, name = file.with_name(file.name+'.sha256').read_text().strip().split('  ')
    if name != file.name or file.is_symlink() or not file.is_file():
        raise ValueError(f'Unexpected package {file.name}')
    with file.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != expected:
            raise ValueError(f'Changed package {file.name}')
    return expected


def receipt(root, version, paths, verified):
    items = {}
    for path in paths:
        rel = path.relative_to(root).as_posix()
        p = output(root, version, rel)
        if p.is_file():
            package_hash(p)
        items[rel] = inventory(p)[0]
    if verified:
        required = {f'dist/{version}/{name}' for name in (*names(version), APP)}
        if not required.issubset(items):
            raise ValueError('Incomplete set of verified packages')
    return dict(version=version, verified=verified, outputs=items)


def directory(root):
    for folder in (root/'build', root/'build'/'.retention'):
        if folder.is_symlink():
            raise ValueError('Unexpected linked build folder')
        folder.mkdir(exist_ok=True)
    return folder


def register(root, data):
    folder = directory(root)
    number(data['version'])
    dest = folder/(data['version']+'.json')
    if dest.exists() or dest.is_symlink():
        raise ValueError('Receipt already exists')
    with tempfile.NamedTemporaryFile(mode='w', dir=folder, delete=False) as stream:
        json.dump(data, stream, indent=2, sort_keys=True)
    os.replace(stream.name, dest)


def retire(root, apply=False):
    records = []
    owners = set()
    for file in directory(root).glob('*.json'):
        if file.is_symlink():
            raise ValueError('Linked receipt')
        item = json.loads(file.read_text())
        v = item['version']
        if v != file.stem or type(item['verified']) is not bool:
            raise ValueError('Invalid receipt')
        for rel in item['outputs']:
            output(root, v, rel)
            if rel in owners:
                raise ValueError('Conflicting receipts')
            owners.add(rel)
        records.append(item)
    good = sorted((r for r in records if r['verified']), key=lambda r:number(r['version']))
    if len(good) < 2:
        print('Retaining builds until two verified versions exist.')
        return 0
    latest = good[-1]['version']
    keep = PINS | {latest, good[-2]['version']}
    # Recheck rollback and current before doing anything destructive.
    for item in good[-2:]:
        v = item['version']
        for name in (*names(v), APP):
            rel = f'dist/{v}/{name}'
            if inventory(output(root, v, rel))[0] != item['outputs'][rel]:
                raise ValueError(f'Changed rollback or current build {rel}')
    print('Keep releases', ', '.join(sorted(keep,key=number)), 'and staging for', latest)
    total = 0
    for item in records:
        v = item['version']
        if number(v) >= number(latest) or not (item['verified'] or item.get('legacy')):
            continue
        for rel, signature in item['outputs'].items():
            if rel.startswith('dist/') and v in keep:
                continue
            path = output(root, v, rel)
            if not path.exists():
                continue
            try:
                actual, files, directories = inventory(path)
                if actual != signature:
                    print('Preserve changed output', rel)
                    continue
                if apply:
                    # Do not recursively delete new arrivals. Check identity again.
                    for p, old in files:
                        current = p.lstat()
                        if not os.path.samestat(old,current) or old.st_mtime_ns != current.st_mtime_ns:
                            raise ValueError('Output changed during cleanup')
                    for p, _ in files:
                        p.unlink()
                    for p in directories:
                        p.rmdir()
                print('Removed' if apply else 'Would remove', rel, actual['bytes'], flush=True)
                total += actual['bytes']
            except (ValueError, OSError) as exc:
                print('Skipped', rel, str(exc))
    print('Removed' if apply else 'Eligible', round(total/2**30, 2), 'GiB')
    return total


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true')
    retire(ROOT, parser.parse_args().apply)
