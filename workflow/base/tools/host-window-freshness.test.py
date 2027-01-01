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

    # --- schema 7: a project's production Web on its exact deployment plan ---------------------------------

    def prepare_production_web(self, extra=(), *, chat=False):
        """Enrolled production Web with a stateful fake Docker (state.json) and a fixture controller.
        Callable again inside one test: it resets plan, enrollment, secrets, recovery record and Docker state."""
        if not getattr(self, "_pw_ready", False):
            self.prepare_production()
            self._pw_ready = True
        (self.d / "effect.json").unlink(missing_ok=True)
        self.output.unlink(missing_ok=True)
        ids = {r: "sha256:" + c * 64 for r, c in (("web", "b"), ("django", "c"), ("postgres", "d"), ("cache", "e"), *extra)}
        nets = {r: {"name": f"pw-{r}-v1", "id": c * 64} for r, c in (("backend", "1"), ("egress", "2"), ("preview", "3"))}
        self.secrets = self.d / "secrets"
        self.secrets.mkdir(mode=0o700, exist_ok=True)
        self.secrets.chmod(0o700)
        for name in ("google_oauth", "smtp"):
            p = self.secrets / name
            p.write_text("x")
            p.chmod(0o600)
        self.recovery = self.d / "recovery.json"
        self.recovery.write_text(json.dumps({"result": "PASS", "project": "pw", "images": ids,
                                             "volume_created_at": "2026-12-12T16:58:35+01:00"}))
        self.base_plan = {"images": ids, "networks": {r: n["id"] for r, n in nets.items()},
                          "volume_created_at": "2026-12-12T16:58:35+01:00", "secret_dir": str(self.secrets),
                          "secret_files": ["google_oauth", "smtp"]}
        if chat:
            nets["chat"] = {"name": "pw-chat-v1", "id": "4" * 64}
            self.base_plan["chat"] = {"enabled": True, "network_id": nets["chat"]["id"]}
        # The fixture controller records its argv and applies an optional side effect from effect.json.
        runner = self.root / "deploy.py"
        runner.write_text(
            "import json, pathlib, sys\n"
            f"pathlib.Path({str(self.output)!r}).write_text('\\n'.join(sys.argv[1:]))\n"
            f"e = pathlib.Path({str(self.d / 'effect.json')!r})\n"
            "if e.exists():\n"
            "    effect = json.loads(e.read_text())\n"
            f"    s = pathlib.Path({str(self.d / 'state.json')!r}); state = json.loads(s.read_text())\n"
            "    state['containers'].update(effect.get('containers', {}))\n"
            "    s.write_text(json.dumps(state)); sys.exit(effect.get('rc', 0))\n")
        (self.root / "plan.json").write_text(json.dumps(self.base_plan))
        self.git("add", ".")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-q", "--allow-empty", "-m", "production web")
        commit = self.git("rev-parse", "HEAD").strip()
        self.review.update(schema=7, commit=commit,
                           scope={"kind": "production_web", "action": "provision-private", "runner": "deploy.py",
                                  "plan": "plan.json", "host": "crm.example.test"},
                           runner_files={"deploy.py": sha(runner), "plan.json": sha(self.root / "plan.json")})
        self.review["images"]["current"] = {f"pw-{r}:fixture": i for r, i in ids.items()}
        self.enrollment = {"source": str(self.root), "commit": commit, "runner": "deploy.py",
                           "runner_sha256": sha(runner), "plan": "plan.json", "plan_sha256": sha(self.root / "plan.json"),
                           "publish": None, "host": "crm.example.test", "port": 29563, "images": ids,
                           "networks": nets, "volume": "pw-pgdata-v1",
                           "volume_created_at": "2026-12-12T16:58:35+01:00", "secret_dir": str(self.secrets)}
        cfg = self.config["release_freshness"]
        cfg.pop("production_receivers", None)
        cfg["production_webs"] = {"hv": self.enrollment}
        self.cfg.write_text(json.dumps(self.config))

        def container(cid, role, roles):
            return {"Id": cid, "Image": ids[role],
                    "NetworkSettings": {"Networks": {nets[r]["name"]: {"NetworkID": nets[r]["id"]} for r in roles}}}
        self.state = {
            "images": {**{f"{k}:fixture": DIGEST for k in ("runner", "previous")},
                       **{f"pw-{r}:fixture": i for r, i in ids.items()}},
            "networks": {n["name"]: {"Name": n["name"], "Id": n["id"], "Driver": "bridge", "Scope": "local",
                                     "Internal": r in ("backend", "chat")} for r, n in nets.items()},
            "volumes": {"pw-pgdata-v1": {"Name": "pw-pgdata-v1", "Driver": "local", "Scope": "local",
                                         "CreatedAt": "2026-12-12T16:58:35+01:00", "Options": None}},
            "volume_users": {"pw-pgdata-v1": ["p" * 64]},
            "containers": {"p" * 64: container("p" * 64, "postgres", ["backend"]),
                           "k" * 64: container("k" * 64, "cache", ["backend"]),
                           "j" * 64: container("j" * 64, "django", ["backend", "egress"]),
                           "w" * 64: container("w" * 64, "web", ["backend", "preview"])},
        }
        self.container = container
        self.nets = nets
        self.write_state()
        self.docker.write_text(f"#!{sys.executable}\n" + r'''
import json, sys
state = json.load(open(%r))
a = sys.argv[1:]
def out(x): print(json.dumps(x)); sys.exit(0)
if a[:2] == ["image", "inspect"]:
    ref = a[-1]
    if ref in state["images"]: print(state["images"][ref]); sys.exit(0)
    sys.exit(1)
if a[:2] == ["network", "inspect"]:
    n = state["networks"].get(a[2])
    if n is None: sys.exit(1)
    n = dict(n, Containers={c["Id"]: {} for c in state["containers"].values()
                            if any(v["NetworkID"] == n["Id"] for v in c["NetworkSettings"]["Networks"].values())})
    out([n])
if a[:2] == ["volume", "inspect"]:
    v = state["volumes"].get(a[2])
    if v is None: sys.exit(1)
    out([v])
if a[:2] == ["container", "inspect"]:
    c = state["containers"].get(a[2])
    if c is None: sys.exit(1)
    out([c])
if a[:1] == ["ps"]:
    vol = a[a.index("--filter") + 1].split("=", 1)[1]
    print("\n".join(state["volume_users"].get(vol, []))); sys.exit(0)
sys.exit(2)
''' % str(self.d / "state.json"))
        self.docker.chmod(0o700)

    def write_state(self):
        (self.d / "state.json").write_text(json.dumps(self.state))

    def web_phase(self, action, host="crm.example.test"):
        self.review["scope"].update(action=action, host=host)
        argv = ["/usr/bin/python3", "-I", "-B", "./deploy.py", action, "--plan", "./plan.json", "--host", host]
        phase = ["production_web", shlex.join(argv)]
        self.phase = "=".join(phase)
        self.review["phase_sha256"] = hashlib.sha256(json.dumps([phase], separators=(",", ":")).encode()).hexdigest()
        self.sign()
        return argv

    def bind_publish_plan(self, **changes):
        plan = {**self.base_plan, "recovery_file": str(self.recovery), "recovery_sha256": sha(self.recovery), **changes}
        (self.root / "plan.json").write_text(json.dumps(plan))
        self.git("add", "plan.json")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "bind recovery")
        commit = self.git("rev-parse", "HEAD").strip()
        self.review["commit"] = commit
        self.review["runner_files"]["plan.json"] = sha(self.root / "plan.json")
        self.enrollment["publish"] = {"commit": commit, "plan_sha256": sha(self.root / "plan.json")}
        self.cfg.write_text(json.dumps(self.config))

    def enroll(self, **changes):
        self.config["release_freshness"]["production_webs"]["hv"] = {**self.enrollment, **changes}
        self.cfg.write_text(json.dumps(self.config))

    def test_production_web_private_actions_exact_argv_and_single_use(self):
        self.prepare_production_web()
        for action in ("provision-private", "unpublish-web"):
            with self.subTest(action=action):
                argv = self.web_phase(action)
                rec = self.run_window(name=action)
                self.assertEqual(rec["freshness"]["promotion"], "REVIEWED", rec["result"])
                self.assertEqual(self.output.read_text().splitlines(), argv[4:])
                self.output.unlink()
                self.assertFalse(self.run_window(name=action + "-used", expected=78)["phases"])

    def test_production_web_refuses_unknown_action_and_wrong_host(self):
        self.prepare_production_web()
        for action, host in (("stop-private", "crm.example.test"), ("provision-private", "other.example.test"),
                             ("publish-web", "*.example.test")):
            with self.subTest(action=action, host=host):
                self.web_phase(action, host)
                self.assertFalse(self.run_window(name=action + host, expected=78)["phases"])
        self.assertFalse(self.output.exists())

    def test_production_web_refuses_wrong_commit_runner_or_plan_sha(self):
        self.prepare_production_web()
        self.web_phase("provision-private")
        for field, value in (("commit", "f" * 40), ("runner_sha256", "0" * 64), ("plan_sha256", "0" * 64),
                             ("source", "/elsewhere"), ("runner", "other.py")):
            with self.subTest(field=field):
                self.enroll(**{field: value})
                rec = self.run_window(name="wrong-" + field, expected=78)
                self.assertFalse(rec["phases"])
                self.assertIn("FRESHNESS_HOLD", rec["result"])
        self.enroll()
        self.config["release_freshness"].pop("production_webs")
        self.cfg.write_text(json.dumps(self.config))
        self.assertIn("not enrolled", self.run_window(name="not-enrolled", expected=78)["result"])
        self.assertFalse(self.output.exists())

    def test_production_web_refuses_foreign_volume_consumer_and_resource_drift(self):
        self.prepare_production_web()
        self.web_phase("provision-private")
        self.state["containers"]["x" * 64] = {"Id": "x" * 64, "Image": DIGEST,
                                              "NetworkSettings": {"Networks": {"other": {"NetworkID": "9" * 64}}}}
        self.state["volume_users"]["pw-pgdata-v1"].append("x" * 64)
        self.write_state()
        self.assertIn("foreign consumer", self.run_window(name="foreign", expected=78)["result"])
        self.prepare_production_web()
        self.web_phase("provision-private")
        self.state["volumes"]["pw-pgdata-v1"]["CreatedAt"] = "2026-12-13T00:00:00Z"
        self.write_state()
        self.assertIn("volume differs", self.run_window(name="volume", expected=78)["result"])
        self.prepare_production_web()
        self.web_phase("provision-private")
        self.state["networks"]["pw-egress-v1"]["Id"] = "9" * 64
        self.write_state()
        self.assertIn("egress network differs", self.run_window(name="network", expected=78)["result"])
        self.assertFalse(self.output.exists())

    def test_production_web_refuses_missing_or_wrong_mode_secret(self):
        for case in ("missing", "mode", "empty", "folder"):
            with self.subTest(case=case):
                self.prepare_production_web()
                self.web_phase("provision-private")
                p = self.secrets / "smtp"
                if case == "missing":
                    p.unlink()
                elif case == "mode":
                    p.chmod(0o644)
                elif case == "empty":
                    p.write_text("")
                else:
                    self.secrets.chmod(0o755)
                rec = self.run_window(name="secret-" + case, expected=78)
                self.assertFalse(rec["phases"])
                self.assertIn("secret", rec["result"])
                self.assertFalse(self.output.exists())

    def test_production_web_publish_needs_matching_recovery_record(self):
        self.prepare_production_web()
        self.web_phase("publish-web")
        self.assertIn("no recovery-bound plan", self.run_window(name="unbound", expected=78)["result"])
        self.bind_publish_plan()
        self.web_phase("publish-web")
        self.recovery.write_text(json.dumps({"result": "FAIL"}))
        self.assertIn("SHA-256 changed", self.run_window(name="changed-record", expected=78)["result"])
        for record in ({"result": "FAIL"}, {"result": "PASS", "project": "pw", "images": {},
                                             "volume_created_at": "2026-12-12T16:58:35+01:00"}):
            with self.subTest(record=record):
                self.prepare_production_web()
                self.recovery.write_text(json.dumps(record))
                self.bind_publish_plan()
                self.web_phase("publish-web")
                self.assertIn("recovery record does not pass", self.run_window(name="bad-record", expected=78)["result"])
        self.prepare_production_web()
        self.web_phase("provision-private")
        self.bind_publish_plan()
        self.enroll(plan_sha256=self.enrollment["publish"]["plan_sha256"], commit=self.enrollment["publish"]["commit"])
        self.web_phase("provision-private")
        self.assertIn("for publish-web only", self.run_window(name="recovery-on-provision", expected=78)["result"])
        self.assertFalse(self.output.exists())

    def test_production_web_publish_ok_and_backend_must_not_change(self):
        self.prepare_production_web()
        self.bind_publish_plan()
        argv = self.web_phase("publish-web")
        rec = self.run_window(name="publish")
        self.assertEqual(rec["freshness"]["promotion"], "REVIEWED", rec["result"])
        self.assertTrue(rec["phases"][0]["backend_unchanged"])
        self.assertEqual(self.output.read_text().splitlines(), argv[4:])
        self.output.unlink()
        # The controller replaces the Django container during the publish: held, not reviewed.
        self.prepare_production_web()
        self.bind_publish_plan()
        self.web_phase("publish-web")
        django = self.container("n" * 64, "django", ["backend", "egress"])
        (self.d / "effect.json").write_text(json.dumps({"containers": {"j" * 64: {**django, "Id": "n" * 64}}}))
        rec = self.run_window(name="backend-changed", expected=78)
        self.assertEqual(rec["result"], "PRODUCTION_WEB_BACKEND_CHANGED in production_web")
        self.assertFalse(rec["phases"][0]["backend_unchanged"])
        self.assertEqual(rec["freshness"]["promotion"], "HOLD")

    def test_production_web_chat_network(self):
        for action in ("provision-private", "publish-web", "unpublish-web"):
            with self.subTest(action=action):
                self.prepare_production_web(chat=True)
                if action == "publish-web":
                    self.bind_publish_plan()
                argv = self.web_phase(action)
                rec = self.run_window(name="chat-" + action)
                self.assertEqual(rec["freshness"]["promotion"], "REVIEWED", rec["result"])
                self.assertEqual(self.output.read_text().splitlines(), argv[4:])

    def test_production_web_chat_binding(self):
        for name, enrolled, chat in (
            ("absent", True, {"enabled": False}),
            ("mismatch", True, {"enabled": True, "network_id": "5" * 64}),
            ("enabled-without-id", False, {"enabled": True}),
            ("enabled-as-number", False, {"enabled": 1}),
            ("not-an-object", False, []),
            ("disabled-with-id", False, {"enabled": False, "network_id": "4" * 64}),
            ("unenrolled", False, {"enabled": True, "network_id": "4" * 64}),
        ):
            with self.subTest(case=name):
                self.prepare_production_web(chat=enrolled)
                self.bind_publish_plan(chat=chat)
                self.web_phase("publish-web")
                rec = self.run_window(name="chat-" + name, expected=78)
                self.assertIn("chat network differs from enrollment", rec["result"])
                self.assertFalse(rec["phases"])
                self.assertFalse(self.output.exists())

    def test_production_web_chat_resources(self):
        self.prepare_production_web(chat=True)
        self.web_phase("provision-private")
        for key, value in (("Internal", False), ("Id", "5" * 64), ("Scope", "global"), ("Driver", "overlay")):
            with self.subTest(field=key):
                network = self.state["networks"][self.nets["chat"]["name"]]
                old, network[key] = network[key], value
                self.write_state()
                rec = self.run_window(name="chat-" + key, expected=78)
                self.assertIn("chat network differs", rec["result"])
                self.assertFalse(rec["phases"])
                network[key] = old
        self.write_state()
        self.enroll(networks={**self.nets, "chat": self.nets["backend"]})
        rec = self.run_window(name="chat-duplicate", expected=78)
        self.assertIn("invalid production Web enrollment", rec["result"])
        self.assertFalse(rec["phases"])
        self.assertFalse(self.output.exists())

    def test_production_web_chat_private_restore(self):
        for extra, expected in (([], 1), (["egress"], 78)):
            with self.subTest(extra=extra):
                self.prepare_production_web(chat=True)
                self.bind_publish_plan()
                self.web_phase("publish-web")
                web = self.container("w" * 64, "web", ["backend", "preview", "chat", *extra])
                (self.d / "effect.json").write_text(json.dumps({"rc": 1, "containers": {"w" * 64: web}}))
                rec = self.run_window(name=f"chat-restore-{expected}", expected=expected)
                self.assertEqual(rec["phases"][0]["web_private_restored"], not extra)
                if extra:
                    self.assertIn("PRODUCTION_WEB_NOT_RESTORED", rec["result"])

    def test_production_web_optional_guest_image(self):
        meet = (("meet", "f"),)
        for action in ("provision-private", "publish-web"):
            with self.subTest(action=action):
                self.prepare_production_web(meet)
                if action == "publish-web":
                    self.bind_publish_plan()
                self.web_phase(action)
                rec = self.run_window(name="meet-" + action)
                self.assertEqual(rec["freshness"]["promotion"], "REVIEWED", rec["result"])
        # A fifth name nobody knows, a required one missing, or an ID shared with another image: not enrolled.
        for name, extra, drop in (("unknown", (("proxy", "f"),), None), ("missing", meet, "cache"),
                                  ("shared", (("meet", "b"),), None)):
            with self.subTest(case=name):
                self.prepare_production_web(extra)
                self.enrollment["images"] = {r: i for r, i in self.enrollment["images"].items() if r != drop}
                self.enroll()
                self.web_phase("provision-private")
                rec = self.run_window(name="images-" + name, expected=78)
                self.assertIn("invalid production Web enrollment", rec["result"])
                self.assertFalse(rec["phases"])
        # Enrolled with it, and the plan, the signed images or the recovery record does not know it.
        for name in ("plan", "signed", "recovery"):
            with self.subTest(without=name):
                self.prepare_production_web(meet)
                four = {r: i for r, i in self.base_plan["images"].items() if r != "meet"}
                if name == "recovery":
                    self.recovery.write_text(json.dumps({"result": "PASS", "project": "pw", "images": four,
                                                         "volume_created_at": "2026-12-12T16:58:35+01:00"}))
                if name == "signed":
                    del self.review["images"]["current"]["pw-meet:fixture"]
                self.bind_publish_plan(**({"images": four} if name == "plan" else {}))
                self.web_phase("publish-web")
                rec = self.run_window(name="without-" + name, expected=78)
                self.assertIn({"plan": "plan differs", "signed": "not all in the signed",
                               "recovery": "recovery record does not pass"}[name], rec["result"])
                self.assertFalse(rec["phases"])

    def test_production_web_guest_image_never_on_the_backend(self):
        meet = (("meet", "f"),)
        # On a network of its own it is no part of the backend, also when the publish starts it.
        self.prepare_production_web(meet)
        self.bind_publish_plan()
        self.web_phase("publish-web")
        guest = self.container("m" * 64, "meet", [])
        guest["NetworkSettings"]["Networks"]["guests"] = {"NetworkID": "8" * 64}
        (self.d / "effect.json").write_text(json.dumps({"containers": {"m" * 64: guest}}))
        rec = self.run_window(name="guest-apart")
        self.assertEqual(rec["freshness"]["promotion"], "REVIEWED", rec["result"])
        self.output.unlink()
        # There before the writer: refused, nothing runs.
        self.prepare_production_web(meet)
        self.bind_publish_plan()
        self.web_phase("publish-web")
        self.state["containers"]["m" * 64] = self.container("m" * 64, "meet", ["backend"])
        self.write_state()
        rec = self.run_window(name="guest-before", expected=78)
        self.assertIn("meet image is on the backend network", rec["result"])
        self.assertFalse(rec["phases"])
        self.assertFalse(self.output.exists())
        # Put there by the writer: held.
        self.prepare_production_web(meet)
        self.bind_publish_plan()
        self.web_phase("publish-web")
        (self.d / "effect.json").write_text(json.dumps(
            {"containers": {"m" * 64: self.container("m" * 64, "meet", ["backend"])}}))
        rec = self.run_window(name="guest-after", expected=78)
        self.assertEqual(rec["result"], "PRODUCTION_WEB_BACKEND_CHANGED in production_web")
        self.assertIn("meet image is on the backend network", rec["phases"][0]["readback_error"])
        self.assertEqual(rec["freshness"]["promotion"], "HOLD")

    def test_production_web_failed_publish_requires_private_restore(self):
        self.prepare_production_web()
        self.bind_publish_plan()
        self.web_phase("publish-web")
        # Failed publish that restored the private Web itself: the controller's failure, reported as such.
        (self.d / "effect.json").write_text(json.dumps({"rc": 1}))
        rec = self.run_window(name="failed-restored", expected=1)
        self.assertTrue(rec["phases"][0]["web_private_restored"])
        self.assertEqual(rec["result"], "FAILED phase production_web rc=1")
        # Failed publish that left the Web on a public network: a hold the operator must see.
        self.prepare_production_web()
        self.bind_publish_plan()
        self.web_phase("publish-web")
        web = self.container("w" * 64, "web", ["backend"])
        web["NetworkSettings"]["Networks"]["edge"] = {"NetworkID": "e" * 64}
        (self.d / "effect.json").write_text(json.dumps({"rc": 1, "containers": {"w" * 64: web}}))
        rec = self.run_window(name="failed-public", expected=78)
        self.assertFalse(rec["phases"][0]["web_private_restored"])
        self.assertEqual(rec["result"], "PRODUCTION_WEB_NOT_RESTORED in production_web rc=1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
