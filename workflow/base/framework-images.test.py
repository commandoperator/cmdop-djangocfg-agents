"""Test owned development update ordering without mutating real Compose stacks."""
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

spec=importlib.util.spec_from_file_location('framework_images',Path(__file__).with_name('framework-images.py'))
f=importlib.util.module_from_spec(spec);spec.loader.exec_module(f)


def mount(source,target,ro=False):
    return {'type':'volume','source':source,'target':target,'read_only':ro}


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.mapping={
            'compose':['docker','compose','-p','fixture-dev','-f','compose.dev.yaml'],
            'build':['api','site'], 'restart':['api','site'],
            'refresh':[{'service':'deps','command':['sh','-ec','uv sync --frozen; pnpm install --frozen-lockfile']}],
            'verify':[{'service':'api','python':'/opt/venv/bin/python'}, {'service':'site','frontend':'/workspace/frontend'}],
        }
        py=mount('python-deps','/opt/venv',True);fe=mount('frontend-deps','/workspace/frontend/node_modules',True);site=mount('site-deps','/workspace/frontend/apps/site/node_modules',True)
        self.config={'name':'fixture-dev','volumes':{n:{'name':'fixture-dev_'+n} for n in ['python-deps','frontend-deps','site-deps','database']},'services':{
            'api':{'build':{'context':'.'},'image':'fixture-api','volumes':[py]},
            'site':{'build':{'context':'.'},'image':'fixture-site','volumes':[fe,site]},
            'deps':{'volumes':[dict(v,read_only=False) for v in (py,fe,site)]},
            'db':{'volumes':[mount('database','/var/lib/postgresql/data')]},
        }}
        self.python='2.4.140';self.npm=[('package.json','@djangocfg/ui-core','2.1.678'),('apps/site/package.json','@djangocfg/api','2.1.678')]
        self.running=['api','site','db']; self.calls=[]

    def execute(self,run=None,preflight=False):
        f.execute(self.mapping,self.config,self.running,self.python,self.npm,run or self.calls.append,preflight=preflight)

    def test_preflight_has_no_mutations(self):
        self.execute(preflight=True);self.assertEqual(self.calls,[])

    def test_build_stop_frozen_install_recreate_then_versions(self):
        self.execute(); calls=[x[len(self.mapping['compose']):] for x in self.calls]
        self.assertEqual(calls[:4],[['build','--no-cache','--pull','api','site'],['stop','api','site'],['run','--rm','--no-deps','deps','sh','-ec','uv sync --frozen; pnpm install --frozen-lockfile'],['up','-d','--no-build','--no-deps','--force-recreate','api','site']])
        self.assertEqual(calls[4][:4],['exec','-T','api','/opt/venv/bin/python']);self.assertEqual(calls[4][-1],self.python)
        self.assertEqual(calls[5][:4],['exec','-T','site','node']);self.assertEqual(json.loads(calls[5][-1]),[list(x) for x in self.npm]);self.assertEqual(len(calls),6)
        self.assertFalse(any(x[0] in {'down','rm','volume'} for x in calls));self.assertFalse(any('db' in x for x in calls))

    def test_build_failure_does_not_stop_apps(self):
        def fail(command):
            self.calls.append(command);raise subprocess.CalledProcessError(1,command)
        with self.assertRaises(subprocess.CalledProcessError): self.execute(run=fail)
        self.assertEqual(len(self.calls),1)

    def test_failed_frozen_install_never_starts_apps(self):
        def run(command):
            self.calls.append(command)
            if command[len(self.mapping['compose'])]=='run': raise subprocess.CalledProcessError(1,command)
        with self.assertRaises(subprocess.CalledProcessError): self.execute(run=run)
        self.assertEqual(len(self.calls),3)

    def test_named_dependency_volume_requires_writable_refresh(self):
        self.config['services']['deps']['volumes'][2]['read_only']=True
        with self.assertRaisesRegex(ValueError,'writable refresh'):self.execute()
        self.assertEqual(self.calls,[])

    def test_external_volume_is_refused(self):
        self.config['volumes']['site-deps']['external']=True
        with self.assertRaisesRegex(ValueError,'owned'):self.execute()
        self.assertEqual(self.calls,[])

    def test_other_running_mount_is_refused(self):
        self.config['services']['other']={'volumes':[mount('site-deps','/workspace/site/node_modules',True)]};self.running.append('other')
        with self.assertRaisesRegex(ValueError,'another running service'):self.execute()
        self.assertEqual(self.calls,[])

    def test_explicit_project_build_and_verify_required(self):
        self.mapping['compose']=['docker','compose','-f','compose.dev.yaml']
        with self.assertRaisesRegex(ValueError,'explicit development'):self.execute()
        self.mapping['compose']=['docker','compose','-p','fixture-dev','-f','compose.dev.yaml'];self.mapping['build']=['api']
        with self.assertRaisesRegex(ValueError,'rebuilt image'):self.execute()
        self.mapping['build']=['api','site'];self.mapping['verify'].pop()
        with self.assertRaisesRegex(ValueError,'every restarted'):self.execute()
        self.assertEqual(self.calls,[])

    def test_read_actual_uv_lock_and_frontend_member_pins(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'django').mkdir();(root/'frontend/apps/site').mkdir(parents=True)
            (root/'django/uv.lock').write_text('version = 1\n[[package]]\nname = "django-cfg"\nversion = "2.4.140"\n')
            (root/'frontend/package.json').write_text(json.dumps({'dependencies':{'@djangocfg/ui-core':'2.1.678'}}));(root/'frontend/apps/site/package.json').write_text(json.dumps({'peerDependencies':{'@djangocfg/api':'^2.1.678'}}))
            (root/'frontend/pnpm-lock.yaml').write_text("lockfileVersion: '9.0'\npackages:\n  '@djangocfg/ui-core@2.1.678':\n    resolution: {}\n  '@djangocfg/api@2.1.677':\n    resolution: {}\nsnapshots:\n")
            self.assertEqual(f.expected_pins(root,'django','frontend',check_lock=False)[0],self.python)
            with self.assertRaisesRegex(ValueError,'pnpm lock'):f.expected_pins(root,'django','frontend')
            lock=root/'frontend/pnpm-lock.yaml';lock.write_text(lock.read_text().replace('2.1.677','2.1.678'))
            self.assertEqual(f.expected_pins(root,'django','frontend'),(self.python,sorted(self.npm)))

    def test_pnpm12_multiple_lock_documents(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);fe=root/'frontend';fe.mkdir()
            (fe/'package.json').write_text(json.dumps({'dependencies':{'@djangocfg/ui-core':'2.1.678'}}))
            manager="---\nlockfileVersion: '9.0'\npackages:\n  'pnpm@12.18.0':\n    resolution: {}\nsnapshots:\n  'pnpm@12.18.0': {}\n---\n"
            workspace="lockfileVersion: '9.0'\npackages:\n  '@djangocfg/ui-core@2.1.678':\n    resolution: {}\nsnapshots:\n"
            lock=fe/'pnpm-lock.yaml'
            lock.write_text(manager+workspace)
            self.assertEqual(f.expected_pins(root,'','frontend'),(None,[('package.json','@djangocfg/ui-core','2.1.678')]))
            lock.write_text(manager.replace("  'pnpm@12.18.0':\n","  '@djangocfg/ui-core@2.1.671':\n")+workspace)
            with self.assertRaisesRegex(ValueError,'pnpm lock'):
                f.expected_pins(root,'','frontend')
            lock.write_text(manager+workspace.replace('2.1.678','2.1.671'))
            with self.assertRaisesRegex(ValueError,'pnpm lock'):
                f.expected_pins(root,'','frontend')

    def test_installed_python_check_rejects_stale_volume_and_editable(self):
        import os,sys
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)/'django_cfg-2.4.139.dist-info';folder.mkdir();meta=folder/'METADATA';meta.write_text('Name: django-cfg\nVersion: 2.4.139\n')
            env={**os.environ,'PYTHONPATH':d}
            args=[sys.executable,'-c',f.PY_CHECK,'2.4.140']
            self.assertNotEqual(subprocess.run(args,env=env,capture_output=True).returncode,0)
            meta.write_text('Name: django-cfg\nVersion: 2.4.140\n')
            self.assertEqual(subprocess.check_output(args,env=env,text=True).strip(),'django-cfg 2.4.140')
            (folder/'direct_url.json').write_text('{"dir_info":{"editable":true}}')
            self.assertNotEqual(subprocess.run(args,env=env,capture_output=True).returncode,0)


if __name__=='__main__':unittest.main()
