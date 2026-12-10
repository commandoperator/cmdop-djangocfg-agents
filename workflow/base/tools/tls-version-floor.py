#!/usr/bin/env python3
"""Validate a reviewed stable version floor against an observed TLS/runtime release.

This is a read-only comparator, not a runtime discovery or distribution-package
version tool. The caller must collect the observation inside the exact target
runtime; separately verify the image and distribution package identities.
"""
from __future__ import annotations

import argparse
import re
import sys

# OpenSSL 3's Python OPENSSL_VERSION_INFO is not a semantic version tuple.
# Match the actual stable release, not arbitrary numbers or a prefix of a fork
# or prerelease banner. The optional suffix is only the normal release date.
_COMPONENT = r"(0|[1-9][0-9]{0,5})"
_TRIPLET = r"\.".join((_COMPONENT,) * 3)
_DATE = r"(?: {1,2}(?:[1-9]|[12][0-9]|3[01]) (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) [0-9]{4})?"
_RELEASE = re.compile(_TRIPLET, re.ASCII)
_OPENSSL = re.compile(r"OpenSSL " + _TRIPLET + _DATE, re.ASCII)


def parse_release(value: str | None, *, openssl_banner: bool = False) -> tuple[int, int, int] | None:
    if not isinstance(value, str) or len(value) > 128:
        return None
    match = (_OPENSSL if openssl_banner else _RELEASE).fullmatch(value)
    if match is None:
        return None
    major, minor, patch = match.groups()
    return int(major), int(minor), int(patch)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", choices=("openssl-banner", "stable-version"), required=True)
    parser.add_argument("--minimum", required=True, help="reviewed stable numeric release, X.Y.Z")
    parser.add_argument("--observed", required=True, help="full observation from the exact target runtime")
    args = parser.parse_args(argv)
    minimum = parse_release(args.minimum)
    observed = parse_release(args.observed, openssl_banner=args.format == "openssl-banner")
    if minimum is None:
        print("TLS_RELEASE_REFUSED invalid minimum", file=sys.stderr)
        return 1
    if observed is None:
        print("TLS_RELEASE_REFUSED unknown or non-stable observed release", file=sys.stderr)
        return 1
    version = ".".join(map(str, observed))
    if observed < minimum:
        print(f"TLS_RELEASE_REFUSED observed={version} minimum={args.minimum}", file=sys.stderr)
        return 1
    print(f"TLS_RELEASE_OK observed={version} minimum={args.minimum}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
