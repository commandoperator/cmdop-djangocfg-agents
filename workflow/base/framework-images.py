"""Rebuild an explicitly owned development Compose target and prove installed pins.

No inferred production target, volume deletion, or Docker socket in a container.
The project supplies the service mapping; dependency refresh services run their
frozen install commands against the same volumes as the restarted applications.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import tomllib

STABLE = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
PIN = re.compile(r"[~^]?([0-9]+\.[0-9]+\.[0-9]+)")
NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]*")
GROUPS = ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_json(path):
    return json.loads(path.read_text())


def expected_pins(root, py_dir, fe_dir, *, check_lock=True):
    python = None
    if py_dir:
        path = root / py_dir / "uv.lock"
        require(path.is_file(), "configured uv.lock missing")
        versions = {p["version"] for p in tomllib.loads(path.read_text())["package"] if p["name"] == "django-cfg"}
        require(len(versions) <= 1, "ambiguous Python framework pin")
        python = next(iter(versions), None)
        require(python is None or STABLE.fullmatch(python), "invalid Python framework pin")
    npm = []
    if fe_dir:
        frontend = root / fe_dir
        require((frontend / "package.json").is_file(), "configured frontend manifest missing")
        paths = [frontend / "package.json"]
        for group in ("apps", "packages", "widgets"):
            paths.extend(sorted((frontend / group).glob("*/package.json")))
        for path in paths:
            if any(part.startswith((".", "@")) for part in path.relative_to(frontend).parts):
                continue
            doc = read_json(path)
            for section in GROUPS:
                for name, spec in doc.get(section, {}).items():
                    if not name.startswith("@djangocfg/") or spec.startswith("workspace:"):
                        continue
                    match = PIN.fullmatch(spec)
                    require(match, "non-numeric framework pin: " + name)
                    npm.append((path.relative_to(frontend).as_posix(), name, match[1]))
        if npm and check_lock:
            lock = (frontend / "pnpm-lock.yaml").read_text()
            # pnpm 12 may prepend a package-manager lock document. Inspect
            # all top-level packages sections, excluding snapshots/importers.
            entries = []
            in_packages = False
            for line in lock.splitlines():
                if re.fullmatch(r"packages:[ \t]*", line):
                    in_packages = True
                    continue
                if re.match(r"^[^ \t#]", line):
                    in_packages = False
                if in_packages:
                    match = re.fullmatch(r"""  ['"]?(@djangocfg/[a-z0-9-]+)@([0-9]+\.[0-9]+\.[0-9]+)['"]?:[ \t]*""", line)
                    if match:
                        entries.append(match.groups())
            for _, name, version in npm:
                require({v for n, v in entries if n == name} == {version}, "pnpm lock is not aligned: " + name)
    return python, sorted(set(npm))


def strings(values, label, *, nonempty=True):
    require(isinstance(values, list) and (values or not nonempty)
            and all(isinstance(x, str) and x and "\x00" not in x for x in values), "invalid " + label)
    return values


def names(values, label, *, nonempty=True):
    values = strings(values, label, nonempty=nonempty)
    require(all(NAME.fullmatch(x) for x in values) and len(set(values)) == len(values), "invalid " + label)
    return values


def dependency_mounts(service):
    return {v["source"]: not v.get("read_only", False)
            for v in service.get("volumes", []) if v.get("type") == "volume" and v.get("source")
            and (v.get("target") == "/opt/venv" or v.get("target", "").endswith("/node_modules"))}


def validate(mapping, config, running, python, npm):
    require(set(mapping) == {"compose", "build", "restart", "refresh", "verify"}, "unexpected runtime mapping fields")
    compose = strings(mapping["compose"], "compose argv")
    require(compose[:2] == ["docker", "compose"], "compose must start with docker compose")
    # Only project/file/profile selection options, not a subcommand or remote context.
    options = {"-p", "--project-name", "-f", "--file", "--env-file", "--profile", "--project-directory"}
    require(len(compose[2:]) % 2 == 0 and all(x in options for x in compose[2::2]), "compose argv must contain selection options only")
    project_names = [v for k, v in zip(compose[2::2], compose[3::2]) if k in {"-p", "--project-name"}]
    require(len(project_names) == 1 and NAME.fullmatch(project_names[0]), "select one explicit development Compose project")
    require(config.get("name") == project_names[0], "Compose project name differs from explicit selection")
    build = names(mapping["build"], "build services")
    restart = names(mapping["restart"], "restart services")
    services = config["services"]
    require(set(build) <= set(restart) <= services.keys(), "build/restart names must be configured application services")
    require(all(services[n].get("build") for n in build), "every build service needs a Compose build recipe")
    images = {services[n].get("image") for n in build} - {None}
    require(all(n in build or services[n].get("image") in images for n in restart),
            "each restarted app must use an explicitly rebuilt image")
    refresh = mapping["refresh"]
    require(isinstance(refresh, list), "invalid refresh services")
    refreshed = set()
    for item in refresh:
        require(isinstance(item, dict) and set(item) <= {"service", "command"} and "service" in item, "invalid refresh service")
        name = item["service"]
        require(name in services and name not in restart and name not in running and name not in refreshed, "refresh must be a dedicated non-running dependency service")
        strings(item.get("command", []), "refresh command", nonempty=False)
        refreshed.add(name)
    needed = set().union(*(dependency_mounts(services[n]) for n in restart))
    for volume in needed:
        info = config.get("volumes", {}).get(volume, {})
        require(not info.get("external") and info.get("name", project_names[0] + "_" + volume) == project_names[0] + "_" + volume,
                "dependency volume must be owned by the selected Compose project: " + volume)
    writable = {v for n in refreshed for v, rw in dependency_mounts(services[n]).items() if rw}
    require(needed <= writable, "named dependency volumes lack a writable refresh service")
    for name in set(running) - set(restart):
        require(not (needed & dependency_mounts(services.get(name, {})).keys()), "another running service shares a dependency volume: " + name)
    checks = mapping["verify"]
    require(isinstance(checks, list) and checks, "installed-version checks are required")
    require({c.get("service") for c in checks if isinstance(c, dict)} == set(restart), "every restarted application needs an installed-version check")
    python_checked = False
    npm_checked = set()
    for check in checks:
        require(isinstance(check, dict) and set(check) <= {"service", "python", "frontend", "members"}, "invalid verification mapping")
        require(check.get("service") in restart and ("python" in check or "frontend" in check), "verify a restarted service")
        if "python" in check:
            require(python and isinstance(check["python"], str) and check["python"].startswith("/"), "Python verification needs a locked package and absolute interpreter")
            python_checked = True
        if "frontend" in check:
            require(isinstance(check["frontend"], str) and check["frontend"].startswith("/"), "frontend verification needs an absolute workspace path")
            members = check.get("members", sorted({p for p, _, _ in npm}))
            strings(members, "frontend verification members")
            require(set(members) <= {p for p, _, _ in npm}, "unknown frontend verification member")
            npm_checked.update(row for row in npm if row[0] in members)
    require(not python or python_checked, "missing installed Python verification")
    require(set(npm) == npm_checked, "missing installed frontend member verification")
    return compose


PY_CHECK = """import importlib.metadata as m, json, sys
want=sys.argv[1]
d=m.distribution('django-cfg')
if d.version!=want or json.loads(d.read_text('direct_url.json') or '{}').get('dir_info',{}).get('editable'):
    raise SystemExit('installed django-cfg differs from the published lock')
print('django-cfg',d.version)
"""
NODE_CHECK = """const fs=require('node:fs'), path=require('node:path');
const root=path.resolve(process.argv[1]), rows=JSON.parse(process.argv[2]);
for(const [rel,name,want] of rows){
 const manifest=path.resolve(root,rel);
 if(!manifest.startsWith(root+path.sep)||!fs.existsSync(manifest)) throw Error('missing member '+rel);
 let dir=path.dirname(manifest),found;
 while(dir===root||dir.startsWith(root+path.sep)){
  const file=path.join(dir,'node_modules',name,'package.json');
  if(fs.existsSync(file)){const actual=fs.realpathSync(file);if(!actual.startsWith(root+path.sep)||!actual.includes(path.sep+'node_modules'+path.sep))throw Error('local package link: '+name);found=JSON.parse(fs.readFileSync(file,'utf8'));break;}
  if(dir===root)break;dir=path.dirname(dir);
 }
 if(found?.name!==name||found?.version!==want)throw Error(rel+' '+name+': installed version does not match lock');
 console.log(rel+' '+name+' '+want);
}
"""


def execute(mapping, config, running, python, npm, run, *, preflight=False):
    compose = validate(mapping, config, running, python, npm)
    if preflight:
        print("framework: explicit development Compose mapping verified")
        return
    # Build while the current services still run. Stop only the explicitly
    # listed apps before modifying their shared dependency trees. Never down -v.
    run([*compose, "build", "--no-cache", "--pull", *mapping["build"]])
    run([*compose, "stop", *mapping["restart"]])
    try:
        for item in mapping["refresh"]:
            run([*compose, "run", "--rm", "--no-deps", item["service"], *item.get("command", [])])
    except Exception:
        print("framework: dependency refresh failed; selected applications remain stopped", file=sys.stderr)
        raise
    run([*compose, "up", "-d", "--no-build", "--no-deps", "--force-recreate", *mapping["restart"]])
    for check in mapping["verify"]:
        command = [*compose, "exec", "-T", check["service"]]
        if "python" in check:
            run([*command, check["python"], "-c", PY_CHECK, python])
        if "frontend" in check:
            rows = [r for r in npm if r[0] in check.get("members", [p for p, _, _ in npm])]
            run([*command, "node", "-e", NODE_CHECK, check["frontend"], json.dumps(rows)])
    print("framework: installed versions verified inside selected development services")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("preflight", "update"))
    parser.add_argument("--config", required=True)
    parser.add_argument("--project", default=".")
    parser.add_argument("--py-dir", default=".")
    parser.add_argument("--fe-dir", default=".")
    args = parser.parse_args()
    root = Path(args.project).resolve()
    try:
        if args.config == "none":
            print("framework: Docker runtime SKIPPED (explicit non-Docker project)")
            return
        path = root / args.config
        require(path.is_file(), "configure the owned development runtime in " + args.config + " (see framework-updates.md)")
        mapping = read_json(path)
        # Validate selection syntax before executing even read-only Compose commands.
        compose = strings(mapping.get("compose"), "compose argv")
        require(compose[:2] == ["docker", "compose"] and len(compose[2:]) % 2 == 0
                and all(x in {"-p", "--project-name", "-f", "--file", "--env-file", "--profile", "--project-directory"} for x in compose[2::2]), "invalid Compose selection")
        # Never print the expanded config: it can contain environment secrets.
        def read(command):
            return subprocess.check_output(command, cwd=root, text=True, stderr=subprocess.DEVNULL)
        def run(command):
            subprocess.run(command, cwd=root, check=True)
        config = json.loads(read([*compose, "config", "--format", "json"]))
        running = read([*compose, "ps", "--services", "--status", "running"]).split()
        python, npm = expected_pins(root, args.py_dir, args.fe_dir, check_lock=args.action == "update")
        execute(mapping, config, running, python, npm, run, preflight=args.action == "preflight")
    except (ValueError, OSError, subprocess.SubprocessError, KeyError, TypeError) as exc:
        # Do not dump expanded Compose config or arbitrary command arguments.
        msg = str(exc) if isinstance(exc, ValueError) and not isinstance(exc, json.JSONDecodeError) else type(exc).__name__
        print("framework: runtime update failed: " + msg, file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
