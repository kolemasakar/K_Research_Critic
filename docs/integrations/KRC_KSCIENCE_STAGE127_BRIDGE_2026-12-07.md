# Stage127 report handoff pilot, disabled by default

This source-only adapter joins a single configured RID and exact proposal
digest to the existing Sentinel-to-KRC signed wire. It adds no listener,
service, credential, workflow grant, or production operation. Never route a
denied candidate request to the legacy handler or legacy artifact reader.

- POST: the existing peer UID and transport HMAC verifier checks the exact
  K_Science identity. Only research.kscience.report.baseline and payload
  {request_sha256} may be admitted for the reviewed RID. Owner approval is
  still required. The response is a correlated HTTP 202 receipt containing
  version, request_id, and status=accepted, no locator or result. It may be
  replayed without adding work. The existing operation shapes are unchanged.
- Worker: local-only execution claims the approved and queued request once.
  It never calls the external provider inside the ingress HTTP deadline.
  No automatic retry after failed or uncertain execution.
- Read: use the existing signed describe and read verifier with distinct
  nonces, but the explicitly scoped, private report authority instead of the
  legacy artifact registry. No descriptor or bytes before exact release
  consent. Digest and size are verified and read consent is rechecked. The
  returned N39 descriptor and binary spool preserve the existing shape.

The candidate schema now includes a durable admission table. For local tests
or a future reviewed pilot provision a fresh, dedicated private state root
before starting the ingress. No legacy or production DB is migrated, and a
missing or partial schema must not be silently reconstructed.

## Before staging

1. Review and pin the matched KRC and Sentinel changes. The KRC runtime must
   select the candidate only for the reviewed operation/RID after peer/auth
   checks, route read/describe only for that RID, run the private worker out
   of band, and use the existing rollback process. Sentinel's candidate
   client must explicitly pin that RID; no runtime flag is installed here.
2. Implement or enable a separate K_Science pilot path that accepts the
   exact 202 receipt without interpreting it as completion, and then reads
   only the artifact supplied through the approved owner release path.
   Do not change the default A07 workflow or its artifact contract.
3. Obtain separate authorization for one non-sensitive Crossref query, the
   test activation window, and the exact read grant. Verify replay, denial,
   independent digest/length, and default-off restoration.

Offline tests use the pinned Sentinel signer, actual KRC verifier and consent
store, signed describe/read with nonce replay rejection, and the pinned
K_Science consumer. The network, live Tailnet/OIDC path and running services
were not exercised.
