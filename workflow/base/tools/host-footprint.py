#!/usr/bin/env python3
"""Read-only host/Docker footprint and explicit per-device storage admission.

This is a shared-practice *host operator* tool, NOT a Django app, container sidecar,
CMDOP machine agent, Docker garbage collector or authorization to delete.
No shell, no privileged escalation, no mutations, no Docker prune commands.
An unknown result is never green. Requires Python 3.11+ stdlib and optional
local Docker CLI with operator-granted Docker API access.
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


def main() -> int:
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
