"""Use the actual release bytes as local fixtures. No HTTPS or credentials."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from desktop import github_updates as updates
from build_installers import VERSION, WIN_SETUP, DIST


def check(platform, file):
    digest=Path(str(file)+'.sha256').read_text().split()[0]
    size=file.stat().st_size
    last=VERSION.split('.')
    last[-1]=str(int(last[-1])-1)
    class Client:
        calls=0
        def metadata(self,path):
            if path=='':
                return dict(private=False,full_name=updates.PUBLIC_REPO,id=updates.PUBLIC_ID)
            assert path=='/releases/latest'
            return dict(draft=False,prerelease=False,immutable=True,tag_name='v'+VERSION,
                assets=[dict(name=file.name,id=11,state='uploaded',size=size,digest='sha256:'+digest)])
        @contextmanager
        def asset(self,number):
            assert number==11
            self.calls+=1
            with file.open('rb') as stream:
                yield stream
    client=Client()
    progress=[]
    with tempfile.TemporaryDirectory(dir=ROOT/'build') as temp:
        update=updates.Updates(Path(temp),'.'.join(last),platform,lambda repo:client,progress.append)
        assert update.run('status')['repo']==updates.PUBLIC_REPO
        result=update.run('check')
        assert result['version']==VERSION and result['size']==size and progress[-1]==100
        assert update.run('check')==dict(result,checked=json.loads(update.config.read_text())['checked'])
        assert client.calls==1
        item=update.run('prepare',VERSION)
        assert item['sha256']==digest
        with Path(item['file']).open('rb') as staged:
            assert hashlib.file_digest(staged,'sha256').hexdigest()==digest
        update.run('disconnect')
        assert list(Path(temp).iterdir())==[update.config]
        assert update.run('status')=={'repo':''}
        print(file.name,size,'bytes verified, staged, reused and removed. No installer run.')


if __name__=='__main__':
    with patch.object(updates.http.client,'HTTPSConnection',side_effect=AssertionError('No HTTPS')), \
         patch.object(updates,'read_token',side_effect=AssertionError('No credential access')):
        check('win32',DIST/WIN_SETUP)
        check('darwin',DIST/'PeopleCounter-macOS-arm64.zip')
