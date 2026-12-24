"""Public People Counter releases and optional private GitHub channels."""
import ctypes
import hashlib
import http.client
import json
import os
import plistlib
import zipfile
from pathlib import Path
import re
import ssl
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from urllib.parse import urlsplit

API = 'api.github.com'
PUBLIC_REPO = 'kkidfall/peoplecounter'
PUBLIC_ID = 1509421883
CDN = {'release-assets.githubusercontent.com', 'objects.githubusercontent.com',
       'github-releases.githubusercontent.com'}
MAX_BYTES = 512 * 1024 * 1024
MAX_JSON = 2 * 1024 * 1024
VERSION = r'(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}'


class UpdateError(Exception):
    """Only these messages may leave the helper. No API bodies, URLs or secrets."""


def require(condition, message='GitHub returned unexpected release information.'):
    if not condition:
        raise UpdateError(message)


def repository(value):
    require(isinstance(value, str) and re.fullmatch(
        r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9_.-]{1,100}', value)
        and value.split('/')[1] not in ('.', '..') and not value.lower().endswith('.git'),
        'Enter the repository as owner/name.')
    return value.lower()


def version(text):
    require(isinstance(text,str) and re.fullmatch(VERSION,text), 'Expected a stable version such as 1.2.3.')
    return tuple(map(int, text.split('.')))


def read_token(repo):
    """Read only the explicit, repository-specific generic credential."""
    repo=repository(repo)
    require(repo!=PUBLIC_REPO,'The official release feed never needs a token.')
    target='PeopleCounter:GitHub:'+repo
    problem='No matching fine-grained GitHub token. Check the credential name and read permissions.'
    if sys.platform=='win32':
        import ctypes.wintypes as w
        class Credential(ctypes.Structure):
            _fields_=[('Flags',w.DWORD),('Type',w.DWORD),('TargetName',w.LPWSTR),
                      ('Comment',w.LPWSTR),('LastWritten',w.FILETIME),
                      ('Size',w.DWORD),('Blob',ctypes.c_void_p)]
        obj=ctypes.POINTER(Credential)()
        lib=ctypes.WinDLL('advapi32',use_last_error=True)
        lib.CredReadW.argtypes=[w.LPCWSTR,w.DWORD,w.DWORD,ctypes.POINTER(ctypes.POINTER(Credential))]
        lib.CredReadW.restype=w.BOOL
        lib.CredFree.argtypes=[ctypes.c_void_p]
        lib.CredFree.restype=None
        require(lib.CredReadW(target,1,0,ctypes.byref(obj)),problem)
        try:
            require(obj.contents.Blob and 0<obj.contents.Size<=1024,problem)
            token=ctypes.string_at(obj.contents.Blob,obj.contents.Size).decode('utf-16-le').rstrip(chr(0))
        finally:
            lib.CredFree(obj)
    elif sys.platform=='darwin':
        result=subprocess.run(['/usr/bin/security','find-generic-password','-s',target,'-a','GitHub','-w'],
                              stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=45)
        require(result.returncode==0,problem)
        token=result.stdout.decode('ascii').strip()
    else:
        raise UpdateError('Use the Windows or Mac desktop app.')
    require(re.fullmatch('github_pat_[a-zA-Z0-9_]{20,480}',token),problem)
    return token


@contextmanager
def get(host, route, headers):
    # No proxy, cookies, ambient authorization, automatic redirects or URL logging.
    connection=http.client.HTTPSConnection(host,timeout=20,context=ssl.create_default_context())
    try:
        connection.request('GET',route,headers=headers)
        with connection.getresponse() as response:
            yield response
    finally:
        connection.close()


def check_response(response):
    if response.status in (401,403):
        raise UpdateError('GitHub denied access or reached its request limit. Check permissions and try again later.')
    require(response.status==200,'GitHub could not serve this release. Try again later.')


class GitHub:
    def __init__(self,repo,token=None,transport=get):
        repo=repository(repo)
        self.prefix='/repos/'+repo
        self.transport=transport
        self.headers={'User-Agent':'PeopleCounter-Updates','X-GitHub-Api-Version':'2026-03-10'}
        if repo!=PUBLIC_REPO:
            self.headers['Authorization']='Bearer '+(token or read_token(repo))

    def metadata(self,suffix):
        headers={**self.headers,'Accept':'application/vnd.github+json'}
        with self.transport(API,self.prefix+suffix,headers) as response:
            if response.status==404:
                if suffix=='/releases/latest':
                    return None
                raise UpdateError('Repository unavailable. Check the name and GitHub access.')
            check_response(response)
            body=response.read(MAX_JSON+1)
            require(len(body)<=MAX_JSON)
            entry=json.loads(body)
            require(type(entry) is dict)
            return entry

    @contextmanager
    def asset(self,number):
        require(type(number) is int and number>0)
        route=self.prefix+'/releases/assets/'+str(number)
        headers={**self.headers,'Accept':'application/octet-stream'}
        with self.transport(API,route,headers) as response:
            if response.status!=302:
                check_response(response)
                yield response
                return
            url=urlsplit(response.getheader('Location',''))
            require(url.scheme=='https' and url.netloc in CDN and url.path.startswith('/')
                    and not url.path.startswith('//') and not url.fragment,
                    'Unexpected GitHub download destination. Update blocked.')
        # Only the signed download link goes to the GitHub asset host.
        with self.transport(url.netloc,url.path+('?' + url.query if url.query else ''),
                            {'User-Agent':self.headers['User-Agent']}) as response:
            check_response(response)
            yield response


def candidate(release,current,platform):
    require(release.get('draft') is False and release.get('prerelease') is False)
    tag=release.get('tag_name')
    require(isinstance(tag,str) and tag.startswith('v'),'The latest release needs a tag like v1.2.3.')
    new=tag[1:]
    if version(new)<=version(current):
        return None
    require(release.get('immutable') is True,
            'Update found. Enable immutable releases on GitHub and publish a new locked release.')
    name=f'PeopleCounter-{new}-win-x64.exe' if platform=='win32' else 'PeopleCounter-macOS-arm64.zip'
    items=[a for a in release['assets'] if a.get('name')==name]
    require(len(items)==1,'Update found. The installer for this computer is missing from the release.')
    asset=items[0]
    require(asset.get('state')=='uploaded' and type(asset.get('size')) is int and 0<asset['size']<=MAX_BYTES,
            'The release file is incomplete or exceeds 512 MB.')
    digest=asset.get('digest')
    require(isinstance(digest,str) and re.fullmatch('sha256:[0-9a-f]{64}',digest),
            'GitHub did not provide a usable SHA-256. Download blocked.')
    return dict(version=new,sha256=digest[7:],size=asset['size'],asset=asset['id'])


def validate_file(file,info,platform):
    require(file.is_file() and not file.is_symlink() and file.stat().st_size==info['size'],
            'Incomplete update. Check again.')
    with file.open('rb') as stream:
        require(stream.read(2)==(b'MZ' if platform=='win32' else b'PK'),'Unexpected update format.')
        stream.seek(0)
        require(hashlib.file_digest(stream,'sha256').hexdigest()==info['sha256'],
                'Update verification failed. Check again.')


    if platform=='darwin':
        with zipfile.ZipFile(file) as archive:
            plist=archive.getinfo('People Counter.app/Contents/Info.plist')
            require(plist.file_size<=65536)
            app=plistlib.loads(archive.read(plist))
            require(app.get('CFBundleIdentifier')=='local.peoplecounter.desktop'
                    and app.get('CFBundleShortVersionString')==info['version'],
                    'The Mac archive does not match the release tag.')


def download(client,info,dest,platform,progress):
    temp=dest.with_suffix('.part')
    temp.unlink(missing_ok=True)
    try:
        with client.asset(info['asset']) as stream, temp.open('xb') as out:
            size=0
            start=time.monotonic()
            percent=-1
            while block:=stream.read(256*1024):
                size+=len(block)
                require(size<=info['size'] and time.monotonic()-start<900,'Download exceeded its limits.')
                out.write(block)
                now=size*100//info['size']
                if now!=percent:
                    percent=now
                    progress(now)
        validate_file(temp,info,platform)
        temp.replace(dest)
    finally:
        temp.unlink(missing_ok=True)


class Updates:
    def __init__(self,home,current,platform,client=None,progress=lambda n:None):
        require(platform in ('win32','darwin'))
        version(current)
        self.current,self.platform=current,platform
        self.config=home/'source.json'
        self.dest=home/('setup.exe' if platform=='win32' else 'update.zip')
        self.client=client or GitHub
        self.progress=progress

    def save(self,state):
        self.config.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        with tempfile.NamedTemporaryFile(mode='w',dir=self.config.parent,delete=False) as file:
            json.dump(state,file)
        Path(file.name).replace(self.config)

    def run(self,action,source=''):
        require(action in ('status','disconnect','connect','check','prepare'))
        if action=='disconnect':
            # An explicit opt-out must survive app restarts and upgrades.
            self.save({'disabled':True})
            self.dest.unlink(missing_ok=True)
            self.dest.with_suffix('.part').unlink(missing_ok=True)
            return {'repo':''}
        state={}
        if self.config.is_file():
            state=json.loads(self.config.read_text())
            if state.get('disabled') is True:
                state={}
        elif action in ('status','check'):
            state={'repo':PUBLIC_REPO,'id':PUBLIC_ID}
        if action=='connect':
            require(not state,'Disconnect the previous repository before switching.')
            state={'repo':repository(source)}
        if not state:
            require(action=='status','Enable GitHub updates first.')
            return {'repo':''}
        repo=repository(state['repo'])
        if repo==PUBLIC_REPO and action!='connect':
            require(state.get('id')==PUBLIC_ID,'Repository identity changed. Update blocked.')
        ready=state.get('ready')
        if ready and version(ready['version'])<=version(self.current):
            state.pop('ready')
            self.save(state)
            self.dest.unlink(missing_ok=True)
            ready=None
        if action=='status':
            return dict(repo=repo,checked=state.get('checked'))
        if action=='prepare':
            require(ready and source==ready['version'],'The available version changed. Check again.')
            validate_file(self.dest,ready,self.platform)
            return dict(repo=repo,version=ready['version'],sha256=ready['sha256'],file=str(self.dest))
        client=self.client(repo)
        meta=client.metadata('')
        require(repository(meta.get('full_name'))==repo and type(meta.get('id')) is int and meta['id']>0,
                'Unexpected repository name or ID. Update blocked.')
        if repo==PUBLIC_REPO:
            require(meta['id']==PUBLIC_ID and meta.get('private') is False,
                    'The official release repository could not be verified.')
        else:
            require(meta.get('private') is True,'Custom update repositories must be private.')
        require('id' not in state or state['id']==meta['id'],'Repository identity changed. Update blocked.')
        state['id']=meta['id']
        self.config.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        latest=client.metadata('/releases/latest')
        info=candidate(latest,self.current,self.platform) if latest else None
        if info:
            valid=False
            if ready==info:
                try:
                    validate_file(self.dest,info,self.platform)
                    valid=True
                except UpdateError:
                    pass
            if not valid:
                download(client,info,self.dest,self.platform,self.progress)
            state['ready']=info
        else:
            state.pop('ready',None)
            self.dest.unlink(missing_ok=True)
        state['checked']=int(time.time())
        self.save(state)
        return dict(repo=repo,checked=state['checked'],version=info and info['version'],
                    size=info and info['size'],empty=latest is None)


def main():
    def send(result):
        print(json.dumps(result),flush=True)
    try:
        os.environ.pop('SSLKEYLOGFILE',None)
        action,current,*args=sys.argv[1:]
        base=(Path(os.environ['LOCALAPPDATA']) if sys.platform=='win32'
              else Path.home()/'Library'/'Application Support')
        updater=Updates(base/'PeopleCounter'/'updates',current,sys.platform,
                        progress=lambda n:send({'percent':n}))
        send(updater.run(action,*args))
    except UpdateError as error:
        send({'error':str(error)})
    except Exception:
        send({'error':'Update check failed. Check your connection and available disk space.'})


if __name__=='__main__':
    main()
