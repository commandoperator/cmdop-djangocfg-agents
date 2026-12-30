#!/usr/bin/env python3
"""Rehearse a schema update on a copy of a standing database before release (rollback-safe schema rule).

Lifted from one project's update rehearsal (2026-12-08) and made generic over the project and the image pair.

A throwaway PostgreSQL with no network, on tmpfs. Phases:
1. base: restore the dump (a file, or pg_dump of a standing DB container, read-only) and fingerprint it;
2. plan and migrate with the target image;
3. every original row unchanged, new tables empty, definition changes listed by table and column name (no values);
4. each rollback image (every image the update may roll back to) on the migrated schema: no pending migration,
   `check`, and real writes (a user, and a chat thread and message when django-cfg chat is installed, else the
   receipt says chat-not-installed; or your own --write-probe) inside a transaction that is rolled back;
5. an independent restore of the migrated dump fingerprints the same.

Writes the JSON receipt (0600, never replaced) to --out and prints one summary line. To compare two runs of the same
update, use row_multisets_without_meta_sha256 (row_multisets_sha256 includes django_migrations.applied timestamps). Changes nothing standing:
no container of the project is touched, the dump stays in memory, row data never leaves the scratch database
(only sha256 digests and table/column names are recorded). Env values passed with --env/--env-file are never printed.

Usage:
  update-rehearse.py --target-image IMG (--old-image IMG ... | --old-from-compose PROJECT/SERVICE ...)
                     (--dump FILE | --dump-from CONTAINER:DBNAME) --out RECEIPT.json
                     [--env K=V ...] [--env-file FILE] [--db-url-env DATABASE__URL] [--manage manage.py]
                     [--pg-image postgres:17-alpine] [--tmpfs-size 3g] [--write-probe FILE]
Exit: 0 PASS, 1 FAIL (receipt written), 2 usage, 3 the rehearsal could not run (nothing written).
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

META = ("django_migrations", "django_content_type", "auth_permission")
DEFAULT_ENV = ("DEBUG=false", "SECRET_KEY=rehearsal-only-rehearsal-only-rehearsal-only-rehearsal")
SQL = r"""BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT json_build_array('table',tablename) FROM pg_tables WHERE schemaname='public';
SELECT json_build_array('migration',app||'/'||name) FROM django_migrations;
SELECT json_build_array('column',table_name,column_name,ordinal_position,data_type,udt_name,is_nullable,column_default,is_identity,identity_generation) FROM information_schema.columns WHERE table_schema='public';
SELECT json_build_array('constraint',t.relname,k.conname,pg_get_constraintdef(k.oid,true),k.convalidated) FROM pg_constraint k JOIN pg_class t ON t.oid=k.conrelid JOIN pg_namespace n ON n.oid=t.relnamespace WHERE n.nspname='public';
SELECT json_build_array('index',tablename,indexname,indexdef) FROM pg_indexes WHERE schemaname='public';
SELECT format($f$SELECT json_build_array('row',%L,encode(sha256(convert_to(to_jsonb(r)::text,'UTF8')),'hex')) FROM public.%I r;$f$,tablename,tablename)
FROM pg_tables WHERE schemaname='public'
\gexec
ROLLBACK;"""

# Real writes by a rollback image on the migrated schema; the transaction is rolled back, nothing stays.
DEFAULT_WRITE = r"""
import uuid
from django.apps import apps
from django.contrib.auth import get_user_model
from django.db import connection, transaction
from django.db.migrations.executor import MigrationExecutor
executor = MigrationExecutor(connection)
assert executor.migration_plan(executor.loader.graph.leaf_nodes()) == [], 'pending migrations for this image'
done = []
with transaction.atomic():
    user = get_user_model().objects.create_user(email='rehearsal-' + uuid.uuid4().hex[:8] + '@example.invalid', password=None)
    done.append('user')
    try:
        Thread, Message = apps.get_model('cfg_chat', 'Thread'), apps.get_model('cfg_chat', 'Message')
    except LookupError:
        Thread = None
    if Thread is None:
        done.append('chat-not-installed')
    else:
        thread = Thread.objects.create(owner=user, kind='assistant')
        Message.objects.create(thread=thread, seq=1, role='user', text='rehearsal question')
        done.append('chat')
    transaction.set_rollback(True)
print('OLD_WRITE_OK', ','.join(done))
"""


class RehearsalError(Exception):
    """The rehearsal could not run (docker, restore, a manage.py command failed)."""


def sh(args, payload=None, timeout=300):
    """Run a command; never echo its arguments past the first words (env values may follow)."""
    r = subprocess.run(args, input=payload, capture_output=True, timeout=timeout)
    if r.returncode:
        tail = (r.stdout.decode(errors="replace")[-2000:] + r.stderr.decode(errors="replace")[-2000:])
        sys.stderr.write(tail)
        raise RehearsalError("failed: " + " ".join(a for a in args[:3]))
    return r.stdout


def digest(b):
    return hashlib.sha256(b).hexdigest()


def simple(v):
    return digest(json.dumps(v, separators=(",", ":"), sort_keys=True).encode())


def normalize_check(definition):
    """PostgreSQL prints a restored IN-list CHECK with per-element ::text casts instead of one ::text[] cast."""
    if definition is None:
        return definition
    return definition.replace("'::character varying::text", "'::character varying").replace("]::text[]", "]")


def parse_state(out):
    """psql output of SQL -> {'rows': {table: Counter}, 'migrations': [...], 'defs': {table: {kind/name: digest}}}."""
    rows, migrations, defs = {}, [], {}
    for line in out.splitlines():
        if not line.strip():
            continue
        kind, *vals = json.loads(line)
        if kind == "table":
            rows.setdefault(vals[0], Counter())
        elif kind == "migration":
            migrations.append(vals[0])
        elif kind == "row":
            rows.setdefault(vals[0], Counter())[vals[1]] += 1
        else:
            if kind == "constraint":
                vals[2] = normalize_check(vals[2])
            defs.setdefault(vals[0], {})[kind + "/" + vals[1]] = simple(vals[1:])
    return {"rows": rows, "migrations": sorted(migrations), "defs": defs}


def parse_plan(text):
    """`migrate --plan` output -> ['app/0001_name', ...] (headings at column 0, operations indented)."""
    out = []
    for line in text.splitlines():
        if not line.strip() or line.startswith((" ", "\t")) or line.startswith("Planned"):
            continue
        out.append(line.strip().replace(".", "/", 1))
    return out


def summary(state):
    return {"tables": len(state["rows"]), "applied_count": len(state["migrations"]),
            "migrations_sha256": simple(state["migrations"]),
            "row_multisets_sha256": simple({t: dict(c) for t, c in state["rows"].items()}),
            # Comparable across runs: django_migrations.applied is a timestamp, so the full hash differs every run.
            "row_multisets_without_meta_sha256": simple({t: dict(c) for t, c in state["rows"].items() if t not in META}),
            "definitions_sha256": simple(state["defs"])}


def changes(base, new):
    """Names only: per original table, which columns/constraints/indexes were added, removed or changed."""
    out = {}
    for table, before in base["defs"].items():
        after = new["defs"].get(table, {})
        diff = {"added": sorted(set(after) - set(before)), "removed": sorted(set(before) - set(after)),
                "changed": sorted(k for k in set(before) & set(after) if before[k] != after[k])}
        if any(diff.values()):
            out[table] = diff
    return out


def verify_forward(base, new, planned):
    """Problems with the forward step (empty list: fine). Rows are compared as multisets of digests."""
    problems = []
    if new["migrations"] != sorted(base["migrations"] + planned):
        problems.append("applied set differs from the plan")
    lost_tables = sorted(set(base["rows"]) - set(new["rows"]))
    if lost_tables:
        problems.append("tables disappeared: " + ", ".join(lost_tables))
    for t in sorted(set(new["rows"]) - set(base["rows"])):
        if sum(new["rows"][t].values()):
            problems.append(f"new table not empty: {t}")
    for table, before in base["rows"].items():
        after = new["rows"].get(table, Counter())
        if before - after:
            problems.append(f"original rows lost or changed: {table}")
        elif table not in META and after != before:
            problems.append(f"unexpected rows in {table}")
    return problems


class Scratch:
    """A throwaway PostgreSQL container: no network, data on tmpfs."""

    def __init__(self, tag, pg_image, tmpfs_size):
        self.name = f"update-rehearsal-{tag}-{os.getpid()}"
        sh(["docker", "run", "-d", "--name", self.name, "--network", "none", "-e", "POSTGRES_PASSWORD=r",
            "-e", "POSTGRES_USER=r", "-e", "POSTGRES_DB=postgres",
            "--tmpfs", f"/var/lib/postgresql/data:size={tmpfs_size}", pg_image])
        for _ in range(90):
            if subprocess.run(["docker", "exec", self.name, "pg_isready", "-U", "r", "-h", "127.0.0.1"],
                              capture_output=True).returncode == 0:
                break
            time.sleep(1)
        else:
            self.close()
            raise RehearsalError("scratch PostgreSQL did not start")
        time.sleep(2)

    def restore(self, db, dump):
        sh(["docker", "exec", self.name, "createdb", "-U", "r", "-T", "template0", db])
        sh(["docker", "exec", "-i", self.name, "pg_restore", "--exit-on-error", "--single-transaction", "--no-owner",
            "--no-acl", "-U", "r", "-d", db], payload=dump, timeout=900)

    def dump(self, db):
        data = sh(["docker", "exec", self.name, "pg_dump", "-U", "r", "-d", db, "-Fc", "--no-owner", "--no-acl"],
                  timeout=900)
        if not data.startswith(b"PGDMP"):
            raise RehearsalError("pg_dump of the migrated database is not a custom-format dump")
        return data

    def state(self, db):
        out = sh(["docker", "exec", "-i", self.name, "psql", "-qAtX", "-v", "ON_ERROR_STOP=1", "-U", "r", "-d", db],
                 payload=SQL.encode(), timeout=900)
        return parse_state(out.decode())

    def close(self):
        subprocess.run(["docker", "rm", "-f", self.name], capture_output=True)


def django_args(scratch, image, db, opts):
    """docker run arguments for one manage.py command in IMAGE against the scratch DB (no network, read-only)."""
    url = f"postgresql://r:r@127.0.0.1:5432/{db}"
    args = ["docker", "run", "--rm", "-i", "--pull=never", "--network", f"container:{scratch}", "--read-only",
            "--tmpfs", "/tmp", "--cap-drop", "ALL", "--security-opt", "no-new-privileges"]
    if opts.env_file:
        args += ["--env-file", opts.env_file]
    for kv in (*DEFAULT_ENV, *opts.env):
        args += ["-e", kv]
    for name in opts.db_url_env:
        args += ["-e", f"{name}={url}"]
    return args + ["--entrypoint", opts.python, image, opts.manage]


def run_manage(scratch, image, db, opts, *cmd, payload=None):
    return sh(django_args(scratch, image, db, opts) + list(cmd), payload=payload, timeout=900).decode(errors="replace")


def image_id(ref):
    return json.loads(sh(["docker", "image", "inspect", ref]))[0]["Id"]


def compose_image(spec):
    """PROJECT/SERVICE -> the image id the running container of that compose service uses (one container)."""
    project, _, service = spec.partition("/")
    if not project or not service:
        raise RehearsalError(f"--old-from-compose wants PROJECT/SERVICE, got {spec!r}")
    ids = sh(["docker", "ps", "-q", "--filter", f"label=com.docker.compose.project={project}",
              "--filter", f"label=com.docker.compose.service={service}"]).decode().split()
    images = {json.loads(sh(["docker", "inspect", i]))[0]["Image"] for i in ids}
    if len(images) != 1:
        raise RehearsalError(f"{spec}: expected one running image, found {len(images)}")
    return images.pop()


def dump_from(spec):
    """CONTAINER:DB -> pg_dump bytes from a standing PostgreSQL container (read-only; user from its env)."""
    container, _, db = spec.partition(":")
    if not container or not db:
        raise RehearsalError(f"--dump-from wants CONTAINER:DBNAME, got {spec!r}")
    env = json.loads(sh(["docker", "inspect", container]))[0]["Config"].get("Env") or []
    user = next((e.split("=", 1)[1] for e in env if e.startswith("POSTGRES_USER=")), "postgres")
    data = sh(["docker", "exec", container, "pg_dump", "-U", user, "-d", db, "-Fc", "--no-owner", "--no-acl"],
              timeout=1800)
    if not data.startswith(b"PGDMP"):
        raise RehearsalError("pg_dump of the standing database is not a custom-format dump")
    return data


def rehearse(opts, dump, old_refs):
    """Run all phases; returns the receipt dict (status PASS or FAIL)."""
    out = {"schema_version": 1, "tool": "update-rehearse", "mode": "previous-release-update",
           "target_image_tag": opts.target_image, "target_image_id": image_id(opts.target_image),
           "old_images": {ref: (ref if ref.startswith("sha256:") else image_id(ref)) for ref in old_refs},
           "dump_sha256": digest(dump), "time": datetime.now(timezone.utc).isoformat()}
    probe = Path(opts.write_probe).read_text() if opts.write_probe else DEFAULT_WRITE
    s = Scratch("a", opts.pg_image, opts.tmpfs_size)
    try:
        s.restore("work", dump)
        base = s.state("work")
        out["base"] = summary(base)
        out["planned"] = parse_plan(run_manage(s.name, opts.target_image, "work", opts, "migrate", "--plan"))
        run_manage(s.name, opts.target_image, "work", opts, "migrate", "--noinput")
        new = s.state("work")
        out["forward"] = summary(new)
        out["new_tables"] = sorted(set(new["rows"]) - set(base["rows"]))
        out["forward_problems"] = verify_forward(base, new, out["planned"])
        out["meta_rows_added"] = {t: sum(new["rows"].get(t, Counter()).values()) - sum(base["rows"].get(t, Counter()).values())
                                  for t in META}
        out["definition_changes"] = changes(base, new)
        run_manage(s.name, opts.target_image, "work", opts, "check")
        out["target_check"] = "OK"
        out["old_images_on_new_schema"] = {}
        for ref in old_refs:
            text = run_manage(s.name, ref, "work", opts, "shell", payload=probe.encode())
            line = [ln for ln in text.splitlines() if ln.startswith("OLD_WRITE_OK")]
            run_manage(s.name, ref, "work", opts, "check")
            writes = line[0].split()[1:] if line else None
            out["old_images_on_new_schema"][ref] = {"writes": writes, "check": "OK"}
        out["old_writes_left_nothing"] = s.state("work")["rows"] == new["rows"]
        migrated = s.dump("work")
        out["migrated_dump_sha256"] = digest(migrated)
    finally:
        s.close()
    t = Scratch("b", opts.pg_image, opts.tmpfs_size)
    try:
        t.restore("migrated", migrated)
        out["independent_migrated_restore"] = t.state("migrated") == new
    finally:
        t.close()
    ok = (not out["forward_problems"] and out["target_check"] == "OK" and out["old_writes_left_nothing"]
          and out["independent_migrated_restore"]
          and all(v["writes"] for v in out["old_images_on_new_schema"].values()))
    out["status"] = "PASS" if ok else "FAIL"
    return out


def parser():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--target-image", required=True)
    ap.add_argument("--old-image", action="append", default=[], help="an image the update may roll back to (repeat)")
    ap.add_argument("--old-from-compose", action="append", default=[], metavar="PROJECT/SERVICE",
                    help="the image the running compose service uses now (repeat)")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--dump", help="pg_dump -Fc file")
    src.add_argument("--dump-from", metavar="CONTAINER:DBNAME", help="pg_dump a standing PostgreSQL container")
    ap.add_argument("--out", required=True)
    ap.add_argument("--env", action="append", default=[], metavar="K=V", help="extra env for the images (repeat)")
    ap.add_argument("--env-file", help="docker --env-file for the images (values never printed)")
    ap.add_argument("--db-url-env", action="append", default=[], metavar="NAME",
                    help="env name that receives the scratch DB URL (repeat; default DATABASE__URL)")
    ap.add_argument("--manage", default="manage.py", help="manage.py path inside the image (default: in its WORKDIR)")
    ap.add_argument("--python", default="python")
    ap.add_argument("--pg-image", default="postgres:17-alpine")
    ap.add_argument("--tmpfs-size", default="3g")
    ap.add_argument("--write-probe", help="python file run by each rollback image in `manage.py shell`; "
                                          "must print a line starting OLD_WRITE_OK")
    return ap


def main(argv=None):
    ap = parser()
    a = ap.parse_args(argv)
    if not a.old_image and not a.old_from_compose:
        ap.error("give at least one --old-image or --old-from-compose")
    if any("=" not in kv for kv in a.env):
        ap.error("--env wants K=V")
    a.db_url_env = a.db_url_env or ["DATABASE__URL"]
    os.umask(0o077)
    out_path = Path(a.out)
    if out_path.exists():
        ap.error(f"{out_path} exists: a receipt is never replaced")
    try:
        old_refs = list(a.old_image) + [compose_image(s) for s in a.old_from_compose]
        dump = Path(a.dump).read_bytes() if a.dump else dump_from(a.dump_from)
        out = rehearse(a, dump, old_refs)
    except (RehearsalError, subprocess.TimeoutExpired, OSError) as e:
        print(f"update-rehearse: could not run: {e}", file=sys.stderr)
        return 3
    data = (json.dumps(out, sort_keys=True, indent=2) + "\n").encode()
    with out_path.open("xb") as f:
        f.write(data)
    print(out["status"], "base", out["base"]["tables"], out["base"]["applied_count"],
          "forward", out["forward"]["tables"], out["forward"]["applied_count"], "planned", out["planned"],
          "changed", sorted(out["definition_changes"]), "problems", out["forward_problems"],
          "old", {k: v["writes"] for k, v in out["old_images_on_new_schema"].items()}, "sha256", digest(data))
    return 0 if out["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
