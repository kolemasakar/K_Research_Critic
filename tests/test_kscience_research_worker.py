"""Actual ResearchAgent -> native Critic -> audited K_Science report, offline."""
import hashlib
import importlib.util
import json
import tempfile
import time
import unittest

from pathlib import Path

from krc_research.kscience_report_assembly import AssemblyDenied, REQUEST, canonical
from krc_research.kscience_research_worker import (
    OPERATION, POLICY, ReportScope, run_baseline_report,
)
from tools import FetchedDocument, SearchHit

RID = "KS-" + "b" * 32
URL = "https://example.invalid/article"
FIXTURE = "A fictional source sentence for transport testing only."


class OfflineTools:
    def __init__(self, *, empty=False, failed=False):
        self.empty = empty
        self.failed = failed
        self.calls = []
        self.after_fetch = lambda: None

    def web_search(self, query, *, limit):
        self.calls.append(("search", query, limit))
        if self.failed:
            raise RuntimeError("fixture search failure")
        return [] if self.empty else [SearchHit(url=URL, title="Fixture")]

    def web_fetch(self, url):
        self.calls.append(("fetch", url))
        self.after_fetch()
        return FetchedDocument(url=url, title="Fixture", content=FIXTURE)


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.tools = OfflineTools()
        self.request = dict(version=REQUEST, task_id="SYNTH-worker", question="Fictional question?",
                            source_ids=[], profile_sha256="f" * 64)
        self.digest = hashlib.sha256(canonical(self.request)).hexdigest()
        self.claims = []
        self.active = True

    def claim(self, scope):
        self.claims.append(scope)
        return len(self.claims) == 1

    def run_report(self, **overrides):
        args = dict(trusted_rid=RID, approved_request_sha256=self.digest,
                    free_tools=self.tools, claim_execution=self.claim,
                    can_continue=lambda ctx: self.active and ctx == self.claims[0])
        return run_baseline_report(self.request, **(args | overrides))

    def test_real_agent_draft_and_native_critic(self):
        raw = self.run_report()
        report = json.loads(raw)
        self.assertEqual(self.tools.calls, [("search", self.request["question"], 8), ("fetch", URL)])
        self.assertEqual(self.claims, [ReportScope(
            RID, self.request["task_id"], self.digest, self.request["profile_sha256"], OPERATION, POLICY)])
        self.assertIn(FIXTURE, report["report_markdown"])
        self.assertEqual(report["sources"], [{"source_id": "S01", "reference": URL}])
        self.assertEqual(report["request_sha256"], self.digest)
        self.assertEqual(report["critic"]["verdict"], "REVISE")
        self.assertEqual(report["claims"][0]["verdict"], "SHORTFALL")
        self.assertEqual(report["audit"]["evidence"][0]["passage_locators"], [])
        self.assertFalse(report["audit"]["evidence"][0]["receipt_usable"])
        self.assertFalse(report["scientific_approval"])

    def test_modified_request_denied_before_claim_and_tools(self):
        self.request["question"] = "Unexpected new question"
        with self.assertRaisesRegex(AssemblyDenied, "REQUEST_PIN_MISMATCH"):
            self.run_report()
        self.assertFalse(self.claims)
        self.assertFalse(self.tools.calls)

    def test_reference_seeds_not_silently_ignored(self):
        self.request["source_ids"] = ["seed"]
        self.digest = hashlib.sha256(canonical(self.request)).hexdigest()
        with self.assertRaisesRegex(AssemblyDenied, "SOURCE_SEEDS_NOT_SUPPORTED"):
            self.run_report()
        self.assertFalse(self.claims)
        self.assertFalse(self.tools.calls)

    def test_duplicate_delivery_cannot_call_tools_again(self):
        self.run_report()
        with self.assertRaisesRegex(AssemblyDenied, "EXECUTION_NOT_CLAIMED"):
            self.run_report(trusted_rid="KS-" + "c" * 32)
        self.assertEqual(len(self.tools.calls), 2)

    def test_stable_task_is_not_rerun_after_ledger_reopen(self):
        from krc_research.request_ledger119 import LedgerError, RequestLedger

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "requests.sqlite"

            def claim(scope):
                try:
                    decision = RequestLedger(path).admit(
                        principal="K_Science", request_id=scope.task_id,
                        operation=scope.operation, payload=vars(scope))
                except LedgerError:
                    return False
                return decision["decision"] == "EXECUTE"

            scope = dict(claim_execution=claim, can_continue=lambda ctx: True)
            self.run_report(**scope)
            for rid in (RID, "KS-" + "e" * 32):
                with self.subTest(rid=rid), self.assertRaisesRegex(AssemblyDenied, "EXECUTION_NOT_CLAIMED"):
                    self.run_report(trusted_rid=rid, **scope)
        self.assertEqual(len(self.tools.calls), 2)

    def test_revoked_before_tools(self):
        self.active = False
        with self.assertRaisesRegex(AssemblyDenied, "CANCELLED_OR_EXPIRED"):
            self.run_report()
        self.assertEqual(self.tools.calls, [])

    def test_revoked_during_retrieval_never_returns_report(self):
        self.tools.after_fetch = lambda: setattr(self, "active", False)
        with self.assertRaisesRegex(AssemblyDenied, "CANCELLED_OR_EXPIRED"):
            self.run_report()
        self.assertEqual(len(self.tools.calls), 2)

    def test_no_search_results_has_visible_shortfall(self):
        self.tools.empty = True
        report = json.loads(self.run_report())
        self.assertEqual(report["sources"], [])
        self.assertEqual(report["claims"][0]["verdict"], "SHORTFALL")
        self.assertEqual(report["audit"]["final_gate"], "NO_GO")

    def test_search_failure_is_not_an_empty_success(self):
        self.tools.failed = True
        with self.assertRaisesRegex(AssemblyDenied, "RESEARCH_RUN_FAILED"):
            self.run_report()
        self.assertEqual(len(self.tools.calls), 1)

    @unittest.skipUnless(importlib.util.find_spec("kscience_krc_report_exchange"),
                         "Pinned K_Science consumer is not on PYTHONPATH")
    def test_k_science_accepts_actual_worker_report(self):
        from krc_research.artifact_stage117 import HardenedExchange
        from kscience_krc_report_exchange import accept_report
        raw = self.run_report()
        with tempfile.TemporaryDirectory() as directory:
            store = HardenedExchange(directory, free_bytes_min=0)
            artifact = store.store_bytes(
                raw, principal="K_Science", request_id=RID, filename="research-result.json",
                media_type="application/json")
            gathered = b"".join(store.read_stream(
                artifact["artifact_id"], principal="K_Science", request_id=RID))
        self.assertEqual(gathered, raw)
        descriptor = dict(version="krc-transport/2", request_id=RID, status="completed",
                          delivery="artifact", artifact=artifact)
        headers = {"content-type": "application/octet-stream", "content-length": str(len(raw)),
                   "x-content-sha256": artifact["sha256"], "cache-control": "no-store",
                   "x-content-type-options": "nosniff"}
        report = accept_report(self.request, descriptor, gathered, trusted_rid=RID,
                               now_epoch=int(time.time()), headers=headers,
                               require_audit=True)["report"]
        self.assertIn(FIXTURE, report["report_markdown"])
        self.assertEqual(report["critic"]["verdict"], "REVISE")
