import hashlib
import json
import unittest

from krc_research.report_launch_window import parse_window

NOW=1000


def inputs(**changes):
    doc=dict(version="kscience-report-launch/1",request_id="KS-"+"a"*32,request_sha256="b"*64,
             phase="submit",run_id="12345",commit_sha="c"*40,artifact_id=None,
             starts_at=950,expires_at=1100,backup_sha256="d"*64)
    return json.dumps(doc|changes).encode("ascii")


def read(raw,at=NOW):
    return parse_window(raw,hashlib.sha256(raw).hexdigest(),clock=lambda:at)


class LaunchReview(unittest.TestCase):
    def test_capsule_expiry_and_one_phase(self):
        w=read(inputs())
        self.assertTrue(w.permits("submit",clock=lambda:NOW))
        self.assertFalse(w.permits("receive",clock=lambda:NOW))
        self.assertFalse(w.permits("submit",clock=lambda:1100))
        read(inputs(phase="receive",artifact_id="f"*48))
        for raw in (inputs(phase="receive"),inputs(artifact_id="f"*48),
                    inputs(expires_at=100000),inputs(expires_at=NOW),
                    inputs(run_id="0"),inputs(commit_sha="refs/heads/main")):
            with self.subTest(raw=raw),self.assertRaises(ValueError):
                read(raw)

    def test_capsule_rejects_tamper_and_duplicates(self):
        raw=inputs()
        with self.assertRaisesRegex(ValueError,"REPORT_WINDOW_PIN"):
            parse_window(raw,"f"*64,clock=lambda:NOW)
        with self.assertRaisesRegex(ValueError,"REPORT_WINDOW_FIELDS"):
            read(raw[:-1]+b', "phase":"receive"}')

