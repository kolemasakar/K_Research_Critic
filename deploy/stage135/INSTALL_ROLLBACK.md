# Stage135 installation and rollback candidate

Status: source only; DO NOT INSTALL until joint synthetic acceptance and owner
approval. Existing Stage134 and Stage127 services must remain unchanged.

## Preconditions

- Verify exact release commit and manifest, full regression and runtime tests.
- Confirm actual consent DB directory and its owner; do not move or copy live
  profiles or alter the existing ledger. Resolve service user and IPC group.
- Confirm exact approved workflow file and peer UID with Sentinel and Science.
- Review access to every parent directory, shared group membership and ACLs.
- Obtain separate owner authorization for key provisioning and staging install.

## Controlled installation (root operator, not automated)

1. Record baseline unit states, MainPID, restarts, socket paths and hashes.
2. Install immutable reviewed source at a separate versioned /opt/krc-stage135
   location; set current pointer only to the verified version.
3. Prepare dedicated private registry directory owned by the service user,
   mode 0700. Never place the disclosure registry inside the consent ledger.
4. Prepare separate root-owned key directory mode 0750 with approved IPC group;
   only after authorization provision a new random 32-byte key mode 0640.
   Do not print, export, reuse or commit the key.
5. Resolve runtime.env.example into root-owned runtime.env, using verified
   absolute paths and identities. Verify exact workflow scope.
6. Install the candidate unit, verify systemd configuration and reload.
   Keep enable-reviewed-prepared-read marker ABSENT. Do not enable autostart.
7. Verify default-off behavior and baseline service health.
8. Only after explicit staging approval create root-owned enable marker and
   start the separate unit. Test synthetic grant, exact response, revocation,
   replay rejection and existing route compatibility. No real disclosure.
9. Record acceptance evidence. Real disclosure requires its own owner decision.

## Rollback

1. Block new prepared reads at Sentinel and remove the Stage135 enable marker.
2. Stop only the Stage135 unit; verify inactive state and socket absence.
   Do not unlink unknown or live sockets.
3. Revoke outstanding disclosure grants using the reviewed registry mechanism.
   Preserve registry, nonce history and audit evidence; do not reset replay
   state or mutate execution consent.
4. Remove only the new unit/configuration or restore the last reviewed
   Stage135 version. Reload systemd. Do not restart existing services.
5. Verify existing gateway, POST broker, Sentinel and artifact routes against
   baseline. Key retirement is a separate approved custody operation.

Runtime and unit syntax tests, live cross-UID acceptance and rollback
rehearsal are outstanding. This procedure is not an installation approval.
