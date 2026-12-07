"""Offline exact-scope owner decisions and private artifact custody."""
from copy import deepcopy
from hashlib import sha256
import hmac
import importlib.util
from pathlib import Path
import secrets
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from krc_research.artifact_stage117 import HardenedExchange
from krc_research.kscience_report_assembly import REQUEST
from krc_research.kscience_report_custody import PRINCIPAL, ReportCustody
from krc_research.stage131_n39_single_owner_chat_consent import (
    SignedChatEventVerifier, SingleOwnerConsentLedger, canonical,
)

FIXTURE_KEY = b"test-only-key-not-usable-outside-fixture"
ISSUER = "unit-test-chat"
OWNER = "unit-test-owner"


class ReportCustodyTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.now = int(time.time())
        clock = lambda: self.now
        self.ledger = SingleOwnerConsentLedger(
            self.root / "owner.sqlite", authorized_principal=PRINCIPAL, clock=clock,
            verifier=SignedChatEventVerifier(owner_ref=OWNER, issuer=ISSUER, key=FIXTURE_KEY,
                                             clock=clock))
        self.store = HardenedExchange(self.root / "objects", free_bytes_min=0)
        self.fake_search = Mock(return_value={
            "status": "ok", "message-type": "work-list",
            "message": {"items": [{"DOI": "10.12345/test", "title": ["Fictional Study"]}]},
        })
        ReportCustody.provision(self.ledger)
        self.service = self.reopen()
        self.req = dict(version=REQUEST, task_id="SYNTH-custody", question="Test question?",
                        source_ids=[], profile_sha256="1" * 64)
        self.proposal = self.service.propose_execution(self.req)
        self.rid = self.proposal["proposal_id"]
        self.digest = self.proposal["scope"]["request_sha256"]

    def reopen(self):
        return ReportCustody(self.ledger, self.store, enabled=True, read_json=self.fake_search)

    def event(self, proposal, decision):
        event = dict(version=1, issuer=ISSUER, owner_ref=OWNER, request_id=proposal["proposal_id"],
                     chat_id=proposal["channel"], profile_sha256=proposal["sha256"], decision=decision,
                     event_ref=secrets.token_hex(16), issued_at=self.now)
        event["mac_sha256"] = hmac.new(FIXTURE_KEY, canonical(event), sha256).hexdigest()
        return event

    def decide(self, proposal, decision="APPROVE"):
        self.service.decide(proposal["proposal_id"], verified_owner_event=self.event(proposal, decision))

    def execute(self, **changes):
        opts = dict(principal=PRINCIPAL, rid=self.rid, request_sha256=self.digest) | changes
        return self.service.run(**opts)

    def read_args(self, proposal):
        artifact = proposal["scope"]["artifact"]
        return dict(principal=PRINCIPAL, rid=self.rid, grant_id=proposal["proposal_id"],
                    artifact_id=artifact["artifact_id"], artifact_sha256=artifact["sha256"])

    def ready(self):
        self.decide(self.proposal)
        self.assertEqual(self.execute(), {"status": "COMMITTED_PRIVATE"})
        return self.service.propose_read(self.rid)

    def test_default_off_and_no_implicit_provision(self):
        with self.assertRaisesRegex(ValueError, "CUSTODY_DISABLED"):
            ReportCustody(self.ledger, self.store, read_json=self.fake_search)
        with self.ledger._db() as db:
            db.execute("DROP TABLE candidate_report_reads")
        with self.assertRaisesRegex(ValueError, "CUSTODY_NOT_PROVISIONED"):
            self.reopen()

    def test_owner_signature_and_exact_request_required(self):
        forged = self.event(self.proposal, "APPROVE")
        forged["profile_sha256"] = "f" * 64
        with self.assertRaisesRegex(ValueError, "DECISION_DENIED"):
            self.service.decide(self.rid, verified_owner_event=forged)
        with self.assertRaisesRegex(ValueError, "EXECUTION_NOT_CLAIMED"):
            self.execute()
        self.decide(self.proposal)
        with self.assertRaisesRegex(ValueError, "EXECUTION_DIGEST_MISMATCH"):
            self.execute(request_sha256="c" * 64)
        with self.assertRaisesRegex(ValueError, "EXECUTION_SCOPE"):
            self.execute(principal="Other")
        self.fake_search.assert_not_called()

    def test_read_binding_and_separate_signed_decision(self):
        read = self.ready()
        args = self.read_args(read)
        self.assertFalse(self.ledger.is_authorized(principal=PRINCIPAL, request_id=self.rid,
                                                   artifact_id=args["artifact_id"]))
        with self.assertRaisesRegex(ValueError, "READ_DENIED"):
            self.service.read(**args)
        other_grant_event = self.event(self.proposal, "APPROVE")
        with self.assertRaisesRegex(ValueError, "DECISION_DENIED"):
            self.service.decide(read["proposal_id"], verified_owner_event=other_grant_event)
        self.decide(read)
        for wrong in ({"principal": "Other"}, {"grant_id": self.rid},
                      {"artifact_sha256": "f" * 64}, {"artifact_id": "c" * 48}):
            with self.subTest(wrong=wrong), self.assertRaisesRegex(ValueError, "READ_DENIED"):
                self.service.read(**(args | wrong))
        descriptor, raw = self.service.read(**args)
        self.assertEqual(sha256(raw).hexdigest(), descriptor["artifact"]["sha256"])
        self.assertIn(b"Fictional Study", raw)
        self.assertEqual(self.fake_search.call_count, 1)

    def test_committed_read_reopens_but_execution_is_not_repeatable(self):
        read = self.ready()
        self.decide(read)
        self.service = self.reopen()
        with self.assertRaisesRegex(ValueError, "TASK_ALREADY_PROPOSED"):
            self.service.propose_execution(self.req)
        with self.assertRaisesRegex(ValueError, "EXECUTION_NOT_CLAIMED"):
            self.execute()
        self.assertIn(b"Fictional Study", self.service.read(**self.read_args(read))[1])
        self.fake_search.assert_called_once()

    def test_cancel_during_commit_leaves_no_readable_result(self):
        self.decide(self.proposal)
        store_bytes = self.store.store_bytes

        def revoke_after_storage(*args, **kwargs):
            result = store_bytes(*args, **kwargs)
            self.decide(self.proposal, "CANCEL")
            return result

        with patch.object(self.store, "store_bytes", side_effect=revoke_after_storage):
            with self.assertRaisesRegex(ValueError, "EXECUTION_REVOKED"):
                self.execute()
        with self.assertRaisesRegex(ValueError, "RESULT_NOT_AVAILABLE"):
            self.service.propose_read(self.rid)
        with self.assertRaisesRegex(ValueError, "EXECUTION_NOT_CLAIMED"):
            self.execute()
        self.fake_search.assert_called_once()

    def test_crash_after_storage_reopen_never_reruns_or_releases(self):
        self.decide(self.proposal)
        store_bytes = self.store.store_bytes

        def process_stops(*args, **kwargs):
            store_bytes(*args, **kwargs)
            raise RuntimeError("test crash after bytes committed")

        with patch.object(self.store, "store_bytes", side_effect=process_stops):
            with self.assertRaisesRegex(RuntimeError, "test crash"):
                self.execute()
        self.service = self.reopen()
        with self.assertRaisesRegex(ValueError, "RESULT_NOT_AVAILABLE"):
            self.service.propose_read(self.rid)
        with self.assertRaisesRegex(ValueError, "EXECUTION_NOT_CLAIMED"):
            self.execute()
        self.fake_search.assert_called_once()

    def test_revocation_during_read_prevents_egress(self):
        read = self.ready()
        self.decide(read)
        original = self.store.read_stream

        def revoked(*args, **kwargs):
            yield from original(*args, **kwargs)
            self.decide(read, "CANCEL")

        with patch.object(self.store, "read_stream", side_effect=revoked):
            with self.assertRaisesRegex(ValueError, "READ_DENIED"):
                self.service.read(**self.read_args(read))

    def test_expired_result_is_not_released(self):
        read = self.ready()
        self.decide(read)
        self.now = read["scope"]["artifact"]["expires_at_epoch"] + 1
        with self.assertRaisesRegex(ValueError, "READ_DENIED"):
            self.service.read(**self.read_args(read))

    def test_expired_consent_is_independent_of_artifact_expiry(self):
        read = self.ready()
        self.decide(read)
        with self.ledger._db() as db:
            db.execute("UPDATE approvals SET expires_at=? WHERE request_id=?",
                       (self.now, read["proposal_id"]))
        self.assertGreater(read["scope"]["artifact"]["expires_at_epoch"], self.now)
        with self.assertRaisesRegex(ValueError, "READ_DENIED"):
            self.service.read(**self.read_args(read))

    def test_modified_bytes_are_not_released(self):
        read = self.ready()
        self.decide(read)
        with patch.object(self.store, "read_stream", return_value=iter([b"tampered"])):
            with self.assertRaisesRegex(ValueError, "PRIVATE_ARTIFACT_MISMATCH"):
                self.service.read(**self.read_args(read))

    @unittest.skipUnless(importlib.util.find_spec("kscience_krc_report_exchange"),
                         "Pinned K_Science consumer is not on PYTHONPATH")
    def test_science_consumer_receives_only_approved_private_bytes(self):
        from kscience_krc_report_exchange import accept_report
        read = self.ready()
        self.decide(read)
        descriptor, raw = self.service.read(**self.read_args(read))
        result = accept_report(
            deepcopy(self.req), descriptor, raw, trusted_rid=self.rid, now_epoch=self.now,
            headers={"content-type": "application/octet-stream", "content-length": str(len(raw)),
                     "x-content-sha256": sha256(raw).hexdigest(), "cache-control": "no-store",
                     "x-content-type-options": "nosniff"}, require_audit=True,
        )
        self.assertEqual(result["report"]["critic"]["verdict"], "REVISE")
        self.assertEqual(result["report"]["sources"][0]["reference"], "https://doi.org/10.12345/test")
