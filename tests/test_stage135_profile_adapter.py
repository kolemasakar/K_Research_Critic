import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from krc_research.stage135_prepared_read import canonical, digest, Denied
from krc_research.stage135_profile_adapter import ProfileLookup

RID="KS-"+"a"*32
PROFILE={"operation":"synthetic.test","payload":{"value":1}}
NOW=1795636800

class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.path=self.root/"consent.sqlite"
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript("CREATE TABLE approvals(request_id TEXT PRIMARY KEY,profile_sha256 TEXT,status TEXT,expires_at INTEGER); CREATE TABLE project_profiles(request_id TEXT PRIMARY KEY,profile_json TEXT NOT NULL);")
            db.execute("INSERT INTO approvals VALUES(?,?,?,?)",(RID,digest(canonical(PROFILE)),"PROPOSED",None))
            db.execute("INSERT INTO project_profiles VALUES(?,?)",(RID,canonical(PROFILE).decode()))
            db.commit()
        self.path.chmod(0o600)
        self.lookup=ProfileLookup(self.root,clock=lambda:NOW)
    def update(self,sql,args=()):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute(sql,args)
            db.commit()
    def reject(self,status,rid=RID):
        with self.assertRaises(Denied) as c:
            self.lookup(rid)
        self.assertEqual(c.exception.status,status)
    def test_proposed_unchanged(self):
        before=self.path.read_bytes()
        self.assertEqual(self.lookup(RID),(PROFILE,"PROPOSED"))
        self.assertEqual(self.path.read_bytes(),before)
    def test_approved(self):
        self.update("UPDATE approvals SET status='APPROVED', expires_at=?",(NOW+1,))
        self.assertEqual(self.lookup(RID),(PROFILE,"APPROVED"))
    def test_expired(self):
        self.update("UPDATE approvals SET status='APPROVED', expires_at=?",(NOW,))
        self.reject(403)
    def test_missing_expiry(self):
        self.update("UPDATE approvals SET status='APPROVED'")
        self.reject(403)
    def test_terminal(self):
        for state in ("RUNNING","COMPLETED","CANCELLED","EXPIRED","UNKNOWN"):
            with self.subTest(state=state):
                self.update("UPDATE approvals SET status=?",(state,))
                self.reject(403)
    def test_hash_mismatch(self):
        self.update("UPDATE approvals SET profile_sha256=?",("0"*64,))
        self.reject(502)
    def test_bad_json(self):
        self.update("UPDATE project_profiles SET profile_json=?",("{",))
        self.reject(502)
    def test_duplicate_json(self):
        self.update("UPDATE project_profiles SET profile_json=?",('{"a":1,"a":2}',))
        self.reject(502)
    def test_missing(self):
        self.reject(403,"KS-"+"b"*32)
    def test_invalid_rid(self):
        self.reject(400,"../private")
    def test_public_file(self):
        self.path.chmod(0o644)
        self.reject(503)
    def test_symlink(self):
        self.path.rename(self.root/"other.sqlite")
        self.path.symlink_to(self.root/"other.sqlite")
        self.reject(503)
    def test_missing_database(self):
        self.path.unlink()
        self.reject(503)
        self.assertFalse(self.path.exists())
    def test_public_directory(self):
        self.root.chmod(0o755)
        self.reject(503)
        self.root.chmod(0o700)
    def test_read_after_cancel(self):
        self.assertEqual(self.lookup(RID),(PROFILE,"PROPOSED"))
        self.update("UPDATE approvals SET status='CANCELLED'")
        self.reject(403)
