#!/usr/bin/env python3
"""Wait until URLs are routed to the application after a container recreate (stages.md item 8).

After a recreate the edge (Traefik) answers for a few seconds with its own 404 or a 502/503/504 before the router
picks up the new container. A one-shot probe in that gap reads as a broken release. This tool waits that gap out and
nothing else:

- retries only on the edge signature (text/plain body "404 page not found"), 502/503/504, or a connection error;
- fails fast on any application answer it was not told to accept (an application 404/500 is a real failure);
- passes when every URL got N consecutive accepted answers; fails when the deadline runs out.

Redirects are not followed (a 302 to a login page is an application answer). Prints one JSON document with the
samples for the receipt. Stdlib only.

Usage: wait-routed.py URL [URL ...] [--deadline 90] [--passes 3] [--interval 1] [--expect 200,301,302]
Exit: 0 routed, 1 application answered with an unexpected status, 2 deadline or usage error.
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.request

EDGE_BODY = b"404 page not found"
GAP_STATUSES = {502, 503, 504}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def probe(url, timeout):
    """One request: (status or None, content-type, first bytes of the body, error text or None)."""
    req = urllib.request.Request(url, headers={"User-Agent": "wait-routed"})
    try:
        with _OPENER.open(req, timeout=timeout) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read(64), None
    except urllib.error.HTTPError as e:
        try:
            body = e.read(64)
        except Exception:  # noqa: BLE001
            body = b""
        return e.code, e.headers.get("Content-Type", "") if e.headers else "", body, None
    except Exception as e:  # noqa: BLE001 - connection refused, reset, timeout, DNS: all are the gap
        return None, "", b"", f"{type(e).__name__}: {e}"[:200]


def classify(status, ctype, body, error, expect):
    """'pass', 'gap' (retry) or 'fail' (an application answer we do not accept)."""
    if error is not None or status in GAP_STATUSES:
        return "gap"
    if status == 404 and ctype.split(";")[0].strip() == "text/plain" and body.strip() == EDGE_BODY:
        return "gap"
    if status in expect if expect else status < 400:
        return "pass"
    return "fail"


def main(argv=None, probe_fn=probe, clock=time.monotonic, sleep=time.sleep):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("urls", nargs="+")
    ap.add_argument("--deadline", type=float, default=90)
    ap.add_argument("--passes", type=int, default=3)
    ap.add_argument("--interval", type=float, default=1.0)
    ap.add_argument("--timeout", type=float, default=5.0)
    ap.add_argument("--expect", default="", help="accepted statuses, comma separated (default: any below 400)")
    a = ap.parse_args(argv)
    if a.passes < 1 or a.deadline <= 0:
        ap.error("--passes >= 1 and --deadline > 0")
    expect = {int(x) for x in a.expect.split(",") if x.strip()}
    start = clock()
    streak = {u: 0 for u in a.urls}
    samples = []
    result = "deadline"
    while True:
        for u in a.urls:
            if streak[u] >= a.passes:
                continue
            status, ctype, body, error = probe_fn(u, a.timeout)
            verdict = classify(status, ctype, body, error, expect)
            samples.append({"t": round(clock() - start, 2), "url": u, "status": status, "verdict": verdict,
                            **({"error": error} if error else {})})
            if verdict == "fail":
                result = "fail"
                break
            streak[u] = streak[u] + 1 if verdict == "pass" else 0
        if result == "fail":
            break
        if all(n >= a.passes for n in streak.values()):
            result = "routed"
            break
        if clock() - start >= a.deadline:
            break
        sleep(a.interval)
    print(json.dumps({"tool": "wait-routed", "result": result, "elapsed_s": round(clock() - start, 2),
                      "passes": a.passes, "deadline_s": a.deadline, "samples": samples}, indent=1))
    return {"routed": 0, "fail": 1, "deadline": 2}[result]


if __name__ == "__main__":
    sys.exit(main())
