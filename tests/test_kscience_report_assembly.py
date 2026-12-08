"""KRC source-only report assembly tests; no network, grants or production state."""
import hashlib
import importlib.util
import json
import unittest
from copy import deepcopy
from datetime import datetime, timezone

from krc_research.inspection_receipts import InspectionReceipt, audit_receipt
from krc_research.kscience_report_assembly import (
    AssemblyDenied, CONDITIONAL, REPORT, REQUEST, assemble_report, canonical,
)
from krc_research.reviewer_attestation import attestation_body, sign_attestation

NOW = datetime(2026, 12, 7, tzinfo=timezone.utc)
RID = "KS-" + "a" * 32
REVIEWER = "offline-test-reviewer"
SECRET = b"test-only-no-external-authority!"
TEXT = "\u041f\u043e\u0432\u043d\u0438\u0439 \u0442\u0435\u043a\u0441\u0442.\n\nSecond paragraph.\n"


def case():
    req = dict(version=REQUEST, task_id="SYNTH-case", question="One fictional question?",
               source_ids=["S1"], profile_sha256="f" * 64)
    row = dict(source_id="S1", origin_id="fixture-origin", access="FULL_TEXT",
               support="SUPPORTED", inspected_methods_results=True, scope_matched=True,
               provenance_verified=True, primary_url="https://example.invalid/trial")
    receipt = dict(source_id="S1", origin_id=row["origin_id"], doi="10.1234/probe",
                   document_sha256="1"*64, inspected_sections=["methods", "results"],
                   passage_locators=["page 3, table 1"], checked_at=NOW.isoformat(),
                   inspector_id=REVIEWER, method="FULL_TEXT", evidence_relation="SUPPORTS",
                   external_trace_id="fixture-trace", trace_verified=True)
    gate = dict.fromkeys(("journal_policy_checked", "search_audit_reproducible",
                         "primary_sources_inspected", "novelty_reviewed", "citations_validated",
                         "scientific_methods_audited", "rights_and_ai_disclosure_done",
                         "human_author_approved"), True)
    package = dict(claims=[dict(claim_id="C01", required=1, evidence=[row])],
                   inspection_receipts=[receipt], manuscript_gate=gate,
                   search_runs=[dict(provider="Fixture", query=req["question"],
                                     executed_at=NOW.isoformat(), hit_count=1, exported_records=1)],
                   critic_rounds=[dict(round=1, revision_id="fixture", critic="PASS")])
    signed = attestation_body(receipt_sha256=audit_receipt(InspectionReceipt(**receipt))["receipt_sha256"],
                              document_sha256=receipt["document_sha256"], reviewer_id=REVIEWER,
                              checked_at=NOW.isoformat())
    return req, dict(trusted_rid=RID, approved_request_sha256=hashlib.sha256(canonical(req)).hexdigest(),
                     package=package, narrative=TEXT, claim_statements={"C01":"Fictional claim."},
                     limitations=["Not a real scientific result."], now=NOW,
                     attestations=[dict(body=signed, signature=sign_attestation(signed, SECRET))],
                     trusted_reviewer_keys={REVIEWER:SECRET}, researcher_id="offline-producer")


class ReportAssembly(unittest.TestCase):
    def test_preserves_full_text_review_and_original_request(self):
        req, options = case()
        raw = assemble_report(req, **options)
        result = json.loads(raw)
        self.assertEqual(raw, canonical(result))
        self.assertEqual(result["version"], REPORT)
        self.assertEqual(result["report_markdown"], TEXT)
        self.assertIn(TEXT.splitlines()[0].encode(), raw)
        self.assertEqual(result["request_sha256"], options["approved_request_sha256"])
        self.assertEqual(result["request_id"], RID)
        self.assertEqual(result["sources"][0]["reference"], "https://example.invalid/trial")
        self.assertEqual(result["critic"]["verdict"], CONDITIONAL)
        self.assertEqual(result["audit"]["evidence"][0]["passage_locators"], ["page 3, table 1"])
        self.assertEqual(result["audit"]["final_gate"], "AWAIT_INDEPENDENT_SCIENTIFIC_REVIEW")
        self.assertIs(result["scientific_approval"], False)

    def test_unconfirmed_or_modified_request_is_denied(self):
        req, options = case()
        req["question"] = "Another question?"
        with self.assertRaisesRegex(AssemblyDenied, "REQUEST_PIN_MISMATCH"):
            assemble_report(req, **options)
        req, options = case()
        req["approval"] = True
        with self.assertRaisesRegex(AssemblyDenied, "REQUEST_SHAPE"):
            assemble_report(req, **options)

    def test_unattested_evidence_cannot_be_counted(self):
        req, options = case()
        options["attestations"] = []
        r = json.loads(assemble_report(req, **options))
        self.assertEqual(r["claims"][0]["verdict"], "SHORTFALL")
        self.assertEqual(r["critic"]["verdict"], "REVISE")
        self.assertFalse(r["audit"]["evidence"][0]["receipt_usable"])

    def test_conflict_prevents_positive_final_gate(self):
        req, options = case()
        c = options["package"]["claims"][0]
        c["evidence"].append(dict(c["evidence"][0], source_id="S2", support="CONTRADICTS",
                                  primary_url="https://example.invalid/contradiction"))
        r = json.loads(assemble_report(req, **options))
        self.assertEqual(r["critic"]["verdict"], "REVISE")
        self.assertEqual(r["audit"]["final_gate"], "NO_GO")
        self.assertEqual(r["audit"]["conflicts"][0]["source_id"], "S2")

    def test_reuses_same_source_across_multiple_claims(self):
        req, options = case()
        opts = deepcopy(options)
        row = opts["package"]["claims"][0]
        opts["package"]["claims"].append(dict(row, claim_id="C02"))
        opts["claim_statements"]["C02"] = "Second claim."
        r = json.loads(assemble_report(req, **opts))
        self.assertEqual(len(r["sources"]), 1)
        self.assertEqual([v["source_ids"] for v in r["claims"]], [["S1"], ["S1"]])

    def test_duplicate_evidence_or_conflicting_reference_denied(self):
        req, options = case()
        opts = deepcopy(options)
        row = opts["package"]["claims"][0]
        row["evidence"].append(row["evidence"][0])
        with self.assertRaisesRegex(AssemblyDenied, "EVIDENCE_SCOPE"):
            assemble_report(req, **opts)
        row = options["package"]["claims"][0]
        options["package"]["claims"].append(dict(row, claim_id="C02",
            evidence=[dict(row["evidence"][0], primary_url="https://example.invalid/else")]))
        options["claim_statements"]["C02"] = "Second claim."
        with self.assertRaisesRegex(AssemblyDenied, "SOURCE_CONFLICT"):
            assemble_report(req, **options)

    def test_non_http_url_or_embedded_credentials_denied(self):
        for url in ("file:///tmp/report", "https://user:secret@example.invalid/test"):
            req, options = case()
            options["package"]["claims"][0]["evidence"][0]["primary_url"] = url
            with self.subTest(url=url), self.assertRaisesRegex(AssemblyDenied, "EVIDENCE_SCOPE"):
                assemble_report(req, **options)

    def test_oversized_or_blank_report_not_emitted(self):
        for narrative in (" ", "x"*65537):
            req, options = case()
            with self.assertRaisesRegex(AssemblyDenied, "REPORT_BODY"):
                assemble_report(req, **dict(options, narrative=narrative))

    def test_report_limit_applies_to_encoded_bytes(self):
        req, options = case()
        options["limitations"] = ["\u0430"*4096]*128
        with self.assertRaisesRegex(AssemblyDenied, "REPORT_TOO_LARGE"):
            assemble_report(req, **options)



# Optional exact K_Science source on PYTHONPATH for cross-project regression.
@unittest.skipUnless(importlib.util.find_spec("kscience_krc_audited_demo") is not None,
                     "needs the pinned K_Science tools checkout")
class ScienceInterop(unittest.TestCase):
    def test_all_five_science_audit_scenarios(self):
        from kscience_krc_audited_demo import (
            CASES, KEY, LIMITATIONS, NOW as fixture_now, PROFILE, QUESTION,
            REVIEWER as fixture_reviewer, RID as fixture_rid, STATEMENT, fixture, verify,
        )
        from kscience_krc_report_exchange import prepare_question, request_digest
        from stage133_offline_client import canonical as science_canonical

        for scenario in CASES:
            with self.subTest(scenario=scenario):
                p = fixture(scenario)
                req = prepare_question("KRC-Cross-"+scenario, QUESTION,
                    [row["source_id"] for row in p["claims"][0]["evidence"]], PROFILE)
                signatures = []
                if scenario != "unattested":
                    for raw in p["inspection_receipts"]:
                        r = InspectionReceipt(**raw)
                        body = attestation_body(
                            receipt_sha256=audit_receipt(r)["receipt_sha256"],
                            document_sha256=r.document_sha256, reviewer_id=fixture_reviewer,
                            checked_at=fixture_now.isoformat())
                        signatures.append(dict(body=body, signature=sign_attestation(body, KEY)))
                raw = assemble_report(
                    req, trusted_rid=fixture_rid, approved_request_sha256=request_digest(req),
                    package=p, narrative=TEXT, claim_statements={"C01":STATEMENT},
                    limitations=LIMITATIONS, attestations=signatures,
                    trusted_reviewer_keys={fixture_reviewer:KEY},
                    researcher_id="fixture-author", now=fixture_now)
                self.assertEqual(raw, science_canonical(json.loads(raw)))
                accepted = verify(req, json.loads(raw))["report"]
                self.assertEqual(accepted["report_markdown"], TEXT)
                self.assertIs(accepted["scientific_approval"], False)
                self.assertEqual(accepted["audit"]["final_gate"],
                    "AWAIT_INDEPENDENT_SCIENTIFIC_REVIEW" if scenario == "supported" else "NO_GO")

if __name__ == "__main__":
    unittest.main()
