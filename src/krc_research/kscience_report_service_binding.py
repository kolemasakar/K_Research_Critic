"""Source-only composition for existing Stage123/132/131 service boundaries.

The gateway remains a relay, not a holder of private report state. The
owner broker and signed result reader retain that state. No installation,
config discovery, key provisioning, listener start, or default activation.
"""
from .kscience_report_assembly import RID, matches, need
from .kscience_report_custody import PRINCIPAL
from .kscience_report_stage127_bridge import ROUTE
from .kscience_research_worker import OPERATION
from .stage132_project_post_relay import PilotGatewayHandler, RelayAuthority, RelayClient
from .stage132_project_post_wire import denied


def _selected(value, rid):
    return value.get("operation") == OPERATION and value.get("request_id") == rid


class ReportRelayAuthority(RelayAuthority):
    """Reuse Stage132 peer, signed envelope, key and durable replay checks."""
    def __init__(self, *, report, **legacy):
        super().__init__(**legacy)
        need(report.enabled, "REPORT_PILOT_DISABLED")
        self.report = report

    def permits(self, envelope):
        if envelope.get("operation") == OPERATION:
            return _selected(envelope, self.report.rid)
        return super().permits(envelope)

    def dispatch_verified(self, envelope):
        if envelope.get("operation") == OPERATION:
            return self.report.accept_verified(envelope)
        return super().dispatch_verified(envelope)


class ReportRelayClient(RelayClient):
    """Only the pinned report operation may use this relay client."""
    def __init__(self, path, *, reviewed_rid, **options):
        super().__init__(path, **options)
        need(matches(RID, reviewed_rid), "REPORT_PILOT_RID")
        self.reviewed_rid = reviewed_rid

    def permits(self, envelope):
        return _selected(envelope, self.reviewed_rid)

    def validate_response(self, response, rid):
        need(rid == self.reviewed_rid and type(response) is dict and
             set(response) == {"status", "body"}, "REPORT_REPLY_SCOPE")
        status, body = response["status"], response["body"]
        if status == 202 and body == {"version": ROUTE, "request_id": rid, "status": "accepted"}:
            return status, body
        if (status, body) in (denied(), (503, {"error": "BACKEND_UNAVAILABLE"})):
            return status, body
        raise ValueError("REPORT_REPLY_SCOPE")


class _ReportGatewayHandler(PilotGatewayHandler):
    def permits(self, envelope):
        if envelope.get("operation") == OPERATION:
            return _selected(envelope, self.server.report_relay.reviewed_rid)
        return super().permits(envelope)

    def handle_verified(self, envelope, principal):
        if envelope.get("operation") == OPERATION:
            if principal != PRINCIPAL:
                return self.send_json(*denied())
            return self.send_json(*self.server.report_relay.execute(envelope))
        return super().handle_verified(envelope, principal)


def attach_report_gateway(server, *, report_relay, enabled=False):
    """Compose only before starting a reviewed staging server; no fallback."""
    if enabled is not True:
        return server
    need(server.RequestHandlerClass is PilotGatewayHandler and
         type(report_relay) is ReportRelayClient, "EXISTING_PILOT_GATEWAY_REQUIRED")
    server.report_relay = report_relay
    server.RequestHandlerClass = _ReportGatewayHandler
    return server


class ScopedSignedRead:
    """Select the pinned RID without inspecting report content or broadening authority."""
    def __init__(self, *, legacy, report, reviewed_rid, enabled=False):
        need(matches(RID, reviewed_rid), "REPORT_PILOT_RID")
        self.legacy, self.report = legacy, report
        self.rid, self.enabled = reviewed_rid, enabled is True

    def _select(self, message):
        if self.enabled and isinstance(message, dict) and message.get("request_id") == self.rid:
            return self.report
        return self.legacy

    def describe(self, message, *, peer_uid):
        return self._select(message).describe(message, peer_uid=peer_uid)

    def execute(self, message, *, peer_uid):
        return self._select(message).execute(message, peer_uid=peer_uid)
