"""Operator-side A07 synthetic fixture preparation; no grants or I/O over a network."""

import argparse
import os
import secrets
import stat
import sys
from pathlib import Path

from .stage135_prepared_read import LIMIT, canonical, digest, hexstr, rid_ok, strict_json
from .stage135_profile_adapter import ProfileLookup

OPERATION = "research.evidence.preflight"
# Full canonical profile digest from the immutable offline A07 fixture.
SYNTHETIC_PROFILE = "3fd5c7b5f1ec077ab9c1623953d69a80dc8cb69cc1872c61709d35e440b2ebb9"
FIELDS = {"request_id", "operation", "profile_sha256", "body_sha256", "size_bytes"}
SAFE_OPEN = os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK


class PreflightDenied(ValueError):
    pass


def _need(ok, code):
    if not ok:
        raise PreflightDenied(code)


def _expected(descriptor, lookup):
    _need(type(descriptor) is dict and set(descriptor) == FIELDS, "DESCRIPTOR")
    rid = descriptor["request_id"]
    _need(rid_ok(rid) and descriptor["operation"] == OPERATION, "SCOPE")
    _need(descriptor["profile_sha256"] == SYNTHETIC_PROFILE and
          hexstr(descriptor["body_sha256"], 64), "DIGEST")
    n = descriptor["size_bytes"]
    _need(type(n) is int and 0 < n <= LIMIT, "SIZE")
    profile, state = lookup(rid)
    _need(state == "PROPOSED" and digest(canonical(profile)) == SYNTHETIC_PROFILE,
          "FRESH_SYNTHETIC_PROPOSAL")
    body = canonical({"request_id": rid, "operation": OPERATION, "payload": profile["payload"]})
    _need(len(body) == n and digest(body) == descriptor["body_sha256"], "BODY_PIN")
    return rid + ".json", body


def _verify(directory, name, body, uid):
    fd = os.open(name, os.O_RDONLY | SAFE_OPEN, dir_fd=directory)
    with os.fdopen(fd, "rb") as stream:
        s = os.fstat(stream.fileno())
        _need(stat.S_ISREG(s.st_mode) and s.st_uid == uid and
              stat.S_IMODE(s.st_mode) == 0o600 and s.st_nlink == 1 and
              s.st_size == len(body), "FILE_CUSTODY")
        _need(stream.read(len(body) + 1) == body, "FILE_BYTES")
        e = os.fstat(stream.fileno())
        p = os.stat(name, dir_fd=directory, follow_symlinks=False)
        identity = lambda x: (x.st_dev, x.st_ino, x.st_uid, x.st_mode, x.st_nlink,
                              x.st_size, x.st_mtime_ns, x.st_ctime_ns)
        _need(identity(s) == identity(e) == identity(p), "FILE_CHANGED")


def verify_or_materialize(root, descriptor, *, lookup, materialize=False):
    """Require a fresh pinned proposal and exact immutable bytes, never overwrite.

    Run as the existing Stage135 service user. The supplied descriptor is only
    a private pin; neither this helper nor a prepared file authorizes any read
    or execution. Only materialize=True can create a file.
    """
    root = Path(root)
    _need(root.is_absolute(), "ROOT_PATH")
    name, body = _expected(descriptor, lookup)
    uid = os.geteuid()
    d = os.open(root, os.O_DIRECTORY | os.O_RDONLY | SAFE_OPEN)
    try:
        s = os.fstat(d)
        _need(s.st_uid == uid and stat.S_IMODE(s.st_mode) == 0o700, "ROOT_CUSTODY")
        try:
            _verify(d, name, body, uid)
        except FileNotFoundError:
            _need(materialize is True, "BODY_MISSING")
            tmp = ".a07-" + secrets.token_hex(16)
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | SAFE_OPEN,
                         0o600, dir_fd=d)
            try:
                with os.fdopen(fd, "wb") as stream:
                    os.fchmod(stream.fileno(), 0o600)
                    stream.write(body)
                    stream.flush()
                    os.fsync(stream.fileno())
                # No replace: simultaneous prepares cannot clobber a file.
                os.link(tmp, name, src_dir_fd=d, dst_dir_fd=d, follow_symlinks=False)
            finally:
                os.unlink(tmp, dir_fd=d)
            os.fsync(d)
            _verify(d, name, body, uid)
        # Reconcile proposal again after the file check; no consent is written.
        _need(_expected(descriptor, lookup) == (name, body), "PROPOSAL_CHANGED")
    finally:
        os.close(d)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("verify", "materialize"))
    parser.add_argument("--prepared-state", required=True)
    parser.add_argument("--consent-state", required=True)
    args = parser.parse_args(argv)
    try:
        raw = sys.stdin.buffer.read(4097)
        _need(0 < len(raw) <= 4096, "DESCRIPTOR_LENGTH")
        prepared = Path(args.prepared_state)
        consent = Path(args.consent_state)
        _need(prepared.resolve() != consent.resolve(), "SEPARATE_STATE_REQUIRED")
        verify_or_materialize(prepared, strict_json(raw), lookup=ProfileLookup(consent),
                              materialize=args.mode == "materialize")
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        # Do not print descriptors, paths, payloads, tokens, or database records.
        print("A07_PREPARED_BODY_PREFLIGHT_DENIED", file=sys.stderr)
        return 1
    print("A07_PREPARED_BODY_PREFLIGHT_PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
