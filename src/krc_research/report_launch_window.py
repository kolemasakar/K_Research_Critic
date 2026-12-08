"""Read a hash-pinned, root-owned staging report window; off unless requested."""
from dataclasses import dataclass
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import stat
import time

FILE=Path("/etc/krc-report-pilot/window.json")
MAX_BYTES=8192
RID=re.compile(r"KS-[a-f0-9]{32}\Z")
SHA=re.compile(r"[a-f0-9]{64}\Z")
COMMIT=re.compile(r"[a-f0-9]{40}\Z")
AID=re.compile(r"[a-f0-9]{48}\Z")
RUN=re.compile(r"[1-9][0-9]{0,24}\Z")


def require(value,reason):
    if not value:
        raise ValueError(reason)


def matches(pattern,value):
    return type(value) is str and pattern.fullmatch(value) is not None


@dataclass(frozen=True)
class ReportWindow:
    request_id: str
    request_sha256: str
    phase: str
    run_id: str
    commit_sha: str
    artifact_id: str | None
    starts_at: int
    expires_at: int

    def permits(self,phase,*,clock=time.time):
        return self.phase==phase and self.starts_at <= clock() < self.expires_at


def parse_window(raw,expected_sha,*,clock=time.time):
    require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES and matches(SHA,expected_sha)
            and hmac.compare_digest(hashlib.sha256(raw).hexdigest(),expected_sha),"REPORT_WINDOW_PIN")
    def unique(pairs):
        value=dict(pairs)
        require(len(value)==len(pairs),"REPORT_WINDOW_FIELDS")
        return value
    doc=json.loads(raw.decode("ascii"),object_pairs_hook=unique)
    require(type(doc) is dict and set(doc)=={
        "version","request_id","request_sha256","phase","run_id","commit_sha",
        "artifact_id","starts_at","expires_at","backup_sha256"
    } and doc["version"]=="kscience-report-launch/1","REPORT_WINDOW_FIELDS")
    require(matches(RID,doc["request_id"]) and matches(SHA,doc["request_sha256"]) and
            matches(SHA,doc["backup_sha256"]) and matches(RUN,doc["run_id"]) and
            matches(COMMIT,doc["commit_sha"]) and
            ((doc["phase"]=="submit" and doc["artifact_id"] is None) or
             (doc["phase"]=="receive" and matches(AID,doc["artifact_id"]))),"REPORT_WINDOW_SCOPE")
    start,end=doc["starts_at"],doc["expires_at"]
    require(type(start) is int and type(end) is int and 0 <= start <= clock() < end and
            0 < end-start <= 900,"REPORT_WINDOW_CLOSED")
    fields={k:v for k,v in doc.items() if k not in ("version","backup_sha256")}
    return ReportWindow(**fields)


def load_window(expected_sha,*,clock=time.time):
    parent=FILE.parent
    s=parent.lstat()
    require(parent.resolve()==parent and stat.S_ISDIR(s.st_mode) and
            (s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode))==(0,984,0o750),"REPORT_WINDOW_DIRECTORY")
    fd=os.open(FILE,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    with os.fdopen(fd,"rb") as f:
        s=os.fstat(f.fileno())
        require(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and
                (s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode))==(0,984,0o640),"REPORT_WINDOW_CUSTODY")
        raw=f.read(MAX_BYTES+1)
    return parse_window(raw,expected_sha,clock=clock)
