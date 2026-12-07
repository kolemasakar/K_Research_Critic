# Isolated Stage127 report service socket acceptance

UTC date: 2026-12-07. Result: PASS for one isolated Unix-socket test only.

Tested KRC commit: 9c05427ca23e5ade0887e2781090ef9af33f962b.
Sentinel client source pin: a1b947983f7b58f26c495bb94372e3d94d843ac5.
Four transferred Sentinel sources matched their pinned Git blob IDs.
Separate staging service or production activation: NOT RUN.

The first scoped test failed in the test harness before it sent any request:
an absolute Path object was passed to a client that requires a string.
A separately authorized one-time repeat used the corrected input.

The repeat ran as an unprivileged account on the intended VM, using private
temporary state and real AF_UNIX HTTP/relay sockets. The test observed the
matching 202, provider execution only through the local queued worker with a
fixture response, read denied before consent, then signed read/describe and
a matching artifact SHA-256 after consent. Python blocked non-Unix sockets
during test execution. No Crossref query, sudo, service edit or restart.

The unittest reported one test OK and the test wrapper printed
ISOLATED_TEST_EXIT=0. The remote transport separately displayed an
inconsistent outer exit code; it is not used for acceptance. Before/after
PID, active state, start time and restarts matched for the three existing
services. Cleanup was confirmed by the fixture and a separate read-only
check, which also confirmed those services were active.

This result does not verify the live OIDC/Tailnet path, VM service-role
separation, real provider search, scientific validity or permanent service.
A live staging window, exact provider decision and exact release grant
remain separately scoped.
