"""Test owned development update ordering without mutating real Compose stacks."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

tempfile.tempdir=str(Path(tempfile.gettempdir()).resolve())  # on a Mac it is a link, and the tool refuses links on purpose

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

    def source_fixture(self, root):
        """A real Git index, not mocks: index mode can differ from working tree."""
        root = Path(root)
        (root / "src").mkdir()
        (root / "Dockerfile").write_text("FROM python:3.12-slim\\nCOPY src/ /app/src/\\n")
        (root / "src" / "module.py").write_text("value = 1\\n")
        (root / "src" / "entrypoint.sh").write_text("#!/bin/sh\\nexit 0\\n")
        os.chmod(root / "src" / "entrypoint.sh", 0o755)
        (root / "src" / ".env.private").write_text("FAKE_FIXTURE_ONLY=1\\n")
        os.chmod(root / "src" / ".env.private", 0o600)
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        subprocess.run(["git", "add", "Dockerfile", "src/module.py", "src/entrypoint.sh",
                        "src/.env.private"], cwd=root, check=True)
        config = json.loads(json.dumps(self.config))
        for svc in ("api", "site"):
            config["services"][svc]["build"]["context"] = str(root)
        return config

    def multiroot_fixture(self, parent):
        """Real independent Git roots; coordination root owns neither context."""
        import hashlib

        parent = Path(parent)
        root = parent / "coordinator"
        root.mkdir()
        config = self.source_fixture(root)
        entries = []
        owners = {}
        for service, lock in (("api", "uv.lock"), ("site", "pnpm-lock.yaml")):
            owner = parent / (service + "-source")
            owner.mkdir()
            (owner / "src").mkdir()
            (owner / "src/app.py").write_text("answer = 42\n")
            (owner / "src/Dockerfile").write_text("FROM python:3.12\nCOPY app.py /app/\n")
            (owner / lock).write_text("PINNED_TEST_LOCK=1\n")
            subprocess.run(["git", "init", "-q", str(owner)], check=True)
            subprocess.run(["git", "add", "src/app.py", "src/Dockerfile", lock], cwd=owner, check=True)
            subprocess.run(["git", "-c", "user.email=fixture@example.test", "-c",
                            "user.name=Fixture", "commit", "-qm", "owned source"],
                           cwd=owner, check=True)
            def digest(data):
                return hashlib.sha256(data).hexdigest()
            index = subprocess.check_output(["git", "ls-files", "--stage", "--cached", "-z"],
                                            cwd=owner)
            revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=owner,
                                               text=True).strip()
            owners[service] = owner
            config["services"][service]["build"]["context"] = str(owner / "src")
            entries.append({
                "service": service,
                "git_root": str(owner),
                "git_revision": revision,
                "index_sha256": digest(index),
                "context": "src",
                "lock_file": lock,
                "lock_sha256": digest((owner / lock).read_bytes()),
            })
        self.mapping["build_source_roots"] = entries
        return root, config, owners

    def test_crossroot_git_owned_contexts_before_build_are_accepted(self):
        with tempfile.TemporaryDirectory() as folder:
            root, config, owners = self.multiroot_fixture(folder)
            f.execute_stages(self.mapping, lambda _: (config, self.running),
                             self.python, self.npm, self.calls.append,
                             preflight=True, project_root=root)
            self.assertEqual(self.calls, [])
            counts = f.source_modes_preflight(root, self.mapping, config)
            self.assertEqual(counts["contexts"], 2)
            self.assertEqual(counts["tracked_regular_checked"], 4)
            self.assertEqual(set(owners), {"api", "site"})
            f.execute_stages(self.mapping, lambda _: (config, self.running),
                             self.python, self.npm, self.calls.append, project_root=root)
            self.assertTrue(any("build" in cmd for cmd in self.calls))
            self.assertTrue(any("exec" in cmd for cmd in self.calls))

    def test_crossroot_requires_exact_per_service_provenance(self):
        with tempfile.TemporaryDirectory() as folder:
            root, config, owners = self.multiroot_fixture(folder)
            for mutation in (
                lambda: self.mapping["build_source_roots"].pop(),
                lambda: self.mapping["build_source_roots"][0].update(git_revision="a" * 40),
                lambda: self.mapping["build_source_roots"][0].update(index_sha256="b" * 64),
                lambda: self.mapping["build_source_roots"][0].update(lock_sha256="c" * 64),
                lambda: self.mapping["build_source_roots"][0].update(context="../site-source/src"),
                lambda: self.mapping["build_source_roots"][0].update(git_root=str(root)),
            ):
                saved = json.loads(json.dumps(self.mapping["build_source_roots"]))
                mutation()
                self.calls = []
                with self.assertRaises(ValueError):
                    f.execute_stages(self.mapping, lambda _: (config, self.running),
                                     self.python, self.npm, self.calls.append,
                                     preflight=True, project_root=root)
                self.assertEqual(self.calls, [])
                self.mapping["build_source_roots"] = saved

    def test_crossroot_non_git_parent_wrong_context_and_symlink_are_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            root, config, owners = self.multiroot_fixture(folder)
            self.calls = []
            config["services"]["site"]["build"]["context"] = str(Path(folder))
            with self.assertRaisesRegex(ValueError, "context"):
                f.source_modes_preflight(root, self.mapping, config)
            config["services"]["site"]["build"]["context"] = str(owners["site"] / "src")
            self.mapping["build_source_roots"][1]["git_root"] = str(Path(folder))
            with self.assertRaises(ValueError):
                f.source_modes_preflight(root, self.mapping, config)
            self.mapping["build_source_roots"][1]["git_root"] = str(owners["site"])
            (owners["site"] / "src/app.py").unlink()
            (owners["site"] / "src/app.py").symlink_to("/etc/passwd")
            with self.assertRaises(ValueError):
                f.source_modes_preflight(root, self.mapping, config)

    def test_crossroot_dirty_tracked_and_untracked_context_are_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            root, config, owners = self.multiroot_fixture(folder)
            (owners["site"] / "src/app.py").write_text("uncommitted change\n")
            with self.assertRaises(ValueError):
                f.source_modes_preflight(root, self.mapping, config)
            (owners["site"] / "src/app.py").write_text("answer = 42\n")
            (owners["site"] / "src/extra.py").write_text("untracked build source\n")
            with self.assertRaisesRegex(ValueError, "untracked"):
                f.source_modes_preflight(root, self.mapping, config)
            (owners["site"] / "src/extra.py").unlink()
            f.source_modes_preflight(root, self.mapping, config)

    def test_crossroot_exact_sparse_private_absent_is_not_materialized(self):
        from hashlib import sha256

        with tempfile.TemporaryDirectory() as folder:
            root, config, owners = self.multiroot_fixture(folder)
            owner = owners["api"]
            private = owner / "src/.env.private"
            private.write_text("SYNTHETIC_NO_REAL_KEY=1\n")
            subprocess.run(["git", "add", "src/.env.private"], cwd=owner, check=True)
            subprocess.run(["git", "-c", "user.email=fixture@example.test", "-c",
                            "user.name=Fixture", "commit", "-qm", "tracked private env"],
                           cwd=owner, check=True)
            subprocess.run(["git", "update-index", "--skip-worktree", "src/.env.private"],
                           cwd=owner, check=True)
            private.unlink()
            entry = self.mapping["build_source_roots"][0]
            entry["private_source_paths"] = ["src/.env.private"]
            entry["git_revision"] = subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=owner, text=True).strip()
            entry["index_sha256"] = sha256(subprocess.check_output(
                ["git", "ls-files", "--stage", "--cached", "-z"], cwd=owner)).hexdigest()
            result = f.source_modes_preflight(root, self.mapping, config)
            self.assertEqual(result["skipped_private_absent"], 1)
            self.assertFalse(private.exists())
            # A materialized sparse private would be unreviewed Docker input.
            private.write_text("SYNTHETIC_NO_REAL_KEY=1\n")
            with self.assertRaises(ValueError):
                f.source_modes_preflight(root, self.mapping, config)

    def test_crossroot_symlinked_source_root_alias_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            root, config, owners = self.multiroot_fixture(folder)
            alias = Path(folder) / "source-alias"
            alias.symlink_to(owners["api"], target_is_directory=True)
            self.mapping["build_source_roots"][0]["git_root"] = str(alias)
            with self.assertRaisesRegex(ValueError, "canonical"):
                f.source_modes_preflight(root, self.mapping, config)

    def test_crossroot_ignored_and_assume_unchanged_inputs_cannot_hide_drift(self):
        from hashlib import sha256

        with tempfile.TemporaryDirectory() as folder:
            root, config, owners = self.multiroot_fixture(folder)
            owner = owners["site"]
            (owner / ".gitignore").write_text("src/ignored-secret.env\n")
            (owner / "src/ignored-secret.env").write_text("SYNTHETIC_NO_SECRET\n")
            with self.assertRaisesRegex(ValueError, "untracked or ignored"):
                f.source_modes_preflight(root, self.mapping, config)
            (owner / "src/ignored-secret.env").unlink()
            (owner / ".gitignore").unlink()
            subprocess.run(["git", "update-index", "--assume-unchanged", "src/app.py"],
                           cwd=owner, check=True)
            (owner / "src/app.py").write_text("unsafely changed while assume unchanged\n")
            with self.assertRaisesRegex(ValueError, "assume-unchanged"):
                f.source_modes_preflight(root, self.mapping, config)

    def test_crossroot_context_cannot_be_entire_git_root_with_metadata(self):
        with tempfile.TemporaryDirectory() as folder:
            root, config, owners = self.multiroot_fixture(folder)
            owner = owners["api"]
            self.mapping["build_source_roots"][0]["context"] = "."
            config["services"]["api"]["build"]["context"] = str(owner)
            with self.assertRaisesRegex(ValueError, "Git-owned subdirectory"):
                f.source_modes_preflight(root, self.mapping, config)

    def test_crossroot_attested_git_index_change_and_absent_regular_source_refuse(self):
        from hashlib import sha256

        with tempfile.TemporaryDirectory() as folder:
            root, config, owners = self.multiroot_fixture(folder)
            owner = owners["api"]
            (owner / "src/new.py").write_text("new tracked source\n")
            subprocess.run(["git", "add", "src/new.py"], cwd=owner, check=True)
            with self.assertRaisesRegex(ValueError, "Git index differs"):
                f.source_modes_preflight(root, self.mapping, config)
            subprocess.run(["git", "reset", "-q", "HEAD", "src/new.py"], cwd=owner, check=True)
            (owner / "src/new.py").unlink()
            (owner / "src/app.py").unlink()
            with self.assertRaises(ValueError):
                f.source_modes_preflight(root, self.mapping, config)

    def test_crossroot_nested_gitlink_inside_context_cannot_bypass_source_checks(self):
        with tempfile.TemporaryDirectory() as folder:
            root, config, owners = self.multiroot_fixture(folder)
            source = owners["api"]
            (source / "src/thirdparty").mkdir()
            (source / "src/thirdparty/hidden.py").write_text("not qualified\n")
            subprocess.run(["git", "update-index", "--add", "--cacheinfo",
                            "160000," + "a" * 40 + ",src/thirdparty"], cwd=source, check=True)
            index = subprocess.check_output(["git", "ls-files", "--stage", "--cached", "-z"], cwd=source)
            from hashlib import sha256
            self.mapping["build_source_roots"][0]["index_sha256"] = sha256(index).hexdigest()
            with self.assertRaises(ValueError):
                f.source_modes_preflight(root, self.mapping, config)

    def sparse_private(self, root, *, tracked=True, flagged=True):
        """Real skip-worktree index (S flag) and absent file, no secrets."""
        root = Path(root)
        config = self.source_fixture(root)
        private = "src/.env.private"
        if not tracked:
            subprocess.run(["git", "rm", "--cached", "-q", private], cwd=root, check=True)
        elif flagged:
            subprocess.run(["git", "update-index", "--skip-worktree", private], cwd=root, check=True)
        (root / private).unlink()
        return config, private

    def test_sparse_absent_exact_private_skip_worktree_is_safe(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config, private = self.sparse_private(root)
            flag = subprocess.check_output(["git", "ls-files", "-v", "--", private], cwd=root, text=True)
            self.assertEqual(flag[0], "S")
            self.assertFalse((root / private).exists())
            self.mapping["private_source_paths"] = [private]
            result = f.source_modes_preflight(root, self.mapping, config)
            self.assertEqual(result["private_exact_exceptions"], 1)
            self.assertEqual(result["skipped_private_absent"], 1)
            self.assertFalse((root / private).exists())
            self.assertEqual(self.calls, [])

    def test_missing_private_without_skipworktree_refuses(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config, private = self.sparse_private(root, flagged=False)
            self.mapping["private_source_paths"] = [private]
            with self.assertRaisesRegex(ValueError, "tracked build file missing"):
                f.source_modes_preflight(root, self.mapping, config)

    def test_missing_public_is_not_excused_by_skipworktree(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = self.source_fixture(root)
            name = "src/module.py"
            subprocess.run(["git", "update-index", "--skip-worktree", name], cwd=root, check=True)
            (root / name).unlink()
            self.mapping["private_source_paths"] = ["src/.env.private"]
            with self.assertRaisesRegex(ValueError, "tracked build file missing"):
                f.source_modes_preflight(root, self.mapping, config)

    def test_sparse_private_unlisted_and_untracked_exceptions_refuse(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config, private = self.sparse_private(root)
            with self.assertRaisesRegex(ValueError, "tracked build file missing"):
                f.source_modes_preflight(root, self.mapping, config)
            self.mapping["private_source_paths"] = [private, "src/.env.untracked"]
            with self.assertRaisesRegex(ValueError, "private source path"):
                f.source_modes_preflight(root, self.mapping, config)

    def test_skip_worktree_private_must_remain_absent_if_declared(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config, private = self.sparse_private(root)
            self.mapping["private_source_paths"] = [private]
            # Do not un-sparsify / materialize an actual secret in tests:
            # this fixed fixture contains no real credentials.
            (root / private).write_text("FIXTURE_NO_SECRET=1\\n")
            os.chmod(root / private, 0o600)
            with self.assertRaisesRegex(ValueError, "skipped private file unexpectedly present"):
                f.source_modes_preflight(root, self.mapping, config)

    def test_missing_private_assume_unchanged_is_not_skip_worktree(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = self.source_fixture(root)
            private = "src/.env.private"
            subprocess.run(["git", "update-index", "--assume-unchanged", private],
                           cwd=root, check=True)
            (root / private).unlink()
            flag = subprocess.check_output(["git", "ls-files", "-v", "--", private],
                                           cwd=root, text=True)
            self.assertNotEqual(flag[0], "S")
            self.mapping["private_source_paths"] = [private]
            with self.assertRaisesRegex(ValueError, "tracked build file missing"):
                f.source_modes_preflight(root, self.mapping, config)

    def test_context_with_only_absent_sparse_private_is_not_green(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config, private = self.sparse_private(root)
            # Declare the build context to be the nested empty directory,
            # leaving only the sparse indexed env file in it.
            for name in ("api", "site"):
                config["services"][name]["build"]["context"] = str(root / "src")
            for name in ("src/module.py", "src/entrypoint.sh"):
                subprocess.run(["git", "rm", "-q", "--cached", name], cwd=root, check=True)
                (root / name).unlink()
            self.mapping["private_source_paths"] = [private]
            with self.assertRaisesRegex(ValueError, "no present public tracked"):
                f.source_modes_preflight(root, self.mapping, config)

    def test_sparse_private_symlink_substitution_or_inaccessible_parent_refuses(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config, private = self.sparse_private(root)
            self.mapping["private_source_paths"] = [private]
            (root / private).symlink_to("/etc/passwd")
            with self.assertRaisesRegex(ValueError, "tracked regular file changed type"):
                f.source_modes_preflight(root, self.mapping, config)
            (root / private).unlink()
            os.chmod(root / "src", 0o700)
            with self.assertRaisesRegex(ValueError, "directory traverse denied"):
                f.source_modes_preflight(root, self.mapping, config)

    def test_tracked_source_0600_vs_index_100644_refuses_prebuild(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = self.source_fixture(root)
            os.chmod(root / "src" / "module.py", 0o600)
            # A private environment file is allowed only by a reviewed,
            # exact-path exclusion. Its content is never read or echoed.
            self.mapping["private_source_paths"] = ["src/.env.private"]
            with self.assertRaisesRegex(ValueError, "src/module.py.*100644.*0600"):
                f.source_modes_preflight(root, self.mapping, config)
            self.assertEqual(self.calls, [])

    def test_unreadable_script_and_untraversable_directory_are_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = self.source_fixture(root)
            self.mapping["private_source_paths"] = ["src/.env.private"]
            os.chmod(root / "src" / "entrypoint.sh", 0o644)
            with self.assertRaisesRegex(ValueError, "src/entrypoint.sh.*100755.*0644"):
                f.source_modes_preflight(root, self.mapping, config)
            os.chmod(root / "src" / "entrypoint.sh", 0o755)
            os.chmod(root / "src", 0o700)
            with self.assertRaisesRegex(ValueError, "src.*0700"):
                f.source_modes_preflight(root, self.mapping, config)

    def test_actual_git_mode_good_permissions_and_explicit_private_env(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = self.source_fixture(root)
            with self.assertRaisesRegex(ValueError, "src/.env.private"):
                f.source_modes_preflight(root, self.mapping, config)
            self.mapping["private_source_paths"] = ["src/.env.private"]
            f.source_modes_preflight(root, self.mapping, config)
            self.mapping["private_source_paths"] = ["src/module.py"]
            with self.assertRaisesRegex(ValueError, "private source"):
                f.source_modes_preflight(root, self.mapping, config)

    def test_source_modes_scope_only_actual_build_context_and_ignore_untracked_env(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = self.source_fixture(root)
            self.mapping["private_source_paths"] = []
            for service in ("api", "site"):
                config["services"][service]["build"]["context"] = str(root / "src")
            # The intentionally private environment file has no Git index
            # record, so it is not a public source with an expected 100644.
            subprocess.run(["git", "rm", "-q", "--cached", "src/.env.private"],
                           cwd=root, check=True)
            f.source_modes_preflight(root, self.mapping, config)
            # A different tracked source outside BOTH declared contexts
            # cannot veto a build that does not copy that file.
            (root / "other").mkdir()
            (root / "other/private.py").write_text("x = 1\n")
            subprocess.run(["git", "add", "other/private.py"], cwd=root, check=True)
            os.chmod(root / "other/private.py", 0o600)
            f.source_modes_preflight(root, self.mapping, config)

    def test_tracked_regular_file_replaced_with_symlink_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = self.source_fixture(root)
            self.mapping["private_source_paths"] = ["src/.env.private"]
            src = root / "src/module.py"
            src.unlink()
            src.symlink_to("/etc/passwd")
            with self.assertRaisesRegex(ValueError, "tracked regular file changed type"):
                f.source_modes_preflight(root, self.mapping, config)
            self.assertTrue(src.is_symlink())  # no preflight mutation

    def test_exact_private_exception_is_not_a_generic_bypass(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = self.source_fixture(root)
            for unsafe in ("src/module.py", "../etc/.env.secret", "/tmp/.env.secret",
                           "src/.env.private", "src/.env.private"):
                # Exact tracked private exception is allowed only once and
                # only on .env paths; unrelated source still must be public.
                if unsafe == "src/.env.private":
                    continue
                self.mapping["private_source_paths"] = [unsafe]
                with self.assertRaisesRegex(ValueError, "private source"):
                    f.source_modes_preflight(root, self.mapping, config)
            self.mapping["private_source_paths"] = ["src/.env.private", "src/.env.private"]
            with self.assertRaisesRegex(ValueError, "duplicate private source"):
                f.source_modes_preflight(root, self.mapping, config)

    def test_source_mode_preflight_refuses_unowned_or_missing_context(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "project"
            root.mkdir()
            config = self.source_fixture(root)
            self.mapping["private_source_paths"] = ["src/.env.private"]
            config["services"]["site"]["build"]["context"] = str(Path(folder) / "other")
            with self.assertRaisesRegex(ValueError, "build context"):
                f.source_modes_preflight(root, self.mapping, config)
            config["services"]["site"]["build"]["context"] = str(root / "does-not-exist")
            with self.assertRaisesRegex(ValueError, "build context"):
                f.source_modes_preflight(root, self.mapping, config)

    def test_source_modes_gate_before_any_build_or_dependency_refresh(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = self.source_fixture(root)
            self.mapping["private_source_paths"] = ["src/.env.private"]
            os.chmod(root / "src/module.py", 0o600)
            document = dict(self.mapping)
            with self.assertRaisesRegex(ValueError, "src/module.py"):
                f.execute_stages(document, lambda _: (config, self.running),
                                 self.python, self.npm, self.calls.append,
                                 preflight=True, project_root=root)
            self.assertEqual(self.calls, [])
            with self.assertRaisesRegex(ValueError, "src/module.py"):
                f.execute_stages(document, lambda _: (config, self.running),
                                 self.python, self.npm, self.calls.append,
                                 project_root=root)
            self.assertEqual(self.calls, [])

    def local_base_fixture(self, root):
        """Separate owner-built Git base and two real Dockerfiles, no Docker calls."""
        import hashlib

        root = Path(root)
        config = self.source_fixture(root)
        for name in ("api", "site"):
            directory = root / name
            directory.mkdir()
            (directory / "app.py").write_text("value = 1\n")
            config["services"][name]["build"]["context"] = str(directory)
        (root / "api/Dockerfile").write_text("FROM python:3.12-slim\nCOPY app.py /app/\n")
        site_file = root / "site/Dockerfile"
        site_file.write_text("FROM crm-toolbox:dev\nCOPY app.py /app/\n")
        subprocess.run(["git", "add", "api", "site"], cwd=root, check=True)
        base = root / "base-owner"
        base.mkdir()
        (base / "uv.lock").write_text("LOCKED_TOOLBOX=1\n")
        (base / "Dockerfile").write_text("FROM python:3.12-slim\n")
        subprocess.run(["git", "init", "-q", str(base)], check=True)
        subprocess.run(["git", "add", "uv.lock", "Dockerfile"], cwd=base, check=True)
        subprocess.run(["git", "-c", "user.email=test@example.test", "-c", "user.name=Fixture",
                        "commit", "-qm", "pinned local base"], cwd=base, check=True)
        revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=base, text=True).strip()
        digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
        image_id = "sha256:" + "9" * 64
        # An independently verified host-window base-image build receipt is
        # required, not merely a self-reported local tag classification.
        build_receipt = root / "base-build-receipt.json"
        build_receipt.write_text(json.dumps({
            "result": "OK", "phases": [{
                "name": "build", "rc": 0,
                "cmd": "docker build --no-cache --pull -t crm-toolbox:dev .",
            }],
        }, sort_keys=True))
        receipt = {
            "build_receipt": str(build_receipt),
            "build_receipt_sha256": digest(build_receipt),
            "result": "QUALIFIED_LOCAL_ONLY",
            "reference": "crm-toolbox:dev",
            "image_id": image_id,
            "source_root": str(base),
            "source_commit": revision,
            "lock_file": "uv.lock",
            "lock_sha256": digest(base / "uv.lock"),
            "base_dockerfile": "Dockerfile",
            "base_dockerfile_sha256": digest(base / "Dockerfile"),
            "registry_pull_qualified": True,
        }
        receipt_path = root / "qualified-base.json"
        receipt_path.write_text(json.dumps(receipt, sort_keys=True))
        self.mapping["local_base_images"] = [{
            "service": "site", "ref": "crm-toolbox:dev", "image_id": image_id,
            "dockerfile_sha256": digest(site_file),
            "receipt": "qualified-base.json",
            "receipt_sha256": digest(receipt_path),
        }]
        return root, config, base, site_file, receipt_path, image_id

    def test_local_only_base_build_keeps_pull_for_registry_service(self):
        with tempfile.TemporaryDirectory() as folder:
            root, config, _, _, _, image_id = self.local_base_fixture(folder)
            self.calls = []
            f.execute_stages(self.mapping, lambda _: (config, self.running),
                             self.python, self.npm, self.calls.append,
                             project_root=root, inspect_image=lambda name: image_id)
            builds = [c[len(self.mapping["compose"]):] for c in self.calls
                      if c[len(self.mapping["compose"])] == "build"]
            self.assertEqual(builds, [
                ["build", "--no-cache", "--pull", "api"],
                ["build", "--no-cache", "site"],
            ])
            self.assertTrue(any("run" in c for c in self.calls))
            self.assertTrue(any("exec" in c for c in self.calls))

    def test_local_only_must_qualify_before_any_build_or_stop(self):
        with tempfile.TemporaryDirectory() as folder:
            root, config, base, _, receipt, image_id = self.local_base_fixture(folder)
            for change in ("missing", "changed", "bad_receipt_hash", "source_drift", "lock_drift"):
                with self.subTest(change=change):
                    original = receipt.read_bytes()
                    if change == "missing":
                        inspector = lambda name: None
                    elif change == "changed":
                        inspector = lambda name: "sha256:" + "8" * 64
                    elif change == "bad_receipt_hash":
                        receipt.write_bytes(original + b" ")
                        inspector = lambda name: image_id
                    elif change == "source_drift":
                        (base / "Dockerfile").write_text("FROM alpine:3.20\n")
                        inspector = lambda name: image_id
                    else:
                        (base / "uv.lock").write_text("STALE_LOCK=1\n")
                        inspector = lambda name: image_id
                    self.calls = []
                    with self.assertRaises(ValueError):
                        f.execute_stages(self.mapping, lambda _: (config, self.running),
                                         self.python, self.npm, self.calls.append,
                                         preflight=True, project_root=root,
                                         inspect_image=inspector)
                    self.assertEqual(self.calls, [])
                    (base / "Dockerfile").write_text("FROM python:3.12-slim\n")
                    (base / "uv.lock").write_text("LOCKED_TOOLBOX=1\n")
                    receipt.write_bytes(original)

    def test_unapproved_or_mixed_registry_base_never_drops_pull(self):
        with tempfile.TemporaryDirectory() as folder:
            root, config, _, site_file, receipt, image_id = self.local_base_fixture(folder)
            for invalid in ("FROM docker.io/library/python:3.12\n",
                            "FROM node:22 AS builder\nFROM crm-toolbox:dev\n",
                            "ARG BASE=crm-toolbox:dev\nFROM $BASE\n",
                            "FROM crm-toolbox:dev\nFROM docker.io/library/alpine:3.20\n"):
                site_file.write_text(invalid)
                self.mapping["local_base_images"][0]["dockerfile_sha256"] = __import__("hashlib").sha256(
                    site_file.read_bytes()).hexdigest()
                with self.subTest(invalid=invalid):
                    self.calls=[]
                    with self.assertRaises(ValueError):
                        f.execute_stages(self.mapping, lambda _: (config, self.running),
                                         self.python, self.npm, self.calls.append,
                                         preflight=True, project_root=root,
                                         inspect_image=lambda name: image_id)
                    self.assertEqual(self.calls, [])

    def test_local_base_receipt_must_prove_real_successful_registry_refresh(self):
        with tempfile.TemporaryDirectory() as folder:
            root, config, _, _, receipt, image_id = self.local_base_fixture(folder)
            original = json.loads(receipt.read_text())
            build_path = Path(original["build_receipt"])
            for command, result, phase_rc in (
                ("docker build --no-cache -t crm-toolbox:dev .", "OK", 0),
                ("docker build --pull -t crm-toolbox:dev .", "OK", 0),
                ("docker build --no-cache --pull -t other-base:dev .", "OK", 0),
                ("docker build --no-cache --pull -t crm-toolbox:dev .", "FAILED", 0),
                ("docker build --no-cache --pull -t crm-toolbox:dev .", "OK", 1),
            ):
                with self.subTest(command=command, result=result, rc=phase_rc):
                    changed = {"result": result,
                               "phases": [{"name": "build", "rc": phase_rc, "cmd": command}]}
                    build_path.write_text(json.dumps(changed))
                    from hashlib import sha256
                    proof = dict(original, build_receipt_sha256=sha256(build_path.read_bytes()).hexdigest())
                    receipt.write_text(json.dumps(proof))
                    self.mapping["local_base_images"][0]["receipt_sha256"] = sha256(
                        receipt.read_bytes()).hexdigest()
                    self.calls = []
                    with self.assertRaises(ValueError):
                        f.execute_stages(self.mapping, lambda _: (config, self.running),
                                         self.python, self.npm, self.calls.append,
                                         preflight=True, project_root=root,
                                         inspect_image=lambda name: image_id)
                    self.assertEqual(self.calls, [])

    def test_local_base_image_id_changed_after_registry_build_refuses_before_stop(self):
        with tempfile.TemporaryDirectory() as folder:
            root, config, _, _, _, image_id = self.local_base_fixture(folder)
            calls = []
            inspected = [0]

            def probe(name):
                inspected[0] += 1
                return image_id if inspected[0] <= 2 else "sha256:" + "7" * 64

            with self.assertRaisesRegex(ValueError, "image.*changed"):
                f.execute_stages(self.mapping, lambda _: (config, self.running),
                                 self.python, self.npm, calls.append,
                                 project_root=root, inspect_image=probe)
            self.assertTrue(any("build" in c for c in calls))
            self.assertFalse(any("stop" in c or "up" in c for c in calls))

    def test_local_base_symlinked_consumer_dockerfile_or_output_tag_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            root, config, _, site_file, receipt, image_id = self.local_base_fixture(folder)
            target = root / "site/original"
            site_file.rename(target)
            site_file.symlink_to(target)
            self.calls = []
            with self.assertRaises(ValueError):
                f.execute_stages(self.mapping, lambda _: (config, self.running),
                                 self.python, self.npm, self.calls.append,
                                 preflight=True, project_root=root,
                                 inspect_image=lambda _: image_id)
            self.assertEqual(self.calls, [])
            site_file.unlink()
            target.rename(site_file)
            config["services"]["api"]["image"] = "crm-toolbox:dev"
            with self.assertRaisesRegex(ValueError, "not an output image"):
                f.execute_stages(self.mapping, lambda _: (config, self.running),
                                 self.python, self.npm, self.calls.append,
                                 preflight=True, project_root=root,
                                 inspect_image=lambda _: image_id)

    def test_local_base_refresh_failure_never_starts_partial_apps(self):
        with tempfile.TemporaryDirectory() as folder:
            root, config, _, _, _, image_id = self.local_base_fixture(folder)
            calls = []
            def fail_frozen_refresh(command):
                calls.append(command)
                if command[len(self.mapping["compose"])] == "run":
                    raise subprocess.CalledProcessError(7, command)
            with self.assertRaises(subprocess.CalledProcessError):
                f.execute_stages(self.mapping, lambda _: (config, self.running),
                                 self.python, self.npm, fail_frozen_refresh,
                                 project_root=root, inspect_image=lambda _: image_id)
            names = [c[len(self.mapping["compose"])] for c in calls]
            self.assertEqual(names[:4], ["build", "build", "stop", "run"])
            self.assertNotIn("up", names)
            self.assertNotIn("exec", names)

    def test_local_base_installed_version_drift_still_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            root, config, _, _, _, image_id = self.local_base_fixture(folder)
            calls = []
            def fail_installed_check(command):
                calls.append(command)
                if command[len(self.mapping["compose"])] == "exec":
                    raise subprocess.CalledProcessError(1, command)
            with self.assertRaises(subprocess.CalledProcessError):
                f.execute_stages(self.mapping, lambda _: (config, self.running),
                                 self.python, self.npm, fail_installed_check,
                                 project_root=root, inspect_image=lambda _: image_id)
            names = [c[len(self.mapping["compose"])] for c in calls]
            self.assertIn("run", names)
            self.assertIn("up", names)
            self.assertIn("exec", names)

    def test_local_base_receipt_cannot_qualify_registry_name_or_scratch_without_approval(self):
        with tempfile.TemporaryDirectory() as folder:
            root, config, _, site_file, receipt, image_id = self.local_base_fixture(folder)
            self.mapping["local_base_images"][0]["ref"] = "docker.io/library/python:3.12"
            with self.assertRaises(ValueError):
                f.execute_stages(self.mapping, lambda _: (config, self.running),
                                 self.python, self.npm, self.calls.append,
                                 preflight=True, project_root=root,
                                 inspect_image=lambda _: image_id)
            self.mapping["local_base_images"][0]["ref"] = "crm-toolbox:dev"
            site_file.write_text("FROM scratch\nCOPY app.py /app/\n")
            self.mapping["local_base_images"][0]["dockerfile_sha256"] = __import__("hashlib").sha256(site_file.read_bytes()).hexdigest()
            with self.assertRaises(ValueError):
                f.execute_stages(self.mapping, lambda _: (config, self.running),
                                 self.python, self.npm, self.calls.append,
                                 preflight=True, project_root=root,
                                 inspect_image=lambda _: image_id)

    def test_unqualified_service_stays_pull_and_strict_install_verification(self):
        with tempfile.TemporaryDirectory() as folder:
            root, config, _, _, _, image_id = self.local_base_fixture(folder)
            del self.mapping["local_base_images"]
            self.calls = []
            f.execute_stages(self.mapping, lambda _: (config, self.running),
                             self.python, self.npm, self.calls.append,
                             project_root=root, inspect_image=lambda name: image_id)
            builds = [c[len(self.mapping["compose"]):] for c in self.calls
                      if c[len(self.mapping["compose"])] == "build"]
            self.assertEqual(builds, [["build", "--no-cache", "--pull", "api", "site"]])
            self.assertTrue(any(c[len(self.mapping["compose"])] == "run" for c in self.calls))
            self.assertTrue(any(c[len(self.mapping["compose"])] == "exec" for c in self.calls))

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
        with self.assertRaisesRegex(ValueError,'every selected'):self.execute()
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


    def test_stopped_restart_is_refused_before_build(self):
        self.running.remove("api")
        with self.assertRaisesRegex(ValueError, "stopped service"):
            self.execute()
        self.assertEqual(self.calls, [])

    def test_active_refresh_cannot_mount_data_or_inactive_deps(self):
        self.config["services"]["deps"]["volumes"].append(mount("database", "/data"))
        with self.assertRaisesRegex(ValueError, "non-dependency volumes"):
            self.execute()
        self.config["services"]["deps"]["volumes"].pop()
        self.mapping["restart"].remove("api")
        self.mapping["image_only"] = ["api"]
        self.running.remove("api")
        self.config["services"]["site"]["volumes"].append(mount("python-deps", "/opt/venv", True))
        with self.assertRaisesRegex(ValueError, "shares a dependency volume"):
            self.execute()
        self.assertEqual(self.calls, [])

    def split_stages(self):
        import copy
        integration = copy.deepcopy(self.mapping)
        integration.update(stage="integration", build=["api"], restart=[], image_only=["api"], refresh=[],
                           verify=[{"service":"api","python":"/opt/venv/bin/python"}])
        story = copy.deepcopy(self.mapping)
        story.update(stage="story", build=["site"], restart=["site"],
                     verify=[{"service":"site","frontend":"/workspace/frontend"}])
        integration["compose"][3] = "fixture-integration"
        iconfig = copy.deepcopy(self.config)
        iconfig["name"] = "fixture-integration"
        iconfig["volumes"] = {n: {"name":"fixture-integration_"+n} for n in iconfig["volumes"]}
        sconfig = copy.deepcopy(self.config)
        sconfig["services"]["deps"]["volumes"] = [v for v in sconfig["services"]["deps"]["volumes"] if v["source"] != "python-deps"]
        return {"stages":[story,integration]}, {"fixture-dev":(sconfig,["site"]), "fixture-integration":(iconfig,[])}

    def test_stopped_stage_verified_from_image_and_story_only_restarts(self):
        doc, configs = self.split_stages()
        ident = "sha256:"+"a"*64
        f.execute_stages(doc, lambda m: configs[m["compose"][3]], self.python, self.npm, self.calls.append,
                         inspect_image=lambda _:ident, automatic_python={"openrouter":"1.3.244"})
        self.assertEqual(self.calls[0][-4:], ["build","--no-cache","--pull","api"])
        self.assertEqual(self.calls[1][:4], ["docker","run","--rm","--pull=never"])
        self.assertIn(ident,self.calls[1])
        self.assertIn("none", self.calls[1])
        self.assertIn("--read-only", self.calls[1])
        self.assertNotIn("--volume", self.calls[1])
        self.assertEqual(json.loads(self.calls[1][-1]), {"openrouter":"1.3.244"})
        self.assertEqual([c[6] for c in self.calls if c[:2]==["docker","compose"] and len(c)>6 and c[6] in ("stop","up")], ["stop","up"])
        self.assertTrue(all("api" not in c[6:] for c in self.calls if c[:2]==["docker","compose"] and c[3]=="fixture-dev"))
        self.assertEqual(len([c for c in self.calls if c[:2]==["docker","compose"] and c[3]=="fixture-integration"]),1)

    def test_all_stage_preflight_before_mutation(self):
        doc, configs = self.split_stages()
        configs["fixture-integration"][1].append("api")
        with self.assertRaisesRegex(ValueError, "image-only service is running"):
            f.execute_stages(doc, lambda m: configs[m["compose"][3]], self.python, self.npm, self.calls.append, inspect_image=lambda _: "sha256:"+"a"*64)
        self.assertEqual(self.calls, [])

    def test_bad_inactive_image_leaves_story_running(self):
        doc, configs = self.split_stages()
        def run(c):
            self.calls.append(c)
            if c[:2]==["docker","run"]:
                raise subprocess.CalledProcessError(1,c)
        with self.assertRaises(subprocess.CalledProcessError):
            f.execute_stages(doc, lambda m:configs[m["compose"][3]], self.python,self.npm,run,inspect_image=lambda _:"sha256:"+"a"*64)
        self.assertEqual(len(self.calls),2)
        self.assertFalse(any(c[:2]==["docker","compose"] and c[3]=="fixture-dev" for c in self.calls))

    def test_missing_aggregate_python_coverage(self):
        doc, configs = self.split_stages()
        doc["stages"].pop()
        with self.assertRaisesRegex(ValueError, "missing installed Python verification across"):
            f.execute_stages(doc,lambda m:configs[m["compose"][3]],self.python,self.npm,self.calls.append)
        self.assertEqual(self.calls, [])

    def test_global_dependency_mount_consumer_fence(self):
        ident = "b"*64
        used = [{"Type":"volume","Name":"fixture-dev_python-deps"}]
        row = lambda project, service: "\t".join(map(json.dumps,(project,service,used)))
        def read_other(cmd):
            return ident if cmd[1]=="ps" else row("other-project","worker")
        with self.assertRaisesRegex(ValueError,"outside the refresh claim"):
            f.guard_dependency_consumers(self.mapping,self.config,read_other,allow_selected=True)
        def read_own(cmd):
            return ident if cmd[1]=="ps" else row("fixture-dev","api")
        f.guard_dependency_consumers(self.mapping,self.config,read_own,allow_selected=True)
        with self.assertRaisesRegex(ValueError,"outside the refresh claim"):
            f.guard_dependency_consumers(self.mapping,self.config,read_own,allow_selected=False)
        f.guard_dependency_consumers(self.mapping,self.config,lambda _: "",allow_selected=False)

    def test_native_sdk_pin_required_for_selected_full_extra_not_optional_lock_presence(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            lock = root/"uv.lock"
            fixture = """version = 1
[[package]]
name = "project"
version = "1.0.0"
source = { editable = "." }
dependencies = [{ name = "django-cfg", extra = ["full"] }]
[[package]]
name = "django-cfg"
version = "2.4.156"
[[package]]
name = "openrouter"
version = "1.3.244"
[[package]]
name = "jsonpath-python"
version = "1.1.6"
"""
            lock.write_text(fixture)
            automatic,pins = f.python_lock_checks(root,".",[self.mapping])
            self.assertEqual(automatic, {"openrouter":"1.3.244","jsonpath-python":"1.1.6"})
            self.assertEqual(pins,automatic)
            lock.write_text(fixture.replace('extra = ["full"]','extra = ["rq"]'))
            self.assertEqual(f.python_lock_checks(root,".",[self.mapping]),({},{}))
            self.mapping["verify"][0]["python_packages"]=["openrouter"]
            automatic,pins=f.python_lock_checks(root,".",[self.mapping])
            self.assertEqual(automatic,{})
            self.assertEqual(pins,{"openrouter":"1.3.244","jsonpath-python":"1.1.6"})
            lock.write_text(fixture.split('[[package]]\nname = "openrouter"')[0])
            with self.assertRaisesRegex(ValueError,"missing or ambiguous locked Python package"):
                f.python_lock_checks(root,".",[self.mapping])

    def test_installed_native_sdk_check_rejects_missing_stale_and_shadowed(self):
        import os,sys
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            cfg=root/"django_cfg-2.4.156.dist-info";cfg.mkdir()
            (cfg/"METADATA").write_text("Name: django-cfg\nVersion: 2.4.156\n")
            sdk=root/"openrouter-1.3.244.dist-info";sdk.mkdir()
            meta=sdk/"METADATA";meta.write_text("Name: openrouter\nVersion: 1.3.243\n")
            args=[sys.executable,"-c",f.PY_CHECK,"2.4.156",json.dumps({"openrouter":"1.3.244"})]
            env={**os.environ,"PYTHONPATH":d}
            self.assertNotEqual(subprocess.run(args,env=env,capture_output=True).returncode,0)
            meta.write_text("Name: openrouter\nVersion: 1.3.244\n")
            self.assertNotEqual(subprocess.run(args,env=env,capture_output=True).returncode,0)
            pkg=root/"openrouter";pkg.mkdir();(pkg/"__init__.py").write_text("")
            self.assertIn("openrouter 1.3.244",subprocess.check_output(args,env=env,text=True))
            shadow=root/"shadow";shadow.mkdir();(shadow/"openrouter.py").write_text("")
            self.assertNotEqual(subprocess.run(args,env={**env,"PYTHONPATH":str(shadow)+os.pathsep+d},capture_output=True).returncode,0)


    def probe_reader(self, *, drift=False, changed=False, unavailable=False):
        counters={}
        ids={"api":["a"*64,"b"*64],"site":["c"*64]}
        by_id={ident:service for service,items in ids.items() for ident in items}
        def read(cmd):
            self.calls.append(cmd)
            if cmd[:2]==["docker","compose"]:
                self.assertIn("ps",cmd)
                service=cmd[-1]
                return "\n".join(ids[service])
            if cmd[:2]==["docker","inspect"]:
                rows=[]
                for ident in cmd[4:]:
                    service=by_id[ident]
                    n=counters.get(ident,0)
                    counters[ident]=n+1
                    started="2026-12-05T02:00:00Z" if not changed or n==0 else "2026-12-05T02:01:00Z"
                    rows.append("\t".join(map(json.dumps,(ident,"sha256:"+"d"*64,"running",started,"fixture-dev",service))))
                return "\n".join(rows)
            if cmd[:2]==["docker","exec"]:
                if unavailable:raise subprocess.CalledProcessError(1,cmd)
                ident=cmd[2]
                if by_id[ident]=="api":
                    return json.dumps([{"package":"django-cfg","expected":self.python,
                        "actual":"2.4.139" if drift and ident=="b"*64 else self.python,
                        "status":"DRIFT" if drift and ident=="b"*64 else "MATCH"}])
                return json.dumps([{"member":p,"package":n,"expected":v,"actual":v,"status":"MATCH"} for p,n,v in self.npm])
            self.fail("unexpected command "+repr(cmd))
        return read

    def test_drift_check_all_running_replicas_no_mutation(self):
        report=f.check_running_stages(self.mapping,lambda _:(self.config,self.running),
            self.python,self.npm,self.probe_reader(drift=True))
        self.assertEqual(report["status"],"DRIFT")
        self.assertFalse(report["mutation"])
        self.assertFalse(report["stage_acceptance"])
        self.assertEqual(len(report["services"][0]["containers"]),2)
        self.assertEqual(report["services"][0]["containers"][1]["packages"][0]["actual"],"2.4.139")
        self.assertEqual(sum(c[:2]==["docker","exec"] for c in self.calls),3)
        self.assertTrue(all(c[1] in ("compose","inspect","exec") for c in self.calls))

    def test_drift_check_restart_or_missing_probe_is_unknown(self):
        for kwargs in ({"changed":True},{"unavailable":True}):
            result=f.check_running_stages(self.mapping,lambda _:(self.config,self.running),
                self.python,self.npm,self.probe_reader(**kwargs))
            self.assertEqual(result["status"],"UNKNOWN")
            self.assertTrue(all(r["status"]=="UNKNOWN" and not r["containers"] for r in result["services"]))

    def test_drift_check_stopped_stage_not_probed_or_green(self):
        doc, configs = self.split_stages()
        report=f.check_running_stages(doc,lambda m:configs[m["compose"][3]], self.python,self.npm,self.probe_reader())
        self.assertEqual(report["status"],"PARTIAL")
        self.assertEqual({r["service"]:r["status"] for r in report["services"]},{"site":"MATCH","api":"NOT_CHECKED"})
        self.assertEqual(sum(c[:2]==["docker","exec"] for c in self.calls),1)
        self.assertTrue(all("fixture-integration" not in c for c in self.calls))

    def test_invalid_probe_results_are_not_green(self):
        expected=[{"package":"django-cfg","expected":self.python}]
        for row in (
            {"package":"django-cfg","expected":self.python,"actual":"2.4.139","status":"MATCH"},
            {"package":"django-cfg","expected":self.python,"actual":"private metadata","status":"DRIFT"},
            {"package":"django-cfg","expected":self.python,"actual":self.python,"status":"MATCH","other":"private"},
        ):
            with self.subTest(row=row["status"]),self.assertRaises(ValueError):
                f.validated_probe(json.dumps([row]),expected)

    def test_python_report_actual_metadata_drift_and_missing(self):
        import os,sys
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); cfg=root/"django_cfg-2.4.150.dist-info"; cfg.mkdir()
            (cfg/"METADATA").write_text("Name: django-cfg\nVersion: 2.4.150\n")
            args=[sys.executable,"-B","-c",f.PY_CHECK,"2.4.156",json.dumps({"openrouter":"0.0.1"}),"--report"]  # a version nobody has: the interpreter may well have the package
            rows=json.loads(subprocess.check_output(args,env={**os.environ,"PYTHONPATH":d},text=True))
            self.assertEqual(rows[0],{"package":"django-cfg","expected":"2.4.156","actual":"2.4.150","status":"DRIFT"})
            self.assertEqual(rows[1]["status"],"DRIFT")


    def test_observation_hashes_declared_mapping_locks_and_member_manifests(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            (root/"django").mkdir()
            (root/"frontend/apps/site").mkdir(parents=True)
            config=root/"mapping.json"
            files={config:"{}",root/"django/uv.lock":"lock",
                root/"frontend/package.json":"{}",
                root/"frontend/apps/site/package.json":"{}",
                root/"frontend/pnpm-lock.yaml":"lock"}
            for path,content in files.items():path.write_text(content)
            before=f.observation_inputs(root,config,"django","frontend")
            self.assertEqual(set(before),{str(path.relative_to(root)) for path in files})
            (root/"frontend/apps/site/package.json").write_text('{"version":"1.0.1"}')
            self.assertNotEqual(before,f.observation_inputs(root,config,"django","frontend"))




class OutsideRootTests(unittest.TestCase):
    def test_runtime_config_outside_the_project_root_is_hashed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"project"; (root/"django").mkdir(parents=True)
            (root/"django"/"uv.lock").write_text("lock\n")
            config=Path(tmp)/"shared"/"framework-runtime.json"; config.parent.mkdir()
            config.write_text("{}\n")
            inputs=f.observation_inputs(root,config,"django","")
            self.assertIn(os.path.join("..","shared","framework-runtime.json"),inputs)
            self.assertIn(os.path.join("django","uv.lock"),inputs)

    def test_unknown_check_states_its_reason(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=subprocess.run(["python3",str(Path(__file__).with_name('framework-images.py')),"check",
                              "--config","missing.json","--project",tmp],capture_output=True,text=True)
            self.assertEqual(r.returncode,2)
            doc=json.loads(r.stdout)
            self.assertEqual(doc["status"],"UNKNOWN")
            self.assertIn("missing.json",doc["reason"])
            self.assertIn("runtime check UNKNOWN",r.stderr)


if __name__ == '__main__':
    unittest.main()
