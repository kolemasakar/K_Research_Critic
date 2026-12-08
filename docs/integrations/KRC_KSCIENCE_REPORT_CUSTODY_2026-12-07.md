# Separate execution and result-release consent

This default-off source candidate composes the existing KRC consent ledger,
Crossref metadata worker and hardened artifact store. No listener, service,
connector, legacy authorization, credentials, VM or firewall is changed.

1. A trusted host proposes an immutable execution record with a unique stable
   task ID, KRC RID, exact request digest, research profile, and the Crossref
   provider identity. The owner decision must be verified by the existing
   consent mechanism. A duplicate delivery, new RID, changed request, or
   restart does not create another execution for that task.
2. KRC writes the bytes privately. The durable completion and exact artifact
   reference commit together in the consent database. Execution returns
   COMMITTED_PRIVATE without any artifact locator. A process stop between
   storage and that transaction cannot trigger a redispatch or release.
3. A separate owner decision binds K_Science, the original RID and request
   digest, and the exact artifact ID, SHA-256, size and expiration. A read
   checks approval, artifact lifetime, and the digest/length of the bytes
   and rechecks consent before returning. The execution approval is not a
   read grant. The prior generic artifact reader has no registered grant
   for these objects. A live host must not expose raw storage as a fallback.

## Staging prerequisites

- Pin and review the exact source versions. Select new isolated private
  state deliberately; never recreate lost state or use a production DB
  as a substitute. The candidate does not install itself or connect to
  the authenticated ingress.
- Bind the existing authenticated owner handler to private proposals and
  owner decisions; bind the existing authenticated Sentinel workflow to
  the project principal at the host, not to an identity in request JSON.
  No public discovery of private identifiers. Only the verified K_Science
  result reader may use the separately approved artifact; confirm the
  transport sends this descriptor and these exact bytes.
- Secure separately approved staging test scope, one nonsensitive synthetic
  question that may be sent to Crossref, and one exact artifact release.
  Verify changed requests, duplicate requests, expiry/revocation, default-off
  restoration and no unintended use of the old path.
- Do not auto-repeat an ambiguous execution. Preserve its private state
  for operator reconciliation; expiry and cleanup remain independent of
  approving a release. Renewal/reassignment is not implemented here.

The test uses signed synthetic owner events, actual local custody and the
K_Science verifier. It does not assert real network or scientific acceptance.
Crossref metadata remains insufficient to verify a full report's claims.
