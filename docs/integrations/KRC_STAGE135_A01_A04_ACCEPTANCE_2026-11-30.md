# Stage135 A01-A04 acceptance - 2026-11-30

KRC source baseline: 7b7989a20444fd9994d01d823cebdfaa1ca746bc.
Final full regression on krc-cobalt isolated Git worktree, process 72178:
1446 passed, 24 skipped, 0 failed, 78.47 seconds, exit 0.
Prior baseline 1398 passed / 24 skipped; 48 new Stage135 tests passed.

A01: service metadata verified gateway PID50607, POST broker PID50578,
Sentinel PID50609, all active/running, zero restarts at inspection.
Earlier ExecStart metadata pid=0 was not evidence of stopped service.
Full privileged journal unavailable to nonroot.

A02: full regression PASS. Skips: 17 opt-in cross-repository VoiceBridge
tests; 1 root-owned ConsentCustody receipt test; 1 installed legacy
gateway dependency; 5 missing authenticated_admission123d dependency.
These are not passed tests or independently accepted live integrations.

A03: source runtime 1ddfd1c, unit 07ef1c0, env template 2968d61,
installation/rollback procedure f9bc86f, six runtime tests 7b7989a.
On krc-cobalt default-off CLI returned STAGE135_DISABLED / exit 0;
systemd-analyze verify returned exit 0 without diagnostics.
Six targeted runtime tests passed in 0.40s, exit 0 (process 69512):
default off, missing config, same UID denial, nonroot key denial,
symlink denial, synthetic rollback persistence of nonce and revocation.
Source/configuration preparation and isolated checks PASS. Actual
systemd installation/start/stop/rollback, cross-UID custody and positive
root-owned key startup remain NOT_RUN. No live key or approval mutation.

A04: synthetic public HMAC fixture commit 7637933, path
docs/integrations/fixtures/stage135_hmac_v2.json; expected MAC
2fedaa0e8cdcf9aaa438ee51519605c9b36085dd9e38f355b9e4a73bdf06af68.
KRC generated vector; independent Sentinel validation pending.

Next gate: K_Sentinel v2 signer and actual UDS integration, K_Science
exact existing authorized workflow nomination and independent validation,
joint synthetic E2E, reviewed real custody and installation/rollback.
Owner authorization required for new live key and real disclosure.
Stage134 real external E2E NOT_RUN. Production NO_GO.
No service changes, no new live key, no private payload disclosure.
