"""Source-only assembly of a KRC audited text report for K_Science.

Call only after trusted KRC intake, exact-request authorization, and research
package preparation. This module does not discover sources, read chat history,
obtain grants, publish, store, or perform network I/O.
"""

import hashlib
import hmac
import json
import re
from urllib.parse import urlsplit

from .research_pipeline_v2 import run_review_cycle

REQUEST = "kscience-krc-research-candidate/1"
REPORT = "krc-kscience-audited-report-candidate/2"
CONDITIONAL = "CONDITIONAL_RULE_CHECK_PASS"
KEY = re.compile(r"[A-Za-z][A-Za-z0-9_-]{1,63}\Z", re.ASCII)
SHA = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
RID = re.compile(r"KS-[0-9a-f]{32}\Z", re.ASCII)
MAX_BYTES = 1_048_576


class AssemblyDenied(ValueError):
    pass


def need(condition, code):
    if not condition:
        raise AssemblyDenied(code)


def matches(pattern, value):
    return type(value) is str and pattern.fullmatch(value) is not None


def text(value, limit):
    return type(value) is str and 0 < len(value) <= limit and bool(value.strip())


def canonical(value):
    try:
        return json.dumps(value, sort_keys=True, ensure_ascii=False,
                          separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (ValueError, TypeError, UnicodeError, OverflowError, RecursionError):
        raise AssemblyDenied("CANONICAL_BYTES") from None


def pinned_request(request, approved_digest):
    need(type(request) is dict and set(request) ==
         {"version", "task_id", "question", "source_ids", "profile_sha256"} and
         request["version"] == REQUEST and matches(KEY, request["task_id"]) and
         text(request["question"], 4096) and matches(SHA, request["profile_sha256"]),
         "REQUEST_SHAPE")
    ids = request["source_ids"]
    need(type(ids) is list and len(ids) <= 128 and
         all(matches(KEY, x) for x in ids) and len(set(ids)) == len(ids),
         "REQUEST_SOURCES")
    digest = hashlib.sha256(canonical(request)).hexdigest()
    need(matches(SHA, approved_digest) and hmac.compare_digest(digest, approved_digest),
         "REQUEST_PIN_MISMATCH")
    return digest


def source_reference(value):
    if not text(value, 2048) or any(c.isspace() or ord(c) < 32 for c in value):
        return False
    try:
        url = urlsplit(value)
        return (value.startswith(("http://", "https://")) and bool(url.hostname)
                and url.username is None and url.password is None)
    except ValueError:
        return False


def assemble_report(request, *, trusted_rid, approved_request_sha256, package,
                    narrative, claim_statements, limitations, attestations=(),
                    trusted_reviewer_keys=None, researcher_id=None, now=None):
    """Return exact canonical bounded bytes, never a scientific approval.

    The adapter supplies the RID, approved digest and reviewer trust material;
    caller JSON cannot supply any of those authorities. Research package and
    narrative must originate in the same approved engine execution. The module
    does not validate scientific truth or independently authorize execution/read.
    """
    need(matches(RID, trusted_rid), "REQUEST_ID")
    request_sha = pinned_request(request, approved_request_sha256)
    need(text(narrative, 65536), "REPORT_BODY")
    need(type(limitations) is list and 0 < len(limitations) <= 128 and
         all(text(x, 4096) for x in limitations), "LIMITATIONS")
    need(type(package) is dict and
         set(package) == {"claims", "inspection_receipts", "search_runs",
                          "manuscript_gate", "critic_rounds"} and
         len(canonical(package)) <= MAX_BYTES, "PACKAGE_BOUNDARY")
    rows, receipts = package["claims"], package["inspection_receipts"]
    need(type(rows) is list and 0 < len(rows) <= 100 and type(receipts) is list and
         len(receipts) <= 256 and type(attestations) in (list, tuple) and
         len(attestations) <= 256, "PACKAGE_ROWS")
    need(type(claim_statements) is dict and all(
         matches(KEY, k) and text(v, 4096) for k, v in claim_statements.items()),
         "CLAIM_TEXT")
    sources, claims_seen, total = {}, set(), 0
    for claim in rows:
        need(type(claim) is dict and set(claim) == {"claim_id", "required", "evidence"},
             "CLAIM_ROW")
        cid, observations = claim["claim_id"], claim["evidence"]
        need(matches(KEY, cid) and cid not in claims_seen and
             type(observations) is list and len(observations) <= 64, "CLAIM_EVIDENCE")
        claims_seen.add(cid)
        total += len(observations)
        need(total <= 1000, "EVIDENCE_BOUND")
        seen = set()
        for row in observations:
            need(type(row) is dict and set(row) == {
                 "source_id", "origin_id", "access", "support", "primary_url",
                 "inspected_methods_results", "scope_matched", "provenance_verified"},
                 "EVIDENCE_ROW")
            sid, ref = row["source_id"], row["primary_url"]
            need(matches(KEY, sid) and sid not in seen and text(row["origin_id"], 256)
                 and text(row["support"], 64) and source_reference(ref)
                 and all(type(row[name]) is bool for name in
                         ("inspected_methods_results", "scope_matched", "provenance_verified")),
                 "EVIDENCE_SCOPE")
            need(sources.setdefault(sid, ref) == ref and len(sources) <= 256, "SOURCE_CONFLICT")
            seen.add(sid)
    need(set(claim_statements) == claims_seen, "CLAIM_TEXT_CORRELATION")

    inspected = {}
    for receipt in receipts:
        need(type(receipt) is dict and matches(KEY, receipt.get("source_id")),
             "RECEIPT_SCOPE")
        sid, locations = receipt["source_id"], receipt.get("passage_locators")
        need(sid in sources and sid not in inspected and type(locations) is list and
             len(locations) <= 64 and all(text(loc, 1024) for loc in locations),
             "RECEIPT_SCOPE")
        inspected[sid] = receipt

    try:
        outcome = run_review_cycle(package, attestations=attestations,
                                   trusted_reviewer_keys=trusted_reviewer_keys,
                                   researcher_id=researcher_id, now=now)
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError, RecursionError):
        raise AssemblyDenied("KRC_REVIEW_DENIED") from None
    assessed = outcome["research"]["claim_verdicts"]
    checks = {row["source_id"]: row for row in outcome["research"]["inspection_audit"]}
    evidence, claims = [], []
    for claim, assessment in zip(rows, assessed, strict=True):
        cid = claim["claim_id"]
        need(cid == assessment["claim_id"], "REVIEW_CORRELATION")
        claims.append(dict(claim_id=cid, statement=claim_statements[cid],
                           verdict=assessment["verdict"], source_ids=assessment["counted_sources"]))
        for row in claim["evidence"]:
            sid = row["source_id"]
            check, receipt = checks.get(sid, {}), inspected.get(sid, {})
            evidence.append(dict(
                claim_id=cid, **{k: v for k, v in row.items() if k != "primary_url"},
                reference=sources[sid], passage_locators=receipt.get("passage_locators", []),
                receipt_sha256=check.get("receipt_sha256"),
                receipt_usable=bool(check.get("usable") and
                                    receipt.get("origin_id") == row["origin_id"] and
                                    receipt.get("evidence_relation") == "SUPPORTS"),
            ))
    history, conflicts = outcome["critic"]["history"], outcome["unresolved_conflicts"]
    need(len(history) == 1 and len(conflicts) <= 256, "CRITIC_BOUND")
    native = history[0]["result"]["verdict"]
    ready = native == CONDITIONAL and not conflicts
    gate = outcome["final_gate"]
    need(native in (CONDITIONAL, "REVISE") and
         gate == ("AWAIT_INDEPENDENT_SCIENTIFIC_REVIEW" if ready else "NO_GO"),
         "CRITIC_GATE")
    raw = canonical(dict(
        version=REPORT, task_id=request["task_id"], request_id=trusted_rid,
        request_sha256=request_sha, profile_sha256=request["profile_sha256"],
        report_markdown=narrative,
        sources=[dict(source_id=sid, reference=ref) for sid, ref in sources.items()],
        claims=claims,
        critic=dict(verdict=native if ready else "REVISE",
                    rationale="KRC independently ran its rule Critic; review gate: " + gate + "."),
        review_log=["KRC rule Critic executed; original verdict: " + native + "."],
        limitations=limitations, scientific_approval=False,
        audit=dict(claims=assessed, evidence=evidence, critic_history=history,
                   conflicts=conflicts, final_gate=gate),
    ))
    need(0 < len(raw) <= MAX_BYTES, "REPORT_TOO_LARGE")
    return raw
