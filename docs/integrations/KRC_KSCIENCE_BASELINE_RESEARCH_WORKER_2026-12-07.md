# K_Science baseline research worker candidate

The default-off internal adapter calls the existing KRC ResearchAgent instead
of substituting a hand-written report. The host injects read-only FREE_ONLY
search/fetch tools. The worker searches the approved question, uses at most
eight discovered sources, and preserves the agent's complete draft as report
text. It feeds the draft, exact request identity, source links and limitations
to the existing audited assembler and rule Critic.

This baseline can collect and extract text, not verify methods, results or
scientific truth. Extracted text is a lead. There are no inspection receipts
or reviewer attestations; claims stay SHORTFALL and the native Critic reports
REVISE. An empty search is reported as a gap; a failed search is not treated
as a successful empty search. Explicit source seed IDs are rejected until a
trusted seed resolver is wired. A successful local test does not certify that
the discovery provider, Sentinel or the VM is configured for this operation.

## Host integration contract

- The exact request SHA and KRC RID come from the trusted host, not a caller
  grant. Atomically claim the stable task only in the existing authorized
  ledger, binding the original RID, request/profile hashes and operation.
  Never use a constant consent callback. A new delivery ID does not give a
  new execution. Ambiguous interruptions require recovery, never auto-rerun.
- Bind a reviewed read-only, no-paid-fallback provider before staging,
  with explicit query-sharing authorization, bounded timeouts, public URL
  policy (including redirects) and response-size caps at the provider.
  The candidate has no default provider, endpoint or credentials.
- The worker checks continuing authorization around each tool call and
  before handing bytes to the internal host. This is not a read grant.
  Store the same bytes in private KRC custody; publish a descriptor only
  after durable completion and a separate, exact artifact release check.
- Before live staging: exercise that host composition using the existing
  consent and result transport; test restart/recovery and verify that a
  fresh independently scoped read accepts only the matching report.

The offline interop test executes the real ResearchAgent with fictional
search/fetch fixtures, stores and streams the actual report bytes with
HardenedExchange, and checks them with the K_Science audited consumer. No live
sources, network, VM, scientific work, publication, or production activation.
