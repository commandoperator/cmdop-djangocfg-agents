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

    def write_cfg(self, floor, **extra):
        self.cfg.write_text(json.dumps({
            "state_dir": str(self.d / "state"), "queue": str(self.d / "QUEUE.md"),
            "mail_root": str(self.d / "mail"), "coordinator": "coord", "floor": floor,
            "docker_fs": str(self.d), "data_fs": str(self.d), "light_max": 15 * GIB, "light_slots": 2, **extra}))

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

    def test_release_to_the_coordinator_also_mails_the_next_queued_project(self):
        (self.d / "mail" / "web" / "inbox").mkdir(parents=True)
        (self.d / "QUEUE.md").write_text("# q\n1. hv: GRANTED heavy -> coord\n2. web: QUEUED heavy\n")
        r = self.run_tool("run", "--project", "hv", "--heavy", "--next", "coord", "--out", str(self.d / "o"),
                          "--planned-bytes", "1000", "--phase", "a=true")
        self.assertEqual(r.returncode, 0, r.stderr)
        web = list((self.d / "mail" / "web" / "inbox").glob("*window-released.md"))
        coord = list((self.d / "mail" / "coord" / "inbox").glob("*window-released.md"))
        self.assertEqual((len(web), len(coord)), (1, 1))
        self.assertIn("Next holder per QUEUE.md: web", web[0].read_text())

    def test_priority_waiter_goes_first(self):
        self.write_cfg(floor=0, priority_projects=["fw"], priority_wait_s=600)
        (self.d / "QUEUE.md").write_text("# q\n1. hv: heavy -> x\n2. fw: heavy -> x\n")
        (self.d / "state").mkdir(exist_ok=True)
        holder = subprocess.Popen(["flock", str(self.d / "state" / "heavy-write.lock"), "sleep", "30"], start_new_session=True)
        try:
            import time
            for _ in range(50):
                busy = subprocess.run(["flock", "-n", str(self.d / "state" / "heavy-write.lock"), "true"]).returncode
                if busy:
                    break
                time.sleep(0.1)
            r = self.run_tool("run", "--project", "fw", "--heavy", "--out", str(self.d / "o"), "--phase", "a=true")
            self.assertEqual(r.returncode, 75)
            self.assertTrue((self.d / "state" / "waiting" / "fw.wait").exists())
        finally:
            os.killpg(holder.pid, 9)
            holder.wait()
        r = self.run_tool("run", "--project", "hv", "--heavy", "--out", str(self.d / "o"), "--phase", "a=true")
        self.assertEqual(r.returncode, 75)
        self.assertIn("priority project(s) waiting", r.stderr)
        r = self.run_tool("run", "--project", "fw", "--heavy", "--out", str(self.d / "o2"), "--phase", "a=true")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.d / "state" / "waiting" / "fw.wait").exists())
        r = self.run_tool("run", "--project", "hv", "--heavy", "--out", str(self.d / "o3"), "--phase", "a=true")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_stale_priority_mark_does_not_block(self):
        self.write_cfg(floor=0, priority_projects=["fw"], priority_wait_s=1)
        w = self.d / "state" / "waiting"
        w.mkdir(parents=True)
        (w / "fw.wait").write_text("x\n")
        os.utime(w / "fw.wait", (0, 0))
        r = self.run_tool("run", "--project", "hv", "--heavy", "--out", str(self.d / "o"), "--phase", "a=true")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_headroom_refuses_before_any_phase(self):
        self.write_cfg(floor=self.free - 2 * GIB)
        marker = self.d / "ran"
        r = self.run_tool("run", "--project", "p", "--planned-bytes", str(2 * GIB), "--out", str(self.d / "o"),
                          "--phase", f"x=touch {marker}")
        self.assertEqual(r.returncode, 3)
        self.assertFalse(marker.exists())

    def _running_heavy(self, written=None):
        (self.d / "state" / "reservations").mkdir(parents=True, exist_ok=True)
        rec = {"project": "bigjob", "pid": os.getppid(), "planned": 25 * GIB, "class": "heavy", "start": "x"}
        if written is not None:
            rec["var_free_start"] = self.free + written
        (self.d / "state" / "reservations" / "bigjob.json").write_text(json.dumps(rec))

    def test_running_job_holds_only_what_it_has_not_written(self):
        # 25 GiB planned, 20 GiB already written: 5 GiB still reserved, so a 1 GiB light job (needs 2) fits in 8 - 5.
        self._running_heavy(written=20 * GIB)
        self.write_cfg(floor=self.free - 8 * GIB)
        r = self.run_tool("run", "--project", "p", "--planned-bytes", str(GIB), "--out", str(self.d / "o"),
                          "--phase", "x=true")
        self.assertEqual(r.returncode, 0, r.stderr)
        st = self.run_tool("status")
        self.assertIn("planned " + str(25 * GIB), st.stdout)
        self.assertRegex(st.stdout, r"written 2\d+ still reserved \d+")

    def test_reservation_without_start_figure_holds_its_full_plan(self):
        self._running_heavy(written=None)
        self.write_cfg(floor=self.free - 8 * GIB)
        r = self.run_tool("run", "--project", "p", "--planned-bytes", str(GIB), "--out", str(self.d / "o"),
                          "--phase", "x=true")
        self.assertEqual(r.returncode, 3)

    def test_written_never_goes_negative(self):
        # free grew since start (another job cleaned up): the reservation holds its full plan, never more.
        self._running_heavy(written=-30 * GIB)
        self.write_cfg(floor=self.free - 8 * GIB)
        r = self.run_tool("run", "--project", "p", "--planned-bytes", str(GIB), "--out", str(self.d / "o"),
                          "--phase", "x=true")
        self.assertEqual(r.returncode, 3)

    def test_learns_the_measured_dip(self):
        (self.d / "state").mkdir(exist_ok=True)
        (self.d / "state" / "dips.tsv").write_text(f"2026-12-08T00:00:00Z\tp\tfull\t{3 * GIB}\n")
        r = self.run_tool("run", "--project", "p", "--label", "full", "--planned-bytes", str(GIB),
                          "--out", str(self.d / "o"), "--phase", "x=true")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("measured a", r.stderr)
        rec = json.loads((self.d / "o" / "receipt.json").read_text())
        self.assertEqual(rec["declared_bytes"], GIB)
        self.assertGreaterEqual(rec["planned_bytes"], 3 * GIB)

    def test_no_learning_while_another_writer_runs(self):
        (self.d / "state" / "reservations").mkdir(parents=True, exist_ok=True)
        (self.d / "state" / "reservations" / "other.json").write_text(
            json.dumps({"project": "other", "pid": os.getppid(), "planned": 1, "class": "host-job"}))
        big = self.d / "big"
        r = self.run_tool("run", "--project", "p", "--label", "w", "--planned-bytes", "1000", "--out", str(self.d / "o"),
                          "--phase", f"w=head -c 50000000 /dev/zero > {big}; sleep 1")
        self.assertEqual(r.returncode, 0, r.stderr)
        rec = json.loads((self.d / "o" / "receipt.json").read_text())
        self.assertIn("other:", " ".join(rec["concurrent_writers"]))
        dips = self.d / "state" / "dips.tsv"
        self.assertFalse(dips.exists() and "\tp\tw\t" in dips.read_text())

    def test_failed_phase_stops_the_rest(self):
        marker = self.d / "never"
        r = self.run_tool("run", "--project", "p", "--planned-bytes", "1000", "--out", str(self.d / "o"),
                          "--phase", "bad=exit 4", "--phase", f"never=touch {marker}")
        self.assertEqual(r.returncode, 4)
        self.assertFalse(marker.exists())
        self.assertIn("FAILED phase bad", json.loads((self.d / "o" / "receipt.json").read_text())["result"])


class RetireListTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location("host_window_rl", TOOL)
        cls.hw = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.hw)

    def setUp(self):
        self.d = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.d)

    def test_parse_id_tag_and_tag_lines(self):
        f = self.d / "l"
        f.write_text("# c\nsha256:aa app:1\nsha256:aa app:2\nTAG app:spare\n\n")
        wanted, untag, errors = self.hw.parse_retire_list(f)
        self.assertEqual(wanted, {"sha256:aa": ["app:1", "app:2"]})
        self.assertEqual(untag, ["app:spare"])
        self.assertEqual(errors, [])

    def test_bare_id_and_bad_tag_lines_are_errors(self):
        f = self.d / "l"
        f.write_text("sha256:aa\nTAG noversion\nsha256:bb app:1 extra\n")
        _, _, errors = self.hw.parse_retire_list(f)
        self.assertEqual(len(errors), 3)
        self.assertIn("line 1", errors[0])

    def test_own_private_list_is_accepted(self):
        f = self.d / "l"
        f.write_text("x y\n")
        os.chmod(f, 0o600)
        self.assertIsNone(self.hw.list_file_problem(f))
        self.assertIsNone(self.hw.list_file_problem(self.d / "missing"))

    def test_group_writable_or_symlinked_list_is_refused(self):
        f = self.d / "l"
        f.write_text("x y\n")
        os.chmod(f, 0o666)
        self.assertIn("writable by others", self.hw.list_file_problem(f))
        os.chmod(f, 0o664)
        private = self.hw._private_group(os.stat(f).st_gid)
        problem = self.hw.list_file_problem(f)
        if private:   # umask 002 host: the caller's own private group may write
            self.assertIsNone(problem)
        else:
            self.assertIn("writable by a shared group", problem)
        link = self.d / "link"
        link.symlink_to(f)
        self.assertIn("not a regular file", self.hw.list_file_problem(link))

    def test_someone_elses_list_is_refused(self):
        if os.getuid() == 0:
            self.skipTest("root owns everything it creates")
        problem = self.hw.list_file_problem("/etc/hostname") if os.path.exists("/etc/hostname") else None
        if problem is None:
            self.skipTest("no root-owned regular file to test with")
        self.assertIn("not by you", problem)

    def test_retire_refuses_a_malformed_list_before_docker(self):
        cfg = self.d / "h.json"
        cfg.write_text(json.dumps({"state_dir": str(self.d / "s"), "queue": str(self.d / "q"), "mail_root": str(self.d),
                                   "coordinator": "c", "floor": 0, "docker_fs": str(self.d), "data_fs": str(self.d)}))
        lst = self.d / "l"
        lst.write_text("sha256:aa\n")
        os.chmod(lst, 0o600)
        r = subprocess.run([sys.executable, str(TOOL), "--config", str(cfg), "retire", str(lst)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("nothing removed", r.stderr)

    def test_next_in_queue_skips_done_self_and_coordinator(self):
        q = self.d / "QUEUE.md"
        q.write_text("# q\n1. a: DONE 10:00\n2. me: queued x\n3. coord: granted y\n4. web: QUEUED 16:41 heavy\n5. gp: queued z\n")
        self.assertEqual(self.hw.next_in_queue(q, exclude={"me", "coord"}), "web")
        self.assertIsNone(self.hw.next_in_queue(self.d / "none.md"))


@unittest.skipUnless(shutil.which("docker") and subprocess.run(["docker", "info"], capture_output=True).returncode == 0,
                     "no docker")
class RetireTests(unittest.TestCase):
    def test_two_tags_of_one_id(self):
        import uuid
        d = Path(tempfile.mkdtemp())
        n = uuid.uuid4().hex[:8]
        t1, t2 = f"hw-retire-test:a{n}", f"hw-retire-test:b{n}"
        try:
            (d / "Dockerfile").write_text(f"FROM scratch\nLABEL t={n}\n")
            subprocess.run(["docker", "build", "-q", "-t", t1, str(d)], check=True, capture_output=True)
            subprocess.run(["docker", "tag", t1, t2], check=True)
            iid = subprocess.run(["docker", "image", "inspect", "-f", "{{.Id}}", t1], capture_output=True, text=True).stdout.strip()
            cfg = d / "h.json"
            cfg.write_text(json.dumps({"state_dir": str(d / "s"), "queue": str(d / "q"), "mail_root": str(d), "coordinator": "c",
                                       "floor": 0, "docker_fs": str(d), "data_fs": str(d)}))
            lst = d / "l"
            lst.write_text(f"{iid} {t1}\n")
            os.chmod(lst, 0o600)  # retire trusts only the caller's own, private list
            r = subprocess.run([sys.executable, str(TOOL), "--config", str(cfg), "retire", str(lst)], capture_output=True, text=True)
            self.assertIn("unlisted tags", r.stdout)
            lst.write_text(f"{iid} {t1}\n{iid} {t2}\n")
            r = subprocess.run([sys.executable, str(TOOL), "--config", str(cfg), "retire", str(lst)], capture_output=True, text=True)
            self.assertIn("removed", r.stdout, r.stdout + r.stderr)
        finally:
            subprocess.run(["docker", "image", "rm", t1, t2], capture_output=True)
            shutil.rmtree(d)


class ClassifyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location("host_window", TOOL)
        cls.hw = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.hw)

    def img(self, n, tag, day, repo="app-web"):
        return {"id": f"sha256:{n * 64}"[:71], "repo": repo, "tag": tag, "created": f"2026-12-0{day}T00:00:00Z"}

    def test_rule_six(self):
        imgs = [self.img("a", "cur", 8), self.img("b", "prev", 7), self.img("c", "old", 6),
                self.img("d", "older", 5), self.img("e", "pinned", 4), self.img("f", "gen", 3),
                self.img("1", "tool", 2), self.img("2", "<none>", 9)]
        used = {imgs[3]["id"]}
        refs = {"app-web:pinned"}
        toolchain = {imgs[6]["id"]}
        got = {im["tag"]: (d, why) for d, why, im in self.hw.classify(imgs, used, refs, toolchain)}
        self.assertEqual(got["cur"][0], "KEEP")
        self.assertEqual(got["prev"][0], "KEEP")
        self.assertEqual(got["old"], ("RETIRE", "superseded"))
        self.assertEqual(got["older"], ("KEEP", "container"))
        self.assertEqual(got["pinned"], ("KEEP", "open-plan"))
        self.assertEqual(got["gen"][0], "RETIRE")
        self.assertEqual(got["tool"], ("KEEP", "toolchain"))
        self.assertEqual(got["<none>"][0], "RETIRE")


if __name__ == "__main__":
    unittest.main()
