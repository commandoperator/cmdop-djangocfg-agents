"""host-window: admission, classes, floor and release, on temp state (no Docker needed)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).with_name("host-window.py")
GIB = 1024 ** 3


class HostWindowTests(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        (self.d / "mail" / "next1" / "inbox").mkdir(parents=True)
        (self.d / "mail" / "coord" / "inbox").mkdir(parents=True)
        (self.d / "QUEUE.md").write_text("# q\n1. hv: heavy job -> next1\n2. old: DONE x\n")
        st = os.statvfs(self.d)
        self.free = st.f_bavail * st.f_frsize
        self.cfg = self.d / "host.json"
        self.write_cfg(floor=0)

    def tearDown(self):
        shutil.rmtree(self.d)

    def write_cfg(self, floor):
        self.cfg.write_text(json.dumps({
            "state_dir": str(self.d / "state"), "queue": str(self.d / "QUEUE.md"),
            "mail_root": str(self.d / "mail"), "coordinator": "coord", "floor": floor,
            "docker_fs": str(self.d), "data_fs": str(self.d), "light_max": 15 * GIB, "light_slots": 2}))

    def run_tool(self, *args):
        return subprocess.run([sys.executable, str(TOOL), "--config", str(self.cfg), *args],
                              capture_output=True, text=True, timeout=60)

    def test_no_config_refuses(self):
        r = subprocess.run([sys.executable, str(TOOL), "status"], capture_output=True, text=True,
                           env={k: v for k, v in os.environ.items() if k != "HOST_WINDOW_CONFIG"})
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("HOST_WINDOW_CONFIG", r.stderr)

    def test_planned_bytes_required(self):
        r = self.run_tool("run", "--project", "x", "--out", str(self.d / "o"), "--phase", "a=true")
        self.assertEqual(r.returncode, 2)

    def test_light_runs_without_grant_and_writes_private_receipt(self):
        r = self.run_tool("run", "--project", "lightp", "--planned-bytes", "1000", "--out", str(self.d / "o"),
                          "--phase", "one=true", "--phase", "two=true")
        self.assertEqual(r.returncode, 0, r.stderr)
        rec = json.loads((self.d / "o" / "receipt.json").read_text())
        self.assertEqual((rec["class"], rec["result"]), ("light", "OK"))
        self.assertEqual([p["rc"] for p in rec["phases"]], [0, 0])
        self.assertEqual(oct((self.d / "o" / "receipt.json").stat().st_mode & 0o777), "0o600")
        self.assertEqual(list((self.d / "state" / "reservations").iterdir()), [])

    def test_phase_inherits_caller_umask(self):
        made = self.d / "made"
        r = subprocess.run(["sh", "-c", f"umask 0002; {sys.executable} {TOOL} --config {self.cfg} run --project p "
                                        f"--planned-bytes 1000 --out {self.d / 'o'} --phase 'mk=touch {made}'"],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(oct(made.stat().st_mode & 0o777), "0o664")

    def test_heavy_needs_an_open_queue_line(self):
        r = self.run_tool("run", "--project", "old", "--heavy", "--out", str(self.d / "o"), "--phase", "a=true")
        self.assertEqual(r.returncode, 76)
        r = self.run_tool("run", "--project", "hv", "--heavy", "--next", "next1", "--out", str(self.d / "o"),
                          "--phase", "a=true")
        self.assertEqual(r.returncode, 0, r.stderr)
        for box in ("next1", "coord"):
            mails = list((self.d / "mail" / box / "inbox").iterdir())
            self.assertEqual(len(mails), 1)
            self.assertIn("RELEASES heavy-write.lock", mails[0].read_text())

    def test_headroom_refuses_before_any_phase(self):
        self.write_cfg(floor=self.free - 2 * GIB)
        marker = self.d / "ran"
        r = self.run_tool("run", "--project", "p", "--planned-bytes", str(2 * GIB), "--out", str(self.d / "o"),
                          "--phase", f"x=touch {marker}")
        self.assertEqual(r.returncode, 3)
        self.assertFalse(marker.exists())

    def test_failed_phase_stops_the_rest(self):
        marker = self.d / "never"
        r = self.run_tool("run", "--project", "p", "--planned-bytes", "1000", "--out", str(self.d / "o"),
                          "--phase", "bad=exit 4", "--phase", f"never=touch {marker}")
        self.assertEqual(r.returncode, 4)
        self.assertFalse(marker.exists())
        self.assertIn("FAILED phase bad", json.loads((self.d / "o" / "receipt.json").read_text())["result"])


if __name__ == "__main__":
    unittest.main()
