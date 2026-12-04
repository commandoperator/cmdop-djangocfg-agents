"""Real disposable Git fixtures for read-only capacity and risk classification."""
from pathlib import Path
import importlib.util
import json
import subprocess
import tempfile
import unittest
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


if __name__ == "__main__":
    unittest.main()
