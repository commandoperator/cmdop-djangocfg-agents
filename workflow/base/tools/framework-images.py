"""Rebuild an explicitly owned development Compose target and prove installed pins.

No inferred production target, volume deletion, or Docker socket in a container.
The project supplies the service mapping; dependency refresh services run their
frozen install commands against the same volumes as the restarted applications.
Inactive stages get immutable image-only checks; they are never implicitly started.
"""
from __future__ import annotations

import argparse
import hashlib
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shlex
import stat
import subprocess
import sys
import tomllib

STABLE = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
PIN = re.compile(r"[~^]?([0-9]+\.[0-9]+\.[0-9]+)")
NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]*")
GROUPS = ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies")
PY_PACKAGE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
IMAGE_ID = re.compile(r"sha256:[0-9a-f]{64}")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_json(path):
    return json.loads(path.read_text())


def frontend_manifests(frontend):
    paths = [frontend / "package.json"]
    for group in ("apps", "packages", "widgets"):
        paths.extend(sorted((frontend / group).glob("*/package.json")))
    return [p for p in paths if not any(part.startswith((".", "@")) for part in p.relative_to(frontend).parts)]


def observation_inputs(root, config, py_dir, fe_dir):
    """Hash the exact declared inputs without retaining their content."""
    paths = [config]
    if py_dir:
        paths.append(root / py_dir / "uv.lock")
    if fe_dir:
        frontend = root / fe_dir
        paths.extend(frontend_manifests(frontend))
        if (frontend / "pnpm-lock.yaml").is_file():
            paths.append(frontend / "pnpm-lock.yaml")
    # The runtime config may live outside the project root (a shared config beside the checkout): key it by its
    # relative path from the root (`../x`), never fail on it.
    return {os.path.relpath(p, root):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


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
        for path in frontend_manifests(frontend):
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


def python_lock_checks(root, py_dir, mappings, *, check_lock=True):
    """Resolve only explicit runtime checks plus mandatory selected AI extras.

    A uv lock can contain optional packages that are not installed. Do not
    require every lock member in every runtime, or infer that an optional
    extra is active. Direct, unconditional workspace-root ai/full edges
    are evidence; other activation choices need explicit per-service checks.
    """
    selected = set()
    for mapping in mappings:
        for check in mapping.get("verify", []):
            if isinstance(check, dict) and "python_packages" in check:
                names_ = check["python_packages"]
                require(isinstance(names_, list) and all(isinstance(n, str) and PY_PACKAGE.fullmatch(n) for n in names_)
                        and "django-cfg" not in names_ and len(set(names_)) == len(names_), "invalid Python verification packages")
                selected.update(names_)
    if not py_dir:
        require(not selected, "Python package checks require a configured uv.lock")
        return {}, {}
    packages = tomllib.loads((root / py_dir / "uv.lock").read_text())["package"]
    by_name = {}
    for row in packages:
        by_name.setdefault(row["name"], set()).add(row["version"])
    cfg = by_name.get("django-cfg", set())
    automatic = set()
    if len(cfg) == 1 and tuple(int(v) for v in next(iter(cfg)).split(".")) >= (2, 4, 156):
        for row in packages:
            source = row.get("source", {})
            if source.get("editable") != "." and source.get("virtual") != ".":
                continue
            for dep in row.get("dependencies", []):
                if dep.get("name") == "django-cfg" and not dep.get("marker") and {"ai", "full"}.intersection(dep.get("extra", [])):
                    automatic.add("openrouter")
    if "jsonpath-python" in by_name:
        if "openrouter" in automatic:
            automatic.add("jsonpath-python")
        if "openrouter" in selected:
            selected.add("jsonpath-python")
    requested = automatic | selected
    pins = {}
    if check_lock:
        for name in sorted(requested):
            versions = by_name.get(name, set())
            require(len(versions) == 1, "missing or ambiguous locked Python package: " + name)
            value = next(iter(versions))
            require(STABLE.fullmatch(value), "non-stable Python verification pin: " + name)
            pins[name] = value
    return {n: pins[n] for n in automatic if n in pins}, pins


def strings(values, label, *, nonempty=True):
    require(isinstance(values, list) and (values or not nonempty)
            and all(isinstance(x, str) and x and "\x00" not in x for x in values), "invalid " + label)
    return values


def names(values, label, *, nonempty=True):
    values = strings(values, label, nonempty=nonempty)
    require(all(NAME.fullmatch(x) for x in values) and len(set(values)) == len(values), "invalid " + label)
    return values


_LOCK_FILES = {"uv.lock", "pnpm-lock.yaml", "package-lock.json", "yarn.lock",
               "poetry.lock", "Cargo.lock", "requirements.lock"}


def _qualified_build_source_roots(project_root, mapping, config):
    """Prove each external Compose build context from its OWN clean Git checkout.

    This is an explicit multi-root contract, not a flag to bypass source
    modes when a context happens to be outside the coordinating checkout.
    Every selected service has an exact Git root/revision/index/lock/context.
    """
    selections = mapping.get("build_source_roots")
    builds = names(mapping["build"], "build services")
    require(isinstance(selections, list) and len(selections) == len(builds)
            and 1 <= len(selections) <= 8, "each build service needs one explicit source Git owner")
    require(not mapping.get("private_source_paths"),
            "multi-root private env exceptions must be scoped to each verified Git source root")
    require(isinstance(config, dict) and isinstance(config.get("services"), dict),
            "multi-root Compose source inventory missing")
    proved = {}
    for entry in selections:
        require(isinstance(entry, dict) and
                set(entry) in ({"service", "git_root", "git_revision", "index_sha256",
                                "context", "lock_file", "lock_sha256"},
                               {"service", "git_root", "git_revision", "index_sha256",
                                "context", "lock_file", "lock_sha256", "private_source_paths"}),
                "multi-root source qualification requires exact service/Git/index/context/lock fields")
        service = entry["service"]
        require(isinstance(service, str) and service in builds and service not in proved,
                "duplicate or undeclared multi-root build service")
        name = entry["git_root"]
        require(isinstance(name, str) and name.startswith("/") and len(name) < 4096
                and "\\" not in name and "\x00" not in name,
                "multi-root Git source owner requires a canonical absolute path")
        raw_root = Path(name)
        owner = raw_root.resolve()
        require(owner.is_dir() and str(owner) == name and not raw_root.is_symlink(),
                "multi-root Git source root is missing, symlinked or not canonical")
        revision, index_hash = entry["git_revision"], entry["index_sha256"]
        lock_hash = entry["lock_sha256"]
        require(isinstance(revision, str) and re.fullmatch(r"[0-9a-f]{40,64}", revision)
                and isinstance(index_hash, str) and re.fullmatch(r"[0-9a-f]{64}", index_hash)
                and isinstance(lock_hash, str) and re.fullmatch(r"[0-9a-f]{64}", lock_hash),
                "multi-root Git commit/index/lock SHA256 evidence missing")
        context = entry["context"]
        require(isinstance(context, str) and context
                and not context.startswith("/") and "\\" not in context
                and (context == "." or all(part not in ("", ".", "..")
                                           for part in context.split("/"))),
                "multi-root context must be an exact owner-relative directory")
        raw_context = owner / context
        directory = raw_context.resolve()
        require(directory.is_relative_to(owner) and directory == raw_context
                and directory.is_dir() and not raw_context.is_symlink(),
                "multi-root context is not an owned ordinary directory")
        # An entire Git worktree may contain .git metadata that is
        # invisible to git ls-files --others but visible to Docker COPY.
        # Only a reviewed subdirectory is a safe portable source context.
        require(directory != owner,
                "multi-root Docker context must be a Git-owned subdirectory, not the .git root")
        build = config["services"].get(service, {}).get("build")
        selected_context = build.get("context") if isinstance(build, dict) else build
        require(isinstance(selected_context, str) and
                selected_context.startswith("/") and
                Path(selected_context).resolve() == directory and
                str(Path(selected_context)) == str(directory),
                "multi-root Compose build context differs from attested Git owner context")

        def git(*args):
            try:
                return subprocess.check_output(["git", *args], cwd=owner, timeout=20,
                                               stderr=subprocess.DEVNULL)
            except (OSError, subprocess.SubprocessError) as exc:
                raise ValueError("multi-root Git source identity unavailable") from exc

        top = git("rev-parse", "--show-toplevel").decode("utf-8").strip()
        current = git("rev-parse", "HEAD").decode("ascii").strip()
        require(Path(top).resolve() == owner and top == name and current == revision,
                "multi-root Git root or immutable revision differs from declared owner")
        inventory = git("ls-files", "--stage", "--cached", "-z")
        require(0 < len(inventory) <= 16_000_000 and inventory.endswith(b"\x00")
                and hashlib.sha256(inventory).hexdigest() == index_hash,
                "multi-root Git index differs from declared source inventory")
        require(not git("status", "--porcelain", "--untracked-files=no"),
                "multi-root Git source has uncommitted tracked changes")

        lock_name = entry["lock_file"]
        require(isinstance(lock_name, str) and lock_name and not lock_name.startswith("/")
                and "\\" not in lock_name and all(part not in ("", ".", "..")
                                                   for part in lock_name.split("/"))
                and Path(lock_name).name in _LOCK_FILES,
                "multi-root lock must be an exact recognized relative lock file")
        lock_path = owner / lock_name
        require(not lock_path.is_symlink() and lock_path.is_file() and
                lock_path.resolve().is_relative_to(owner) and lock_path.stat().st_size <= 2_000_000,
                "multi-root lock file missing, symlinked or unbounded")
        tracked = {}
        for record in inventory.split(b"\x00"):
            if not record:
                continue
            try:
                flags, rel = record.split(b"\t", 1)
                mode, blob, stage = flags.split(b" ")
                path = rel.decode("utf-8", errors="surrogateescape")
            except (ValueError, UnicodeError) as exc:
                raise ValueError("multi-root Git index record malformed") from exc
            require(stage == b"0", "multi-root Git source has an unresolved index")
            tracked[path] = mode
            if mode == b"160000" and (owner / path).is_relative_to(directory):
                raise ValueError("multi-root context includes unqualified nested Git submodule: " + path)
        require(tracked.get(lock_name) in (b"100644", b"100755"),
                "multi-root lock is not an indexed ordinary Git file")
        require(hashlib.sha256(lock_path.read_bytes()).hexdigest() == lock_hash,
                "multi-root lock SHA256 differs from attested owner")
        # Untracked source files in this context could be silently copied
        # by Docker without any Git index/mode/lock provenance.
        # Do NOT use --exclude-standard: Git-ignored .env/cache files
        # may still be sent to Docker unless .dockerignore excludes
        # them, and this preflight does not pretend to parse all
        # Dockerignore pattern/negation semantics.
        unknown = git("ls-files", "--others", "-z")
        require(len(unknown) <= 16_000_000 and unknown.endswith(b"\x00") if unknown
                else True, "multi-root untracked inventory is too large")
        for path in unknown.split(b"\x00"):
            if path:
                rel = path.decode("utf-8", errors="surrogateescape")
                require(not (owner / rel).is_relative_to(directory),
                        "multi-root Docker context contains untracked or ignored source: " + rel)

        # The Git index hash proves WHAT is indexed, but skip-worktree
        # or assume-unchanged hides physical edits from normal git
        # status. Except explicitly declared, physically absent
        # sparse private env files, no such shortcut can qualify
        # a public Docker input as the indexed source.
        flags = git("ls-files", "-v", "--cached", "-z")
        require(0 < len(flags) <= 16_000_000 and flags.endswith(b"\x00"),
                "multi-root Git index visibility flags missing")
        private_names = entry.get("private_source_paths", [])
        require(isinstance(private_names, list), "multi-root private paths must be an exact list")
        for row in flags.split(b"\x00"):
            if not row:
                continue
            require(len(row) >= 3 and row[1:2] == b" ",
                    "multi-root Git visibility flag record malformed")
            relative = row[2:].decode("utf-8", errors="surrogateescape")
            physical = owner / relative
            if not physical.is_relative_to(directory):
                continue
            if row[:2] == b"S ":
                require(relative in private_names and tracked.get(relative) == b"100644"
                        and not physical.exists() and not physical.is_symlink(),
                        "multi-root skipped public or materialized private source: " + relative)
            else:
                require(row[:1].isupper(), "multi-root source is hidden by assume-unchanged: " + relative)
        proved[service] = (owner, directory, private_names)
    require(set(proved) == set(builds),
            "multi-root attestation does not cover all build services")
    return proved


def source_modes_preflight(root, mapping, config):
    """Verify actual tracked Docker source modes BEFORE a cold build.

    Git's index says regular files are 100644 or 100755, but COPY uses
    working-tree modes. A 0600 module copied by root then imported by a
    nonroot app fails even though its Git mode is 100644. Require the
    conservative portable permissions (other-read, plus other-execute for
    indexed scripts) without guessing Docker's final UID/GID.

    No source bytes are read, no chmod is performed and the only external
    command is the read-only Git index inventory. Exact tracked .env files
    require an explicit, reviewed private-source path in the runtime map;
    untracked secret files are never inspected by this Git-based guard.
    """
    root = Path(root).resolve()
    require(root.is_dir(), "source-mode build root missing")
    if "build_source_roots" in mapping:
        owned = _qualified_build_source_roots(root, mapping, config)
        results = []
        for service in names(mapping["build"], "build services"):
            owner, directory, private = owned[service]
            isolated = {key: value for key, value in mapping.items()
                        if key not in ("build_source_roots", "private_source_paths")}
            isolated["build"] = [service]
            isolated["private_source_paths"] = private
            results.append(source_modes_preflight(owner, isolated, config))
        return {"contexts": sum(result["contexts"] for result in results),
                "tracked_regular_checked": sum(result["tracked_regular_checked"] for result in results),
                "private_exact_exceptions": sum(result["private_exact_exceptions"] for result in results),
                "skipped_private_absent": sum(result["skipped_private_absent"] for result in results)}
    require(isinstance(config, dict) and isinstance(config.get("services"), dict),
            "source-mode Compose service inventory unavailable")
    require(isinstance(mapping, dict), "source-mode runtime selection missing")
    build = names(mapping.get("build"), "build services")
    contexts = []
    for service in build:
        recipe = config["services"][service].get("build")
        context = recipe.get("context") if isinstance(recipe, dict) else recipe
        require(isinstance(context, str) and context and "://" not in context,
                "source-mode build context unavailable for " + service)
        directory = (root / context).resolve()
        require(directory.is_relative_to(root) and directory.is_dir(),
                "source-mode build context missing or outside selected project: " + service)
        contexts.append(directory)

    private = strings(mapping.get("private_source_paths", []),
                      "private source paths", nonempty=False)
    private_paths = set()
    for name in private:
        path = Path(name)
        require(not path.is_absolute() and ".." not in path.parts and
                (path.name == ".env" or path.name.startswith(".env.")) and
                not any(part in ("", ".") for part in path.parts),
                "invalid private source path; only exact tracked .env paths may be excepted")
        require(path.as_posix() not in private_paths,
                "duplicate private source path")
        private_paths.add(path.as_posix())

    try:
        inventory = subprocess.run(
            ["git", "ls-files", "--stage", "--cached", "-z"],
            cwd=root, capture_output=True, check=True, timeout=20,
        ).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("source-mode Git index cannot be verified") from exc
    require(len(inventory) <= 16_000_000 and inventory.endswith(b"\0"),
            "source-mode Git inventory missing or unbounded")
    skip_worktree = None

    def indexed_sparse_private(path):
        """Real index S flag, not a filename glob or an absent working file."""
        nonlocal skip_worktree
        if skip_worktree is None:
            try:
                result = subprocess.run(
                    ["git", "ls-files", "-v", "--cached", "-z"],
                    cwd=root, capture_output=True, check=True, timeout=20,
                ).stdout
            except (OSError, subprocess.SubprocessError) as exc:
                raise ValueError("source-mode sparse Git index flags unavailable") from exc
            require(len(result) <= 16_000_000 and result.endswith(b"\0"),
                    "source-mode sparse Git index flag inventory incomplete")
            skip_worktree = set()
            inspected = set()
            for row in result.split(b"\0"):
                if not row:
                    continue
                require(len(row) >= 3 and row[1:2] == b" ",
                        "source-mode sparse Git flags malformed")
                name = row[2:].decode("utf-8", errors="surrogateescape")
                require(name not in inspected, "source-mode sparse Git flags ambiguous")
                inspected.add(name)
                if row[:2] == b"S ":
                    skip_worktree.add(name)
        return path in skip_worktree

    seen = set()
    checked_per_context = {directory: 0 for directory in contexts}
    public_per_context = {directory: 0 for directory in contexts}
    skipped_private_absent = 0
    for record in inventory.split(b"\0"):
        if not record:
            continue
        try:
            fields, raw_path = record.split(b"\t", 1)
            mode, ident, stage = fields.split(b" ")
            relative = raw_path.decode("utf-8", errors="surrogateescape")
        except (ValueError, UnicodeDecodeError) as exc:
            raise ValueError("source-mode Git index record invalid") from exc
        require(stage == b"0" and re.fullmatch(rb"[0-9a-f]{40,64}", ident),
                "source-mode Git index has unmerged or invalid entries")
        if mode not in (b"100644", b"100755"):
            continue  # Git symlinks and submodules are not regular source files
        source = root / relative
        scope = [directory for directory in contexts if source.is_relative_to(directory)]
        if not scope:
            continue
        seen.add(relative)
        for directory in scope:
            checked_per_context[directory] += 1
            ancestor = source.parent
            # The build context root itself is not copied into an image,
            # but nested directories retain their physical modes under COPY.
            # This check also runs for intentionally absent private env files.
            while ancestor != directory and ancestor.is_relative_to(directory):
                try:
                    permissions = ancestor.lstat().st_mode
                except OSError as exc:
                    raise ValueError("source-mode build directory missing: " +
                                     ancestor.relative_to(root).as_posix()) from exc
                require(stat.S_ISDIR(permissions) and permissions & stat.S_IXOTH,
                        "source-mode nonroot directory traverse denied: " +
                        ancestor.relative_to(root).as_posix() +
                        f" checkout {stat.S_IMODE(permissions):04o}")
                ancestor = ancestor.parent

        try:
            info = source.lstat()
        except FileNotFoundError as exc:
            # A deliberately sparse checkout can keep a PRIVATE .env in
            # Git's index (100644, S skip-worktree) while omitting it from
            # the Docker context. Only that exact reviewed path is safe to
            # miss. Never allow a missing public source or a guessed glob.
            if (relative in private_paths and mode == b"100644"
                    and indexed_sparse_private(relative)):
                skipped_private_absent += 1
                continue
            raise ValueError("source-mode tracked build file missing: " + relative) from exc
        except OSError as exc:
            raise ValueError("source-mode tracked build file inaccessible: " + relative) from exc
        require(stat.S_ISREG(info.st_mode),
                "source-mode tracked regular file changed type: " + relative)
        if relative in private_paths:
            # A file intentionally omitted from a sparse Docker source
            # checkout must STAY absent. If a generator puts it back while
            # Git's S bit remains, COPY could unexpectedly include secrets.
            require(not indexed_sparse_private(relative),
                    "source-mode skipped private file unexpectedly present: " + relative)
            continue
        actual = stat.S_IMODE(info.st_mode)
        expected = 0o5 if mode == b"100755" else 0o4
        require(actual & expected == expected,
                f"source-mode nonroot read/execute denied: {relative} "
                f"Git {mode.decode()} checkout {actual:04o}")
        for directory in scope:
            public_per_context[directory] += 1
    require(private_paths <= seen, "private source path is not a tracked file inside the selected build contexts")
    require(all(count > 0 for count in checked_per_context.values()),
            "source-mode build context has no tracked regular files to verify")
    require(all(count > 0 for count in public_per_context.values()),
            "source-mode build context has no present public tracked regular files")
    return {"contexts": len(contexts), "tracked_regular_checked": len(seen),
            "private_exact_exceptions": len(private_paths),
            "skipped_private_absent": skipped_private_absent}


def qualified_local_builds(root, mapping, config, inspect_image):
    """Only EXACT owner-qualified local FROM images may omit --pull.

    The proof is an immutable receipt and a current clean Git owner
    source/lock/Dockerfile, not Docker's mutable local image tag alone.
    This is opt-in. It never assumes an unqualified Docker Hub tag is
    local-only and it never probes registries to guess availability.
    """
    selections = mapping.get("local_base_images", [])
    require(isinstance(selections, list) and len(selections) <= 32,
            "invalid local-only base qualification list")
    if not selections:
        return []
    require(root is not None and callable(inspect_image),
            "local-only bases require owned project root and Docker image identity probe")
    root = Path(root).resolve()
    require(root.is_dir(), "local-only base project root unavailable")
    require(isinstance(config.get("services"), dict), "local-only base Compose inventory missing")
    selected, refs = set(), []
    outputs = {config["services"][service].get("image") for service in mapping["build"]}
    for entry in selections:
        require(isinstance(entry, dict) and set(entry) == {
            "service", "ref", "image_id", "dockerfile_sha256", "receipt", "receipt_sha256"
        }, "local-only base requires exact service/ref/image/Dockerfile/receipt qualification")
        service, ref, ident = entry["service"], entry["ref"], entry["image_id"]
        require(isinstance(service, str) and service in mapping["build"] and service not in selected,
                "local-only base must belong to one explicitly selected build service")
        selected.add(service)
        require(isinstance(ref, str) and re.fullmatch(r"[a-z0-9][a-z0-9._-]*:[a-z0-9][a-z0-9._-]*", ref)
                and ref not in outputs, "local-only base reference must be exact and not an output image")
        require(isinstance(ident, str) and IMAGE_ID.fullmatch(ident),
                "local-only base immutable image ID required")

        service_build = config["services"][service].get("build")
        require(isinstance(service_build, dict), "local-only base service needs explicit Dockerfile build mapping")
        context = service_build.get("context")
        dockerfile_rel = service_build.get("dockerfile", "Dockerfile")
        require(isinstance(context, str) and context and "://" not in context
                and isinstance(dockerfile_rel, str), "local-only Dockerfile context invalid")
        directory = (root / context).resolve()
        require(directory.is_relative_to(root) and directory.is_dir(),
                "local-only base build context not owned by project")
        require(dockerfile_rel and not Path(dockerfile_rel).is_absolute() and
                ".." not in Path(dockerfile_rel).parts, "local-only Dockerfile path is not scoped")
        raw_dockerfile = directory / dockerfile_rel
        dockerfile = raw_dockerfile.resolve()
        require(not raw_dockerfile.is_symlink() and
                dockerfile.is_relative_to(directory) and dockerfile.is_file(),
                "local-only Dockerfile missing, symlinked or outside context")

        def digest(path, *, limit=262144):
            data = path.read_bytes()
            require(len(data) <= limit, "local-only receipt/Dockerfile/lock exceeds review limit")
            return hashlib.sha256(data).hexdigest()

        dockerfile_hash = entry["dockerfile_sha256"]
        require(isinstance(dockerfile_hash, str) and re.fullmatch(r"[0-9a-f]{64}", dockerfile_hash)
                and digest(dockerfile) == dockerfile_hash,
                "local-only consuming Dockerfile SHA256 differs from reviewed version")

        # BuildKit can avoid pulling a local base only if EVERY external
        # FROM in this service is precisely this qualified image. In a
        # multistage Dockerfile a second registry image requires --pull,
        # so refuse the exemption rather than silently skipping a check.
        external, stages = [], set()
        try:
            lines = dockerfile.read_text(encoding="utf-8").splitlines()
        except UnicodeError as exc:
            raise ValueError("local-only Dockerfile encoding invalid") from exc
        for line in lines:
            value = line.strip()
            if not value or value.startswith("#"):
                continue
            if not re.match(r"(?i)^FROM\s+", value):
                continue
            parts = value.split()
            require(len(parts) in (2, 4) and
                    (len(parts) == 2 or parts[2].upper() == "AS")
                    and all("$" not in part and "\\" not in part for part in parts),
                    "local-only Dockerfile FROM is dynamic or unsupported")
            name = parts[1]
            if name != "scratch" and name not in stages:
                external.append(name)
            if len(parts) == 4:
                require(re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]*", parts[3]),
                        "local-only Dockerfile stage alias invalid")
                stages.add(parts[3])
        require(external and set(external) == {ref},
                "local-only Dockerfile has an unqualified external or registry FROM")

        receipt_name, receipt_hash = entry["receipt"], entry["receipt_sha256"]
        require(isinstance(receipt_name, str) and receipt_name and not Path(receipt_name).is_absolute()
                and ".." not in Path(receipt_name).parts and
                isinstance(receipt_hash, str) and re.fullmatch(r"[0-9a-f]{64}", receipt_hash),
                "local-only receipt must be an exact project-relative path and SHA256")
        raw_receipt = root / receipt_name
        receipt_path = raw_receipt.resolve()
        require(not raw_receipt.is_symlink() and
                receipt_path.is_relative_to(root) and receipt_path.is_file(),
                "local-only qualification receipt missing, symlinked or outside project")
        raw_proof = receipt_path.read_bytes()
        require(len(raw_proof) <= 65536 and
                hashlib.sha256(raw_proof).hexdigest() == receipt_hash,
                "local-only qualification receipt SHA256 changed")
        try:
            proof = json.loads(raw_proof.decode("utf-8"))
        except (UnicodeError, ValueError) as exc:
            raise ValueError("local-only qualification receipt invalid") from exc
        require(isinstance(proof, dict) and
                proof.get("result") == "QUALIFIED_LOCAL_ONLY" and
                proof.get("registry_pull_qualified") is True and
                proof.get("reference") == ref and proof.get("image_id") == ident,
                "local-only owner receipt is not a qualified local base")

        build_receipt = proof.get("build_receipt")
        build_digest = proof.get("build_receipt_sha256")
        require(isinstance(build_receipt, str) and Path(build_receipt).is_absolute() and
                isinstance(build_digest, str) and re.fullmatch(r"[0-9a-f]{64}", build_digest),
                "local-only base independent pull/build receipt and SHA256 required")
        build_path = Path(build_receipt)
        require(not build_path.is_symlink() and build_path.is_file(),
                "local-only base independent build receipt missing or symlinked")
        build_bytes = build_path.read_bytes()
        require(len(build_bytes) <= 65536 and hashlib.sha256(build_bytes).hexdigest() == build_digest,
                "local-only independent build receipt SHA256 changed")
        try:
            built = json.loads(build_bytes.decode("utf-8"))
        except (ValueError, UnicodeError) as exc:
            raise ValueError("local-only independent build receipt invalid") from exc
        require(isinstance(built, dict) and built.get("result") == "OK"
                and isinstance(built.get("phases"), list),
                "local-only base build receipt was not successful")
        pulled = False
        for phase in built["phases"]:
            if not isinstance(phase, dict) or phase.get("rc") != 0:
                continue
            command = phase.get("cmd")
            if not isinstance(command, str) or len(command) > 8192:
                continue
            try:
                args = shlex.split(command)
            except ValueError:
                continue
            # The owner must provide a positive independent base build
            # receipt using --pull --no-cache and the exact tagged ref.
            # A free-form note saying "pull qualified" is not proof.
            if (args[:2] == ["docker", "build"] or
                args[:3] == ["docker", "buildx", "build"]) and (
                    "--pull" in args and "--no-cache" in args and
                    any(args[i:i+2] == ["-t", ref] or args[i:i+2] == ["--tag", ref]
                        for i in range(len(args)-1))):
                pulled = True
        require(pulled, "local-only base build receipt lacks a successful exact --pull --no-cache build")

        source_root = proof.get("source_root")
        require(isinstance(source_root, str) and Path(source_root).is_absolute(),
                "local-only base source checkout must be explicit")
        owner = Path(source_root).resolve()
        require(owner.is_dir() and owner == Path(source_root),
                "local-only base source checkout unavailable or replaced")
        for field, hash_field in (("lock_file", "lock_sha256"),
                                  ("base_dockerfile", "base_dockerfile_sha256")):
            name, want = proof.get(field), proof.get(hash_field)
            require(isinstance(name, str) and name and not Path(name).is_absolute()
                    and ".." not in Path(name).parts and isinstance(want, str)
                    and re.fullmatch(r"[0-9a-f]{64}", want),
                    "local-only base source/lock proof malformed")
            raw_file = owner / name
            filename = raw_file.resolve()
            require(not raw_file.is_symlink() and
                    filename.is_relative_to(owner) and filename.is_file()
                    and digest(filename) == want,
                    "local-only base source/lock drifted from qualification receipt")
        expected_commit = proof.get("source_commit")
        require(isinstance(expected_commit, str) and re.fullmatch(r"[0-9a-f]{40,64}", expected_commit),
                "local-only base Git source revision missing")
        try:
            current = subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=owner, text=True,
                stderr=subprocess.DEVNULL, timeout=10).strip()
            status = subprocess.check_output(
                ["git", "status", "--porcelain", "--untracked-files=normal"], cwd=owner,
                text=True, stderr=subprocess.DEVNULL, timeout=10)
            toplevel = subprocess.check_output(
                ["git", "rev-parse", "--show-toplevel"], cwd=owner, text=True,
                stderr=subprocess.DEVNULL, timeout=10).strip()
        except (OSError, subprocess.SubprocessError) as exc:
            raise ValueError("local-only base Git source not verifiable") from exc
        require(current == expected_commit and not status and Path(toplevel).resolve() == owner,
                "local-only base source revision or tracked files drifted")
        actual = inspect_image(ref)
        require(actual == ident, "local-only base image missing or immutable ID changed")
        refs.append((service, ref, ident))
    return refs


def dependency_mounts(service):
    return {v["source"]: not v.get("read_only", False)
            for v in service.get("volumes", []) if v.get("type") == "volume" and v.get("source")
            and (v.get("target") == "/opt/venv" or v.get("target", "").endswith("/node_modules"))}


def validate(mapping, config, running, python, npm, *, require_coverage=True):
    require({"compose", "build", "restart", "refresh", "verify"} <= set(mapping) <= {"compose", "build", "restart", "refresh", "verify", "image_only", "private_source_paths", "local_base_images", "build_source_roots"}, "unexpected runtime mapping fields")
    compose = strings(mapping["compose"], "compose argv")
    require(compose[:2] == ["docker", "compose"], "compose must start with docker compose")
    # Only project/file/profile selection options, not a subcommand or remote context.
    options = {"-p", "--project-name", "-f", "--file", "--env-file", "--profile", "--project-directory"}
    require(len(compose[2:]) % 2 == 0 and all(x in options for x in compose[2::2]), "compose argv must contain selection options only")
    project_names = [v for k, v in zip(compose[2::2], compose[3::2]) if k in {"-p", "--project-name"}]
    require(len(project_names) == 1 and NAME.fullmatch(project_names[0]), "select one explicit development Compose project")
    require(config.get("name") == project_names[0], "Compose project name differs from explicit selection")
    build = names(mapping["build"], "build services")
    restart = names(mapping["restart"], "restart services", nonempty=False)
    inactive = names(mapping.get("image_only", []), "image-only services", nonempty=False)
    services = config["services"]
    targets = set(restart) | set(inactive)
    require(targets and not set(restart).intersection(inactive), "runtime checks need distinct active/image-only services")
    require(set(build) <= targets <= services.keys(), "build/restart/image-only names must be configured application services")
    stopped = sorted(set(restart) - set(running))
    require(not stopped, "restart includes a stopped service (" + ", ".join(stopped) + "): start it, map it as image_only, "
            "or take the versions alone with `make update FRAMEWORK_RUNTIME=none`")
    require(not set(inactive).intersection(running), "image-only service is running; use its active mapping")
    require(all(services[n].get("image") for n in inactive), "image-only checks require an explicit image name")
    require(all(services[n].get("build") for n in build), "every build service needs a Compose build recipe")
    images = {services[n].get("image") for n in build} - {None}
    require(all(n in build or services[n].get("image") in images for n in targets),
            "each checked app must use an explicitly rebuilt image")
    refresh = mapping["refresh"]
    require(isinstance(refresh, list), "invalid refresh services")
    refreshed = set()
    for item in refresh:
        require(isinstance(item, dict) and set(item) <= {"service", "command"} and "service" in item, "invalid refresh service")
        name = item["service"]
        require(name in services and name not in targets and name not in running and name not in refreshed, "refresh must be a dedicated non-running dependency service")
        strings(item.get("command", []), "refresh command", nonempty=False)
        refreshed.add(name)
    needed = set().union(*(dependency_mounts(services[n]) for n in restart))
    inactive_mounts = set().union(*(dependency_mounts(services[n]) for n in inactive))
    require(not needed.intersection(inactive_mounts),
            "active refresh shares a dependency volume with an image-only service")
    for volume in needed:
        info = config.get("volumes", {}).get(volume, {})
        require(not info.get("external") and info.get("name", project_names[0] + "_" + volume) == project_names[0] + "_" + volume,
                "dependency volume must be owned by the selected Compose project: " + volume)
    writable = {v for n in refreshed for v, rw in dependency_mounts(services[n]).items() if rw}
    require(needed <= writable, "named dependency volumes lack a writable refresh service")
    require(writable <= needed, "refresh includes volumes outside the active dependency scope")
    # Do not allow a one-shot dependency service to mount the database,
    # media, or a foreign named volume. Bind mounts are project code;
    # their actual ownership stays part of the reviewed mapping.
    for n in refreshed:
        named = {v.get("source") for v in services[n].get("volumes", []) if v.get("type") == "volume"}
        require(named <= needed, "refresh service mounts non-dependency volumes")
    for name in set(running) - set(restart):
        require(not (needed & dependency_mounts(services.get(name, {})).keys()), "another running service shares a dependency volume: " + name)
    checks = mapping["verify"]
    require(isinstance(checks, list) and checks, "installed-version checks are required")
    require({c.get("service") for c in checks if isinstance(c, dict)} == targets, "every selected application needs an installed-version check")
    require(len(checks) == len(targets), "duplicate verification service")
    python_checked = False
    npm_checked = set()
    for check in checks:
        require(isinstance(check, dict) and set(check) <= {"service", "python", "frontend", "members", "python_packages"}, "invalid verification mapping")
        require(check.get("service") in targets and ("python" in check or "frontend" in check), "verify a selected service")
        require("python_packages" not in check or "python" in check, "Python package checks need a Python interpreter")
        extras = check.get("python_packages", [])
        require(isinstance(extras, list) and all(isinstance(n, str) and PY_PACKAGE.fullmatch(n) and n != "django-cfg" for n in extras)
                and len(set(extras)) == len(extras), "invalid Python verification packages")
        if "python" in check:
            require(python and isinstance(check["python"], str) and check["python"].startswith("/"), "Python verification needs a locked package and absolute interpreter")
            python_checked = True
        if "frontend" in check:
            require(isinstance(check["frontend"], str) and check["frontend"].startswith("/"), "frontend verification needs an absolute workspace path")
            members = check.get("members", sorted({p for p, _, _ in npm}))
            strings(members, "frontend verification members")
            require(set(members) <= {p for p, _, _ in npm}, "unknown frontend verification member")
            npm_checked.update(row for row in npm if row[0] in members)
    if require_coverage:
        require(not python or python_checked, "missing installed Python verification")
        require(set(npm) == npm_checked, "missing installed frontend member verification")
    return compose


PY_CHECK = """import importlib.metadata as m, json, sys, re
from pathlib import Path
from importlib.util import find_spec
expected={'django-cfg':sys.argv[1]}
args=sys.argv[2:]
report='--report' in args
args=[a for a in args if a!='--report']
if args: expected.update(json.loads(args[0]))
rows=[]
for name,want in expected.items():
 actual=None
 state='MATCH'
 try:
    d=m.distribution(name)
    actual=d.version if re.fullmatch(r'[0-9]+[.][0-9]+[.][0-9]+',d.version) else None
    if d.version!=want or json.loads(d.read_text('direct_url.json') or '{}').get('dir_info',{}).get('editable'):
       state='DRIFT'
    elif name=='openrouter':
       spec=find_spec('openrouter')
       installed=Path(d.locate_file('openrouter')).resolve()
       if not spec or not spec.origin or not Path(spec.origin).resolve().is_relative_to(installed):
          state='DRIFT'
 except m.PackageNotFoundError:
    state='DRIFT'
 except Exception:
    state='UNKNOWN'
 if report:
    rows.append({'package':name,'expected':want,'actual':actual,'status':state})
 elif state!='MATCH':
    raise SystemExit('installed '+name+' differs from the published lock or cannot be verified')
 else:
    print(name,actual)
if report: print(json.dumps(rows,sort_keys=True))
"""
NODE_CHECK = """const fs=require('node:fs'), path=require('node:path');
const root=path.resolve(process.argv[1]), rows=JSON.parse(process.argv[2]);
const report=process.argv[3]==='--report', result=[];
for(const [rel,name,want] of rows){
 let state='MATCH', actual=null;
 try{
  const manifest=path.resolve(root,rel);
  if(!manifest.startsWith(root+path.sep)||!fs.existsSync(manifest)) {state='UNKNOWN';}
  else {
   let dir=path.dirname(manifest),found;
   while(dir===root||dir.startsWith(root+path.sep)){
    const file=path.join(dir,'node_modules',name,'package.json');
    if(fs.existsSync(file)){const resolved=fs.realpathSync(file);if(!resolved.startsWith(root+path.sep)||!resolved.includes(path.sep+'node_modules'+path.sep)){state='DRIFT';break;}found=JSON.parse(fs.readFileSync(file,'utf8'));break;}
    if(dir===root)break;dir=path.dirname(dir);
   }
   if(typeof found?.version==='string'&&/^[0-9]+[.][0-9]+[.][0-9]+$/.test(found.version))actual=found.version;
   if(found?.name!==name||found?.version!==want)state='DRIFT';
  }
 }catch(_){state='UNKNOWN';}
 if(report)result.push({member:rel,package:name,expected:want,actual,status:state});
 else if(state!=='MATCH')throw Error(rel+' '+name+': installed version does not match lock');
 else console.log(rel+' '+name+' '+want);
}
if(report)console.log(JSON.stringify(result));
"""


def guard_dependency_consumers(mapping, config, read, *, allow_selected):
    """Check actual host volume consumers, not only Compose project names.

    The project owner still holds the existing stage lock through the
    update. This read-only fence catches visible cross-project users
    before a refresh; it is not a host-wide reservation.
    """
    services = config["services"]
    needed = set().union(*(dependency_mounts(services[n]) for n in mapping["restart"]))
    if not needed:
        return
    physical = {config.get("volumes", {}).get(v, {}).get("name", config["name"] + "_" + v) for v in needed}
    ids = read(["docker", "ps", "-q", "--no-trunc"]).split()
    require(len(ids) <= 4096 and all(re.fullmatch(r"[0-9a-f]{64}", ident) for ident in ids),
            "unavailable Docker consumer inventory")
    fmt = ('{{json (index .Config.Labels "com.docker.compose.project")}}'
           '\t{{json (index .Config.Labels "com.docker.compose.service")}}'
           '\t{{json .Mounts}}')
    for pos in range(0, len(ids), 40):
        rows = read(["docker", "inspect", "--format", fmt, *ids[pos:pos+40]]).splitlines()
        require(len(rows) == len(ids[pos:pos+40]), "incomplete Docker consumer inventory")
        for line in rows:
            project, service, mounts = map(json.loads, line.split("\t"))
            used = {v.get("Name") for v in mounts if v.get("Type") == "volume"}
            if physical.intersection(used):
                require(allow_selected and project == config["name"] and service in mapping["restart"],
                        "a running container outside the refresh claim uses a dependency volume")


def verification_probes(check, python, npm, automatic_python, locked_python, *, report=False):
    """Same distribution/link verification used for update and observation."""
    if "python" in check:
        extra = {**automatic_python, **{n: locked_python[n] for n in check.get("python_packages", [])}}
        if "openrouter" in extra and "jsonpath-python" in locked_python:
            extra["jsonpath-python"] = locked_python["jsonpath-python"]
        expected = [{"package":name,"expected":version} for name,version in {"django-cfg":python, **extra}.items()]
        args = ["-c", PY_CHECK, python, *([json.dumps(extra, sort_keys=True)] if extra else [])]
        if report:
            args = ["-B", *args, "--report"]
        yield check["python"], args, expected
    if "frontend" in check:
        rows = [r for r in npm if r[0] in check.get("members", [p for p, _, _ in npm])]
        expected = [{"member":p,"package":n,"expected":v} for p,n,v in rows]
        yield "node", ["-e", NODE_CHECK, check["frontend"], json.dumps(rows), *(["--report"] if report else [])], expected


def execute(mapping, config, running, python, npm, run, *, preflight=False,
            require_coverage=True, automatic_python=None, locked_python=None,
            inspect_image=None, guard_mounts=None, project_root=None):
    compose = validate(mapping, config, running, python, npm, require_coverage=require_coverage)
    if project_root is not None:
        source_modes_preflight(project_root, mapping, config)
    local = qualified_local_builds(project_root, mapping, config, inspect_image)
    if preflight:
        print("framework: explicit development Compose mapping verified")
        return
    automatic_python = automatic_python or {}
    locked_python = locked_python or {}
    for check in mapping["verify"]:
        require(set(check.get("python_packages", [])) <= locked_python.keys(),
                "explicit Python package verification lacks a lock pin")
    inactive = set(mapping.get("image_only", []))
    require(not inactive or inspect_image is not None, "image-only checks require immutable image readback")
    # Build before touching active applications. No initial start of a
    # stopped stage and no refresh of its dependency mounts.
    if guard_mounts:
        guard_mounts(mapping, config, allow_selected=True)
    local_services = {service for service, _, _ in local}
    registry_services = [service for service in mapping["build"] if service not in local_services]
    if registry_services:
        run([*compose, "build", "--no-cache", "--pull", *registry_services])
    for service in mapping["build"]:
        if service in local_services:
            # Registry builds run first; verify their results did not
            # replace the qualified local base before omitting --pull.
            qualified_local_builds(project_root, mapping, config, inspect_image)
            run([*compose, "build", "--no-cache", service])
    if local:
        # A mutable local tag is NOT a proof of what was actually used.
        # Refuse to restart apps if anything changed during this build.
        qualified_local_builds(project_root, mapping, config, inspect_image)
    image_ids = {}
    for service in sorted(inactive):
        ident = inspect_image(config["services"][service]["image"])
        require(isinstance(ident, str) and IMAGE_ID.fullmatch(ident), "invalid built image identity")
        image_ids[service] = ident

    def verify(check):
        service = check["service"]

        def command(program):
            if service in inactive:
                # Image inspection is not a Compose start or mounted
                # runtime acceptance. Bypass app entrypoints; no network,
                # external environment, host binds or named volumes.
                return ["docker", "run", "--rm", "--pull=never", "--network", "none",
                        "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                        "--entrypoint", program, image_ids[service]]
            return [*compose, "exec", "-T", service, program]

        for program, args, _ in verification_probes(check, python, npm, automatic_python, locked_python):
            run([*command(program), *args])
        if service in inactive:
            print(f"framework: {service} IMAGE_ONLY_VERIFIED {image_ids[service]}; runtime and mounted dependency acceptance pending, stage not started")

    # Check baked images before stopping any active app in this mapping.
    for check in mapping["verify"]:
        if check["service"] in inactive:
            verify(check)
    if not mapping["restart"]:
        return
    run([*compose, "stop", *mapping["restart"]])
    try:
        if guard_mounts:
            guard_mounts(mapping, config, allow_selected=False)
        for item in mapping["refresh"]:
            run([*compose, "run", "--rm", "--no-deps", item["service"], *item.get("command", [])])
    except Exception:
        print("framework: dependency refresh failed; selected applications remain stopped", file=sys.stderr)
        raise
    run([*compose, "up", "-d", "--no-build", "--no-deps", "--force-recreate", *mapping["restart"]])
    for check in mapping["verify"]:
        if check["service"] not in inactive:
            verify(check)
    print("framework: installed versions verified inside selected development services")


def stage_mappings(document):
    """Legacy single explicit map or several explicit development stages."""
    require(isinstance(document, dict), "invalid runtime mapping")
    if "stages" not in document:
        return [("development", document)]
    require(set(document) == {"stages"}, "unexpected multi-stage runtime mapping fields")
    stages = document["stages"]
    require(isinstance(stages, list) and 1 <= len(stages) <= 2, "declare one or two development stages")
    result = []
    for item in stages:
        require(isinstance(item, dict) and item.get("stage") in ("story", "integration"), "only explicit story/integration development stages")
        result.append((item["stage"], {k: v for k, v in item.items() if k != "stage"}))
    require(len({name for name, _ in result}) == len(result), "duplicate development stage")
    return result


def prepare_stages(document, load, python, npm, *, preflight=False,
                   locked_python=None, guard_mounts=None, project_root=None,
                   inspect_image=None):
    stages = stage_mappings(document)
    prepared = []
    projects = set()
    build_images = set()
    python_covered = False
    npm_covered = set()
    for stage, mapping in stages:
        config, running = load(mapping)
        validate(mapping, config, running, python, npm, require_coverage=False)
        if project_root is not None:
            source_modes_preflight(project_root, mapping, config)
        qualified_local_builds(project_root, mapping, config, inspect_image)
        if guard_mounts:
            guard_mounts(mapping, config, allow_selected=True)
        if not preflight:
            require(all(set(check.get("python_packages", [])) <= (locked_python or {}).keys()
                        for check in mapping["verify"]), "explicit Python package verification lacks a lock pin")
        name = config["name"]
        require(name not in projects, "one Compose project cannot appear in multiple stage mappings")
        projects.add(name)
        images = {config["services"][n].get("image") for n in mapping["build"]} - {None}
        require(not images.intersection(build_images), "shared image tags across stage builds require one owner mapping")
        build_images.update(images)
        for check in mapping["verify"]:
            python_covered |= "python" in check
            if "frontend" in check:
                npm_covered.update(row for row in npm if row[0] in check.get("members", [r[0] for r in npm]))
        prepared.append((stage, mapping, config, running))
    require(not python or python_covered, "missing installed Python verification across development stages")
    require(set(npm) == npm_covered, "missing installed frontend verification across development stages")
    return prepared


def execute_stages(document, load, python, npm, run, *, preflight=False,
                   automatic_python=None, locked_python=None, inspect_image=None,
                   guard_mounts=None, project_root=None):
    prepared = prepare_stages(document, load, python, npm, preflight=preflight,
                              locked_python=locked_python, guard_mounts=guard_mounts,
                              project_root=project_root, inspect_image=inspect_image)
    # All stage contracts are checked before the first build or stop.
    # Inactive-only verification first; a broken baked image must not
    # unnecessarily interrupt the active Story stage.
    for stage, mapping, config, running in sorted(prepared, key=lambda row: bool(row[1]["restart"])):
        # Re-read stage state at execution entry; do not turn an external
        # start/stop or config change into authority for this update.
        if not preflight:
            current_config, current_running = load(mapping)
            require(current_config == config and set(current_running) == set(running),
                    "development runtime selection changed during update")
        print("framework: development stage " + stage)
        execute(mapping, config, running, python, npm, run, preflight=preflight,
                require_coverage=False, automatic_python=automatic_python,
                locked_python=locked_python, inspect_image=inspect_image,
                guard_mounts=guard_mounts, project_root=project_root)


def running_service_snapshot(mapping, config, service, read):
    """Pin every selected running instance to its identity/start/image.

    No config/env/log reads. A missing or transitioning instance means
    unknown, not an inactive stage or permission to start a replacement.
    """
    ids = read([*mapping["compose"], "ps", "-q", "--status", "running", service]).split()
    require(1 <= len(ids) <= 64 and len(set(ids)) == len(ids)
            and all(re.fullmatch(r"[0-9a-f]{12,64}", ident) for ident in ids),
            "running container identity unavailable")
    fmt = ('{{json .Id}}\t{{json .Image}}\t{{json .State.Status}}\t'
           '{{json .State.StartedAt}}\t{{json (index .Config.Labels "com.docker.compose.project")}}\t'
           '{{json (index .Config.Labels "com.docker.compose.service")}}')
    observed = read(["docker", "inspect", "--format", fmt, *ids]).splitlines()
    require(len(observed) == len(ids), "incomplete container identity readback")
    rows = []
    for line in observed:
        ident, image, state, started, project, label = map(json.loads, line.split("\t"))
        require(isinstance(ident,str) and re.fullmatch(r"[0-9a-f]{64}",ident)
                and sum(ident.startswith(v) for v in ids)==1
                and IMAGE_ID.fullmatch(image) and state=="running"
                and isinstance(started,str) and re.fullmatch(r"[0-9TZ:.+-]{10,40}",started)
                and project==config["name"] and label==service,
                "running container state or scope changed")
        rows.append({"id":ident,"image":image,"started_at":started})
    require(len({row["id"] for row in rows}) == len(ids), "duplicate running container identity")
    return sorted(rows,key=lambda row:row["id"])


def validated_probe(raw, expected):
    """Accept only the exact requested result inventory and safe versions."""
    require(len(raw) <= 128*1024, "oversized runtime verification output")
    rows = json.loads(raw)
    require(isinstance(rows,list) and len(rows)==len(expected), "incomplete runtime verification result")
    unmatched = list(expected)
    output = []
    for row in rows:
        require(isinstance(row,dict) and set(row) <= {"package","member","expected","actual","status"},
                "invalid runtime verification result")
        key = {k:row[k] for k in ("package","member","expected") if k in row}
        require(key in unmatched and row.get("status") in ("MATCH","DRIFT","UNKNOWN"),
                "unexpected runtime verification package")
        actual = row.get("actual")
        require(actual is None or isinstance(actual,str) and STABLE.fullmatch(actual),
                "invalid runtime verification version")
        require(row["status"]!="MATCH" or actual==key["expected"], "inconsistent runtime verification status")
        unmatched.remove(key)
        output.append({**key,"actual":actual,"status":row["status"]})
    return output


def check_running_stages(document, load, python, npm, read, *, automatic_python=None, locked_python=None):
    """Read-only installed drift receipt. Never builds or starts a container.

    Image-only mappings remain NOT_CHECKED; they do not contribute a
    green runtime verdict. Reconcile stage/container state after probing.
    """
    automatic_python = automatic_python or {}
    locked_python = locked_python or {}
    prepared = prepare_stages(document,load,python,npm,locked_python=locked_python)
    results=[]
    for stage,mapping,config,running in prepared:
        for check in mapping["verify"]:
            service=check["service"]
            row={"stage":stage,"project":config["name"],"service":service,
                 "status":"NOT_CHECKED","containers":[]}
            results.append(row)
            if service in mapping.get("image_only",[]):
                continue
            try:
                current,current_running=load(mapping)
                require(current==config and set(current_running)==set(running), "stage selection changed")
                before=running_service_snapshot(mapping,config,service,read)
                for container in before:
                    checks=[]
                    for program,args,expected in verification_probes(check,python,npm,automatic_python,locked_python,report=True):
                        raw=read(["docker","exec",container["id"],program,*args])
                        checks.extend(validated_probe(raw,expected))
                    require(checks,"no installed version checks")
                    container["packages"]=checks
                after=running_service_snapshot(mapping,config,service,read)
                current,current_running=load(mapping)
                require([{k:v for k,v in c.items() if k!="packages"} for c in before]==after
                        and current==config and set(current_running)==set(running),"runtime changed during observation")
                statuses={p["status"] for c in before for p in c["packages"]}
                row.update(containers=before,status="UNKNOWN" if "UNKNOWN" in statuses else "DRIFT" if "DRIFT" in statuses else "MATCH")
            except (OSError,subprocess.SubprocessError,ValueError,KeyError,TypeError):
                row["status"]="UNKNOWN"
    # Reconcile every service at the end of the complete observation,
    # not only immediately after each individual interpreter probe.
    for stage,mapping,config,running in prepared:
        selected=[row for row in results if row["stage"]==stage]
        try:
            current,current_running=load(mapping)
            require(current==config and set(current_running)==set(running),"stage selection changed")
            for row in selected:
                if row["status"] in ("MATCH","DRIFT"):
                    snapshot=running_service_snapshot(mapping,config,row["service"],read)
                    require([{k:v for k,v in c.items() if k!="packages"} for c in row["containers"]]==snapshot,
                            "runtime changed during observation")
        except (OSError,subprocess.SubprocessError,ValueError,KeyError,TypeError):
            for row in selected:
                row.update(status="UNKNOWN",containers=[])
    states={r["status"] for r in results}
    status="UNKNOWN" if "UNKNOWN" in states else "DRIFT" if "DRIFT" in states else "PARTIAL" if "NOT_CHECKED" in states else "MATCH"
    return {"status":status,"runtime_only":True,"stage_acceptance":False,"mutation":False,"services":results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("preflight", "update", "check"))
    parser.add_argument("--config", required=True)
    parser.add_argument("--project", default=".")
    parser.add_argument("--py-dir", default=".")
    parser.add_argument("--fe-dir", default=".")
    args = parser.parse_args()
    root = Path(args.project).resolve()
    try:
        if args.config == "none":
            if args.action=="check":
                print(json.dumps({"status":"NOT_APPLICABLE","stage_acceptance":False,"mutation":False,"services":[]}))
                raise SystemExit(2)
            print("framework: Docker runtime SKIPPED (explicit non-Docker project)")
            return
        path = root / args.config
        require(path.is_file(), "configure the owned development runtime in " + args.config + " (see upstream/framework-updates.md)")
        before = observation_inputs(root,path,args.py_dir,args.fe_dir) if args.action=="check" else None
        document = read_json(path)
        mappings = [mapping for _, mapping in stage_mappings(document)]
        # Never print the expanded config: it can contain environment secrets.
        def read(command):
            return subprocess.check_output(command, cwd=root, text=True, stderr=subprocess.DEVNULL, timeout=30)
        def run(command):
            subprocess.run(command, cwd=root, check=True)
        def load(mapping):
            # Validate selection syntax before executing even read-only Compose commands.
            compose = strings(mapping.get("compose"), "compose argv")
            require(compose[:2] == ["docker", "compose"] and len(compose[2:]) % 2 == 0
                    and all(x in {"-p", "--project-name", "-f", "--file", "--env-file", "--profile", "--project-directory"} for x in compose[2::2]), "invalid Compose selection")
            config = json.loads(read([*compose, "config", "--format", "json"]))
            running = read([*compose, "ps", "--services", "--status", "running"]).split()
            # A paused or transitional service is not an inactive stage
            # and cannot be safely restarted by the ordinary updater.
            for state in ("paused", "restarting", "removing"):
                unstable = set(read([*compose, "ps", "--services", "--status", state]).split())
                require(not unstable.intersection(set(mapping.get("restart", [])) | set(mapping.get("image_only", []))),
                        "selected service is not in a stable running/stopped state")
                running.extend(unstable)
            return config, running
        python, npm = expected_pins(root, args.py_dir, args.fe_dir, check_lock=args.action != "preflight")
        automatic, locked = python_lock_checks(root, args.py_dir, mappings, check_lock=args.action != "preflight")
        if args.action == "check":
            result=check_running_stages(document,load,python,npm,read,automatic_python=automatic,locked_python=locked)
            if observation_inputs(root,path,args.py_dir,args.fe_dir)!=before:
                result.update(status="UNKNOWN",services=[])
            result["input_sha256"]=before
            result["observed_at"]=datetime.now(timezone.utc).isoformat(timespec="seconds")
            print(json.dumps(result,indent=2,sort_keys=True))
            raise SystemExit(0 if result["status"]=="MATCH" else 1 if result["status"]=="DRIFT" else 2)
        execute_stages(document, load, python, npm, run, preflight=args.action == "preflight",
                       automatic_python=automatic, locked_python=locked,
                       inspect_image=lambda image: read(["docker", "image", "inspect", "--format", "{{.Id}}", image]).strip(),
                       guard_mounts=lambda mapping, config, allow_selected: guard_dependency_consumers(
                           mapping, config, read, allow_selected=allow_selected),
                       project_root=root)
    except (ValueError, OSError, subprocess.SubprocessError, KeyError, TypeError) as exc:
        # Do not dump expanded Compose config or arbitrary command arguments.
        msg = str(exc) if isinstance(exc, ValueError) and not isinstance(exc, json.JSONDecodeError) else type(exc).__name__
        if args.action=="check":
            # UNKNOWN always says why (stdout stays the one JSON document).
            print(json.dumps({"status":"UNKNOWN","reason":msg,"stage_acceptance":False,"mutation":False,"services":[]}))
            print("framework: runtime check UNKNOWN: " + msg, file=sys.stderr)
            raise SystemExit(2)
        print("framework: runtime update failed: " + msg, file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
