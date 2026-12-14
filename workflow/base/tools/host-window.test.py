"""host-window: admission, classes, floor and release, on temp state (no Docker needed)."""
import json
import datetime as dt
import hashlib
import time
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
        self.now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
        (self.d / "QUEUE.md").write_text(
            f"# q\n1. hv: GRANTED {self.now} job -> next1\n"
            f"2. old: DONE 10:00\n3. next1: QUEUED {self.now} following job\n"
        )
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

    def image_writer(self, *refs, project="lightp", suffix="first", phase=None):
        import shlex
        out = self.d / suffix
        command = [sys.executable, str(TOOL), "--config", str(self.cfg),
                   "run", "--project", project, "--planned-bytes", "1000", "--out", str(out)]
        for ref in refs:
            command.extend(["--write-image", ref])
        command.extend(["--phase", phase or "p=true"])
        return command, out

    def test_same_mutable_image_ref_is_exclusive_but_distinct_refs_concurrent(self):
        ready = self.d / "writer-ready"
        first, first_out = self.image_writer("shared:dev", suffix="writer",
                                               phase=f"p=touch {ready}; sleep 1.5")
        writer = subprocess.Popen(first, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            for _ in range(100):
                if ready.exists():
                    break
                time.sleep(.02)
            self.assertTrue(ready.exists(), "first producer did not start")
            duplicate, duplicate_out = self.image_writer("shared:dev", project="other",
                                                           suffix="duplicate", phase="p=touch " + str(self.d / "duplicate-phase"))
            refused = subprocess.run(duplicate, text=True, capture_output=True, timeout=10)
            self.assertEqual(refused.returncode, 77, refused.stderr)
            busy = json.loads(refused.stdout)
            self.assertEqual(busy["result"], "OUTPUT_IMAGE_BUSY")
            self.assertEqual((busy["owner_project"], busy["project"]), ("lightp", "other"))
            self.assertFalse((self.d / "duplicate-phase").exists())
            self.assertFalse((duplicate_out / "receipt.json").exists())
            independent, _ = self.image_writer("different:dev", project="another", suffix="independent")
            allowed = subprocess.run(independent, text=True, capture_output=True, timeout=10)
            self.assertEqual(allowed.returncode, 0, allowed.stderr)
            stdout, stderr = writer.communicate(timeout=10)
            self.assertEqual(writer.returncode, 0, stderr)
            record = json.loads((first_out / "receipt.json").read_text())
            self.assertEqual(record["write_images"], ["docker.io/library/shared:dev"])
            after, _ = self.image_writer("shared:dev", suffix="after")
            self.assertEqual(subprocess.run(after, capture_output=True, timeout=10).returncode, 0)
        finally:
            if writer.poll() is None:
                writer.terminate()
                writer.communicate(timeout=10)

    def test_registry_aliases_and_reversed_multiple_claims_cannot_bypass_lock(self):
        ready = self.d / "aliases-ready"
        command, _ = self.image_writer("widget:preview", "second:dev", suffix="alias-writer",
                                        phase=f"p=touch {ready}; sleep 1.1")
        writer = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            for _ in range(100):
                if ready.exists():
                    break
                time.sleep(.02)
            self.assertTrue(ready.exists())
            second, _ = self.image_writer("second:dev", "docker.io/library/widget:preview",
                                          project="other", suffix="alias-second")
            refused = subprocess.run(second, capture_output=True, text=True, timeout=10)
            self.assertEqual(refused.returncode, 77, refused.stderr)
            self.assertIn("OUTPUT_IMAGE_BUSY", refused.stdout)
            writer.communicate(timeout=10)
            self.assertEqual(writer.returncode, 0)
        finally:
            if writer.poll() is None:
                writer.terminate()
                writer.communicate(timeout=10)

    def test_interrupted_writer_stops_its_child_before_releasing_tag(self):
        """Cancellation must not orphan a background image writer."""
        marker = self.d / "started"
        leaked = self.d / "child-finished-after-stop"
        next_marker = self.d / "should-not-start"
        writer, out = self.image_writer(
            "interrupted:dev", suffix="cancel-owner",
            phase=f"p=touch {marker}; sleep 2; touch {leaked}")
        writer.extend(["--phase", f"after=touch {next_marker}"])
        proc = subprocess.Popen(writer, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            for _ in range(100):
                if marker.exists():
                    break
                time.sleep(.02)
            self.assertTrue(marker.exists(), "worker phase never started")
            proc.send_signal(__import__("signal").SIGTERM)
            stdout, stderr = proc.communicate(timeout=10)
            self.assertEqual(proc.returncode, 143, (stdout, stderr))
            self.assertFalse(next_marker.exists())
            receipt = json.loads((out / "receipt.json").read_text())
            self.assertIn("ABORTED_SIGNAL", receipt["result"])
            self.assertEqual(list((self.d / "state/reservations").glob("*.json")), [])
            # Wait past the original phase timer to prove its child process
            # was stopped before the write lock could be claimed again.
            time.sleep(2.2)
            self.assertFalse(leaked.exists(), "child phase continued after host-window exited")
            retry, _ = self.image_writer("interrupted:dev", suffix="after-stop")
            self.assertEqual(subprocess.run(retry, capture_output=True, timeout=10).returncode, 0)
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.communicate(timeout=10)

    def test_sigkill_owner_does_not_unlock_child_still_writing(self):
        """The phase inherits lock FD so even an uncatchable parent kill is safe."""
        ready = self.d / "kill-ready"
        done = self.d / "child-finished-after-kill"
        command, _ = self.image_writer(
            "kill-resilient:dev", suffix="kill-parent",
            phase=f"p=touch {ready}; sleep 1.7; touch {done}")
        proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            for _ in range(120):
                if ready.exists():
                    break
                time.sleep(.02)
            self.assertTrue(ready.exists())
            proc.kill()
            proc.communicate(timeout=10)
            self.assertEqual(proc.returncode, -9)
            racer, _ = self.image_writer("kill-resilient:dev", suffix="kill-racer")
            refused = subprocess.run(racer, capture_output=True, text=True, timeout=10)
            self.assertEqual(refused.returncode, 77, refused.stderr)
            self.assertIn("OUTPUT_IMAGE_BUSY", refused.stdout)
            for _ in range(140):
                if done.exists():
                    break
                time.sleep(.02)
            self.assertTrue(done.exists(), "the synthetic child should finish and release its inherited FD")
            retry, _ = self.image_writer("kill-resilient:dev", suffix="kill-retry")
            self.assertEqual(subprocess.run(retry, capture_output=True, timeout=10).returncode, 0)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate(timeout=10)

    def test_rollback_destination_tag_is_exclusive_too(self):
        ready = self.d / "destination-ready"
        writer, _ = self.image_writer("backup:dev", suffix="destination-writer",
                                      phase=f"p=touch {ready}; sleep 1.1")
        p = subprocess.Popen(writer, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            for _ in range(100):
                if ready.exists(): break
                time.sleep(.02)
            self.assertTrue(ready.exists())
            response = self.run_tool("run", "--project", "other",
                                     "--planned-bytes", "1000", "--out", str(self.d / "other-rollback"),
                                     "--rollback", "sha256:" + "a" * 64 + "=backup:dev",
                                     "--phase", "safe=true")
            self.assertEqual(response.returncode, 77, response.stderr)
            self.assertIn("OUTPUT_IMAGE_BUSY", response.stdout)
            p.communicate(timeout=10)
        finally:
            if p.poll() is None:
                p.terminate()
                p.communicate(timeout=10)

    def test_only_canonical_mutable_tags_admitted(self):
        marker = self.d / "unapproved-claim-phase"
        for ref in (
            "https://docker.io/library/foo:dev",
            "docker.io/library/foo@sha256:" + "b" * 64,
            "foo:tag with spaces", "FOO:tag", "repo:tag;injection",
            "registry:00050/foo:tag", "registry:65536/foo:tag", "foo//bar:tag",
            "foo/../bar", "foo:bad@ref",
        ):
            with self.subTest(ref=ref):
                command, _ = self.image_writer(ref, suffix="invalid-claim",
                                                phase=f"p=touch {marker}")
                result = subprocess.run(command, capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode, 2, (ref, result.stderr))
                self.assertFalse(marker.exists())

    def test_default_tag_dockerhub_alias_and_repeated_ref_normalize_consistently(self):
        command, out = self.image_writer("alpine", "index.docker.io/library/alpine:latest",
                                          "docker.io/library/alpine:latest", suffix="normalize")
        r = subprocess.run(command, capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 0, r.stderr)
        receipt = json.loads((out / "receipt.json").read_text())
        self.assertEqual(receipt["write_images"], ["docker.io/library/alpine:latest"])
        self.assertIn("alpine", " ".join(receipt["images"]))

    def test_failed_image_writer_releases_its_claim(self):
        bad, out = self.image_writer("ephemeral:dev", suffix="bad", phase="p=exit 7")
        result = subprocess.run(bad, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertIn("FAILED", json.loads((out / "receipt.json").read_text())["result"])
        retry, _ = self.image_writer("ephemeral:dev", suffix="retry")
        self.assertEqual(subprocess.run(retry, capture_output=True, timeout=10).returncode, 0)

    def test_read_only_image_receipt_does_not_claim_a_mutable_output(self):
        ready = self.d / "read-only-ready"
        first, _ = self.image_writer("readonly:dev", suffix="reader-writer",
                                      phase=f"p=touch {ready}; sleep 1.1")
        writer = subprocess.Popen(first, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            for _ in range(100):
                if ready.exists():
                    break
                time.sleep(.02)
            self.assertTrue(ready.exists())
            # --image is purely a receipt lookup and remains non-exclusive.
            allowed = self.run_tool("run", "--project", "reader", "--planned-bytes", "1000",
                                    "--out", str(self.d / "reader"),
                                    "--image", "readonly:dev", "--phase", "p=true")
            self.assertEqual(allowed.returncode, 0, allowed.stderr)
            writer.communicate(timeout=10)
            self.assertEqual(writer.returncode, 0)
        finally:
            if writer.poll() is None:
                writer.terminate()
                writer.communicate(timeout=10)

    def test_mutating_rollback_refs_claimed_before_tag_or_phase(self):
        ready = self.d / "rollback-ready"
        first, _ = self.image_writer("source:dev", suffix="source-write",
                                      phase=f"p=touch {ready}; sleep 1.1")
        writer = subprocess.Popen(first, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            for _ in range(100):
                if ready.exists():
                    break
                time.sleep(.02)
            self.assertTrue(ready.exists())
            r = self.run_tool("run", "--project", "other", "--planned-bytes", "1000",
                              "--out", str(self.d / "rollback-other"),
                              "--rollback", "source:dev=backup:dev", "--phase", "p=true")
            self.assertEqual(r.returncode, 77, r.stderr)
            self.assertIn("OUTPUT_IMAGE_BUSY", r.stdout)
            writer.communicate(timeout=10)
        finally:
            if writer.poll() is None:
                writer.terminate()
                writer.communicate(timeout=10)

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
        (self.d / "QUEUE.md").write_text(
            f"# q\n1. hv: GRANTED {self.now} heavy -> coord\n2. web: QUEUED {self.now} heavy\n"
        )
        r = self.run_tool("run", "--project", "hv", "--heavy", "--next", "coord", "--out", str(self.d / "o"),
                          "--planned-bytes", "1000", "--phase", "a=true")
        self.assertEqual(r.returncode, 0, r.stderr)
        web = list((self.d / "mail" / "web" / "inbox").glob("*window-released.md"))
        coord = list((self.d / "mail" / "coord" / "inbox").glob("*window-released.md"))
        self.assertEqual((len(web), len(coord)), (1, 1))
        self.assertIn("Next holder per QUEUE.md: web", web[0].read_text())

    def test_completed_heavy_run_finalizes_only_its_exact_grant(self):
        now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
        (self.d / "QUEUE.md").write_text(f"# q\n1. hv: GRANTED {now} batch A -> coord\n2. next1: QUEUED {now} batch B\n")
        r = self.run_tool("run", "--project", "hv", "--heavy", "--next", "next1", "--out", str(self.d / "o"),
                          "--planned-bytes", "1000", "--phase", "a=true")
        self.assertEqual(r.returncode, 0, r.stderr)
        queue = (self.d / "QUEUE.md").read_text()
        self.assertIn("1. hv: DONE", queue)
        self.assertIn("batch A -> coord", queue)
        self.assertIn(f"2. next1: QUEUED {now} batch B", queue)
        receipt = self.d / "o" / "receipt.json"
        self.assertIn(str(receipt), queue)
        self.assertIn(hashlib.sha256(receipt.read_bytes()).hexdigest(), queue)
        self.assertIn("rc=0", queue)
        self.assertIn("Queue close: DONE", r.stdout)
        self.assertEqual(self.run_tool("run", "--project", "hv", "--heavy", "--out", str(self.d / "again"),
                                       "--phase", "x=true").returncode, 76)

    def test_failing_heavy_run_closes_failed_grant_and_reports_receipt(self):
        now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
        (self.d / "QUEUE.md").write_text(f"# q\n1. hv: GRANTED {now} failed build\n2. next1: QUEUED {now} next build\n")
        r = self.run_tool("run", "--project", "hv", "--heavy", "--next", "next1", "--out", str(self.d / "o"),
                          "--planned-bytes", "1000", "--phase", "bad=exit 4")
        self.assertEqual(r.returncode, 4, r.stderr)
        queue = (self.d / "QUEUE.md").read_text()
        self.assertIn("1. hv: FAILED", queue)
        self.assertIn("rc=4", queue)
        self.assertEqual(self.run_tool("run", "--project", "hv", "--heavy", "--out", str(self.d / "again"),
                                       "--phase", "x=true").returncode, 76)
        self.assertIn("FAILED", next((self.d / "mail" / "next1" / "inbox").glob("*window-released.md")).read_text())

    def test_light_run_does_not_rewrite_queue(self):
        q = self.d / "QUEUE.md"
        before = q.read_bytes()
        r = self.run_tool("run", "--project", "hv", "--planned-bytes", "1000", "--out", str(self.d / "o"),
                          "--phase", "x=true")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(q.read_bytes(), before)

    def test_next_handoff_skips_stale_even_when_explicitly_named(self):
        now = dt.datetime.now(dt.timezone.utc)
        recent = now.strftime("%Y-%m-%dT%H:%MZ")
        old = (now - dt.timedelta(hours=13)).strftime("%Y-%m-%dT%H:%MZ")
        (self.d / "mail" / "web" / "inbox").mkdir(parents=True)
        (self.d / "QUEUE.md").write_text(
            f"# q\n1. hv: GRANTED {recent} current\n2. next1: QUEUED {old} stale\n3. web: QUEUED {recent} current\n")
        r = self.run_tool("run", "--project", "hv", "--heavy", "--next", "next1", "--out", str(self.d / "o"),
                          "--planned-bytes", "1000", "--phase", "x=true")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(list((self.d / "mail" / "next1" / "inbox").glob("*window-released.md")), [])
        m = next((self.d / "mail" / "web" / "inbox").glob("*window-released.md")).read_text()
        self.assertIn("Next holder per QUEUE.md: web", m)
        self.assertIn("stale", m.lower())
        self.assertIn("next1", m)
        self.assertIn("1. hv: DONE", (self.d / "QUEUE.md").read_text())

    def test_twice_queued_project_closes_one_specific_row_per_run(self):
        now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
        queue = self.d / "QUEUE.md"
        queue.write_text(f"# q\n1. hv: GRANTED {now} batch 1\n2. hv: QUEUED {now} batch 2\n")
        for n in (1, 2):
            r = self.run_tool("run", "--project", "hv", "--heavy", "--next", "coord",
                              "--out", str(self.d / f"o{n}"),
                              "--planned-bytes", "1000", "--phase", "x=true")
            self.assertEqual(r.returncode, 0, r.stderr)
            report = queue.read_text()
            self.assertIn(f"{n}. hv: DONE", report)
            if n == 1:
                self.assertIn("2. hv: QUEUED", report)
                # The second request still needs a new explicit operator
                # grant: being next in the queue does not authorize a run.
                refused = self.run_tool("run", "--project", "hv", "--heavy",
                                        "--out", str(self.d / "ungranted"),
                                        "--planned-bytes", "1000", "--phase", "x=true")
                self.assertEqual(refused.returncode, 76)
                queue.write_text(report.replace("2. hv: QUEUED", "2. hv: GRANTED", 1))
        self.assertNotIn(": QUEUED", queue.read_text())
        self.assertEqual(self.run_tool("run", "--project", "hv", "--heavy",
                                       "--out", str(self.d / "o3"), "--phase", "x=true").returncode, 76)

    def test_two_open_grants_one_run_consumes_only_the_named_row(self):
        """14.12: a second run of stage A consumed stage B's grant. One run, one named row."""
        now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
        queue = self.d / "QUEUE.md"
        queue.write_text(f"# q\n161. hv: GRANTED {now} (A) stage\n162. hv: GRANTED {now} (B) release\n")
        ambiguous = self.run_tool("run", "--project", "hv", "--heavy", "--out", str(self.d / "amb"),
                                  "--planned-bytes", "1000", "--phase", "x=true")
        self.assertEqual(ambiguous.returncode, 76)
        self.assertIn("several open grants (161, 162)", ambiguous.stderr)
        self.assertIn("161. hv: GRANTED", queue.read_text())
        self.assertIn("162. hv: GRANTED", queue.read_text())
        r = self.run_tool("run", "--project", "hv", "--heavy", "--grant", "161", "--out", str(self.d / "a"),
                          "--planned-bytes", "1000", "--phase", "x=true")
        self.assertEqual(r.returncode, 0, r.stderr)
        report = queue.read_text()
        self.assertIn("161. hv: DONE", report)
        self.assertIn(f"162. hv: GRANTED {now} (B) release", report)
        self.assertEqual(self.run_tool("run", "--project", "hv", "--heavy", "--grant", "161",
                                       "--out", str(self.d / "again"), "--planned-bytes", "1000",
                                       "--phase", "x=true").returncode, 76)
        # The one remaining grant: unnamed works again.
        r = self.run_tool("run", "--project", "hv", "--heavy", "--out", str(self.d / "b"),
                          "--planned-bytes", "1000", "--phase", "x=true")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("162. hv: DONE", queue.read_text())

    def test_stale_or_undated_grant_refused_before_any_phase(self):
        now = dt.datetime.now(dt.timezone.utc)
        old = (now - dt.timedelta(hours=13)).strftime("%Y-%m-%dT%H:%MZ")
        future = (now + dt.timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%MZ")
        q = self.d / "QUEUE.md"
        for tail in (f"GRANTED {old}", f"QUEUED {old}", f"GRANTED {future}", "QUEUED no-time"):
            q.write_text(f"# q\n1. hv: {tail} old grant\n")
            unchanged = q.read_bytes()
            marker = self.d / "should-not-run"
            r = self.run_tool("run", "--project", "hv", "--heavy", "--out", str(self.d / "o"),
                              "--planned-bytes", "1000", "--phase", f"x=touch {marker}")
            self.assertEqual(r.returncode, 76, (tail, r.stdout, r.stderr))
            self.assertEqual(q.read_bytes(), unchanged)
            self.assertFalse(marker.exists())

    def test_exact_granted_is_the_only_heavy_admission_status(self):
        marker = self.d / "phase-executed"
        q = self.d / "QUEUE.md"
        for status in ("QUEUED", "BLOCKED", "FAILED", "ROLLED BACK", "DONE", "WITHDRAWN", "YIELDED", "GRANTEDLY"):
            q.write_text(f"# q\n1. hv: {status} {self.now} should not authorize\n")
            original = q.read_bytes()
            r = self.run_tool("run", "--project", "hv", "--heavy", "--out", str(self.d / "refused"),
                              "--planned-bytes", "1000", "--phase", f"x=touch {marker}")
            self.assertEqual(r.returncode, 76, (status, r.stdout, r.stderr))
            self.assertEqual(q.read_bytes(), original, status)
            self.assertFalse(marker.exists(), status)
        q.write_text(f"# q\n1. hv: GRANTED {self.now} actually approved\n")
        r = self.run_tool("run", "--project", "hv", "--heavy", "--out", str(self.d / "approved"),
                          "--planned-bytes", "1000", "--phase", f"x=touch {marker}")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(marker.exists())
        self.assertIn("1. hv: DONE", q.read_text())

    def test_editor_queue_lock_is_honored_before_claim(self):
        import fcntl
        now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
        q = self.d / "QUEUE.md"
        q.write_text(f"# q\n1. hv: GRANTED {now} run after editor\n")
        cmd = [sys.executable, str(TOOL), "--config", str(self.cfg), "run",
               "--project", "hv", "--heavy", "--out", str(self.d / "o"),
               "--planned-bytes", "1000", "--phase", "x=true"]
        with open(str(q) + ".lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            child = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                time.sleep(0.12)
                self.assertIsNone(child.poll(), "run must wait for manual queue editor to release the lock")
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)
            _, err = child.communicate(timeout=12)
        self.assertEqual(child.returncode, 0, err)
        self.assertIn("1. hv: DONE", q.read_text())

    def test_completed_queue_preserves_existing_mode_and_no_temporary_files(self):
        now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
        q = self.d / "QUEUE.md"
        q.write_text(f"# q\n1. hv: GRANTED {now} own work\n")
        os.chmod(q, 0o640)
        r = self.run_tool("run", "--project", "hv", "--heavy", "--out", str(self.d / "o"),
                          "--planned-bytes", "1000", "--phase", "x=true")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(q.stat().st_mode & 0o777, 0o640)
        self.assertEqual(list(self.d.glob(".QUEUE.md.*")), [])

    def test_no_current_next_sends_only_coordinator_not_stale_hint(self):
        now = dt.datetime.now(dt.timezone.utc)
        current = now.strftime("%Y-%m-%dT%H:%MZ")
        past = (now - dt.timedelta(days=1)).strftime("%Y-%m-%dT%H:%MZ")
        (self.d / "QUEUE.md").write_text(
            f"# q\n1. hv: GRANTED {current} running\n2. next1: QUEUED {past} yesterday\n"
        )
        r = self.run_tool("run", "--project", "hv", "--heavy", "--next", "next1",
                          "--out", str(self.d / "o"), "--planned-bytes", "1000", "--phase", "x=true")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIsNone(json.loads(r.stdout)["next_holder"])
        self.assertEqual(list((self.d / "mail" / "next1" / "inbox").glob("*window-released.md")), [])
        sent = next((self.d / "mail" / "coord" / "inbox").glob("*window-released.md")).read_text()
        self.assertIn("no fresh eligible queue entry", sent)
        self.assertIn("next1", sent)
        self.assertIn("stale", sent)

    def test_failed_or_withdrawn_line_is_not_a_grant(self):
        q = self.d / "QUEUE.md"
        for status in ("FAILED", "DONE", "YIELDED", "WITHDRAWN"):
            q.write_text(f"# q\n1. hv: {status} 15:00 (previous work)\n")
            original = q.read_bytes()
            r = self.run_tool("run", "--project", "hv", "--heavy", "--out", str(self.d / "o"),
                              "--planned-bytes", "1000", "--phase", "x=true")
            self.assertEqual(r.returncode, 76, (status, r.stdout, r.stderr))
            self.assertEqual(original, q.read_bytes())

    def test_modified_grant_is_never_overwritten(self):
        now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
        q = self.d / "QUEUE.md"
        original = f"# q\n1. hv: GRANTED {now} run\n2. next1: QUEUED {now} next\n"
        q.write_text(original)
        ready = self.d / "ready"
        cmd = [sys.executable, str(TOOL), "--config", str(self.cfg), "run", "--project", "hv",
               "--heavy", "--next", "next1", "--out", str(self.d / "o"), "--planned-bytes", "1000",
               "--phase", f"x=touch {ready}; sleep 0.4"]
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            for _ in range(75):
                if ready.exists():
                    break
                time.sleep(.02)
            self.assertTrue(ready.exists())
            changed = original.replace("GRANTED", "WITHDRAWN") + f"3. web: QUEUED {now} later\n"
            q.write_text(changed)
            stdout, stderr = p.communicate(timeout=12)
            self.assertEqual(p.returncode, 0, stderr)
            self.assertEqual(q.read_text(), changed)
            self.assertIn("queue state was changed", stdout.lower())
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()

    def test_priority_waiter_goes_first(self):
        self.write_cfg(floor=0, priority_projects=["fw"], priority_wait_s=600)
        (self.d / "QUEUE.md").write_text(
            f"# q\n1. hv: GRANTED {self.now} heavy -> x\n2. fw: GRANTED {self.now} heavy -> x\n"
        )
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
        fixture = next((f for f in ("/etc/hostname", "/etc/hosts", "/etc/passwd")
                        if Path(f).is_file() and not Path(f).is_symlink() and Path(f).stat().st_uid == 0), None)
        problem = self.hw.list_file_problem(fixture) if fixture else None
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

    def test_queue_time_bounds_and_unverifiable_entries(self):
        now = self.hw.datetime.datetime(2026, 12, 9, 15, 0, tzinfo=self.hw.datetime.timezone.utc)
        stale = (now - self.hw.datetime.timedelta(hours=12, seconds=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        twelve_hours = (now - self.hw.datetime.timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M:%SZ")
        fresh = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        future = (now + self.hw.datetime.timedelta(seconds=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        q = self.d / "QUEUE.md"
        q.write_text(f"# q\n1. old: QUEUED {stale}\n2. unknown: QUEUED no-time\n"
                     f"3. future: QUEUED {future}\n4. boundary: QUEUED {twelve_hours}\n"
                     f"5. recent: QUEUED {fresh}\n")
        ignored = []
        self.assertEqual(self.hw.next_in_queue(q, now=now, skipped=ignored), "boundary")
        self.assertEqual(len(ignored), 3, ignored)
        self.assertTrue(any("old" in x and "stale" in x for x in ignored))
        self.assertTrue(any("unknown" in x for x in ignored))
        self.assertTrue(any("future" in x for x in ignored))

    def test_next_in_queue_handles_previous_day_and_unknown_age(self):
        now = self.hw.datetime.datetime(2026, 12, 9, 0, 10, tzinfo=self.hw.datetime.timezone.utc)
        q = self.d / "QUEUE.md"
        q.write_text("# heavy-write queue (updated 2026-12-08T01:04Z)\n"
                     "1. old: GRANTED 11:00 stale\n"
                     "2. almost: QUEUED 23:59 recent\n"
                     "3. fresh: QUEUED 00:03 next day\n"
                     "4. unknown: QUEUED no-time\n")
        skipped = []
        self.assertEqual(self.hw.next_in_queue(q, now=now, skipped=skipped), "almost")
        self.assertTrue(any("old" in x for x in skipped))
        self.assertTrue(any("unknown" in x for x in skipped))

    def test_next_in_queue_skips_done_self_and_coordinator(self):
        q = self.d / "QUEUE.md"
        stamp = self.hw.datetime.datetime.now(self.hw.datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
        q.write_text(f"# q\n1. a: DONE 10:00\n2. me: QUEUED {stamp} job\n"
                     f"3. coord: GRANTED {stamp} job\n4. web: QUEUED {stamp} heavy\n"
                     f"5. gp: QUEUED {stamp} job\n")
        self.assertEqual(self.hw.next_in_queue(q, exclude={"me", "coord"}), "web")
        self.assertIsNone(self.hw.next_in_queue(self.d / "none.md"))


@unittest.skipUnless(
    os.environ.get("HOST_WINDOW_MUTATING_IMAGE_TESTS") == "1"
    and shutil.which("docker")
    and subprocess.run(["docker", "info"], capture_output=True).returncode == 0,
    "mutating synthetic Docker image tests require HOST_WINDOW_MUTATING_IMAGE_TESTS=1",
)
class RetireTests(unittest.TestCase):
    """Explicit-owner synthetic integration; NEVER runs in ordinary Practice QA."""

    def test_two_tags_of_one_id_require_current_qualified_proposal(self):
        import uuid
        d = Path(tempfile.mkdtemp())
        n = uuid.uuid4().hex[:8]
        t1, t2 = f"hw-retire-test:old-a{n}", f"hw-retire-test:old-b{n}"
        recent, previous = f"hw-retire-test:new{n}", f"hw-retire-test:prev{n}"
        try:
            for tag, version in ((t1, "old"), (previous, "previous"), (recent, "latest")):
                (d / "Dockerfile").write_text(f"FROM scratch\nLABEL synthetic={n} version={version}\n")
                subprocess.run(["docker", "build", "-q", "-t", tag, str(d)], check=True, capture_output=True)
            subprocess.run(["docker", "tag", t1, t2], check=True)
            iid = subprocess.run(["docker", "image", "inspect", "-f", "{{.Id}}", t1],
                                 capture_output=True, text=True, check=True).stdout.strip()
            cfg = d / "h.json"
            cfg.write_text(json.dumps({"state_dir": str(d / "s"), "queue": str(d / "q"), "mail_root": str(d),
                                       "coordinator": "c", "floor": 0, "docker_fs": str(d), "data_fs": str(d)}))
            lst = d / "l"
            lst.write_text(f"{iid} {t1}\n{iid} {t2}\n")
            os.chmod(lst, 0o600)
            # The OLD handwritten route must refuse before Docker removal.
            command = [sys.executable, str(TOOL), "--config", str(cfg), "retire", str(lst)]
            refused = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(refused.returncode, 2)
            self.assertIn("missing or untrusted matching candidate proposal", refused.stderr)
            self.assertTrue(subprocess.run(["docker", "image", "inspect", t1], capture_output=True).returncode == 0)

            source = d / "monitor.py"
            source.write_text("# Synthetic release monitor: no extra pinned release images\n")
            coverage = d / "image-pin-coverage.json"
            coverage.write_text(json.dumps({
                "format": "host-window-code-pin-coverage-v1", "reviewed_complete": True,
                "sources": [{"path": "monitor.py", "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                             "pins": []}],
            }))
            os.chmod(coverage, 0o600)
            planned = subprocess.run([sys.executable, str(TOOL), "--config", str(cfg), "plan-retire",
                                      "--prefix", "hw-retire-test", "--pin-coverage", str(coverage),
                                      "--write", str(lst)], capture_output=True, text=True)
            self.assertEqual(planned.returncode, 0, planned.stderr)
            self.assertEqual(lst.read_text().count(iid), 2)
            self.assertTrue((d / "l.proposal.json").is_file())
            qualified = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(qualified.returncode, 0, qualified.stderr)
            self.assertIn("removed", qualified.stdout)
        finally:
            subprocess.run(["docker", "image", "rm", t1, t2, recent, previous], capture_output=True)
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
        got = {im["tag"]: (d, why) for d, why, im in self.hw.classify(
            imgs, used, refs, toolchain, pin_coverage=True,
        )}
        self.assertEqual(got["cur"][0], "KEEP")
        self.assertEqual(got["prev"][0], "KEEP")
        self.assertEqual(got["old"], ("RETIRE", "superseded"))
        self.assertEqual(got["older"], ("KEEP", "container"))
        self.assertEqual(got["pinned"], ("KEEP", "open-plan"))
        self.assertEqual(got["gen"][0], "RETIRE")
        self.assertEqual(got["tool"], ("KEEP", "toolchain"))
        self.assertEqual(got["<none>"][0], "RETIRE")



class CodePinCoverageTests(unittest.TestCase):
    """An old code-only rollback pin is NEVER deleted just because plans omit it."""

    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location("host_window_pins", TOOL)
        cls.hw = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.hw)

    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.script = self.d / "check-general-help-production.py"
        self.script.write_text(
            'def retained():\n'
            '    return ("app-web:release-f710578a", "app-django:rc-5f0c911f")\n'
            'PREVIOUS = "app-django:rc-5f0c911f"\n'
        )
        self.proof = self.d / "image-pins.json"
        self.ids = {
            'current': 'sha256:' + 'a' * 64,
            'previous': 'sha256:' + 'b' * 64,
            'code-web': 'sha256:' + 'c' * 64,
            'code-django': 'sha256:' + 'd' * 64,
            'old': 'sha256:' + 'e' * 64,
            'django-current': 'sha256:' + 'f' * 64,
            'django-previous': 'sha256:' + '1' * 64,
        }
        self.images = [
            {"id": self.ids['current'], "repo": "app-web", "tag": "current", "created": "2026-12-10T00:00:00Z", "size": "10MB"},
            {"id": self.ids['previous'], "repo": "app-web", "tag": "previous", "created": "2026-12-09T00:00:00Z", "size": "10MB"},
            {"id": self.ids['code-web'], "repo": "app-web", "tag": "release-f710578a", "created": "2026-11-30T00:00:00Z", "size": "10MB"},
            {"id": self.ids['django-current'], "repo": "app-django", "tag": "current", "created": "2026-12-10T00:00:00Z", "size": "10MB"},
            {"id": self.ids['django-previous'], "repo": "app-django", "tag": "previous", "created": "2026-12-09T00:00:00Z", "size": "10MB"},
            {"id": self.ids['code-django'], "repo": "app-django", "tag": "rc-5f0c911f", "created": "2026-11-30T00:00:00Z", "size": "10MB"},
            {"id": self.ids['old'], "repo": "app-web", "tag": "orphan", "created": "2026-11-25T00:00:00Z", "size": "10MB"},
        ]

    def tearDown(self):
        shutil.rmtree(self.d)

    def evidence(self, *, pins=None, code_hash=None, reviewed=True):
        self.proof.write_text(json.dumps({
            "format": "host-window-code-pin-coverage-v1",
            "reviewed_complete": reviewed,
            "sources": [{
                "path": self.script.name,
                "sha256": code_hash or hashlib.sha256(self.script.read_bytes()).hexdigest(),
                "pins": ["app-web:release-f710578a", "app-django:rc-5f0c911f"] if pins is None else pins,
            }],
        }))
        return self.proof

    def test_default_unknown_has_no_retire_even_without_code_refs_in_markdown(self):
        result = self.hw.classify(self.images, set(), set(), set())
        got = {(im['repo'], im['tag']): (decision, reason) for decision, reason, im in result}
        self.assertEqual(got[('app-web', 'current')][0], 'KEEP')
        self.assertEqual(got[('app-web', 'release-f710578a')][0], 'HOLD')
        self.assertIn('code-pin-coverage-unknown', got[('app-web', 'release-f710578a')][1])
        self.assertEqual(got[('app-django', 'rc-5f0c911f')][0], 'HOLD')
        self.assertEqual(got[('app-web', 'orphan')][0], 'HOLD')

    def test_verified_current_code_has_two_mandatory_protected_pins(self):
        proof = self.evidence()
        pins = self.hw.load_code_pin_coverage(str(proof))
        assert pins is not None
        self.assertEqual(pins, {'app-web:release-f710578a', 'app-django:rc-5f0c911f'})
        result = self.hw.classify(self.images, set(), set(), pins, pin_coverage=True)
        got = {(im['repo'], im['tag']): (decision, reason) for decision, reason, im in result}
        self.assertEqual(got[('app-web', 'release-f710578a')][0], 'KEEP')
        self.assertIn('toolchain', got[('app-web', 'release-f710578a')][1])
        # The synthetic orphan is the ONLY candidate once all repo versions
        # are older than the newest-two rule.
        self.assertEqual(got[('app-web', 'orphan')][0], 'RETIRE')
        self.assertEqual(got[('app-django', 'rc-5f0c911f')][0], 'KEEP')

    def test_stale_changed_source_and_unreviewed_proof_refuse(self):
        self.evidence()
        self.script.write_text(self.script.read_text() + '\n# source code changed after owner review\n')
        with self.assertRaises(ValueError):
            self.hw.load_code_pin_coverage(str(self.proof))
        self.evidence(reviewed=False)
        with self.assertRaises(ValueError):
            self.hw.load_code_pin_coverage(str(self.proof))

    def test_partial_code_pin_manifest_refuses_missing_literal_rollback(self):
        self.evidence(pins=["app-web:release-f710578a"])
        with self.assertRaisesRegex(ValueError, "undeclared code-backed refs"):
            self.hw.load_code_pin_coverage(str(self.proof))
        # A genuinely code-backed digest is just as protected as a tag.
        self.script.write_text(self.script.read_text() + '\nRETAINED = "sha256:' + '7' * 64 + '"\n')
        self.evidence()
        with self.assertRaisesRegex(ValueError, "undeclared code-backed refs"):
            self.hw.load_code_pin_coverage(str(self.proof))

    def test_missing_script_or_bad_source_type_refuse(self):
        self.evidence()
        self.script.unlink()
        with self.assertRaises(ValueError):
            self.hw.load_code_pin_coverage(str(self.proof))
        self.script.symlink_to(self.d / 'other-code')
        with self.assertRaises(ValueError):
            self.hw.load_code_pin_coverage(str(self.proof))

    def test_proposal_write_refuses_without_code_coverage_before_any_io(self):
        from argparse import Namespace
        from unittest.mock import patch
        target = self.d / 'retire-list'
        a = Namespace(prefix=['app'], plans=[], toolchain=[], pin_coverage=None, keep=2, write=str(target))
        with patch.object(self.hw, 'sh', side_effect=AssertionError('Docker must not be touched')):
            self.assertEqual(self.hw.cmd_plan_retire(a), 2)
        self.assertFalse(target.exists())

    def test_reviewed_proposal_writes_only_unclaimed_image_with_synthetic_docker(self):
        from argparse import Namespace
        from types import SimpleNamespace
        from unittest.mock import patch

        self.evidence()
        target = self.d / "retire-list"
        a = Namespace(prefix=["app"], plans=[], toolchain=[],
                      pin_coverage=str(self.proof), keep=2, write=str(target))
        commands = []

        def fake(cmd):
            commands.append(cmd)
            if cmd[:2] == ["docker", "images"]:
                entries = [
                    json.dumps({
                        "ID": row["id"], "Repository": row["repo"],
                        "Tag": row["tag"], "Size": row["size"],
                    }) for row in self.images
                ]
                return SimpleNamespace(returncode=0, stdout="\n".join(entries))
            if cmd[:3] == ["docker", "image", "inspect"]:
                if "--format" in cmd:
                    tags = [f'{r["repo"]}:{r["tag"]}' for r in self.images if r["id"] == cmd[3]]
                    return SimpleNamespace(returncode=0, stdout="\n".join(tags))
                iid = cmd[-1]
                return SimpleNamespace(returncode=0, stdout=next(
                    row["created"] for row in self.images if row["id"] == iid
                ))
            if cmd[:2] == ["docker", "ps"]:
                return SimpleNamespace(returncode=0, stdout="")
            raise AssertionError(f"Unexpected Docker tool: {cmd}")

        with patch.object(self.hw, "sh", side_effect=fake):
            self.assertEqual(self.hw.cmd_plan_retire(a), 0)
        rows = [line for line in target.read_text().splitlines() if not line.startswith("#")]
        self.assertEqual(rows, [self.ids["old"] + " app-web:orphan"])
        self.assertFalse(any(
            image in target.read_text() for image in (
                "app-web:release-f710578a", "app-django:rc-5f0c911f",
            )
        ))
        self.assertTrue(any(cmd[:2] == ["docker", "images"] for cmd in commands))

    def test_invalid_coverage_refuses_write_without_docker(self):
        from argparse import Namespace
        from unittest.mock import patch
        target = self.d / "retire-list"
        self.evidence(code_hash="0" * 64)
        a = Namespace(prefix=["app"], plans=[], toolchain=[],
                      pin_coverage=str(self.proof), keep=2, write=str(target))
        with patch.object(self.hw, "sh", side_effect=AssertionError("no Docker if proof stale")):
            self.assertEqual(self.hw.cmd_plan_retire(a), 2)
        self.assertFalse(target.exists())

    def test_source_change_during_docker_inventory_cannot_write_candidate_file(self):
        from argparse import Namespace
        from types import SimpleNamespace
        from unittest.mock import patch

        self.evidence()
        target = self.d / "retire-list"
        a = Namespace(prefix=["app"], plans=[], toolchain=[],
                      pin_coverage=str(self.proof), keep=2, write=str(target))

        def fake(command):
            if command[:2] == ["docker", "images"]:
                self.script.write_text(self.script.read_text() + "\n# changed during inventory\n")
                return SimpleNamespace(returncode=0, stdout=json.dumps({
                    "ID": self.ids["old"], "Repository": "app-web",
                    "Tag": "orphan", "Size": "10MB",
                }) + "\n")
            if command[:3] == ["docker", "image", "inspect"]:
                if "--format" in command:
                    return SimpleNamespace(returncode=0, stdout="app-web:orphan")
                return SimpleNamespace(returncode=0, stdout="2026-11-25T00:00:00Z")
            if command[:2] == ["docker", "ps"]:
                return SimpleNamespace(returncode=0, stdout="")
            raise AssertionError(command)

        with patch.object(self.hw, "sh", side_effect=fake):
            self.assertEqual(self.hw.cmd_plan_retire(a), 2)
        self.assertFalse(target.exists())

    def test_verified_proposal_still_requires_all_external_aliases(self):
        result = self.hw.classify(
            self.images, set(), set(), {'sha256:' + 'c' * 12, 'app-django:rc-5f0c911f'},
            pin_coverage=True,
        )
        got = {(im['repo'], im['tag']): decision for decision, _why, im in result}
        self.assertEqual(got[('app-web', 'release-f710578a')], 'KEEP')
        self.assertEqual(got[('app-django', 'rc-5f0c911f')], 'KEEP')




class DirectRetireProposalSafetyTests(unittest.TestCase):
    """No Docker deletion unless a fresh source-pinned proposal qualifies."""

    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location("host_window_direct_delete", TOOL)
        cls.hw = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.hw)

    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.proof = self.d / "pin-proof.json"
        self.source = self.d / "release-monitor.py"
        self.source.write_text('PREVIOUS_WEB = "example-web:rollback-15"\n')
        self.plans = self.d / "plans"
        self.plans.mkdir()
        (self.plans / "PLAN.md").write_text("# Current safe release\n")
        self.images = [
            {"ID": "sha256:" + "1" * 64, "Repository": "example-web", "Tag": "current", "Created": "2026-12-10T04:00:00Z", "Size": "10MB"},
            {"ID": "sha256:" + "2" * 64, "Repository": "example-web", "Tag": "previous", "Created": "2026-12-09T04:00:00Z", "Size": "10MB"},
            {"ID": "sha256:" + "3" * 64, "Repository": "example-web", "Tag": "rollback-15", "Created": "2026-12-01T04:00:00Z", "Size": "10MB"},
            {"ID": "sha256:" + "4" * 64, "Repository": "example-web", "Tag": "orphan", "Created": "2026-11-01T04:00:00Z", "Size": "10MB"},
        ]
        self.list = self.d / "candidates.list"
        self.calls = []
        self.used = set()
        self.fail_point = None
        self._proof()

    def tearDown(self):
        shutil.rmtree(self.d)

    def _proof(self):
        self.proof.write_text(json.dumps({
            "format": "host-window-code-pin-coverage-v1", "reviewed_complete": True,
            "sources": [{"path": self.source.name,
                         "sha256": hashlib.sha256(self.source.read_bytes()).hexdigest(),
                         "pins": ["example-web:rollback-15"]},
            ],
        }))
        os.chmod(self.proof, 0o600)

    def _fake(self, command):
        from types import SimpleNamespace
        self.calls.append(command)
        if command[:2] == ["docker", "images"]:
            if self.fail_point == "mutate-source-after-inventory":
                self.source.write_text(self.source.read_text() + "# drift\n")
            return SimpleNamespace(returncode=0, stdout="\n".join(json.dumps(row) for row in self.images))
        if command[:3] == ["docker", "image", "inspect"]:
            ident = command[-1]
            if "-f" in command:
                matching = next(row for row in self.images if row["ID"] == ident)
                return SimpleNamespace(returncode=0, stdout=matching["Created"])
            if "--format" in command:
                matching = next(row for row in self.images if row["ID"] == command[3])
                tags = [f'{row["Repository"]}:{row["Tag"]}' for row in self.images if row["ID"] == matching["ID"]]
                return SimpleNamespace(returncode=0, stdout="\n".join(tags))
        if command[:3] == ["docker", "container", "inspect"]:
            return SimpleNamespace(returncode=0, stdout="\n".join(self.used))
        if command[:2] == ["docker", "ps"]:
            if "--no-trunc" in command:
                return SimpleNamespace(returncode=0, stdout="\n".join(i[7:] for i in self.used))
            return SimpleNamespace(returncode=0, stdout="\n".join(self.used))
        if command[:3] == ["docker", "image", "rm"]:
            return SimpleNamespace(returncode=0, stdout="")
        if command[:1] == ["bash"]:
            return SimpleNamespace(returncode=0, stdout="\n".join(self.used))
        raise AssertionError(f"unexpected mocked Docker command: {command}")

    def _id(self, reference):
        return next((row["ID"] for row in self.images if reference in (row["ID"], f'{row["Repository"]}:{row["Tag"]}')), "")

    def _planning(self):
        from argparse import Namespace
        return Namespace(prefix=["example-web"], plans=[str(self.plans)], toolchain=[],
                         pin_coverage=str(self.proof), keep=2, write=str(self.list))

    def _plan(self):
        from unittest.mock import patch
        with patch.object(self.hw, "sh", side_effect=self._fake):
            self.assertEqual(self.hw.cmd_plan_retire(self._planning()), 0)
        self.assertTrue(self.list.is_file())
        self.assertTrue(Path(str(self.list) + ".proposal.json").is_file())
        self.calls.clear()

    def _retire(self):
        from argparse import Namespace
        from unittest.mock import patch
        with (patch.object(self.hw, "sh", side_effect=self._fake),
              patch.object(self.hw, "image_id", side_effect=self._id),
              patch.object(self.hw, "avail", return_value=100)):
            return self.hw.cmd_retire(Namespace(list=str(self.list)))

    def _deletions(self):
        return [command for command in self.calls if command[:3] == ["docker", "image", "rm"]]

    def test_handwritten_private_id_tag_source_pinned_returns_before_docker(self):
        self.list.write_text("sha256:" + "3" * 64 + " example-web:rollback-15\n")
        os.chmod(self.list, 0o600)
        self.assertEqual(self._retire(), 2)
        self.assertEqual(self.calls, [])

    def test_direct_tag_only_alias_cannot_bypass_a_release_pin(self):
        self.list.write_text("TAG example-web:rollback-15\n")
        os.chmod(self.list, 0o600)
        self.assertEqual(self._retire(), 2)
        self.assertEqual(self._deletions(), [])

    def test_reviewed_proposal_binds_exact_image_and_current_sources(self):
        self._plan()
        self.assertIn("example-web:orphan", self.list.read_text())
        self.assertNotIn("rollback-15", self.list.read_text())
        self.assertEqual(self._retire(), 0)
        self.assertEqual(self._deletions(), [["docker", "image", "rm", "example-web:orphan"]])

    def test_editing_candidate_or_source_after_plan_refuses_before_docker(self):
        self._plan()
        self.list.write_text(self.list.read_text() + "sha256:" + "3" * 64 + " example-web:rollback-15\n")
        self.assertEqual(self._retire(), 2)
        self.assertEqual(self.calls, [])
        self._plan()
        self.source.write_text(self.source.read_text() + "# changed since proof\n")
        self.assertEqual(self._retire(), 2)
        self.assertEqual(self.calls, [])

    def test_changed_source_between_docker_inventory_and_remove_refuses(self):
        self._plan()
        self.fail_point = "mutate-source-after-inventory"
        self.assertEqual(self._retire(), 2)
        self.assertEqual(self._deletions(), [])

    def test_changed_plan_after_proposal_refuses_before_docker(self):
        self._plan()
        (self.plans / "PLAN.md").write_text("# Newly pinned rollback example-web:orphan\n")
        self.assertEqual(self._retire(), 2)
        self.assertEqual(self.calls, [])

    def test_new_container_or_rollback_status_refuses_candidate(self):
        self._plan()
        self.used.add("sha256:" + "4" * 64)
        self.assertEqual(self._retire(), 2)
        self.assertEqual(self._deletions(), [])
        self.used.clear()
        # New tagging order changes the eligible newest two.
        self.images[3]["Created"] = "2026-12-10T05:00:00Z"
        self.assertEqual(self._retire(), 2)
        self.assertEqual(self._deletions(), [])

    def test_alias_addition_cannot_delete_an_image_with_unlisted_tag(self):
        self._plan()
        self.images.append({**self.images[3], "Tag": "unlisted-alias"})
        self.assertEqual(self._retire(), 2)
        self.assertEqual(self._deletions(), [])

    def test_symlink_or_stale_timestamp_or_unsafe_scope_proposal_refuses(self):
        self._plan()
        pf = Path(str(self.list) + ".proposal.json")
        safe = pf.read_text()
        pf.unlink()
        pf.symlink_to(self.proof)
        self.assertEqual(self._retire(), 2)
        self.assertEqual(self.calls, [])
        pf.unlink()
        pf.write_text(safe)
        obj = json.loads(safe)
        obj["created_at"] = "2026-01-01T00:00:00Z"
        pf.write_text(json.dumps(obj))
        self.assertEqual(self._retire(), 2)
        self.assertEqual(self.calls, [])
        obj = json.loads(safe)
        obj["keep"] = 0
        pf.write_text(json.dumps(obj))
        self.assertEqual(self._retire(), 2)
        self.assertEqual(self.calls, [])

    def test_duplicate_tag_even_with_forged_matching_digest_is_not_deleted(self):
        self._plan()
        self.list.write_text(self.list.read_text() + self.images[3]["ID"]
                             + " example-web:orphan\n")
        proof = Path(str(self.list) + ".proposal.json")
        body = json.loads(proof.read_text())
        body["list_sha256"] = hashlib.sha256(self.list.read_bytes()).hexdigest()
        proof.write_text(json.dumps(body))
        self.assertEqual(self._retire(), 2)
        self.assertEqual(self._deletions(), [])

    def test_plan_newest2_floor_must_not_be_lowered(self):
        from unittest.mock import patch
        a = self._planning()
        a.keep = 1
        with patch.object(self.hw, "sh", side_effect=AssertionError("No Docker before refusal")):
            self.assertEqual(self.hw.cmd_plan_retire(a), 2)
        self.assertFalse(self.list.exists())
        self.assertFalse(Path(str(self.list) + ".proposal.json").exists())

    def test_no_proof_and_forged_sidecar_never_permit_removal(self):
        self._plan()
        pf = Path(str(self.list) + ".proposal.json")
        pf.write_text(pf.read_text().replace("host-window-retire-proposal-v1", "custom-v1"))
        self.assertEqual(self._retire(), 2)
        self.assertEqual(self.calls, [])
        self._plan()
        pf.unlink()
        self.assertEqual(self._retire(), 2)
        self.assertEqual(self.calls, [])



    def test_read_failures_stop_before_any_mutation(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        self._plan()
        self.used.add(self.images[0]["ID"])
        original = self._fake
        cases = {
            "images": lambda c: c[1] == "images",
            "created": lambda c: "{{.Created}}" in c,
            "tags": lambda c: ".RepoTags" in c[-1],
            "containers": lambda c: c[1] == "ps" and "--no-trunc" in c,
            "inspect": lambda c: c[1] == "container",
            "ancestor": lambda c: "--filter" in c,
        }
        for name, match in cases.items():
            for partial in (True, False):
                if partial and name in ("ancestor", "containers"):
                    continue  # successful empty ps is a valid observation
                with self.subTest(name=name, partial=partial):
                    hit = []
                    def fault(command):
                        reply = original(command)
                        if match(command):
                            hit.append(command)
                            if partial:
                                return SimpleNamespace(returncode=0, stdout="")
                            return SimpleNamespace(returncode=1, stdout=reply.stdout)
                        return reply
                    with patch.object(self, "_fake", side_effect=fault):
                        self.assertEqual(self._retire(), 2)
                    self.assertTrue(hit)
                    self.assertFalse(self._deletions())

    def test_unreadable_plan_or_subtree_never_qualifies(self):
        from unittest.mock import patch
        self._plan()
        with patch.object(Path, "read_text", autospec=True, side_effect=self._deny_plan_read()):
            self.assertEqual(self._retire(), 2)
        with patch.object(os, "scandir", side_effect=PermissionError("denied")):
            self.assertEqual(self._retire(), 2)
        self.assertFalse(self._deletions())

    def _deny_plan_read(self):
        read = Path.read_text
        def guarded(path, *args, **kwargs):
            if path.name == "PLAN.md":
                raise PermissionError("plan unreadable")
            return read(path, *args, **kwargs)
        return guarded

    def test_external_alias_on_retained_image_blocks_plan_and_retire(self):
        args = self._family_fixture()
        self.assertEqual(self.hw.cmd_plan_retire(args), 0)
        self.images.append({**self.images[0], "Repository": "another-project"})
        self.assertEqual(self._retire(), 2)
        self.list.unlink()
        self.assertEqual(self.hw.cmd_plan_retire(args), 2)
        self.assertFalse(self.list.exists())
        self.assertFalse(self._deletions())

    def test_last_tag_read_error_or_new_alias_blocks_removal(self):
        from unittest.mock import patch
        self._plan()
        original = self._fake
        for failed in (True, False):
            checks = []
            def change(command):
                reply = original(command)
                if ".RepoTags" in command[-1] and command[3] == self.images[3]["ID"]:
                    checks.append(command)
                    if len(checks) == 3:
                        if failed:
                            reply.returncode = 1
                        else:
                            reply.stdout += "\nforeign:alias"
                return reply
            with patch.object(self, "_fake", side_effect=change):
                self.assertEqual(self._retire(), 2)
            self.assertEqual(len(checks), 3)
            self.assertFalse(self._deletions())

    def test_alias_arriving_at_final_inventory_stops_batch(self):
        from unittest.mock import patch
        self._plan()
        original = self._fake
        scans = []
        def late_alias(command):
            if command[1] == "images":
                scans.append(command)
                if len(scans) == 2:
                    self.images.append({**self.images[1], "Repository": "foreign"})
            return original(command)
        with patch.object(self, "_fake", side_effect=late_alias):
            self.assertEqual(self._retire(), 2)
        self.assertEqual(len(scans), 2)
        self.assertFalse(self._deletions())

    def _family_fixture(self):
        from unittest.mock import patch
        for idx, row in enumerate(self.images):
            row["Repository"] = f"example-web-v{idx}" if idx else "example-web"
        members = {f'{r["Repository"]}:{r["Tag"]}': r["ID"] for r in self.images}
        self.manifest = {
            "format": "host-window-family-v1", "project": "example", "family": "web",
            "prefix": "example-web", "plans": [str(self.plans.resolve())], "toolchain": [],
            "pin_coverage": str(self.proof.resolve()),
            "pin_coverage_sha256": hashlib.sha256(self.proof.read_bytes()).hexdigest(),
            "members": members, "current": list(members)[0], "previous": list(members)[2],
        }
        args = self._planning()
        args.prefix = ["example-web"]
        args.family = "example/web"
        for mock in (patch.object(self.hw, "_operator_family_bytes",
                                  side_effect=lambda name: json.dumps(self.manifest).encode()),
                     patch.object(self.hw, "sh", side_effect=self._fake)):
            mock.start()
            self.addCleanup(mock.stop)
        return args

    def test_family_protects_older_rollback_and_newest_two(self):
        args = self._family_fixture()
        self.assertEqual(self.hw.cmd_plan_retire(args), 0)
        self.assertEqual(self.list.read_text().splitlines()[1:],
                         [self.images[3]["ID"] + " example-web-v3:orphan"])
        self.assertEqual(self._retire(), 0)
        self.assertEqual(len(self._deletions()), 1)

    def test_family_rejects_bad_operator_scope(self):
        args = self._family_fixture()
        for key, bad in (("project", "other"), ("family", "other"), ("prefix", "example-"),
                         ("current", self.manifest["previous"]), ("previous", "absent"),
                         ("pin_coverage_sha256", "0" * 64), ("pin_coverage", "/other"),
                         ("plans", []), ("members", dict(list(self.manifest["members"].items())[:-1]))):
            with self.subTest(key=key):
                original = self.manifest[key]
                self.manifest[key] = bad
                self.assertEqual(self.hw.cmd_plan_retire(args), 2)
                self.assertFalse(self.list.exists())
                self.manifest[key] = original

    def test_family_rechecks_inventory_and_operator_at_retire(self):
        args = self._family_fixture()
        self.assertEqual(self.hw.cmd_plan_retire(args), 0)
        original = self.images[0]["ID"]
        self.images[0]["ID"] = "sha256:" + "9" * 64
        self.assertEqual(self._retire(), 2)
        self.images[0]["ID"] = original
        self.manifest["previous"] = list(self.manifest["members"])[1]
        self.assertEqual(self._retire(), 2)
        self.assertFalse(self._deletions())

    def test_family_rejects_neighbor_even_with_matching_inventory(self):
        args = self._family_fixture()
        self.images[3]["Repository"] = "example-webmail"
        members = self.manifest["members"]
        members["example-webmail:orphan"] = members.pop("example-web-v3:orphan")
        self.assertEqual(self.hw.cmd_plan_retire(args), 2)
        self.assertFalse(self.list.exists())

    def test_family_refuses_moved_rollback_at_final_check(self):
        from unittest.mock import patch
        from argparse import Namespace
        args = self._family_fixture()
        self.assertEqual(self.hw.cmd_plan_retire(args), 0)
        def moved(ref):
            return "" if ref == self.manifest["previous"] else self._id(ref)
        with patch.object(self.hw, "image_id", side_effect=moved), patch.object(self.hw, "avail", return_value=100):
            self.assertEqual(self.hw.cmd_retire(Namespace(list=str(self.list))), 2)
        self.assertFalse(self._deletions())

    def test_family_without_operator_authority_fails_closed(self):
        args = self._planning()
        for name in ("../web", "example/web/other", "/tmp/owner", "example/web"):
            args.family = name
            from unittest.mock import patch
            with patch.object(self.hw, "FAMILY_ROOT", self.d):
                self.assertEqual(self.hw.cmd_plan_retire(args), 2)
        self.assertFalse(self.list.exists())


if __name__ == "__main__":
    unittest.main()
