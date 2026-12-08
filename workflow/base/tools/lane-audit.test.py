"""Real disposable Git fixtures for read-only capacity and risk classification."""
from pathlib import Path
import importlib.util
import json
import hashlib
import os
import tarfile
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

    def declaration(self, *, copies=(), roots=(), minimum=1):
        return {"canonical": self.root, "copies": list(copies), "roots": list(roots),
                "known_minimum": minimum, "owner": "fixture"}

    def test_batch_commit_presence_matches_single_queries(self):
        git(self.root, "tag", "-a", "test-tag", "-m", "tag", self.head)
        tag = git(self.root, "rev-parse", "test-tag")
        blob = git(self.root, "rev-parse", "HEAD:source.txt")
        missing = "f" * len(self.head)
        values = [self.head, tag, blob, missing, self.head]
        expected = {oid: audit.exit_code(self.root, "cat-file", "-e", oid + "^{commit}") == 0
                    for oid in values}
        observed = {}
        with patch.object(audit, "git", wraps=audit.git) as run:
            audit.batch_commit_presence(self.root, values, observed)
            audit.batch_commit_presence(self.root, values, observed)
            self.assertEqual(run.call_count, 1)
        self.assertEqual(observed, expected)
        self.assertEqual(audit.relation(self.root, self.head, missing, {}, presence=observed),
                         "object_unavailable_in_canonical")

    def test_batch_commit_presence_rejects_incomplete_or_invalid_results(self):
        for answer in ("", self.head + " blob\n", self.head + " commit\nextra\n"):
            with self.subTest(answer=answer), patch.object(audit, "git", return_value=answer):
                cache = {}
                with self.assertRaises(ValueError):
                    audit.batch_commit_presence(self.root, [self.head], cache)
                self.assertEqual(cache, {})
        with self.assertRaises(ValueError):
            audit.batch_commit_presence(self.root, ["bad"], {})

    def test_budget_includes_primary_and_missing_claim(self):
        undeclared = audit.inventory(self.root)
        self.assertEqual(undeclared["capacity"], "unknown")
        self.assertTrue(undeclared["inventory_incomplete"])
        self.assertFalse(undeclared["admit_another"])
        declared = self.declaration()
        local = audit.inventory(self.root, declaration=declared)
        self.assertTrue(local["local_capacity_candidate"])
        self.assertFalse(local["admit_another"])  # no fresh remote proof
        a = self.lane("a")
        self.assertFalse(audit.inventory(self.root, declaration=declared)["local_capacity_candidate"])
        self.assertTrue(audit.inventory(self.root, claims=self.claim(a), declaration=declared)["local_capacity_candidate"])
        b = self.lane("b")
        full = audit.inventory(self.root, claims=self.claim(a) | self.claim(b), declaration=declared)
        self.assertEqual(full["count"], 3)
        self.assertEqual(full["capacity"], "full")
        self.assertFalse(full["admit_another"])
        self.lane("old")
        self.assertEqual(audit.inventory(self.root, declaration=declared)["capacity"], "over_budget")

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
        self.assertFalse(audit.inventory(self.root, min_free_gib=10**9, declaration=self.declaration())["local_capacity_candidate"])


    def remote(self):
        target = self.root.parent / "remote.git"
        target.mkdir()
        git(target, "init", "--bare", "--initial-branch=main")
        git(self.root, "remote", "add", "origin", str(target))
        git(self.root, "push", "-u", "origin", "main")
        return target

    def doctor(self, *, copies=(), **kwargs):
        result = audit.inventory(self.root, copies=copies, detail=True, declaration=self.declaration(copies=copies))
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


    def test_declared_nested_clones_and_undeclared_false_green(self):
        dest = self.root.parent / "isolated"
        dest.mkdir()
        for name in ("one", "two", "three"):
            parent = dest / name
            parent.mkdir()
            git(parent, "clone", "--no-hardlinks", str(self.root), str(parent / "repo"))
        isolated = dest / "one/repo"
        observed = audit.inventory(isolated)
        self.assertEqual(observed["count"], 1)
        self.assertEqual(observed["capacity"], "unknown")
        self.assertFalse(observed["admit_another"])
        declared = audit.inventory(isolated, declaration=self.declaration(roots=[(dest, [["*", "repo"]])]))
        self.assertEqual(declared["count"], 4)
        self.assertEqual(declared["capacity"], "over_budget")
        self.assertFalse(declared["inventory_incomplete"])
        self.assertFalse(declared["admit_another"])

    def test_declaration_schema_and_missing_claims(self):
        path = self.root.parent / "inventory.json"
        data = {"schema": 1, "owner": "fixture", "coverage_confirmed": True,
                "canonical": str(self.root), "copy_roots": [], "copies": [], "known_minimum": 2}
        path.write_text(json.dumps(data))
        result = audit.inventory(self.root, declaration=audit.read_inventory(path))
        self.assertIn("below_declared_known_minimum", result["issues"])
        self.assertEqual(result["capacity"], "unknown")
        data["known_minimum"] = 1
        path.write_text(json.dumps(data))
        result = audit.inventory(self.root, declaration=audit.read_inventory(path), claims=self.claim(self.root.parent / "absent"))
        self.assertIn("claim_paths_not_observed", result["issues"])
        self.assertFalse(result["local_capacity_candidate"])
        data["copy_roots"] = [{"path": str(self.root.parent), "patterns": ["../*"]}]
        path.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            audit.read_inventory(path)

    def test_cli_admission_needs_declaration_and_current_remote(self):
        self.remote()
        script = Path(__file__).with_name("lane-audit.py")
        config = self.root.parent / "inventory.json"
        config.write_text(json.dumps({"schema": 1, "owner": "fixture", "coverage_confirmed": True,
            "canonical": str(self.root), "copy_roots": [], "copies": []}))
        import sys
        def cli(*args):
            result = subprocess.run([sys.executable, str(script), "--project", str(self.root), "--admit", "--summary", *args],
                                    capture_output=True, text=True)
            return result.returncode, json.loads(result.stdout)
        rc, result = cli()
        self.assertEqual(rc, 1)
        self.assertTrue(result["inventory_incomplete"])
        rc, result = cli("--inventory", str(config))
        self.assertEqual(rc, 1)
        self.assertEqual(result["remote_status"], "not_verified")
        rc, result = cli("--inventory", str(config), "--verify-remote")
        self.assertEqual(rc, 0)
        self.assertTrue(result["admit_another"])
        self.assertNotIn("canonical_checkout", result)

    def test_primary_path_with_separate_metadata_directory(self):
        dest = self.root.parent / "separate"
        metadata = self.root.parent / "metadata"
        dest.mkdir()
        git(dest, "init", "--initial-branch=main", "--separate-git-dir", str(metadata))
        git(dest, "config", "user.email", "fixture@example.invalid")
        git(dest, "config", "user.name", "Fixture")
        git(dest, "commit", "--allow-empty", "-m", "separate metadata")
        result = audit.inventory(dest, declaration={"canonical": dest, "copies": [], "roots": [], "known_minimum": 1, "owner": "fixture"})
        self.assertEqual(result["worktrees"][0]["path"], str(dest))
        self.assertEqual(result["worktrees"][0]["claim"], "primary")


    def test_missing_tracking_ref_has_distinct_reason(self):
        self.remote()
        git(self.root, "update-ref", "-d", "refs/remotes/origin/main")
        result = self.doctor(verify_remote=True)
        self.assertEqual(result["remote_status"], "tracking_ref_absent")
        self.assertFalse(result["admit_another"])
        self.assertTrue(result["inventory_incomplete"])


    def test_mixed_shared_root_filters_foreign_repositories(self):
        self.remote()
        root = self.root.parent / "shared"
        root.mkdir()
        clone = root / "task" / "repo"
        clone.parent.mkdir()
        git(clone.parent, "clone", "--no-hardlinks", str(self.root), str(clone))
        foreign = root / "other"
        foreign.mkdir()
        git(foreign, "init", "--initial-branch=main")
        git(foreign, "remote", "add", "origin", "https://example.invalid/another/project.git")
        linked = root / "linked"
        git(self.root, "worktree", "add", "-b", "lane/linked", str(linked), self.head)
        # Unknown remote-less copy remains a coverage issue, not a foreign
        # count or a falsely identified same-project checkout.
        unknown = root / "unknown"
        unknown.mkdir()
        git(unknown, "init", "--initial-branch=main")
        result = audit.inventory(self.root, declaration=self.declaration(
            roots=[(root, [["*"], ["*", "repo"]])],
        ))
        self.assertEqual(result["count"], 3)
        self.assertEqual(result["identity_coverage"]["foreign_stores_excluded"], 1)
        self.assertEqual(result["identity_coverage"]["unknown_stores"], 1)
        self.assertEqual(result["identity_coverage"]["remote_matched_stores"], 1)
        self.assertTrue(result["inventory_incomplete"])
        self.assertEqual(result["capacity"], "unknown")
        self.assertFalse(result["admit_another"])

    def test_remote_aliases_and_credential_safe_normalization(self):
        self.assertEqual(
            audit.normalize_remote("https://fixture-user:fixture-secret@example.invalid/team/repo.git", self.root),
            audit.normalize_remote("git@example.invalid:team/repo.git", self.root),
        )
        self.assertNotEqual(
            audit.normalize_remote("ssh://git@example.invalid:2222/team/repo.git", self.root),
            audit.normalize_remote("https://example.invalid/team/repo.git", self.root),
        )
        self.assertIsNone(audit.normalize_remote("ext::unsafe-helper", self.root))
        self.assertIsNone(audit.normalize_remote("https://example.invalid/team/repo.git?fixture=1", self.root))
        git(self.root, "remote", "add", "origin", "https://example.invalid/team/repo.git")
        root = self.root.parent / "aliases"
        root.mkdir()
        copy = root / "copy"
        git(root, "clone", "--no-hardlinks", str(self.root), str(copy))
        git(copy, "remote", "set-url", "origin", "git@old.example.invalid:team/repo.git")
        declaration = self.declaration(roots=[(root, [["*"]])])
        result = audit.inventory(self.root, declaration=declaration)
        self.assertEqual(result["count"], 1)
        declaration["remote_aliases"] = [audit.normalize_remote("https://old.example.invalid/team/repo.git", self.root)]
        result = audit.inventory(self.root, declaration=declaration)
        self.assertEqual(result["count"], 2)
        self.assertEqual(result["identity_coverage"]["remote_matched_stores"], 1)
        self.assertNotIn("old.example.invalid", json.dumps(result))

    def test_explicit_isolated_clone_is_owner_attested_not_foreign(self):
        root = self.root.parent / "copies"
        root.mkdir()
        clone = root / "isolated"
        git(root, "clone", "--no-hardlinks", str(self.root), str(clone))
        git(clone, "remote", "remove", "origin")
        result = audit.inventory(self.root, declaration=self.declaration(
            copies=[clone], roots=[(root, [["*"]])],
        ))
        self.assertEqual(result["count"], 2)
        self.assertEqual(result["identity_coverage"]["owner_attested_stores"], 1)
        self.assertEqual(result["identity_coverage"]["unknown_stores"], 0)
        self.assertFalse(result["inventory_incomplete"])

    def test_native_remove_gate_detects_deinitialized_metadata_in_one_census(self):
        module = self.root.parent / "native-gate-child"
        module.mkdir()
        git(module, "init", "--initial-branch=main")
        git(module, "config", "user.name", "Fixture")
        git(module, "config", "user.email", "fixture@example.invalid")
        git(module, "commit", "--allow-empty", "-m", "child")
        git(self.root, "-c", "protocol.file.allow=always", "submodule", "add", str(module), "child")
        git(self.root, "commit", "-m", "gitlink")
        self.head = git(self.root, "rev-parse", "HEAD")
        active = self.lane("populated")
        vacant = self.lane("never-initialized")
        git(active, "-c", "protocol.file.allow=always", "submodule", "update", "--init")
        before = audit.inventory(self.root, declaration=self.declaration())
        self.assertEqual(self.row(before, active)["native_remove_gate"], "per_worktree_modules_metadata")
        self.assertEqual(self.row(before, vacant)["native_remove_gate"], "no_submodule_blocker_observed")
        git(active, "submodule", "deinit", "--", "child")
        admin = Path(git(active, "rev-parse", "--absolute-git-dir"))
        self.assertTrue((admin / "modules").is_dir())
        refused = subprocess.run(["git", "-C", str(self.root), "worktree", "remove", str(active)],
                                 capture_output=True, text=True)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("submodules", refused.stderr)
        after = audit.inventory(self.root, declaration=self.declaration())
        self.assertEqual(self.row(after, active)["native_remove_gate"], "per_worktree_modules_metadata")
        self.assertEqual(after["native_remove_gate_counts"]["per_worktree_modules_metadata"], 1)
        self.assertFalse(self.row(after, active)["deletion_authorized"])
        self.assertTrue(active.exists())

    def test_native_single_force_is_recoverable_only_in_disposable_fixture(self):
        # This is deliberately NOT a retirement command or permission for real
        # checkouts. All repositories here were created inside TemporaryDirectory.
        module = self.root.parent / "archive-child"
        module.mkdir()
        git(module, "init", "--initial-branch=main")
        git(module, "config", "user.name", "Fixture")
        git(module, "config", "user.email", "fixture@example.invalid")
        git(module, "commit", "--allow-empty", "-m", "child")
        git(self.root, "-c", "protocol.file.allow=always", "submodule", "add", str(module), "child")
        git(self.root, "commit", "-m", "gitlink")
        self.head = git(self.root, "rev-parse", "HEAD")
        target, keep = self.lane("retire"), self.lane("keep")
        for checkout in (target, keep):
            git(checkout, "-c", "protocol.file.allow=always", "submodule", "update", "--init")
        child = target / "child"
        pin = git(child, "rev-parse", "HEAD")
        git(child, "config", "user.name", "Fixture")
        git(child, "config", "user.email", "fixture@example.invalid")
        git(child, "switch", "-c", "private")
        git(child, "commit", "--allow-empty", "-m", "reflog-only child commit")
        unique = git(child, "rev-parse", "HEAD")
        git(child, "switch", "--detach", pin)
        git(child, "branch", "-D", "private")
        blob = subprocess.check_output(["git", "-C", str(child), "hash-object", "-w", "--stdin"],
                                       input=b"synthetic unreachable blob").decode().strip()
        admin = Path(git(target, "rev-parse", "--absolute-git-dir"))
        child_admin = Path(git(child, "rev-parse", "--absolute-git-dir"))
        (child_admin / "info").mkdir(exist_ok=True)
        (child_admin / "info/exclude").write_text("private.bin\n")
        (child / "private.bin").write_bytes(b"synthetic private receipt")
        self.assertEqual(git(target, "status", "--porcelain", "--ignore-submodules=none"), "")
        self.assertEqual(git(child, "status", "--porcelain"), "")
        common = self.root / ".git"
        self.assertEqual(admin, common / "worktrees/retire")
        self.assertEqual(child_admin, admin / "modules/child")

        def snapshot(path):
            result = {}
            for item in path.rglob("*"):
                key = str(item.relative_to(path))
                mode = item.lstat().st_mode
                if item.is_symlink():
                    result[key] = (mode, os.readlink(item))
                elif item.is_file():
                    result[key] = (mode, hashlib.sha256(item.read_bytes()).hexdigest())
                else:
                    self.assertTrue(item.is_dir())
                    result[key] = (mode, None)
            return result

        archive = self.root.parent / "fixture.tar.gz"
        before = (snapshot(common), snapshot(target))
        with tarfile.open(archive, "w:gz") as stream:
            stream.add(common, arcname="primary/.git")
            stream.add(target, arcname="retire")
        archive.chmod(0o600)
        restored = self.root.parent / "restored"
        restored.mkdir()
        with tarfile.open(archive) as stream:
            for member in stream.getmembers():
                path = Path(member.name)
                self.assertFalse(path.is_absolute() or ".." in path.parts)
                self.assertIn(path.parts[0], ("primary", "retire"))
                self.assertTrue(member.isdir() or member.isfile() or member.islnk())
                if member.islnk():
                    link = Path(member.linkname)
                    self.assertFalse(link.is_absolute() or ".." in link.parts)
                    self.assertIn(link.parts[0], ("primary", "retire"))
            # Only the exact self-generated fixture is extracted. Preserve Git
            # object modes; the data filter changes read-only objects to 0644.
            stream.extractall(restored, filter="fully_trusted")
        restored_common = restored / "primary/.git"
        restored_target = restored / "retire"
        self.assertEqual((snapshot(restored_common), snapshot(restored_target)), before)
        restored_admin = restored_common / "worktrees/retire"
        (restored_target / ".git").write_text(f"gitdir: {restored_admin}\n")
        (restored_admin / "gitdir").write_text(str(restored_target / ".git") + "\n")
        restored_child = restored_target / "child"
        self.assertEqual(Path(git(restored_target, "rev-parse", "--absolute-git-dir")), restored_admin)
        self.assertEqual(Path(git(restored_child, "rev-parse", "--absolute-git-dir")),
                         restored_admin / "modules/child")
        self.assertEqual(Path(git(restored_child, "rev-parse", "--show-toplevel")), restored_child)
        self.assertEqual(git(restored_target, "rev-parse", "HEAD"), self.head)
        self.assertEqual(git(restored_target, "status", "--porcelain", "--ignore-submodules=none"), "")
        for args in (("rev-parse", "HEAD"), ("for-each-ref", "--format=%(refname) %(objectname)"),
                     ("reflog", "show", "--all", "--format=%H")):
            self.assertEqual(git(restored_child, *args), git(child, *args))
        self.assertEqual(git(restored_child, "cat-file", "-t", unique), "commit")
        self.assertEqual(git(restored_child, "cat-file", "-t", blob), "blob")
        self.assertEqual(sorted(git(restored_child, "fsck", "--full", "--no-reflogs", "--unreachable").splitlines()),
                         sorted(git(child, "fsck", "--full", "--no-reflogs", "--unreachable").splitlines()))
        self.assertEqual((restored_child / "private.bin").read_bytes(), (child / "private.bin").read_bytes())

        keep_admin = Path(git(keep, "rev-parse", "--absolute-git-dir"))
        def protected():
            return ((common / "config").read_bytes(), git(self.root, "for-each-ref", "--format=%(refname) %(objectname)"),
                    snapshot(keep), snapshot(keep_admin), git(self.root, "rev-parse", "HEAD"))
        pinned = protected()
        refusal = subprocess.run(["git", "-C", str(self.root), "worktree", "remove", str(target)],
                                 text=True, capture_output=True)
        self.assertNotEqual(refusal.returncode, 0)
        self.assertIn("submodules", refusal.stderr)
        self.assertFalse((admin / "locked").exists())
        self.assertEqual(git(target, "status", "--porcelain", "--ignore-submodules=none"), "")
        git(self.root, "worktree", "remove", "--force", str(target))
        self.assertFalse(target.exists())
        self.assertFalse(admin.exists())
        self.assertEqual(protected(), pinned)
        self.assertEqual(git(restored_child, "cat-file", "-t", unique), "commit")

    def test_directory_only_ignore_after_generated_retirement(self):
        target = self.root / "receipt"
        target.mkdir()
        (target / "index.html").write_text("generated")
        self.assertEqual(git(self.root, "check-ignore", "receipt"), "receipt")
        self.assertEqual(git(self.root, "ls-files", "--", "receipt"), "")
        (target / "index.html").unlink()
        target.rmdir()
        self.assertFalse(target.exists())
        self.assertEqual(git(self.root, "check-ignore", "--no-index", "receipt/index.html"), "receipt/index.html")
        self.assertEqual(git(self.root, "status", "--porcelain"), "")

    def test_native_gate_is_not_a_cleanliness_or_removal_grant(self):
        lane = self.lane("dirty")
        (lane / "source.txt").write_text("changed")
        result = audit.inventory(self.root, declaration=self.declaration(), detail=True)
        row = self.row(result, lane)
        self.assertEqual(row["native_remove_gate"], "no_submodule_blocker_observed")
        self.assertGreater(row["dirty_or_untracked"], 0)
        self.assertFalse(row["deletion_authorized"])
        git(self.root, "worktree", "lock", str(lane))
        result = audit.inventory(self.root, declaration=self.declaration())
        self.assertTrue(self.row(result, lane)["locked"])
        self.assertFalse(self.row(result, lane)["deletion_authorized"])

    def test_git_submodule_and_shared_container_are_separate_project_scopes(self):
        parent_remote = self.remote()
        module = self.root.parent / "module-source"
        module.mkdir()
        git(module, "init", "--initial-branch=main")
        git(module, "config", "user.name", "Fixture")
        git(module, "config", "user.email", "fixture@example.invalid")
        (module / "module.txt").write_text("module fixture\n")
        git(module, "add", ".")
        git(module, "commit", "-m", "module")
        git(self.root, "-c", "protocol.file.allow=always", "submodule", "add", str(module), "deps/module")
        git(self.root, "commit", "-m", "gitlink")
        git(self.root, "push", "origin", "main")
        child = self.root / "deps/module"
        result = self.doctor(verify_remote=True)
        parent = self.row(result, self.root)
        self.assertEqual(result["count"], 1)
        link, = parent["submodules"]["gitlinks"]
        self.assertEqual(link["state"], "pinned")
        self.assertEqual(link["actual_head"], git(child, "rev-parse", "HEAD"))
        self.assertEqual(audit.submodule_topology(child)["superproject_checkout"], str(self.root))
        child_result = audit.inventory(child, declaration={
            "canonical": child, "copies": [], "roots": [], "known_minimum": 1, "owner": "fixture",
        })
        self.assertEqual(child_result["count"], 1)
        self.assertEqual(child_result["worktrees"][0]["path"], str(child))
        self.assertNotEqual(child_result["worktrees"][0]["common_dir"], parent["common_dir"])
        # One Docker process can consume both repos. Its identity is not
        # exclusive ownership by either Git project or a deletion grant.
        mounts = [(self.root, "running", "fixture-shared"), (child, "running", "fixture-shared")]
        self.assertEqual(audit.mount_fence(self.root, mounts)["direct_running"], 1)
        self.assertEqual(audit.mount_fence(self.root, mounts)["direct_bind_count"], 2)
        self.assertEqual(audit.mount_fence(child, mounts)["direct_running"], 1)
        self.assertTrue(parent["submodule_review_required"])
        self.assertEqual(audit.mount_fence(child, mounts)["parent_mounts_review"], 1)
        self.assertFalse(parent["deletion_authorized"])
        git(child, "config", "user.name", "Fixture")
        git(child, "config", "user.email", "fixture@example.invalid")
        git(child, "commit", "--allow-empty", "-m", "module-only work")
        self.assertEqual(audit.submodule_topology(self.root)["gitlinks"][0]["state"], "checkout_differs_from_pin")
        # Child has a separate local-only ref and ignored receipt even
        # though the parent was previously integrated by exact SHA.
        (child / ".gitignore").write_text("receipt/\n")
        git(child, "add", ".gitignore")
        git(child, "commit", "-m", "private fixture ignore")
        (child / "receipt").mkdir()
        (child / "receipt" / "evidence.json").write_text("synthetic ignored receipt")
        git(child, "branch", "unique-child")
        row = audit.submodule_topology(self.root)["gitlinks"][0]
        self.assertEqual(row["state"], "checkout_differs_from_pin")
        self.assertTrue(row["declared_in_gitmodules"])
        self.assertGreater(row["ignored_entries"], 0)
        self.assertTrue(any(r["ref"] == "refs/heads/unique-child" for r in row["local_refs"]))
        self.assertEqual(row["remote_backup"], "not_verified")
        self.assertNotIn("synthetic ignored receipt", json.dumps(row))
        self.assertFalse(row["deletion_authorized"])


    def test_recursive_initialized_submodules_and_nested_foreign_source(self):
        self.remote()
        grandchild = self.root.parent / "grandchild-source"
        child = self.root.parent / "child-source"
        for source in (grandchild, child):
            source.mkdir()
            git(source, "init", "--initial-branch=main")
            git(source, "config", "user.name", "Fixture")
            git(source, "config", "user.email", "fixture@example.invalid")
            git(source, "commit", "--allow-empty", "-m", "fixture")
        git(child, "-c", "protocol.file.allow=always", "submodule", "add", str(grandchild), "nested")
        git(child, "commit", "-m", "nested gitlink")
        git(self.root, "-c", "protocol.file.allow=always", "submodule", "add", str(child), "child")
        git(self.root, "-c", "protocol.file.allow=always", "submodule", "update", "--init", "--recursive")
        git(self.root, "commit", "-m", "child gitlink")
        git(self.root, "push", "origin", "main")
        topology = audit.submodule_topology(self.root)
        nested, = topology["gitlinks"][0]["nested"]["gitlinks"]
        self.assertEqual(nested["state"], "pinned")
        self.assertFalse(topology["coverage_incomplete"])
        # Independent nested repository not declared in .gitmodules.
        other = self.root / "untracked-module"
        other.mkdir()
        git(other, "init", "--initial-branch=main")
        git(other, "remote", "add", "origin", "https://example.invalid/other/repo.git")
        result = audit.inventory(self.root, detail=True, declaration=self.declaration(
            roots=[(self.root, [["untracked-module"], ["child"], ["child", "nested"]])],
        ))
        self.assertEqual(result["count"], 1)
        # The two child origins are local sources outside the owner
        # census. Their topology is a separate Git project relation,
        # but their source identity cannot be excluded as verified foreign.
        self.assertEqual(result["identity_coverage"]["foreign_stores_excluded"], 1)
        self.assertEqual(result["identity_coverage"]["unknown_stores"], 2)
        self.assertTrue(result["inventory_incomplete"])
        result = audit.doctor(result, self.root, verify_remote=True)
        row = self.row(result, self.root)
        self.assertTrue(any(v["path"] == str(other) and v["scope"] == "foreign"
                            for v in row["nested_repository_boundaries"]))
        self.assertTrue(row["submodule_review_required"])
        self.assertFalse(row["deletion_authorized"])


    def test_two_hop_local_clone_chain_and_foreign_history(self):
        git(self.root, "remote", "add", "origin", "git@example.invalid:team/source.git")
        root = self.root.parent / "chain"
        root.mkdir()
        middle = root / "middle"
        leaf = root / "leaf"
        git(root, "clone", "--no-hardlinks", str(self.root), str(middle))
        git(middle, "remote", "set-url", "origin", "https://example.invalid/team/source.git")
        git(root, "clone", "--no-hardlinks", str(middle), str(leaf))
        foreign_source = root / "foreign-source"
        foreign_source.mkdir()
        git(foreign_source, "init", "--initial-branch=main")
        git(foreign_source, "config", "user.name", "Fixture")
        git(foreign_source, "config", "user.email", "fixture@example.invalid")
        git(foreign_source, "commit", "--allow-empty", "-m", "unrelated root")
        git(foreign_source, "remote", "add", "origin", "https://example.invalid/team/unrelated.git")
        foreign_clone = root / "foreign-clone"
        git(root, "clone", "--no-hardlinks", str(foreign_source), str(foreign_clone))
        result = audit.inventory(self.root, declaration=self.declaration(roots=[(root, [["*"]])]))
        self.assertEqual(result["count"], 3)
        self.assertEqual(result["identity_coverage"]["remote_matched_stores"], 2)
        self.assertEqual(result["identity_coverage"]["foreign_stores_excluded"], 2)
        self.assertFalse(result["inventory_incomplete"])
        self.assertFalse(result["admit_another"])
        self.assertNotIn("example.invalid", json.dumps(result))

    def test_chain_requires_declared_target_and_shared_history(self):
        git(self.root, "remote", "add", "origin", "https://example.invalid/team/source.git")
        root = self.root.parent / "chain"
        root.mkdir()
        source = self.root.parent / "unlisted"
        git(root, "clone", "--no-hardlinks", str(self.root), str(source))
        git(source, "remote", "set-url", "origin", "https://example.invalid/team/source.git")
        leaf = root / "leaf"
        git(root, "clone", "--no-hardlinks", str(source), str(leaf))
        result = audit.inventory(self.root, declaration=self.declaration(roots=[(root, [["*"]])]))
        self.assertEqual(result["identity_coverage"]["unknown_stores"], 1)
        self.assertFalse(result["admit_another"])
        # Replace the source with a different history that happens to
        # name the same remote. This cannot establish the local hop.
        old = self.root.parent / "previous-source"
        source.rename(old)
        source.mkdir()
        git(source, "init", "--initial-branch=main")
        git(source, "config", "user.name", "Fixture")
        git(source, "config", "user.email", "fixture@example.invalid")
        git(source, "commit", "--allow-empty", "-m", "different root")
        git(source, "remote", "add", "origin", "https://example.invalid/team/source.git")
        result = audit.inventory(self.root, declaration=self.declaration(
            roots=[(root, [["*"]]), (self.root.parent, [["unlisted"]])],
        ))
        boundary = next(x for x in result["source_boundaries"] if x["path"] == str(leaf))
        self.assertEqual(boundary["scope"], "unknown")
        self.assertTrue(result["inventory_incomplete"])

    def test_chain_cycles_missing_symlinks_and_credentialed_source_are_unknown(self):
        git(self.root, "remote", "add", "origin", "https://example.invalid/team/source.git")
        root = self.root.parent / "chain"
        root.mkdir()
        middle = root / "middle"
        leaf = root / "leaf"
        git(root, "clone", "--no-hardlinks", str(self.root), str(middle))
        git(root, "clone", "--no-hardlinks", str(middle), str(leaf))
        decl = self.declaration(roots=[(root, [["*"]])])
        for url in (str(leaf), str(root/"missing"), "https://fixture:secret@example.invalid/team/source.git"):
            with self.subTest(url=url.split(":")[0]):
                git(middle, "remote", "set-url", "origin", url)
                result = audit.inventory(self.root, declaration=decl)
                self.assertEqual(next(x["scope"] for x in result["source_boundaries"] if x["path"] == str(leaf)), "unknown")
                self.assertFalse(result["admit_another"])
                self.assertNotIn("fixture:secret", json.dumps(result))
        git(middle, "remote", "set-url", "origin", "https://example.invalid/team/source.git")
        link = root / "alias"
        link.symlink_to(middle, target_is_directory=True)
        git(leaf, "remote", "set-url", "origin", str(link))
        result = audit.inventory(self.root, declaration=decl)
        self.assertEqual(next(x["scope"] for x in result["source_boundaries"] if x["path"] == str(leaf)), "unknown")
        self.assertFalse(result["admit_another"])

    def test_chain_broken_gitfile_keeps_both_candidates_unknown(self):
        root = self.root.parent / "chain"
        root.mkdir()
        leaf = root / "leaf"
        git(root, "clone", "--no-hardlinks", str(self.root), str(leaf))
        broken = root / "broken"
        broken.mkdir()
        (broken/".git").write_text("gitdir: missing/worktrees/stale\n")
        git(leaf, "remote", "set-url", "origin", str(broken))
        result = audit.inventory(self.root, declaration=self.declaration(roots=[(root, [["*"]])]))
        self.assertEqual(result["count"], 1)
        self.assertEqual({x["scope"] for x in result["source_boundaries"]}, {"unknown"})
        self.assertTrue(result["inventory_incomplete"])
        self.assertFalse(result["admit_another"])
        self.assertFalse(result["deletion_authorized"])


if __name__ == "__main__":
    unittest.main()
