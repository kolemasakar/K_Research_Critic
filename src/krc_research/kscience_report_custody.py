"""Default-off K_Science report custody candidate, internal host composition only.

An authenticated host must supply the principal and authenticated owner events.
Do not expose these methods as RPCs or add them to the legacy artifact reader.
"""
import hashlib
import json
import secrets
import sqlite3

from .kscience_crossref_tools import MAX_QUERY_BYTES, PROVIDER_ID, run_crossref_report
from .kscience_report_assembly import (
    MAX_BYTES, RID, SHA, canonical, matches, need, pinned_request,
)
from .kscience_research_worker import OPERATION, POLICY, ReportScope
from .stage131_n39_single_owner_chat_consent import profile_hash

PRINCIPAL = "K_Science"
EXEC_CHANNEL = "kscience-report-execution"
READ_CHANNEL = "kscience-report-release"


def _rid():
    return "KS-" + secrets.token_hex(16)


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _json(value):
    return canonical(value).decode("utf-8")


class ReportCustody:
    """Compose the existing Stage131 approval ledger and private Stage117 store.

    The approval table is the only execution claimer. A unique durable task
    prevents a second proposal with a new RID. A separate approval row is
    required to release one committed artifact. Broken/ambiguous jobs stay
    closed; no retry, implicit state initialization, or transport side effect.
    """

    @classmethod
    def provision(cls, ledger):
        """Explicit setup only within a dedicated, private candidate state root."""
        need(ledger.authorized_principal == PRINCIPAL, "PRINCIPAL_DENIED")
        with ledger._db() as db:
            db.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE candidate_report_jobs(
                    rid TEXT PRIMARY KEY REFERENCES approvals(request_id),
                    task TEXT NOT NULL UNIQUE, request_sha TEXT NOT NULL,
                    profile_json TEXT NOT NULL, artifact_json TEXT);

                CREATE TABLE candidate_report_admissions(
                    rid TEXT PRIMARY KEY REFERENCES candidate_report_jobs(rid),
                    request_sha TEXT NOT NULL);
                CREATE TABLE candidate_report_reads(
                    grant_id TEXT PRIMARY KEY REFERENCES approvals(request_id),
                    rid TEXT NOT NULL UNIQUE REFERENCES candidate_report_jobs(rid),
                    profile_json TEXT NOT NULL);
                COMMIT;
            """)

    def __init__(self, ledger, exchange, *, enabled=False, read_json=None, window_open=None):
        need(enabled is True and ledger.authorized_principal == PRINCIPAL, "CUSTODY_DISABLED")
        self.ledger, self.exchange, self.read_json = ledger, exchange, read_json
        self.window_open = window_open if window_open is not None else lambda: True
        with ledger._db() as db:
            names = db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name IN"
                               " ('candidate_report_jobs','candidate_report_reads','candidate_report_admissions')").fetchall()
        need(len(names) == 3, "CUSTODY_NOT_PROVISIONED")

    @staticmethod
    def _proposal(db, rid, channel, profile):
        db.execute("INSERT INTO approvals(request_id,chat_id,profile_sha256,status) "
                   "VALUES(?,?,?,'PROPOSED')", (rid, channel, profile_hash(profile)))

    def propose_execution(self, request):
        digest = _digest(canonical(request))
        pinned_request(request, digest)
        need(not request["source_ids"], "SOURCE_SEEDS_NOT_SUPPORTED")
        need(len(request["question"].strip().encode("utf-8")) <= MAX_QUERY_BYTES,
             "CROSSREF_SEARCH_SCOPE")
        rid = _rid()
        profile = dict(action="EXECUTE", principal=PRINCIPAL, provider_id=PROVIDER_ID,
                       operation=OPERATION, policy=POLICY, request_id=rid,
                       request_sha256=digest, request=request)
        try:
            with self.ledger._db() as db:
                db.execute("BEGIN IMMEDIATE")
                self._proposal(db, rid, EXEC_CHANNEL, profile)
                db.execute("INSERT INTO candidate_report_jobs(rid,task,request_sha,profile_json) "
                           "VALUES(?,?,?,?)", (rid, request["task_id"], digest, _json(profile)))
                db.execute("COMMIT")
        except sqlite3.IntegrityError:
            raise ValueError("TASK_ALREADY_PROPOSED") from None
        return dict(proposal_id=rid, channel=EXEC_CHANNEL, scope=profile, sha256=profile_hash(profile))

    def decide(self, proposal_id, *, verified_owner_event):
        """Use the existing ledger verifier; caller-provided booleans are not consent."""
        need(matches(RID, proposal_id), "PROPOSAL_ID")
        with self.ledger._db() as db:
            row = db.execute(
                "SELECT a.chat_id FROM approvals a WHERE a.request_id=? AND "
                "(EXISTS(SELECT 1 FROM candidate_report_jobs j WHERE j.rid=a.request_id) OR "
                " EXISTS(SELECT 1 FROM candidate_report_reads r WHERE r.grant_id=a.request_id))",
                (proposal_id,)).fetchone()
        need(row is not None and self.ledger.decide(request_id=proposal_id, chat_id=row[0],
                                                   event=verified_owner_event), "DECISION_DENIED")

    def _job(self, db, rid):
        row = db.execute(
            "SELECT j.request_sha,j.profile_json,j.artifact_json,a.profile_sha256,a.status "
            "FROM candidate_report_jobs j JOIN approvals a ON a.request_id=j.rid "
            "WHERE j.rid=? AND a.chat_id=?", (rid, EXEC_CHANNEL)).fetchone()
        need(row is not None, "JOB_NOT_FOUND")
        digest, profile, artifact, approved, status = row
        profile = json.loads(profile)
        need(profile_hash(profile) == approved and profile["request_sha256"] == digest,
             "JOB_SCOPE_MISMATCH")
        return digest, profile, json.loads(artifact) if artifact else None, status

    def admit(self, *, principal, rid, request_sha256):
        """Durably queue an approved exact request without running the worker."""
        need(self.window_open() is True, "REPORT_WINDOW_CLOSED")
        need(principal == PRINCIPAL and matches(RID, rid) and matches(SHA, request_sha256),
             "EXECUTION_SCOPE")
        with self.ledger._db() as db:
            db.execute("BEGIN IMMEDIATE")
            digest, _, _, state = self._job(db, rid)
            row = db.execute("SELECT request_sha FROM candidate_report_admissions WHERE rid=?",
                             (rid,)).fetchone()
            need(digest == request_sha256, "EXECUTION_DIGEST_MISMATCH")
            need(state in ("APPROVED", "RUNNING", "COMPLETED"), "EXECUTION_NOT_APPROVED")
            if state in ("APPROVED", "RUNNING"):
                expires = db.execute("SELECT expires_at FROM approvals WHERE request_id=?",
                                     (rid,)).fetchone()[0]
                need(expires is not None and expires > self.ledger.clock(), "EXECUTION_NOT_APPROVED")
            if row is None:
                need(state == "APPROVED", "EXECUTION_NOT_APPROVED")
                db.execute("INSERT INTO candidate_report_admissions VALUES(?,?)", (rid, digest))
            else:
                need(row[0] == digest, "EXECUTION_DIGEST_MISMATCH")
            db.execute("COMMIT")

    def queued_run(self, *, principal, rid, request_sha256):
        need(principal == PRINCIPAL and matches(RID, rid) and matches(SHA, request_sha256),
             "EXECUTION_SCOPE")
        with self.ledger._db() as db:
            row = db.execute("SELECT request_sha FROM candidate_report_admissions WHERE rid=?",
                             (rid,)).fetchone()
        need(row == (request_sha256,), "EXECUTION_NOT_QUEUED")
        return self.run(principal=principal, rid=rid, request_sha256=request_sha256)

    def run(self, *, principal, rid, request_sha256):
        need(principal == PRINCIPAL and matches(RID, rid) and matches(SHA, request_sha256),
             "EXECUTION_SCOPE")
        with self.ledger._db() as db:
            digest, profile, _, _ = self._job(db, rid)
        need(request_sha256 == digest, "EXECUTION_DIGEST_MISMATCH")
        request = profile["request"]
        expected = ReportScope(rid, request["task_id"], digest, request["profile_sha256"],
                               provider_id=PROVIDER_ID)

        def claim(scope):
            return self.window_open() is True and scope == expected and self.ledger.claim_execution(rid)

        def continuing(scope):
            return self.window_open() is True and scope == expected and self.ledger.can_continue(rid)

        options = {} if self.read_json is None else {"read_json": self.read_json}
        raw = run_crossref_report(request, trusted_rid=rid, approved_request_sha256=digest,
                                  claim_execution=claim, can_continue=continuing, **options)
        need(continuing(expected), "EXECUTION_REVOKED")
        artifact = self.exchange.store_bytes(raw, principal=principal, request_id=rid,
                                             filename="research-result.json",
                                             media_type="application/json")
        need(artifact["sha256"] == _digest(raw) and artifact["size_bytes"] == len(raw),
             "PRIVATE_ARTIFACT_MISMATCH")
        with self.ledger._db() as db:
            db.execute("BEGIN IMMEDIATE")
            now = int(self.ledger.clock())
            closed = db.execute("UPDATE approvals SET status='COMPLETED',completed_at=? "
                                "WHERE request_id=? AND status='RUNNING' AND expires_at>?",
                                (now, rid, now))
            need(closed.rowcount == 1, "EXECUTION_REVOKED")
            need(self.window_open() is True, "REPORT_WINDOW_CLOSED")
            stored = db.execute("UPDATE candidate_report_jobs SET artifact_json=? "
                                "WHERE rid=? AND artifact_json IS NULL", (_json(artifact), rid))
            need(stored.rowcount == 1, "ARTIFACT_ALREADY_COMMITTED")
            db.execute("COMMIT")
        # No legacy artifact registration, descriptor, or content on execution.
        return {"status": "COMMITTED_PRIVATE"}

    def propose_read(self, rid):
        """Return a private approval prompt for the trusted owner handler only."""
        need(matches(RID, rid), "REQUEST_ID")
        grant_id = _rid()
        try:
            with self.ledger._db() as db:
                db.execute("BEGIN IMMEDIATE")
                digest, _, artifact, status = self._job(db, rid)
                need(status == "COMPLETED" and artifact is not None and
                     artifact["expires_at_epoch"] > self.ledger.clock(), "RESULT_NOT_AVAILABLE")
                profile = dict(action="READ", principal=PRINCIPAL, request_id=rid,
                               request_sha256=digest, artifact=artifact)
                self._proposal(db, grant_id, READ_CHANNEL, profile)
                db.execute("INSERT INTO candidate_report_reads VALUES(?,?,?)",
                           (grant_id, rid, _json(profile)))
                db.execute("COMMIT")
        except sqlite3.IntegrityError:
            raise ValueError("READ_ALREADY_PROPOSED") from None
        return dict(proposal_id=grant_id, channel=READ_CHANNEL, scope=profile, sha256=profile_hash(profile))

    def _authorized_artifact(self, principal, rid, grant_id, artifact_id, artifact_sha256):
        need(self.window_open() is True, "REPORT_WINDOW_CLOSED")
        need(principal == PRINCIPAL and matches(RID, rid) and matches(RID, grant_id),
             "READ_DENIED")
        with self.ledger._db() as db:
            db.execute("BEGIN")
            digest, _, artifact, status = self._job(db, rid)
            now = self.ledger.clock()
            row = db.execute(
                "SELECT r.profile_json,a.profile_sha256 FROM candidate_report_reads r "
                "JOIN approvals a ON a.request_id=r.grant_id WHERE r.grant_id=? AND r.rid=? "
                "AND a.chat_id=? AND a.status='APPROVED' AND a.expires_at>?",
                (grant_id, rid, READ_CHANNEL, now)).fetchone()
            need(status == "COMPLETED" and artifact is not None and row is not None and
                 artifact["artifact_id"] == artifact_id and artifact["sha256"] == artifact_sha256 and
                 artifact["expires_at_epoch"] > now, "READ_DENIED")
            profile = json.loads(row[0])
            need(profile_hash(profile) == row[1] and profile == dict(
                action="READ", principal=principal, request_id=rid, request_sha256=digest,
                artifact=artifact), "READ_DENIED")
        return artifact

    def queued_read_scope(self, *, principal, rid, artifact_id):
        """Resolve a signed RID/artifact pair to the approved private read tuple."""
        need(principal == PRINCIPAL and matches(RID, rid), "READ_DENIED")
        with self.ledger._db() as db:
            _, _, artifact, _ = self._job(db, rid)
            row = db.execute(
                "SELECT r.grant_id FROM candidate_report_reads r "
                "JOIN candidate_report_admissions a ON a.rid=r.rid WHERE r.rid=?", (rid,)).fetchone()
        need(row is not None and artifact is not None and artifact["artifact_id"] == artifact_id,
             "READ_DENIED")
        scope = dict(principal=principal, rid=rid, grant_id=row[0], artifact_id=artifact_id,
                     artifact_sha256=artifact["sha256"])
        descriptor = self._authorized_artifact(principal, rid, row[0], artifact_id, artifact["sha256"])
        return scope, descriptor

    def read(self, *, principal, rid, grant_id, artifact_id, artifact_sha256):
        """Return bounded bytes privately; the host must still authenticate transport."""
        scope = (principal, rid, grant_id, artifact_id, artifact_sha256)
        artifact = self._authorized_artifact(*scope)
        need(0 < artifact["size_bytes"] <= MAX_BYTES, "ARTIFACT_BOUND")
        gathered = bytearray()
        for chunk in self.exchange.read_stream(artifact_id, principal=principal, request_id=rid):
            need(len(gathered) + len(chunk) <= artifact["size_bytes"], "ARTIFACT_BOUND")
            gathered.extend(chunk)
        raw = bytes(gathered)
        need(len(raw) == artifact["size_bytes"] and _digest(raw) == artifact_sha256,
             "PRIVATE_ARTIFACT_MISMATCH")
        need(self._authorized_artifact(*scope) == artifact, "READ_DENIED")
        return dict(version="krc-transport/2", request_id=rid, status="completed",
                    delivery="artifact", artifact=artifact), raw
