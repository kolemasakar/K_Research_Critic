"""Internal K_Science candidate: run the existing baseline ResearchAgent and audit its draft.

No default provider, route, publishing, storage or retry. The host supplies a
FREE_ONLY read-only toolset and an atomic, durable, exact-scope consent claim.
"""
from dataclasses import dataclass
from datetime import datetime, timezone

from agents import ResearchAgent
from models import AgentRunRequest, AgentType, ExecutionStatus, IdPrefix, generate_id
from models.research import ResearchResult

from .kscience_report_assembly import (
    RID, assemble_report, matches, need, pinned_request, source_reference,
)
from .manuscript_gates import REQUIRED

OPERATION = "research.kscience.report.baseline"
POLICY = "FREE_ONLY_NO_SEND"
LIMITATION = ("Baseline extraction only. Retrieved text and source links are leads; "
              "no independently attested methods/results inspection was performed.")


@dataclass(frozen=True)
class ReportScope:
    request_id: str
    task_id: str
    request_sha256: str
    profile_sha256: str
    operation: str = OPERATION
    policy: str = POLICY
    provider_id: str = "host-injected"


class _GuardedTools:
    def __init__(self, tools, checkpoint, provider_id):
        self.tools = tools
        self.provider_id = provider_id
        self.checkpoint = checkpoint
        self.links = set()
        self.search_runs = []

    def web_search(self, query, *, limit):
        self.checkpoint()
        stamp = datetime.now(timezone.utc).isoformat()
        hits = self.tools.web_search(query, limit=limit)
        self.checkpoint()
        need(type(hits) is list and len(hits) <= limit and
             all(source_reference(hit.url) for hit in hits), "PROVIDER_SEARCH_BOUNDARY")
        self.links.update(hit.url for hit in hits)
        self.search_runs.append(dict(
            provider=self.provider_id,
            query=query, executed_at=stamp, hit_count=None, exported_records=len(hits),
            filter_description="Bounded batch; provider total unavailable",
        ))
        return hits

    def web_fetch(self, url):
        self.checkpoint()
        need(url in self.links, "SOURCE_NOT_DISCOVERED")
        document = self.tools.web_fetch(url)
        self.checkpoint()
        need(document.url == url and len(document.content) <= 256_000,
             "PROVIDER_FETCH_BOUNDARY")
        return document


def run_baseline_report(request, *, trusted_rid, approved_request_sha256,
                        free_tools, claim_execution, can_continue,
                        provider_id="host-injected", metadata_only=False):
    """Run once under host consent and return private report bytes to the worker.

    Both callbacks receive the exact ReportScope. The claim must atomically
    consume the approved stable task in the existing host ledger; it must never
    be implemented as a constant, caller-provided flag, or new per-delivery key.
    Returning bytes is not a grant to download; a host release check is separate.
    """
    need(matches(RID, trusted_rid), "REQUEST_ID")
    digest = pinned_request(request, approved_request_sha256)
    need(not request["source_ids"], "SOURCE_SEEDS_NOT_SUPPORTED")
    scope = ReportScope(trusted_rid, request["task_id"], digest, request["profile_sha256"],
                        provider_id=provider_id)
    question = request["question"]

    def checkpoint():
        need(can_continue(scope) is True, "CANCELLED_OR_EXPIRED")

    need(claim_execution(scope) is True, "EXECUTION_NOT_CLAIMED")
    checkpoint()
    tools = _GuardedTools(free_tools, checkpoint, provider_id)
    agent = ResearchAgent(tools)
    job = AgentRunRequest(
        task_id=generate_id(IdPrefix.TASK), workflow_run_id=generate_id(IdPrefix.WORKFLOW),
        agent_id=agent.definition.agent_id, agent_type=AgentType.RESEARCH, iteration=1,
        input={"topic": question}, constraints={"max_queries": 1, "max_sources": 8,
                                                "max_sources_per_query": 8},
    )
    outcome = agent.run(job)
    checkpoint()
    need(outcome.status in (ExecutionStatus.SUCCEEDED, ExecutionStatus.PARTIAL) and
         outcome.task_id == job.task_id and outcome.run_id == job.run_id,
         "RESEARCH_RUN_FAILED")
    result = ResearchResult.model_validate(outcome.payload)
    need(result.task_id == job.task_id and result.run_id == job.run_id,
         "RESEARCH_RESULT_SCOPE")
    need(not metadata_only or not result.claims, "METADATA_CANNOT_SUPPLY_CLAIMS")
    sources = {source.source_id: ("S%02d" % i, str(source.url))
               for i, source in enumerate(result.sources, 1)}
    access = "METADATA_ONLY" if metadata_only else "UNKNOWN"
    claims, statements = [], {}

    def leads(links):
        return [dict(source_id=sid, origin_id="unverified-" + sid, access=access,
                     support="INSUFFICIENT", primary_url=url, inspected_methods_results=False,
                     scope_matched=False, provenance_verified=False) for sid, url in links]

    for i, claim in enumerate(result.claims, 1):
        cid = "C%02d" % i
        links = [sources[key] for key in dict.fromkeys(claim.source_ids)]
        claims.append(dict(claim_id=cid, required=1, evidence=leads(links)))
        statements[cid] = claim.text
    if not claims:
        claims = [dict(claim_id="C01", required=1, evidence=leads(sources.values()))]
        statements["C01"] = "The approved research question remains unsupported by this run."
    package = dict(
        claims=claims, inspection_receipts=[], search_runs=tools.search_runs,
        manuscript_gate=dict.fromkeys(REQUIRED, False),
        critic_rounds=[dict(round=1, revision_id="baseline-draft", critic="REVISE")],
    )
    raw = assemble_report(
        request, trusted_rid=trusted_rid, approved_request_sha256=digest, package=package,
        narrative=result.draft_report, claim_statements=statements,
        limitations=[LIMITATION, *result.limitations,
                     *(["Crossref supplied bibliographic metadata only; no article text was read."]
                       if metadata_only else [])],
    )
    checkpoint()
    return raw
