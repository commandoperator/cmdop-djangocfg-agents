#!/usr/bin/env python3
"""Strict release comparison fixtures, including Python's misleading TLS tuple."""
from __future__ import annotations

import contextlib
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
