"""Release transport tests. All HTTP responses and credentials are fixtures."""
from contextlib import contextmanager
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import plistlib
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from desktop import github_updates as up


class Response(BytesIO):
    def __init__(self,value,status=200,location=''):
        super().__init__(value if isinstance(value,bytes) else json.dumps(value).encode())
        self.status,self.location=status,location

    def getheader(self,key,default):
        return self.location if key=='Location' else default


class Releases(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)/'updates'
        self.files=b'MZ'+b'local test data only'*17425
        self.repo={'id':234,'private':True,'full_name':'Test/Counter'}
        self.release={'draft':False,'prerelease':False,'immutable':True,'tag_name':'v0.10.0','assets':[]}
        self.asset('PeopleCounter-0.10.0-win-x64.exe')
        self.redirect=None
        self.calls=[]
        self.events=[]
        self.update=up.Updates(self.home,'0.9.9','win32',
           lambda repo:up.GitHub(repo,'fixture-only',self.transport),self.events.append)
        self.patch=patch.object(up.http.client,'HTTPSConnection',side_effect=AssertionError('Network disabled'))
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def asset(self,name):
        self.release['assets']=[dict(name=name,id=1,size=len(self.files),state='uploaded',
                                      digest='sha256:'+sha256(self.files).hexdigest())]

    @contextmanager
    def transport(self,host,route,headers):
        self.calls.append((host,route,headers))
        if host==up.API:
            if route.startswith('/repos/'+up.PUBLIC_REPO):
                prefix='/repos/'+up.PUBLIC_REPO
                self.assertNotIn('Authorization',headers)
            else:
                prefix='/repos/test/counter'
                self.assertEqual(headers['Authorization'],'Bearer fixture-only')
            if route==prefix:
                yield Response(self.repo)
                return
            if route==prefix+'/releases/latest':
                yield Response(self.release,404 if self.release is None else 200)
                return
            self.assertEqual(route,prefix+'/releases/assets/1')
            self.assertEqual(headers['Accept'],'application/octet-stream')
            if self.redirect:
                yield Response({},302,self.redirect)
                return
        else:
            self.assertNotIn('Authorization',headers)
        yield Response(self.files)

    def connect(self):
        return self.update.run('connect','Test/Counter')

    def test_disabled_is_silent(self):
        self.update.run('disconnect')
        with patch.object(up,'read_token',side_effect=AssertionError('No credential access')):
            offline=up.Updates(self.home,'1.0.0','win32')
            self.assertEqual(offline.run('status'),{'repo':''})
            with self.assertRaises(up.UpdateError):offline.run('check')
        self.assertEqual(json.loads(offline.config.read_text()),{'disabled':True})

    def test_default_public_feed_stages_without_credentials(self):
        self.repo=dict(id=1509421883,private=False,full_name='kkidfall/PeopleCounter')
        self.redirect='https://release-assets.githubusercontent.com/test'
        with patch.object(up,'read_token',side_effect=AssertionError('No credential access')):
            self.update.client=lambda repo:up.GitHub(repo,transport=self.transport)
            self.assertEqual(self.update.run('status')['repo'],'kkidfall/peoplecounter')
            self.assertFalse(self.calls)
            self.assertEqual(self.update.run('check')['version'],'0.10.0')
            self.assertEqual(self.update.dest.read_bytes(),self.files)
            self.assertEqual(len(self.calls),4)
            self.update.run('check')
            self.assertEqual(len(self.calls),6)
            self.update.run('disconnect')
            self.assertFalse(self.update.dest.exists())
            self.assertEqual(self.update.run('connect','kkidfall/PeopleCounter')['version'],'0.10.0')
        self.assertTrue(all('Authorization' not in headers for _,_,headers in self.calls))

    def test_public_identity_checked_before_first_download_and_after_migration(self):
        self.repo=dict(id=7,private=False,full_name='kkidfall/PeopleCounter')
        with self.assertRaises(up.UpdateError):self.update.run('check')
        self.repo.update(id=up.PUBLIC_ID,private=True)
        with self.assertRaises(up.UpdateError):self.update.run('check')
        self.repo['private']=False
        self.update.save(dict(repo=up.PUBLIC_REPO,id=7))
        with self.assertRaises(up.UpdateError):self.update.run('check')
        self.assertEqual(len(self.calls),2)
        self.update.save(dict(repo=up.PUBLIC_REPO,id=up.PUBLIC_ID))
        self.assertEqual(self.update.run('check')['version'],'0.10.0')
        self.assertTrue(all('Authorization' not in headers for _,_,headers in self.calls))

    def test_repo_handling(self):
        for name in ('../wrong','bad/..','user/name?token=xyz','url/dir/path','https://github.com/o/r','u/a.git','a/_#x','a/b\n'):
            with self.subTest(name=name),self.assertRaises(up.UpdateError):
                self.update.run('connect',name)
        self.assertFalse(self.calls)
        self.repo['private']=False
        with self.assertRaises(up.UpdateError):self.connect()
        self.assertFalse(self.update.config.exists())

    def test_automatic_stage_recheck_disconnect(self):
        info=self.connect()
        self.assertEqual(info['version'],'0.10.0')
        self.assertEqual(self.events[-1],100)
        self.assertEqual(self.update.dest.read_bytes(),self.files)
        self.assertNotIn('fixture-only',self.update.config.read_text())
        self.assertEqual(self.update.run('status')['repo'],'test/counter')
        self.update.run('check')
        self.assertEqual(len(self.calls),5)
        with self.assertRaises(up.UpdateError):self.update.run('prepare','0.9.9')
        self.assertEqual(self.update.run('prepare','0.10.0')['sha256'],sha256(self.files).hexdigest())
        self.update.dest.write_bytes(self.files[:-1]+b'!')
        with self.assertRaises(up.UpdateError):self.update.run('prepare','0.10.0')
        self.update.run('check')
        self.assertEqual(len(self.calls),8)
        self.update.run('disconnect')
        self.assertEqual(list(self.home.iterdir()),[self.update.config])

    def test_old_or_missing_release(self):
        self.release['tag_name']='v0.9.8'
        self.assertIsNone(self.connect()['version'])
        self.release=None
        self.assertTrue(self.update.run('check')['empty'])
        self.assertEqual(len(self.calls),4)

    def test_prevent_draft_prerelease_unlocked_or_invalid_version(self):
        for key,bad in [('draft',True),('prerelease',True),('immutable',False),('tag_name','v7.3.0-rc1'),('tag_name','v07.2.3')]:
            with self.subTest(key=key),self.assertRaises(up.UpdateError):
                up.candidate({**self.release,key:bad},'0.9.9','win32')

    def test_invalid_asset(self):
        original=self.release['assets'][0]
        for key,value in [('state','partial'),('name','setup.exe'),('size',up.MAX_BYTES+1),('digest',None),('digest','md5:test')]:
            with self.subTest(key=key),self.assertRaises(up.UpdateError):
                up.candidate({**self.release,'assets':[{**original,key:value}]},'0.9.9','win32')
        with self.assertRaises(up.UpdateError):
            up.candidate({**self.release,'assets':[original,original]},'0.9.9','win32')

    def test_corrupt_truncated_and_oversized(self):
        data=self.files
        for self.files in (data[:-1],data+b'z',b'MZ'+bytes(len(data)-2)):
            with self.assertRaises(up.UpdateError):self.connect()
            self.assertEqual(list(self.home.iterdir()),[])
        self.files=b'not an installer'
        self.asset('PeopleCounter-0.10.0-win-x64.exe')
        with self.assertRaises(up.UpdateError):self.connect()

    def test_identity_pin(self):
        self.connect()
        self.repo['id']+=1
        with self.assertRaises(up.UpdateError):self.update.run('check')
        self.repo['full_name']='another/owner'
        with self.assertRaises(up.UpdateError):self.update.run('check')
        self.assertEqual(len(self.calls),5)

    def test_no_token_on_signed_redirect(self):
        self.redirect='https://release-assets.githubusercontent.com/file?sig=fixture'
        self.connect()
        self.assertEqual(self.calls[-1][1],'/file?sig=fixture')
        self.assertEqual(len(self.calls),4)
        self.assertNotIn('sig=',self.update.config.read_text())

    def test_redirects_fail_closed(self):
        for self.redirect in ['http://objects.githubusercontent.com/test','https://api.github.com/another',
               'https://release-assets.githubusercontent.com.other.test/x','https://user@objects.githubusercontent.com/x',
               'https://objects.githubusercontent.com:8000/x','https://127.0.0.1/x','file:///a']:
            with self.assertRaises(up.UpdateError):self.connect()
        self.assertTrue(all(host==up.API for host,_,_ in self.calls))

    def test_installed_version_clears_cache(self):
        self.connect()
        self.update.current='0.10.0'
        self.update.run('status')
        self.assertFalse(self.update.dest.exists())
        with self.assertRaises(up.UpdateError):self.update.run('prepare','0.10.0')

    def test_mac_requires_matching_app_version(self):
        self.update=up.Updates(self.home,'0.9.9','darwin',self.update.client)
        for current in ['0.9.0','0.10.0']:
            buffer=BytesIO()
            with zipfile.ZipFile(buffer,'w') as z:
                z.writestr('People Counter.app/Contents/Info.plist',plistlib.dumps({
                    'CFBundleIdentifier':'local.peoplecounter.desktop','CFBundleShortVersionString':current}))
            self.files=buffer.getvalue()
            self.asset('PeopleCounter-macOS-arm64.zip')
            if current=='0.9.0':
                with self.assertRaises(up.UpdateError):self.connect()
            else:self.assertEqual(self.connect()['version'],current)
