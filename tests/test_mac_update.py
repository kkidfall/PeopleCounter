"""Archive policy tests run without macOS, a network, or any real installers."""
from hashlib import sha256
from pathlib import Path
import plistlib
import stat
import tempfile
import unittest
import zipfile

from desktop.mac_update import BUNDLE,IDENTIFIER,LAUNCHER,UpdateError,check_zip


class MacArchive(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file=Path(tmp.name)/'example.zip'

    def archive(self,release='0.7.0',identifier=IDENTIFIER,extra=None,arm=True):
        info=dict(CFBundleShortVersionString=release,CFBundleIdentifier=identifier,CFBundleExecutable='PeopleCounter')
        with zipfile.ZipFile(self.file,'w') as z:
            for filename,content in [('Contents/Info.plist',plistlib.dumps(info)),
                                     (LAUNCHER,bytes.fromhex('cffaedfe0c000001') if arm else b'wrong')]:
                item=zipfile.ZipInfo(BUNDLE+'/'+filename)
                item.external_attr=(stat.S_IFREG | 0o755)<<16
                z.writestr(item,content)
            if extra:
                name,kind=extra
                item=zipfile.ZipInfo(name)
                item.external_attr=(kind | 0o644)<<16
                z.writestr(item,'invalid')
        return sha256(self.file.read_bytes()).hexdigest()

    def test_only_newer_version_with_matching_hash(self):
        digest=self.archive('0.10.0')
        self.assertEqual(check_zip(self.file,digest,(0,9,0)),(0,10,0))
        for current in [(0,10,0),(1,0,0)]:
            with self.assertRaises(UpdateError):
                check_zip(self.file,digest,current)
        with self.assertRaises(UpdateError):
            check_zip(self.file,'a'*64,(0,1,0))

    def test_reject_wrong_app_wrong_cpu_malformed_version(self):
        for opts in [dict(release='0.7.0-beta'),dict(identifier='unknown.app'),dict(arm=False)]:
            with self.assertRaises(UpdateError):
                check_zip(self.file,self.archive(**opts),(0,6,0))

    def test_reject_escape_duplicate_and_symlink(self):
        for extra in [('bad',stat.S_IFREG),(BUNDLE+'/Contents/../escape',stat.S_IFREG),
                      (BUNDLE+'/Contents/Info.PLIST',stat.S_IFREG),(BUNDLE+'/Contents/link',stat.S_IFLNK)]:
            with self.assertRaises(UpdateError):
                check_zip(self.file,self.archive(extra=extra),(0,6,0))
