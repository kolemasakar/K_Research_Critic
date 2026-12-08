# KRC audited report producer for K_Science (source only)

The producer packages the engine narrative, claim-level evidence, source
locators, limitations and the native KRC rule Critic into one bounded
canonical JSON artifact for the existing K_Science audited consumer.
Plain UTF-8 text is carried unchanged; the report body field does not
require Markdown or an owner-created file. Scientific approval is
always false. The audit records contradictions separately from whether
a claim has some supporting evidence.

The assembly boundary checks the exact digest of the approved K_Science
request, the trusted KRC RID, claim and source identifiers, evidence
bounds, source reference consistency and a 1 MiB encoded report limit.
It invokes `run_review_cycle` rather than trusting a caller-reported
Critic result. Reviewer identities and trust material are injected from
server-owned configuration, not accepted from the request. A matching
digest alone is not a grant.

## Integration boundary

- The future KRC adapter must authenticate the stable Science caller,
  load the approved exact request and policy from its own ledger, and
  supply evidence and plain narrative from the same once-only execution.
  Do not allow a client to submit a prebuilt authoritative package.
- Deliver only after engine completion and committed artifact metadata
  reconcile to the same claim; revalidate separate delivery authority.
  Keep the interruption in RECONCILE when evidence is incomplete.
- This module performs no discovery, transport, storage, chat reads,
  authorization, domain research, or deployment. It does not enable a
  transport operation or claim that the permanent channel is live.
  Finding and assessing live sources is still an engine/adapter task.

## Offline regression

KRC-only: `PYTHONPATH=src python -m unittest discover -s tests -p test_kscience_report_assembly.py`

With approved K_Science tools from draft #26 at
`22299314680599011163bdab0ccf75fddc765b99` additionally on PYTHONPATH
(and its existing jsonschema dependency), the same suite verifies five
cross-project cases: supported, metadata-only, duplicated origin,
contradiction, and unattested evidence. These use fictional data and
fixed test-only signatures. The existing 39 Science tests also pass.
