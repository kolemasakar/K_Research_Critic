# KRC project checkpoint and roadmap - 2026-11-29

## Architecture and standing decisions
KRC owns research protocols, task/profile preparation, owner consent, research
execution, Critic and results. K_Sentinel is the existing approved universal
transport; K_Science supplies research intent and independently validates results.
Do not rebuild transport or per-operation senders, or restrict ordinary public
FREE_ONLY research. No paid fallback or real disclosure without applicable consent.
The Stage134 captured Crossref offline case is a narrowly scoped exception, not
the general research policy. Production remains NO_GO for new integration.
No local workstation storage without owner authorization.

## Evidence and checkpoints
- Stage134 release 62007ba: 1398 passed / 24 skipped prior full regression;
  53 focused. Installed staging gateway/broker activation PASS on Nov 25
  per owner terminal. Current service health not independently established:
  Nov 29 systemctl show broker returned pid=0, start_time=n/a; investigate
  read-only, do not assume active or restart without diagnosing.
- Stage134 real four-record request: prepared 66287 bytes, private owner-only
  file and SHA256 verified. Owner execution approval recorded separately.
  Last verified ledger PROPOSED; no evidence of grant activation or execution.
  External E2E NOT_RUN; historical matrix 4/48, bibliography 0/11.
- Public DOI adapter PR37: source and separate staging acceptance previously
  reported, full public gateway integration pending; separate from offline case.
- Stage135: separate prepared request GET over existing Stage127; no public
  JSON/log/cache/artifact, exact original bytes, separate disclosure grant.
  KRC v2 reader b9992ac, UDS 80b3a07, tests ca021fe; 27/27 actual isolated
  tests, report 69a92bc. Profile read-only adapter 090d50f, fix a227998,
  tests 80e18d2; 42/42 combined actual focused tests, report 3d63c63.
  Full current repository regression NOT_RUN; systemd unit/launcher NOT_CREATED.
- Sentinel PR39 head 6413a49: 63/63 selected tests (26 prepared GET, 10
  generic adapter, 27 workflow regression); v1 synthetic candidate, no live
  integration or v2 acceptance. Science PR17 head c8baab8: 34/34 mock
  consumer tests, no real authorized runner acceptance. All three PRs draft.

## Contract decisions and unresolved ratification
- KRC v2 signed envelope binds exact workflow_file_ref, decimal string
  run_id, integer run_attempt=1 plus existing projected identity. No v1
  fallback. Separate 32-byte random HMAC key; no HKDF substitution, no
  creation/provisioning yet. Actual key/socket custody must account for
  krcops as private ledger owner as well as Sentinel UID987; existing shared
  GID984 membership alone is not proof of two-party-only access.
- Separate delivery authorization <=900s; signature skew <=60s; durable
  nonce retention >=900s; execution grant <=86400s; object <=262144 bytes;
  signed envelope <=4096 bytes; default disabled. No disclosure before owner
  decision. No automatic retry of execution. No public raw inputs.
- HTTP 408 request deadline, 503 backend/capacity, 429 rate limiting with
  Retry-After proposed; legacy artifact GET 504 unchanged. Exact prepared
  route upstream timeout mapping and v2 interoperability require joint ACK.
- No claim of full security acceptance: same-UID synthetic UDS, injected
  adapter, live composition/privileges and rollback remain unverified.

## Ordered roadmap
P0 KRC: read-only diagnose current gateway/broker/Sentinel health; reconcile
  pid=0. Obtain exact current branch checkout in isolated server workspace;
  run full regression with pinned dependencies, record failures/skips and
  hashes; fix regressions. Prepare default-OFF service launcher/unit,
  authoritative adapter composition, custody and rollback package; validate
  config in isolation. Supply deterministic MAC fixture and v2 contract.
P0 Sentinel: align v2 signer and actual UDS client; independent integration
  tests on synthetic bytes, exact identity, error codes, rate/timeout,
  cross-UID custody, revocation/replay and existing route regression.
P0 Science: nominate exact existing authorized workflow; verify v2 scope
  and generic read/execute/result handling without raw public data.
P1 jointly: freeze contract and verify isolated end-to-end plus install/
  rollback/reboot plan. Owner separately authorizes root key provisioning
  and controlled staging installation. No real disclosure yet.
P2 jointly: synthetic live staging acceptance, then owner authorizes exact
  real disclosure; KRC activates existing execution grant when ready,
  Science invokes once via Sentinel and independently verifies returned
  artifact, ledger and scientific provenance. No blind retry.
P3 KRC: close Stage134 acceptance matrix and integrate separate public DOI
  adapter into main public interface with independent acceptance/rollback.
P4 KRC: core research quality, source independence, deeper fact checking,
  reproducible scientific publication support and transparent AI contribution;
  consolidate current version and public documentation. No guarantees of
  AI detector outcomes. Public distribution/security rollout, HTTPS,
  full code attestation, MEDIA transcription/paid providers and public
  load acceptance remain paused per prior owner direction.

Current owner action: none until reviewed installation package. No PR merge,
service mutation, key creation or consent change made by this checkpoint.
