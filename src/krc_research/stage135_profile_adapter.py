"""Read-only adapter for the existing KRC consent ledger; no startup."""
import os
import sqlite3
import stat
import time
from pathlib import Path
from contextlib import closing
from .stage135_prepared_read import strict_json, canonical, digest, rid_ok, deny, Denied

class ProfileLookup:
    def __init__(self, state, *, clock=time.time):
        self.root = Path(state)
        if not self.root.is_absolute():
            raise ValueError("absolute state required")
        self.clock = clock

    def __call__(self, rid):
        if not rid_ok(rid):
            deny(400,"INVALID_REQUEST")
        path = self.root / "consent.sqlite"
        try:
            s = self.root.lstat()
            f = path.lstat()
            if (not stat.S_ISDIR(s.st_mode) or s.st_uid != os.geteuid()
                or s.st_mode & 0o077 or not stat.S_ISREG(f.st_mode)
                or f.st_uid != os.geteuid() or f.st_mode & 0o077 or f.st_nlink != 1):
                deny(503,"BACKEND_UNAVAILABLE")
            with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=3)) as db:
                db.execute("PRAGMA query_only=ON")
                row = db.execute("""SELECT a.profile_sha256,a.status,a.expires_at,p.profile_json
                    FROM approvals a JOIN project_profiles p USING(request_id)
                    WHERE a.request_id=?""",(rid,)).fetchone()
        except (OSError,sqlite3.Error):
            deny(503,"BACKEND_UNAVAILABLE")
        if row is None:
            deny()
        expected,state,expires,raw = row
        if state not in ("PROPOSED","APPROVED"):
            deny()
        if state=="APPROVED" and (type(expires) is not int or expires<=int(self.clock())):
            deny()
        try:
            profile = strict_json(raw.encode("utf-8"))
            if not isinstance(profile,dict) or digest(canonical(profile))!=expected:
                deny(502,"UPSTREAM_INVALID_RESPONSE")
        except Denied:
            raise
        except (AttributeError,TypeError,ValueError,UnicodeError,RecursionError):
            deny(502,"UPSTREAM_INVALID_RESPONSE")
        return profile,state
