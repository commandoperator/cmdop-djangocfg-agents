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
            (d / "Dockerfile").write_text("FROM scratch\nCOPY app /app\nENV API_TOKEN=t0\nENV MODE=prod\n"
                                          "LABEL org.opencontainers.image.revision=feedface1234567\n")
            r = subprocess.run(["docker", "build", "-q", "-t", tag, str(d)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            r = subprocess.run([sys.executable, str(TOOL), tag], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1, r.stderr)
            self.assertIn("app/.env (env file)", r.stdout)
            self.assertNotIn(".env.example", r.stdout)
            self.assertIn("env API_TOKEN", r.stdout)
            self.assertNotIn("t0", r.stdout)
            (d / "allow").write_text(f"{tag}: app/.env  # test\n{tag}: env API_TOKEN  # test\n")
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


if __name__ == "__main__":
    unittest.main()
