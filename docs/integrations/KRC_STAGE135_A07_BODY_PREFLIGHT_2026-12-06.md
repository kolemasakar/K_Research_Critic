# A07 synthetic request body preflight (source candidate)

Run 47704651131 passed the owner hold and reached the KRC prepared-read
backend. The fresh nonce was recorded, but the isolated request-body file
was missing. KRC did not consume the execution consent. Both temporary
permissions were closed and Stage135 was restored to default-off.

The registry descriptor and the proposal are not a substitute for the
request-body file. The existing Stage135 reader opens that file separately,
then checks mode, exact bytes, length, SHA-256 and fresh consent. The new
operator CLI prepares only the pinned offline A07 fixture, using an exact
private staging descriptor and authoritative KRC proposal. It does not
start any service, change the consent ledger, register a grant, send any
request, create a proposal, or allow a general-purpose materialization.

## Next reviewed staging window

1. Obtain separate approval for one fresh synthetic proposal. Do not reuse
   the cancelled proposal or rerun the earlier Actions attempt. Reconcile
   the exact private staging descriptor across KRC and K_Science.
2. With Stage135 off, have the existing service account run
   `python3 -m krc_research.stage135_a07_preflight materialize` using
   `--prepared-state` and `--consent-state` from the reviewed installation.
   Pass only the private five-field descriptor JSON on standard input:
   request_id, operation, profile_sha256, body_sha256, size_bytes. The
   published offline fixture has a dummy RID and is not the live descriptor.
   Do not pass private input via command arguments, GitHub comments or logs.
3. Run the same CLI in `verify` mode in the grant controller before both
   `Registry.prepare` and the execution decision. Stop on any denial. Keep
   owner decisions, exact-run hold, TTL, watchdog and rollback separate.
   Preserve the existing prepared-read and result-read policy boundaries.
4. Only after the reviewed checks, conduct one new controlled staging run.
   Confirm KRC execution, validated return and post-run default-off before
   claiming E2E acceptance. Passing the local tests is not signed A07.

Both CLI modes fail closed on wrong digest, size, ownership/mode, duplicate
descriptor keys, unexpected consent status and malformed state. Existing
body files are verified, never overwritten. Missing files fail in verify
mode. No private values are emitted by the CLI.

Regression test: the pinned KRC Reader denies a signed synthetic local read
with a missing file (503), then accepts the exact canonical bytes after
materialization. This test uses an isolated temporary consent/registry
directory and a test-only HMAC, not GitHub, Tailnet, VM or owner authority.
