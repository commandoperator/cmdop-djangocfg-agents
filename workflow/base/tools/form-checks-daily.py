#!/usr/bin/env python3
"""The browser half of the form checks of many sites, once a day on one host: form-checks-daily.py sites.json [--only NAME] [--look]

    {"browser": ["docker", "run", "--rm", "-i", ...,  "form-check-browser"],
     "sites": [{"name": "example", "server": ["docker", "exec", "-i", "example-django", "python", "manage.py"], "form": "contact", "page": "https://example.com/contact",
                "steps": [{"fill": "Name", "value": "Form check"}, {"click": "Send"}], "says": "Thank you", "only": ["cdn.example.com"]}]}

`browser` runs `form-check-browser.mjs --pipe`. It starts and says so before a run is opened on the site. It has no secret, no Docker socket and no way to a site's server: it gets one page, says which bytes the page
wants to send, and gets a signature for exactly these. This script, on the host, does the `docker exec`, only for the names in the file. `{name}` in a word of
`browser` becomes a name of our own, so that a browser that hangs can be removed.

`--look` sends nothing and opens no run on any site: the browser walks the steps on the `page` of the entry up to the last button. After a change of the list,
and for a site that is about to change its form. Exit code 1 when a step is not there.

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
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

BROWSER_SECONDS = 150
END_SECONDS = 45 * 60  # `end` waits for the ways of the lead, `FormCheck.wait_minutes`
SITES = 20  # at worst 20 browsers of four minutes and then one `end`: about two hours, the time that the unit has
LOOK_SECONDS = 10  # a person waits less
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


@contextmanager
def browser_started(browser: list[str]) -> Iterator[tuple[subprocess.Popen, Callable[[], str]]]:
    """A browser that runs and has said so. Before a run is opened on any site: what is broken here must not make a form red there."""
    name = f"form-check-{os.getpid()}"
    errors: list[bytes] = []
    try:
        child = subprocess.Popen([word.replace("{name}", name) for word in browser], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as exc:
        raise NoAnswer(f"the browser did not start: {type(exc).__name__}") from exc
    reader = threading.Thread(target=lambda: errors.append(child.stderr.read()[-2000:]), daemon=True)
    late = threading.Timer(BROWSER_SECONDS, child.kill)

    def last_word() -> str:
        reader.join(5)
        return (b"".join(errors).decode(errors="replace").strip().splitlines() or ["no word"])[-1][:200]

    try:
        reader.start(), late.start()
        if child.stdout.readline(1024).strip() != b'{"ready":true}':
            child.kill()
            raise NoAnswer(f"the browser did not start: {last_word()}")
        yield child, last_word
    finally:
        late.cancel()
        child.kill()
        child.wait()
        reader.join(5)
        for stream in (child.stdin, child.stdout, child.stderr):
            try:
                stream.close()
            except OSError:
                pass  # the browser is gone with a word still under way
        if browser[0] == "docker":  # killing the client leaves the container
            subprocess.run(["docker", "rm", "-f", name], capture_output=True, check=False)


def look(child: subprocess.Popen, last_word: Callable[[], str], site: dict, run: dict) -> tuple[str, bool]:
    """What the browser saw go wrong, and whether it worked to the end."""
    try:
        problem = _talk(child, site, run)
    except (OSError, ValueError) as exc:
        return f"the browser did not finish: {type(exc).__name__}", False
    if problem is None:
        child.kill()
        return f"the browser did not finish: {last_word()}", False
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
    with browser_started(browser) as (child, last_word):
        run = ask(site, "begin", site["form"])
        if run["state"] != "open":
            return pool.submit(lambda: (f"RED | {run['reason']}", True))
        problem, worked = look(child, last_word, site, run)
    # At once and not after the other sites: a run whose page is not finished in time counts as cut off.
    return pool.submit(finish, site, run["run"], problem, worked)


def rehearse(site: dict, browser: list[str]) -> tuple[str, bool]:
    """Is every step of this entry on the page? The site's server is not asked, so nothing there turns red."""
    if not site.get("page"):
        return "NOT LOOKED AT | the entry names no `page`", False
    task = {"page": site["page"], "look": True, **{key: site[key] for key in TASK if key in site}, "seconds": min(site.get("seconds", LOOK_SECONDS), LOOK_SECONDS)}
    with browser_started(browser) as (child, last_word):
        child.stdin.write(json.dumps(task).encode() + b"\n")
        child.stdin.flush()
        line = child.stdout.readline(2 * BODY_LIMIT)
        word = json.loads(line) if line else {}
        if "problem" not in word:  # a signature is asked for: an older browser that does not know a look, and it gets none
            child.kill()
            return f"NOT LOOKED AT | {last_word() if not line else 'the browser in the image is older than this script'}", False
    return (f"A STEP IS MISSING | {word['problem']}", False) if word["problem"] else ("every step is there; nothing was sent", True)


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
    if "--look" in argv:
        for site in sites:
            try:
                said, there = rehearse(site, task["browser"])
            except Exception as exc:  # noqa: BLE001 - one site must not stop the next
                said, there = f"NOT LOOKED AT | {type(exc).__name__}: {exc}", False
            print(f"{site['name']} {site['form']} (page): {said}", flush=True)
            code |= not there
        return code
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
