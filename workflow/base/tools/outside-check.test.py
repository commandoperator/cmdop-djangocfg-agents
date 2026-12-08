"""outside-check: verdicts per status, secret admin path never printed (no network)."""
import contextlib
import importlib.util
import io
import json
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("outside_check", Path(__file__).with_name("outside-check.py"))
oc = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(oc)

SECRET = "/very-private-ops-7f3a/"


def run(statuses, *args, env=None):
    seen = []

    def fetch(url, timeout):
        seen.append(url)
        for frag, st in statuses.items():
            if frag in url:
                return st
        return 404

    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = oc.main(list(args), fetch=fetch, env=env or {})
    return code, out.getvalue(), seen


class OutsideCheckTests(unittest.TestCase):
    def test_all_404_passes(self):
        code, out, seen = run({}, "--host", "api.example.com")
        self.assertEqual(code, 0)
        self.assertTrue(all(u.startswith("https://api.example.com/") for u in seen))
        self.assertIn("/cfg/openapi/cfg/schema/", json.loads(out)["hosts"]["https://api.example.com"])

    def test_login_redirect_is_a_finding(self):
        code, out, _ = run({"/admin/": 302}, "--host", "api.example.com")
        self.assertEqual(code, 1)
        self.assertIn("https://api.example.com /admin/ 302", json.loads(out)["findings"])

    def test_schema_200_is_a_finding(self):
        code, _, _ = run({"/cfg/openapi/cfg/schema/": 200}, "--host", "api.example.com")
        self.assertEqual(code, 1)

    def test_secret_admin_path_is_probed_but_never_printed(self):
        code, out, seen = run({SECRET: 302}, "--host", "api.example.com", "--admin-path-env", "ADMIN_PATH",
                              env={"ADMIN_PATH": SECRET.strip("/")})
        self.assertEqual(code, 1)
        self.assertIn("https://api.example.com" + SECRET, seen)
        self.assertNotIn("very-private", out)
        self.assertIn("$ADMIN_PATH", json.loads(out)["hosts"]["https://api.example.com"])

    def test_basic_auth_401_only_when_allowed(self):
        self.assertEqual(run({"/admin/": 401}, "--host", "h.example")[0], 1)
        self.assertEqual(run({"/admin/": 401}, "--host", "h.example", "--allow-basic-auth")[0], 0)

    def test_unreachable_host_fails(self):
        code, out, _ = run({"": "URLError"}, "--host", "h.example")
        self.assertEqual(code, 1)

    def test_unset_admin_env_is_a_usage_error(self):
        with self.assertRaises(SystemExit) as cm, contextlib.redirect_stderr(io.StringIO()):
            run({}, "--host", "h.example", "--admin-path-env", "NOPE")
        self.assertEqual(cm.exception.code, 2)

    def test_credentials_in_host_refused(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            run({}, "--host", "https://u:p@h.example")


def container(labels=None, binds=None, privileged=False, name="/app-django-1"):
    return {"Name": name, "Config": {"Labels": labels or {}},
            "HostConfig": {"PortBindings": binds or {}, "Privileged": privileged}}


GOOD_RB = {"production_mode": True, "admin_enabled": True, "private_admin_hosts_set": True,
           "admin_hosts_in_allowed_hosts": True, "admin_hosts_https_csrf": True, "host_guard_middleware": True,
           "forwarded_host_not_trusted": True, "secure_session_cookie": True, "secure_csrf_cookie": True,
           "w011": False, "w013": False}


class ServerContainerTests(unittest.TestCase):
    def test_loopback_binding_and_public_api_router_pass(self):
        info = container({"traefik.http.routers.api.rule": "Host(`api.example.com`) && PathPrefix(`/api/`)",
                          "cmdop.preview.name": "ops", "SECRET_LIKE": "never-printed"},
                         {"8000/tcp": [{"HostIp": "127.0.0.1", "HostPort": "29464"}]})
        rep, findings = oc.container_findings(info, require_preview=True)
        self.assertEqual(findings, [])
        self.assertTrue(rep["loopback_only_ports"])
        self.assertNotIn("never-printed", json.dumps(rep))

    def test_public_binding_privileged_and_admin_router_fail(self):
        info = container({"traefik.http.routers.adm.rule": "Host(`api.example.com`) && PathPrefix(`/admin/`)"},
                         {"8000/tcp": [{"HostIp": "", "HostPort": "8000"}]}, privileged=True)
        _, findings = oc.container_findings(info)
        self.assertIn("app-django-1: published on 8000/tcp@0.0.0.0", findings)
        self.assertIn("app-django-1: privileged", findings)
        self.assertIn("app-django-1: router adm routes an operator path", findings)

    def test_loopback_operator_router_is_fine_and_preview_required_only_on_request(self):
        info = container({"traefik.http.routers.ops.rule": "Host(`127.0.0.1`) && PathPrefix(`/admin/`)"})
        self.assertEqual(oc.container_findings(info)[1], [])
        self.assertIn("app-django-1: no cmdop.preview.name label", oc.container_findings(info, True)[1])


class ServerDjangoTests(unittest.TestCase):
    def test_readback_parsing_and_good_settings(self):
        out = "noise\nOUTSIDE_CHECK_READBACK " + json.dumps(GOOD_RB) + "\n"
        rb = oc.django_readback("c", run=lambda *a, **k: out)
        self.assertEqual(oc.django_findings("c", rb), [])

    def test_w011_is_tolerated_only_with_private_hosts(self):
        self.assertEqual(oc.django_findings("c", dict(GOOD_RB, w011=True)), [])
        bad = dict(GOOD_RB, w011=True, private_admin_hosts_set=False)
        self.assertTrue(any("W011" in f for f in oc.django_findings("c", bad)))

    def test_networks_only_admin_needs_no_host_checks(self):
        rb = dict(GOOD_RB, private_admin_hosts_set=False, admin_hosts_in_allowed_hosts=False,
                  admin_hosts_https_csrf=False, host_guard_middleware=False)
        self.assertEqual(oc.django_findings("c", rb), [])

    def test_forwarded_host_and_w013(self):
        f = oc.django_findings("c", dict(GOOD_RB, forwarded_host_not_trusted=False, w013=True))
        self.assertIn("c: forwarded_host_not_trusted is false", f)
        self.assertTrue(any("W013" in x for x in f))

    def test_unexpected_readback_schema_refused(self):
        with self.assertRaises(RuntimeError):
            oc.django_readback("c", run=lambda *a, **k: "OUTSIDE_CHECK_READBACK " + json.dumps({"x": True}))


class DirectOriginTests(unittest.TestCase):
    def test_forged_headers_must_still_get_404(self):
        def fetch(origin, path, headers, timeout):
            if path == "/admin/" and headers.get("X-Forwarded-Host") == "ops.private.example":
                return 302, "/admin/login/"
            return 404, None
        rep, findings = oc.direct_origin_report("http://127.0.0.1:8000", ["api.example.com"],
                                                ["ops.private.example"], [("/admin/", "/admin/")], 1, fetch)
        self.assertEqual(findings, ["direct api.example.com xfh-private0 /admin/ 302"])
        self.assertEqual(rep["api.example.com"]["plain /admin/"], 404)

    def test_disallowed_host_and_misdirected_count_as_refused(self):
        _, findings = oc.direct_origin_report("http://127.0.0.1:8000", ["api.example.com"], [],
                                              [("/admin/", "/admin/")], 1, lambda o, p, h, t: (421, None))
        self.assertEqual(findings, [])
        _, findings = oc.direct_origin_report("http://127.0.0.1:8000", ["api.example.com"], [],
                                              [("/admin/", "/admin/")], 1, lambda o, p, h, t: (200, None))
        self.assertEqual(len(findings), 3)  # plain, xff-loopback, xfh-private0

    def test_cli_server_only_run(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = oc.main(["--direct-origin", "http://127.0.0.1:8000", "--public-host", "api.example.com"],
                           raw=lambda o, p, h, t: (404, None))
        self.assertEqual(code, 0)
        self.assertNotIn("hosts", json.loads(out.getvalue()))

    def test_direct_origin_needs_public_host(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            oc.main(["--direct-origin", "http://127.0.0.1:8000"])


class SlashTwinTests(unittest.TestCase):
    def test_trailing_slash_redirect_is_followed(self):
        self.assertEqual(oc.slash_twin("https://h.example/admin/", "/admin"), "https://h.example/admin")
        self.assertEqual(oc.slash_twin("https://h.example/admin", "https://h.example/admin/"), "https://h.example/admin/")

    def test_other_redirects_are_not(self):
        self.assertIsNone(oc.slash_twin("https://h.example/admin/", "/admin/login/?next=/admin/"))
        self.assertIsNone(oc.slash_twin("https://h.example/admin/", "https://evil.example/admin"))
        self.assertIsNone(oc.slash_twin("http://h.example/admin/", "https://h.example/admin/"))
        self.assertIsNone(oc.slash_twin("https://h.example/admin/", None))


if __name__ == "__main__":
    unittest.main()
