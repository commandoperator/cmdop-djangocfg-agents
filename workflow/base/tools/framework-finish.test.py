"""framework-finish: offline-only codegen, ordered phases, runtime MATCH required, one receipt."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

spec = importlib.util.spec_from_file_location('framework_finish', Path(__file__).with_name('framework-finish.py'))
f = importlib.util.module_from_spec(spec); spec.loader.exec_module(f)


class StepsTests(unittest.TestCase):
    def test_codegen_must_be_offline_docker_run(self):
        ok = {'codegen': [{'name': 'api', 'command': ['docker', 'run', '--rm', '--network', 'none', 'img', 'gen']}]}
        self.assertEqual(f.steps(ok)[0][0][1], 'api')
        self.assertEqual(f.steps({'codegen': [{'name': 'x', 'command': ['docker', 'run', '--network=none', 'i']}]})[0][0][1], 'x')
        for bad in (['pnpm', 'gen'], ['docker', 'run', 'img', 'gen'], ['docker', 'run', '--network', 'host', 'img']):
            with self.assertRaisesRegex(ValueError, 'offline'):
                f.steps({'codegen': [{'name': 'api', 'command': bad}]})

    def test_schema(self):
        for doc in ({'other': []}, {'gates': [{'name': 'a b', 'command': ['x']}]}, {'gates': [{'name': 'a', 'command': 'make check'}]},
                    {'gates': [{'name': 'a', 'command': ['x'], 'timeout': 0}]}, {'gates': [{'name': 'a', 'command': ['x']}, {'name': 'a', 'command': ['y']}]},
                    {'images': 'x'}):
            with self.assertRaises(ValueError):
                f.steps(doc)


class FrontendSelectionTests(unittest.TestCase):
    def test_top_level_update_passes_one_selected_fe_dir_to_every_recursive_phase(self):
        template = (Path(__file__).resolve().parent.parent /
                    "custom-template" / "Makefile.practice").read_text()
        marker = "update: practice-update"
        begin = template.index(marker)
        end = template.index("\nupdate-locks:", begin)
        recipe = template[begin:end]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            # This is the exact shared top-level recipe. Consumer target-
            # scoped overrides would otherwise lead the preflight and finish
            # steps to entirely different frontend trees.
            quote = next(line for line in template.splitlines()
                         if line.startswith("practice_quote ="))
            stub = ["FE_DIR := build/owned workspace",
                    quote,
                    recipe,
                    "practice-update:\n\t@true",
                    ]
            for name in ("update-runtime-preflight", "update-locks",
                         "update-images", "update-finish"):
                stub.append(f"{name}: FE_DIR := {'frontend' if name in ('update-runtime-preflight', 'update-images') else 'build/owned'}")
                stub.append(f"{name}:\n\t@printf '%s:%s\\n' '{name}' '$(FE_DIR)' >> selection.log")
            (root / "Makefile").write_text("\n".join(stub) + "\n")
            result = subprocess.run(["make", "--no-print-directory", "update"], cwd=root,
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            selected = (root / "selection.log").read_text().splitlines()
            self.assertEqual(selected, [
                "update-runtime-preflight:build/owned workspace",
                "update-locks:build/owned workspace",
                "update-images:build/owned workspace",
                "update-finish:build/owned workspace",
            ])

    def test_materialized_independent_submodule_must_not_change_owned_lock_graph(self):
        from importlib.util import spec_from_file_location, module_from_spec

        candidate = Path(__file__).with_name("framework-images.py")
        spec = spec_from_file_location("framework_images_test", candidate)
        images = module_from_spec(spec)
        spec.loader.exec_module(images)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            frontend = root / "frontend"
            projection = root / "build/owned"
            for base in (frontend, projection):
                (base / "apps/site").mkdir(parents=True)
                (base / "package.json").write_text(json.dumps({
                    "name": "owned-root", "dependencies": {"@djangocfg/analytics": "2.1.713"}
                }))
                (base / "apps/site/package.json").write_text(json.dumps({
                    "name": "owned-site", "dependencies": {"@djangocfg/api": "2.1.713"}
                }))
                (base / "pnpm-lock.yaml").write_text(
                    "lockfileVersion: '9.0'\npackages:\n"
                    "  '@djangocfg/analytics@2.1.713':\n    resolution: {}\n"
                    "  '@djangocfg/api@2.1.713':\n    resolution: {}\n"
                    "snapshots:\n")
            (frontend / "apps/independent").mkdir()
            (frontend / "apps/independent/package.json").write_text(json.dumps({
                "name": "independently-versioned-submodule",
                "dependencies": {"@djangocfg/analytics": "^2.1.664"}
            }))
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            subprocess.run(["git", "add", "frontend/package.json", "frontend/pnpm-lock.yaml",
                            "frontend/apps/site/package.json"], cwd=root, check=True)
            subprocess.run(["git", "update-index", "--add", "--cacheinfo",
                            "160000," + "a" * 40 + ",frontend/apps/independent"], cwd=root, check=True)
            gitlink = subprocess.check_output(["git", "ls-files", "--stage", "--",
                                                "frontend/apps/independent"], cwd=root, text=True)
            self.assertTrue(gitlink.startswith("160000 "))
            with self.assertRaisesRegex(ValueError, "pnpm lock"):
                images.expected_pins(root, "", "frontend", check_lock=True)
            want = images.expected_pins(root, "", "build/owned", check_lock=True)
            self.assertEqual(want, (None, [
                ("apps/site/package.json", "@djangocfg/api", "2.1.713"),
                ("package.json", "@djangocfg/analytics", "2.1.713"),
            ]))
            self.assertEqual(f.locked_versions(root, "", "build/owned"),
                             {"@djangocfg/analytics": "2.1.713", "@djangocfg/api": "2.1.713"})
            with self.assertRaises(ValueError):
                f.locked_versions(root, "", "frontend")


class ManagedPracticePurityTests(unittest.TestCase):
    def test_plain_python_finalizer_keeps_real_linked_practice_git_clean(self):
        """Normal update-finish invocation must never create managed pycache."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            managed = root / "@agents"
            tools = managed / "workflow/base/tools"
            tools.mkdir(parents=True)
            source = Path(__file__).resolve().parent
            shutil.copyfile(source / "framework-finish.py", tools / "framework-finish.py")
            shutil.copyfile(source / "framework-images.py", tools / "framework-images.py")
            (root / "@workflow").mkdir()
            (root / "@workflow/base").symlink_to(
                managed / "workflow/base", target_is_directory=True)
            (root / "uv.lock").write_text(
                'version = 1\n[[package]]\nname = "django-cfg"\nversion = "2.4.204"\n'
                'source = { registry = "https://pypi.org/simple" }\n')
            subprocess.run(["git", "init", "-q", str(managed)], check=True)
            subprocess.run(["git", "add", "workflow/base/tools"], cwd=managed, check=True)
            subprocess.run(["git", "-c", "user.email=fixture@example.test", "-c",
                            "user.name=Fixture", "commit", "-qm", "managed Practice"],
                           cwd=managed, check=True)
            before = subprocess.check_output(
                ["git", "status", "--porcelain", "--untracked-files=all"], cwd=managed, text=True)
            self.assertEqual(before, "")
            env = dict(__import__("os").environ)
            env.pop("PYTHONDONTWRITEBYTECODE", None)
            env.pop("PYTHONPYCACHEPREFIX", None)
            out = root / "out"
            result = subprocess.run([
                sys.executable, str(root / "@workflow/base/tools/framework-finish.py"),
                "--config", "missing-finish.json", "--runtime-config", "none",
                "--project", str(root), "--py-dir", ".", "--fe-dir", "",
                "--out", str(out),
            ], cwd=root, env=env, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
            receipt = json.loads((out / "receipt.json").read_text())
            self.assertEqual(receipt["result"], "OK")
            self.assertEqual(receipt["versions"]["django-cfg"], "2.4.204")
            after = subprocess.check_output(
                ["git", "status", "--porcelain", "--untracked-files=all"],
                cwd=managed, text=True)
            self.assertEqual(after, "", "framework-finish dirtied managed Practice with " + after)
            self.assertFalse((tools / "__pycache__").exists())
            self.assertTrue((root / "@workflow/base").is_symlink())

    def test_locked_versions_restores_bytecode_policy_on_success_and_error(self):
        original = sys.dont_write_bytecode
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)
            shutil.copyfile(Path(__file__).with_name("framework-images.py"),
                            target / "framework-images.py")
            project = target / "project"
            project.mkdir()
            (project / "uv.lock").write_text(
                'version = 1\n[[package]]\nname = "django-cfg"\nversion = "2.4.204"\n'
                'source = { registry = "https://pypi.org/simple" }\n')
            with mock.patch.object(f, "HERE", target):
                self.assertEqual(f.locked_versions(project, ".", "")["django-cfg"], "2.4.204")
                self.assertEqual(sys.dont_write_bytecode, original)
                (project / "uv.lock").unlink()
                with self.assertRaises(ValueError):
                    f.locked_versions(project, ".", "")
                self.assertEqual(sys.dont_write_bytecode, original)
                self.assertFalse((target / "__pycache__").exists())


class RunTests(unittest.TestCase):
    def project(self, finish=None):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__('shutil').rmtree(root, ignore_errors=True))
        (root / 'uv.lock').write_text('version = 1\n[[package]]\nname = "django-cfg"\nversion = "2.4.184"\nsource = { registry = "https://pypi.org/simple" }\n')
        if finish is not None:
            (root / 'framework-finish.json').write_text(json.dumps(finish))
        return root

    def run_main(self, root, runtime_status='MATCH', extra=()):
        fake = Path(tempfile.mkdtemp()) / 'fake_images.py'
        fake.write_text('import json,sys\nprint(json.dumps({"status": %r}))\nsys.exit(0 if %r == "MATCH" else 1)\n' % (runtime_status, runtime_status))
        with mock.patch.object(f, 'HERE', fake.parent), mock.patch.object(f, 'locked_versions', lambda *a: {'django-cfg': '2.4.184'}):
            (fake.parent / 'framework-images.py').write_text(fake.read_text())
            out = root / 'out'
            rc = f.main(['--config', 'framework-finish.json', '--runtime-config', 'rt.json', '--project', str(root), '--py-dir', '.', '--fe-dir', '', '--out', str(out), *extra])
        return rc, json.loads((out / 'receipt.json').read_text())

    def test_ok_receipt_has_window_shape(self):
        py = sys.executable
        root = self.project({'gates': [{'name': 'one', 'command': [py, '-c', 'print(1)']}, {'name': 'two', 'command': [py, '-c', 'print(2)']}], 'images': ['no-such-image:x']})
        rc, rec = self.run_main(root)
        self.assertEqual(rc, 0)
        self.assertEqual(rec['result'], 'OK')
        self.assertEqual([p['name'] for p in rec['phases']], ['one', 'two', 'runtime-check'])
        self.assertTrue(all(p['rc'] == 0 for p in rec['phases']))
        self.assertEqual(rec['runtime'], 'MATCH')
        self.assertEqual(set(rec['var']), {'start', 'min', 'end'})
        self.assertEqual(set(rec['data']), {'start', 'min', 'end'})
        self.assertEqual(rec['versions'], {'django-cfg': '2.4.184'})
        self.assertIn('no-such-image:x', rec['images'])

    def test_failed_gate_stops_and_is_recorded(self):
        py = sys.executable
        root = self.project({'gates': [{'name': 'bad', 'command': [py, '-c', 'raise SystemExit(3)']}, {'name': 'never', 'command': [py, '-c', '0']}]})
        rc, rec = self.run_main(root)
        self.assertEqual(rc, 1)
        self.assertEqual([p['name'] for p in rec['phases']], ['bad'])
        self.assertIn('FAILED gates bad rc=3', rec['result'])

    def test_runtime_drift_fails(self):
        rc, rec = self.run_main(self.project({}), runtime_status='DRIFT')
        self.assertEqual(rc, 1)
        self.assertEqual(rec['runtime'], 'DRIFT')

    def test_without_file_only_runtime_check(self):
        rc, rec = self.run_main(self.project(None))
        self.assertEqual(rc, 0)
        self.assertEqual([p['name'] for p in rec['phases']], ['runtime-check'])

    def test_offline_env_only_for_codegen(self):
        seen = {}
        def fake_run(name, command, timeout, cwd, out, env):
            seen[name] = env.get('pnpm_config_verify_deps_before_run')
            return {'name': name, 'rc': 0, 'start': 's', 'end': 'e'}
        root = self.project({'codegen': [{'name': 'gen', 'command': ['docker', 'run', '--network', 'none', 'i']}], 'gates': [{'name': 'g', 'command': ['x']}]})
        with mock.patch.object(f, 'run_phase', fake_run), mock.patch.object(f, 'locked_versions', lambda *a: {}):
            f.main(['--config', 'framework-finish.json', '--runtime-config', 'none', '--project', str(root), '--out', str(root / 'o')])
        self.assertEqual(seen, {'gen': 'false', 'g': None})


if __name__ == '__main__':
    unittest.main()
