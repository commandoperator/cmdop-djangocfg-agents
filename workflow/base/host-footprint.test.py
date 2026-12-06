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


if __name__ == "__main__":
    unittest.main()
