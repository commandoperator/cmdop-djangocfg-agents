"""Source-only tests: fake published markers and image identities, real Git and signatures.

No Docker writes, network access, production keys, queue or host state.
"""
import datetime as dt
import hashlib
import json
import os
import shlex
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

TOOL = Path(__file__).with_name("host-window.py")
DIGEST = "sha256:" + "a" * 64


def stamp(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rel(version, char):
    return {"version": version, "identity": char * 64}


class FreshnessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.d = Path(self.temp.name)
        self.root = self.d / "source"
        (self.root / "@workflow").mkdir(parents=True)
        (self.root / "uv.lock").write_text('version = 1\n')
        (self.root / "@workflow/practice.lock").write_text('{"version":"3.6.66"}\n')
        (self.root / "build.sh").write_text('#!/bin/sh\ntrue\n')
        self.git("init", "-q")
        self.git("add", ".")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "fixture")
        self.commit = self.git("rev-parse", "HEAD").strip()
        self.key = self.d / "test.key"
        self.pub = self.d / "test.pub"
        subprocess.run(["/usr/bin/openssl", "genpkey", "-algorithm", "EC", "-pkeyopt",
                        "ec_paramgen_curve:P-256", "-out", str(self.key)], check=True, capture_output=True)
        subprocess.run(["/usr/bin/openssl", "pkey", "-in", str(self.key), "-pubout", "-out",
                        str(self.pub)], check=True, capture_output=True)
        self.marker = self.d / "marker.json"
        self.calls = self.d / "reader-calls"
        self.reader = self.d / "reader.py"
        self.reader.write_text(
            "import json,sys,time,datetime,pathlib\n"
            "root=pathlib.Path(__file__).parent\n"
            "calls=root/'reader-calls'\n"
            "n=int(calls.read_text()) if calls.exists() else 0\n"
            "calls.write_text(str(n+1))\n"
            "doc=json.loads((root/'marker.json').read_text())\n"
            "m=doc[min(n,len(doc)-1)]\n"
            "if m is None: sys.exit(1)\n"
            "t=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')\n"
            "m.setdefault('started_at',t);m.setdefault('observed_at',t)\n"
            "print(json.dumps(m))\n"
        )
        bin_dir = self.d / "bin"
        bin_dir.mkdir()
        self.docker = bin_dir / "docker"
        self.docker.write_text("#!/bin/sh\n[ \"$1 $2\" = 'image inspect' ] || exit 2\nprintf '%s\\n' " + DIGEST + "\n")
        self.docker.chmod(0o700)
        self.env = {**os.environ, "PATH": str(bin_dir) + ":" + os.environ["PATH"], "PYTHONDONTWRITEBYTECODE": "1"}
        self.cfg = self.d / "host.json"
        self.queue = self.d / "QUEUE.md"
        self.queue.write_text(f"1. hv: GRANTED {stamp(time.time())} source build\n")
        self.config = {
            "state_dir": str(self.d / "state"), "queue": str(self.queue),
            "floor": 0, "docker_fs": str(self.d), "data_fs": str(self.d),
            "release_freshness": {
                "required_projects": ["hv"], "public_key": str(self.pub), "public_key_sha256": sha(self.pub),
                "reader_argv": [sys.executable, str(self.reader)], "reader_files": {str(self.reader): sha(self.reader)}
            }
        }
        self.cfg.write_text(json.dumps(self.config))
        self.pins = {"django-cfg": rel("2.4.211", "b"), "practice": rel("3.6.66", "c")}
        self.new = {**self.pins, "django-cfg": rel("2.4.212", "d")}
        self.output = self.d / "writer-ran"
        self.phase = "build=" + "touch " + shlex.quote(str(self.output))
        self.review = {
            "schema": 1, "project": "hv", "source": str(self.root), "commit": self.commit,
            "python_dir": ".", "frontend_dir": "", "locks": {
                "uv.lock": sha(self.root / "uv.lock"),
                "@workflow/practice.lock": sha(self.root / "@workflow/practice.lock")
            }, "runner_files": {"build.sh": sha(self.root / "build.sh")},
            "phase_sha256": hashlib.sha256(json.dumps([self.phase.split("=", 1)], separators=(",", ":")).encode()).hexdigest(),
            "images": {k: {k + ":fixture": DIGEST} for k in ("runner", "current", "previous")},
            "pinned": self.pins, "issued_at": stamp(time.time()-5), "expires_at": stamp(time.time()+600),
            "build_only": True, "waiver": None, "write_images": [], "rollback": [],
            "reader_sha256": hashlib.sha256(json.dumps({
                "argv": self.config["release_freshness"]["reader_argv"],
                "files": self.config["release_freshness"]["reader_files"],
            }, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
        }
        self.review_file, self.sig = self.d / "review.json", self.d / "review.sig"

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args], text=True, stderr=subprocess.DEVNULL)

    def sign(self):
        self.review_file.write_text(json.dumps(self.review))
        subprocess.run(["/usr/bin/openssl", "dgst", "-sha256", "-sign", str(self.key),
                        "-out", str(self.sig), str(self.review_file)], check=True, capture_output=True)

    def markers(self, *versions):
        self.marker.write_text(json.dumps([None if v is None else {"schema": 1, "pinned": self.pins, "latest": v} for v in versions]))

    def run_window(self, *, signed=True, phase=None, name="out", expected=0, extra=()):
        argv = [sys.executable, str(TOOL), "--config", str(self.cfg), "run", "--project", "hv",
                "--planned-bytes", "1024", "--out", str(self.d / name), "--phase", phase or self.phase]
        if signed:
            argv.extend(["--release-review", str(self.review_file), "--release-signature", str(self.sig)])
        r = subprocess.run([*argv, *extra], env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, expected, r.stdout + r.stderr)
        receipt = json.loads((self.d / name / "receipt.json").read_text())
        self.assertFalse(list((self.d / "state/reservations").glob("*.json")))
        return receipt

    def prepare_rehearsal(self):
        runner = self.root / "probe.sh"
        runner.write_text("printf '%s\\n' \"$@\" > " + shlex.quote(str(self.output)) + "\n")
        plan = self.root / "plan.json"
        plan.write_text("{}")
        self.git("add", ".")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "-qm", "add rehearsal")
        self.review.pop("build_only")
        self.review.update(schema=2, commit=self.git("rev-parse", "HEAD").strip(),
                           scope={"kind": "isolated_rehearsal", "runner": runner.name,
                                  "plan": plan.name, "port": 9443},
                           runner_files={runner.name: sha(runner), plan.name: sha(plan)})
        self.phase = ("isolated_rehearsal=/bin/sh ./probe.sh --plan ./plan.json "
                      "--listen https://127.0.0.1:9443 --postgres-storage tmpfs --synthetic-requests 2")
        self.review["phase_sha256"] = hashlib.sha256(json.dumps(
            [self.phase.split("=", 1)], separators=(",", ":")).encode()).hexdigest()
        self.markers(self.pins)

    def test_rehearsal_exact_argv_and_single_use(self):
        self.prepare_rehearsal()
        self.sign()
        rec = self.run_window()
        self.assertEqual(self.output.read_text().splitlines(), shlex.split(self.phase.split("=", 1)[1])[2:])
        self.assertEqual(rec["freshness"]["scope"], self.review["scope"])
        self.assertEqual(rec["freshness"]["promotion"], "REVIEWED")
        self.assertEqual(self.calls.read_text(), "2")
        self.output.unlink()
        self.assertFalse(self.run_window(name="retry", expected=78)["phases"])
        self.assertFalse(self.output.exists())

    def test_rehearsal_refusals_before_any_phase(self):
        self.prepare_rehearsal()
        original = json.dumps(self.review)
        for case in ("runner", "plan", "phase", "expired", "image", "write", "rollback",
                     "unbound", "scope", "reader"):
            with self.subTest(case=case):
                self.review = json.loads(original)
                args = ()
                phase = self.phase
                if case in ("runner", "plan"):
                    self.review["runner_files"][self.review["scope"][case]] = "0" * 64
                elif case == "phase":
                    phase += " --extra"
                    self.review["phase_sha256"] = hashlib.sha256(json.dumps(
                        [phase.split("=", 1)], separators=(",", ":")).encode()).hexdigest()
                elif case == "expired":
                    self.review["expires_at"] = stamp(time.time()-1)
                elif case == "image":
                    self.review["images"]["runner"]["runner:fixture"] = "sha256:" + "f"*64
                elif case == "write":
                    self.review["write_images"] = ["extra:latest"]
                    args = ("--write-image", "extra:latest")
                elif case == "rollback":
                    self.review["rollback"] = ["runner:fixture=extra:backup"]
                    self.review["write_images"] = ["extra:backup"]
                    args = ("--rollback", self.review["rollback"][0])
                elif case == "unbound":
                    del self.review["runner_files"]["plan.json"]
                elif case == "scope":
                    self.review["scope"]["listen"] = "0.0.0.0"
                else:
                    self.markers(None)
                self.sign()
                rec = self.run_window(name=case, phase=phase, extra=args, expected=78)
                self.assertFalse(rec["phases"])
                self.assertFalse(self.output.exists())

    def prepare_retained(self, action="qualify-restart-readback"):
        self.prepare_rehearsal()
        scope = self.review["scope"]
        del scope["port"]
        scope.update(kind="retained_private_integration", action=action, network="fixture-net",
                     network_id="a"*64, volume="fixture-db", volume_created_at="2026-12-01T00:00:00Z")
        self.review["schema"] = 3
        trust = {k: scope[k] for k in ("network", "network_id", "volume", "volume_created_at")}
        trust.update(commit=self.review["commit"], runner_sha256=sha(self.root / "probe.sh"), plan_sha256=sha(self.root / "plan.json"))
        self.config["release_freshness"]["retained_integrations"] = {"hv": trust}
        self.cfg.write_text(json.dumps(self.config))
        network = {"Id": scope["network_id"], "Name": scope["network"], "Driver": "bridge",
                   "Scope": "local", "Internal": True}
        volume = {"Name": scope["volume"], "Driver": "local", "Scope": "local", "CreatedAt": scope["volume_created_at"], "Options": {}}
        self.docker.write_text("#!/bin/sh\ncase \"$1\" in\n"
                               "network) echo '" + json.dumps([network]) + "';;\n"
                               "volume) echo '" + json.dumps([volume]) + "';;\n"
                               "image) echo " + DIGEST + ";;\n*) exit 2;;\nesac\n")
        self.phase = ("retained_private_integration=/bin/sh ./probe.sh " + action
                      + " --plan ./plan.json --internal-network " + scope["network_id"]
                      + " --retain-volume fixture-db --synthetic-only --no-published-ports")
        self.review["phase_sha256"] = hashlib.sha256(json.dumps(
            [self.phase.split("=", 1)], separators=(",", ":")).encode()).hexdigest()
        self.sign()

    def prepare_production(self):
        self.prepare_retained()
        runner = self.root / "deploy.py"
        runner.write_text("import pathlib, sys\npathlib.Path(" + repr(str(self.output)) +
                          ").write_text('\\n'.join(sys.argv[1:]))\n")
        self.git("add", runner.name)
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "-qm", "add production controller")
        scope = self.review["scope"]
        scope.update(kind="private_production_receiver", runner=runner.name)
        self.review.update(schema=4, commit=self.git("rev-parse", "HEAD").strip())
        self.review["runner_files"] = {runner.name: sha(runner), "plan.json": sha(self.root / "plan.json")}
        config = self.config["release_freshness"]
        trust = config.pop("retained_integrations")["hv"]
        trust.update(commit=self.review["commit"], runner_sha256=sha(runner))
        config["production_receivers"] = {"hv": trust}
        self.cfg.write_text(json.dumps(self.config))

    def production_phase(self, action):
        self.review["scope"]["action"] = action
        self.phase = ("private_production_receiver=/usr/bin/python3 -I -B ./deploy.py " + action
                      + " --plan ./plan.json --internal-network " + self.review["scope"]["network_id"]
                      + " --retain-volume fixture-db --production --no-published-ports")
        self.review["phase_sha256"] = hashlib.sha256(json.dumps(
            [self.phase.split("=", 1)], separators=(",", ":")).encode()).hexdigest()
        self.sign()

    def test_private_web_rc_actions_and_refusals(self):
        self.prepare_production()
        scope = {"kind": "private_web_rc", "action": "provision-private", "runner": "deploy.py",
                 "plan": "plan.json", "port": 29562}
        self.review.update(schema=5, scope=scope)
        files = self.review["runner_files"]
        enrollment = {"source": str(self.root), "commit": self.review["commit"], "port": 29562,
                      "runner": "deploy.py", "runner_sha256": files["deploy.py"],
                      "plan": "plan.json", "plan_sha256": files["plan.json"]}
        self.config["release_freshness"]["private_web_rcs"] = {"hv": enrollment}
        self.cfg.write_text(json.dumps(self.config))
        for action in ("provision-private", "stop-private", "activate-receiver"):
            with self.subTest(action=action):
                scope["action"] = action
                argv = ["/usr/bin/python3", "-I", "-B", "./deploy.py", action, "--plan", "./plan.json",
                        "--listen", "127.0.0.1:29562", "--synthetic-only", "--no-public-router"]
                phase = ["private_web_rc", shlex.join(argv)]
                self.phase = "=".join(phase)
                self.review["phase_sha256"] = hashlib.sha256(json.dumps(
                    [phase], separators=(",", ":")).encode()).hexdigest()
                self.sign()
                if action == "activate-receiver":
                    self.assertFalse(self.run_window(name=action, expected=78)["phases"])
                else:
                    self.assertEqual(self.run_window(name=action)["freshness"]["promotion"], "REVIEWED")
                    self.assertEqual(self.output.read_text().splitlines(), argv[4:])
                    self.output.unlink()
                    self.assertFalse(self.run_window(name=action + "-used", expected=78)["phases"])
                    for field in ("port", "plan_sha256", "runner", "commit", "source"):
                        changed = {**enrollment, field: 29563 if field == "port" else "other"}
                        self.config["release_freshness"]["private_web_rcs"]["hv"] = changed
                        self.cfg.write_text(json.dumps(self.config))
                        rec = self.run_window(name=action + "-wrong-" + field, expected=78)
                        self.assertIn("differs from enrollment", rec["result"])
                    self.config["release_freshness"]["private_web_rcs"]["hv"] = enrollment
                    self.cfg.write_text(json.dumps(self.config))
                self.assertFalse(self.output.exists())

    def test_public_web_rc_actions(self):
        self.prepare_production()
        scope = {"kind": "public_web_rc", "action": "publish-web", "runner": "deploy.py",
                 "plan": "plan.json", "host": "rc.example.test"}
        self.review.update(schema=6, scope=scope)
        files = self.review["runner_files"]
        enrollment = {"source": str(self.root), "commit": self.review["commit"], "host": scope["host"],
                      "web_image": DIGEST, "runner": "deploy.py", "runner_sha256": files["deploy.py"],
                      "plan": "plan.json", "plan_sha256": files["plan.json"]}
        self.config["release_freshness"]["public_web_rcs"] = {"hv": enrollment}
        self.cfg.write_text(json.dumps(self.config))
        for action, host, ok in [("publish-web", "rc.example.test", True),
                                 ("restore-private", "rc.example.test", True),
                                 ("publish-web", "other.example.test", False),
                                 ("publish-web", "*.example.test", False),
                                 ("provision-private", "rc.example.test", False)]:
            scope.update(action=action, host=host)
            argv = ["/usr/bin/python3", "-I", "-B", "./deploy.py", action, "--plan", "./plan.json", "--host", host]
            phase = ["public_web_rc", shlex.join(argv)]
            self.phase = "=".join(phase)
            self.review["phase_sha256"] = hashlib.sha256(json.dumps(
                [phase], separators=(",", ":")).encode()).hexdigest()
            self.sign()
            rec = self.run_window(name=action + "-" + host, expected=0 if ok else 78)
            if ok:
                self.assertEqual(self.output.read_text().splitlines(), argv[4:])
                self.output.unlink()
            else:
                self.assertFalse(rec["phases"])
                self.assertFalse(self.output.exists())

    def test_production_actions_and_reuse(self):
        self.prepare_production()
        for action in ("provision-readback", "activate-receiver", "disable-binding"):
            with self.subTest(action=action):
                self.production_phase(action)
                self.assertEqual(self.run_window(name=action)["freshness"]["promotion"], "REVIEWED")
                self.assertEqual(self.output.read_text().splitlines(), shlex.split(self.phase.split("=", 1)[1])[4:])
                self.output.unlink()
                self.assertFalse(self.run_window(name=action + "-retry", expected=78)["phases"])
                self.assertFalse(self.output.exists())

    def test_production_rejects_wrong_action_or_integration_enrollment(self):
        self.prepare_production()
        self.production_phase("qualify-restart-readback")
        self.assertFalse(self.run_window(name="wrong-action", expected=78)["phases"])
        self.production_phase("activate-receiver")
        cfg = self.config["release_freshness"]
        cfg["retained_integrations"] = cfg["production_receivers"]
        self.cfg.write_text(json.dumps(self.config))
        self.assertFalse(self.run_window(name="shared-resources", expected=78)["phases"])
        del cfg["production_receivers"]
        self.cfg.write_text(json.dumps(self.config))
        self.assertFalse(self.run_window(name="integration-only", expected=78)["phases"])
        self.assertFalse(self.output.exists())

    def test_retained_restart_readback_command(self):
        self.prepare_retained()
        rec = self.run_window()
        self.assertEqual(self.output.read_text().splitlines(), shlex.split(self.phase.split("=", 1)[1])[2:])
        self.assertEqual(rec["freshness"]["promotion"], "REVIEWED")
        self.assertEqual(self.calls.read_text(), "2")

    def test_retained_disable_binding_command(self):
        self.prepare_retained("disable-binding")
        self.assertEqual(self.run_window()["freshness"]["promotion"], "REVIEWED")
        self.assertIn("disable-binding", self.output.read_text().splitlines())

    def test_retained_refusals(self):
        self.prepare_retained()
        docker = self.docker.read_text()
        signed = json.dumps(self.review)
        config = json.dumps(self.config)
        for case in ("network", "identity", "mount", "enrollment", "action", "resource",
                     "controller", "plan", "write", "image", "freshness", "phase"):
            with self.subTest(case=case):
                self.review = json.loads(signed)
                self.config = json.loads(config)
                phase = self.phase
                self.markers(self.pins)
                self.docker.write_text(docker)
                if case == "network":
                    self.docker.write_text(docker.replace('"Internal": true', '"Internal": false'))
                elif case == "identity":
                    self.docker.write_text(docker.replace('"Id": "' + "a"*64, '"Id": "' + "b"*64))
                elif case == "mount":
                    self.docker.write_text(docker.replace('"Options": {}', '"Options": {"type":"nfs"}'))
                elif case == "enrollment":
                    del self.config["release_freshness"]["retained_integrations"]
                elif case == "action":
                    self.review["scope"]["action"] = "remove-volume"
                elif case == "resource":
                    self.review["scope"]["volume"] = "other-db"
                elif case in ("controller", "plan"):
                    field = "runner" if case == "controller" else "plan"
                    self.review["runner_files"][self.review["scope"][field]] = "3"*64
                elif case == "write":
                    self.review["write_images"] = ["new:tag"]
                elif case == "image":
                    self.review["images"]["runner"]["runner:fixture"] = "sha256:" + "4"*64
                elif case == "freshness":
                    self.markers(None)
                else:
                    phase += " --publish"
                self.cfg.write_text(json.dumps(self.config))
                self.sign()
                self.assertFalse(self.run_window(phase=phase, name=case, expected=78)["phases"])
                self.assertFalse(self.output.exists())

    def test_equal_before_and_after(self):
        self.sign()
        self.markers(self.pins, self.pins)
        rec = self.run_window()
        self.assertTrue(self.output.exists())
        self.assertEqual(rec["freshness"]["before"]["decision"], "EQUAL")
        self.assertEqual(rec["freshness"]["promotion"], "REVIEWED")
        self.assertEqual(rec["artifact_result"], "OK")
        self.assertEqual(self.calls.read_text(), "2")

    def test_new_release_without_waiver_never_starts_writer(self):
        self.sign()
        self.markers(self.new)
        rec = self.run_window(expected=78)
        self.assertFalse(self.output.exists())
        self.assertFalse(rec["phases"])
        self.assertEqual(rec["freshness"]["before"]["marker"]["latest"], self.new)
        self.assertEqual(rec["freshness"]["promotion"], "HOLD")

    def test_signed_unrelated_delta_single_use(self):
        self.review["waiver"] = {"impact": "unrelated", "reason": "reviewed unused component", "latest": self.new}
        self.sign()
        self.markers(self.new)
        rec = self.run_window()
        self.assertEqual(rec["freshness"]["before"]["decision"], "REVIEWED_UNRELATED")
        self.output.unlink()
        rec = self.run_window(name="retry", expected=78)
        self.assertFalse(self.output.exists())
        self.assertIn("already consumed", rec["result"])

    def test_waiver_cannot_admit_applicable_or_new_unreviewed_release(self):
        self.review["waiver"] = {"impact": "security", "reason": "affected", "latest": self.new}
        self.sign()
        self.markers(self.new)
        self.assertFalse(self.run_window(expected=78)["phases"])
        self.review["waiver"]["impact"] = "unrelated"
        self.sign()
        self.markers({**self.new, "practice": rel("3.6.67", "e")})
        self.assertFalse(self.run_window(name="again", expected=78)["phases"])
        self.assertFalse(self.output.exists())

    def test_publication_during_run_holds_promotion_retains_artifact(self):
        self.sign()
        self.markers(self.pins, self.new)
        rec = self.run_window(expected=78)
        self.assertTrue(self.output.exists())
        self.assertEqual(rec["artifact_result"], "OK")
        self.assertEqual(rec["phases"][0]["rc"], 0)
        self.assertEqual(rec["freshness"]["after"]["marker"]["latest"], self.new)
        self.assertEqual(rec["freshness"]["promotion"], "HOLD")

    def test_reader_offline_before_or_after(self):
        self.sign()
        self.markers(None)
        self.assertFalse(self.run_window(expected=78)["phases"])
        self.assertFalse(self.output.exists())
        self.calls.unlink()
        self.markers(self.pins, None)
        rec = self.run_window(name="after", expected=78)
        self.assertTrue(self.output.exists())
        self.assertEqual(rec["artifact_result"], "OK")

    def test_stale_future_and_expired_inputs(self):
        self.sign()
        for name, t in (("stale", time.time()-100), ("future", time.time()+100)):
            m = {"schema": 1, "pinned": self.pins, "latest": self.pins,
                 "started_at": stamp(t), "observed_at": stamp(t)}
            self.marker.write_text(json.dumps([m]))
            self.assertFalse(self.run_window(name=name, expected=78)["phases"])
        self.review["expires_at"] = stamp(time.time()-1)
        self.sign()
        self.markers(self.pins)
        self.assertFalse(self.run_window(name="expired", expected=78)["phases"])
        self.assertFalse(self.output.exists())

    def test_source_runner_or_lock_drift_refuses(self):
        self.sign()
        self.markers(self.pins)
        (self.root / "uv.lock").write_text("drift\n")
        self.assertFalse(self.run_window(expected=78)["phases"])
        self.git("checkout", "--", "uv.lock")
        self.review["runner_files"]["build.sh"] = "f"*64
        self.sign()
        self.assertFalse(self.run_window(name="runner", expected=78)["phases"])
        self.review["runner_files"]["build.sh"] = sha(self.root / "build.sh")
        self.review["images"]["runner"]["runner:fixture"] = "sha256:"+"f"*64
        self.sign()
        self.assertFalse(self.run_window(name="image", expected=78)["phases"])
        self.assertFalse(self.output.exists())

    def test_signature_phase_and_required_policy_refuse(self):
        self.markers(self.pins)
        self.assertFalse(self.run_window(signed=False, expected=78)["phases"])
        self.sign()
        self.review_file.write_text(self.review_file.read_text()+"\n")
        self.assertFalse(self.run_window(name="tampered", expected=78)["phases"])
        self.sign()
        self.assertFalse(self.run_window(name="phase", phase="build=true", expected=78)["phases"])
        self.assertFalse(self.output.exists())

    def test_unsigned_extra_image_claim_or_rollback_and_reader_drift_refuse(self):
        self.sign()
        self.markers(self.pins)
        self.assertFalse(self.run_window(expected=78, extra=("--write-image", "unreviewed:latest"))["phases"])
        self.assertFalse(self.run_window(name="rollback", expected=78, extra=("--rollback", "runner:fixture=extra:backup"))["phases"])
        self.config["release_freshness"]["reader_files"][str(self.reader)] = "a"*64
        self.cfg.write_text(json.dumps(self.config))
        self.assertFalse(self.run_window(name="reader", expected=78)["phases"])
        self.assertFalse(self.output.exists())

    def test_new_release_after_rollback_tag_preflight_stops_first_phase(self):
        self.review["rollback"] = ["runner:fixture=extra:backup"]
        self.review["write_images"] = ["docker.io/library/extra:backup", "docker.io/library/runner:fixture"]
        self.sign()
        self.markers(self.pins, self.new)
        rec = self.run_window(expected=78, extra=("--rollback", "runner:fixture=extra:backup"))
        self.assertFalse(self.output.exists())
        self.assertFalse(rec["phases"])
        self.assertEqual(rec["freshness"]["before_writer"]["marker"]["latest"], self.new)
        self.assertEqual(rec["freshness"]["promotion"], "HOLD")

    def test_identity_change_without_version_and_regression_refuse(self):
        self.sign()
        for name, newer in (("changed", rel("2.4.211","e")), ("older", rel("2.4.210","e"))):
            self.markers({**self.pins,"django-cfg":newer})
            self.assertFalse(self.run_window(name=name, expected=78)["phases"])
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
