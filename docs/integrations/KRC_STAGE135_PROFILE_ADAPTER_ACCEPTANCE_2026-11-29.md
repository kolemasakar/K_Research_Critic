# Stage135 profile adapter acceptance - 2026-11-29

Baseline 80e18d2d6b6ef4bfa208a0f62f6f55632e0d3d6e. Exact GitHub source
executed in memory on krc-cobalt, process 68901: 42 tests in 1.738s,
OK, zero failures/errors. Existing Stage135 27 tests plus 15 new adapter
tests. Actual Unix socket and synthetic temporary SQLite only.

Adapter opens existing approvals/project_profiles schema via mode=ro and
query_only, checks private owner custody, profile digest, status and
approved expiry. No schema migration, no execution consent mutation.
Tests include byte-identical DB after read, valid approval, expired/missing
expiry, terminal states, malformed/duplicate JSON, digest mismatch,
missing RID, unsafe permissions/symlinks and cancellation.

Source commits 090d50f, a227998, 80e18d2. Focused regression PASS;
full repository regression NOT_RUN. Live service composition, cross-UID
custody and independent v2 integration remain pending. No live key,
disclosure, consent activation or service changes. Production NO_GO.
