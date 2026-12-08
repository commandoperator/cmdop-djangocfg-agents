#!/usr/bin/env python3
"""keep-pull: update a deploy checkout without losing the host-only files listed in its checkout.keep.

  keep-pull [-C CHECKOUT] [--list FILE] [--copy-dir DIR] [--keep-copy] [-- GIT_PULL_ARGS...]
  keep-pull [-C CHECKOUT] [--list FILE] [--copy-dir DIR] [--keep-copy] --commit COMMIT

Why: after a commit untracks a credential file (`git rm --cached .env.secrets` + .gitignore), a plain `git pull`
in a checkout that still has the file deletes it. keep-pull saves every listed file first, then runs
`git pull --ff-only` (or `git checkout COMMIT`, fetching once if COMMIT is not known yet), restores the files and
compares sha256 before and after.

The list (default `@workflow/custom/checkout.keep` in CHECKOUT): one path per line, relative to the checkout,
`#` comments and blank lines ignored. Each path must be a regular file inside the checkout, not a symlink and not
under a symlinked directory.

Safety:
  - refuses to start when a listed file is missing, or when tracked files other than the listed ones have
    uncommitted changes (names them);
  - copies go to a private directory outside the checkout (0700 dir, 0600 files), are hash-checked before Git
    runs; a listed file that is tracked and modified is reset to HEAD only after its copy is verified;
  - on a Git failure the files are restored anyway (exit 2); Git output is not echoed (remote URLs can carry
    tokens), only its exit code;
  - the private copy is removed after success, kept with --keep-copy, and always kept (path printed) on failure.
Output is paths and 12-character sha256 prefixes, never file content.
Exit 0 all files kept with unchanged hashes, 1 a listed file missing or a hash mismatch, 2 refusal or tool error
(bad list, unsafe path, dirty tree, Git failure).
"""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

DEFAULT_LIST = "@workflow/custom/checkout.keep"
GIT_TIMEOUT = 600


class Refusal(Exception):
    """Stop before anything changed; exit 2."""


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def git(checkout: Path, *args: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}  # a credential prompt fails instead of hanging
    return subprocess.run(["git", "-C", str(checkout), *args], capture_output=True, timeout=GIT_TIMEOUT,
                          stdin=subprocess.DEVNULL, env=env)


def read_list(list_path: Path) -> list[str]:
    try:
        text = list_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise Refusal(f"cannot read keep list {list_path}: {exc.strerror}") from None
    paths = []
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#") and line not in paths:
            paths.append(line)
    if not paths:
        raise Refusal(f"keep list {list_path} names no files")
    return paths


def inside(root: Path, path: Path) -> bool:
    return path == root or root in path.parents


def check_path(root: Path, rel: str) -> Path:
    """The absolute path of a listed file, or Refusal when it is unsafe."""
    pure = Path(rel)
    if pure.is_absolute() or ".." in pure.parts or rel.startswith("-"):
        raise Refusal(f"{rel}: must be a relative path inside the checkout")
    target = root / pure
    if not inside(root, Path(os.path.realpath(target.parent))):
        raise Refusal(f"{rel}: its directory resolves outside the checkout")
    if target.is_symlink():
        raise Refusal(f"{rel}: is a symlink")
    if target.exists() and not target.is_file():
        raise Refusal(f"{rel}: is not a regular file")
    if ".git" in pure.parts:
        raise Refusal(f"{rel}: is inside .git")
    return target


def dirty_tracked(root: Path) -> list[str]:
    """Tracked paths with staged or unstaged changes (renames give both names)."""
    result = git(root, "status", "--porcelain=v1", "-z", "--untracked-files=no")
    if result.returncode:
        raise Refusal(f"git status failed (exit {result.returncode})")
    fields = result.stdout.decode("utf-8", "replace").split("\0")
    paths, i = [], 0
    while i < len(fields):
        entry = fields[i]
        i += 1
        if len(entry) < 4:
            continue
        paths.append(entry[3:])
        if entry[0] in "RC":
            paths.append(fields[i])
            i += 1
    return paths


def make_copy_dir(root: Path, parent: str | None) -> Path:
    base = Path(parent).resolve() if parent else None
    copy = Path(tempfile.mkdtemp(prefix="keep-pull.", dir=base)).resolve()
    if inside(root, copy):
        shutil.rmtree(copy)
        raise Refusal("the private copy directory would be inside the checkout; use --copy-dir")
    os.chmod(copy, 0o700)
    return copy


def save(root: Path, rels: list[str], copy: Path) -> dict:
    """Copy each file to copy/NNNN (0600), verify the copy; return rel -> (hash, mode, copy path)."""
    saved = {}
    index = os.open(copy / "paths", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(index, "w", encoding="utf-8") as listing:
        for n, rel in enumerate(rels, 1):
            source = root / rel
            digest = sha256(source)
            dest = copy / f"{n:04d}"
            fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as out, open(source, "rb") as src:
                shutil.copyfileobj(src, out)
            if sha256(dest) != digest:
                raise Refusal(f"{rel}: the private copy does not match the file")
            st = os.lstat(source)
            saved[rel] = (digest, st.st_mode & 0o7777, dest, st.st_uid, st.st_gid)
            listing.write(f"{dest.name}\t{rel}\n")
    return saved


def restore(root: Path, saved: dict) -> list[tuple[str, str, str]]:
    """Put back every file whose content changed or vanished; return (rel, state, short hash) rows."""
    rows = []
    for rel, (digest, mode, copy, uid, gid) in saved.items():
        target = root / rel
        if target.is_file() and not target.is_symlink() and sha256(target) == digest:
            rows.append((rel, "unchanged", digest[:12]))
            continue
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            if not inside(root, Path(os.path.realpath(target.parent))) or target.is_symlink() or target.is_dir():
                rows.append((rel, "not-restored-unsafe-path", digest[:12]))
                continue
            fd, tmp = tempfile.mkstemp(prefix=".keep-pull.", dir=target.parent)
            with os.fdopen(fd, "wb") as out, open(copy, "rb") as src:
                shutil.copyfileobj(src, out)
            os.chmod(tmp, mode)
            try:
                os.chown(tmp, uid, gid)  # keep a service-owned file service-owned when run as root
            except OSError:
                pass
            os.replace(tmp, target)
        except OSError:
            rows.append((rel, "not-restored", digest[:12]))
            continue
        after = sha256(target)
        rows.append((rel, "restored" if after == digest else "mismatch", after[:12]))
    return rows


def resolve_commit(root: Path, commit: str) -> str:
    if not commit or commit.startswith("-"):
        raise Refusal("--commit must name a commit")
    for attempt in range(2):
        result = git(root, "rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}")
        if result.returncode == 0:
            return result.stdout.decode().strip()
        if attempt == 0 and git(root, "fetch", "--quiet").returncode:
            break
    raise Refusal(f"commit {commit} is not known in this checkout (after git fetch)")


def run(args) -> int:
    top = subprocess.run(["git", "-C", args.checkout, "rev-parse", "--show-toplevel"], capture_output=True)
    if top.returncode:
        raise Refusal(f"{args.checkout} is not a Git checkout")
    root = Path(top.stdout.decode().strip()).resolve()
    list_path = Path(args.list) if Path(args.list).is_absolute() else root / args.list
    rels = read_list(list_path)
    for rel in rels:
        check_path(root, rel)
    missing = [rel for rel in rels if not (root / rel).is_file()]
    if missing:
        for rel in missing:
            print(f"keep-pull: missing {rel}")
        print("keep-pull: nothing pulled; restore the missing files or remove them from the list")
        return 1
    others = [p for p in dirty_tracked(root) if p not in rels]
    if others:
        for path in others:
            print(f"keep-pull: uncommitted change {path}")
        raise Refusal("tracked files have uncommitted changes; commit or stash them first")
    target = resolve_commit(root, args.commit) if args.commit else None

    copy = make_copy_dir(root, args.copy_dir)
    try:
        saved = save(root, rels, copy)
    except (Refusal, OSError):
        shutil.rmtree(copy, ignore_errors=True)
        raise
    print(f"keep-pull: {len(saved)} file(s) saved to {copy}")
    # A listed file that is still tracked and modified would make Git refuse the update; its copy is verified.
    step, code = "git pull --ff-only", 1
    try:
        modified = [rel for rel in dirty_tracked(root) if rel in saved]
        if modified and git(root, "checkout", "-q", "HEAD", "--", *modified).returncode:
            step = "git checkout HEAD -- <kept files>"
        elif target:
            step = f"git checkout {target[:12]}"
            code = git(root, "checkout", "-q", target).returncode
        else:
            code = git(root, "pull", "--ff-only", "--quiet", *args.pull_args).returncode
    except (Exception, KeyboardInterrupt) as exc:  # timeout, interrupt: restore before anything else
        step, code = f"{step} ({type(exc).__name__})", 1
    rows = restore(root, saved)
    for rel, state, short in rows:
        print(f"keep-pull: {state} {rel} sha256:{short}")
    if code:
        print(f"keep-pull: {step} failed (exit {code}); files restored, copy kept in {copy}")
        print("keep-pull: run the Git step by hand to see why")
        return 2
    bad = [row for row in rows if row[1] not in ("unchanged", "restored")]
    if bad:
        print(f"keep-pull: {len(bad)} file(s) not kept with the same sha256; copy kept in {copy}")
        return 1
    for rel in saved:
        if git(root, "ls-files", "--error-unmatch", "--", rel).returncode == 0:
            print(f"keep-pull: note {rel} is still tracked by Git")
        elif git(root, "check-ignore", "-q", "--", rel).returncode:
            print(f"keep-pull: note {rel} is neither tracked nor ignored")
    if args.keep_copy:
        print(f"keep-pull: copy kept in {copy} (--keep-copy); delete it when done")
    else:
        shutil.rmtree(copy)
    print(f"keep-pull: ok, {len(saved)} file(s) kept with unchanged sha256 after {step}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-C", dest="checkout", default=".", help="the checkout (default: the one around .)")
    parser.add_argument("--list", default=DEFAULT_LIST, help=f"keep list, relative to the checkout (default {DEFAULT_LIST})")
    parser.add_argument("--commit", help="git checkout COMMIT instead of git pull --ff-only")
    parser.add_argument("--copy-dir", help="parent of the private copy directory (default: the system temp dir)")
    parser.add_argument("--keep-copy", action="store_true", help="keep the private copy after success")
    parser.add_argument("pull_args", nargs="*", help="after --: extra git pull arguments, e.g. origin main")
    args = parser.parse_args(argv)
    if args.commit and args.pull_args:
        parser.error("--commit takes no git pull arguments")
    if any(a.startswith("-") and a not in ("--rebase=false", "--no-rebase") for a in args.pull_args):
        parser.error("only remote and branch names are passed to git pull")
    try:
        return run(args)
    except Refusal as exc:
        print(f"keep-pull: {exc}")
        return 2
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"keep-pull: tool error: {type(exc).__name__}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
