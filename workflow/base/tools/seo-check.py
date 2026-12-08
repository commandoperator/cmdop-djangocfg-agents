"""Read-only SEO and deployment routing checks for one public site."""

from argparse import ArgumentParser
from dataclasses import dataclass
from datetime import date, datetime, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from xml.etree import ElementTree as ET

GOOGLEBOT = "Googlebot"
CACHE_AGENT = "Mozilla/5.0 (compatible; Django-CFG SEO cache check)"
DEFAULT_AI_TIERS = dict.fromkeys(
    ("GPTBot", "ClaudeBot", "Google-Extended", "Applebot-Extended", "CCBot", "Bytespider"), "deny",
) | dict.fromkeys(
    ("OAI-SearchBot", "Claude-SearchBot", "PerplexityBot", "ChatGPT-User", "Claude-User",
     "Perplexity-User", "Google-Agent"), "allow",
)
HTTP_LIMIT = 12 * 1024 * 1024
NOINDEX = re.compile(r"(?<![\w-])(?:noindex|none)(?![\w-])", re.I)


@dataclass(frozen=True)
class Response:
    status: int
    headers: dict
    body: str

    @property
    def noindex(self):
        return bool(NOINDEX.search(self.headers.get("x-robots-tag", "")))


@dataclass(frozen=True)
class Finding:
    status: str
    name: str
    detail: str


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch(url, user_agent=GOOGLEBOT):
    parts = urlsplit(url)
    safe_url = parts._replace(path=quote(parts.path, safe="/%:@!$&'()*+,;=-._~")).geturl()
    request = Request(safe_url, headers={"User-Agent": user_agent})
    try:
        with build_opener(_NoRedirect()).open(request, timeout=12) as response:
            raw = response.read(HTTP_LIMIT + 1)
            if len(raw) > HTTP_LIMIT:
                return Response(0, {}, "")
            return Response(response.status, dict((key.lower(), val) for key, val in response.headers.items()), raw.decode("utf-8", "replace"))
    except HTTPError as error:
        error.close()
        return Response(error.code, {}, "")
    except (OSError, URLError, ValueError):
        return Response(0, {}, "")


def checked_origin(value):
    parsed = urlsplit(value)
    if (
        parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username is not None
        or parsed.path not in ("", "/") or parsed.query or parsed.fragment
    ):
        raise ValueError("Production, staging and HOST must be absolute HTTP(S) origins")
    return f"{parsed.scheme}://{parsed.netloc}"


def origin_path(origin, path):
    if not path.startswith("/") or path.startswith("//") or "\\" in path or "#" in path:
        raise ValueError(f"Expected a site-relative path, received {path!r}")
    return origin + path


def site_path(url, origins):
    parsed = urlsplit(url)
    if f"{parsed.scheme}://{parsed.netloc}" not in origins or parsed.fragment:
        raise ValueError(f"URL is outside the configured site origins: {url}")
    path = parsed.path or "/"
    return path + (f"?{parsed.query}" if parsed.query else "")


class Metadata(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.canonical = []
        self.alternates = {}
        self.duplicate_languages = False
        self.meta = {}
        self.title = []
        self.structured = []
        self.invalid_json = False
        self._in_title = False
        self._json = None
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "title":
            self._in_title = True
        if tag == "meta":
            name = (attrs.get("name") or attrs.get("property") or "").lower()
            value = attrs.get("content") or ""
            self.meta[name] = f"{self.meta[name]}, {value}" if name in self.meta else value
        if tag == "link" and attrs.get("href"):
            rel = (attrs.get("rel") or "").lower().split()
            if "canonical" in rel:
                self.canonical.append(attrs["href"])
            if "alternate" in rel and attrs.get("hreflang"):
                language = attrs["hreflang"].lower()
                self.duplicate_languages |= language in self.alternates
                self.alternates[language] = attrs["href"]
        if tag == "script" and (attrs.get("type") or "").lower() == "application/ld+json":
            self._json = []

    def handle_data(self, data):
        if self._in_title:
            self.title.append(data)
        if self._json is not None:
            self._json.append(data)

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag == "script" and self._json is not None:
            try:
                self.structured.extend(json_nodes(json.loads("".join(self._json))))
            except json.JSONDecodeError:
                self.invalid_json = True
            self._json = None

    @property
    def noindex(self):
        return any(NOINDEX.search(self.meta.get(name, "")) for name in ("robots", "googlebot"))


def json_nodes(value):
    if isinstance(value, list):
        for entry in value:
            yield from json_nodes(entry)
    elif isinstance(value, dict):
        yield value
        if "@graph" in value:
            yield from json_nodes(value["@graph"])


def supports_type(metadata, type_name, fields):
    for node in metadata.structured:
        types = node.get("@type")
        if type_name in (types if isinstance(types, list) else [types]) and all(
            field in node and node[field] not in (None, "", [], {}) for field in fields
        ):
            return True
    return False


def robots_rules(body):
    groups = {}
    agents = []
    sitemaps = []
    started = False
    for line in body.splitlines():
        key, delimiter, value = line.split("#", 1)[0].partition(":")
        if not delimiter:
            continue
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent" and value:
            if started:
                agents = []
                started = False
            agents.append(value.lower())
        elif key in ("allow", "disallow") and agents:
            started = True
            if value:
                for agent in agents:
                    groups.setdefault(agent, []).append((key, value))
        elif key == "sitemap":
            sitemaps.append(value)
    return groups, sitemaps


def robots_allows(rules, path):
    best = (0, True)
    for action, pattern in rules:
        regex = re.escape(pattern.removesuffix("$")).replace(r"\*", ".*")
        if pattern.endswith("$"):
            regex += "$"
        if re.match(regex, path):
            best = max(best, (len(pattern.replace("*", "").removesuffix("$")), action == "allow"))
    return best[1]


def parse_sitemap(body):
    if re.search(r"<!DOCTYPE|<!ENTITY", body, re.I):
        raise ValueError("Sitemap declarations are unsupported")
    root = ET.fromstring(body)
    if root.tag.rsplit("}", 1)[-1] not in ("sitemapindex", "urlset"):
        raise ValueError("Expected a sitemap index or a URL set")
    rows = [
        ((row.findtext("{*}loc") or "").strip(), (row.findtext("{*}lastmod") or "").strip())
        for row in root
    ]
    if not rows or any(not url for url, _ in rows):
        raise ValueError("Empty sitemap or missing location")
    return root.tag.rsplit("}", 1)[-1], rows


def valid_lastmod(value):
    try:
        if len(value) == 10:
            date.fromisoformat(value)
        else:
            parsed = datetime.fromisoformat(value)
            if parsed.tzinfo is None:
                return False
    except ValueError:
        return False
    return True


def labels_for(service):
    labels = service.get("labels") or {}
    if isinstance(labels, list):
        labels = dict(label.split("=", 1) for label in labels if "=" in label)
    return labels


def gateway_rule_allowed(rule, gateways):
    # Accept a single exact Host and one literal Path/PathPrefix joined by AND.
    match = re.fullmatch(
        r"\s*Host\(`([^`]+)`\)\s*&&\s*(Path|PathPrefix)\(`([^,`]+)`\)\s*",
        rule,
    )
    if not match:
        return False
    host, kind, path = match.groups()
    if not path.startswith("/") or path == "/" or "//" in path or ".." in path:
        return False
    if kind == "PathPrefix" and not path.endswith("/"):
        return False
    return any(path == allowed or (allowed.endswith("/") and path.startswith(allowed))
               for allowed in gateways.get(host.lower(), ()))


def inspect_api(config, compose):
    services = compose.get("services") or {}
    django = set(config["django_services"])
    aliases = set(django)
    for name in django & services.keys():
        for key in labels_for(services[name]):
            match = re.match(r"traefik\.(?:http|tcp|udp)\.services\.([^.]+)\.", key)
            if match:
                aliases.add(match[1])
    for name in sorted(django - services.keys()):
        yield Finding("FAIL", f"API exposure {name}", "Django service is absent from deployment config")
    for name, service in services.items():
        labels = labels_for(service)
        routes = {key.rsplit(".", 1)[0]: value for key, value in labels.items()
                  if re.fullmatch(r"traefik\.(http|tcp|udp)\.routers\.[^.]+\.rule", key)}
        linked = {
            key.rsplit(".", 1)[0] for key, value in labels.items()
            if key.startswith("traefik.") and key.endswith(".service")
            and str(value).split("@", 1)[0] in aliases
        }
        if name not in django and not linked:
            continue
        failures = []
        if name in django:
            if service.get("network_mode") == "host":
                failures.append("host network")
            for port in service.get("ports") or ():
                if not isinstance(port, dict) or port.get("host_ip") not in ("127.0.0.1", "::1"):
                    failures.append("externally published port")
            if str(labels.get("traefik.enable", "")).lower() == "true" and not routes:
                failures.append("default Traefik router")
        enabled = str(labels.get("traefik.enable", "")).lower() != "false"
        for router in sorted(routes.keys() if name in django else linked) if enabled else ():
            rule = routes.get(router, "")
            if not router.startswith("traefik.http.") or not gateway_rule_allowed(rule, config.get("gateway", {})):
                failures.append(f"{router} is outside the gateway allow-list")
        yield Finding(
            "FAIL" if failures else "PASS", f"API exposure {name}",
            ", ".join(failures) or "only declared gateway routes",
        )


def run(config, selected, get, compose, sample=20):
    production = checked_origin(config["production"])
    staging = checked_origin(config["staging"]) if config.get("staging") else None
    origins = {item for item in (production, staging) if item}
    if staging is not None and staging == production:
        raise ValueError("Production and staging must use different origins")
    if selected not in origins:
        raise ValueError("HOST must match the configured production or staging origin")
    if not 1 <= sample <= 100:
        raise ValueError("Sitemap sample must be between 1 and 100")
    if set(config["missing_paths"]) != {"missing", "non_ascii", "deleted"}:
        raise ValueError("Declare missing, non_ascii and deleted URL probes")
    if not config["page_types"] or not config["django_services"]:
        raise ValueError("Declare page types and Django deployment services")
    if not config["render_paths"]:
        raise ValueError("Declare representative render paths")
    findings = []
    responses = {}

    def check(ok, name, detail, advisory=False):
        findings.append(Finding("PASS" if ok else ("WARN" if advisory else "FAIL"), name, str(detail)))

    def response(path, host=selected):
        url = origin_path(host, path)
        if url not in responses:
            responses[url] = get(url, GOOGLEBOT)
        return responses[url]

    def indexed(reply, meta):
        return reply.status == 200 and not meta.noindex and reply.noindex == (selected == staging)

    url = origin_path(selected, config["cache_path"])
    cache_header = config.get("cache_header", "cf-cache-status").lower()
    first, second = (get(url, CACHE_AGENT), get(url, CACHE_AGENT))
    check(
        first.status == second.status == 200
        and first.headers.get(cache_header, "").upper() == "MISS"
        and second.headers.get(cache_header, "").upper() == "HIT"
        and all("set-cookie" not in item.headers and "no-store" not in item.headers.get("cache-control", "").lower()
                and "s-maxage=" in item.headers.get("cache-control", "").lower() for item in (first, second)),
        "public cache", f"{first.headers.get(cache_header, 'missing')} → {second.headers.get(cache_header, 'missing')}",
    )

    robots = response("/robots.txt")
    groups, sitemaps = robots_rules(robots.body)
    wildcard = groups.get("*", [])
    render_paths = ["/", "/_next/static/", *config["render_paths"]]
    check(robots.status == 200 and all(robots_allows(wildcard, path) for path in render_paths)
          and ("disallow", "/") not in wildcard, "robots wildcard and render paths", "public rendering allowed")
    check(bool(sitemaps), "robots sitemap", "sitemap advertised")
    for agent, policy in (DEFAULT_AI_TIERS | config.get("ai_tiers", {})).items():
        if policy not in {"allow", "deny"}:
            raise ValueError(f"Unknown robots policy for {agent}")
        rules = groups.get(agent.lower(), wildcard)
        expected = (robots_allows(rules, "/") and all(robots_allows(rules, p) for p in render_paths)) if policy == "allow" else ("disallow", "/") in rules and not any(action == "allow" for action, _ in rules)
        check(expected, f"robots AI {agent}", policy)

    def sitemap_tree(url, visited, child=False):
        path = site_path(url, origins)
        if path in visited:
            raise ValueError("Duplicate or cyclic sitemap")
        visited.add(path)
        sitemap = response(path)
        if sitemap.status != 200:
            raise ValueError(f"HTTP {sitemap.status}")
        kind, rows = parse_sitemap(sitemap.body)
        if len(rows) > 50_000:
            raise ValueError("Sitemap exceeds 50,000 entries")
        check(kind == ("urlset" if child else "sitemapindex"), "sitemap structure", url)
        if kind == "sitemapindex" and not child:
            for child_url, _ in rows:
                sitemap_tree(child_url, visited, child=True)
        elif kind == "urlset":
            # Spread deterministic samples across the file instead of only reading the first URLs.
            indices = [i * len(rows) // min(sample, len(rows)) for i in range(min(sample, len(rows)))]
            for i in indices:
                item, lastmod = rows[i]
                item_path = site_path(item, {production})
                result = response(item_path)
                meta = Metadata(result.body)
                check(indexed(result, meta) and meta.canonical == [item], "sitemap URL", f"{result.status} {item}")
                check(valid_lastmod(lastmod), "sitemap lastmod", item)

    visited = set()
    for sitemap in sitemaps:
        try:
            sitemap_tree(sitemap, visited)
        except (ValueError, ET.ParseError) as error:
            check(False, "sitemap fetch", f"{sitemap} · {error}")

    for name, spec in config["page_types"].items():
        path = spec["path"]
        result = response(path)
        meta = Metadata(result.body)
        image = urlsplit(meta.meta.get("og:image", ""))
        canonical = origin_path(production, path)
        check(
            indexed(result, meta) and meta.canonical == [canonical] and bool("".join(meta.title).strip())
            and bool(meta.meta.get("description", "").strip())
            and f"{image.scheme}://{image.netloc}" == production and bool(image.path),
            f"metadata {name}", canonical,
        )
        schema = spec.get("json_ld", {})
        check(bool(schema) and not meta.invalid_json and all(
            supports_type(meta, kind, fields) for kind, fields in schema.items()
        ), f"structured data {name}", ", ".join(schema))

    locales = {language.lower(): path for language, path in config.get("locales", {}).items()}
    if locales:
        alternates = {language: origin_path(production, path) for language, path in locales.items()}
        default_locale = config.get("default_locale", next(iter(locales))).lower()
        if default_locale not in locales:
            raise ValueError("default_locale must appear in locales")
        alternates["x-default"] = alternates[default_locale]
        for language, path in locales.items():
            result = response(path)
            meta = Metadata(result.body)
            check(indexed(result, meta) and meta.canonical == [alternates[language]]
                  and not meta.duplicate_languages and meta.alternates == alternates,
                  f"hreflang {language}", path)

    for name, path in config["missing_paths"].items():
        if name == "deleted" and path is None:
            findings.append(Finding("BLOCKED", "missing URL deleted", "A known-deleted record URL is required"))
            continue
        result = response(path)
        check(result.status in (404, 410), f"missing URL {name}", f"{result.status} {path}")

    live = response("/", production)
    check(live.status == 200 and not live.noindex and not Metadata(live.body).noindex, "production indexing", production)
    if staging:
        candidate = response("/", staging)
        check(candidate.status == 200 and candidate.noindex, "staging noindex", staging)
    else:
        check(False, "staging noindex", "No staging origin declared", advisory=True)

    findings.extend(inspect_api(config, compose))
    return findings


def compose_config(paths):
    command = ["docker", "compose"]
    for path in paths:
        command.extend(["-f", path])
    result = subprocess.run(
        [*command, "config", "--format", "json"], check=True, capture_output=True, text=True, timeout=45,
    )
    return json.loads(result.stdout)


def markdown(host, findings):
    def cell(value):
        return str(value).replace("\r", "").replace("\n", " ").replace("|", "\\|")

    lines = [f"# SEO check for {host}", "", "| Verdict | Check | Evidence |", "| --- | --- | --- |"]
    lines.extend(f"| {cell(item.status)} | {cell(item.name)} | {cell(item.detail)} |" for item in findings)
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="seo.check.json")
    parser.add_argument("--host", required=True, help="Configured production or staging HTTP(S) origin")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--sample", type=int, default=20)
    args = parser.parse_args(argv)
    try:
        config = json.loads(Path(args.config).read_text())
        origin = checked_origin(args.host)
        files = config.get("compose_files")
        if not isinstance(files, list) or not files:
            raise ValueError("Declare compose_files in the SEO check configuration")
        findings = run(config, origin, fetch, compose_config(files), args.sample)
    except subprocess.SubprocessError:
        findings = [Finding("FAIL", "API exposure", "Could not read Compose deployment config")]
    except (OSError, ValueError, KeyError, TypeError) as error:
        findings = [Finding("FAIL", "SEO check configuration", f"{type(error).__name__}: {error}")]
    report = markdown(args.host, findings)
    output = args.output or Path("@seo/reports") / (
        datetime.now(timezone.utc).strftime("%Y-%m-%d-%H%M%S") + "-seo-check.md"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        with output.open("x", encoding="utf-8") as file:
            file.write(report)
    except FileExistsError:
        print(f"Report already exists: {output}")
        return 1
    print(report, end="")
    print(f"Report: {output}")
    return int(any(item.status in {"FAIL", "BLOCKED"} for item in findings))


if __name__ == "__main__":
    raise SystemExit(main())
