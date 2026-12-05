"""Read-only Git lane capacity and evidence triage. Never creates/removes a checkout."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
from fnmatch import fnmatchcase
from urllib.parse import urlsplit, unquote
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import time

BUDGET = 3
FIELDS = ("owner", "plan", "stage", "created_at", "last_verified_at", "expires_at", "disposition")


def git(path, *args, input_bytes=None):
    # Explicit trusted repository roots; do not inherit a caller's Git
    # directory/index/object overrides or implicitly fetch missing objects.
    env = {k: v for k, v in os.environ.items() if k not in (
        "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    )}
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0",
               GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1")
    result = subprocess.run(
        ["git", "-C", str(path), "-c", "core.fsmonitor=false", "-c", "protocol.ext.allow=never",
         *([] if args[0] == "ls-remote" else ["-c", "protocol.allow=never"]), *args],
        env=env,
        input=input_bytes, capture_output=True, timeout=30, check=True,
    )
    return result.stdout.decode("utf-8", errors="surrogateescape")


def common(path):
    return Path(git(path, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()).resolve()


def tree_rows(path):
    rows = []
    item = {}
    for part in git(path, "worktree", "list", "--porcelain", "-z").split("\x00"):
        if not part:
            if item:
                rows.append(item)
                item = {}
            continue
        key, _, value = part.partition(" ")
        if key == "worktree" and item:
            rows.append(item)
            item = {}
        item[key] = value or True
    if item:
        rows.append(item)
    return rows


def utc_value(value):
    try:
        date = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if date.tzinfo is not None:
            return date.timestamp()
    except (AttributeError, TypeError, ValueError, OverflowError):
        pass
    return None


def native_removal_gate(path, metadata, store):
    """Classify the native Git submodule removal restriction, never authorize.

    A deinitialized child may leave an empty modules directory. Git can
    refuse ordinary worktree removal for that directory alone. A missing
    directory does not establish cleanliness or a complete consumer census.
    """
    path, metadata, store = map(Path, (path, metadata, store))
    if metadata == store:
        return "primary_or_independent"
    if metadata.parent != store / "worktrees" or metadata.is_symlink():
        return "unknown_metadata"
    modules = metadata / "modules"
    if modules.is_symlink():
        return "unknown_metadata"
    try:
        modules.stat()
    except FileNotFoundError:
        pass
    except OSError:
        return "unknown_metadata"
    else:
        return "per_worktree_modules_metadata" if modules.is_dir() else "unknown_metadata"
    for item in git(path, "ls-files", "--stage", "-z").split("\x00"):
        if not item.startswith("160000 "):
            continue
        meta, sep, name = item.partition("\t")
        rel = Path(name)
        if not sep or not name or rel.is_absolute() or ".." in rel.parts or meta.split()[-1] != "0":
            return "unknown_gitlink"
        child = path / rel
        if any(path.joinpath(*rel.parts[:i]).is_symlink() for i in range(1, len(rel.parts)+1)):
            return "unknown_gitlink"
        # lstat detects broken metadata symlinks as well.
        try:
            marker = (child / ".git").lstat()
        except FileNotFoundError:
            continue
        except OSError:
            return "unknown_gitlink"
        return "initialized_gitlink"
    return "no_submodule_blocker_observed"


def describe(raw, kind, claim, primary, detail, now):
    path = Path(raw["worktree"]).resolve()
    result = {
        "path": str(path), "kind": kind, "deletion_authorized": False, "head": raw.get("HEAD"),
        "branch": raw.get("branch"), "locked": "locked" in raw,
        "prunable": "prunable" in raw, "bare": "bare" in raw,
        "claim": "primary" if path == primary else "missing",
        "freshness": "unknown", "disposition": "review_required",
        "native_remove_gate": "unknown_metadata",
    }
    if path != primary and isinstance(claim, dict):
        dates = {k: utc_value(claim.get(k)) for k in FIELDS[3:6]}
        if (all(str(claim.get(k, "")).strip() for k in FIELDS)
            and all(v is not None for v in dates.values())
            and dates["created_at"] <= dates["last_verified_at"] <= now
            and dates["created_at"] < dates["expires_at"]):
            result["claim"] = "expired" if dates["expires_at"] <= now else "recorded"
            result["owner"] = str(claim["owner"])
            result["plan"] = str(claim["plan"])
            result["verified_activity_age_seconds"] = max(0, int(now - dates["last_verified_at"]))
            result["freshness"] = "recent_verified" if now - dates["last_verified_at"] <= 3600 else "idle_review"
        else:
            result["claim"] = "incomplete"
    try:
        if not path.is_dir() or raw.get("bare") or raw.get("prunable"):
            result["unavailable"] = True
            return result
        metadata = Path(git(path, "rev-parse", "--absolute-git-dir").strip())
        result["common_dir"] = str(common(path))
        result["native_remove_gate"] = native_removal_gate(path, metadata, Path(result["common_dir"]))
        result["device"] = path.stat().st_dev
        result["free_bytes"] = shutil.disk_usage(path).free
        mtimes = [p.stat().st_mtime for p in (metadata / "HEAD", metadata / "index", metadata / "logs/HEAD") if p.is_file()]
        if mtimes:
            age = max(0, int(now - max(mtimes)))
            result["git_metadata_age_seconds"] = age
            if result["freshness"] == "unknown":
                result["freshness"] = "recent_metadata" if age <= 3600 else "quiet_or_unobserved"
        if detail:
            status = git(path, "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=normal", "--ignored=matching")
            entries = [s for s in status.split("\x00") if s]
            result["dirty_or_untracked"] = sum(not s.startswith("!! ") for s in entries)
            result["ignored_entries"] = sum(s.startswith("!! ") for s in entries)
            refs = git(path, "for-each-ref", "--format=%(objectname)", "refs/heads").splitlines()
            refs = sorted(set(refs + ([raw["HEAD"]] if raw.get("HEAD") else [])))
            # All local branch tips and detached HEAD. Local remote-tracking
            # refs are only a signal, not evidence of current remote backup.
            result["local_tips_not_in_tracking_refs"] = sum(
                bool(git(path, "rev-list", "-1", tip, "--not", "--remotes").strip()) for tip in refs
            )
    except (OSError, subprocess.SubprocessError, ValueError):
        result["unavailable"] = True
    return result


def _physical_tree_rows(project):
    rows = tree_rows(project)
    if not rows:
        raise ValueError("Git worktree inventory empty")
    # Git can report a submodule/separate-git-dir primary as its metadata
    # directory. A linked checkout may be our first observed copy of it.
    # Only replace the reported path after verifying the actual Git root.
    store = common(project)
    if not rows[0].get("bare"):
        candidates = []
        if Path(git(project, "rev-parse", "--absolute-git-dir").strip()).resolve() == store:
            candidates.append(Path(project))
        try:
            value = git(project, "config", "--local", "--get", "core.worktree").strip()
            if value:
                candidates.append(store / value)
        except subprocess.CalledProcessError:
            pass
        candidates.append(Path(rows[0]["worktree"]))
        if store.name == ".git":
            candidates.append(store.parent)
        for candidate in candidates:
            try:
                candidate = candidate.resolve()
                if (candidate.is_dir()
                    and Path(git(candidate, "rev-parse", "--show-toplevel").strip()).resolve() == candidate
                    and Path(git(candidate, "rev-parse", "--absolute-git-dir").strip()).resolve() == store):
                    rows[0]["worktree"] = str(candidate)
                    break
            except (OSError, subprocess.SubprocessError, ValueError):
                continue
    return rows


def normalize_remote(value, checkout):
    """Compare configured source identity, never contact it or retain credentials.

    SSH/SCP/HTTPS spellings of the same host and repository path compare
    equal (default ports only). Case-sensitive repository paths are kept.
    Local paths resolve against the checkout. Unsupported helpers are
    unknown, not foreign.
    """
    if not isinstance(value, str) or not value or len(value) > 4096 or any(ord(c) < 32 or ord(c) == 127 for c in value):
        return None
    if "::" in value:
        return None
    if "://" in value:
        try:
            parsed = urlsplit(value)
            if parsed.query or parsed.fragment:
                return None
            if parsed.scheme == "file" and parsed.netloc in ("", "localhost"):
                path = Path(unquote(parsed.path))
                return ("local", os.path.abspath(path)) if path.is_absolute() and _no_symlink_path(path) else None
            if parsed.scheme not in ("ssh", "http", "https", "git") or not parsed.hostname:
                return None
            port = parsed.port
            default = {"ssh": 22, "http": 80, "https": 443, "git": 9418}[parsed.scheme]
            host = parsed.hostname.lower()
            if port not in (None, default):
                host += ":" + str(port)
            path = parsed.path.strip("/").removesuffix(".git")
            if not path or any(part in ("", ".", "..") for part in path.split("/")):
                return None
            return ("network", host, path)
        except (ValueError, OSError):
            return None
    # Native local paths, including Windows drive-letter syntax, must
    # not be parsed as SCP-style host:path.
    if not Path(value).is_absolute() and not re.match(r"^[A-Za-z]:[\\/]", value):
        scp = re.fullmatch(r"(?:[^@/:\s]+@)?([^/:\s]+):(.+)", value)
        if scp:
            host, path = scp.groups()
            path = path.strip("/").removesuffix(".git")
            if not path or any(part in ("", ".", "..") for part in path.split("/")):
                return None
            return ("network", host.lower(), path)
    try:
        path = Path(checkout) / value
        return ("local", os.path.abspath(path)) if _no_symlink_path(path) else None
    except (OSError, ValueError):
        return None


def configured_identities(checkout, *, strict_credentials=False):
    """Read fetch URL metadata only; do not log or return raw remote URLs."""
    identities = set()
    unknown = False
    for name in git(checkout, "remote").splitlines():
        if not REMOTE.fullmatch(name):
            unknown = True
            continue
        # Do not apply arbitrary url.*.insteadOf rewrites or invoke remote
        # helpers. Explicit owner aliases cover reviewed old/fork endpoints.
        try:
            urls = git(checkout, "config", "--get-all", f"remote.{name}.url").splitlines()
        except subprocess.CalledProcessError:
            unknown = True
            continue
        for value in urls:
            if strict_credentials and "://" in value:
                try:
                    parsed = urlsplit(value)
                    # SSH user names identify accounts, but passwords
                    # and HTTP userinfo can contain access credentials.
                    if parsed.password is not None or (
                        parsed.scheme in ("http", "https") and parsed.username is not None
                    ):
                        unknown = True
                        continue
                except ValueError:
                    unknown = True
                    continue
            identity = normalize_remote(value, checkout)
            if identity is None:
                unknown = True
            else:
                identities.add(identity)
    return identities, unknown


MAX_LOCAL_CHAIN_DEPTH = 8
MAX_LOCAL_CHAIN_NODES = 32


def _no_symlink_path(path):
    """Do not resolve away a symlink on a local source-chain hop."""
    return not any(item.is_symlink() for item in (path, *path.parents))


def _chain_snapshot(path, trusted):
    """Current local Git identity, not proof of remote backup/ownership."""
    path = Path(path)
    if path not in trusted or not _no_symlink_path(path) or not path.is_dir():
        raise ValueError("unadmitted local source path")
    dotgit = path / ".git"
    if not dotgit.exists() or dotgit.is_symlink():
        raise ValueError("unavailable local source metadata")
    if Path(git(path, "rev-parse", "--show-toplevel").strip()) != path:
        raise ValueError("not the declared Git root")
    metadata = Path(git(path, "rev-parse", "--absolute-git-dir").strip())
    store = common(path)
    if not _no_symlink_path(metadata) or not any(
        metadata.is_relative_to(root / ".git") and store.is_relative_to(root / ".git")
        for root in trusted
    ):
        raise ValueError("unadmitted local source metadata")
    head = git(path, "rev-parse", "--verify", "HEAD^{commit}").strip()
    if not OID.fullmatch(head):
        raise ValueError("unavailable local source revision")
    ids, unknown = configured_identities(path, strict_credentials=True)
    st = path.stat()
    return store, head, frozenset(ids), unknown, (st.st_dev, st.st_ino)


def _shared_local_history(left, left_head, right, right_head):
    """Bounded object-only ancestry evidence across a clone hop.

    Either store may be behind or have diverged. Never fetch missing
    objects, compare file names or treat a configured URL as history.
    """
    for path in (left, right):
        try:
            base = git(path, "merge-base", left_head, right_head).strip()
            if OID.fullmatch(base):
                return True
        except subprocess.CalledProcessError:
            pass
    # Diverged independent clones may not contain one another's current
    # tips. Look at at most 16 recent reachable commits on each side.
    left_refs = git(left, "rev-list", "--max-count=16", left_head).splitlines()
    right_refs = git(right, "rev-list", "--max-count=16", right_head).splitlines()
    if set(left_refs).intersection(right_refs):
        return True
    for source, tip, possible in ((left, left_head, right_refs), (right, right_head, left_refs)):
        for oid in possible:
            if OID.fullmatch(oid) and exit_code(source, "merge-base", "--is-ancestor", oid, tip) == 0:
                return True
    return False


def local_chain_identities(checkout, trusted, accepted):
    """Resolve a bounded local-origin chain only inside the declared census.

    No network or config rewriting, no credential strings in results.
    A failed hop, mixed/unknown identity, missing history, race or loop
    remains unknown. The terminal source URL alone cannot prove a hop.
    """
    snapshots = {}
    visited = [0]

    def walk(path, active, depth):
        if depth > MAX_LOCAL_CHAIN_DEPTH or visited[0] >= MAX_LOCAL_CHAIN_NODES or path in active:
            raise ValueError("local source chain bound or cycle")
        visited[0] += 1
        snap = _chain_snapshot(path, trusted)
        if path in snapshots and snapshots[path] != snap:
            raise ValueError("local source changed during identity read")
        snapshots[path] = snap
        store, head, identities, unknown, _ = snap
        if unknown:
            raise ValueError("local source identity unknown")
        if store in {value[0] for value in active.values()}:
            raise ValueError("local source store cycle")
        if not identities and ("local", str(path)) not in accepted:
            raise ValueError("local source has no identity")
        active = {**active, path: snap}
        terminal = set()
        for identity in sorted(identities):
            if identity[0] != "local":
                terminal.add(identity)
                continue
            target = Path(identity[1])
            # A declared canonical bare remote is a terminal local
            # identity, never an arbitrary unobserved checkout.
            if identity in accepted and target not in trusted:
                if not _no_symlink_path(target) or not target.is_dir():
                    raise ValueError("accepted local endpoint unavailable")
                if git(target, "rev-parse", "--is-bare-repository").strip() != "true":
                    raise ValueError("unobserved local checkout")
                target_head = git(target, "rev-parse", "--verify", "HEAD^{commit}").strip()
                if not OID.fullmatch(target_head) or not _shared_local_history(path, head, target, target_head):
                    raise ValueError("local endpoint history not established")
                terminal.add(identity)
                continue
            target_snap = _chain_snapshot(target, trusted)
            if target_snap[3] or not _shared_local_history(path, head, target, target_snap[1]):
                raise ValueError("local source history or identity not established")
            # Recurse even when the intermediate has a matching remote:
            # an additional unknown origin or cycle must not disappear.
            if target in snapshots and snapshots[target] != target_snap:
                raise ValueError("local source changed during identity read")
            snapshots[target] = target_snap
            if identity in accepted and not target_snap[2]:
                terminal.add(identity)  # exact declared canonical root
            else:
                terminal.update(walk(target, active, depth+1))
                if identity in accepted:
                    terminal.add(identity)
        if not terminal:
            raise ValueError("local source identity not established")
        return terminal

    try:
        identities = walk(checkout, {}, 0)
        # Only a complete observation with consistent terminal source
        # identities is a match or foreign exclusion.
        if any(identity in accepted for identity in identities) and any(
            identity not in accepted for identity in identities
        ):
            return set(), True
        if any(_chain_snapshot(path, trusted) != snap for path, snap in snapshots.items()):
            return set(), True
        return identities, False
    except (OSError, subprocess.SubprocessError, ValueError, RuntimeError):
        return set(), True


def _absolute_path(value):
    if not isinstance(value, str) or not value or len(value) > 4096:
        raise ValueError("invalid declared path")
    path = Path(value)
    if not path.is_absolute():
        raise ValueError("inventory paths must be absolute")
    return path


def read_inventory(path):
    """Private project-owned coverage declaration, never inferred from Git."""
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 128 * 1024:
        raise ValueError("inventory declaration unavailable")
    doc = json.loads(path.read_text(encoding="utf-8"))
    if (type(doc) is not dict or not {"schema", "owner", "coverage_confirmed", "canonical", "copy_roots", "copies"} <= set(doc)
        or set(doc) - {"schema", "owner", "coverage_confirmed", "canonical", "copy_roots", "copies", "known_minimum", "remote_aliases"}
        or doc["schema"] != 1 or doc["coverage_confirmed"] is not True
        or type(doc["owner"]) is not str or not doc["owner"].strip()
        or type(doc["copy_roots"]) is not list or len(doc["copy_roots"]) > 64
        or type(doc["copies"]) is not list or len(doc["copies"]) > 4096):
        raise ValueError("inventory coverage not explicitly declared")
    canonical = _absolute_path(doc["canonical"])
    if canonical.is_symlink() or not canonical.is_dir():
        raise ValueError("canonical checkout unavailable")
    roots = []
    for item in doc["copy_roots"]:
        if type(item) is not dict or set(item) != {"path", "patterns"} or type(item["patterns"]) is not list or not 1 <= len(item["patterns"]) <= 32:
            raise ValueError("invalid inventory root")
        patterns = []
        for pattern in item["patterns"]:
            if type(pattern) is not str or not pattern or len(pattern) > 500:
                raise ValueError("invalid inventory pattern")
            parts = pattern.split("/")
            if len(parts) > 4 or any(not part or part in (".", "..") or "**" in part or "\\" in part or ":" in part for part in parts):
                raise ValueError("inventory patterns are bounded relative components")
            patterns.append(parts)
        roots.append((_absolute_path(item["path"]), patterns))
    minimum = doc.get("known_minimum", 1)
    if type(minimum) is not int or not 1 <= minimum <= 100000:
        raise ValueError("invalid declared minimum")
    aliases = doc.get("remote_aliases", [])
    if type(aliases) is not list or len(aliases) > 32:
        raise ValueError("invalid project remote aliases")
    aliases = [normalize_remote(value, canonical) for value in aliases]
    if any(value is None for value in aliases):
        raise ValueError("invalid project remote alias")
    return {"canonical": canonical, "roots": roots, "copies": [_absolute_path(v) for v in doc["copies"]],
            "known_minimum": minimum, "owner": doc["owner"], "remote_aliases": aliases}


def _declared_candidates(roots):
    """Bounded explicit pattern scan; never follow a matched directory symlink."""
    candidates = set()
    issues = []
    visits = 0
    for root, patterns in roots:
        try:
            if root.is_symlink() or not root.is_dir():
                raise ValueError("declared root unavailable")
            for pattern in patterns:
                current = [root]
                for part in pattern:
                    following = []
                    for parent in current:
                        for child in parent.iterdir():
                            visits += 1
                            if visits > 100000:
                                raise ValueError("declared scan exceeds bound")
                            if not fnmatchcase(child.name, part):
                                continue
                            if child.is_symlink():
                                issues.append("declared_pattern_symlink")
                            elif child.is_dir():
                                following.append(child)
                    current = following
                for child in current:
                    if (child / ".git").exists() or (child / ".git").is_symlink():
                        candidates.add(child)
                        if len(candidates) > 4096:
                            raise ValueError("declared copies exceed bound")
        except (OSError, ValueError):
            issues.append("declared_scan_root_unavailable")
    return sorted(candidates), sorted(set(issues))


def _observed_capacity(count):
    return "over_budget" if count > BUDGET else "full" if count == BUDGET else "approaching" if count == BUDGET-1 else "available"


def inventory(project, copies=(), scan_roots=(), claims=None, detail=False, min_free_gib=0, *, declaration=None):
    current = Path(git(project, "rev-parse", "--show-toplevel").strip()).resolve()
    project = current
    if declaration is not None:
        project = Path(git(declaration["canonical"], "rev-parse", "--show-toplevel").strip()).resolve()
        if project != declaration["canonical"].resolve():
            raise ValueError("canonical declaration must name the actual Git root")
        if Path(git(project, "rev-parse", "--absolute-git-dir").strip()).resolve() != common(project):
            raise ValueError("canonical declaration must name the primary checkout")
    canonical = common(project)
    raw = _physical_tree_rows(project)
    primary = Path(raw[0]["worktree"]).resolve()
    groups = {canonical}
    rows = [(item, "linked") for item in raw]
    issues = [] if declaration is not None else ["coverage_not_declared"]
    # Exact paths supplied by an authorized owner are explicit project
    # attestations (also support credential-isolated clones without a remote).
    # Glob/scan discoveries, by contrast, must match stable source identity.
    explicit = {Path(p) for p in copies}
    discovered = set()
    if declaration is not None:
        found, scan_issues = _declared_candidates(declaration["roots"])
        explicit.update(declaration["copies"])
        discovered.update(found)
        issues.extend(scan_issues)
    for root in scan_roots:
        root = Path(root)
        try:
            if not root.is_dir() or root.is_symlink():
                raise ValueError
            for item in root.iterdir():
                if item.is_symlink():
                    issues.append("declared_pattern_symlink")
                elif item.is_dir() and ((item / ".git").exists() or (item / ".git").is_symlink()):
                    discovered.add(item)
        except (OSError, ValueError):
            issues.append("declared_scan_root_unavailable")
    try:
        accepted, canonical_unknown = configured_identities(project)
    except (OSError, subprocess.SubprocessError, ValueError):
        accepted, canonical_unknown = set(), True
    # A local clone created from the actual canonical root is an exact
    # identity match even before a public remote is attached.
    canonical_unknown = canonical_unknown or not accepted
    accepted.add(("local", str(project)))
    if declaration:
        accepted.update(declaration.get("remote_aliases", ()))
    trusted = {Path(os.path.abspath(path)) for path in explicit | discovered | {project}}
    trusted.update(Path(os.path.abspath(row["worktree"])) for row in raw)
    excluded_stores = set()
    unknown_stores = set()
    matched_stores = set()
    attested_stores = set()
    source_boundaries = {}
    # Explicit paths first, so a reviewed no-remote isolated checkout
    # cannot be spuriously reported as an unknown discovery.
    for copy in [*sorted(explicit), *sorted(discovered - explicit)]:
        try:
            if copy.is_symlink() or not copy.is_dir() or (copy / ".git").is_symlink() or not (copy / ".git").exists():
                raise ValueError
            if Path(git(copy, "rev-parse", "--show-toplevel").strip()).resolve() != copy.resolve():
                raise ValueError("declared copy is not a repository root")
            store = common(copy)
            physical = str(copy.resolve())
            if store in groups or store in excluded_stores or store in unknown_stores:
                source_boundaries[physical] = (
                    "project" if store in groups else "foreign" if store in excluded_stores else "unknown"
                )
                continue
            if copy in explicit:
                attested_stores.add(store)
            else:
                identities, unresolved = configured_identities(copy)
                # Local clone chains used to appear as foreign because
                # the immediate origin is a different physical checkout.
                # Follow only exact observed roots, not arbitrary paths.
                if any(identity[0] == "local" and identity not in accepted for identity in identities):
                    identities, chain_unknown = local_chain_identities(
                        Path(os.path.abspath(copy)), trusted, accepted,
                    )
                    unresolved = unresolved or chain_unknown
                if identities & accepted:
                    matched_stores.add(store)
                    if unresolved:
                        issues.append("matched_project_identity_partially_unknown")
                elif unresolved or not identities or canonical_unknown:
                    unknown_stores.add(store)
                    source_boundaries[physical] = "unknown"
                    issues.append("candidate_project_identity_unknown")
                    continue
                else:
                    # A readable non-matching source repository in a mixed
                    # root is not part of the current project's lane budget.
                    excluded_stores.add(store)
                    source_boundaries[physical] = "foreign"
                    continue
            source_boundaries[physical] = "project"
            groups.add(store)
            rows.extend((item, "independent") for item in _physical_tree_rows(copy.resolve()))
        except (OSError, subprocess.SubprocessError, ValueError):
            source_boundaries[str(copy.absolute())] = "unknown"
            issues.append("declared_copy_unavailable")
    now = time.time()
    claims = {str(Path(k).resolve()): v for k, v in (claims or {}).items()}
    items = [describe(row, kind, claims.get(str(Path(row["worktree"]).resolve())), primary, detail, now) for row, kind in rows]
    observed = {item["path"] for item in items}
    count = len(items)
    if str(current) not in observed:
        issues.append("invoking_checkout_not_in_declared_inventory")
    if set(claims) - observed:
        issues.append("claim_paths_not_observed")
    if declaration is not None and count < declaration["known_minimum"]:
        issues.append("below_declared_known_minimum")
    free = shutil.disk_usage(primary).free
    incomplete = bool(issues or any(item.get("unavailable") for item in items))
    claim_gaps = sum(item["claim"] not in ("primary", "recorded") for item in items)
    local_candidate = count < BUDGET and not incomplete and not claim_gaps and free >= min_free_gib * 1024**3
    return {
        "budget": BUDGET, "count": count, "independent_databases": len(groups)-1,
        "identity_coverage": {"owner_attested_stores": len(attested_stores),
                              "remote_matched_stores": len(matched_stores),
                              "foreign_stores_excluded": len(excluded_stores),
                              "unknown_stores": len(unknown_stores)},
        "capacity": "unknown" if incomplete else _observed_capacity(count),
        "observed_capacity": _observed_capacity(count),
        "coverage": "owner_declared" if declaration is not None else "undeclared",
        "canonical_checkout": str(project),
        "source_boundaries": [{"path": path, "scope": scope} for path, scope in sorted(source_boundaries.items())],
        "local_capacity_candidate": local_candidate,
        "admit_another": False, "inventory_incomplete": incomplete,
        "remote_status": "not_verified",
        "native_remove_gate_is_not_retirement_admission": True,
        "claim_gaps": claim_gaps, "free_bytes": free, "issues": issues,
        "detail": detail, "remote_tracking_refs_are_not_live_proof": True,
        "deletion_authorized": False,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "discovery": "local worktrees and explicitly declared copies only",
        "native_remove_gate_counts": dict(sorted(Counter(item["native_remove_gate"] for item in items).items())),
        "worktrees": items,
    }


OID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
REMOTE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,99}")
MAX_REFS = 4096
MAX_REFLOG = 1000


def exit_code(path, *args):
    """Exit status without exposing stderr, remote addresses or payloads."""
    try:
        git(path, *args)
        return 0
    except subprocess.CalledProcessError as exc:
        return exc.returncode
    except (OSError, subprocess.SubprocessError):
        return None


def remote_snapshot(canonical, remote="origin", branch="main", verify=False):
    """An explicit, read-only network observation, never fetch or write refs."""
    canonical = Path(canonical)
    if (not REMOTE.fullmatch(remote) or not REMOTE.fullmatch(branch)
        or remote not in git(canonical, "remote").splitlines()
        or exit_code(canonical, "check-ref-format", "refs/heads/" + branch) != 0):
        raise ValueError("invalid named canonical remote or branch")
    try:
        tracking = git(canonical, "rev-parse", "--verify", f"refs/remotes/{remote}/{branch}").strip()
    except subprocess.CalledProcessError:
        return {"main": None, "remote_main": None, "verified": False,
                "status": "tracking_ref_absent", "refs": {}}
    if not OID.fullmatch(tracking):
        raise ValueError("invalid tracking ref")
    result = {"main": tracking, "remote_main": None, "verified": False,
              "status": "tracking_only", "refs": {}}
    if not verify:
        return result
    try:
        raw = git(canonical, "ls-remote", "--refs", remote, "refs/*")
        refs = {}
        for line in raw.splitlines():
            oid, name = line.split("\t", 1)
            if (not OID.fullmatch(oid) or not name.startswith("refs/")
                or name in refs or len(refs) >= MAX_REFS):
                raise ValueError("remote ref inventory invalid or too large")
            refs[name] = oid
        head = refs.get("refs/heads/" + branch)
        result.update(remote_main=head, status="stale_or_unknown")
        if head == tracking and exit_code(canonical, "cat-file", "-e", head + "^{commit}") == 0:
            result.update(verified=True, status="verified", refs=refs)
    except (OSError, subprocess.SubprocessError, ValueError):
        result.update(status="unavailable")
    return result


def local_refs(path, head):
    raw = git(path, "for-each-ref", "--format=%(objectname)%09%(refname)", "refs/")
    refs = []
    for line in raw.splitlines():
        oid, name = line.split("\t", 1)
        if name.startswith("refs/remotes/"):
            continue
        if not OID.fullmatch(oid) or len(refs) >= MAX_REFS:
            raise ValueError("local ref inventory invalid or too large")
        refs.append((name, oid))
    if isinstance(head, str) and OID.fullmatch(head):
        refs.append(("HEAD", head))
    else:
        raise ValueError("HEAD unavailable")
    return refs


def batch_commit_presence(canonical, oids, cache):
    """Check exact commit expressions in one bounded process, preserving tag peeling.

    Missing/non-commit objects remain unavailable; malformed or incomplete
    responses fail closed. This is local object evidence, not remote backup.
    """
    pending = sorted(set(oids) - cache.keys())
    if not pending:
        return
    if len(pending) > MAX_REFS + MAX_REFLOG + 1 or any(not OID.fullmatch(oid) for oid in pending):
        raise ValueError("invalid or excessive batch object queries")
    queries = [oid + "^{commit}" for oid in pending]
    lines = git(canonical, "cat-file", "--batch-check=%(objectname) %(objecttype)",
                input_bytes=("\n".join(queries) + "\n").encode("ascii")).splitlines()
    if len(lines) != len(pending):
        raise ValueError("incomplete batch object response")
    verified = {}
    for oid, query, line in zip(pending, queries, lines):
        if line == query + " missing":
            verified[oid] = False
        else:
            fields = line.split(" ")
            if len(fields) != 2 or not OID.fullmatch(fields[0]) or fields[1] != "commit":
                raise ValueError("invalid batch object response")
            verified[oid] = True
    cache.update(verified)


def relation(canonical, main, oid, cache, patch_equivalence=False, *, presence=None):
    if oid in cache:
        return cache[oid]
    exists = (presence[oid] if presence is not None
              else exit_code(canonical, "cat-file", "-e", oid + "^{commit}") == 0)
    if not exists:
        result = "object_unavailable_in_canonical"
    else:
        merged = exit_code(canonical, "merge-base", "--is-ancestor", oid, main)
        result = "in_main" if merged == 0 else "not_merged_by_sha" if merged == 1 else "unknown"
        if result == "not_merged_by_sha" and patch_equivalence:
            # Do not equate a merge commit or unrelated root with a cherry.
            try:
                base = git(canonical, "merge-base", main, oid).strip()
                merges = git(canonical, "rev-list", "--count", "--merges", f"{main}..{oid}").strip()
                count = int(git(canonical, "rev-list", "--count", f"{main}..{oid}").strip())
                if base and merges == "0" and 0 < count <= 256:
                    marks = git(canonical, "cherry", main, oid).splitlines()
                    if marks and len(marks) == count and all(line.startswith("- ") for line in marks):
                        result = "patch_equivalent_review"
            except (OSError, subprocess.SubprocessError, ValueError):
                pass
    cache[oid] = result
    return result


def inspect_docker_mounts():
    """Read only bind-source metadata. Do not inspect env, labels or logs."""
    ids = subprocess.run(["docker", "ps", "-aq"], check=True, capture_output=True, text=True, timeout=20).stdout.split()
    if len(ids) > 4096 or any(not re.fullmatch(r"[a-f0-9]{12,64}", v) for v in ids):
        raise ValueError("container inventory outside bounded contract")
    rows = []
    for i in range(0, len(ids), 64):
        raw = subprocess.run(
            ["docker", "inspect", "--format", "{{.Id}}\t{{.State.Status}}\t{{json .Mounts}}", *ids[i:i+64]],
            check=True, capture_output=True, text=True, timeout=35,
        ).stdout
        for line in raw.splitlines():
            ident, state, encoded = line.split("\t", 2)
            mounts = json.loads(encoded)
            for mount in mounts:
                source = mount.get("Source")
                if mount.get("Type") == "bind" and isinstance(source, str) and Path(source).is_absolute():
                    rows.append((Path(source).resolve(), state, ident))
    return rows


def mount_fence(path, mounts):
    path = Path(path).resolve()
    direct = {}
    parents = {}
    direct_count = parent_count = 0
    for source, state, ident in mounts:
        if source == path or source.is_relative_to(path):
            direct_count += 1
            consumer = direct.setdefault(ident, {"id": ident, "state": state, "bind_count": 0})
            consumer["bind_count"] += 1
        elif path.is_relative_to(source):
            # A host-wide monitoring or a superproject mount may serve
            # several Git projects; it is not exclusive checkout ownership.
            parent_count += 1
            consumer = parents.setdefault(ident, {"id": ident, "state": state, "bind_count": 0})
            consumer["bind_count"] += 1
    return {
        "direct_running": sum(row["state"] in ("running", "paused", "restarting") for row in direct.values()),
        "direct_other": sum(row["state"] not in ("running", "paused", "restarting") for row in direct.values()),
        "direct_bind_count": direct_count, "parent_bind_count": parent_count,
        "parent_mounts_review": len(parents), "consumers": list(direct.values())[:32],
        "ancestor_consumers": list(parents.values())[:32],
        "shared_consumers_possible": True,
    }


MAX_GITLINKS = 512
MAX_SUBMODULE_DEPTH = 8


def gitmodule_paths(path):
    """Read declared paths only, not URLs, using Git's config parser."""
    config = path / ".gitmodules"
    if config.is_symlink():
        return set(), "unknown"
    if not config.exists():
        return set(), "absent"
    if not config.is_file() or config.stat().st_size > 256 * 1024:
        return set(), "unknown"
    try:
        raw = git(path, "config", "--no-includes", "--file", str(config),
                  "--null", "--get-regexp", r"^submodule\..*\.path$")
        values = []
        for entry in raw.split("\x00"):
            if not entry:
                continue
            _, sep, value = entry.partition("\n")
            if not sep or not value:
                raise ValueError("invalid submodule declaration")
            values.append(value)
        if len(values) > MAX_GITLINKS or len(values) != len(set(values)):
            raise ValueError("invalid submodule declaration count")
        return set(values), "observed"
    except subprocess.CalledProcessError as exc:
        return (set(), "observed") if exc.returncode == 1 else (set(), "unknown")
    except (OSError, subprocess.SubprocessError, ValueError):
        return set(), "unknown"


def submodule_topology(path):
    """Bounded initialized gitlink traversal; never changes a pin or checkout.

    Child refs are local evidence. Its own approved remote and owner/claim
    must be reconciled independently; a parent remote cannot prove backup
    of a submodule's objects. No ignored file contents are read.
    """
    root = Path(path).resolve()
    remaining = [MAX_GITLINKS]
    seen = set()

    def walk(parent, depth):
        declared, declaration_state = gitmodule_paths(parent)
        links = {}
        incomplete = declaration_state == "unknown"
        for item in git(parent, "ls-files", "--stage", "-z").split("\x00"):
            if not item:
                continue
            meta, _, name = item.partition("\t")
            if not meta.startswith("160000 "):
                continue
            mode, oid, stage = meta.split()
            if not OID.fullmatch(oid) or not name:
                raise ValueError("invalid gitlink inventory")
            if name not in links:
                remaining[0] -= 1
            if remaining[0] < 0:
                incomplete = True
                break
            if stage != "0" or name in links:
                links[name] = {"path": name, "state": "unmerged_gitlink"}
                incomplete = True
                continue
            relative = Path(name)
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError("invalid gitlink path")
            row = {"path": name, "pinned_head": oid, "declared_in_gitmodules": name in declared,
                   "state": "not_initialized", "remote_backup": "not_verified",
                   "deletion_authorized": False}
            links[name] = row
            if name not in declared:
                incomplete = True
            child = parent / relative
            if any((parent.joinpath(*relative.parts[:i])).is_symlink() for i in range(1, len(relative.parts)+1)):
                row["state"] = "unknown_symlink"
                incomplete = True
                continue
            if not ((child / ".git").exists() or (child / ".git").is_symlink()):
                continue
            try:
                if (child / ".git").is_symlink():
                    raise ValueError("unverified metadata symlink")
                if Path(git(child, "rev-parse", "--show-toplevel").strip()).resolve() != child.resolve():
                    raise ValueError("invalid child Git root")
                head = git(child, "rev-parse", "--verify", "HEAD").strip()
                if not OID.fullmatch(head):
                    raise ValueError("invalid submodule HEAD")
                store = str(common(child))
                branch = git(child, "rev-parse", "--abbrev-ref", "HEAD").strip()
                status = git(child, "status", "--porcelain=v1", "-z", "--no-renames",
                             "--untracked-files=normal", "--ignored=matching", "--ignore-submodules=all")
                entries = [entry for entry in status.split("\x00") if entry]
                refs = local_refs(child, head)
                row.update(
                    actual_head=head, common_dir=store,
                    branch=None if branch == "HEAD" else branch,
                    local_refs=[{"ref": ref, "oid": value} for ref, value in refs],
                    dirty_or_untracked=sum(not entry.startswith("!! ") for entry in entries),
                    ignored_entries=sum(entry.startswith("!! ") for entry in entries),
                    state="pinned" if head == oid else "checkout_differs_from_pin",
                    ignored_contents_checked=False, owner_claim_checked=False,
                )
                # An unverified child is preservation evidence even when
                # pinned. Traverse only actual initialized gitlinks.
                if depth >= MAX_SUBMODULE_DEPTH or child.resolve() in seen:
                    row["nested_coverage"] = "bounded_or_repeated"
                    incomplete = True
                    continue
                seen.add(child.resolve())
                nested = walk(child.resolve(), depth+1)
                row["nested"] = nested
                if nested["coverage_incomplete"]:
                    incomplete = True
            except (OSError, subprocess.SubprocessError, ValueError):
                row["state"] = "unknown_checkout"
                incomplete = True
        undeclared_links = sorted(set(links) - declared)
        unmatched = sorted(declared - set(links))
        return {"gitlinks": list(links.values()), "gitmodules_state": declaration_state,
                "declared_without_gitlink": unmatched, "gitlinks_without_declaration": undeclared_links,
                "coverage_incomplete": bool(incomplete or unmatched or undeclared_links)}

    seen.add(root)
    result = walk(root, 0)
    result.update(superproject_checkout=git(root, "rev-parse", "--show-superproject-working-tree").strip() or None,
                  initialized_links_recursive=True, independent_nested_coverage="declared_census_only",
                  deletion_authorized=False)
    return result


def doctor(result, canonical, *, remote="origin", branch="main", verify_remote=False,
           patch_equivalence=False, docker_mounts=False, owner_keep=()):
    """Extend the same inventory; no ref mutation, backup creation or removal."""
    canonical = Path(canonical)
    try:
        snapshot = remote_snapshot(canonical, remote, branch, verify_remote)
    except (OSError, subprocess.SubprocessError, ValueError):
        snapshot = {"main": None, "remote_main": None, "verified": False,
                    "status": "unavailable", "refs": {}}
    mounts = []
    docker_state = "not_requested"
    if docker_mounts:
        try:
            mounts = inspect_docker_mounts()
            docker_state = "observed"
        except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError):
            docker_state = "unavailable"
    pins = {str(Path(v).resolve()) for v in owner_keep}
    result["doctor"] = {"remote_status": snapshot["status"], "tracking_main": snapshot["main"],
                        "remote_main": snapshot["remote_main"], "remote_verified": snapshot["verified"],
                        "remote_ref_count": len(snapshot["refs"]), "docker_coverage": docker_state,
                        "process_handles_checked": False, "deletion_authorized": False}
    refs_cache = {}
    presence = {}
    refs_by_store = {}
    tipset = {oid for ref, oid in snapshot["refs"].items() if ref.startswith("refs/heads/")}
    for row in result["worktrees"]:
        row["deletion_authorized"] = False
        row["owner_keep_explicit"] = row["path"] in pins
        row["mounts"] = mount_fence(row["path"], mounts)
        row["doctor_state"] = "keep_unknown"
        row["requires_owner_review"] = row["claim"] not in ("primary", "recorded")
        path = Path(row["path"])
        try:
            if row.get("unavailable"):
                continue
            metadata = Path(git(path, "rev-parse", "--absolute-git-dir").strip())
            common_dir = Path(row["common_dir"])
            locks = ("index.lock", "HEAD.lock", "locked", "rebase-apply", "rebase-merge",
                     "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_LOG")
            row["git_operation_signals"] = sorted({name for name in locks
                                                   if (metadata / name).exists() or (common_dir / name).exists()})
            row["shallow"] = git(path, "rev-parse", "--is-shallow-repository").strip() == "true"
            row["detached"] = row.get("branch") is None
            row["submodules"] = submodule_topology(path)
            # Even an exact populated pin may contain independent refs,
            # ignored data or an active owner. Always reconcile both ends.
            row["nested_repository_boundaries"] = [
                item for item in result.get("source_boundaries", [])
                if Path(item["path"]) != path and Path(item["path"]).is_relative_to(path)
            ]
            row["submodule_review_required"] = bool(
                row["submodules"]["gitlinks"] or row["submodules"]["superproject_checkout"]
                or row["submodules"]["coverage_incomplete"] or row["nested_repository_boundaries"]
                or row["native_remove_gate"] not in ("primary_or_independent", "no_submodule_blocker_observed")
            )
            if not snapshot["main"]:
                continue  # local topology still reported; source proof unavailable
            if str(common_dir) not in refs_by_store:
                refs_by_store[str(common_dir)] = [v for v in local_refs(path, row["head"]) if v[0] != "HEAD"]
            refs = refs_by_store[str(common_dir)] + [("HEAD", row["head"])]
            # One bounded batch per row, with shared canonical-object
            # evidence reused across rows. Ancestry remains a separate gate.
            logs = git(path, "reflog", "--all", "--format=%H", f"--max-count={MAX_REFLOG+1}").splitlines()
            row["reflog_coverage_bounded"] = len(logs) > MAX_REFLOG
            known = {oid for _, oid in refs}
            unknown = sorted(set(logs[:MAX_REFLOG]) - known)
            batch_commit_presence(canonical,
                                  [oid for name, oid in refs if name.startswith("refs/heads/") or name == "HEAD"]
                                  + unknown, presence)
            findings = []
            for name, oid in refs:
                exact = snapshot["verified"] and snapshot["refs"].get(name) == oid
                if name.startswith("refs/heads/") or name == "HEAD":
                    state = relation(canonical, snapshot["main"], oid, refs_cache, patch_equivalence, presence=presence)
                    backed = snapshot["verified"] and oid in tipset
                elif name.startswith("refs/tags/"):
                    state = "tag_exact_remote" if exact else "tag_unverified_or_divergent"
                    backed = exact
                else:
                    state = "special_ref_review"
                    backed = exact
                findings.append({"ref": name, "oid": oid, "relation": state, "exact_remote_backup": bool(backed)})
            row["refs"] = findings
            counts = dict(Counter(f["relation"] for f in findings))
            row["ref_counts"] = counts
            # Reflogs can contain the only copy of a commit. Bounded scan;
            # missing/truncated coverage is never proof of safety.
            row["reflog_risk_oids"] = [
                oid for oid in unknown if OID.fullmatch(oid)
                and relation(canonical, snapshot["main"], oid, refs_cache, presence=presence) != "in_main"
            ]
            row["reflog_unmerged_or_unavailable"] = len(row["reflog_risk_oids"])
            if row["owner_keep_explicit"] or row["claim"] in ("primary", "recorded") or row["locked"] or row["git_operation_signals"] or row["mounts"]["direct_running"]:
                state = "keep_active_or_protected"
            elif row.get("dirty_or_untracked", 0):
                state = "keep_dirty"
            elif any(f["relation"] in ("special_ref_review", "tag_unverified_or_divergent", "unknown") or
                     (f["relation"] not in ("in_main", "tag_exact_remote") and not f["exact_remote_backup"])
                     for f in findings) or row["reflog_unmerged_or_unavailable"]:
                state = "keep_unique_or_unverified_refs"
            elif row["shallow"] or row["reflog_coverage_bounded"] or not snapshot["verified"]:
                state = "keep_incomplete_evidence"
            elif row["mounts"]["direct_other"] or row["mounts"]["parent_mounts_review"] or docker_state == "unavailable":
                state = "review_runtime_evidence"
            elif row.get("submodule_review_required"):
                state = "review_submodule_or_nested_source_evidence"
            elif row.get("ignored_entries", 0):
                state = "review_preserve_ignored_evidence"
            elif any(f["relation"] not in ("in_main", "tag_exact_remote") for f in findings):
                state = "review_remote_backed_unmerged"
            else:
                state = "review_retirement_candidate"
            row["doctor_state"] = state
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
            row["doctor_state"] = "keep_unknown"
    result["doctor"]["counts"] = dict(sorted(Counter(row["doctor_state"] for row in result["worktrees"]).items()))
    # A candidate is still never authorized to retire. A remote failure
    # also fences admission when an explicitly verified audit was requested.
    if any(row.get("submodules", {}).get("coverage_incomplete") for row in result["worktrees"]):
        result["issues"].append("submodule_topology_incomplete")
        result["inventory_incomplete"] = True
        result["capacity"] = "unknown"
    if ((verify_remote and not snapshot["verified"])
        or (docker_mounts and docker_state != "observed")
        or any(row["doctor_state"] == "keep_unknown" for row in result["worktrees"])):
        result["inventory_incomplete"] = True
        result["capacity"] = "unknown"
    result["remote_status"] = snapshot["status"]
    result["admit_another"] = bool(result["local_capacity_candidate"] and not result["inventory_incomplete"] and snapshot["verified"])
    return result


def markdown_report(result, summary=False):
    lines = ["# Git lane audit", "", f"Checkouts: {result['count']} / {result['budget']}",
             f"Capacity: {result['capacity']}", f"New lane admitted: {result['admit_another']}",
             "Deletion authorized: **no**."]
    if result.get("doctor"):
        report = result["doctor"]
        lines += ["", f"Remote: {report['remote_status']}", f"Docker: {report['docker_coverage']}",
                  "Process/open-file coverage: not checked.", ""]
        lines += [f"- {key}: {value}" for key, value in report["counts"].items()]
    if not summary:
        lines += ["", "## Checkouts", ""]
        for row in result["worktrees"]:
            # JSON representation keeps control characters and newlines escaped.
            lines.append(f"- {json.dumps(row['path'], ensure_ascii=True)}: {row.get('doctor_state', row['disposition'])}; claim={row['claim']}; age={row['freshness']}")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default=".")
    parser.add_argument("--copy", action="append", default=[])
    parser.add_argument("--scan-root", action="append", default=[])
    parser.add_argument("--claims", type=Path)
    parser.add_argument("--inventory", type=Path, help="Private owner-declared canonical checkout and complete copy roots")
    parser.add_argument("--detail", action="store_true")
    parser.add_argument("--doctor", action="store_true", help="Detailed conservative Git/ref/runtime triage")
    parser.add_argument("--verify-remote", action="store_true", help="Explicit read-only remote ref snapshot")
    parser.add_argument("--remote", default="origin")
    parser.add_argument("--integration-branch", default="main")
    parser.add_argument("--patch-equivalence", action="store_true")
    parser.add_argument("--docker-mounts", action="store_true")
    parser.add_argument("--owner-keep", action="append", default=[])
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    parser.add_argument("--summary", action="store_true", help="Omit per-checkout paths and details")
    parser.add_argument("--admit", action="store_true", help="Exit nonzero if a prospective extra lane fails admission")
    parser.add_argument("--min-free-gib", type=float, default=0)
    args = parser.parse_args()
    try:
        if args.min_free_gib < 0 or args.min_free_gib != args.min_free_gib:
            raise ValueError("invalid storage floor")
        claims = json.loads(args.claims.read_text()) if args.claims else {}
        if not isinstance(claims, dict):
            raise ValueError("invalid claim snapshot")
        default_inventory = Path(args.project) / "@workflow/custom/lane-inventory.json"
        declared_path = args.inventory or (default_inventory if default_inventory.exists() or default_inventory.is_symlink() else None)
        declaration = read_inventory(declared_path) if declared_path is not None else None
        result = inventory(args.project, args.copy, args.scan_root, claims, args.detail or args.doctor,
                           args.min_free_gib, declaration=declaration)
        root = Path(result["canonical_checkout"])
        if args.doctor or args.docker_mounts or args.patch_equivalence or args.owner_keep:
            if not result["detail"]:
                raise ValueError("use --doctor for detailed ref/mount checks")
            result = doctor(result, root, remote=args.remote, branch=args.integration_branch,
                            verify_remote=args.verify_remote, patch_equivalence=args.patch_equivalence,
                            docker_mounts=args.docker_mounts, owner_keep=args.owner_keep)
        elif args.verify_remote:
            try:
                snapshot = remote_snapshot(root, args.remote, args.integration_branch, True)
                result["remote_status"] = snapshot["status"]
                result["admit_another"] = bool(result["local_capacity_candidate"] and snapshot["verified"])
                if not snapshot["verified"]:
                    result["inventory_incomplete"] = True
                    result["capacity"] = "unknown"
            except (OSError, subprocess.SubprocessError, ValueError):
                result.update(remote_status="unavailable", inventory_incomplete=True, capacity="unknown", admit_another=False)
    except (OSError, subprocess.SubprocessError, ValueError):
        print(json.dumps({"status": "unavailable", "capacity": "unknown", "inventory_incomplete": True, "admit_another": False}))
        return 2
    if args.format == "markdown":
        print(markdown_report(result, args.summary))
    else:
        if args.summary:
            result.pop("worktrees", None)
            result.pop("canonical_checkout", None)
            result.pop("source_boundaries", None)
        print(json.dumps(result, indent=2, ensure_ascii=True))
    return 1 if args.admit and not result["admit_another"] else 0


if __name__ == "__main__":
    sys.exit(main())
