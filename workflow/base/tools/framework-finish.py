"""Finish `make update`: offline code generation, the project's gates, the runtime check, one receipt.

The project declares what to run in `@workflow/custom/framework-finish.json` (FRAMEWORK_FINISH):

    {
      "codegen": [{"name": "api-client", "command": ["docker", "run", "--rm", "--network", "none", ...], "timeout": 900}],
      "gates":   [{"name": "typecheck", "command": ["make", "check"], "timeout": 1800}],
      "images":  ["example-dev-api:local"]
    }

Code generation must run offline: every codegen command is a `docker run` with `--network none` (or
`--network=none`); it gets `npm_config_verify_deps_before_run=false` and `pnpm_config_verify_deps_before_run=false`
so pnpm does not start an implicit install. Gates are the project's own commands. After them the runtime check
(`framework-images.py check`) must report MATCH. Without the file only the runtime check runs; that is printed.

The receipt has the shape of the build host's window receipts: start/end, var and data bytes (start, min, end),
phases [{name, rc, start, end}], images {ref: id}, plus the locked framework versions and the result.
Logs and the receipt go to `.cache/framework-update/<utc>/` (ignored); nothing else is written.
The dynamic import of framework-images.py has bytecode generation disabled
only for that import: linked immutable @agents/@workflow Practice source must
not acquire an untracked __pycache__ and fail the later practice-check gate.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys
import threading

FIELDS = {"codegen", "gates", "images"}
OFFLINE_ENV = {"npm_config_verify_deps_before_run": "false", "pnpm_config_verify_deps_before_run": "false"}
HERE = Path(__file__).resolve().parent


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def avail(path):
    try:
        s = os.statvfs(path)
        return s.f_bavail * s.f_frsize
    except OSError:
        return None


class Sampler:
    """Free bytes on /var and /data at start, minimum while running, end (None where the mount is absent)."""

    def __init__(self, mounts=("/var", "/data"), every=2.0):
        self.mounts, self.every = mounts, every
        self.start = {m: avail(m) for m in mounts}
        self.min = dict(self.start)
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)

    def take(self):
        for m in self.mounts:
            v = avail(m)
            if v is not None and (self.min[m] is None or v < self.min[m]):
                self.min[m] = v

    def _run(self):
        while not self.stop.wait(self.every):
            self.take()

    def summary(self, mount):
        self.take()
        return {"start": self.start[mount], "min": self.min[mount], "end": avail(mount)}


def steps(document):
    require(isinstance(document, dict) and set(document) <= FIELDS, "unexpected framework-finish fields")
    result = []
    for kind in ("codegen", "gates"):
        items = document.get(kind, [])
        require(isinstance(items, list), kind + " must be a list")
        for item in items:
            require(isinstance(item, dict) and set(item) <= {"name", "command", "timeout"}, "unexpected " + kind + " entry")
            name, command, timeout = item.get("name"), item.get("command"), item.get("timeout", 1800)
            require(isinstance(name, str) and name.replace("-", "").replace("_", "").isalnum(), kind + " entry needs a plain name")
            require(isinstance(command, list) and command and all(isinstance(x, str) and x for x in command), kind + " command must be an argv list")
            require(isinstance(timeout, int) and 1 <= timeout <= 7200, kind + " timeout must be 1..7200 seconds")
            if kind == "codegen":
                offline = any(command[i] == "--network" and i + 1 < len(command) and command[i + 1] == "none" for i in range(len(command))) \
                    or "--network=none" in command
                require(command[:2] == ["docker", "run"] and offline, "codegen must be a `docker run --network none` command (offline)")
            result.append((kind, name, command, timeout))
    require(len({n for _, n, _, _ in result}) == len(result), "duplicate phase name")
    images = document.get("images", [])
    require(isinstance(images, list) and all(isinstance(x, str) and x for x in images), "images must be a list of refs")
    return result, images


def locked_versions(root, py_dir, fe_dir):
    spec = importlib.util.spec_from_file_location("framework_images", HERE / "framework-images.py")
    module = importlib.util.module_from_spec(spec)
    # The tools file is often a symlink into the immutable managed
    # @agents Practice tree. Loading it as a module with ordinary Python
    # creates __pycache__/framework-images.*.pyc there and makes
    # practice-check reject a successful update as locally modified.
    # Suppress bytecode ONLY around this dynamic import; leave the
    # caller's interpreter and --python executable untouched.
    previous = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    python, npm = module.expected_pins(root, py_dir, fe_dir)
    versions = {name: version for _, name, version in sorted(npm)}
    if python:
        versions = {"django-cfg": python, **versions}
    return versions


def image_id(ref):
    try:
        return subprocess.check_output(["docker", "image", "inspect", "--format", "{{.Id}}", ref],
                                       text=True, stderr=subprocess.DEVNULL, timeout=30).strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def run_phase(name, command, timeout, cwd, out, env):
    phase = {"name": name, "start": utc()}
    with open(out / f"{name}.log", "w") as log:
        try:
            rc = subprocess.run(command, cwd=cwd, stdout=log, stderr=subprocess.STDOUT, env=env, timeout=timeout).returncode
        except subprocess.TimeoutExpired:
            rc = 124
        except OSError as exc:
            log.write(type(exc).__name__ + "\n")
            rc = 127
    phase.update(rc=rc, end=utc())
    return phase


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--config", required=True, help="framework-finish.json; a missing file means: runtime check only")
    p.add_argument("--runtime-config", required=True, help="FRAMEWORK_RUNTIME, for the closing runtime check (or none)")
    p.add_argument("--project", default=".")
    p.add_argument("--py-dir", default=".")
    p.add_argument("--fe-dir", default=".")
    p.add_argument("--python", default=sys.executable)
    p.add_argument("--out", help="receipt directory (default .cache/framework-update/<utc>)")
    a = p.parse_args(argv)
    root = Path(a.project).resolve()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = Path(a.out) if a.out else root / ".cache" / "framework-update" / stamp
    out.mkdir(parents=True, exist_ok=True)
    rec = {"tool": "framework-finish", "project": str(root), "start": utc(), "phases": [], "images": {},
           "versions": {}, "runtime": None, "result": None}
    sampler = Sampler()
    sampler.thread.start()
    rc = 0
    try:
        path = root / a.config
        if path.is_file():
            phases, images = steps(json.loads(path.read_text()))
        else:
            phases, images = [], []
            print("framework: no " + a.config + ": no codegen or gates declared, runtime check only")
        rec["versions"] = locked_versions(root, a.py_dir, a.fe_dir)
        for kind, name, command, timeout in phases:
            env = {**os.environ, **(OFFLINE_ENV if kind == "codegen" else {})}
            print(f"framework: {kind} {name}", flush=True)
            phase = run_phase(name, command, timeout, root, out, env)
            phase["kind"] = kind
            rec["phases"].append(phase)
            if phase["rc"] != 0:
                rec["result"] = f"FAILED {kind} {name} rc={phase['rc']} (log {out / (name + '.log')})"
                rc = 1
                break
        if rc == 0 and a.runtime_config != "none":
            phase = run_phase("runtime-check", [a.python, str(HERE / "framework-images.py"), "check", "--config", a.runtime_config,
                                                "--project", str(root), "--py-dir", a.py_dir, "--fe-dir", a.fe_dir],
                              300, root, out, dict(os.environ))
            phase["kind"] = "check"
            rec["phases"].append(phase)
            try:
                rec["runtime"] = json.loads((out / "runtime-check.log").read_text()).get("status")
            except (OSError, ValueError, AttributeError):
                rec["runtime"] = "UNKNOWN"
            if rec["runtime"] != "MATCH":
                rec["result"] = f"RUNTIME {rec['runtime']} (log {out / 'runtime-check.log'})"
                rc = 1
        for ref in images:
            rec["images"][ref] = image_id(ref)
    except (ValueError, OSError) as exc:
        rec["result"] = "CONFIG " + (str(exc) if isinstance(exc, ValueError) else type(exc).__name__)
        rc = 1
    finally:
        sampler.stop.set()
        sampler.thread.join(timeout=5)
    rec["var"], rec["data"] = sampler.summary("/var"), sampler.summary("/data")
    rec["end"] = utc()
    rec["result"] = rec["result"] or "OK"
    receipt = out / "receipt.json"
    receipt.write_text(json.dumps(rec, indent=2) + "\n")
    print(json.dumps({"result": rec["result"], "receipt": str(receipt), "runtime": rec["runtime"], "var": rec["var"]}))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
