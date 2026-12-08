"""Compose only a pre-provisioned report state and existing Stage127 roles."""
from contextlib import closing
import os
from pathlib import Path

from .artifact_stage117 import HardenedExchange
from .kscience_report_custody import PRINCIPAL, ReportCustody
from .kscience_report_service_binding import ScopedSignedRead
from .kscience_report_stage127_bridge import ReportPost, signed_report_reads
from .report_launch_window import require
from .stage131_n39_project_channel_consent import ProjectChannelVerifier
from .stage131_n39_single_owner_chat_consent import SingleOwnerConsentLedger
from .stage131_project_signed_read import checked, ro

STATE=Path("/var/lib/krc-report-pilot/state")


def _custody(window,phase):
    require((os.geteuid(),os.getegid())==(1002,984) and window.permits(phase),
            "REPORT_STATE_ROLE")
    require(STATE.resolve()==STATE,"REPORT_STATE_PATH")
    checked(STATE,directory=True)
    artifact_root=STATE/"artifacts"
    checked(artifact_root,directory=True)
    checked(artifact_root/"objects",directory=True)
    db=STATE/"consent.sqlite"
    for path, tables in ((db,("approvals","candidate_report_jobs",
                              "candidate_report_reads","candidate_report_admissions")),
                         (artifact_root/"index.sqlite3",("objects",))):
        with closing(ro(path)) as open_db:
            for table in tables:
                open_db.execute("SELECT * FROM "+table+" LIMIT 0")
    # No proposal, approval, or new private store is created by this adapter.
    ledger=SingleOwnerConsentLedger(db,verifier=ProjectChannelVerifier(),
                                     authorized_principal=PRINCIPAL)
    return ReportCustody(ledger,HardenedExchange(artifact_root),enabled=True,
                         window_open=lambda:window.permits(phase))


def report_post(window):
    return ReportPost(custody=_custody(window,"submit"),uid_keys={},sentinel_uid=987,
                      rid=window.request_id,request_sha256=window.request_sha256,enabled=True)


class _ReadGate:
    def __init__(self,window,reader=None):
        self.window,self.reader=window,reader

    def _call(self,method,message,peer_uid):
        if (self.reader is None or not self.window.permits("receive") or
                not isinstance(message,dict) or message.get("artifact_id")!=self.window.artifact_id):
            return {"http_status":403,"content_type":"application/json","body":{"error":"FORBIDDEN"}}
        return getattr(self.reader,method)(message,peer_uid=peer_uid)

    def execute(self,message,*,peer_uid):
        return self._call("execute",message,peer_uid)

    def describe(self,message,*,peer_uid):
        return self._call("describe",message,peer_uid)


def report_read(window,*,legacy,key,registry):
    read=None
    if window.permits("receive"):
        read=signed_report_reads(custody=_custody(window,"receive"),rid=window.request_id,
            nonce_registry=registry,key=key,sentinel_uid=987,enabled=True)
    return ScopedSignedRead(legacy=legacy,report=_ReadGate(window,read),
                            reviewed_rid=window.request_id,enabled=True)
