#!/usr/bin/env python3
"""Validate a reviewed stable version floor against an observed TLS/runtime release.

This is a read-only comparator, not a runtime discovery or distribution-package
version tool. The caller must collect the observation inside the exact target
runtime; separately verify the image and distribution package identities.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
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


# A compact reuse check for the TLS section of an existing owner receipt.
# No discovery, advisory fetching, signing, image creation or cache service.
# The owner supplies independently collected current facts and an external
# exact receipt digest. Equality is not proof that those facts are true.
_DIGEST = re.compile(r"[a-f0-9]{64}", re.ASCII)
_IMAGE = re.compile(r"sha256:[a-f0-9]{64}", re.ASCII)
_FAMILIES = {"os-tls", "python-ssl", "cryptography-wheel", "node-ssl"}
_INPUTS = {"family", "platform", "os_suite", "base_digests",
           "security_sources_sha256", "runtime_inputs_sha256",
           "policy_sha256", "advisory_sha256"}
_MAX_REVIEW_AGE = 24 * 60 * 60


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest_ok(value):
    return isinstance(value, str) and bool(_DIGEST.fullmatch(value))


def timestamp(value):
    require(isinstance(value, str) and bool(re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", value)), "UTC review timestamp required")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def validate_inputs(inputs):
    require(isinstance(inputs, dict) and set(inputs) == _INPUTS,
            "incomplete runtime family identity")
    require(isinstance(inputs["family"], str) and inputs["family"] in _FAMILIES,
            "unknown TLS family")
    require(isinstance(inputs["platform"], str) and bool(re.fullmatch(
        r"linux/(?:amd64|arm64)", inputs["platform"])), "unsupported platform identity")
    require(isinstance(inputs["os_suite"], str) and bool(re.fullmatch(
        r"[a-z0-9][a-z0-9._-]{0,39}:[a-z0-9][a-z0-9._-]{0,39}", inputs["os_suite"])), "missing reviewed OS suite")
    bases = inputs["base_digests"]
    require(isinstance(bases, dict) and 0 < len(bases) <= 16 and all(
        isinstance(name, str) and bool(re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}", name))
        and isinstance(value, str) and _IMAGE.fullmatch(value)
        for name, value in bases.items()), "exact platform base digest map required")
    for name in ("security_sources_sha256", "runtime_inputs_sha256",
                 "policy_sha256", "advisory_sha256"):
        require(digest_ok(inputs[name]), "missing " + name)


def validate_target(target):
    if target is None:
        return
    require(isinstance(target, dict) and set(target) == {"image_id", "installed_state_sha256"}
            and isinstance(target["image_id"], str) and _IMAGE.fullmatch(target["image_id"])
            and digest_ok(target["installed_state_sha256"]), "incomplete installed runtime identity")


def reuse_decision(receipt, current, *, now=None):
    """Return the scope of reusable evidence, not deployment admission.

    A changed family input needs a new cheap preflight. A different final
    image/effective runtime needs its own installed readback, even if the
    preflight is reusable. Ordinary app source is intentionally not an input.
    """
    now = now or datetime.now(timezone.utc)
    require(isinstance(receipt, dict) and set(receipt) == {
        "schema", "scope", "inputs", "qualified_at", "preflight_evidence_sha256", "final"
    } and type(receipt["schema"]) is int and receipt["schema"] == 1,
        "unknown qualification receipt")
    require(isinstance(current, dict) and set(current) == {
        "schema", "inputs", "reviewed_at", "target"
    } and type(current["schema"]) is int and current["schema"] == 1,
        "unknown current runtime input schema")
    require(receipt["scope"] in ("runtime-family", "exact-image"),
            "unknown qualification reuse scope")
    validate_inputs(receipt["inputs"])
    validate_inputs(current["inputs"])
    require(digest_ok(receipt["preflight_evidence_sha256"]),
            "accepted preflight evidence required")
    qualified = timestamp(receipt["qualified_at"])
    reviewed = timestamp(current["reviewed_at"])
    require(qualified <= now and reviewed <= now and
            (now - reviewed).total_seconds() <= _MAX_REVIEW_AGE,
            "advisory/applicability review missing, stale or future")
    final = receipt["final"]
    if final is not None:
        require(isinstance(final, dict) and set(final) == {"target", "readback_evidence_sha256"}
                and final["target"] is not None and digest_ok(final["readback_evidence_sha256"]),
                "missing accepted final-image readback evidence")
        validate_target(final["target"])
    require(receipt["scope"] != "exact-image" or final is not None,
            "exact-image qualification needs accepted final readback")
    validate_target(current["target"])
    changed = sorted(key for key in _INPUTS if receipt["inputs"][key] != current["inputs"][key])
    if changed:
        return {"decision": "REQUALIFY_PREFLIGHT", "changed": changed}
    if final is not None and current["target"] == final["target"]:
        return {"decision": "REUSE_FINAL", "changed": []}
    if receipt["scope"] == "exact-image":
        return {"decision": "REQUALIFY_PREFLIGHT", "changed": ["target"]}
    return {"decision": "REUSE_PREFLIGHT", "changed": [],
            "final_readback_required": True}


def read_review_file(path):
    # Receipts stay in the existing private owner evidence area. Reject
    # symlinks, nonregular files, oversized and ambiguous JSON.
    p = Path(path)
    require(p.resolve() == p.absolute(), "unsafe qualification input path")
    with os.fdopen(os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        info = os.fstat(f.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
                and not info.st_mode & 0o022 and info.st_size <= 1024 * 1024,
                "unsafe qualification input file")
        raw = f.read(1024 * 1024 + 1)
    require(len(raw) <= 1024 * 1024, "oversized qualification input")
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, "duplicate qualification JSON key")
            result[key] = value
        return result
    return raw, json.loads(raw, object_pairs_hook=unique)


def reuse_main(argv):
    parser = argparse.ArgumentParser(description="Check reuse of a reviewed TLS family qualification")
    parser.add_argument("--receipt", required=True)
    parser.add_argument("--receipt-sha256", required=True, help="trusted digest from the owning plan")
    parser.add_argument("--current", required=True, help="fresh reviewed current family input JSON")
    args = parser.parse_args(argv)
    try:
        raw, receipt = read_review_file(args.receipt)
        require(digest_ok(args.receipt_sha256) and hashlib.sha256(raw).hexdigest() == args.receipt_sha256,
                "qualification receipt differs from reviewed digest")
        _, current = read_review_file(args.current)
        result = reuse_decision(receipt, current)
    except (ValueError, OSError, TypeError, OverflowError, UnicodeError) as exc:
        print(json.dumps({"decision": "HOLD_UNKNOWN", "reason": str(exc)[:180]}))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 1 if result["decision"] == "REQUALIFY_PREFLIGHT" else 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "reuse":
        return reuse_main(argv[1:])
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
