#!/usr/bin/env python3
"""Read-only host/Docker footprint and explicit per-device storage admission.

This is a shared-practice *host operator* tool, NOT a Django app, container sidecar,
CMDOP machine agent, Docker garbage collector or authorization to delete.
No shell, no privileged escalation, no mutations, no Docker prune commands.
An unknown result is never green. Requires Python 3.11+ stdlib and optional
local Docker CLI with operator-granted Docker API access.

  host-footprint [--root PATH ...] [--capacity-only] [--reserve PATH FLOOR BYTES ...] [--cache] [--strict]
  host-footprint kept --root PATH [--root PATH ...] [--today YYYY-MM-DD] [--no-docker] [--json]

`kept` lists kept copies without a live review date (MANIFESTs without or past `review: YYYY-MM-DD`
in text, or a top-level JSON `"review": "YYYY-MM-DD"` string; image archives and restic repositories
under them, rollback/previous/pre-/rescue- Docker tags older than a newer
image of the repository): paths and sizes only. Exit 0 none, 1 listed, 2 nothing listed but discovery incomplete.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_CEILING
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

MAX_OUTPUT_BYTES = 2_000_000
DEFAULT_ROOTS = (".",)
DEFAULT_TIMEOUT = 7.0
SAFE_SUBCOMMANDS = (
    ("docker", "ps", "-a", "--no-trunc", "--format", '{"ID":{{json .ID}},"State":{{json .State}}}'),
    ("docker", "image", "ls", "-a", "--no-trunc", "--format", '{"ID":{{json .ID}}}'),
    ("docker", "volume", "ls", "--format", '{"Name":{{json .Name}}}'),
)
SIZE_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*([KMGT]?i?B|B)\s*$", re.I)
MULTIPLIER = {"B": 1, "KB": 1000, "MB": 10**6, "GB": 10**9,
              "TB": 10**12, "KIB": 1024, "MIB": 1024**2,
              "GIB": 1024**3, "TIB": 1024**4}


def retention_classification(kind: str, facts: dict) -> dict:
    """Describe reviewed retention evidence, never infer facts or grant deletion.

    The caller supplies independently verified facts for one exact resource.
    This is not a Docker inspector, mutation command or replacement for the
    current owner/consumer/rollback gates.
    """
    result = {"classification": "hold", "archive_required": None,
              "deletion_authorized": False}
    if kind == "git_source":
        return {**result, "classification": "git_source_lifecycle"}
    if kind not in {"image", "dependency_volume", "generated_path", "build_cache"}:
        return result
    # Only explicit booleans count. Unknown or omitted facts cannot pass.
    if facts.get("protected") is not False or facts.get("unique") is not False:
        return result
    required = ("owner_bound", "source_and_rebuild_bound", "completed",
                "consumer_coverage_complete", "consumers_clear",
                "retained_evidence_verified", "protected_identities_verified")
    if any(facts.get(name) is not True for name in required):
        return result
    return {**result, "classification": "regenerable_disposable",
            "archive_required": False}


def command(argv: list[str], *, timeout: float = DEFAULT_TIMEOUT) -> dict:
    """Only called for explicitly read-only CLI arguments."""
    start = time.monotonic()
    try:
        result = subprocess.run(argv, capture_output=True, timeout=timeout)
        elapsed = int((time.monotonic() - start) * 1000)
        if len(result.stdout) > MAX_OUTPUT_BYTES:
            return {"state": "unknown", "reason": "output_over_limit",
                    "duration_ms": elapsed}
        if result.returncode:
            # Do not persist stderr: it can contain daemon paths/account hints.
            return {"state": "unknown", "reason": "nonzero_exit",
                    "exit_code": result.returncode, "duration_ms": elapsed}
        return {"state": "ok", "duration_ms": elapsed,
                "output": result.stdout.decode("utf-8", errors="replace")}
    except FileNotFoundError:
        return {"state": "unknown", "reason": "command_not_installed",
                "duration_ms": int((time.monotonic() - start) * 1000)}
    except subprocess.TimeoutExpired:
        return {"state": "unknown", "reason": "timed_out",
                "duration_ms": int((time.monotonic() - start) * 1000)}
    except (OSError, ValueError):
        return {"state": "unknown", "reason": "exec_failed",
                "duration_ms": int((time.monotonic() - start) * 1000)}


def size_bytes(text: str) -> int | None:
    match = SIZE_RE.fullmatch(text)
    if match is None:
        return None
    try:
        return int(Decimal(match.group(1)) * MULTIPLIER[match.group(2).upper()])
    except (InvalidOperation, KeyError):
        return None


def filesystem(path: str, warning: int = 85) -> dict:
    try:
        st = os.stat(path)
        vfs = os.statvfs(path)
        block = vfs.f_frsize or vfs.f_bsize
        total = vfs.f_blocks * block
        used = (vfs.f_blocks - vfs.f_bfree) * block
        available = vfs.f_bavail * block
        if not 0 <= available <= total-used <= total or total<=0:
            raise ValueError("invalid filesystem counters")
        # Match GNU df Use%: non-root usable pool excludes reserved blocks.
        # This matters on ext4; used/total silently underreports pressure.
        pool = used + available
        percent = (100 * used + pool - 1) // pool if pool else None
        return {
            "path": path, "state": "ok", "device_id": st.st_dev,
            "total_bytes": total, "used_bytes": used,
            "available_bytes": available, "used_percent": percent,
            "over_warning": percent is None or percent >= warning,
            "inode_total": getattr(vfs,"f_files",None),
            "inode_available": getattr(vfs,"f_favail",None),
        }
    except (OSError, OverflowError, ZeroDivisionError, AttributeError, ValueError):
        # os.statvfs is Unix-only. Windows without a supported adapter is UNKNOWN.
        return {"path": path, "state": "unknown", "over_warning": None}


def parse_json_lines(result: dict, *, item: str) -> dict:
    if result["state"] != "ok":
        return {**result, "source": item}
    try:
        rows = [json.loads(line) for line in result["output"].splitlines()
                if line.strip()]
        if not all(isinstance(row, dict) for row in rows):
            raise ValueError("not objects")
        return {"state": "ok", "source": item, "duration_ms": result["duration_ms"],
                "rows": rows}
    except (json.JSONDecodeError, ValueError):
        return {"state": "unknown", "source": item, "reason": "invalid_json",
                "duration_ms": result["duration_ms"]}


def docker_inventory(timeout: float) -> dict:
    parts = {}
    for argv, key in zip(SAFE_SUBCOMMANDS, ("containers", "images", "volumes")):
        parts[key] = parse_json_lines(command(list(argv), timeout=timeout), item=key)
    report = {"states": {k: v["state"] for k, v in parts.items()},
              "timing_ms": {k: v["duration_ms"] for k, v in parts.items()}}
    if parts["containers"]["state"] == "ok":
        rows = parts["containers"]["rows"]
        states = {"created","running","paused","restarting","removing","exited","dead"}
        ids = [row.get("ID") for row in rows]
        if (not all(isinstance(i,str) and re.fullmatch(r"[a-f0-9]{64}",i) for i in ids)
            or len(set(ids))!=len(ids)
            or not all(row.get("State") in states for row in rows)):
            report["states"]["containers"]="unknown"
            parts["containers"].update(state="unknown",reason="invalid_container_inventory")
        else:
            report["containers_total"] = len(rows)
            report["container_states"] = dict(sorted(Counter(row["State"] for row in rows).items()))
    if parts["images"]["state"] == "ok":
        rows = parts["images"]["rows"]
        ids = [row.get("ID") for row in rows]
        if not all(isinstance(i,str) and re.fullmatch(r"(?:sha256:)?[a-f0-9]{64}",i) for i in ids):
            report["states"]["images"]="unknown"
            parts["images"].update(state="unknown",reason="invalid_image_inventory")
        else:
            report["image_rows"] = len(rows)
            report["images_unique_id"] = len({i.removeprefix("sha256:") for i in ids})
    if parts["volumes"]["state"] == "ok":
        names = [row.get("Name") for row in parts["volumes"]["rows"]]
        if not all(isinstance(n,str) and n for n in names) or len(names)!=len(set(names)):
            report["states"]["volumes"]="unknown"
            parts["volumes"].update(state="unknown",reason="invalid_volume_inventory")
        else:
            report["volumes_total"] = len(names)
    if any(v != "ok" for v in report["states"].values()):
        report["unknown_reason"] = {
            key: parts[key].get("reason", "not_available")
            for key in parts if parts[key]["state"] != "ok"}
    return report


def builder_cache(builder: str, timeout: float) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}",builder):
        return {"builder": builder[:100], "state": "unknown",
                "reason": "invalid_builder"}
    argv = ["docker", "buildx", "du", "--builder", builder,
            "--format", "{{.Size}}|{{.Reclaimable}}"]
    result = command(argv, timeout=timeout)
    record = {"builder": builder, "state": result["state"],
              "duration_ms": result["duration_ms"],
              "bytes_are_logical_and_not_guaranteed_free_space": True}
    if result["state"] != "ok":
        record["reason"] = result.get("reason")
        return record
    logical, candidate, count = 0, 0, 0
    for line in result["output"].splitlines():
        parts = line.strip().split("|", 1)
        if len(parts) != 2 or parts[1].strip().lower() not in ("true", "false"):
            return {**record, "state": "unknown", "reason": "invalid_cache_row"}
        size = size_bytes(parts[0])
        if size is None:
            return {**record, "state": "unknown", "reason": "invalid_cache_size"}
        logical += size
        count += 1
        if parts[1].strip().lower() == "true":
            candidate += size
    record.update({"records": count, "size_precision": "buildx_display_estimate",
                   "logical_size_sum_bytes": logical,
                   "reclaimable_record_sum_bytes": candidate})
    return record


def parse_reserves(values):
    """Explicit reviewed transaction requirements, not default policy."""
    reserves = {}
    for path,percent,planned in values:
        if (not Path(path).is_absolute() or not re.fullmatch(r"[0-9]{1,2}(?:[.][0-9]{1,3})?",percent)
            or not re.fullmatch(r"[0-9]{1,16}",planned)):
            raise ValueError("invalid absolute reserve path, percentage or byte count")
        path = str(Path(path).resolve(strict=True))
        floor = Decimal(percent)
        if path in reserves or not 0 <= floor < 100:
            raise ValueError("duplicate path or invalid storage floor")
        reserves[path]=(floor,int(planned))
    return reserves


def storage_capacity(filesystem_rows, reserves):
    """Combine planned writes on the same observed device, never double-count free space.

    Retain the maximum declared floor for that device and sum distinct
    declared transaction writes. Unknown or conflicting source samples
    cannot pass. A PASS is a snapshot only, never a reservation.
    """
    if not reserves:
        return {"status":"not_requested","build_authorized":False,"devices":[]}
    by_path = {row["path"]:row for row in filesystem_rows}
    groups = {}
    missing = False
    for path,(floor,planned) in reserves.items():
        row = by_path.get(path,{})
        if row.get("state")!="ok":
            missing=True
            continue
        device=row["device_id"]
        groups.setdefault(device,[]).append((path,floor,planned,row))
    results=[]
    for device,items in sorted(groups.items()):
        totals={v[3]["total_bytes"] for v in items}
        if len(totals)!=1:
            missing=True
            continue
        total=next(iter(totals))
        floor=max(v[1] for v in items)
        planned=sum(v[2] for v in items)
        retained=int((Decimal(total)*floor/100).to_integral_value(rounding=ROUND_CEILING))
        available=min(v[3]["available_bytes"] for v in items)
        shortfall=max(0,retained+planned-available)
        inode_exhaustion=any(v[3].get("inode_total",0) and v[3].get("inode_available")==0 for v in items)
        results.append({"device_id":device,"paths":[v[0] for v in items],"floor_percent":str(floor),
                        "retained_floor_bytes":retained,"planned_write_bytes":planned,
                        "available_bytes":available,"additional_bytes_needed":shortfall,
                        "headroom_after_plan_bytes":available-retained-planned,
                        "inode_exhaustion":bool(inode_exhaustion),
                        "status":"blocked" if shortfall or inode_exhaustion else "capacity_ok"})
    return {"status":"unknown" if missing else "blocked" if any(r["status"]=="blocked" for r in results) else "capacity_ok",
            "build_authorized":False,"devices":results,
            "reservation":False,"coverage":"declared local paths only"}


def snapshot(roots: list[str], builders: list[str], *,
             timeout: float = DEFAULT_TIMEOUT, warning: int = 85,
             cache: bool = False, capacity_only: bool = False, reserves=None) -> dict:
    started = time.monotonic()
    reserves=reserves or {}
    fs = [filesystem(root, warning=warning) for root in dict.fromkeys([*roots,*reserves])]
    docker = {"states":{},"not_requested":True} if capacity_only else docker_inventory(timeout)
    caches = [builder_cache(b, timeout) for b in builders] if cache and not capacity_only else []
    capacity=storage_capacity(fs,reserves)
    missing = (any(d["state"] != "ok" for d in fs)
               or any(v != "ok" for v in docker["states"].values())
               or any(v["state"] != "ok" for v in caches)
               or capacity["status"]=="unknown")
    high = any(d.get("over_warning") is True for d in fs) or capacity["status"]=="blocked"
    return {
        "schema": 1,
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "kind": "non_destructive_operator_diagnostics",
        "filesystem": fs, "docker": docker, "builders": caches,
        "storage_admission":capacity,
        "warning_percent": warning,
        "status": "unknown" if missing else ("warning" if high else "ok"),
        "discovery_incomplete": missing,
        "source_access": "local_operator_Docker_CLI_optional",
        "duration_ms": int((time.monotonic() - started) * 1000),
        "actions_performed": ["read_only_queries"],
        "deletion_authorized": False,
        "limitations": [
            "Stats are a point-in-time estimate; measure per filesystem before and after.",
            "Buildx may round the displayed size of each cache record before summation.",
            "Cache records may share layers. Measure available filesystem space before and after cleanup.",
            "Docker socket grants root-equivalent access; never expose it to app containers.",
            "No exact image/container/volume/mount deletion eligibility is computed.",
            "Container state counts omit AutoRemove and controller behavior. Before a reversible stop, inspect the exact container as described in host/build-host.md.",
            "Expensive docker system df is intentionally NOT called in scheduled mode.",
        ],
    }


MANIFEST_NAMES = ("MANIFEST", "MANIFEST.md", "MANIFEST.txt")
REVIEW_RE = re.compile(r"^review:[ \t]*(\d{4}-\d{2}-\d{2})(?!\d)", re.I | re.M)
ARCHIVE_SUFFIXES = (".tar", ".tar.gz", ".tgz", ".tar.zst", ".tar.xz")
PRUNE_DIRS = (".git", "node_modules")
KEPT_TAG_RE = re.compile(r"rollback|previous|^pre-|^rescue-", re.I)
MANIFEST_READ_BYTES = 256_000
MIN_ARCHIVE_BYTES = 1 << 20  # smaller *.tar files are test fixtures and source, not image archives


def review_state(manifest: Path, today) -> tuple[str, str | None]:
    """('dated'|'past'|'undated'|'unreadable', date) for one MANIFEST; an unparseable date is undated."""
    try:
        with open(manifest, "rb") as stream:
            text = stream.read(MANIFEST_READ_BYTES).decode("utf-8", errors="replace")
    except OSError:
        return "unreadable", None
    # A JSON manifest uses an exact top-level date string. Reject ambiguous
    # duplicate keys, rather than accept whichever review date appeared last.
    def unique_keys(pairs):
        values = {}
        for key, value in pairs:
            if key in values:
                raise ValueError("Duplicate JSON MANIFEST key")
            values[key] = value
        return values

    try:
        payload = json.loads(text, object_pairs_hook=unique_keys)
    except (json.JSONDecodeError, ValueError):
        # Malformed or truncated JSON has unknown retention metadata. It must
        # not pass by accidentally matching a line inside its broken body.
        if text.lstrip().startswith(("{", "[")):
            return "undated", None
        match = REVIEW_RE.search(text)
        value = match.group(1) if match else None
    else:
        value = payload.get("review") if isinstance(payload, dict) else None
        if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return "undated", None
    if value is None:
        return "undated", None
    try:
        date = datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return "undated", None
    return ("past" if date <= today else "dated"), date.isoformat()


def is_archive_name(name: str) -> bool:
    return name.endswith(ARCHIVE_SUFFIXES) or ".oci.tar" in name


def is_restic_repo(names: set[str], path: str) -> bool:
    return ("config" in names and os.path.isdir(os.path.join(path, "data"))
            and os.path.isdir(os.path.join(path, "keys"))
            and not os.path.islink(os.path.join(path, "data")))


def tree_usage(path: str, seen: set, errors: list) -> int:
    """Disk usage (st_blocks) of a tree, symlinks not followed, hard links counted once."""
    total = 0
    try:
        with os.scandir(path) as entries:
            for entry in entries:
                try:
                    st = entry.stat(follow_symlinks=False)
                except OSError:
                    errors.append(entry.path)
                    continue
                if (st.st_dev, st.st_ino) in seen:
                    continue
                seen.add((st.st_dev, st.st_ino))
                total += getattr(st, "st_blocks", 0) * 512 or st.st_size
                if entry.is_dir(follow_symlinks=False):
                    total += tree_usage(entry.path, seen, errors)
    except OSError:
        errors.append(path)
    return total


def scan_kept(roots: list[str], today, min_archive_bytes: int = MIN_ARCHIVE_BYTES) -> dict:
    """MANIFEST review dates and image archives under lab roots. Reads names, sizes and review lines only.

    MANIFEST size_bytes is the disk usage of its directory, excluding .git and node_modules subtrees
    (not walked) and counting nested MANIFEST directories again.
    """
    manifests, archives, errors = [], [], []
    for root in roots:
        root = os.path.abspath(root)
        if not os.path.isdir(root) or os.path.islink(root):
            errors.append(root)
            continue
        seen: set = set()
        usage: dict[str, int] = {}
        found_manifest: dict[str, tuple] = {}   # dir -> (manifest path, state, date)
        dirs_with_archives: list[tuple[str, str, int, str]] = []

        def walk(path: str) -> int:
            total = 0
            try:
                with os.scandir(path) as it:
                    entries = list(it)
            except OSError:
                errors.append(path)
                return 0
            names = {e.name for e in entries}
            for name in MANIFEST_NAMES:
                if name in names and os.path.isfile(os.path.join(path, name)) \
                        and not os.path.islink(os.path.join(path, name)):
                    found_manifest[path] = (os.path.join(path, name),
                                            *review_state(Path(path, name), today))
                    break
            if path != root and is_restic_repo(names, path):
                size = tree_usage(path, seen, errors)
                dirs_with_archives.append((path, "restic_repo", size, path))
                usage[path] = size
                return size
            for entry in entries:
                try:
                    st = entry.stat(follow_symlinks=False)
                except OSError:
                    errors.append(entry.path)
                    continue
                if (st.st_dev, st.st_ino) in seen:
                    continue
                seen.add((st.st_dev, st.st_ino))
                own = getattr(st, "st_blocks", 0) * 512 or st.st_size
                if entry.is_dir(follow_symlinks=False):
                    total += own
                    if entry.name not in PRUNE_DIRS:
                        total += walk(entry.path)
                elif entry.is_file(follow_symlinks=False):
                    total += own
                    if is_archive_name(entry.name) and st.st_size >= min_archive_bytes:
                        dirs_with_archives.append((entry.path, "image_archive", own, path))
                else:
                    total += own
            usage[path] = total
            return total

        walk(root)
        for directory, (manifest, state, date) in sorted(found_manifest.items()):
            if state in ("undated", "past", "unreadable"):
                manifests.append({"kind": "manifest_past_review" if state == "past" else
                                  "manifest_unreadable" if state == "unreadable" else "manifest_without_review",
                                  "path": manifest, "review": date,
                                  "size_bytes": usage.get(directory)})
        for path, kind, size, directory in dirs_with_archives:
            governing = None
            probe = directory
            while True:
                if probe in found_manifest:
                    governing = found_manifest[probe]
                    break
                if probe == root or os.path.dirname(probe) == probe:
                    break
                probe = os.path.dirname(probe)
            if governing is None:
                reason, manifest, date = "no_manifest", None, None
            else:
                manifest, state, date = governing
                reason = {"dated": None, "past": "review_past"}.get(state, "manifest_without_review")
            if reason:
                archives.append({"kind": kind, "path": path, "size_bytes": size,
                                 "reason": reason, "manifest": manifest, "review": date})
    return {"manifests": manifests, "archives": archives, "unreadable": sorted(set(errors))}


def parse_created(text: str):
    """Docker RFC3339 Created (nanoseconds, Z or offset) as an aware datetime, or None."""
    match = re.fullmatch(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d+))?(Z|[+-]\d{2}:\d{2})", text or "")
    if not match:
        return None
    fraction = (match.group(2) or "0")[:6].ljust(6, "0")
    zone = "+00:00" if match.group(3) == "Z" else match.group(3)
    try:
        return datetime.fromisoformat(f"{match.group(1)}.{fraction}{zone}")
    except ValueError:
        return None


def kept_tags(timeout: float) -> dict:
    """Rollback-style tags older than a newer image of the same repository. Read-only Docker CLI."""
    listing = parse_json_lines(command(["docker", "image", "ls", "--no-trunc", "--format",
                                        '{"Repository":{{json .Repository}},"Tag":{{json .Tag}},"ID":{{json .ID}}}'],
                                       timeout=timeout), item="image_tags")
    if listing["state"] != "ok":
        return {"state": "unknown", "reason": listing.get("reason", "not_available"), "tags": []}
    rows = [r for r in listing["rows"] if r.get("Repository") not in (None, "", "<none>")
            and r.get("Tag") not in (None, "", "<none>") and isinstance(r.get("ID"), str)]
    if not rows:
        return {"state": "ok", "tags": []}
    ids = sorted({r["ID"] for r in rows})
    inspected = parse_json_lines(command(["docker", "image", "inspect", "--format",
                                          '{"Id":{{json .Id}},"Created":{{json .Created}},"Size":{{json .Size}}}',
                                          *ids], timeout=timeout), item="image_inspect")
    if inspected["state"] != "ok":
        return {"state": "unknown", "reason": inspected.get("reason", "not_available"), "tags": []}
    meta = {}
    for row in inspected["rows"]:
        created = parse_created(row.get("Created"))
        if not isinstance(row.get("Id"), str) or created is None:
            return {"state": "unknown", "reason": "invalid_inspect", "tags": []}
        meta[row["Id"]] = (created, row.get("Size"))
    if set(ids) - set(meta):
        return {"state": "unknown", "reason": "image_not_inspected", "tags": []}
    newest: dict[str, tuple] = {}
    for r in rows:
        created = meta[r["ID"]][0]
        if r["Repository"] not in newest or created > newest[r["Repository"]][0]:
            newest[r["Repository"]] = (created, r["ID"])
    tags = []
    for r in sorted(rows, key=lambda r: (r["Repository"], r["Tag"])):
        created, size = meta[r["ID"]]
        top_created, top_id = newest[r["Repository"]]
        if KEPT_TAG_RE.search(r["Tag"]) and r["ID"] != top_id and created < top_created:
            tags.append({"kind": "kept_tag", "image": f'{r["Repository"]}:{r["Tag"]}',
                         "created": created.isoformat(timespec="seconds"),
                         "newer_created": top_created.isoformat(timespec="seconds"),
                         "size_bytes": size if isinstance(size, int) else None})
    return {"state": "ok", "tags": tags}


def kept_report(roots: list[str], today, *, docker: bool = True,
                timeout: float = DEFAULT_TIMEOUT, min_archive_bytes: int = MIN_ARCHIVE_BYTES) -> dict:
    files = scan_kept(roots, today, min_archive_bytes)
    tags = kept_tags(timeout) if docker else {"state": "not_requested", "tags": []}
    listed = len(files["manifests"]) + len(files["archives"]) + len(tags["tags"])
    incomplete = bool(files["unreadable"]) or tags["state"] == "unknown"
    return {"schema": 1, "kind": "kept_copies_review_report", "today": today.isoformat(),
            "roots": [os.path.abspath(r) for r in roots], **files,
            "docker": {k: v for k, v in tags.items() if k != "tags"}, "tags": tags["tags"],
            "listed": listed, "discovery_incomplete": incomplete,
            "status": "unknown" if incomplete else ("listed" if listed else "ok"),
            "deletion_authorized": False}


def kept_main(argv: list[str]) -> int:
    """host-footprint kept --root PATH [--root PATH ...] [--today YYYY-MM-DD] [--no-docker] [--json]

    Kept copies without a live review date (host/disk-and-docker.md "Every kept copy has a review date"):
      manifest_without_review / manifest_past_review  MANIFEST, MANIFEST.md or MANIFEST.txt under a root with no
          `review: YYYY-MM-DD` line at a line start, or a JSON MANIFEST's top-level `"review": "YYYY-MM-DD"`
          string (ISO calendar date). Invalid/nested/non-string dates are undated; a date due today is past review;
      image_archive / restic_repo  *.tar, *.tar.gz, *.tgz, *.tar.zst, *.tar.xz, *.oci.tar* files and restic repositories (config + data/ +
          keys/) whose nearest MANIFEST (same directory or a parent up to the root) is missing, undated or past;
      kept_tag  a docker repo:tag whose tag contains rollback/previous or starts with pre-/rescue- and whose image
          is older (Created) than the newest image of the same repository (skipped with --no-docker).
    Archive files under --min-archive-bytes (default 1 MiB) are skipped. Symlinks are not followed; .git and node_modules are not walked. Prints kind, size and path, never content.
    Exit 0 nothing listed, 1 something listed (also when discovery was incomplete; the unreadable paths and
    docker_unknown are still printed), 2 nothing listed and discovery incomplete (unreadable path, Docker
    unavailable) or a usage error.
    """
    parser = argparse.ArgumentParser(prog="host-footprint kept", description=kept_main.__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", action="append", default=[], required=True, help="lab root (repeatable)")
    parser.add_argument("--today", help="YYYY-MM-DD instead of the current UTC date")
    parser.add_argument("--no-docker", action="store_true", help="skip docker image tags")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    parser.add_argument("--min-archive-bytes", type=int, default=MIN_ARCHIVE_BYTES)
    args = parser.parse_args(argv)
    if len(args.root) > 16 or not 0 < args.timeout <= 25:
        parser.error("at most 16 roots; timeout 0-25 seconds")
    try:
        today = (datetime.strptime(args.today, "%Y-%m-%d").date() if args.today
                 else datetime.now(timezone.utc).date())
    except ValueError:
        parser.error("--today must be YYYY-MM-DD")
    report = kept_report(args.root, today, docker=not args.no_docker, timeout=args.timeout,
                         min_archive_bytes=args.min_archive_bytes)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for row in report["manifests"]:
            print(f'{row["kind"]}\t{row["size_bytes"]}\t{row["path"]}' + (f'\treview {row["review"]}' if row["review"] else ""))
        for row in report["archives"]:
            print(f'{row["kind"]}\t{row["size_bytes"]}\t{row["path"]}\t{row["reason"]}')
        for row in report["tags"]:
            print(f'{row["kind"]}\t{row["size_bytes"]}\t{row["image"]}\tcreated {row["created"]}')
        for path in report["unreadable"]:
            print(f"unreadable\t-\t{path}")
        if report["docker"]["state"] == "unknown":
            print(f'docker_unknown\t-\t{report["docker"].get("reason")}')
        print(f'kept: {report["listed"]} listed, status {report["status"]}')
    if report["listed"]:
        return 1
    return 2 if report["discovery_incomplete"] else 0


def main() -> int:
    if sys.argv[1:2] == ["kept"]:
        return kept_main(sys.argv[2:])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", action="append", default=[])
    parser.add_argument("--builder", action="append", default=[])
    parser.add_argument("--capacity-only", action="store_true",help="No Docker CLI or cache queries")
    parser.add_argument("--require-reserve", action="store_true",help="Fail unless an explicit storage requirement is supplied")
    parser.add_argument("--reserve", action="append", nargs=3,default=[],
                        metavar=("ABSOLUTE_PATH","FLOOR_PERCENT","PLANNED_BYTES"),
                        help="Explicit reviewed storage requirements; same-device writes are summed")
    parser.add_argument("--cache", action="store_true",
                        help="Ask BuildKit for read-only cache records; optional daily/weekly")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    parser.add_argument("--warning", type=int, default=85)
    parser.add_argument("--output", type=Path,
                        help="Create private mode-0600 JSON; never overwrite existing file")
    parser.add_argument("--strict", action="store_true",
                        help="Nonzero exit when coverage unknown or a filesystem exceeds warning threshold")
    args = parser.parse_args()
    if not 0 < args.timeout <= 25 or not 1 <= args.warning <= 99:
        parser.error("timeout must be 0-25 seconds and warning 1-99 percent")
    if len(args.root)>16 or len(args.reserve)>16 or len(args.builder)>8 or (args.capacity_only and args.cache):
        parser.error("invalid bounded root/builder selection")
    try:
        reserves=parse_reserves(args.reserve)
        if args.require_reserve and not reserves:
            raise ValueError("explicit reserve required")
    except (ValueError,OSError,RuntimeError):
        parser.error("storage reserve path or requirement unavailable")
    result = snapshot(args.root or ([] if reserves else list(DEFAULT_ROOTS)), args.builder or ["default"],
                      timeout=args.timeout, warning=args.warning, cache=args.cache,
                      capacity_only=args.capacity_only,reserves=reserves)
    if args.output:
        fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if reserves:
        if result["storage_admission"]["status"]=="unknown":
            return 2
        if result["storage_admission"]["status"]=="blocked":
            return 1
    return 2 if args.strict and result["status"] != "ok" else 0


if __name__ == "__main__":
    sys.exit(main())
