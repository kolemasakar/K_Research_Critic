"""Interop with pinned Sentinel Stage127 wire producers; no listener or network."""
from hashlib import sha256
import importlib.util
import secrets
import time
import unittest

import test_kscience_report_custody as fixture
from krc_research.kscience_report_stage127_bridge import ReportPost, ROUTE, signed_report_reads
from krc_research.kscience_research_worker import OPERATION
from krc_research.stage131_artifact_nonce_registry import ArtifactNonceRegistry
from krc_research.stage131_project_descriptor_client import describe_envelope
from krc_research.stage131_project_signed_read import IDENTITY as READ_IDENTITY, KEY_ID
from krc_research.stage132_project_post_wire import IDENTITY

POST_KEY = b"P" * 32
READ_KEY = b"R" * 32
POST_KEY_ID = "fixture-post"
PEER = 987
HAS_SENTINEL = all(importlib.util.find_spec(n) for n in (
    "identity_assertion", "krc_envelope", "artifact_get_signed_envelope127",
))


@unittest.skipUnless(HAS_SENTINEL, "Pinned Sentinel transport source is not on PYTHONPATH")
class Stage127BridgeTests(unittest.TestCase):
    def setUp(self):
        self.fx = fixture.ReportCustodyTests()
        self.addCleanup(self.fx.doCleanups)
        self.fx.setUp()
        self.rid = self.fx.rid
        self.options = dict(custody=self.fx.service, uid_keys={PEER: {POST_KEY_ID: POST_KEY}},
                            sentinel_uid=PEER, rid=self.rid, request_sha256=self.fx.digest)
        self.post = ReportPost(**self.options, enabled=True)
        self.nonce_path = self.fx.root / "nonces.sqlite"
        self.read = self.make_reader()

    def make_reader(self, *, enabled=True):
        return signed_report_reads(custody=self.fx.service, rid=self.rid,
                                   nonce_registry=ArtifactNonceRegistry(self.nonce_path),
                                   key=READ_KEY, sentinel_uid=PEER, enabled=enabled)

    def message(self, *, operation=OPERATION, payload=None, identity=None, rid=None, issued_at=None):
        from identity_assertion import sign_assertion
        from krc_envelope import build_envelope
        wire = build_envelope({"operation": operation,
                               "payload": {"request_sha256": self.fx.digest} if payload is None else payload},
                              verified_identity=dict(IDENTITY, oidc_verified=True, tailnet_verified=True),
                              request_id=rid or self.rid)
        if identity is not None:
            wire["identity"] = identity
        return sign_assertion(wire, key=POST_KEY, key_id=POST_KEY_ID, issued_at=issued_at)

    def read_message(self, artifact_id, *, rid=None):
        from artifact_get_signed_envelope127 import sign_source_candidate
        return sign_source_candidate(
            dict(version="krc-artifact-get/1", operation="artifact.read", request_id=rid or self.rid,
                 artifact_id=artifact_id, identity=READ_IDENTITY,
                 auth=dict(key_id=KEY_ID, issued_at_epoch=int(time.time()), nonce=secrets.token_hex(24),
                           mac_sha256="")),
            secret=READ_KEY,
        )

    def queue_and_finish(self):
        self.fx.decide(self.fx.proposal)
        self.assertEqual(self.post.accept(self.message(), peer_uid=PEER)[0], 202)
        self.post.run_queued()
        return self.fx.service.propose_read(self.rid)

    def test_default_off_both_legs(self):
        self.assertEqual(ReportPost(**self.options).accept(self.message(), peer_uid=PEER)[0], 404)
        self.assertEqual(self.make_reader(enabled=False).execute(self.read_message("a" * 48),
                                                                  peer_uid=PEER)["http_status"], 404)

    def test_signed_ack_no_artifact_or_work_and_restart_is_safe(self):
        self.fx.decide(self.fx.proposal)
        signed = self.message()
        for _ in range(2):
            self.assertEqual(self.post.accept(signed, peer_uid=PEER),
                             (202, {"version": ROUTE, "request_id": self.rid, "status": "accepted"}))
        self.fx.fake_search.assert_not_called()
        self.fx.service = self.fx.reopen()
        self.options["custody"] = self.fx.service
        worker = ReportPost(**self.options, enabled=True)
        self.assertEqual(worker.run_queued(), {"status": "COMMITTED_PRIVATE"})
        with self.assertRaisesRegex(ValueError, "EXECUTION_NOT_CLAIMED"):
            worker.run_queued()
        self.fx.fake_search.assert_called_once()

    def test_worker_demands_admission_and_post_demands_owner_decision(self):
        self.assertEqual(self.post.accept(self.message(), peer_uid=PEER)[0], 403)
        self.fx.decide(self.fx.proposal)
        with self.assertRaisesRegex(ValueError, "EXECUTION_NOT_QUEUED"):
            self.post.run_queued()
        self.fx.fake_search.assert_not_called()

    def test_wrong_signed_scope_or_peer_cannot_queue(self):
        self.fx.decide(self.fx.proposal)
        tampered = self.message()
        tampered["transport_auth"]["mac"] = "0" * 64
        options = [
            (tampered, PEER), (self.message(), PEER + 1),
            (self.message(issued_at="2020-01-01T00:00:00Z"), PEER),
            (self.message(operation="research.profile.validate"), PEER),
            (self.message(rid="KS-" + "a" * 32), PEER),
            (self.message(payload={"request_sha256": "f" * 64}), PEER),
            (self.message(payload={"request_sha256": self.fx.digest, "approved": True}), PEER),
            (self.message(identity=dict(IDENTITY, workflow_ref="refs/heads/other")), PEER),
        ]
        for message, peer in options:
            with self.subTest(message=message["operation"], peer=peer):
                self.assertEqual(self.post.accept(message, peer_uid=peer)[0], 403)
        with self.assertRaisesRegex(ValueError, "EXECUTION_NOT_QUEUED"):
            self.post.run_queued()

    def test_real_signed_describe_read_and_replay(self):
        proposal = self.queue_and_finish()
        aid = proposal["scope"]["artifact"]["artifact_id"]
        denied = self.read.execute(self.read_message(aid), peer_uid=PEER)
        self.assertEqual(denied["http_status"], 403)
        self.fx.decide(proposal)
        self.assertEqual(self.read.execute(self.read_message(aid, rid="KS-" + "f" * 32),
                                           peer_uid=PEER)["http_status"], 403)
        signed = self.read_message(aid)
        describe = self.read.describe(describe_envelope(signed, READ_KEY)[0], peer_uid=PEER)
        self.assertEqual(describe["http_status"], 200)
        result = self.read.execute(signed, peer_uid=PEER)
        self.assertEqual(result["http_status"], 200)
        with result["body_file"] as spool:
            data = spool.read()
        self.assertEqual(sha256(data).hexdigest(), describe["body"]["sha256"])
        self.assertEqual(len(data), describe["body"]["size_bytes"])
        self.assertIn(b"Fictional Study", data)
        self.assertEqual(self.make_reader().execute(signed, peer_uid=PEER)["http_status"], 403)
        self.fx.decide(proposal, "CANCEL")
        self.assertEqual(self.read.execute(self.read_message(aid), peer_uid=PEER)["http_status"], 403)

    def test_science_accepts_only_signed_scoped_bytes(self):
        if not importlib.util.find_spec("kscience_krc_report_exchange"):
            self.skipTest("Pinned K_Science consumer is not on PYTHONPATH")
        from kscience_krc_report_exchange import accept_report
        p = self.queue_and_finish()
        self.fx.decide(p)
        signed = self.read_message(p["scope"]["artifact"]["artifact_id"])
        d = self.read.describe(describe_envelope(signed, READ_KEY)[0], peer_uid=PEER)["body"]
        result = self.read.execute(signed, peer_uid=PEER)
        with result["body_file"] as spool:
            raw = spool.read()
        artifact = {k: v for k, v in d.items() if k != "request_id"}
        descriptor = dict(version="krc-transport/2", request_id=self.rid, status="completed",
                          delivery="artifact", artifact=artifact)
        accepted = accept_report(
            self.fx.req, descriptor, raw, trusted_rid=self.rid, now_epoch=self.fx.now, require_audit=True,
            headers={"content-type": "application/octet-stream", "content-length": str(len(raw)),
                     "x-content-sha256": artifact["sha256"], "cache-control": "no-store",
                     "x-content-type-options": "nosniff"},
        )
        self.assertEqual(accepted["report"]["critic"]["verdict"], "REVISE")
