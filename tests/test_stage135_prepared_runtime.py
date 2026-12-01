import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from krc_research.stage135_prepared_runtime import main, load_key
from krc_research.stage135_prepared_read import Registry, Denied, digest, canonical

class RuntimeTests(unittest.TestCase):
    def test_default_off(self):
        with patch("krc_research.stage135_prepared_runtime.load_key") as key:
            with patch("krc_research.stage135_prepared_runtime.PreparedServer") as server:
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(main([]),0)
                self.assertIn("STAGE135_DISABLED",out.getvalue())
                key.assert_not_called()
                server.assert_not_called()
    def test_missing_config(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as c:
                main(["--enable-reviewed-prepared-read"])
        self.assertEqual(c.exception.code,2)
    def test_same_uid(self):
        args=["--enable-reviewed-prepared-read","--state","/synthetic/state",
              "--consent-state","/synthetic/consent","--socket","/synthetic/run/s",
              "--key","/synthetic/key/k","--peer-uid",str(os.geteuid()),
              "--ipc-gid",str(os.getegid()),"--workflow","synthetic"]
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as c:main(args)
        self.assertEqual(c.exception.code,2)
    def test_nonroot_key_rejected(self):
        if os.geteuid()==0:self.skipTest("requires nonroot")
        with tempfile.TemporaryDirectory() as t:
            key=Path(t)/"key"
            key.write_bytes(bytes(range(32)))
            key.chmod(0o640)
            with self.assertRaises(ValueError):load_key(key,os.getegid())
    def test_symlink_key_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            key=Path(t)/"key"
            key.symlink_to("/dev/null")
            with self.assertRaises(OSError):load_key(key,os.getegid())
    def test_rollback_preserves_nonce_and_revocation(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            r=Registry(root)
            rid="KS-"+"a"*32
            i=dict(principal="K_Science",repository="kolemasakar/K_Science",
                workflow_ref="refs/heads/main",
                workflow_file_ref="kolemasakar/K_Science/.github/workflows/synthetic.yml@refs/heads/main",
                run_id="12345",run_attempt=1)
            body=canonical({"synthetic":True})
            r.prepare(rid,i,digest(body),digest(body),len(body))
            r.authorize(rid,decision="synthetic",now=100,ttl=900)
            self.assertTrue(r.claim("synthetic","K_Science","1"*32,100))
            r.revoke(rid)
            reopened=Registry(root)
            self.assertFalse(reopened.claim("synthetic","K_Science","1"*32,101))
            with self.assertRaises(Denied):reopened.descriptor(rid,i,101)
