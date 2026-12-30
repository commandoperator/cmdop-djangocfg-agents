"""update-rehearse: parsing, verdicts and docker arguments (no Docker needed)."""
import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

SPEC = importlib.util.spec_from_file_location("update_rehearse", Path(__file__).with_name("update-rehearse.py"))
ur = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ur)


def state(rows, migrations=(), defs=None):
    return {"rows": {t: Counter(v) for t, v in rows.items()}, "migrations": sorted(migrations), "defs": defs or {}}


class ParseTests(unittest.TestCase):
    def test_plan_keeps_headings_only(self):
        text = "Planned operations:\ncfg_chat.0007_handoff\n    Create model Handoff\nauth.0013_x\n    Raw SQL\n"
        self.assertEqual(ur.parse_plan(text), ["cfg_chat/0007_handoff", "auth/0013_x"])

    def test_plan_nothing_to_do(self):
        self.assertEqual(ur.parse_plan("Planned operations:\n  No planned migration operations.\n"), [])

    def test_state_lines(self):
        out = "\n".join(json.dumps(x) for x in (
            ["table", "a"], ["table", "b"], ["migration", "x/0001"], ["row", "a", "h1"], ["row", "a", "h1"],
            ["column", "a", "id", 1, "bigint", "int8", "NO", None, "YES", "BY DEFAULT"],
            ["constraint", "a", "c1", "CHECK (((k)::text = ANY ((ARRAY['x'::character varying::text])::text[])))", True]))
        s = ur.parse_state(out)
        self.assertEqual(s["rows"]["a"], Counter({"h1": 2}))
        self.assertEqual(s["rows"]["b"], Counter())
        self.assertEqual(s["migrations"], ["x/0001"])
        self.assertEqual(set(s["defs"]["a"]), {"column/id", "constraint/c1"})

    def test_normalize_check_is_cast_insensitive(self):
        a = "CHECK (k = ANY (ARRAY['x'::character varying::text]::text[]))"
        b = "CHECK (k = ANY (ARRAY['x'::character varying]))"
        self.assertEqual(ur.normalize_check(a), ur.normalize_check(b))


class VerdictTests(unittest.TestCase):
    def test_clean_additive_update(self):
        base = state({"t": ["r1", "r2"], "django_migrations": ["m1"]}, ["a/1"])
        new = state({"t": ["r1", "r2"], "django_migrations": ["m1", "m2"], "fresh": []}, ["a/1", "a/2"])
        self.assertEqual(ur.verify_forward(base, new, ["a/2"]), [])

    def test_changed_row_is_found(self):
        base = state({"t": ["r1"]}, ["a/1"])
        new = state({"t": ["r1-changed"]}, ["a/1", "a/2"])
        self.assertIn("original rows lost or changed: t", ur.verify_forward(base, new, ["a/2"]))

    def test_dropped_table_new_rows_and_plan_mismatch(self):
        base = state({"t": ["r1"], "gone": []}, ["a/1"])
        new = state({"t": ["r1"], "fresh": ["x"]}, ["a/1"])
        problems = ur.verify_forward(base, new, ["a/2"])
        self.assertIn("applied set differs from the plan", problems)
        self.assertIn("tables disappeared: gone", problems)
        self.assertIn("new table not empty: fresh", problems)

    def test_rows_added_to_an_original_table(self):
        base = state({"t": ["r1"]})
        new = state({"t": ["r1", "r2"]})
        self.assertIn("unexpected rows in t", ur.verify_forward(base, new, []))

    def test_changes_names_only(self):
        base = state({}, defs={"t": {"column/a": "1", "column/b": "2"}})
        new = state({}, defs={"t": {"column/a": "1", "column/b": "3", "column/c": "4"}})
        self.assertEqual(ur.changes(base, new), {"t": {"added": ["column/c"], "removed": [], "changed": ["column/b"]}})

    def test_meta_free_hash_ignores_migration_timestamps(self):
        a = state({"t": ["r1"], "django_migrations": ["applied-at-10:00"]})
        b = state({"t": ["r1"], "django_migrations": ["applied-at-10:05"]})
        self.assertNotEqual(ur.summary(a)["row_multisets_sha256"], ur.summary(b)["row_multisets_sha256"])
        self.assertEqual(ur.summary(a)["row_multisets_without_meta_sha256"],
                         ur.summary(b)["row_multisets_without_meta_sha256"])

    def test_default_probe_names_a_missing_chat(self):
        self.assertIn("chat-not-installed", ur.DEFAULT_WRITE)

    def test_summary_matches_the_hashing_of_the_first_project(self):
        s = state({"t": ["r1"]}, ["a/1"])
        self.assertEqual(ur.summary(s)["row_multisets_sha256"], ur.simple(s["rows"]))


class DockerArgsTests(unittest.TestCase):
    def opts(self, **kw):
        base = dict(env=[], env_file=None, db_url_env=["DATABASE__URL"], python="python", manage="manage.py")
        base.update(kw)
        return SimpleNamespace(**base)

    def test_isolated_run_with_scratch_url(self):
        args = ur.django_args("scr", "img:1", "work", self.opts(env=["IS_PROD=true"], env_file="/x.env",
                                                                 db_url_env=["DATABASE__URL", "DATABASE_URL"]))
        joined = " ".join(args)
        for part in ("--network container:scr", "--read-only", "--cap-drop ALL", "--pull=never", "--env-file /x.env",
                     "IS_PROD=true", "DATABASE__URL=postgresql://r:r@127.0.0.1:5432/work",
                     "DATABASE_URL=postgresql://r:r@127.0.0.1:5432/work"):
            self.assertIn(part, joined)
        self.assertEqual(args[-3:], ["python", "img:1", "manage.py"])

    def test_failed_command_does_not_echo_env_values(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(ur.RehearsalError) as cm:
            ur.sh(["sh", "-c", "exit 3", "-e", "TOKEN=very-secret"])
        self.assertNotIn("very-secret", str(cm.exception))


class CliTests(unittest.TestCase):
    def run_main(self, *argv):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            try:
                return ur.main(list(argv)), err.getvalue()
            except SystemExit as e:
                return e.code, err.getvalue()

    def test_needs_a_rollback_image(self):
        code, _ = self.run_main("--target-image", "t", "--dump", "d", "--out", "o")
        self.assertEqual(code, 2)

    def test_never_replaces_a_receipt(self):
        with tempfile.NamedTemporaryFile() as f:
            code, err = self.run_main("--target-image", "t", "--old-image", "o", "--dump", "d", "--out", f.name)
        self.assertEqual(code, 2)
        self.assertIn("never replaced", err)

    def test_bad_compose_spec_is_a_run_error(self):
        with tempfile.TemporaryDirectory() as d:
            code, err = self.run_main("--target-image", "t", "--old-from-compose", "nosvc", "--dump", "x",
                                      "--out", str(Path(d) / "r.json"))
        self.assertEqual(code, 3)
        self.assertIn("PROJECT/SERVICE", err)


if __name__ == "__main__":
    unittest.main()
