"""Crossref contract, consent isolation and handoff, without network."""
import hashlib
import importlib.util
import io
import json
import time
import unittest
from email.message import Message
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from krc_research.kscience_crossref_tools import (
    ENDPOINT, MAX_RESPONSE, PROVIDER_ID, CrossrefMetadataTools, _NoRedirect,
    _read_public_json, run_crossref_report,
)
from krc_research.kscience_report_assembly import AssemblyDenied, REQUEST, canonical

RID = "KS-" + "d" * 32
LINK = "https://doi.org/10.12345/example"
TITLE = "Fictional material study"


def envelope(*items):
    return {"status": "ok", "message-type": "work-list", "message": {"items": list(items)}}


def record(doi="10.12345/EXAMPLE", title=TITLE):
    return {"DOI": doi, "title": [title], "URL": "https://untrusted.invalid/",
            "abstract": "Uninspected text that must not be turned into a claim."}


class CrossrefTests(unittest.TestCase):
    def setUp(self):
        self.reader = Mock(return_value=envelope(record()))
        self.req = dict(version=REQUEST, task_id="SYNTH-crossref", question="Fictional material?",
                        source_ids=[], profile_sha256="a" * 64)
        self.digest = hashlib.sha256(canonical(self.req)).hexdigest()
        self.claim = Mock(side_effect=lambda scope: scope.provider_id == PROVIDER_ID
                          and scope.request_sha256 == self.digest)

    def run_crossref(self, **changes):
        args = dict(trusted_rid=RID, approved_request_sha256=self.digest,
                    claim_execution=self.claim, can_continue=lambda scope: True,
                    read_json=self.reader)
        return run_crossref_report(self.req, **(args | changes))

    def test_worker_preserves_doi_not_abstract_and_returns_shortfall(self):
        report = json.loads(self.run_crossref())
        self.reader.assert_called_once_with(
            {"query.bibliographic": self.req["question"], "rows": 8, "select": "DOI,title"})
        self.assertEqual(report["sources"], [dict(source_id="S01", reference=LINK)])
        self.assertIn(TITLE, report["report_markdown"])
        self.assertNotIn("Uninspected text", json.dumps(report))
        self.assertNotIn("untrusted.invalid", json.dumps(report))
        self.assertEqual(report["audit"]["evidence"][0]["access"], "METADATA_ONLY")
        self.assertEqual(report["audit"]["evidence"][0]["passage_locators"], [])
        self.assertEqual(report["audit"]["claims"][0]["achieved_independent"], 0)
        self.assertEqual(report["claims"][0]["verdict"], "SHORTFALL")
        self.assertEqual(report["critic"]["verdict"], "REVISE")
        self.assertFalse(report["scientific_approval"])

    def test_generic_execution_grant_does_not_authorize_crossref(self):
        with self.assertRaisesRegex(AssemblyDenied, "EXECUTION_NOT_CLAIMED"):
            self.run_crossref(claim_execution=lambda scope: scope.provider_id == "host-injected")
        self.reader.assert_not_called()

    def test_changed_question_cannot_be_sent(self):
        self.req["question"] += " Changed."
        with self.assertRaisesRegex(AssemblyDenied, "REQUEST_PIN_MISMATCH"):
            self.run_crossref()
        self.claim.assert_not_called()
        self.reader.assert_not_called()

    def test_normalize_deduplicate_and_only_fetch_from_cache(self):
        self.reader.return_value = envelope(record(), record("https://doi.org/10.12345/example"))
        tools = CrossrefMetadataTools(read_json=self.reader)
        hits = tools.web_search("Example", limit=2)
        self.assertEqual([hit.url for hit in hits], [LINK])
        self.assertEqual(tools.web_fetch(LINK).content, "")
        with self.assertRaisesRegex(AssemblyDenied, "CROSSREF_ARTICLE_NOT_FOUND"):
            tools.web_fetch("https://untrusted.invalid/")
        with self.assertRaisesRegex(AssemblyDenied, "CROSSREF_SEARCH_SCOPE"):
            tools.web_search("Another", limit=1)
        self.assertEqual(self.reader.call_count, 1)

    def test_conflicting_duplicates_and_oversized_results_denied(self):
        for rows, limit, reason in (
            ((record(), record(title="Conflicting title")), 2, "CROSSREF_CONFLICTING_METADATA"),
            ((record(), record()), 1, "CROSSREF_RESULT_LIMIT"),
            ((record(doi="not-a-doi"),), 1, "CROSSREF_NO_USABLE_METADATA"),
        ):
            with self.subTest(reason=reason), self.assertRaisesRegex(AssemblyDenied, reason):
                CrossrefMetadataTools(read_json=lambda params: envelope(*rows)).web_search("x", limit=limit)

    def test_empty_search_differs_from_rate_limit(self):
        self.reader.return_value = envelope()
        self.assertEqual(json.loads(self.run_crossref())["sources"], [])
        self.reader.side_effect = HTTPError(ENDPOINT, 429, "fixture", {}, None)
        with self.assertRaisesRegex(AssemblyDenied, "RESEARCH_RUN_FAILED"):
            self.run_crossref()
        self.assertEqual(self.reader.call_count, 2)

    def test_https_get_and_url_encoded_fixed_scope_with_no_redirect(self):
        message = Message()
        message["Content-Type"] = "application/json; charset=utf-8"
        body = io.BytesIO(b"{}")
        body.headers, body.status = message, 200
        with patch("krc_research.kscience_crossref_tools.build_opener") as factory:
            opener = factory.return_value
            opener.open.return_value = body
            self.assertEqual(_read_public_json({"query.bibliographic": "a&b?", "rows": 1}), {})
            request = opener.open.call_args.args[0]
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.full_url.split("?")[0], ENDPOINT)
            self.assertEqual(parse_qs(urlsplit(request.full_url).query)["query.bibliographic"], ["a&b?"])
            self.assertIsNone(request.get_header("Authorization"))
            self.assertIsNone(factory.call_args.args[1].redirect_request(None, None, 302, None, None, "x"))
            self.assertIsInstance(factory.call_args.args[1], _NoRedirect)

    def test_response_cap_applies_before_json_parsing(self):
        message = Message()
        message["Content-Type"] = "application/json"
        body = io.BytesIO(b" " * (MAX_RESPONSE + 1))
        body.headers, body.status = message, 200
        with patch("krc_research.kscience_crossref_tools.build_opener") as factory:
            factory.return_value.open.return_value = body
            with self.assertRaisesRegex(AssemblyDenied, "CROSSREF_RESPONSE_SIZE"):
                _read_public_json({})

    @unittest.skipUnless(importlib.util.find_spec("kscience_krc_report_exchange"),
                         "Pinned K_Science consumer is not on PYTHONPATH")
    def test_science_accepts_exact_metadata_shortfall_artifact(self):
        import tempfile
        from krc_research.artifact_stage117 import HardenedExchange
        from kscience_krc_report_exchange import accept_report

        raw = self.run_crossref()
        with tempfile.TemporaryDirectory() as directory:
            store = HardenedExchange(directory, free_bytes_min=0)
            art = store.store_bytes(raw, principal="K_Science", request_id=RID,
                                    filename="research-result.json", media_type="application/json")
            stored = b"".join(store.read_stream(art["artifact_id"], principal="K_Science", request_id=RID))
        descriptor = dict(version="krc-transport/2", request_id=RID, status="completed",
                          delivery="artifact", artifact=art)
        headers = {"content-type": "application/octet-stream", "content-length": str(len(raw)),
                   "x-content-sha256": art["sha256"], "cache-control": "no-store",
                   "x-content-type-options": "nosniff"}
        accepted = accept_report(self.req, descriptor, stored, trusted_rid=RID, now_epoch=int(time.time()),
                                 headers=headers, require_audit=True)
        self.assertEqual(accepted["report"]["sources"][0]["reference"], LINK)
        self.assertEqual(accepted["report"]["critic"]["verdict"], "REVISE")
