#!/usr/bin/env python3
"""What the scripts of one page weigh, by package, and which file of ours brings each of them in.

  cd apps/<app> && pnpm exec next analyze --output && pnpm exec next analyze export > /tmp/analyze.jsonl
  page-weight.py /tmp/analyze.jsonl '/[locale]/contact' [text in a path ...] [--fail-kb N]

Needs Next 16 with Turbopack. The sum is what the browser loads with the page; what `import()` brings later is not in it. Each text names a package or a
file, and the answer is the chain of imports from our own code to it. Exit code 1 with `--fail-kb` when the page weighs more, 2 when there is no such page.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict, deque
from pathlib import Path


def read(lines) -> dict:
    found = {"parts": [], "groups": [], "modules": {}, "routes": set()}
    for line in lines:
        if not line.strip():
            continue
        row = json.loads(line)
        kind = row.get("type")
        if kind == "module":
            found["modules"][row["ident"]] = row.get("dependencies") or {}
        elif kind == "route":
            found["routes"].add(row["route"])
        elif kind in ("part", "group"):
            found[kind + "s"].append(row)
    return found


def package(path: str) -> str:
    inside = re.findall(r"node_modules/((?:@[^/]+/)?[^/@.][^/]*)/", path)
    return inside[-1] if inside else path.replace("[project]/", "").split("/src/")[0]


def weigh(found: dict, route: str) -> tuple[Counter, Counter] | None:
    """Compressed bytes by package and by file; None when no route ends so."""
    groups = [g for g in found["groups"] if g.get("route", "").endswith(route)]
    parts = [p for p in found["parts"] if p.get("route", "").endswith(route)]
    if not parts:
        return None
    first = {
        output if isinstance(output, str) else output.get("filename")
        for group in groups if group["kind"] in ("bootstrap", "render_dependent") for output in group["outputs"]
    }
    packages, files = Counter(), Counter()
    for part in parts:
        if part["filename"] in first and part["filename"].endswith(".js"):
            packages[package(part["source_path"])] += part["compressed_size"]
            files[part["source_path"]] += part["compressed_size"]
    return packages, files


def short(module: str) -> str:
    return re.sub(r"\[project\]/(node_modules/\.pnpm/[^/]+/node_modules/)?", "", module.split(" [app-client]")[0])[:120]


def brought_in(modules: dict, text: str) -> list[str] | None:
    """The shortest chain from a file of ours to the first module whose path holds `text`; None when the browser has none, [] when nothing of ours leads there."""
    users = defaultdict(set)
    for name, needs in modules.items():
        if "app-client" in name:
            for other in needs.get("sync", []):
                users[other].add(name)
    start = next((name for name in modules if text in name and "app-client" in name), None)
    if start is None:
        return None
    seen, line = {start: None}, deque([start])
    while line:
        module = line.popleft()
        if "node_modules" not in module.split(" [")[0]:
            chain = []
            while module:
                chain.append(short(module))
                module = seen[module]
            return chain
        for user in sorted(users.get(module, ())):
            if user not in seen:
                seen[user] = module
                line.append(user)
    return []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("export", type=Path)
    parser.add_argument("route")
    parser.add_argument("text", nargs="*")
    parser.add_argument("--fail-kb", type=int)
    args = parser.parse_args(argv)
    with args.export.open() as lines:
        found = read(lines)
    weight = weigh(found, args.route)
    if weight is None:
        print(f"no route ends with {args.route}; there are:\n" + "\n".join(sorted(found["routes"])), file=sys.stderr)
        return 2
    packages, files = weight
    total = sum(packages.values())
    print(f"{total // 1024} KB compressed come with {args.route}")
    for name, size in packages.most_common(20):
        print(f"{size // 1024:6} KB  {name}")
    print("\nthe largest files")
    for name, size in files.most_common(8):
        print(f"{size // 1024:6} KB  {name.replace('[project]/', '').split('node_modules/')[-1]}")
    for text in args.text:
        chain = brought_in(found["modules"], text)
        print(f"\n{text}: " + ("not in the browser's code" if chain is None else "brought in by" if chain else "no file of ours leads to it"))
        for step in chain or []:
            print("   ", step)
    return 1 if args.fail_kb is not None and total > args.fail_kb * 1024 else 0


if __name__ == "__main__":
    sys.exit(main())
