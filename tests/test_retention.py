import contextlib
import hashlib
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import build_retention as retention
import local_build


class Retention(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.silence=contextlib.redirect_stdout(io.StringIO())
        self.silence.__enter__()
        self.addCleanup(self.silence.__exit__,None,None,None)

    def make(self, version, verified=True):
        target=self.root/'dist'/version
        app=target/retention.APP
        app.mkdir(parents=True)
        (app/'binary').write_bytes(b'executable')
        files=[app]
        for n in retention.names(version):
            data=n.encode()
            (target/n).write_bytes(data)
            (target/(n+'.sha256')).write_text(hashlib.sha256(data).hexdigest()+'  '+n+'\n')
            files.append(target/n)
        (target/'notes.txt').write_text('keep')
        data=retention.receipt(self.root,version,files,verified)
        retention.register(self.root,data)
        return target

    def test_keep_latest_rollback_and_pinned(self):
        pins=[self.make(v) for v in retention.PINS]
        # Newer than every pin, whichever release is public.
        stale=self.make('9.0.9')
        rollback=self.make('9.0.10')
        latest=self.make('9.0.11')
        partial=self.make('9.0.12',False)
        preview=retention.retire(self.root)
        self.assertGreater(preview,0)
        self.assertTrue((stale/retention.APP).exists())
        self.assertEqual(preview,retention.retire(self.root,True))
        for path in (*pins,rollback,latest,partial):
            self.assertTrue((path/retention.APP/'binary').exists())
        self.assertEqual((stale/'notes.txt').read_text(),'keep')
        self.assertFalse((stale/retention.MAC).exists())
        self.assertFalse((stale/retention.APP).exists())
        self.assertEqual(retention.retire(self.root,True),0)

    def test_keep_unknown_and_modified(self):
        stale=self.make('0.9.1')
        self.make('0.9.2')
        self.make('0.9.4')
        (stale/retention.MAC).write_bytes(b'changed')
        (stale/retention.APP/'event.db').write_text('keep')
        extra=self.root/'build'/'windows-abcdefgh'
        extra.mkdir()
        retention.retire(self.root,True)
        self.assertTrue(extra.exists())
        self.assertEqual((stale/retention.MAC).read_bytes(),b'changed')
        self.assertTrue((stale/retention.APP/'event.db').exists())

    def test_refuse_unsafe_paths_and_linked_targets(self):
        for rel in ('dist/0.9.5/../../notes','build/../build/mac-12345678','notes','dist/0.9.5/a.zip'):
            with self.assertRaises(ValueError):
                retention.output(self.root,'0.9.5',rel)
        stale=self.make('0.9.5')
        self.make('0.9.6')
        latest=self.make('0.9.7')
        (stale/retention.MAC).unlink()
        (stale/retention.MAC).symlink_to(latest/retention.MAC)
        with self.assertRaises(ValueError):
            retention.retire(self.root,True)
        self.assertTrue((stale/retention.APP).exists())

    def test_missing_rollback_blocks_cleanup(self):
        old=self.make('0.9.6')
        rollback=self.make('0.9.7')
        self.make('0.9.8')
        (rollback/retention.MAC).write_bytes(b'damaged')
        with self.assertRaises(ValueError):
            retention.retire(self.root,True)
        self.assertTrue((old/retention.MAC).exists())

    def test_failed_verification_never_commits_or_deletes(self):
        with patch('local_build.subprocess.run',side_effect=RuntimeError('failed')), \
                patch('local_build.git') as git,patch('build_retention.retire') as retire:
            with self.assertRaises(RuntimeError):
                local_build.finish([],None)
            git.assert_not_called()
            retire.assert_not_called()

    def test_branch_and_untracked_guard(self):
        for values in [[b'main'],[b'local/preview',b'new-secret.txt']]:
            with patch('local_build.git',side_effect=values), self.assertRaises(ValueError):
                local_build.source_state()
