"""Default-off pilot composition with existing Stage127 signed request formats.

This module has no HTTP/UDS listener or service hookup. It is scoped to a
single explicitly reviewed RID and digest, not a generic legacy operation.
"""
import sqlite3
import tempfile

from .artifact_exchange import ExchangeError
from .kscience_report_assembly import RID, SHA, matches, need
from .kscience_report_custody import PRINCIPAL
from .kscience_research_worker import OPERATION
from .stage131_project_signed_read import ProjectSignedArtifactBoundary, ReadDenied
from .stage132_project_post_wire import IDENTITY
from .transport_auth123b import verify

ROUTE = "kscience-report-delivery/1"
DENIED = {"error": "OPERATION_DENIED"}


class ReportPost:
    """Use the existing verified Stage127 assertion; never start work inline."""

    def __init__(self, *, custody, uid_keys, sentinel_uid, rid, request_sha256, enabled=False):
        need(matches(RID, rid) and matches(SHA, request_sha256) and
             type(sentinel_uid) is int and sentinel_uid > 0, "PILOT_SCOPE")
        self.custody, self.uid_keys, self.uid = custody, uid_keys, sentinel_uid
        self.rid, self.digest, self.enabled = rid, request_sha256, enabled is True

    def accept(self, message, *, peer_uid):
        if not self.enabled:
            return 404, {"error": "NOT_FOUND"}
        if peer_uid != self.uid:
            return 403, dict(DENIED)
        try:
            signed = verify(message, peer_uid=peer_uid, uid_keys=self.uid_keys,
                            claim_allowlist={tuple(IDENTITY.values())})
            return self.accept_verified(signed)
        except (ValueError, TypeError, KeyError, OverflowError):
            return 403, dict(DENIED)

    def accept_verified(self, signed):
        """Trusted local broker only, after Stage132 relay MAC and peer checks."""
        if not self.enabled:
            return 404, {"error": "NOT_FOUND"}
        try:
            if (signed["identity"] != IDENTITY or signed["operation"] != OPERATION or
                    signed["request_id"] != self.rid or
                    signed["payload"] != {"request_sha256": self.digest}):
                return 403, dict(DENIED)
            self.custody.admit(principal=PRINCIPAL, rid=self.rid, request_sha256=self.digest)
        except (ValueError, TypeError, KeyError, OverflowError):
            return 403, dict(DENIED)
        except (sqlite3.Error, OSError):
            return 503, {"error": "BACKEND_UNAVAILABLE"}
        return 202, {"version": ROUTE, "request_id": self.rid, "status": "accepted"}

    def run_queued(self):
        """Call only from the local staging worker, never a network handler."""
        need(self.enabled, "PILOT_DISABLED")
        return self.custody.queued_run(principal=PRINCIPAL, rid=self.rid, request_sha256=self.digest)


class _ReportReadAuthority:
    def __init__(self, custody, rid):
        need(matches(RID, rid), "PILOT_SCOPE")
        self.custody, self.rid = custody, rid

    def _resolve(self, scope):
        if scope["request_id"] != self.rid:
            raise ReadDenied(403, "FORBIDDEN")
        try:
            return self.custody.queued_read_scope(
                principal=scope["principal"], rid=self.rid, artifact_id=scope["artifact_id"])
        except ValueError:
            raise ReadDenied(403, "FORBIDDEN") from None

    def descriptor(self, scope):
        _, artifact = self._resolve(scope)
        return {"request_id": self.rid, **artifact}

    def spool(self, scope):
        bound, artifact = self._resolve(scope)
        try:
            result, raw = self.custody.read(**bound)
        except ExchangeError as exc:
            if exc.code == "ARTIFACT_EXPIRED":
                raise ReadDenied(410, "GONE") from None
            raise ReadDenied(502, "UPSTREAM_INVALID_RESPONSE") from None
        except ValueError:
            raise ReadDenied(403, "FORBIDDEN") from None
        if result["artifact"] != artifact:
            raise ReadDenied(502, "UPSTREAM_INVALID_RESPONSE")
        spool = tempfile.TemporaryFile(mode="w+b")
        try:
            spool.write(raw)
            spool.seek(0)
        except BaseException:
            spool.close()
            raise
        return spool, {"request_id": self.rid, **artifact}


def signed_report_reads(*, custody, rid, nonce_registry, key, sentinel_uid, enabled=False):
    """Bind the existing signed describe/read verifier to the private report authority."""
    return ProjectSignedArtifactBoundary(
        authority=_ReportReadAuthority(custody, rid), nonce_registry=nonce_registry,
        key=key, peer_uid=sentinel_uid, enabled=enabled,
    )
