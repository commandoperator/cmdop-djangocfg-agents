"""credential-gate: path, env and history rules; one Docker round trip when Docker is available."""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

TOOL = Path(__file__).with_name("credential-gate.py")
spec = importlib.util.spec_from_file_location("credential_gate", TOOL)
cg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cg)


class Rules(unittest.TestCase):
    def test_paths(self):
        self.assertTrue(cg.bad_path("app/.env"))
        self.assertTrue(cg.bad_path("app/.env.prod"))
        self.assertIsNone(cg.bad_path("app/.env.example"))
        self.assertTrue(cg.bad_path("app/keys/server.pem"))
        self.assertTrue(cg.bad_path("root/.ssh/id_ed25519"))
        self.assertTrue(cg.bad_path("app/gcp-service-account.json"))
        self.assertTrue(cg.bad_path("app/.git/"))
        self.assertIsNone(cg.bad_path("etc/ssl/certs/ca.pem"))
        self.assertIsNone(cg.bad_path("etc/ssl1.1/cert.pem"))
        self.assertIsNone(cg.bad_path("root/.cache/uv/sdists-v9/.git/"))
        self.assertIsNone(cg.bad_path("usr/local/lib/python3.12/site-packages/x/tests/key.pem"))
        self.assertIsNone(cg.bad_path("app/node_modules/pkg/test/fixture.key"))
        self.assertIsNone(cg.bad_path("app/settings.py"))

    def test_root_env_files(self):
        # str.lstrip("./") once turned these into "env…" and let a root .env through.
        for path in (".env", "./.env", "/.env", ".env.local", "./.env.local", ".env.hooktest", "././.env"):
            self.assertEqual(cg.bad_path(path), "env file", path)
        for path in (".env.example", "./.env.sample", "./app/.env.template"):
            self.assertIsNone(cg.bad_path(path), path)
        self.assertEqual(cg.bad_path("./.git/"), "git metadata")
        self.assertEqual(cg.bad_path("./server.key"), "key or certificate file")
        self.assertEqual(cg.rel("./.env.local"), ".env.local")
        self.assertEqual(cg.rel(".env"), ".env")

    def test_env(self):
        self.assertEqual(cg.secret_env(["SECRET_KEY=abc", "API_TOKEN=", "GPG_KEY=ABCD", "PATH=/bin", "DB_PASSWORD=x"]),
                         ["SECRET_KEY", "DB_PASSWORD"])

    def test_history(self):
        lines = ["/bin/sh -c #(nop)  ENV STRIPE_SECRET=sk_live_x",
                 "ARG NPM_TOKEN=abc",
                 "ARG NPM_TOKEN",
                 "|2 BUILD_ID=7 GH_TOKEN=ghp_x /bin/sh -c make",
                 "ENV PYTHONUNBUFFERED=1",
                 "RUN echo SECRET=nope"]
        self.assertEqual(cg.secret_history(lines), ["GH_TOKEN", "NPM_TOKEN", "STRIPE_SECRET"])

    def test_revision_label(self):
        sha = "0123456789abcdef0123456789abcdef01234567"
        self.assertIsNone(cg.revision_finding("i", sha, sha))
        self.assertIsNone(cg.revision_finding("i", sha, sha[:9]))
        self.assertIn("missing", cg.revision_finding("i", "", sha))
        self.assertIn("inherited or stale", cg.revision_finding("i", "ea456083" + "0" * 32, sha))
        self.assertIn("inherited or stale", cg.revision_finding("i", sha[:4], sha))

    def test_allow_needs_reason(self):
        d = Path(tempfile.mkdtemp())
        try:
            (d / "ok").write_text("*: app/test.pem  # fixture used by the TLS test\n")
            self.assertEqual(cg.load_allow(str(d / "ok")), ["*: app/test.pem"])
            (d / "bad").write_text("*: app/test.pem\n")
            with self.assertRaises(cg.ToolError):
                cg.load_allow(str(d / "bad"))
        finally:
            shutil.rmtree(d)


@unittest.skipUnless(shutil.which("docker") and subprocess.run(["docker", "info"], capture_output=True).returncode == 0,
                     "no docker")
class DockerRoundTrip(unittest.TestCase):
    def test_scratch_image(self):
        d = Path(tempfile.mkdtemp())
        tag = f"credential-gate-test:{uuid.uuid4().hex[:8]}"
        try:
            (d / "app").mkdir()
            (d / "app" / ".env").write_text("X=1\n")
            (d / "app" / ".env.example").write_text("X=\n")
            (d / "app" / "main.txt").write_text("ok\n")
            (d / "root").mkdir()
            (d / "root" / ".env").write_text("X=1\n")
            (d / "root" / ".env.local").write_text("X=1\n")
            (d / "Dockerfile").write_text("FROM scratch\nCOPY app /app\nCOPY root /\nENV API_TOKEN=t0\nENV MODE=prod\n"
                                          "LABEL org.opencontainers.image.revision=feedface1234567\n")
            r = subprocess.run(["docker", "build", "-q", "-t", tag, str(d)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            r = subprocess.run([sys.executable, str(TOOL), tag], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1, r.stderr)
            self.assertIn("app/.env (env file)", r.stdout)
            self.assertIn(f"{tag}: .env (env file)", r.stdout)
            self.assertIn(f"{tag}: .env.local (env file)", r.stdout)
            self.assertNotIn(".env.example", r.stdout)
            self.assertIn("env API_TOKEN", r.stdout)
            self.assertNotIn("t0", r.stdout)
            (d / "allow").write_text(f"{tag}: app/.env  # test\n{tag}: .env  # test\n{tag}: .env.local  # test\n"
                                     f"{tag}: env API_TOKEN  # test\n")
            r = subprocess.run([sys.executable, str(TOOL), "--allow", str(d / "allow"), tag], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            r = subprocess.run([sys.executable, str(TOOL), "--allow", str(d / "allow"), "--revision", "feedface1234567", tag],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            r = subprocess.run([sys.executable, str(TOOL), "--allow", str(d / "allow"), "--revision", "abcdef1234567", tag],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)
            self.assertIn("inherited or stale", r.stdout)
            r = subprocess.run([sys.executable, str(TOOL), "credential-gate-missing:none"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 2)
        finally:
            subprocess.run(["docker", "image", "rm", "-f", tag], capture_output=True)
            shutil.rmtree(d)



class Tree(unittest.TestCase):
    """--tree and --staged: tracked or staged credential files fail, names only, allow file honoured."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        g = ["git", "-C", self.dir, "-c", "user.email=t@t", "-c", "user.name=t"]
        self.git = lambda *a: subprocess.run([*g, *a], check=True, capture_output=True)
        self.git("init", "-q")
        files = {
            "api/.env.secrets": "DEBUG=1\nAPI_KEY=abc123-real\nexport DB_PASSWORD='p'\nEMPTY_TOKEN=\n",
            "api/.env.example": "API_KEY=\n",
            "deploy/id_rsa": "x",
            "frontend/node_modules/pkg/test.pem": "x",
            "README.md": "hi",
        }
        for path, text in files.items():
            Path(self.dir, path).parent.mkdir(parents=True, exist_ok=True)
            Path(self.dir, path).write_text(text)
        self.git("add", "-f", ".")
        self.git("commit", "-qm", "c")

    def run_gate(self, *args):
        out = subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, cwd=self.dir)
        return out.returncode, out.stdout

    def test_tree_finds_tracked_credentials_by_name_only(self):
        rc, out = self.run_gate("--tree", self.dir)
        self.assertEqual(rc, 1)
        self.assertIn("tree: api/.env.secrets (env file; sets API_KEY, DB_PASSWORD)", out)
        self.assertIn("tree: deploy/id_rsa (key or certificate file)", out)
        self.assertNotIn(".env.example", out)
        self.assertNotIn("node_modules", out)
        self.assertNotIn("abc123", out)
        self.assertNotIn("EMPTY_TOKEN", out)

    def test_allow_file_and_clean_exit(self):
        allow = Path(self.dir, "allow.txt")
        allow.write_text("tree: api/.env.secrets # fixture\ntree: deploy/* # fixture\n")
        rc, out = self.run_gate("--tree", self.dir, "--allow", str(allow))
        self.assertEqual((rc, out), (0, ""))

    def test_staged_only_sees_what_is_staged(self):
        rc, _ = self.run_gate("--staged")
        self.assertEqual(rc, 0, "nothing staged")
        Path(self.dir, "new.pem").write_text("x")
        self.git("add", "new.pem")
        rc, out = self.run_gate("--staged")
        self.assertEqual(rc, 1)
        self.assertEqual(out.strip(), "staged: new.pem (key or certificate file)")

    def test_staged_root_env_is_caught(self):
        names = (".env", ".env.local", ".env.hooktest")
        for name in names:
            Path(self.dir, name).write_text("API_KEY=x\n")
            self.git("add", "-f", name)
        rc, out = self.run_gate("--staged")
        self.assertEqual(rc, 1)
        for name in names:
            self.assertIn(f"staged: {name} (env file; sets API_KEY)", out)

    def test_modes_are_exclusive(self):
        rc, _ = self.run_gate("--tree", "--staged")
        self.assertEqual(rc, 2)


    def test_bare_path_allow_and_staged_subdir(self):
        allow = Path(self.dir, "allow.txt")
        allow.write_text("api/new.key # fixture, matches the hook and the tree check\n")
        Path(self.dir, "api/new.key").write_text("x")
        self.git("add", "api/new.key")
        rc, out = self.run_gate("--staged", str(Path(self.dir, "api")))
        self.assertEqual((rc, out.strip()), (1, "staged: new.key (key or certificate file)"))
        rc, out = self.run_gate("--staged", "--allow", str(allow))
        self.assertEqual((rc, out), (0, ""))


if __name__ == "__main__":
    unittest.main()
