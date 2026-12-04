"""Real disposable Git fixtures for read-only capacity and risk classification."""
from pathlib import Path
import importlib.util
import json
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from datetime import datetime, timedelta, timezone

spec = importlib.util.spec_from_file_location("lane_audit", Path(__file__).with_name("lane-audit.py"))
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout.strip()


class LaneTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="lane-audit-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "primary"
        self.root.mkdir()
        git(self.root, "init", "--initial-branch=main")
        git(self.root, "config", "user.email", "fixture@example.invalid")
        git(self.root, "config", "user.name", "Fixture")
        (self.root / "source.txt").write_text("source\n")
        (self.root / ".gitignore").write_text("receipt/\n")
        git(self.root, "add", ".")
        git(self.root, "commit", "-m", "fixture")
        self.head = git(self.root, "rev-parse", "HEAD")
        git(self.root, "update-ref", "refs/remotes/origin/main", self.head)

    def lane(self, name):
        dest = self.root.parent / name
        git(self.root, "worktree", "add", "-b", "lane/" + name, str(dest), self.head)
        return dest

    def claim(self, path, old=False, expired=False):
        now = datetime.now(timezone.utc)
        return {str(path): {
            "owner": "fixture", "plan": "task", "stage": 2,
            "created_at": (now - timedelta(hours=3)).isoformat(),
            "last_verified_at": (now - timedelta(hours=2 if old else 0)).isoformat(),
            "expires_at": (now + timedelta(hours=-1 if expired else 2)).isoformat(),
            "disposition": "integrate",
        }}

    def test_budget_includes_primary_and_missing_claim(self):
        self.assertTrue(audit.inventory(self.root)["admit_another"])
        a = self.lane("a")
        self.assertFalse(audit.inventory(self.root)["admit_another"])
        self.assertTrue(audit.inventory(self.root, claims=self.claim(a))["admit_another"])
        b = self.lane("b")
        full = audit.inventory(self.root, claims=self.claim(a) | self.claim(b))
        self.assertEqual(full["count"], 3)
        self.assertEqual(full["capacity"], "full")
        self.assertFalse(full["admit_another"])
        self.lane("old")
        self.assertEqual(audit.inventory(self.root)["capacity"], "over_budget")

    def test_idle_and_expiry_never_retire(self):
        path = self.lane("old")
        result = audit.inventory(self.root, claims=self.claim(path, old=True, expired=True))
        row = next(item for item in result["worktrees"] if item["path"] == str(path))
        self.assertEqual((row["claim"], row["freshness"], row["disposition"]),
                         ("expired", "idle_review", "review_required"))
        self.assertTrue(path.exists())
        self.assertFalse(result["admit_another"])

    def test_independent_copy_and_explicit_scan(self):
        dest = self.root.parent / "copies"
        dest.mkdir()
        clone = dest / "clone"
        git(dest, "clone", "--no-hardlinks", str(self.root), str(clone))
        linked = self.lane("linked")
        result = audit.inventory(self.root, copies=[clone, linked], scan_roots=[dest])
        self.assertEqual(result["count"], 3)
        self.assertEqual(result["independent_databases"], 1)

    def test_detailed_dirty_ignored_and_unique_ref(self):
        path = self.lane("a")
        git(path, "commit", "--allow-empty", "-m", "unique")
        git(path, "branch", "preserve", "HEAD")
        (path / "source.txt").write_text("edited\n")
        (path / "receipt").mkdir()
        (path / "receipt" / "signing.json").write_text("private fixture\n")
        before = git(path, "status", "--porcelain", "--ignored")
        result = audit.inventory(self.root, detail=True, claims=self.claim(path))
        row = next(item for item in result["worktrees"] if item["path"] == str(path))
        self.assertGreater(row["dirty_or_untracked"], 0)
        self.assertGreater(row["ignored_entries"], 0)
        self.assertGreater(row["local_tips_not_in_tracking_refs"], 0)
        self.assertEqual(row["disposition"], "review_required")
        self.assertEqual(git(path, "status", "--porcelain", "--ignored"), before)
        self.assertNotIn("signing.json", json.dumps(result))
        self.assertNotIn("private fixture", json.dumps(result))

    def test_incomplete_inventory_and_storage_floor_refuse(self):
        result = audit.inventory(self.root, copies=[self.root.parent / "missing"])
        self.assertTrue(result["inventory_incomplete"])
        self.assertFalse(result["admit_another"])
        self.assertFalse(audit.inventory(self.root, min_free_gib=10**9)["admit_another"])


    def remote(self):
        target = self.root.parent / "remote.git"
        target.mkdir()
        git(target, "init", "--bare", "--initial-branch=main")
        git(self.root, "remote", "add", "origin", str(target))
        git(self.root, "push", "-u", "origin", "main")
        return target

    def doctor(self, *, copies=(), **kwargs):
        result = audit.inventory(self.root, copies=copies, detail=True)
        return audit.doctor(result, self.root, **kwargs)

    def row(self, result, path):
        return next(row for row in result["worktrees"] if row["path"] == str(path.resolve()))

    def test_doctor_exact_remote_and_unique_branch(self):
        self.remote()
        lane = self.lane("unique")
        git(lane, "commit", "--allow-empty", "-m", "local-only")
        result = self.doctor(verify_remote=True)
        self.assertTrue(result["doctor"]["remote_verified"])
        row = self.row(result, lane)
        self.assertEqual(row["doctor_state"], "keep_unique_or_unverified_refs")
        self.assertFalse(row["deletion_authorized"])
        self.assertTrue(any(ref["ref"] == "refs/heads/lane/unique" and not ref["exact_remote_backup"] for ref in row["refs"]))
        git(lane, "push", "origin", "HEAD:refs/heads/lane/unique")
        row = self.row(self.doctor(verify_remote=True), lane)
        self.assertEqual(row["doctor_state"], "review_remote_backed_unmerged")

    def test_doctor_stale_remote_is_not_admission(self):
        remote = self.remote()
        external = self.root.parent / "writer"
        git(remote, "clone", str(remote), str(external))
        git(external, "config", "user.name", "Fixture")
        git(external, "config", "user.email", "fixture@example.invalid")
        git(external, "commit", "--allow-empty", "-m", "new main")
        git(external, "push", "origin", "main")
        before = git(self.root, "rev-parse", "refs/remotes/origin/main")
        result = self.doctor(verify_remote=True)
        self.assertEqual(result["doctor"]["remote_status"], "stale_or_unknown")
        self.assertFalse(result["admit_another"])
        self.assertTrue(result["inventory_incomplete"])
        self.assertEqual(git(self.root, "rev-parse", "refs/remotes/origin/main"), before)

    def test_doctor_tag_stash_and_ignored_receipt(self):
        self.remote()
        lane = self.lane("evidence")
        (lane / "receipt").mkdir()
        (lane / "receipt" / "signed.txt").write_text("fixture receipt")
        row = self.row(self.doctor(verify_remote=True), lane)
        self.assertEqual(row["doctor_state"], "review_preserve_ignored_evidence")
        git(lane, "tag", "local-evidence")
        row = self.row(self.doctor(verify_remote=True), lane)
        self.assertEqual(row["doctor_state"], "keep_unique_or_unverified_refs")
        git(lane, "push", "origin", "refs/tags/local-evidence")
        (lane / "source.txt").write_text("stashed private fixture")
        git(lane, "stash", "push", "-m", "test")
        row = self.row(self.doctor(verify_remote=True), lane)
        self.assertTrue(any(f["ref"] == "refs/stash" and f["relation"] == "special_ref_review" for f in row["refs"]))
        self.assertEqual(row["doctor_state"], "keep_unique_or_unverified_refs")
        self.assertNotIn("fixture receipt", json.dumps(row))

    def test_doctor_independent_unique_object_and_locked_lane(self):
        remote = self.remote()
        clone = self.root.parent / "copy"
        git(remote, "clone", "--no-hardlinks", str(remote), str(clone))
        git(clone, "config", "user.email", "fixture@example.invalid")
        git(clone, "config", "user.name", "Fixture")
        git(clone, "commit", "--allow-empty", "-m", "copy only")
        lane = self.lane("locked")
        git(self.root, "worktree", "lock", str(lane))
        result = self.doctor(copies=[clone], verify_remote=True)
        copied = self.row(result, clone)
        self.assertEqual(copied["doctor_state"], "keep_unique_or_unverified_refs")
        self.assertTrue(any(f["relation"] == "object_unavailable_in_canonical" for f in copied["refs"]))
        self.assertEqual(self.row(result, lane)["doctor_state"], "keep_active_or_protected")

    def test_doctor_distinguishes_patch_equivalence(self):
        self.remote()
        lane = self.lane("patch")
        (lane / "source.txt").write_text("same patch\n")
        git(lane, "commit", "-am", "branch patch")
        tip = git(lane, "rev-parse", "HEAD")
        (self.root / "source.txt").write_text("same patch\n")
        git(self.root, "commit", "-am", "integrated differently")
        git(self.root, "push", "origin", "main")
        row = self.row(self.doctor(verify_remote=True, patch_equivalence=True), lane)
        self.assertTrue(any(f["oid"] == tip and f["relation"] == "patch_equivalent_review" for f in row["refs"]))
        self.assertFalse(row["deletion_authorized"])
        self.assertEqual(row["doctor_state"], "keep_unique_or_unverified_refs")

    def test_doctor_mount_and_explicit_owner_fences(self):
        self.remote()
        lane = self.lane("mount")
        with patch.object(audit, "inspect_docker_mounts", return_value=[
            (lane / "src", "running", "fixture-live"),
            (lane.parent, "running", "fixture-host-monitor"),
            (lane, "exited", "fixture-stopped"),
        ]):
            result = self.doctor(verify_remote=True, docker_mounts=True)
        row = self.row(result, lane)
        self.assertEqual(row["mounts"]["direct_running"], 1)
        self.assertEqual(row["mounts"]["direct_other"], 1)
        self.assertEqual(row["mounts"]["parent_mounts_review"], 1)
        self.assertEqual(row["doctor_state"], "keep_active_or_protected")
        result = self.doctor(verify_remote=True, owner_keep=[lane])
        self.assertTrue(self.row(result, lane)["owner_keep_explicit"])
        self.assertIn("Deletion authorized: **no**", audit.markdown_report(result))
        self.assertNotIn(str(lane), audit.markdown_report(result, summary=True))

    def test_doctor_default_no_network_and_unavailable_docker(self):
        self.remote()
        with patch.object(audit, "inspect_docker_mounts", side_effect=OSError("fixture unavailable")):
            result = self.doctor(docker_mounts=True)
        self.assertEqual(result["doctor"]["remote_status"], "tracking_only")
        self.assertEqual(result["doctor"]["docker_coverage"], "unavailable")
        self.assertFalse(result["admit_another"])



    def test_doctor_detached_reflog_risk_is_retained(self):
        self.remote()
        lane = self.lane("detached")
        git(lane, "switch", "--detach", self.head)
        git(lane, "commit", "--allow-empty", "-m", "detached unique")
        unique = git(lane, "rev-parse", "HEAD")
        git(lane, "switch", "--detach", self.head)
        row = self.row(self.doctor(verify_remote=True), lane)
        self.assertTrue(row["detached"])
        self.assertIn(unique, row["reflog_risk_oids"])
        self.assertEqual(row["doctor_state"], "keep_unique_or_unverified_refs")

    def test_doctor_shallow_copy_is_incomplete_evidence(self):
        remote = self.remote()
        clone = self.root.parent / "copy with spaces"
        git(remote, "clone", "--depth=1", remote.as_uri(), str(clone))
        row = self.row(self.doctor(copies=[clone], verify_remote=True), clone)
        self.assertTrue(row["shallow"])
        self.assertEqual(row["doctor_state"], "keep_incomplete_evidence")
        self.assertFalse(row["deletion_authorized"])

    def test_doctor_parent_mount_does_not_imply_running_application(self):
        self.remote()
        lane = self.lane("parent")
        with patch.object(audit, "inspect_docker_mounts", return_value=[
            (lane.parent, "running", "fixture-monitor"),
        ]):
            result = self.doctor(verify_remote=True, docker_mounts=True)
        row = self.row(result, lane)
        self.assertEqual(row["mounts"]["direct_running"], 0)
        self.assertEqual(row["doctor_state"], "review_runtime_evidence")
        self.assertFalse(row["deletion_authorized"])


if __name__ == "__main__":
    unittest.main()
