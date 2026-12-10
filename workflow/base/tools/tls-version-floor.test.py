#!/usr/bin/env python3
"""Strict release comparison fixtures, including Python's misleading TLS tuple."""
from __future__ import annotations

import contextlib
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import tempfile
import importlib.util
import io
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("tls_version_floor", Path(__file__).with_name("tls-version-floor.py"))
tls = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tls)


class TLSVersionFloorTest(unittest.TestCase):
    def verdict(self, observed, minimum="3.5.10", fmt="openssl-banner"):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            rc = tls.main(["--format", fmt, "--minimum", minimum, "--observed", observed])
        self.assertEqual("TLS_RELEASE_OK" in stdout.getvalue(), rc == 0)
        self.assertEqual("TLS_RELEASE_REFUSED" in stderr.getvalue(), rc != 0)
        return rc

    def test_python_legacy_tuple_is_not_semver(self):
        self.assertLess((3, 5, 0, 10, 0)[:3], (3, 5, 10))
        self.assertEqual(tls.parse_release("OpenSSL 3.5.10 1 Dec 2026", openssl_banner=True), (3, 5, 10))
        self.assertEqual(self.verdict("OpenSSL 3.5.10 1 Dec 2026"), 0)

    def test_old_releases_refuse_numerically(self):
        for version in ("3.5.9", "3.5.0", "3.0.99", "2.9.999"):
            with self.subTest(version=version):
                self.assertEqual(self.verdict(f"OpenSSL {version} 1 Dec 2026"), 1)

    def test_stable_supported_observation_meets_floor(self):
        for version in ("3.5.10", "3.5.11", "3.6.0", "4.1.1"):
            with self.subTest(version=version):
                self.assertEqual(self.verdict(f"OpenSSL {version}"), 0)
        self.assertEqual(self.verdict("OpenSSL 3.5.10  1 Dec 2026"), 0)

    def test_forks_prereleases_and_unknown_banners_refuse(self):
        for observed in (
            "", "unknown", "LibreSSL 99.0.0", "BoringSSL", "OpenSSL-compatible 4.0.0",
            "OpenSSL 3.5.10-dev", "OpenSSL 3.5.10-alpha1", "OpenSSL 3.5.10-beta2",
            "OpenSSL 3.5.10 rc1", "OpenSSL 3.5.10 1 Dec 2026 (development)",
            "OpenSSL 3.5.10+custom", "OpenSSL 3.5.10.1",
            "OpenSSL 03.5.10", "OpenSSL 3.5.１０", "OpenSSL 3.5.10\n",
            "OpenSSL 3.5.10 " + "x" * 128,
        ):
            with self.subTest(observed=observed):
                self.assertEqual(self.verdict(observed), 1)

    def test_bundled_openssl_floor_independent_of_python(self):
        self.assertEqual(self.verdict("OpenSSL 4.1.1 1 Dec 2026", "4.1.1"), 0)
        self.assertEqual(self.verdict("OpenSSL 4.1.0 1 Dec 2026", "4.1.1"), 1)
        self.assertEqual(self.verdict("OpenSSL 3.5.10 1 Dec 2026", "4.1.1"), 1)

    def test_node_and_cryptography_stable_numeric_versions(self):
        for observed, minimum, expected in (
            ("3.5.10", "3.5.10", 0), ("3.5.9", "3.5.10", 1),
            ("22.24.0", "22.24.0", 0), ("22.23.5", "22.24.0", 1),
            ("51.0.1", "51.0.1", 0), ("51.0.0", "51.0.1", 1),
            ("3.5.10+quic", "3.5.10", 1), ("v22.24.0", "22.24.0", 1),
            ("51.0.1rc1", "51.0.1", 1), ("3.5.10-1~deb13u1", "3.5.10", 1),
        ):
            with self.subTest(observed=observed, minimum=minimum):
                self.assertEqual(self.verdict(observed, minimum, "stable-version"), expected)

    def test_invalid_floor_and_wrong_format_refuse(self):
        for minimum in ("", "3.5", "3.5.10-dev", ">=3.5.10", "03.5.10", "latest"):
            with self.subTest(minimum=minimum):
                self.assertEqual(self.verdict("OpenSSL 99.0.0", minimum), 1)
        self.assertEqual(self.verdict("3.5.10"), 1)
        self.assertEqual(self.verdict("OpenSSL 3.5.10", fmt="stable-version"), 1)
        self.assertIsNone(tls.parse_release(None))


class TLSQualificationReuseTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)
        self.inputs = {
            "family": "python-ssl", "platform": "linux/amd64", "os_suite": "debian:trixie",
            "base_digests": {"python": "sha256:" + "a"*64},
            "security_sources_sha256": "b"*64, "runtime_inputs_sha256": "c"*64,
            "policy_sha256": "d"*64, "advisory_sha256": "e"*64,
        }
        self.target = {"image_id": "sha256:" + "f"*64, "installed_state_sha256": "1"*64}
        self.receipt = {
            "schema": 1, "scope": "runtime-family", "inputs": deepcopy(self.inputs), "qualified_at": "2026-12-07T12:00:00Z",
            "preflight_evidence_sha256": "2"*64,
            "final": {"target": deepcopy(self.target), "readback_evidence_sha256": "3"*64},
        }
        self.current = {
            "schema": 1, "inputs": deepcopy(self.inputs), "reviewed_at": "2026-12-10T11:59:00Z",
            "target": deepcopy(self.target),
        }

    def decision(self):
        return tls.reuse_decision(self.receipt, self.current, now=self.now)

    def test_unchanged_runtime_reuses_final_after_fresh_advisory_review(self):
        # Old qualification is reusable after a new review of unchanged
        # relevant inputs. An unrelated application commit is not a key.
        self.assertEqual(self.decision(), {"decision": "REUSE_FINAL", "changed": []})

    def test_new_image_or_effective_runtime_requires_final_readback(self):
        for field, value in (("image_id", "sha256:"+"4"*64),
                             ("installed_state_sha256", "4"*64)):
            with self.subTest(field=field):
                self.current["target"] = deepcopy(self.target)
                self.current["target"][field] = value
                self.assertEqual(self.decision()["decision"], "REUSE_PREFLIGHT")
                self.assertTrue(self.decision()["final_readback_required"])
        self.current["target"] = None
        self.assertEqual(self.decision()["decision"], "REUSE_PREFLIGHT")

    def test_exact_image_scope_never_transfers_incomplete_provenance(self):
        self.receipt["scope"] = "exact-image"
        self.assertEqual(self.decision()["decision"], "REUSE_FINAL")
        self.current["target"] = None
        self.assertEqual(self.decision(), {"decision": "REQUALIFY_PREFLIGHT", "changed": ["target"]})
        self.current["target"] = deepcopy(self.target)
        self.current["target"]["installed_state_sha256"] = "9"*64
        self.assertEqual(self.decision()["decision"], "REQUALIFY_PREFLIGHT")
        self.receipt["final"] = None
        with self.assertRaises(ValueError):
            self.decision()

    def test_preflight_only_never_claims_final(self):
        self.receipt["final"] = None
        self.assertEqual(self.decision()["decision"], "REUSE_PREFLIGHT")

    def test_every_relevant_family_input_invalidates_preflight(self):
        for name, value in (
            ("family", "node-ssl"), ("platform", "linux/arm64"),
            ("os_suite", "debian:bookworm"),
            ("base_digests", {"python": "sha256:"+"5"*64}),
            ("security_sources_sha256", "5"*64), ("runtime_inputs_sha256", "5"*64),
            ("policy_sha256", "5"*64), ("advisory_sha256", "5"*64),
        ):
            with self.subTest(name=name):
                self.current["inputs"] = deepcopy(self.inputs)
                self.current["inputs"][name] = value
                self.assertEqual(self.decision(), {"decision": "REQUALIFY_PREFLIGHT", "changed": [name]})

    def test_stale_future_or_malformed_review_is_unknown_not_reusable(self):
        for ts in ("2026-12-09T11:59:59Z", "2026-12-10T12:00:01Z", "2026-12-06T12:00:00Z", "unknown"):
            with self.subTest(ts=ts):
                self.current["reviewed_at"] = ts
                with self.assertRaises(ValueError):
                    self.decision()

    def test_fresh_review_can_precede_qualification_without_second_review(self):
        self.receipt["qualified_at"] = "2026-12-10T12:00:00Z"
        self.assertEqual(self.decision()["decision"], "REUSE_FINAL")
        self.receipt["qualified_at"] = "2026-12-10T12:00:01Z"
        with self.assertRaises(ValueError):
            self.decision()

    def test_missing_unknown_or_partial_evidence_refuses(self):
        for name in self.inputs:
            with self.subTest(name=name):
                self.current["inputs"] = deepcopy(self.inputs)
                del self.current["inputs"][name]
                with self.assertRaises(ValueError):
                    self.decision()
        self.current["inputs"] = deepcopy(self.inputs)
        for field, val in (("image_id", "runtime:latest"), ("installed_state_sha256", None)):
            with self.subTest(field=field):
                self.current["target"] = deepcopy(self.target)
                self.current["target"][field] = val
                with self.assertRaises(ValueError):
                    self.decision()
        self.current["target"] = deepcopy(self.target)
        self.receipt["final"]["readback_evidence_sha256"] = ""
        with self.assertRaises(ValueError):
            self.decision()

    def test_cli_pins_exact_receipt_bytes_and_rejects_ambiguous_json(self):
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.receipt["qualified_at"] = now
        self.current["reviewed_at"] = now
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            receipt, current = root/"receipt.json", root/"current.json"
            receipt.write_text(json.dumps(self.receipt))
            current.write_text(json.dumps(self.current))
            h = hashlib.sha256(receipt.read_bytes()).hexdigest()
            args = ["reuse", "--receipt", str(receipt), "--receipt-sha256", h, "--current", str(current)]
            def call(expected):
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    rc = tls.main(args)
                self.assertEqual(rc, expected)
                return json.loads(out.getvalue())
            self.assertEqual(call(0)["decision"], "REUSE_FINAL")
            receipt.write_text(receipt.read_text()+"\n")
            self.assertEqual(call(2)["decision"], "HOLD_UNKNOWN")
            receipt.write_text(json.dumps(self.receipt))
            current.write_text('{"schema": 1, "schema": 1}')
            self.assertEqual(call(2)["decision"], "HOLD_UNKNOWN")
            current.unlink()
            current.symlink_to(receipt)
            self.assertEqual(call(2)["decision"], "HOLD_UNKNOWN")


if __name__ == "__main__":
    unittest.main(verbosity=2)
