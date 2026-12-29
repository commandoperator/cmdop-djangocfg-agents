#!/usr/bin/env python3
"""Which protective headers a live page sends: page-headers.py URL... [--json] [--frames]

Reads each page once, as a browser does (GET, redirects followed), and names what is missing. A config can look right and send nothing: a proxy
drops a header, or a project's own `headers()` took the place of the shared ones. So this looks at the answer and not at the code.

Missing or useless, each a finding: `X-Content-Type-Options: nosniff`, `Referrer-Policy`, who may frame the page (`X-Frame-Options`, or
`frame-ancestors` in an enforced policy), `Strict-Transport-Security` on https. `--frames`: this page is meant to be framed anywhere, say nothing
about it. A `Content-Security-Policy` that is absent or only watched is a note and no finding: it is switched on by hand, after a look at the pages.
Exit code 1 for a finding, 2 when a page could not be read.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request


def look(url: str, headers: dict[str, str], *, frames: bool = False) -> tuple[list[str], list[str]]:
    """``(findings, notes)`` for one answer; ``headers`` with names in lower case."""
    missing, notes = [], []
    policy = headers.get("content-security-policy", "")
    if headers.get("x-content-type-options", "").strip().lower() != "nosniff":
        missing.append("X-Content-Type-Options: nosniff")
    if not headers.get("referrer-policy", "").strip():
        missing.append("Referrer-Policy")
    framed = headers.get("x-frame-options", "").strip().lower() in ("deny", "sameorigin") or re.search(r"(?:^|[;,])\s*frame-ancestors\s", policy)
    if not framed and not frames:
        missing.append("X-Frame-Options (or frame-ancestors)")
    if urllib.parse.urlsplit(url).scheme == "https":
        age = re.search(r"max-age\s*=\s*\"?(\d+)", headers.get("strict-transport-security", ""), re.I)
        if not age or int(age.group(1)) == 0:
            missing.append("Strict-Transport-Security")
        elif int(age.group(1)) < 30 * 86_400:
            notes.append(f"Strict-Transport-Security lasts {int(age.group(1)) // 3600} h: raise it once the site has run on it")
    if not policy:
        notes.append("Content-Security-Policy is only watched" if headers.get("content-security-policy-report-only") else "no Content-Security-Policy")
    elif "default-src" not in policy and "script-src" not in policy:
        notes.append("Content-Security-Policy says nothing about scripts")
    return missing, notes


def fetch(url: str, timeout: float) -> tuple[str, dict[str, str]]:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (page-headers)", "Accept": "text/html"})
    try:
        answer = urllib.request.urlopen(request, timeout=timeout)  # noqa: S310 - http(s) only, checked in main
    except urllib.error.HTTPError as error:
        if error.code >= 500 or error.code in (401, 403, 429):
            raise  # an error page or a gate of the edge, not the site
        answer = error
    with answer:
        found: dict[str, str] = {}
        for name, value in answer.headers.items():
            found[name.lower()] = f"{found[name.lower()]}, {value}" if name.lower() in found else value
        return answer.geturl(), found


def main(argv: list[str] | None = None, read=fetch) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("url", nargs="+")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--frames", action="store_true", help="the page is meant to be framed anywhere")
    parser.add_argument("--timeout", type=float, default=15.0)
    given = parser.parse_args(argv)
    rows, code = [], 0
    for url in given.url:
        if not re.match(r"https?://[^/@]+(?:/|$|\?)", url):
            parser.error(f"not an http(s) address without credentials: {url}")
        try:
            at, headers = read(url, given.timeout)
        except Exception as error:  # noqa: BLE001 - DNS, TLS, timeout, a gate: nothing was verified
            rows.append({"url": url, "error": f"{type(error).__name__} {getattr(error, 'code', '')}".strip()})
            code = 2
            continue
        missing, notes = look(at, headers, frames=given.frames)
        rows.append({"url": at, "missing": missing, "notes": notes})
        if missing and code == 0:
            code = 1
    if given.json:
        print(json.dumps(rows, indent=1))
        return code
    for row in rows:
        if "error" in row:
            print(f"? {row['url']}: not read ({row['error']})")
            continue
        print(f"{'✗' if row['missing'] else '✓'} {row['url']}" + (f": missing {', '.join(row['missing'])}" if row["missing"] else ""))
        for note in row["notes"]:
            print(f"  note: {note}")
    return code


if __name__ == "__main__":
    sys.exit(main())
