"""Read-only Git lane capacity and evidence triage. Never creates/removes a checkout."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
from fnmatch import fnmatchcase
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


def git(path, *args):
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
        capture_output=True, timeout=30, check=True,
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


def describe(raw, kind, claim, primary, detail, now):
    path = Path(raw["worktree"]).resolve()
    result = {
        "path": str(path), "kind": kind, "deletion_authorized": False, "head": raw.get("HEAD"),
        "branch": raw.get("branch"), "locked": "locked" in raw,
        "prunable": "prunable" in raw, "bare": "bare" in raw,
        "claim": "primary" if path == primary else "missing",
        "freshness": "unknown", "disposition": "review_required",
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
    # A submodule's first worktree can be reported as its common metadata
    # directory. When this is the actual primary checkout, normalize it.
    if not rows[0].get("bare") and Path(git(project, "rev-parse", "--absolute-git-dir").strip()).resolve() == common(project):
        rows[0]["worktree"] = str(project)
    return rows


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
        or set(doc) - {"schema", "owner", "coverage_confirmed", "canonical", "copy_roots", "copies", "known_minimum"}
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
    return {"canonical": canonical, "roots": roots, "copies": [_absolute_path(v) for v in doc["copies"]],
            "known_minimum": minimum, "owner": doc["owner"]}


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
    candidates = [Path(p) for p in copies]
    if declaration is not None:
        discovered, scan_issues = _declared_candidates(declaration["roots"])
        candidates += declaration["copies"] + discovered
        issues.extend(scan_issues)
    for root in scan_roots:
        root = Path(root)
        try:
            if not root.is_dir() or root.is_symlink():
                raise ValueError
            candidates += [p for p in root.iterdir() if p.is_dir() and not p.is_symlink() and (p / ".git").exists()]
        except (OSError, ValueError):
            issues.append("declared_scan_root_unavailable")
    for copy in sorted(set(candidates)):
        try:
            if copy.is_symlink() or not copy.is_dir() or (copy / ".git").is_symlink() or not (copy / ".git").exists():
                raise ValueError
            if Path(git(copy, "rev-parse", "--show-toplevel").strip()).resolve() != copy.resolve():
                raise ValueError("declared copy is not a repository root")
            identity = common(copy)
            if identity not in groups:
                groups.add(identity)
                rows.extend((item, "independent") for item in _physical_tree_rows(copy.resolve()))
        except (OSError, subprocess.SubprocessError, ValueError):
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
        "capacity": "unknown" if incomplete else _observed_capacity(count),
        "observed_capacity": _observed_capacity(count),
        "coverage": "owner_declared" if declaration is not None else "undeclared",
        "canonical_checkout": str(project),
        "local_capacity_candidate": local_candidate,
        "admit_another": False, "inventory_incomplete": incomplete,
        "remote_status": "not_verified",
        "claim_gaps": claim_gaps, "free_bytes": free, "issues": issues,
        "detail": detail, "remote_tracking_refs_are_not_live_proof": True,
        "deletion_authorized": False,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "discovery": "local worktrees and explicitly declared copies only",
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


def relation(canonical, main, oid, cache, patch_equivalence=False):
    if oid in cache:
        return cache[oid]
    exists = exit_code(canonical, "cat-file", "-e", oid + "^{commit}")
    if exists != 0:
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
                    rows.append((Path(source).resolve(), state, ident[:12]))
    return rows


def mount_fence(path, mounts):
    path = Path(path).resolve()
    direct = []
    parents = []
    for source, state, ident in mounts:
        if source == path or source.is_relative_to(path):
            direct.append({"id": ident, "state": state})
        elif path.is_relative_to(source):
            # A host-wide monitoring mount is not evidence of a live
            # application checkout; it still merits explicit review.
            parents.append({"id": ident, "state": state})
    return {
        "direct_running": sum(row["state"] in ("running", "paused", "restarting") for row in direct),
        "direct_other": sum(row["state"] not in ("running", "paused", "restarting") for row in direct),
        "parent_mounts_review": len(parents), "consumers": direct[:32],
    }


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
            if row.get("unavailable") or not snapshot["main"]:
                continue
            metadata = Path(git(path, "rev-parse", "--absolute-git-dir").strip())
            common_dir = Path(row["common_dir"])
            locks = ("index.lock", "HEAD.lock", "locked", "rebase-apply", "rebase-merge",
                     "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_LOG")
            row["git_operation_signals"] = sorted({name for name in locks
                                                   if (metadata / name).exists() or (common_dir / name).exists()})
            row["shallow"] = git(path, "rev-parse", "--is-shallow-repository").strip() == "true"
            row["detached"] = row.get("branch") is None
            if str(common_dir) not in refs_by_store:
                refs_by_store[str(common_dir)] = [v for v in local_refs(path, row["head"]) if v[0] != "HEAD"]
            refs = refs_by_store[str(common_dir)] + [("HEAD", row["head"])]
            findings = []
            for name, oid in refs:
                exact = snapshot["verified"] and snapshot["refs"].get(name) == oid
                if name.startswith("refs/heads/") or name == "HEAD":
                    state = relation(canonical, snapshot["main"], oid, refs_cache, patch_equivalence)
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
            logs = git(path, "reflog", "--all", "--format=%H", f"--max-count={MAX_REFLOG+1}").splitlines()
            row["reflog_coverage_bounded"] = len(logs) > MAX_REFLOG
            known = {f["oid"] for f in findings}
            unknown = sorted(set(logs[:MAX_REFLOG]) - known)
            row["reflog_risk_oids"] = [
                oid for oid in unknown if OID.fullmatch(oid)
                and relation(canonical, snapshot["main"], oid, refs_cache) != "in_main"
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
        print(json.dumps(result, indent=2, ensure_ascii=True))
    return 1 if args.admit and not result["admit_another"] else 0


if __name__ == "__main__":
    sys.exit(main())
