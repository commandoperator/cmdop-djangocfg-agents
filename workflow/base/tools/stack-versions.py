#!/usr/bin/env python3
"""Read-only fleet report: Python dependency versions running in containers vs each project's lock vs the baseline.

Practice rule "The environment equals the lock" / "Version baseline" (@rules/django/djangocfg/
working-with-the-framework.md). For every running container that has a Python interpreter it shows the versions
it actually runs (django-cfg, pydantic, pydantic-settings, Django, Python), the versions in its project's uv.lock,
and the baseline, and flags:

  below-baseline   a package older than the baseline
  lock-mismatch    running != lock (the image was not built from the lock, or the lock moved without a rebuild)
  bad-pair         a pair known to break (pydantic >= 2.14 with pydantic-settings < 2.15)
  no-project       no compose project, a one-off `compose run` container, or no working dir (nobody owns it)
  unhealthy        Docker health check says unhealthy
  lock-unknown     no uv.lock found for the project, or more than one candidate (pass --lock PROJECT=PATH)

  stack-versions [--json] [--baseline FILE] [--map FILE ...] [--lock KEY=PATH ...] [--project NAME ...]

Which lock belongs to a container: an explicit entry first (`--lock` / `--map`, key `project/service` before
`project`; a map file is JSON {key: lock_path}, kept by the host operator outside the public practice), else the
uv.lock files near the compose working dir; with several, the one whose directory names the service
(`media-worker` -> `media_worker/uv.lock`, `fastapi-server` -> `fastapi/uv.lock`); still several or none: lock-unknown.

No mutations: `docker ps`, `docker inspect` and `docker exec <c> python -c <read versions>` only; no shell in the
container. Exit 0 nothing flagged, 1 something flagged, 2 nothing flagged but discovery incomplete.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import tomllib

PACKAGES = ("django-cfg", "pydantic", "pydantic-settings", "django")
BASELINE = {"django-cfg": ">=2.4.189", "pydantic": "==2.14.4", "pydantic-settings": "==2.16.4", "django": "==6.1.4",
            "python": ">=3.12"}
PROBE = (
    "import importlib.metadata as m, platform, json\n"
    "def g(n):\n"
    "    try:\n        return m.version(n)\n"
    "    except Exception:\n        return None\n"
    f"print(json.dumps({{n: g(n) for n in {PACKAGES!r}}} | {{'python': platform.python_version()}}))\n"
)
TIMEOUT = 20.0


def run(argv: list[str], timeout: float = TIMEOUT) -> tuple[int, str]:
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return 127, ""
    return p.returncode, p.stdout


def vtuple(v: str | None) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:4]) if v else ()


def satisfies(version: str | None, spec: str) -> bool:
    if not version:
        return True  # not installed: nothing to compare
    op, want = re.match(r"(>=|==)(.+)", spec).groups()
    have, need = vtuple(version), vtuple(want)
    if op == ">=":
        return have >= need
    return have[:len(need)] == need


def bad_pair(v: dict) -> bool:
    p, s = v.get("pydantic"), v.get("pydantic-settings")
    return bool(p and s and vtuple(p) >= (2, 14) and vtuple(s) < (2, 15))


def lock_versions(path: Path) -> dict:
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return {}
    out = {}
    for pkg in data.get("package", []):
        name = str(pkg.get("name", "")).lower()
        if name in PACKAGES and "version" in pkg:
            out[name] = pkg["version"]
    return out


def find_locks(working_dir: str, wants_cfg: bool) -> list[Path]:
    """uv.lock files near a compose working dir (the dir, its parent and grandparent, 4 levels down)."""
    if not working_dir:
        return []
    base = Path(working_dir)
    seen: list[Path] = []
    for root in (base, base.parent, base.parent.parent):
        if not root.is_dir():
            continue
        for path in sorted(root.glob("**/uv.lock")):
            parts = path.relative_to(root).parts
            if len(parts) > 5 or "node_modules" in parts or any(p.startswith(".") for p in parts[:-1]):
                continue
            versions = lock_versions(path)
            if (wants_cfg and "django-cfg" in versions) or (not wants_cfg and "pydantic" in versions):
                if path not in seen:
                    seen.append(path)
        if seen:
            break
    return seen


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "_", name.lower()).strip("_")


def pick_by_service(paths: list[Path], service: str, project: str) -> list[Path]:
    """Of several candidate locks, those whose directory names the service (whole name or one of its words)."""
    if len(paths) < 2 or not service:
        return paths
    whole = _norm(service)
    words = {w for w in whole.split("_") if w and w != _norm(project)}
    exact = [p for p in paths if _norm(p.parent.name) == whole]
    if exact:
        return exact
    return [p for p in paths if _norm(p.parent.name) in words] or paths


def containers(runner=run) -> tuple[list[dict], bool]:
    rc, out = runner(["docker", "ps", "-q", "--no-trunc"])
    if rc != 0:
        return [], False
    ids = out.split()
    if not ids:
        return [], True
    rc, out = runner(["docker", "inspect", *ids])
    if rc != 0:
        return [], False
    result = []
    for doc in json.loads(out or "[]"):
        labels = (doc.get("Config") or {}).get("Labels") or {}
        health = ((doc.get("State") or {}).get("Health") or {}).get("Status")
        result.append({
            "id": doc.get("Id", ""), "name": str(doc.get("Name", "")).lstrip("/"),
            "image": (doc.get("Config") or {}).get("Image", ""),
            "project": labels.get("com.docker.compose.project") or "",
            "service": labels.get("com.docker.compose.service") or "",
            "working_dir": labels.get("com.docker.compose.project.working_dir") or "",
            "oneoff": labels.get("com.docker.compose.oneoff") == "True",
            "health": health or "",
        })
    return result, True


def probe(container_id: str, runner=run) -> dict | None:
    rc, out = runner(["docker", "exec", container_id, "python", "-c", PROBE])
    if rc != 0:
        return None
    try:
        return json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return None


def report(baseline: dict, lock_overrides: dict, projects: set, runner=run, finder=find_locks) -> tuple[list[dict], bool]:
    found, complete = containers(runner)
    rows = []
    lock_cache: dict[str, tuple[str, dict]] = {}
    for c in sorted(found, key=lambda c: (c["project"], c["name"])):
        if projects and c["project"] not in projects:
            continue
        versions = probe(c["id"], runner)
        if versions is None or not any(versions.get(p) for p in PACKAGES):
            continue  # no Python, or no package we track
        flags = []
        if not c["project"] or c["oneoff"] or not c["working_dir"]:
            flags.append("no-project")
        if c["health"] == "unhealthy":
            flags.append("unhealthy")
        key = "|".join((c["project"], c["service"], c["working_dir"], "cfg" if versions.get("django-cfg") else "py"))
        if key not in lock_cache:
            explicit = lock_overrides.get(f"{c['project']}/{c['service']}") or lock_overrides.get(c["project"])
            if explicit:
                path = Path(explicit)
                lock_cache[key] = (str(path), lock_versions(path))
            else:
                paths = pick_by_service(finder(c["working_dir"], bool(versions.get("django-cfg"))),
                                        c["service"], c["project"])
                lock_cache[key] = (str(paths[0]), lock_versions(paths[0])) if len(paths) == 1 else (
                    f"{len(paths)} candidates" if paths else "", {})
        lock_path, locked = lock_cache[key]
        if not locked:
            flags.append("lock-unknown")
        for pkg, spec in baseline.items():
            if not satisfies(versions.get(pkg), spec):
                flags.append(f"below-baseline:{pkg}")
        for pkg in PACKAGES:
            if locked and versions.get(pkg) and locked.get(pkg) and versions[pkg] != locked[pkg]:
                flags.append(f"lock-mismatch:{pkg}")
        if bad_pair(versions) or bad_pair(locked):
            flags.append("bad-pair")
        rows.append({**{k: c[k] for k in ("name", "project", "service", "image")}, "running": versions,
                     "lock": locked, "lock_path": lock_path, "flags": flags})
    return rows, complete


def fmt(v: dict) -> str:
    return " ".join(f"{k.replace('django-cfg', 'cfg').replace('pydantic-settings', 'set').replace('pydantic', 'pyd')}="
                    f"{v.get(k) or '-'}" for k in (*PACKAGES, "python") if k in v or k in PACKAGES)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--baseline", help="JSON file {package: '>=x' | '==x'} replacing the built-in baseline")
    ap.add_argument("--map", action="append", default=[], metavar="FILE",
                    help="JSON {\"project\" or \"project/service\": lock_path}; repeatable")
    ap.add_argument("--lock", action="append", default=[], metavar="KEY=PATH", help="KEY is project or project/service")
    ap.add_argument("--project", action="append", default=[])
    args = ap.parse_args(argv)
    baseline = json.loads(Path(args.baseline).read_text()) if args.baseline else BASELINE
    overrides: dict[str, str] = {}
    for path in args.map:
        overrides.update({str(k): str(v) for k, v in json.loads(Path(path).read_text()).items()})
    overrides.update(item.split("=", 1) for item in args.lock)
    rows, complete = report(baseline, overrides, set(args.project))
    if args.json:
        print(json.dumps({"baseline": baseline, "complete": complete, "containers": rows}, indent=2))
    else:
        print("baseline: " + " ".join(f"{k}{v}" for k, v in baseline.items()))
        project = None
        for r in rows:
            if r["project"] != project:
                project = r["project"]
                lock = r["lock_path"] or "no lock found"
                print(f"\n[{project or 'NO PROJECT'}]  lock: {lock}" + (f"  ({fmt(r['lock'])})" if r["lock"] else ""))
            print(f"  {r['name']:<42} {fmt(r['running'])}  {' '.join(r['flags']) or 'ok'}")
        if not complete:
            print("\ndiscovery incomplete: docker ps/inspect failed")
    flagged = any(r["flags"] for r in rows)
    return 1 if flagged else (0 if complete else 2)


if __name__ == "__main__":
    sys.exit(main())
