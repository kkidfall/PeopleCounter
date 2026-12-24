import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import build_installers as build
from desktop.fetch import verify


class BuildInputs(unittest.TestCase):
    def test_artifacts_and_production_pins(self):
        files = json.loads(build.LOCK.read_text())
        self.assertEqual(set(files), {'windows', 'linux'})
        pins = (build.ROOT/'requirements.txt').read_text().splitlines()
        for target, entries in files.items():
            self.assertEqual(len(entries), len(pins)+1)
            for line, item in zip(pins, entries[1:]):
                name, version = line.split('==')
                self.assertTrue(item['file'].startswith(name.replace('-', '_')+'-'+version+'-'))
                self.assertTrue(item['url'].startswith('https://files.pythonhosted.org/'))
                self.assertRegex(item['sha256'], r'^[0-9a-f]{64}$')
                self.assertIn(item['file'].split('-')[-1].split('.')[0],
                              ('win_amd64','any') if target=='windows' else
                              ('manylinux2014_x86_64','manylinux_2_17_x86_64','any'))
        for file in build.MODULES:
            self.assertTrue((build.ROOT/(file+'.py')).is_file())
            self.assertFalse(file.startswith(('benchmark','test','verify')))
        self.assertIn('steady',build.MODULES)
        self.assertNotIn('head_detector',build.MODULES)

    def test_invalid_paths_and_hashes(self):
        for name in ('../x','/absolute','folder/../../private','C:/test','lib\\test','$INSTDIR'):
            with self.assertRaises(ValueError):
                build.allowed(name)
        with TemporaryDirectory() as path:
            p=Path(path)/'test.whl'
            p.write_bytes(b'test')
            h=hashlib.sha256(p.read_bytes()).hexdigest()
            self.assertEqual(verify(p,h),p)
            p.write_bytes(b'changed')
            with self.assertRaises(ValueError):
                verify(p,h)

    def test_debian_archive_members_and_alignment(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name, data in [('ctl',b'abc'),('data',b'data')]:
                (root/name).write_bytes(data)
            build.debian_archive(root/'test.deb',root/'ctl',root/'data')
            with (root/'test.deb').open('rb') as f:
                self.assertEqual(f.read(8),b'!<arch>\n')
                for name, data in [('debian-binary',b'2.0\n'),('control.tar.gz',b'abc'),('data.tar.gz',b'data')]:
                    header=f.read(60)
                    self.assertEqual(header[:16].strip().decode(),name)
                    self.assertEqual(f.read(int(header[48:58])),data)
                    if len(data)%2:
                        self.assertEqual(f.read(1),b'\n')
                self.assertEqual(f.read(),b'')
