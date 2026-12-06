import hashlib
import hmac
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from krc_research import stage135_prepared_read as reader
from krc_research.stage135_a07_preflight import PreflightDenied, verify_or_materialize
from krc_research.stage135_profile_adapter import ProfileLookup

BASE = Path(__file__).resolve().parents[1]
FIXTURE = json.loads((BASE / "docs/integrations/fixtures/stage135_a07_synthetic.json").read_text())
WORKFLOW = FIXTURE["grants"]["prepared_read"]["workflow_file_ref"]
# Synthetic offline fixture only. No live record identifiers or credentials.
RID = FIXTURE["descriptor"]["request_id"]


class A07Preflight(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.state, self.consent = base / "prepared", base / "consent"
        self.state.mkdir(mode=0o700)
        self.consent.mkdir(mode=0o700)
        self.db = self.consent / "consent.sqlite"
        fd = os.open(self.db, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        self.desc = dict(FIXTURE["descriptor"])
        profile = FIXTURE["profile"]
        self.body = reader.canonical(
            {"request_id": RID, "operation": profile["operation"], "payload": profile["payload"]})
        with sqlite3.connect(self.db) as c:
            c.executescript("CREATE TABLE approvals(request_id,profile_sha256,status,expires_at);"
                            "CREATE TABLE project_profiles(request_id,profile_json);")
            c.execute("INSERT INTO approvals VALUES(?,?,'PROPOSED',NULL)",
                      (RID, self.desc["profile_sha256"]))
            c.execute("INSERT INTO project_profiles VALUES(?,?)",
                      (RID, reader.canonical(profile).decode()))
        self.file = self.state / (RID + ".json")
        self.lookup = ProfileLookup(self.consent)

    def go(self, *, materialize=True, descriptor=None):
        return verify_or_materialize(self.state, self.desc if descriptor is None else descriptor,
                                     lookup=self.lookup, materialize=materialize)

    def test_materializes_exact_bytes_without_grants_and_is_idempotent(self):
        self.go()
        self.assertEqual(self.file.read_bytes(), self.body)
        s = self.file.stat()
        self.assertEqual((s.st_mode & 0o777, s.st_nlink), (0o600, 1))
        self.assertEqual(s.st_uid, os.geteuid())
        self.go()
        self.go(materialize=False)
        self.assertEqual(s.st_ino, self.file.stat().st_ino)
        self.assertEqual([self.file], list(self.state.iterdir()))

    def test_verify_never_creates_missing_file(self):
        with self.assertRaisesRegex(PreflightDenied, "BODY_MISSING"):
            self.go(materialize=False)
        self.assertEqual([], list(self.state.iterdir()))

    def test_wrong_pin_does_not_write(self):
        for name, value in (("body_sha256", "1"*64), ("size_bytes", 409), ("size_bytes", True),
                            ("operation", "research.inspection.review"),
                            ("profile_sha256", "1"*64), ("request_id", "../wrong")):
            with self.subTest(name=name, value=value), self.assertRaises(ValueError):
                self.go(descriptor=dict(self.desc, **{name: value}))
        self.assertEqual([], list(self.state.iterdir()))

    def test_refuses_nonfresh_records(self):
        for status in ("APPROVED", "CANCELLED", "COMPLETED"):
            with sqlite3.connect(self.db) as c:
                c.execute("UPDATE approvals SET status=?, expires_at=9999999999", (status,))
            with self.subTest(status=status), self.assertRaises(ValueError):
                self.go()
        self.assertFalse(self.file.exists())

    def test_refuses_wide_mode(self):
        self.go()
        self.file.chmod(0o644)
        with self.assertRaisesRegex(PreflightDenied, "FILE_CUSTODY"):
            self.go()
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o644)

    def test_refuses_symlink(self):
        target = self.state / "target"
        target.write_bytes(self.body)
        self.file.symlink_to(target)
        with self.assertRaises(OSError):
            self.go()
        self.assertTrue(self.file.is_symlink())
        self.assertEqual(target.read_bytes(), self.body)

    def test_refuses_hardlink(self):
        self.go()
        alias = self.state / "alias"
        os.link(self.file, alias)
        with self.assertRaisesRegex(PreflightDenied, "FILE_CUSTODY"):
            self.go()
        self.assertEqual(self.file.read_bytes(), alias.read_bytes())

    def test_refuses_fifo(self):
        os.mkfifo(self.file, 0o600)
        with self.assertRaisesRegex(PreflightDenied, "FILE_CUSTODY"):
            self.go()

    def test_refuses_corruption_without_replacing(self):
        self.go()
        corrupt = b"x" * len(self.body)
        self.file.write_bytes(corrupt)
        with self.assertRaisesRegex(PreflightDenied, "FILE_BYTES"):
            self.go()
        self.assertEqual(corrupt, self.file.read_bytes())

    def test_refuses_unsafe_directory(self):
        self.state.chmod(0o750)
        with self.assertRaisesRegex(PreflightDenied, "ROOT_CUSTODY"):
            self.go()

    def test_cli_prints_only_fixed_markers(self):
        base = [sys.executable, "-m", "krc_research.stage135_a07_preflight"]
        opts = ["--prepared-state", str(self.state), "--consent-state", str(self.consent)]
        for verb, expected in (("verify", 1), ("materialize", 0), ("verify", 0)):
            p = subprocess.run(base + [verb] + opts, input=json.dumps(self.desc),
                               text=True, capture_output=True, check=False)
            self.assertEqual(p.returncode, expected)
            self.assertEqual((p.stdout+p.stderr).strip(),
                             "A07_PREPARED_BODY_PREFLIGHT_"+("DENIED" if expected else "PASS"))

    def test_real_reader_reproduces_missing_file_and_reads_materialized_bytes(self):
        now, peer, key = 1700000000, os.geteuid()+1, b"x"*32
        idn = {"principal":"K_Science", "repository":"kolemasakar/K_Science",
               "workflow_ref":"refs/heads/main", "workflow_file_ref":WORKFLOW,
               "run_id":"1234", "run_attempt":1}
        r = reader.Registry(self.state)
        r.prepare(RID, idn, self.desc["profile_sha256"], self.desc["body_sha256"],
                  self.desc["size_bytes"])
        r.authorize(RID, decision="offline-regression-only", now=now, ttl=90)
        instance = reader.Reader(r, key=key, peer_uid=peer, allowed_workflow=WORKFLOW,
                                 profile_lookup=self.lookup, enabled=True, clock=lambda: now)

        def wire(i):
            msg = {"version":reader.VERSION, "operation":reader.OPERATION,
                   "request_id":RID, "identity":idn,
                   "auth":{"key_id":reader.KEY_ID, "issued_at_epoch":now, "nonce":f"{i:032x}"}}
            msg["auth"]["mac_sha256"] = hmac.new(
                key, reader.signing_bytes(msg), hashlib.sha256).hexdigest()
            return reader.canonical(msg)

        with self.assertRaises(reader.Denied) as exc:
            instance.read(wire(1), peer_uid=peer)
        self.assertEqual(exc.exception.status, 503)
        self.go()
        self.assertEqual(instance.read(wire(2), peer_uid=peer), self.body)


if __name__ == "__main__":
    unittest.main()
