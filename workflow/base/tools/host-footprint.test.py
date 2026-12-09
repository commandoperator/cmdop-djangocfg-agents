"""Isolated no-Docker and no-mutation tests for proposed host footprint CLI."""
from __future__ import annotations

import json
import subprocess
import unittest
from unittest import mock

from pathlib import Path
import importlib.util
spec=importlib.util.spec_from_file_location("host_footprint",Path(__file__).with_name("host-footprint.py"))
h=importlib.util.module_from_spec(spec);spec.loader.exec_module(h)


def ok_json(rows):
    return {"state": "ok", "duration_ms": 1,
            "output": "\n".join(json.dumps(row) for row in rows) + "\n"}


class FootprintTests(unittest.TestCase):
    def test_retention_classification_never_requires_archive_for_disposable_waste(self):
        facts = dict(owner_bound=True, source_and_rebuild_bound=True, completed=True,
                     consumer_coverage_complete=True, consumers_clear=True,
                     retained_evidence_verified=True, protected_identities_verified=True,
                     protected=False, unique=False)
        for kind in ("image", "dependency_volume", "generated_path", "build_cache"):
            result = h.retention_classification(kind, facts)
            self.assertEqual(result["classification"], "regenerable_disposable")
            self.assertIs(result["archive_required"], False)
            self.assertIs(result["deletion_authorized"], False)

    def test_retention_holds_stopped_consumer_rollback_unknown_and_unique(self):
        facts = dict(owner_bound=True, source_and_rebuild_bound=True, completed=True,
                     consumer_coverage_complete=True, consumers_clear=True,
                     retained_evidence_verified=True, protected_identities_verified=True,
                     protected=False, unique=False)
        for key, value in (("consumers_clear", False), ("protected", True),
                           ("source_and_rebuild_bound", None), ("unique", True),
                           ("consumer_coverage_complete", False), ("retained_evidence_verified", False)):
            result = h.retention_classification("image", {**facts, key: value})
            self.assertEqual(result["classification"], "hold")
            self.assertIsNone(result["archive_required"])
            self.assertFalse(result["deletion_authorized"])
        self.assertEqual(h.retention_classification("git_source", facts)["classification"],
                         "git_source_lifecycle")
        for auto_remove in (True, False, None):
            with self.subTest(auto_remove=auto_remove):
                result = h.retention_classification("container", {**facts, "auto_remove": auto_remove})
                self.assertEqual(result["classification"], "hold")
                self.assertFalse(result["deletion_authorized"])
        self.assertEqual(h.retention_classification("database", facts)["classification"], "hold")
        self.assertEqual(h.retention_classification("generated_path", {})["classification"], "hold")

    def test_size_units_are_decimal_or_binary_not_guesswork(self):
        self.assertEqual(h.size_bytes("2.416GB"), 2_416_000_000)
        self.assertEqual(h.size_bytes("512MiB"), 536_870_912)
        self.assertEqual(h.size_bytes("0B"), 0)
        self.assertIsNone(h.size_bytes("not a size"))

    def test_container_image_and_volume_totals(self):
        responses = [
            ok_json([{"ID":"1"*64,"State": "running"}, {"ID":"2"*64,"State": "exited"},
                     {"ID":"3"*64,"State": "running"}]),
            ok_json([{"ID":"sha256:"+"a"*64}, {"ID":"a"*64}, {"ID":"b"*64}]),
            ok_json([{"Name": "one"}, {"Name": "two"}]),
        ]
        with mock.patch.object(h, "command", side_effect=responses) as cmd:
            report = h.docker_inventory(2)
        self.assertEqual(cmd.call_count, 3)
        self.assertEqual(report["container_states"], {"exited": 1, "running": 2})
        self.assertEqual(report["images_unique_id"], 2)
        self.assertEqual(report["volumes_total"], 2)
        self.assertTrue(all(state == "ok" for state in report["states"].values()))

    def test_missing_docker_is_unknown_not_green(self):
        failed = {"state": "unknown", "reason": "command_not_installed",
                  "duration_ms": 0}
        with mock.patch.object(h, "command", return_value=failed):
            report = h.snapshot(["/"], ["default"], cache=False)
        self.assertEqual(report["status"], "unknown")
        self.assertTrue(report["discovery_incomplete"])
        self.assertFalse(report["deletion_authorized"])

    def test_buildx_record_sum_explicitly_not_free_disk(self):
        with mock.patch.object(h, "command", return_value={
            "state": "ok", "duration_ms": 5,
            "output": "1GB|true\n2GB|false\n512MiB|true\n"
        }) as cmd:
            result = h.builder_cache("default", 5)
        self.assertEqual(cmd.call_count, 1)
        self.assertEqual(result["records"], 3)
        self.assertEqual(result["reclaimable_record_sum_bytes"], 1_536_870_912)
        self.assertTrue(result["bytes_are_logical_and_not_guaranteed_free_space"])

    def test_buildx_display_totals_report_their_precision(self):
        response = {"state": "ok", "duration_ms": 1,
                    "output": "203.6MB|true\n203.6MB|false\n"}
        with mock.patch.object(h, "command", return_value=response):
            report = h.builder_cache("default", 5)
        self.assertEqual(report["logical_size_sum_bytes"], 407_200_000)
        self.assertEqual(report["reclaimable_record_sum_bytes"], 203_600_000)
        self.assertEqual(report["size_precision"], "buildx_display_estimate")

    def test_cache_unknown_on_nonstandard_output(self):
        with mock.patch.object(h, "command", return_value={
            "state": "ok", "duration_ms": 7, "output": "Total: 34GB"
        }):
            self.assertEqual(h.builder_cache("default", 7)["state"], "unknown")

    def test_fs_pressure_warning(self):
        with mock.patch.object(h, "filesystem", return_value={
            "path": "/", "state": "ok", "over_warning": True
        }), mock.patch.object(h, "docker_inventory", return_value={
            "states": {"containers": "ok", "images": "ok", "volumes": "ok"}
        }):
            result = h.snapshot(["/"], [], cache=False)
        self.assertEqual(result["status"], "warning")
        self.assertFalse(result["deletion_authorized"])

    def test_timeout_is_unknown_without_stderr_logging(self):
        with mock.patch.object(h.subprocess, "run",
                               side_effect=subprocess.TimeoutExpired(["docker", "ps"], 1)):
            r = h.command(["docker", "ps"], timeout=1)
        self.assertEqual(r["state"], "unknown")
        self.assertEqual(r["reason"], "timed_out")
        self.assertNotIn("output", r)

    def test_reserved_ext4_blocks_match_df_use_percent(self):
        from types import SimpleNamespace
        # 100 total, 20 free incl root reserve, only 10 available to user.
        with mock.patch.object(h.os, "stat", return_value=SimpleNamespace(st_dev=4)), \
             mock.patch.object(h.os, "statvfs", return_value=SimpleNamespace(
                 f_blocks=100, f_bfree=20, f_bavail=10, f_frsize=1, f_bsize=1)):
            r = h.filesystem("/fake", warning=85)
        self.assertEqual(r["used_percent"], 89)  # ceil(80 / (80+10) * 100)
        self.assertTrue(r["over_warning"])

    def test_windows_without_statvfs_is_unknown(self):
        with mock.patch.object(h.os, "statvfs", side_effect=AttributeError):
            r = h.filesystem("C:\\\\")
        self.assertEqual(r["state"], "unknown")
        self.assertIsNone(r["over_warning"])

    def test_real_filesystem_is_read_only(self):
        r = h.filesystem("/")
        self.assertEqual(r["state"], "ok")
        self.assertGreater(r["total_bytes"], r["available_bytes"])
        self.assertGreater(r["device_id"], 0)


    def test_storage_capacity_same_device_sums_writes_and_max_floor(self):
        from decimal import Decimal
        rows=[{"path":"/a","state":"ok","device_id":1,"total_bytes":1000,"available_bytes":210},
              {"path":"/b","state":"ok","device_id":1,"total_bytes":1000,"available_bytes":205}]
        reserves={"/a":(Decimal("10.5"),80),"/b":(Decimal("5"),30)}
        r=h.storage_capacity(rows,reserves)
        self.assertEqual(r["status"],"blocked")
        self.assertEqual(r["devices"][0]["retained_floor_bytes"],105)
        self.assertEqual(r["devices"][0]["planned_write_bytes"],110)
        self.assertEqual(r["devices"][0]["additional_bytes_needed"],10)
        self.assertFalse(r["build_authorized"])
        self.assertFalse(r["reservation"])

    def test_storage_capacity_separate_devices_and_unknown(self):
        from decimal import Decimal
        rows=[{"path":"/a","state":"ok","device_id":1,"total_bytes":1000,"available_bytes":200},
              {"path":"/b","state":"ok","device_id":2,"total_bytes":2000,"available_bytes":300}]
        reserves={"/a":(Decimal("10.5"),20),"/b":(Decimal("10.5"),40)}
        r=h.storage_capacity(rows,reserves)
        self.assertEqual(r["status"],"capacity_ok")
        self.assertEqual(len(r["devices"]),2)
        self.assertEqual(h.storage_capacity(rows[:1],reserves)["status"],"unknown")

    def test_inode_exhaustion_blocks_positive_byte_headroom(self):
        from decimal import Decimal
        rows=[{"path":"/a","state":"ok","device_id":1,"total_bytes":1000,"available_bytes":500,"inode_total":100,"inode_available":0}]
        r=h.storage_capacity(rows,{"/a":(Decimal("10.5"),20)})
        self.assertEqual(r["status"],"blocked")
        self.assertTrue(r["devices"][0]["inode_exhaustion"])

    def test_capacity_only_never_queries_docker(self):
        from decimal import Decimal
        with mock.patch.object(h,"docker_inventory") as docker, mock.patch.object(h,"builder_cache") as cache:
            r=h.snapshot(["/"],[],capacity_only=True,reserves={"/":(Decimal("0"),0)})
            docker.assert_not_called();cache.assert_not_called()
            self.assertEqual(r["storage_admission"]["status"],"capacity_ok")
            self.assertFalse(r["deletion_authorized"])

    def test_duplicate_and_bad_reserve_arguments(self):
        for rows in ([["/","10.5","0"],["/","10","1"]],[["/","nan","0"]],[["/","10","-1"]],[["relative","10","1"]]):
            with self.assertRaises(ValueError):
                h.parse_reserves(rows)

    def test_invalid_docker_rows_not_green(self):
        responses=[ok_json([{"ID":"a"*64,"State":"running"},{"ID":"a"*64,"State":"exited"}]),
                   ok_json([{"ID":""}]),ok_json([{}])]
        with mock.patch.object(h,"command",side_effect=responses):
            r=h.docker_inventory(2)
        self.assertEqual(set(r["states"].values()),{"unknown"})
        self.assertNotIn("containers_total",r)
        self.assertNotIn("images_unique_id",r)
        self.assertNotIn("volumes_total",r)


    def test_conflicting_device_samples_are_unknown(self):
        from decimal import Decimal
        rows=[{"path":"/a","state":"ok","device_id":1,"total_bytes":1000,"available_bytes":500},
              {"path":"/b","state":"ok","device_id":1,"total_bytes":900,"available_bytes":500}]
        r=h.storage_capacity(rows,{"/a":(Decimal("10.5"),0),"/b":(Decimal("10.5"),0)})
        self.assertEqual(r["status"],"unknown")

    def test_cli_requires_explicit_reserve_and_refuses_missing_path(self):
        import sys
        for args in (["--capacity-only","--require-reserve"],
                     ["--capacity-only","--reserve","/nonexistent-fixture-path","10.5","0"]):
            result=subprocess.run([sys.executable,str(Path(__file__).with_name("host-footprint.py")),*args],capture_output=True,text=True)
            self.assertEqual(result.returncode,2)
            self.assertNotIn("capacity_ok",result.stdout)

import os

class KeptCopiesTests(unittest.TestCase):
    """host-footprint kept: tempfile trees, Docker mocked."""

    def setUp(self):
        import tempfile, shutil, datetime as dt
        self.dt = dt
        self.root = Path(tempfile.mkdtemp(prefix="kept-test."))
        self.addCleanup(shutil.rmtree, self.root)
        self.today = dt.date(2026, 12, 8)

    def write(self, rel, text="x"):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        return p

    def build(self):
        self.write("lab-a/MANIFEST", "Owner: x\n")                         # no review
        self.write("lab-b/MANIFEST.md", "Purpose\nReview: 2026-12-01\n")   # past
        self.write("lab-c/MANIFEST", "review: 2027-01-31 rollback set\n")  # live
        self.write("lab-d/MANIFEST", "next review: 2027-01-31\n")          # not at line start
        self.write("lab-e/MANIFEST", "review: 2026-12-08\n")               # due today
        self.write("lab-a/images.tar", "a" * 100)
        self.write("lab-b/deep/sub/images.oci.tar.zst", "b")
        self.write("lab-c/sub/keep.tar.gz", "c")                            # governed by live MANIFEST
        self.write("loose/old.tar", "d")                                    # no MANIFEST up to root
        self.write("loose/cache.tar.zst", "g")
        self.write("loose/notes.txt", "h")
        self.write("lab-c/.git/objects/pack.tar", "e")                      # .git not walked
        self.write("lab-f/backup/config", "{}")
        (self.root / "lab-f/backup/data").mkdir(parents=True)
        (self.root / "lab-f/backup/keys").mkdir()
        self.write("lab-f/backup/data/00/blob.tar", "f")                    # inside restic repo: not separate
        self.write("lab-f/MANIFEST", "review: 2026-11-30\n")

    def test_scan_lists_undated_past_and_ungoverned_archives(self):
        self.build()
        r = h.scan_kept([str(self.root)], self.today, min_archive_bytes=0)
        self.assertEqual(h.scan_kept([str(self.root)], self.today)["archives"][0]["kind"], "restic_repo")
        m = {Path(x["path"]).relative_to(self.root).as_posix(): x for x in r["manifests"]}
        self.assertEqual(m["lab-a/MANIFEST"]["kind"], "manifest_without_review")
        self.assertEqual(m["lab-b/MANIFEST.md"]["kind"], "manifest_past_review")
        self.assertEqual(m["lab-b/MANIFEST.md"]["review"], "2026-12-01")
        self.assertEqual(m["lab-d/MANIFEST"]["kind"], "manifest_without_review")
        self.assertEqual(m["lab-e/MANIFEST"]["kind"], "manifest_past_review")
        self.assertNotIn("lab-c/MANIFEST", m)
        self.assertGreater(m["lab-a/MANIFEST"]["size_bytes"], 0)
        a = {Path(x["path"]).relative_to(self.root).as_posix(): x for x in r["archives"]}
        self.assertEqual(set(a), {"lab-a/images.tar", "lab-b/deep/sub/images.oci.tar.zst",
                                  "loose/old.tar", "loose/cache.tar.zst", "lab-f/backup"})
        self.assertEqual(a["lab-a/images.tar"]["reason"], "manifest_without_review")
        self.assertEqual(a["lab-b/deep/sub/images.oci.tar.zst"]["reason"], "review_past")
        self.assertEqual(a["loose/old.tar"]["reason"], "no_manifest")
        self.assertEqual(a["lab-f/backup"]["kind"], "restic_repo")
        self.assertEqual(r["unreadable"], [])

    def test_json_manifest_top_level_review_is_live_and_past_at_due_date(self):
        valid = self.write("live/MANIFEST", json.dumps({
            "owner": "synthetic", "review": "2027-01-31",
            "details": {"review": "2026-01-01"},
        }))
        expired = self.write("expired/MANIFEST", json.dumps({"review": "2026-12-08"}))
        self.write("live/images.tar", "x")
        self.write("expired/images.tar", "y")
        self.assertEqual(h.review_state(valid, self.today), ("dated", "2027-01-31"))
        self.assertEqual(h.review_state(expired, self.today), ("past", "2026-12-08"))
        report = h.scan_kept([str(self.root)], self.today, min_archive_bytes=0)
        manifests = {Path(row["path"]).relative_to(self.root).as_posix(): row for row in report["manifests"]}
        self.assertNotIn("live/MANIFEST", manifests)
        self.assertEqual(manifests["expired/MANIFEST"]["kind"], "manifest_past_review")
        archives = {Path(row["path"]).relative_to(self.root).as_posix(): row for row in report["archives"]}
        self.assertNotIn("live/images.tar", archives)
        self.assertEqual(archives["expired/images.tar"]["reason"], "review_past")

    def test_json_manifest_rejects_non_top_level_or_invalid_dates(self):
        cases = [
            {"meta": {"review": "2027-01-31"}},
            {"review": 20270131},
            {"review": None},
            {"review": "2027-1-31"},
            {"review": "2027-01-31T00:00:00Z"},
            {"review": "2027-02-30"},
            ["review: 2027-01-31"],
            {"note": "\nreview: 2027-01-31"},
        ]
        for i, payload in enumerate(cases):
            p = self.write(f"invalid-{i}/MANIFEST", json.dumps(payload))
            with self.subTest(payload=payload):
                self.assertEqual(h.review_state(p, self.today), ("undated", None))
        broken = self.write("broken/MANIFEST", '{"review": "2027-01-31",')
        self.assertEqual(h.review_state(broken, self.today), ("undated", None))
        duplicate = self.write("duplicate/MANIFEST", '{"review": "2026-01-01", "review": "2027-01-31"}')
        self.assertEqual(h.review_state(duplicate, self.today), ("undated", None))

    def test_json_manifest_cli_exposes_only_status_and_never_content(self):
        import sys
        cli = str(Path(__file__).with_name("host-footprint.py"))
        self.write("clean/MANIFEST", json.dumps({"owner": "SECRET_CONTENT_MARKER",
                                                       "review": "2027-01-31"}))
        cmd = [sys.executable, cli, "kept", "--root", str(self.root),
               "--no-docker", "--today", "2026-12-08", "--json"]
        ok = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertNotIn("SECRET_CONTENT_MARKER", ok.stdout)
        self.write("late/MANIFEST", json.dumps({"review": "2026-01-01"}))
        bad = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(bad.returncode, 1, bad.stdout + bad.stderr)
        self.assertNotIn("SECRET_CONTENT_MARKER", bad.stdout)
        report = json.loads(bad.stdout)
        self.assertEqual(report["manifests"][0]["kind"], "manifest_past_review")

    def test_today_override_changes_past(self):
        self.write("lab/MANIFEST", "review: 2026-12-20\n")
        self.assertEqual(h.scan_kept([str(self.root)], self.today)["manifests"], [])
        later = h.scan_kept([str(self.root)], self.dt.date(2026, 12, 21))["manifests"]
        self.assertEqual(later[0]["kind"], "manifest_past_review")

    def test_symlinks_not_followed(self):
        import tempfile, shutil
        outside = Path(tempfile.mkdtemp(prefix="kept-outside."))
        self.addCleanup(shutil.rmtree, outside)
        (outside / "MANIFEST").write_text("none\n")
        (outside / "x.tar").write_text("x")
        os.symlink(outside, self.root / "link")
        r = h.scan_kept([str(self.root)], self.today, min_archive_bytes=0)
        self.assertEqual((r["manifests"], r["archives"]), ([], []))

    def test_cli_exit_codes_and_no_content(self):
        import sys
        tool = str(Path(__file__).with_name("host-footprint.py"))
        self.write("lab/MANIFEST", "review: 2027-01-01\nSECRET_CONTENT_MARKER\n")
        clean = subprocess.run([sys.executable, tool, "kept", "--root", str(self.root), "--no-docker",
                                "--today", "2026-12-08"], capture_output=True, text=True)
        self.assertEqual(clean.returncode, 0, clean.stdout + clean.stderr)
        self.write("lab/old.tar", "x")
        self.write("lab/MANIFEST", "SECRET_CONTENT_MARKER\n")
        found = subprocess.run([sys.executable, tool, "kept", "--root", str(self.root), "--no-docker",
                                "--today", "2026-12-08", "--json", "--min-archive-bytes", "0"], capture_output=True, text=True)
        self.assertEqual(found.returncode, 1, found.stdout + found.stderr)
        self.assertNotIn("SECRET_CONTENT_MARKER", found.stdout)
        report = json.loads(found.stdout)
        self.assertEqual(report["listed"], 2)
        self.assertFalse(report["deletion_authorized"])
        missing = subprocess.run([sys.executable, tool, "kept", "--root", str(self.root / "nope"),
                                  "--no-docker"], capture_output=True, text=True)
        self.assertEqual(missing.returncode, 2)
        self.assertEqual(subprocess.run([sys.executable, tool, "kept", "--no-docker"],
                                        capture_output=True).returncode, 2)  # --root required

    def test_listed_wins_over_incomplete_discovery(self):
        import sys
        tool = str(Path(__file__).with_name("host-footprint.py"))
        self.write("lab/MANIFEST", "no date\n")
        locked = self.root / "locked"
        locked.mkdir()
        os.chmod(locked, 0)
        self.addCleanup(os.chmod, locked, 0o700)
        if os.access(locked, os.R_OK):
            self.skipTest("running as root")
        r = subprocess.run([sys.executable, tool, "kept", "--root", str(self.root), "--no-docker"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("unreadable", r.stdout)
        (self.root / "lab/MANIFEST").write_text("review: 2099-01-01\n")
        r = subprocess.run([sys.executable, tool, "kept", "--root", str(self.root), "--no-docker"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2, r.stdout)

    def test_parse_created_nanoseconds(self):
        a = h.parse_created("2026-12-01T10:00:00.123456789Z")
        self.assertEqual((a.microsecond, a.utcoffset().total_seconds()), (123456, 0))
        self.assertIsNotNone(h.parse_created("2026-12-01T10:00:00+02:00"))
        self.assertIsNone(h.parse_created("yesterday"))

    def test_kept_tags_older_than_newest_of_repo(self):
        ids = {n: "sha256:" + n * 64 for n in "abcde"}
        listing = ok_json([
            {"Repository": "app", "Tag": "latest", "ID": ids["a"]},
            {"Repository": "app", "Tag": "rollback-20261201", "ID": ids["b"]},
            {"Repository": "app", "Tag": "previous", "ID": ids["a"]},          # same image as newest: not listed
            {"Repository": "app", "Tag": "pre-upgrade", "ID": ids["c"]},
            {"Repository": "app", "Tag": "v1", "ID": ids["c"]},                # ordinary tag: not listed
            {"Repository": "solo", "Tag": "rescue-x", "ID": ids["d"]},         # only image of repo: not listed
            {"Repository": "<none>", "Tag": "<none>", "ID": ids["e"]},
        ])
        inspect = ok_json([
            {"Id": ids["a"], "Created": "2026-12-07T10:00:00.999999999Z", "Size": 10},
            {"Id": ids["b"], "Created": "2026-12-01T10:00:00.5Z", "Size": 20},
            {"Id": ids["c"], "Created": "2026-11-01T10:00:00Z", "Size": 30},
            {"Id": ids["d"], "Created": "2026-10-01T10:00:00Z", "Size": 40},
        ])
        with mock.patch.object(h, "command", side_effect=[listing, inspect]) as cmd:
            r = h.kept_tags(2)
        self.assertEqual(cmd.call_count, 2)
        self.assertTrue(all(c.args[0][:3] == ["docker", "image", "ls"] or c.args[0][:3] == ["docker", "image", "inspect"]
                            for c in cmd.call_args_list))
        self.assertEqual(r["state"], "ok")
        self.assertEqual([t["image"] for t in r["tags"]], ["app:pre-upgrade", "app:rollback-20261201"])
        self.assertEqual(r["tags"][1]["size_bytes"], 20)

    def test_docker_unavailable_is_incomplete_not_green(self):
        failed = {"state": "unknown", "reason": "command_not_installed", "duration_ms": 0}
        with mock.patch.object(h, "command", return_value=failed):
            r = h.kept_report([str(self.root)], self.today)
        self.assertEqual(r["status"], "unknown")
        self.assertTrue(r["discovery_incomplete"])
        with mock.patch.object(h, "command") as cmd:
            r = h.kept_report([str(self.root)], self.today, docker=False)
            cmd.assert_not_called()
        self.assertEqual(r["status"], "ok")


if __name__ == "__main__":
    unittest.main()
