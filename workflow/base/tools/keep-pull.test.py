"""keep-pull: throwaway origin + clones; proves a plain pull deletes an untracked-upstream file and keep-pull keeps it."""
import contextlib
import hashlib
import importlib.util
import io
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest

TOOL = Path(__file__).with_name("keep-pull.py")
spec = importlib.util.spec_from_file_location("keep_pull", TOOL)
kp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kp)

SECRET = b"API_TOKEN=do-not-print-this-value\n"
ENV = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
       "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}


def git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, env=ENV).stdout.decode().strip()


class KeepPull(unittest.TestCase):
    def setUp(self):
        saved_env = dict(os.environ)
        os.environ.update(ENV)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(saved_env)))
        self.tmp = Path(tempfile.mkdtemp(prefix="keep-pull-test."))
        self.addCleanup(subprocess.run, ["rm", "-rf", str(self.tmp)])
        self.copies = self.tmp / "copies"
        self.copies.mkdir()
        origin = self.tmp / "origin.git"
        git(self.tmp, "init", "-q", "--bare", "-b", "main", str(origin))
        work = self.tmp / "work"
        git(self.tmp, "clone", "-q", str(origin), str(work))
        (work / "app").mkdir()
        (work / "app" / ".env.secrets").write_bytes(SECRET)
        (work / "@workflow" / "custom").mkdir(parents=True)
        (work / "@workflow" / "custom" / "checkout.keep").write_text("# host-only\napp/.env.secrets\n")
        (work / "README").write_text("v1\n")
        git(work, "add", ".")
        git(work, "commit", "-q", "-m", "v1 tracks the secret")
        git(work, "push", "-q", "origin", "main")
        self.v1 = git(work, "rev-parse", "HEAD")
        self.deploy = self.tmp / "deploy"
        self.plain = self.tmp / "plain"
        for clone in (self.deploy, self.plain):
            git(self.tmp, "clone", "-q", str(origin), str(clone))
            os.chmod(clone / "app" / ".env.secrets", 0o640)
        git(work, "rm", "-q", "--cached", "app/.env.secrets")
        (work / ".gitignore").write_text(".env.secrets\n")
        (work / "README").write_text("v2\n")
        git(work, "add", ".gitignore", "README")
        git(work, "commit", "-q", "-m", "v2 untracks the secret")
        git(work, "push", "-q", "origin", "main")
        self.v2 = git(work, "rev-parse", "HEAD")
        self.digest = hashlib.sha256(SECRET).hexdigest()

    def run_tool(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = kp.main(["-C", str(self.deploy), "--copy-dir", str(self.copies), *argv])
        text = out.getvalue()
        self.assertNotIn("do-not-print-this-value", text)
        self.assertNotIn(self.digest, text)  # only 12-char prefixes
        return code, text

    def test_plain_pull_deletes_the_file(self):
        git(self.plain, "pull", "-q", "--ff-only")
        self.assertFalse((self.plain / "app" / ".env.secrets").exists())

    def test_keep_pull_keeps_file_hash_and_mode(self):
        code, text = self.run_tool()
        self.assertEqual(code, 0, text)
        kept = self.deploy / "app" / ".env.secrets"
        self.assertEqual(hashlib.sha256(kept.read_bytes()).hexdigest(), self.digest)
        self.assertEqual(stat.S_IMODE(kept.stat().st_mode), 0o640)
        self.assertEqual(git(self.deploy, "rev-parse", "HEAD"), self.v2)
        self.assertIn("restored app/.env.secrets sha256:" + self.digest[:12], text)
        self.assertEqual(list(self.copies.iterdir()), [])  # copy removed after success
        self.assertEqual(git(self.deploy, "status", "--porcelain"), "")

    def test_keep_copy_is_private(self):
        code, text = self.run_tool("--keep-copy")
        self.assertEqual(code, 0, text)
        (copy,) = list(self.copies.iterdir())
        self.assertEqual(stat.S_IMODE(copy.stat().st_mode), 0o700)
        for f in copy.iterdir():
            self.assertEqual(stat.S_IMODE(f.stat().st_mode), 0o600)

    def test_commit_path(self):
        code, text = self.run_tool("--commit", self.v2[:10])
        self.assertEqual(code, 0, text)
        self.assertEqual(git(self.deploy, "rev-parse", "HEAD"), self.v2)
        self.assertEqual((self.deploy / "app" / ".env.secrets").read_bytes(), SECRET)
        # and back to v1, where the file is tracked again with the same content
        code, text = self.run_tool("--commit", self.v1)
        self.assertEqual(code, 0, text)
        self.assertEqual((self.deploy / "app" / ".env.secrets").read_bytes(), SECRET)
        self.assertEqual(self.run_tool("--commit=-x")[0], 2)
        self.assertEqual(self.run_tool("--commit", "f" * 40)[0], 2)

    def test_missing_kept_file_exits_1_without_pulling(self):
        listed = self.tmp / "list"
        listed.write_text("app/.env.secrets\napp/.env.other\n")
        code, text = self.run_tool("--list", str(listed))
        self.assertEqual(code, 1, text)
        self.assertIn("missing app/.env.other", text)
        self.assertEqual(git(self.deploy, "rev-parse", "HEAD"), self.v1)

    def test_mismatch_after_restore_exits_1_and_keeps_copy(self):
        real = kp.sha256
        calls = {"n": 0}

        def flaky(path):
            calls["n"] += 1
            # first two calls: source and copy during save; later calls see a different hash
            return real(path) if calls["n"] <= 2 else "0" * 64
        kp.sha256 = flaky
        try:
            code, text = self.run_tool()
        finally:
            kp.sha256 = real
        self.assertEqual(code, 1, text)
        self.assertIn("mismatch app/.env.secrets", text)
        self.assertEqual(len(list(self.copies.iterdir())), 1)

    def test_pull_failure_restores_and_exits_2(self):
        git(self.deploy, "remote", "set-url", "origin", str(self.tmp / "nowhere.git"))
        code, text = self.run_tool()
        self.assertEqual(code, 2, text)
        self.assertIn("failed", text)
        self.assertEqual((self.deploy / "app" / ".env.secrets").read_bytes(), SECRET)
        self.assertEqual(len(list(self.copies.iterdir())), 1)

    def test_git_timeout_still_restores(self):
        real = kp.git

        def hung(checkout, *args):
            if args[0] == "pull":
                (self.deploy / "app" / ".env.secrets").unlink()
                raise kp.subprocess.TimeoutExpired(["git", "pull"], 1)
            return real(checkout, *args)
        kp.git = hung
        try:
            code, text = self.run_tool()
        finally:
            kp.git = real
        self.assertEqual(code, 2, text)
        self.assertIn("TimeoutExpired", text)
        self.assertEqual((self.deploy / "app" / ".env.secrets").read_bytes(), SECRET)
        self.assertEqual(len(list(self.copies.iterdir())), 1)

    def test_tracked_modified_kept_file_is_kept(self):
        modified = b"API_TOKEN=do-not-print-this-value-2\n"
        (self.deploy / "app" / ".env.secrets").write_bytes(modified)
        code, text = self.run_tool()
        self.assertEqual(code, 0, text)
        self.assertEqual((self.deploy / "app" / ".env.secrets").read_bytes(), modified)

    def test_refuses_dirty_tree_and_names_the_file(self):
        (self.deploy / "README").write_text("local edit\n")
        code, text = self.run_tool()
        self.assertEqual(code, 2, text)
        self.assertIn("uncommitted change README", text)
        self.assertEqual(git(self.deploy, "rev-parse", "HEAD"), self.v1)

    def test_refuses_unsafe_paths(self):
        outside = self.tmp / "outside"
        outside.mkdir()
        (outside / "f").write_text("x")
        os.symlink(outside, self.deploy / "linkdir")
        os.symlink(self.deploy / "README", self.deploy / "link")
        for entry in ("../outside/f", "/etc/passwd", "linkdir/f", "link", "app", ".git/config"):
            with self.subTest(entry=entry):
                listed = self.tmp / "list"
                listed.write_text(entry + "\n")
                code, text = self.run_tool("--list", str(listed))
                self.assertEqual(code, 2, text)
                self.assertEqual(git(self.deploy, "rev-parse", "HEAD"), self.v1)

    def test_refuses_copy_dir_inside_checkout(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = kp.main(["-C", str(self.deploy), "--copy-dir", str(self.deploy / "app")])
        self.assertEqual(code, 2, out.getvalue())
        self.assertEqual(git(self.deploy, "rev-parse", "HEAD"), self.v1)


if __name__ == "__main__":
    unittest.main()
