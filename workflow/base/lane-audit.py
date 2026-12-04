"""Read-only Git lane capacity and evidence triage. Never creates/removes a checkout."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

BUDGET = 3
FIELDS = ("owner", "plan", "stage", "created_at", "last_verified_at", "expires_at", "disposition")


def git(path, *args):
    result = subprocess.run(
        ["git", "-C", str(path), "-c", "core.fsmonitor=false", *args],
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"},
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
        "path": str(path), "kind": kind, "head": raw.get("HEAD"),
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
        mtimes = [p.stat().st_mtime for p in (metadata / "HEAD", metadata / "index", metadata / "logs/HEAD") if p.is_file()]
        if mtimes:
            age = max(0, int(now - max(mtimes)))
            result["git_metadata_age_seconds"] = age
            if result["freshness"] == "unknown":
                result["freshness"] = "recent_metadata" if age <= 3600 else "quiet_or_unobserved"
        if detail:
            status = git(path, "status", "--porcelain=v1", "-z", "--untracked-files=normal", "--ignored=matching")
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


def inventory(project, copies=(), scan_roots=(), claims=None, detail=False, min_free_gib=0):
    project = Path(git(project, "rev-parse", "--show-toplevel").strip()).resolve()
    canonical = common(project)
    raw = tree_rows(project)
    primary = Path(raw[0]["worktree"]).resolve()
    groups = {canonical}
    rows = [(item, "linked") for item in raw]
    issues = []
    candidates = [Path(p) for p in copies]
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
            if copy.is_symlink() or not copy.is_dir() or not (copy / ".git").exists():
                raise ValueError
            identity = common(copy)
            if identity not in groups:
                groups.add(identity)
                rows.extend((item, "independent") for item in tree_rows(copy))
        except (OSError, subprocess.SubprocessError, ValueError):
            issues.append("declared_copy_unavailable")
    now = time.time()
    claims = claims or {}
    items = [describe(row, kind, claims.get(str(Path(row["worktree"]).resolve())), primary, detail, now) for row, kind in rows]
    count = len(items)
    free = shutil.disk_usage(primary).free
    incomplete = bool(issues or any(item.get("unavailable") for item in items))
    claim_gaps = sum(item["claim"] not in ("primary", "recorded") for item in items)
    admission = count < BUDGET and not incomplete and not claim_gaps and free >= min_free_gib * 1024**3
    return {
        "budget": BUDGET, "count": count, "independent_databases": len(groups)-1,
        "capacity": "over_budget" if count > BUDGET else "full" if count == BUDGET else "approaching" if count == BUDGET-1 else "available",
        "admit_another": admission, "inventory_incomplete": incomplete,
        "claim_gaps": claim_gaps, "free_bytes": free, "issues": issues,
        "detail": detail, "remote_tracking_refs_are_not_live_proof": True,
        "discovery": "local worktrees and explicitly declared copies only",
        "worktrees": items,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default=".")
    parser.add_argument("--copy", action="append", default=[])
    parser.add_argument("--scan-root", action="append", default=[])
    parser.add_argument("--claims", type=Path)
    parser.add_argument("--detail", action="store_true")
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
        result = inventory(args.project, args.copy, args.scan_root, claims, args.detail, args.min_free_gib)
    except (OSError, subprocess.SubprocessError, ValueError):
        print(json.dumps({"status": "unavailable", "admit_another": False}))
        return 2
    if args.summary:
        result.pop("worktrees", None)
    print(json.dumps(result, indent=2, ensure_ascii=True))
    return 1 if args.admit and not result["admit_another"] else 0


if __name__ == "__main__":
    sys.exit(main())
