"""Stage135 candidate runtime. No implicit enablement or key creation."""
import argparse
import os
import stat
from pathlib import Path

from .stage135_prepared_read import Registry, Reader
from .stage135_profile_adapter import ProfileLookup
from .stage135_prepared_uds import PreparedServer

def load_key(path, gid):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        s = os.fstat(stream.fileno())
        if (not stat.S_ISREG(s.st_mode) or s.st_uid != 0 or s.st_gid != gid
                or stat.S_IMODE(s.st_mode) != 0o640 or s.st_nlink != 1
                or s.st_size != 32):
            raise ValueError("unsafe key custody")
        key = stream.read(33)
        if len(key) != 32:
            raise ValueError("invalid key length")
        return key

def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--enable-reviewed-prepared-read", action="store_true")
    p.add_argument("--state")
    p.add_argument("--consent-state")
    p.add_argument("--socket")
    p.add_argument("--key")
    p.add_argument("--peer-uid", type=int)
    p.add_argument("--ipc-gid", type=int)
    p.add_argument("--workflow")
    a = p.parse_args(argv)
    if not a.enable_reviewed_prepared_read:
        print("STAGE135_DISABLED")
        return 0
    if not all((a.state,a.consent_state,a.socket,a.key,a.workflow)) or a.peer_uid is None or a.ipc_gid is None:
        p.error("explicit reviewed configuration required")
    if a.peer_uid <= 0 or a.peer_uid == os.geteuid() or a.ipc_gid <= 0 or a.ipc_gid != os.getegid():
        p.error("distinct peer and exact IPC group required")
    paths = [Path(x) for x in (a.state,a.consent_state,a.socket,a.key)]
    if any(not x.is_absolute() for x in paths):
        p.error("absolute paths required")
    state, consent, sock, key_path = paths
    if state == consent or sock.parent in (state,consent):
        p.error("separate registry and socket custody required")
    parent = sock.parent.lstat()
    if (not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.geteuid()
            or parent.st_gid != a.ipc_gid or stat.S_IMODE(parent.st_mode) != 0o750):
        raise ValueError("unsafe socket directory")
    key_parent = key_path.parent.lstat()
    if (not stat.S_ISDIR(key_parent.st_mode) or key_parent.st_uid != 0
            or key_parent.st_gid != a.ipc_gid or stat.S_IMODE(key_parent.st_mode) != 0o750):
        raise ValueError("unsafe key directory")
    key = load_key(key_path,a.ipc_gid)
    registry = Registry(state)
    reader = Reader(registry,key=key,peer_uid=a.peer_uid,allowed_workflow=a.workflow,
                    profile_lookup=ProfileLookup(consent),enabled=True)
    # Never unlink an existing path; operator must inspect stale sockets.
    old = os.umask(0o117)
    try:
        server = PreparedServer(sock,reader=reader)
    finally:
        os.umask(old)
    try:
        s = sock.lstat()
        if (not stat.S_ISSOCK(s.st_mode) or s.st_uid != os.geteuid()
                or s.st_gid != a.ipc_gid or stat.S_IMODE(s.st_mode) != 0o660):
            raise ValueError("unsafe socket custody")
        server.serve_forever()
    finally:
        server.server_close()
        # The dedicated runtime directory is removed by systemd on stop.
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
