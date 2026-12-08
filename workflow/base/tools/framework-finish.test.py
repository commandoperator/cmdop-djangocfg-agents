"""framework-finish: offline-only codegen, ordered phases, runtime MATCH required, one receipt."""
import importlib.util
import json
from pathlib import Path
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
