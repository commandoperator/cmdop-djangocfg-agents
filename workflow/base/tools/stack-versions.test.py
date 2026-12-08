#!/usr/bin/env python3
"""Tests for stack-versions.py (no Docker: a fake runner answers ps/inspect/exec)."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).parent
spec = importlib.util.spec_from_file_location("stack_versions", HERE / "stack-versions.py")
sv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sv)

LOCK = """version = 1
[[package]]
name = "django-cfg"
version = "2.4.189"
[[package]]
name = "pydantic"
version = "2.14.4"
[[package]]
name = "pydantic-settings"
version = "2.16.4"
[[package]]
name = "django"
version = "6.1.4"
"""


def inspect_doc(cid, name, project="", wd="", oneoff=False, health=""):
    labels = {}
    if project:
        labels["com.docker.compose.project"] = project
        labels["com.docker.compose.project.working_dir"] = wd
        labels["com.docker.compose.oneoff"] = "True" if oneoff else "False"
    return {"Id": cid, "Name": "/" + name, "Config": {"Image": name + ":latest", "Labels": labels},
            "State": {"Health": {"Status": health}} if health else {}}


class Fake:
    def __init__(self, docs, versions, fail_ps=False):
        self.docs, self.versions, self.fail_ps, self.calls = docs, versions, fail_ps, []

    def __call__(self, argv, timeout=None):
        self.calls.append(argv)
        if argv[:2] == ["docker", "ps"]:
            return (1, "") if self.fail_ps else (0, "\n".join(d["Id"] for d in self.docs))
        if argv[:2] == ["docker", "inspect"]:
            return 0, json.dumps(self.docs)
        if argv[:2] == ["docker", "exec"]:
            v = self.versions.get(argv[2])
            return (0, json.dumps(v)) if v is not None else (126, "")
        raise AssertionError(argv)


GOOD = {"django-cfg": "2.4.189", "pydantic": "2.14.4", "pydantic-settings": "2.16.4", "django": "6.1.4", "python": "3.12.3"}


class StackVersionsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "proj/solution/docker").mkdir(parents=True)
        (root / "proj/solution/projects/django").mkdir(parents=True)
        (root / "proj/solution/projects/django/uv.lock").write_text(LOCK)
        self.wd = str(root / "proj/solution/docker")

    def tearDown(self):
        self.tmp.cleanup()

    def run_report(self, docs, versions, **kw):
        fake = Fake(docs, versions, **kw)
        return sv.report(sv.BASELINE, {}, set(), runner=fake), fake

    def test_clean_container_is_ok(self):
        (rows, complete), _ = self.run_report([inspect_doc("a", "app-django", "app", self.wd)], {"a": GOOD})
        self.assertTrue(complete)
        self.assertEqual(rows[0]["flags"], [])
        self.assertTrue(rows[0]["lock_path"].endswith("projects/django/uv.lock"))

    def test_below_baseline_mismatch_and_bad_pair(self):
        old = GOOD | {"django-cfg": "2.4.184", "pydantic": "2.14.3", "pydantic-settings": "2.14.2"}
        (rows, _), _ = self.run_report([inspect_doc("a", "app-django", "app", self.wd)], {"a": old})
        flags = rows[0]["flags"]
        self.assertIn("below-baseline:django-cfg", flags)
        self.assertIn("lock-mismatch:pydantic", flags)
        self.assertIn("bad-pair", flags)

    def test_no_project_and_unhealthy(self):
        docs = [inspect_doc("a", "amazing_x", "cmdop", "", health="unhealthy"),
                inspect_doc("b", "x-run-1", "app", self.wd, oneoff=True), inspect_doc("c", "bare")]
        (rows, _), _ = self.run_report(docs, {"a": GOOD, "b": GOOD, "c": GOOD})
        by = {r["name"]: r["flags"] for r in rows}
        self.assertIn("no-project", by["amazing_x"])
        self.assertIn("unhealthy", by["amazing_x"])
        self.assertIn("no-project", by["x-run-1"])
        self.assertIn("no-project", by["bare"])

    def test_containers_without_python_are_skipped(self):
        (rows, _), _ = self.run_report([inspect_doc("a", "nginx", "app", self.wd)], {})
        self.assertEqual(rows, [])

    def test_lock_unknown_when_ambiguous(self):
        root = Path(self.tmp.name)
        (root / "proj/solution/other").mkdir()
        (root / "proj/solution/other/uv.lock").write_text(LOCK)
        (rows, _), _ = self.run_report([inspect_doc("a", "app-django", "app", self.wd)], {"a": GOOD})
        self.assertIn("lock-unknown", rows[0]["flags"])
        self.assertEqual(rows[0]["lock_path"], "2 candidates")

    def test_lock_chosen_by_service_name(self):
        root = Path(self.tmp.name)
        for d in ("proj/solution/media_worker", "proj/solution/media_monitor"):
            (root / d).mkdir(parents=True)
            (root / d / "uv.lock").write_text(LOCK.replace("2.4.189", "2.4.100"))
        paths = sv.find_locks(self.wd, wants_cfg=False)
        self.assertEqual(len(paths), 3)
        picked = sv.pick_by_service(paths, "media-worker", "media")
        self.assertEqual([p.parent.name for p in picked], ["media_worker"])
        self.assertEqual(len(sv.pick_by_service(paths, "unrelated", "other")), 3)  # no name match: all stay candidates

    def test_explicit_service_entry_wins_over_project_entry(self):
        root = Path(self.tmp.name)
        other = root / "other.lock"
        other.write_text(LOCK.replace("2.4.189", "2.4.150"))
        fake = Fake([inspect_doc("a", "app-django", "app", self.wd)], {"a": GOOD})
        doc = fake.docs[0]
        doc["Config"]["Labels"]["com.docker.compose.service"] = "django"
        rows, _ = sv.report(sv.BASELINE, {"app": str(root / "proj/solution/projects/django/uv.lock"),
                                          "app/django": str(other)}, set(), runner=fake)
        self.assertEqual(rows[0]["lock_path"], str(other))
        self.assertIn("lock-mismatch:django-cfg", rows[0]["flags"])

    def test_read_only_commands(self):
        _, fake = self.run_report([inspect_doc("a", "app-django", "app", self.wd)], {"a": GOOD})
        for argv in fake.calls:
            self.assertIn(argv[1], ("ps", "inspect", "exec"))
            if argv[1] == "exec":
                self.assertEqual(argv[3:5], ["python", "-c"])

    def test_incomplete_discovery(self):
        (rows, complete), _ = self.run_report([], {}, fail_ps=True)
        self.assertEqual((rows, complete), ([], False))

    def test_satisfies(self):
        self.assertTrue(sv.satisfies("2.4.190", ">=2.4.189"))
        self.assertFalse(sv.satisfies("2.4.99", ">=2.4.189"))
        self.assertTrue(sv.satisfies("3.12.3", "==3.12"))
        self.assertFalse(sv.satisfies("3.13.0", "==3.12"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
