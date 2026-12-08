#!/usr/bin/env python3
"""credential-gate: fail when a Docker image carries credentials. Read-only, prints names only.

  credential-gate [--allow FILE] [--revision COMMIT] IMAGE...

Looks at three places without starting the application:
  - the image filesystem (docker create + export, listed as a tar stream, never extracted):
    .env* except *.example/*.sample/*.template, *.pem, *.key, *.p12, *.pfx, id_rsa*/id_ed25519*/id_ecdsa*,
    *service-account*.json, .git/ directories;
  - the image Config.Env: a variable whose name says KEY|SECRET|TOKEN|PASSWORD and whose value is non-empty;
  - the image history: ENV/ARG with such a name and a value baked into a layer.
With --revision, each image must also carry org.opencontainers.image.revision equal to COMMIT (a full or
abbreviated sha): a missing label, or one inherited from a base image, is a finding.
Output is a path or a variable name, never a value or file content.
Exit 0 clean, 1 finding, 2 tool error (missing image, bad allow file, docker failure).

Allow file: one fnmatch pattern per line, matched against the finding (`IMAGE: path` or `env NAME`),
each with a reason after `#`; a line without a reason is an error.
"""
import argparse
import fnmatch
import os
import re
import subprocess
import sys
import tarfile

SECRET_NAME = re.compile(r"(KEY|SECRET|TOKEN|PASSWORD|PASSWD|CREDENTIAL)", re.I)
# Names that look secret but are public by construction in common base images.
PUBLIC_NAMES = {"GPG_KEY", "PYTHON_GPG_KEY", "NODE_GPG_KEYS", "YARN_GPG_KEY"}
FILE_PATTERNS = ["*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*", "id_ed25519*", "id_ecdsa*", "*service-account*.json",
                 "*service_account*.json"]
ENV_OK_SUFFIX = (".example", ".sample", ".template", ".dist")
# Trees that ship test fixtures or CA bundles inside packages; not the project's own secrets.
PACKAGE_TREES = ("usr/share/", "usr/lib/", "usr/local/lib/", "etc/ssl", "etc/pki/", "etc/ca-certificates/", "opt/conda/pkgs/")
PACKAGE_MARKERS = ("/site-packages/", "/dist-packages/", "/node_modules/", "/.pnpm/", "/vendor/", "/.cache/", "/.cargo/registry/")


class ToolError(Exception):
    pass


def bad_path(path):
    """The reason a path in an image is a credential file, or None."""
    p = path.lstrip("./")
    if p.startswith(PACKAGE_TREES) or any(m in "/" + p for m in PACKAGE_MARKERS):
        return None
    base = os.path.basename(p.rstrip("/"))
    if base == ".git":
        return "git metadata"
    if base.startswith(".env") and not base.endswith(ENV_OK_SUFFIX):
        return "env file"
    for pat in FILE_PATTERNS:
        if fnmatch.fnmatch(base, pat):
            return "key or certificate file"
    return None


def secret_env(entries):
    """Names from NAME=value entries that look secret and carry a value."""
    out = []
    for e in entries or []:
        name, sep, value = e.partition("=")
        if sep and value and name not in PUBLIC_NAMES and SECRET_NAME.search(name):
            out.append(name)
    return out


ASSIGN = re.compile(r"(?:^|\s)([A-Za-z_][A-Za-z0-9_]*)=(\"[^\"]+\"|'[^']+'|[^\s\"']+)")


def secret_history(lines):
    """Variable names given a value in ENV/ARG/build-arg layer commands."""
    out = []
    for ln in lines:
        s = ln.strip()
        m = re.match(r"^(?:/bin/sh -c #\(nop\)\s*)?(ENV|ARG)\s+(.*)$", s)
        if m:
            body = m.group(2)
        elif re.match(r"^\|\d+\s", s):  # RUN with build args: "|2 A=1 B=2 /bin/sh -c ..."
            body = s.split(" ", 1)[1]
            body = body.split("/bin/sh", 1)[0]
        else:
            continue
        for name, value in ASSIGN.findall(body):
            v = value.strip("\"'")
            if v and name not in PUBLIC_NAMES and SECRET_NAME.search(name):
                out.append(name)
    return sorted(set(out))


def load_allow(path):
    pats = []
    if not path:
        return pats
    try:
        lines = open(path).read().splitlines()
    except OSError as e:
        raise ToolError(f"allow file: {e}")
    for n, ln in enumerate(lines, 1):
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        pat, sep, reason = ln.partition("#")
        if not sep or not reason.strip() or not pat.strip():
            raise ToolError(f"allow file line {n}: needs a pattern and a reason after #")
        pats.append(pat.strip())
    return pats


def docker(*args, **kw):
    return subprocess.run(["docker", *args], capture_output=True, **kw)


def image_paths(image):
    r = docker("create", "--entrypoint", "/credential-gate-never-runs", image, text=True)
    if r.returncode != 0:
        raise ToolError(f"{image}: docker create failed: {r.stderr.strip()[:200]}")
    cid = r.stdout.strip()
    try:
        p = subprocess.Popen(["docker", "export", cid], stdout=subprocess.PIPE)
        names = []
        with tarfile.open(fileobj=p.stdout, mode="r|") as tf:
            for m in tf:
                names.append(m.name + ("/" if m.isdir() else ""))
        if p.wait() != 0:
            raise ToolError(f"{image}: docker export failed")
        return names
    finally:
        docker("rm", "-f", cid)


def image_env(image):
    r = docker("image", "inspect", "-f", "{{range .Config.Env}}{{println .}}{{end}}", image, text=True)
    if r.returncode != 0:
        raise ToolError(f"{image}: not found")
    return [ln for ln in r.stdout.splitlines() if ln]


def image_history(image):
    r = docker("history", "--no-trunc", "--format", "{{.CreatedBy}}", image, text=True)
    if r.returncode != 0:
        raise ToolError(f"{image}: docker history failed")
    return r.stdout.splitlines()


def image_revision(image):
    r = docker("image", "inspect", "-f", '{{index .Config.Labels "org.opencontainers.image.revision"}}', image, text=True)
    if r.returncode != 0:
        raise ToolError(f"{image}: not found")
    v = r.stdout.strip()
    return "" if v == "<no value>" else v


def revision_finding(image, label, commit):
    """The finding for a revision label that is not this commit, or None."""
    if not label:
        return f"{image}: label org.opencontainers.image.revision missing (want {commit[:12]})"
    a, b = label.lower(), commit.lower()
    if not (a.startswith(b) or b.startswith(a)) or min(len(a), len(b)) < 7:
        return f"{image}: label org.opencontainers.image.revision is {label[:12]}, want {commit[:12]} (inherited or stale)"
    return None


def check(image, revision=None):
    findings = []
    if revision:
        f = revision_finding(image, image_revision(image), revision)
        if f:
            findings.append(f + " (revision)")
    for path in image_paths(image):
        why = bad_path(path)
        if why:
            findings.append(f"{image}: {path.lstrip('./')} ({why})")
    for name in secret_env(image_env(image)):
        findings.append(f"{image}: env {name} (value in image config)")
    for name in secret_history(image_history(image)):
        findings.append(f"{image}: env {name} (value in a layer command)")
    return findings


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--allow", help="project allow file: pattern # reason")
    ap.add_argument("--revision", help="the commit every image must name in org.opencontainers.image.revision")
    ap.add_argument("images", nargs="+")
    a = ap.parse_args(argv)
    try:
        allow = load_allow(a.allow)
        found = []
        for image in a.images:
            for f in check(image, a.revision):
                key = f.split(" (", 1)[0]
                if not any(fnmatch.fnmatch(key, p) for p in allow):
                    found.append(f)
    except ToolError as e:
        print(f"credential-gate: {e}", file=sys.stderr)
        return 2
    for f in found:
        print(f)
    print(f"credential-gate: {len(a.images)} image(s), {len(found)} finding(s)", file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
