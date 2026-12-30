#!/usr/bin/env python3
"""Check that private operator surfaces (admin, schemas, dashboards) are closed: from outside, and on the server.

Outside part (`--host`, run from a laptop or CI, never on the host itself): for every host it requests the admin path
(read from the environment variable named by --admin-path-env, never printed: the output shows the variable name),
/admin/, the Django-CFG operator, schema and dashboard paths, and every --path. Redirects are not followed (a 302 to
a login page is a finding), except a same-origin redirect that only adds or drops the trailing slash: the target's
answer counts. Pass: 404 (or 401 with --allow-basic-auth, while the private path is not verified yet); anything
else fails, and so does a host that cannot be reached (nothing was verified).

Server part (run on the host; read-only, Docker and HTTP only, lifted from one project's operator gate):
- `--container NAME`: published ports bind loopback only, not privileged, no Traefik router rule that routes an
  operator path, CMDOP preview label reported (required with --require-preview);
- `--django NAME`: the running Django settings, as booleans only: production mode, admin enabled, private admin
  hosts set and present in ALLOWED_HOSTS and CSRF_TRUSTED_ORIGINS (https), host-guard middleware, forwarded Host
  not trusted, secure session and CSRF cookies, and whether W011/W013 fire (W011 is reported, not failed, when the
  admin is held to private hosts);
- `--direct-origin URL --public-host H`: the same paths straight at the origin (bypassing the edge) with Host H,
  also with forged X-Forwarded-For/X-Real-IP 127.0.0.1 and X-Forwarded-Host set to each --private-host: all refused
  (404, or 400 DisallowedHost / 421 misdirected: the foreign Host never reaches a view).

Prints JSON: status codes and booleans only; no bodies, headers, env values or secret paths. Stdlib only.

Usage: outside-check.py [--host H ...] [--admin-path-env NAME] [--path P ...] [--allow-basic-auth]
       [--container NAME ...] [--django NAME] [--require-preview]
       [--direct-origin URL --public-host H ... [--private-host P ...]]
Exit: 0 all closed, 1 a finding, 2 usage.
"""
import argparse
import http.client
import re
import subprocess
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

# Django-CFG operator surfaces (django_cfg.core.operator_exposure.PROBE_PATHS) plus the common schema paths.
DEFAULT_PATHS = (
    "/admin/", "/cfg/admin/", "/cfg/admin/dashboard/", "/django-rq/", "/django-rq/metrics/", "/metrics/",
    "/healthz/ready/", "/healthz/ready/drf/", "/cfg/realtime/admin/",
    "/cfg/openapi/cfg/schema/", "/cfg/openapi/cfg/docs/", "/cfg/openapi/cfg/redoc/",
    "/schema/", "/api/schema/", "/api/docs/",
)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _once(url, timeout):
    req = urllib.request.Request(url, method="GET", headers={"User-Agent": "outside-check"})
    try:
        with _OPENER.open(req, timeout=timeout) as r:
            return r.status, None
    except urllib.error.HTTPError as e:
        location = e.headers.get("Location") if e.headers else None
        e.close()
        return e.code, location
    except Exception as e:  # noqa: BLE001 - DNS, refused, TLS, timeout: nothing verified
        return type(e).__name__, None


def slash_twin(url, location):
    """The redirect target when it only adds or drops the trailing slash on the same origin, else None."""
    if not location:
        return None
    target = urllib.parse.urljoin(url, location)
    a, b = urllib.parse.urlsplit(url), urllib.parse.urlsplit(target)
    if (a.scheme, a.netloc) == (b.scheme, b.netloc) and a.path.rstrip("/") == b.path.rstrip("/") and a.path != b.path:
        return target
    return None


def status_of(url, timeout):
    """HTTP status, or the error class name when nothing answered.

    A same-origin redirect that only adds or drops the trailing slash (static sites, APPEND_SLASH) is followed once:
    the answer that counts is the target's. Every other redirect is reported as is.
    """
    status, location = _once(url, timeout)
    if isinstance(status, int) and 300 <= status < 400:
        twin = slash_twin(url, location)
        if twin:
            status, _ = _once(twin, timeout)
    return status


OPERATOR_PREFIXES = ("/admin", "/cfg/admin", "/django-rq", "/metrics", "/cfg/openapi", "/cfg/realtime/admin",
                     "/healthz/ready")
LOOPBACK = {"127.0.0.1", "::1", "localhost"}
# At the origin a foreign Host is refused before routing: Django DisallowedHost 400, a gateway's 421, or 404.
DIRECT_REFUSED = {400, 404, 421}
_PATH_PREFIX = re.compile(r"(?:PathPrefix|Path)\(`([^`]*)`\)")
_HOST_RULE = re.compile(r"Host\(([^)]*)\)")

READBACK = r"""
import json
from django.conf import settings
from django.core import checks
from django_cfg.core.admin_access import get_admin_access
from django_cfg.core.state.registry import get_current_config
c = get_current_config(); a = get_admin_access()
op = list(getattr(getattr(c, 'operator_access', None), 'hosts', ()) or ())
hosts = list(getattr(a, 'hosts', ()) or ()) or op
allowed = set(settings.ALLOWED_HOSTS)
def in_allowed(h):
    return '*' in allowed or h in allowed or (h.startswith('*.') and '.' + h[2:] in allowed)
ids = {m.id for m in checks.run_checks(include_deployment_checks=False)}
print('OUTSIDE_CHECK_READBACK ' + json.dumps({
    'production_mode': bool(getattr(c, 'is_production', not settings.DEBUG)),
    'admin_enabled': bool(a.enabled),
    'private_admin_hosts_set': bool(hosts),
    'admin_hosts_in_allowed_hosts': bool(hosts) and all(in_allowed(h) for h in hosts),
    'admin_hosts_https_csrf': bool(hosts) and all('https://' + h in settings.CSRF_TRUSTED_ORIGINS for h in hosts
                                                    if h not in ('localhost', '127.0.0.1', '::1')),
    'host_guard_middleware': any(m.endswith('AdminAccessMiddleware') for m in settings.MIDDLEWARE),
    'forwarded_host_not_trusted': not bool(getattr(settings, 'USE_X_FORWARDED_HOST', False)),
    'secure_session_cookie': bool(settings.SESSION_COOKIE_SECURE),
    'secure_csrf_cookie': bool(settings.CSRF_COOKIE_SECURE),
    'w011': 'django_cfg.W011' in ids,
    'w013': 'django_cfg.W013' in ids,
}, sort_keys=True))
"""
READBACK_KEYS = ("production_mode", "admin_enabled", "private_admin_hosts_set", "admin_hosts_in_allowed_hosts",
                 "admin_hosts_https_csrf", "host_guard_middleware", "forwarded_host_not_trusted",
                 "secure_session_cookie", "secure_csrf_cookie", "w011", "w013")


def docker(*args, timeout=30):
    """stdout of a docker command; raises RuntimeError without echoing output (it may carry env values)."""
    r = subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout)
    if r.returncode:
        raise RuntimeError(f"docker {args[0]} failed")
    return r.stdout


def inspect_container(name, run=docker):
    data = json.loads(run("inspect", name))
    if len(data) != 1:
        raise RuntimeError(f"{name}: not exactly one container")
    return data[0]


def container_findings(info, require_preview=False):
    """(report, findings) for one container: booleans and router names/hosts only, never env or label values."""
    name = info.get("Name", "?").lstrip("/")
    labels = info.get("Config", {}).get("Labels") or {}
    hc = info.get("HostConfig", {})
    binds = hc.get("PortBindings") or {}
    exposed = sorted(f"{port}@{b.get('HostIp') or '0.0.0.0'}" for port, bl in binds.items() for b in (bl or [])
                     if (b.get("HostIp") or "0.0.0.0") not in LOOPBACK)
    routers = {}
    for key, rule in labels.items():
        m = re.fullmatch(r"traefik\.http\.routers\.([^.]+)\.rule", key)
        if m:
            hosts = sorted(h.strip(" `") for grp in _HOST_RULE.findall(rule) for h in grp.split(","))
            prefixes = _PATH_PREFIX.findall(rule)
            operator = [p for p in prefixes if p.rstrip("/").startswith(OPERATOR_PREFIXES)]
            routers[m.group(1)] = {"hosts": hosts, "operator_paths": bool(operator)}
    report = {"loopback_only_ports": not exposed, "non_loopback_ports": exposed,
              "privileged": bool(hc.get("Privileged")), "preview_label": "cmdop.preview.name" in labels,
              "routers": routers}
    findings = [f"{name}: published on {p}" for p in exposed]
    if report["privileged"]:
        findings.append(f"{name}: privileged")
    findings += [f"{name}: router {r} routes an operator path" for r, v in routers.items()
                 if v["operator_paths"] and not set(v["hosts"]) <= LOOPBACK]
    if require_preview and not report["preview_label"]:
        findings.append(f"{name}: no cmdop.preview.name label")
    return report, findings


def django_readback(name, run=docker):
    out = run("exec", name, "python", "manage.py", "shell", "-c", READBACK, timeout=60)
    lines = [ln.split(" ", 1)[1] for ln in out.splitlines() if ln.startswith("OUTSIDE_CHECK_READBACK ")]
    if len(lines) != 1:
        raise RuntimeError(f"{name}: no readback")
    data = json.loads(lines[0])
    if set(data) != set(READBACK_KEYS) or any(type(v) is not bool for v in data.values()):
        raise RuntimeError(f"{name}: unexpected readback")
    return data


def django_findings(name, rb):
    must = ["production_mode", "forwarded_host_not_trusted", "secure_session_cookie", "secure_csrf_cookie"]
    if rb["admin_enabled"] and rb["private_admin_hosts_set"]:
        # The guard middleware is installed only where it has work (production with private hosts); with an
        # allowed_networks-only admin there are no hosts to check, and with neither W013 fires.
        must += ["host_guard_middleware", "admin_hosts_in_allowed_hosts", "admin_hosts_https_csrf"]
    findings = [f"{name}: {k} is false" for k in must if not rb[k]]
    if rb["w013"]:
        findings.append(f"{name}: W013 (admin without a private host or network allowlist)")
    if rb["w011"] and not rb["private_admin_hosts_set"]:
        findings.append(f"{name}: W011 (default /admin/ path, not held to private hosts)")
    return findings


def raw_status(origin_url, path, headers, timeout):
    """One request to the origin with exact headers (Host included); status or error class name."""
    p = urllib.parse.urlsplit(origin_url)
    cls = http.client.HTTPSConnection if p.scheme == "https" else http.client.HTTPConnection
    conn = cls(p.hostname, p.port, timeout=timeout)
    try:
        conn.putrequest("GET", path, skip_host=True, skip_accept_encoding=True)
        for k, v in headers.items():
            conn.putheader(k, v)
        conn.putheader("User-Agent", "outside-check")
        conn.endheaders()
        r = conn.getresponse()
        location = r.getheader("Location")
        r.read(0)
        return r.status, location
    except Exception as e:  # noqa: BLE001
        return type(e).__name__, None
    finally:
        conn.close()


def forged_variants(public_host, private_hosts):
    yield "plain", {"Host": public_host}
    yield "xff-loopback", {"Host": public_host, "X-Forwarded-For": "127.0.0.1", "X-Real-IP": "127.0.0.1"}
    for i, ph in enumerate(private_hosts or ["localhost"]):
        yield f"xfh-private{i}", {"Host": public_host, "X-Forwarded-Host": ph, "X-Forwarded-For": "127.0.0.1"}


def direct_origin_report(origin_url, public_hosts, private_hosts, probes, timeout, fetch=raw_status):
    report, findings = {}, []
    for host in public_hosts:
        row = {}
        for variant, headers in forged_variants(host, private_hosts):
            for label, path in probes:
                st, location = fetch(origin_url, path, headers, timeout)
                if isinstance(st, int) and 300 <= st < 400 and location:
                    twin = slash_twin(origin_url + path, location)
                    if twin:
                        st, _ = fetch(origin_url, urllib.parse.urlsplit(twin).path, headers, timeout)
                row[f"{variant} {label}"] = st
                if st not in DIRECT_REFUSED:
                    findings.append(f"direct {host} {variant} {label} {st}")
        report[host] = row
    return report, findings


def origin(host):
    if "://" not in host:
        host = "https://" + host
    p = urllib.parse.urlsplit(host)
    if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password:
        raise ValueError(f"bad --host {host!r}: http(s) origin without credentials")
    return f"{p.scheme}://{p.netloc}"


def normalize(path):
    path = "/" + path.strip().strip("/") + "/"
    return "/" if path == "//" else path


def main(argv=None, fetch=status_of, env=os.environ, run=docker, raw=raw_status):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--host", action="append", default=[])
    ap.add_argument("--admin-path-env", action="append", default=[],
                    help="name of an env variable holding a private admin path (value never printed)")
    ap.add_argument("--path", action="append", default=[])
    ap.add_argument("--allow-basic-auth", action="store_true")
    ap.add_argument("--timeout", type=float, default=7.0)
    ap.add_argument("--container", action="append", default=[], help="server: inspect this container (repeat)")
    ap.add_argument("--django", action="append", default=[], help="server: read back this Django container (repeat)")
    ap.add_argument("--require-preview", action="store_true")
    ap.add_argument("--direct-origin", help="server: the origin URL behind the edge, e.g. http://127.0.0.1:8000")
    ap.add_argument("--public-host", action="append", default=[])
    ap.add_argument("--private-host", action="append", default=[])
    a = ap.parse_args(argv)
    if not (a.host or a.container or a.django or a.direct_origin):
        ap.error("give --host (outside) and/or --container, --django, --direct-origin (server)")
    if a.direct_origin and not a.public_host:
        ap.error("--direct-origin needs --public-host")
    probes = []  # (label, path); a secret path is labelled by its variable name only
    for name in a.admin_path_env:
        value = env.get(name, "").strip()
        if not value:
            ap.error(f"env {name} is empty or unset")
        probes.append(("$" + name, normalize(value)))
    for p in (*DEFAULT_PATHS, *a.path):
        if all(normalize(p) != q for _, q in probes):
            probes.append((normalize(p), normalize(p)))
    ok = {404, 401} if a.allow_basic_auth else {404}
    try:
        origins = [origin(h) for h in a.host]
        direct = origin(a.direct_origin) if a.direct_origin else None
    except ValueError as e:
        ap.error(str(e))
    doc, findings = {"tool": "outside-check", "accepted": sorted(ok)}, []
    if origins:
        report = {}
        for o in origins:
            row = {}
            for label, path in probes:
                st = fetch(o + path, a.timeout)
                row[label] = st
                if st not in ok:
                    findings.append(f"{o} {label} {st}")
            report[o] = row
        doc["hosts"] = report
    if a.container:
        doc["containers"] = {}
        for name in a.container:
            try:
                rep, f = container_findings(inspect_container(name, run), a.require_preview)
            except (RuntimeError, ValueError, subprocess.TimeoutExpired, OSError) as e:
                rep, f = {"error": str(e)}, [f"{name}: not inspected ({e})"]
            doc["containers"][name] = rep
            findings += f
    if a.django:
        doc["django"] = {}
        for name in a.django:
            try:
                rb = django_readback(name, run)
                f = django_findings(name, rb)
            except (RuntimeError, ValueError, subprocess.TimeoutExpired, OSError) as e:
                rb, f = {"error": str(e)}, [f"{name}: no readback ({e})"]
            doc["django"][name] = rb
            findings += f
    if direct:
        rep, f = direct_origin_report(direct, a.public_host, a.private_host, probes, a.timeout, raw)
        doc["direct_origin"] = rep
        findings += f
    doc["result"] = "fail" if findings else "pass"
    doc["findings"] = findings
    print(json.dumps(doc, indent=1))
    return 1 if findings else 0

if __name__ == "__main__":
    sys.exit(main())
