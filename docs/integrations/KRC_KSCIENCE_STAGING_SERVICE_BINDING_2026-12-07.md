# Report pilot service binding (source-only)

This composes the existing service boundaries before listening, using their
existing peer UID/GID checks and transport keys. No change to the installed
launcher, VM, firewall, workflow, or legacy state is included. The operator
must review the new source bundle and separately approve a staging window.

- Sentinel: its reviewed host composition may pass one reviewed report RID
  to build_server. The ordinary config schema and CLI do not enable it.
- KRC gateway: compose_gateway accepts an optional reviewed report relay.
  It preserves the existing Sentinel peer/HMAC/claim verification and sends
  only the one report operation and RID through the existing local relay.
  The gateway never opens the candidate private report store or runs a job.
- KRC broker: compose_broker_authority optionally selects the report handler
  after the existing gateway peer check, fresh relay MAC and durable nonce.
  Admission returns only the 202 receipt. The trusted local broker worker
  invokes run_queued out of band. The separate verified approval still gates
  actual execution.
- Signed read: use ScopedSignedRead around the existing legacy reader and
  an exact-RID report reader behind the existing signed descriptor/read
  service. A report denial never falls back to the legacy reader. Reuse
  the reviewed retrieval key/nonce registry and keep the candidate artifact
  store separate from the legacy gateway's unsigned artifact lookup.
- Science: the report client submits once and only consumes the exact
  artifact approved in the separate private owner release.

Offline tests exercise both authentication boundaries, exact RID routing,
reply correlation, replay and no legacy fallback. The opt-in Unix socket
fixture uses temporary test-owned paths and keys, no external network, and
the actual Sentinel IPC clients. Run it on an isolated Linux environment
with AF_UNIX enabled and the pinned peer sources on PYTHONPATH:

    KRC_RUN_AFSOCKET_TEST=1 python3 -m unittest discover -s tests -p test_kscience_report_service_binding.py

This cloud executor denies AF_UNIX socket creation even for a disposable
local-only probe, so the socket fixture remains unexecuted. Before live
staging, run it on an approved isolated host, independently review the
runtime composition and rollback, and obtain explicit approval for the
test activation window, exact synthetic Crossref request and exact private
release. No live staging acceptance or production readiness is claimed.
