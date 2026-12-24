"""Fetch only the locked Python archives and binary wheels for the two x64 builds."""
import hashlib
import json
from pathlib import Path
import subprocess
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
DOWNLOADS = ROOT / '.local' / 'packaging' / 'downloads'
LOCK = Path(__file__).with_name('runtimes.json')


def verify(path, sha):
    with path.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != sha:
            raise ValueError('SHA-256 mismatch for ' + path.name)
    return path


def main():
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    for group in json.loads(LOCK.read_text()).values():
        for item in group:
            url, filename = item['url'], item['file']
            parsed = urlsplit(url)
            if (parsed.scheme != 'https' or parsed.hostname not in
                    ('www.python.org', 'github.com', 'files.pythonhosted.org')
                    or Path(filename).name != filename or filename in ('', '.', '..')):
                raise ValueError('Unexpected artifact')
            path = DOWNLOADS / filename
            if not path.exists():
                tmp = path.with_suffix(path.suffix+'.part')
                subprocess.run(['curl','-q','-fsSL','--proto','=https','--proto-redir','=https',
                                '--max-time','240','--retry','2','-o',str(tmp),url],check=True)
                verify(tmp,item['sha256']).replace(path)
            verify(path,item['sha256'])
            print('Verified',filename,flush=True)


if __name__ == '__main__':
    main()
