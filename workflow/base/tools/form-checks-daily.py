#!/usr/bin/env python3
"""The browser half of the form checks of many sites, once a day on one host: form-checks-daily.py sites.json [--only NAME]

    {"browser": ["docker", "run", "--rm", "-i", ...,  "form-check-browser"],
     "sites": [{"name": "example", "server": ["docker", "exec", "-i", "example-django", "python", "manage.py"], "form": "contact",
                "steps": [{"fill": "Name", "value": "Form check"}, {"click": "Send"}], "says": "Thank you", "only": ["cdn.example.com"]}]}

`browser` runs `form-check-browser.mjs --pipe`. It has no secret, no Docker socket and no way to a site's server: it gets one page, says which bytes the page
wants to send, and gets a signature for exactly these. This script, on the host, does the `docker exec`, only for the names in the file. `{name}` in a word of
`browser` becomes a name of our own, so that a browser that hangs can be removed.

The browser is one at a time; the waiting for the ways of a lead goes on beside the next site.

A red form is the site's news: its own monitor tells it. Exit code 1 means that this job did not work: a site did not answer, or the browser did not start.
"""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import sys
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

BROWSER_SECONDS = 150
END_SECONDS = 45 * 60  # `end` waits for the ways of the lead, `FormCheck.wait_minutes`
SITES = 20  # at worst 20 browsers of four minutes and then one `end`: about two hours, the time that the unit has
SIGNATURES = 3  # a page may try again; more is no visitor
BODY_LIMIT = 256 * 1024
TASK = ("steps", "says", "block", "only", "seconds")


class NoAnswer(Exception):
    pass


def ask(site: dict, *words: str, body: bytes = b"", timeout: int = 60) -> dict:
    """`manage.py form_check_browser ...` of this site: its last line of JSON."""
    try:
        done = subprocess.run([*site["server"], "form_check_browser", *words], input=body, capture_output=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise NoAnswer(f"the server did not answer: {type(exc).__name__}") from exc
    for line in reversed(done.stdout.decode(errors="replace").splitlines()):
        if line.startswith("{"):
            return json.loads(line)
    raise NoAnswer("the server did not answer: " + (done.stderr.decode(errors="replace").strip().splitlines() or ["no output"])[-1][:200])


def look(site: dict, run: dict, browser: list[str]) -> tuple[str, bool]:
    """What the browser saw go wrong, and whether it worked at all."""
    name = f"form-check-{os.getpid()}"
    try:
        with subprocess.Popen([word.replace("{name}", name) for word in browser], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
            errors: list[bytes] = []
            reader = threading.Thread(target=lambda: errors.append(child.stderr.read()[-2000:]), daemon=True)
            reader.start()
            late = threading.Timer(BROWSER_SECONDS, child.kill)
            late.start()
            try:
                problem = _talk(child, site, run)
            finally:
                late.cancel()
                child.kill()
    except (OSError, ValueError) as exc:
        return f"the browser did not run: {type(exc).__name__}", False
    finally:
        if browser[0] == "docker":  # killing the client leaves the container
            subprocess.run(["docker", "rm", "-f", name], capture_output=True, check=False)
    if problem is None:
        reader.join(5)
        last = (b"".join(errors).decode(errors="replace").strip().splitlines() or ["no word"])[-1]
        return f"the browser did not finish: {last[:200]}", False
    return problem, True


def _talk(child: subprocess.Popen, site: dict, run: dict) -> str | None:
    def say(word: dict) -> None:
        child.stdin.write(json.dumps(word).encode() + b"\n")
        child.stdin.flush()

    say({"page": run["page"], "url": run["url"], **{key: site[key] for key in TASK if key in site}})
    signed = 0
    while line := child.stdout.readline(2 * BODY_LIMIT):
        word = json.loads(line)
        if "problem" in word:
            return str(word["problem"])[:280]
        body = base64.b64decode(word["sign"], validate=True)
        signed += 1
        if signed > SIGNATURES or len(body) > BODY_LIMIT:
            say({"error": "no more signatures"})
            continue
        try:
            say({"headers": ask(site, "sign", run["run"], body=body)})
        except NoAnswer as exc:
            say({"error": str(exc)})
    return None


def check(site: dict, browser: list[str], pool: ThreadPoolExecutor) -> Future:
    """Begins and looks now; the result of `end` comes when the ways of the lead have spoken."""
    run = ask(site, "begin", site["form"])
    if run["state"] != "open":
        return pool.submit(lambda: (f"RED | {run['reason']}", True))
    problem, worked = look(site, run, browser)
    # At once and not after the other sites: a run whose page is not finished in time counts as cut off.
    return pool.submit(finish, site, run["run"], problem, worked)


def finish(site: dict, run: str, problem: str, worked: bool) -> tuple[str, bool]:
    end = ask(site, "end", run, *([f"--problem={problem}"] if problem else []), timeout=END_SECONDS)
    return f"{end['state'].upper().replace('_', ' ')}{' | ' + end['reason'] if end['reason'] else ''}", worked


def read(path: str) -> dict:
    task = json.loads(Path(path).read_text())
    names = [site["name"] for site in task["sites"]]
    if len(set(names)) != len(names):
        raise SystemExit("two sites have one name")
    if len(names) > SITES:
        raise SystemExit(f"{len(names)} sites do not fit into one run ({SITES}): make a second list with a time of its own")
    for site in task["sites"]:
        if not isinstance(site["server"], list) or not re.fullmatch(r"[a-z][a-z0-9_-]*", site["form"]) or not site["steps"]:
            raise SystemExit(f"{site['name']}: `server` is a list of words, `form` a name, `steps` are not empty")
    return task


def main(argv: list[str]) -> int:
    only = argv[argv.index("--only") + 1] if "--only" in argv else None
    if not argv or argv[0].startswith("--"):
        print(__doc__.splitlines()[0], file=sys.stderr)
        return 1
    task, code = read(argv[0]), 0
    sites = [site for site in task["sites"] if only in (None, site["name"])]
    if only and not sites:
        print(f"no site {only!r}", file=sys.stderr)
        return 1
    under_way: list[tuple[dict, Future | Exception]] = []
    with ThreadPoolExecutor(SITES) as pool:
        for site in sites:
            try:
                under_way.append((site, check(site, task["browser"], pool)))
            except Exception as exc:  # noqa: BLE001 - one site must not stop the next
                under_way.append((site, exc))
        for site, result in under_way:
            try:
                if isinstance(result, Exception):
                    raise result
                said, worked = result.result()
            except NoAnswer as exc:
                said, worked = f"NOT CHECKED | {exc}", False
            except Exception as exc:  # noqa: BLE001
                said, worked = f"NOT CHECKED | {type(exc).__name__}: {exc}", False
            print(f"{site['name']} {site['form']} (page): {said}", flush=True)
            code |= not worked
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
