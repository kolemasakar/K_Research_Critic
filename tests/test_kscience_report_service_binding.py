"""Existing service-handler composition; real Unix sockets where allowed."""
import hashlib
import hmac
import io
import json
import os
import socket
import struct
import threading
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch

import test_kscience_report_custody as fixture
from krc_research.kscience_report_service_binding import (
    ReportRelayAuthority, ReportRelayClient, ScopedSignedRead, attach_report_gateway,
)
from krc_research.kscience_report_stage127_bridge import ReportPost, ROUTE
from krc_research.kscience_research_worker import OPERATION
from krc_research.stage131_artifact_nonce_registry import ArtifactNonceRegistry
from krc_research.stage132_project_post_relay import RelayServer, attach_pilot, make_message
from krc_research.stage132_project_post_runtime import compose_broker_authority
from krc_research.stage132_project_post_wire import DEFAULT_OPS, IDENTITY, denied
from krc_research.transport_auth123b import canonical
from krc_research.uds_verified123b import VerifiedStage123Handler, VerifiedStage123Server

POST = b"P" * 32
RELAY = b"L" * 32
PEER = os.geteuid()
GID = os.getegid()
KID = "fixture-post"


def envelope(rid, digest, operation=OPERATION):
    return dict(version="krc-transport/2", identity=dict(IDENTITY), request_id=rid,
                operation=operation, payload={"request_sha256": digest})


def sign_wire(unsigned):
    stamp = datetime.now(timezone.utc).isoformat()
    binding = dict(domain="KRC-TRANSPORT-IDENTITY/2", key_id=KID, issued_at=stamp,
                   envelope=unsigned)
    mac = hmac.new(POST, canonical(binding), hashlib.sha256).hexdigest()
    return dict(unsigned, transport_auth=dict(alg="HMAC-SHA256", key_id=KID, issued_at=stamp, mac=mac))


class BindingTests(unittest.TestCase):
    def setUp(self):
        self.fx = fixture.ReportCustodyTests()
        self.addCleanup(self.fx.doCleanups)
        self.fx.setUp()
        self.rid, self.digest = self.fx.rid, self.fx.digest
        self.legacy_broker = SimpleNamespace(
            enabled_operations=DEFAULT_OPS, execute=Mock(return_value=denied()))
        self.legacy_relay = SimpleNamespace(
            enabled_operations=DEFAULT_OPS, execute=Mock(return_value=denied()))
        self.report = ReportPost(custody=self.fx.service, uid_keys={}, sentinel_uid=max(1, PEER),
                                 rid=self.rid, request_sha256=self.digest, enabled=True)
        self.authority = ReportRelayAuthority(
            report=self.report, key=RELAY, peer_uid=PEER, peer_gid=GID,
            boundary=self.legacy_broker, registry=ArtifactNonceRegistry(self.fx.root / "relay.sqlite"))
        self.relay_path = self.fx.root / "relay.sock"
        self.relay = ReportRelayClient(self.relay_path, key=RELAY, expected_uid=PEER,
                                       expected_gid=GID, reviewed_rid=self.rid)

    def test_runtime_factory_keeps_default_and_requires_explicit_binding(self):
        options = dict(boundary=self.legacy_broker, registry=self.authority.registry,
                       key=RELAY, peer_uid=PEER, peer_gid=GID)
        msg = make_message(envelope(self.rid, self.digest), RELAY)
        self.fx.decide(self.fx.proposal)
        self.assertEqual(compose_broker_authority(**options).accept(msg, credentials=(PEER, GID)),
                         denied())
        linked = compose_broker_authority(**options, reviewed_report=self.report)
        self.assertEqual(linked.accept(msg, credentials=(PEER, GID))[0], 202)

    def test_broker_checks_credentials_mac_replay_and_preserves_legacy(self):
        self.fx.decide(self.fx.proposal)
        unsigned = envelope(self.rid, self.digest)
        signed = make_message(unsigned, RELAY)
        self.assertEqual(self.authority.accept(signed, credentials=(PEER+1, GID)), denied())
        self.assertEqual(self.authority.accept(dict(signed, mac="0"*64), credentials=(PEER, GID)), denied())
        reply = self.authority.accept(signed, credentials=(PEER, GID))
        self.assertEqual(reply, (202, {"version": ROUTE, "request_id": self.rid, "status": "accepted"}))
        self.assertEqual(self.authority.accept(signed, credentials=(PEER, GID)), denied())
        other = make_message(envelope("KS-" + "d" * 32, self.digest), RELAY)
        self.assertEqual(self.authority.accept(other, credentials=(PEER, GID)), denied())
        legacy = make_message(envelope(self.rid, self.digest, "research.profile.validate"), RELAY)
        self.authority.accept(legacy, credentials=(PEER, GID))
        self.legacy_broker.execute.assert_called_once()
        self.fx.fake_search.assert_not_called()

    def make_gateway(self):
        stub = SimpleNamespace(boundary=SimpleNamespace(exchange=object(), execute=Mock()),
                               RequestHandlerClass=VerifiedStage123Handler,
                               peer_principals={PEER: "K_Science"}, uid_keys={PEER: {KID: POST}},
                               claim_allowlist={tuple(IDENTITY.values())})
        return attach_pilot(stub, self.legacy_relay)

    def handler(self, server, message, uid=PEER):
        h = object.__new__(server.RequestHandlerClass)
        h.server = server
        h.connection = SimpleNamespace(getsockopt=lambda *_: struct.pack("3i", 1, uid, GID))
        h.path = "/v1/execute"
        raw = json.dumps(message).encode()
        h.headers = {"Content-Type": "application/json", "Content-Length": str(len(raw))}
        h.rfile = io.BytesIO(raw)
        h.send_json = Mock()
        h.do_POST()
        return h.send_json.call_args.args

    def test_gateway_authenticates_before_routing_only_the_reviewed_rid(self):
        gateway = self.make_gateway()
        accepted = (202, {"version": ROUTE, "request_id": self.rid, "status": "accepted"})
        signed = sign_wire(envelope(self.rid, self.digest))
        with patch.object(self.relay, "execute", return_value=accepted) as dispatch:
            attach_report_gateway(gateway, report_relay=self.relay)
            self.assertEqual(self.handler(gateway, signed)[0], 403)
            dispatch.assert_not_called()
            attach_report_gateway(gateway, report_relay=self.relay, enabled=True)
            self.assertEqual(self.handler(gateway, signed), accepted)
            bad = dict(signed, transport_auth=dict(signed["transport_auth"], mac="0"*64))
            self.assertEqual(self.handler(gateway, bad)[0], 403)
            self.assertEqual(self.handler(gateway, signed, uid=PEER+1)[0], 403)
            other = sign_wire(envelope("KS-" + "e" * 32, self.digest))
            self.assertEqual(self.handler(gateway, other)[0], 403)
            legacy = sign_wire(envelope(self.rid, self.digest, "research.profile.validate"))
            self.handler(gateway, legacy)
            dispatch.assert_called_once()
            self.legacy_relay.execute.assert_called_once()

    def test_private_read_denial_never_falls_through_to_legacy(self):
        old = Mock()
        result = Mock()
        result.execute.return_value = {"http_status": 403}
        switch = ScopedSignedRead(legacy=old, report=result, reviewed_rid=self.rid, enabled=True)
        message = {"request_id": self.rid}
        self.assertEqual(switch.execute(message, peer_uid=PEER), {"http_status": 403})
        old.execute.assert_not_called()
        other = {"request_id": "KS-" + "c" * 32}
        switch.describe(other, peer_uid=PEER)
        old.describe.assert_called_once_with(other, peer_uid=PEER)
        result.describe.assert_not_called()

    def test_relay_response_with_artifact_or_wrong_id_is_rejected(self):
        body = {"version": ROUTE, "request_id": self.rid, "status": "accepted"}
        self.assertEqual(self.relay.validate_response({"status": 202, "body": body}, self.rid), (202, body))
        for poisoned in (dict(body, artifact={}), dict(body, request_id="KS-" + "C"*32)):
            with self.assertRaisesRegex(ValueError, "REPORT_REPLY_SCOPE"):
                self.relay.validate_response({"status": 202, "body": poisoned}, self.rid)

    def serve(self, server, path):
        os.chmod(path, 0o660)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

    @unittest.skipUnless(os.getenv("KRC_RUN_AFSOCKET_TEST") == "1", "Set KRC_RUN_AFSOCKET_TEST=1 on an isolated host")
    def test_gateway_broker_and_signed_read_with_real_unix_peers(self):
        from artifact_get_project_adapter127 import ProjectReadAdapter
        from krc_uds_client import AcceptedReport, create_pinned_staging_client
        from krc_research.kscience_report_stage127_bridge import signed_report_reads
        from krc_research.stage131_project_signed_read import IDENTITY as READ_IDENTITY, KEY_ID
        from krc_research.stage131_signed_artifact_read import sign_fixture
        from krc_research.stage131_signed_artifact_uds import SignedArtifactUDSServer
        import secrets
        import time

        self.fx.decide(self.fx.proposal)
        self.serve(RelayServer(self.relay_path, authority=self.authority), self.relay_path)
        path = self.fx.root / "gateway.sock"
        server = VerifiedStage123Server(
            path, boundary=SimpleNamespace(exchange=object(), execute=Mock()),
            peer_principals={PEER: "K_Science"}, uid_keys={PEER: {KID: POST}},
            claim_allowlist={tuple(IDENTITY.values())},
        )
        attach_pilot(server, self.legacy_relay)
        attach_report_gateway(server, report_relay=self.relay, enabled=True)
        self.serve(server, path)
        client = create_pinned_staging_client(str(path), expected_uid=PEER, expected_gid=GID,
                                              report_receipt_rid=self.rid)
        self.assertEqual(client.execute(sign_wire(envelope(self.rid, self.digest))), AcceptedReport(self.rid))
        self.fx.fake_search.assert_not_called()
        self.assertEqual(self.report.run_queued(), {"status": "COMMITTED_PRIVATE"})
        grant = self.fx.service.propose_read(self.rid)
        art = grant["scope"]["artifact"]
        key = b"R" * 32
        read_path = self.fx.root / "read.sock"
        read = signed_report_reads(
            custody=self.fx.service, rid=self.rid,
            nonce_registry=ArtifactNonceRegistry(self.fx.root / "read-nonces.sqlite"),
            key=key, sentinel_uid=PEER, enabled=True,
        )
        old = Mock()
        authority = ScopedSignedRead(legacy=old, report=read, reviewed_rid=self.rid, enabled=True)
        self.serve(SignedArtifactUDSServer(read_path, boundary=authority), read_path)

        def signed():
            return sign_fixture(
                dict(version="krc-artifact-get/1", operation="artifact.read", request_id=self.rid,
                     artifact_id=art["artifact_id"], identity=READ_IDENTITY,
                     auth=dict(key_id=KEY_ID, issued_at_epoch=int(time.time()), nonce=secrets.token_hex(24),
                               mac_sha256="")), key)

        from artifact_get_uds_client127 import RetrievalDenied
        client_read = ProjectReadAdapter(socket_path=read_path, key=key, expected_uid=PEER,
                                         expected_gid=GID, enabled=True)
        with self.assertRaises(RetrievalDenied):
            client_read(signed())
        self.fx.decide(grant)
        spool, descriptor = client_read(signed())
        with spool:
            self.assertEqual(hashlib.sha256(spool.read()).hexdigest(), art["sha256"])
        self.assertEqual(descriptor["artifact_id"], art["artifact_id"])
        old.describe.assert_not_called()
        old.execute.assert_not_called()
