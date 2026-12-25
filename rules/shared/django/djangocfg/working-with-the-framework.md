---
title: Working with the django-cfg Framework
status: current
version: "2.1"
audience: backend, platform, agents
last_reviewed: 2026-12-25
---

# Working with the django-cfg Framework

This service is a django-cfg project, not a Django project with a third-party
dependency. Use the framework deliberately where it owns configuration, app
registration, OpenAPI generation, RQ, admin, LLM, Telegram or MCP.

## In the framework or in this project

**In this project, by default.** The framework is not a dump for everything that could be shared: each addition
brings its dependencies, migrations and faults to every project that uses it. Ask for a change there only when

- something the framework already does is broken or lacks a small piece, or
- two projects need the same thing now, with the same meaning. Name both.

"It looks general", "somebody may need it one day" and "it would be off by default" are not reasons. Build it here as
one app that imports nothing else of the product; when a second project needs it, it
returns upstream with what you learned (`@workflow/base/upstream/work-returns-upstream.md`). What to do,
when, for whom and in which words stays in the project always.

## Local source paths

The framework checkout is the `projects/django-cfg` folder of your
django-cfg monorepo clone.

Run its alias setup once on a new machine, or again when an alias is stale:

```bash
bash ~/djangocfg/scripts/setup_alias.sh
```

It establishes three stable symlinks:

```text
~/djangocfg       -> the django-cfg Python package root (projects/django-cfg; source in src/django_cfg/)
~/djangocfg-docs  -> the public documentation content
~/djangocfg-ui    -> the shared frontend packages
```

**MUST NOT** replace those symlinks with copied documentation, or hard-code a
developer-specific absolute path into reusable configuration. The aliases exist
so that a page like [`admin/reference.md`](./admin/reference.md) can name a
path that resolves on every machine.

## Local versus PyPI dependency

The default dependency resolves `django-cfg[full]` from PyPI. To develop
against the local source:

```bash
make install-local
.venv/bin/python manage.py check
```

`make install-local` syncs from PyPI first, then installs the local package in
editable mode and **removes the copied package from `site-packages`** so the
editable `.pth` path wins — `uv` copies files into `site-packages` even for an
editable install, and the copy would otherwise shadow the link.

**MUST**: after `install-local`, invoke `.venv/bin/python` directly. `uv sync`
and `uv run` restore the PyPI resolution and silently undo the editable link. The
symptom is a framework command that vanished (`Unknown command: 'gen'` from
`make gen-ts`) or a fix that "stopped working"; `make install-local` restores it.
Run `make install` when returning to PyPI is what you actually want.

## The environment equals the lock

The lock is the only source of versions. A green run on other versions is a false gate.

- **Build every environment from the lock**: images with `uv sync --frozen --no-dev`, local and CI with
  `uv sync --frozen`, Node with `pnpm install --frozen-lockfile`. Never `pip install` a version by hand into a
  project environment. `uv pip install .` and `pip install -r` resolve afresh and ignore the lock: every image
  of the project counts, side services (parsers, crawlers, FastAPI workers) included, and each has its own
  `uv.lock`. *Observed 2026-12-08:* two projects' parser images resolved pydantic at build time with no lock.
- **A gate runs through `uv run` or `make test`** (they sync), or after
  `uv sync --frozen --inexact --all-extras --check` exits 0. Inside an image, check with the same selection
  flags the image was built with, for example `uv sync --frozen --inexact --no-dev --no-install-project --check`
  (`make venv-check VENV_CHECK_FLAGS="--no-dev --no-install-project"`). A bare `.venv/bin/python` without that check is not a
  gate. The one exception is the editable framework above (`make install-local`): it is for developing the
  framework, never the run that releases a project.
- **Stage 2 smoke prints what the application actually runs** (django-cfg, pydantic, pydantic-settings, Django)
  and compares it with the lock; a mismatch is red.
- **pydantic and pydantic-settings move as a pair** (2.14 with settings below 2.15 breaks at start).

*Observed 2026-12-08:* the framework's own tests ran two hours on pydantic 2.13 while the lock said 2.14: a bare
`.venv/bin/python` never syncs.

## Every LLM call carries a purpose

Since django-cfg 2.4.190 every `django_llm` call has a purpose, and one setting switches purposes off in any
process, before any network request and before a key is read. Use it instead of stub keys, code gates or
per-container switches: those cannot stop one kind of work inside a shared web or queue process.

- **Tag background work** with the shared top-level names: `ingestion`, `translation`, `analysis`, `search`,
  `enrichment`, `dedup`, `media`, `chat`; sub-purposes below them are free (`ingestion.telegram`). Wrap a job,
  command or view in `with llm_purpose("ingestion.sites"):` (also a decorator), or pass `purpose=` on the call.
  A plain thread starts with no purpose: wrap its target.
- **Pause with one line**: `LLM__PAUSED_PURPOSES='["ingestion"]'` pauses `ingestion` and every `ingestion.*`;
  restart the processes after changing it. A paused call raises `LLMPurposePaused`, is never retried and never
  falls back to another provider.
- **Token counting works offline.** An image behind the egress proxy puts the tokenizer files in
  `TIKTOKEN_CACHE_DIR` at build time instead of opening their download host; without them the framework falls
  back to an estimate (2.4.192), it no longer fails the call.
- **The switch governs only `django_llm` calls.** A service that calls a provider SDK directly (an `openai`
  client in a parser) is not paused by it: move the call to `django_llm`, or give a service that works only
  for paused work no working key at all (a stub key is the right default there).
- **Calls that name no purpose run as `default`.** A project that pauses work checks that the paused work really
  carries its purpose (one log line per purpose per day says what was refused).

- **Cap background spend with a daily budget** (2.4.192): `LLM__DAILY_BUDGET_USD='{"ingestion": 3, "*": 5}'`
  (prefix-aggregated, `*` is the project total; `chat` keeps its own ledger and takes no budget here). A spent
  budget refuses before the network with `LLMPurposeBudgetSpent` until 00:00 UTC; spend is counted in the
  database from the provider's reported cost (`migrate` after the upgrade). `manage.py llm_purposes --key-info`
  shows pauses, budgets, today's spend and the key's hash and limit. This replaces home-made spend guards and
  usage reports; remove `daily_budget_usd` from the configuration before rolling back below 2.4.192.

Reference: the framework's `django_llm` purposes page. Per-purpose keys come in a later release.

## A hang is diagnosed from one dump

Non-production API containers run with `PYTHONFAULTHANDLER=1`, so `kill -ABRT` on a hung worker prints every
thread's stack instead of leaving a restart and a guess. Keep the dump with the incident; names and paths only.
A smoke that creates records through a public, rate-limited form seeds fixtures instead, or two runs in a row
fail with 429 and look like a regression.

## Version baseline

Every project takes the current baseline in its next ordinary release (Production follows its own Stage 2); a
project below it says why in its plan. Practices updates this line after a framework release.

**Baseline (2026-12-08):** django-cfg 2.4.189 or later, pydantic 2.14.4 with pydantic-settings 2.16.4, Django
6.1.4, Python 3.12 or later (3.13 is in use). Moving from Django 5.2 is its own task, not part of an ordinary release.

**MCP OAuth crossing 2.4.186:** the consent step moved to the host route `/connect/mcp/authorize`. A project with
MCP OAuth that moves from below 2.4.186 takes, in the same release, `@djangocfg/widget-mcp` 0.4.50 or later and
layouts 2.1.696 or later, mounts `McpConsentPage` on that route and uses `McpSetupButton` (or its own page through
`MCPOAuthConfig.consent_url`); `cfg mcp-consent check` (2.4.191) confirms the route exists in the built frontend (with several brand
hosts and MCP OAuth on one, set `consent_url` to that host's page so the check tests the real target),
and the gate completes one MCP sign-in end to end.

## Logs, caches and generated code

- **Logging** is `logging.getLogger(__name__)`. `get_logger`, `DjangoLogger` and
  `DjangoCfgLogger` were removed in 2.3.392 with no alias; replace the call and
  drop the import.
- **django-cfg writes no log file and no cache inside the project tree.** Logs go
  to stdout as JSON. There is no `django.log` unless `DjangoConfig.logging.dir` /
  `DJANGO_CFG_LOG_DIR` is set (outside the tree); only a small bounded
  `monitor.log` may appear in `/var/log/<app>` or the per-user state dir. The `<cwd>/logs` and
  `<cwd>/.cache` fallbacks and the env vars `DJANGO_CFG_LOG_FILE`, `_LOG_ROTATE`,
  `_LOG_MAX_BYTES`, `_LOG_KEEP_DAYS` are gone; the cache directory is
  `cache_dir` / `DJANGO_CFG_CACHE_DIR`, else the per-user cache dir. A leftover
  `/app/logs` mount or `logs/` folder is dead weight: remove it.
- **Codegen** is `make gen` (the reference project) or the project's
  `make generate`. `make gen-api` and the DPoP code in the generated client are
  gone; regenerate after upgrading. What the TypeScript client reads from a
  view (auth, sign-in steps, realtime topics) is in
  [`../general/api-contracts-and-codegen.md`](../general/api-contracts-and-codegen.md).
- The framework logger is smart: it collapses identical repeats (never ERROR),
  masks secret-named fields, stamps a request id, and quiets third-party
  libraries. Call-site rules: `../general/logging-call-sites.md`. Policy for what
  to log and where it is read: `../general/observability-and-incidents.md`.

## Django 6.1.4 minimum

- **MUST** use Django 6.1.4 or a later qualified patch in the 6.1 series.
  The framework declares `django>=6.1.4,<6.2`; its consumer lock pins an
  exact registry version. Earlier lines are no longer a target for new
  development. Do not add new version fallbacks or keep a direct
  Django<6.0 cap. If the project declares Django separately, reconcile
  that requirement with the framework before solving.
- Verify the actual installed `django.get_version()` in the existing
  owned runtime, not only django-cfg's package version or lock metadata.
  Use the ordinary dependency, migration, application, rollback and stage
  gates. A framework release is not permission to replace a qualified
  immutable production/RC image.

- **MUST NOT** set `EMAIL_BACKEND` or any other `EMAIL_*` connection setting in
  a project, test settings included. On 6.1 `EmailConfig` emits `MAILERS`, and
  Django refuses `EMAIL_BACKEND` next to it; the test runner already swaps every
  mailer for locmem. A project that composes its own `MAILERS` uses
  `EmailConfig.to_mailer()`.
- **MUST NOT** pass `fail_silently` to `send_mail`, `EmailMessage.send` and the
  other Django mail calls: 6.1 deprecates it. Catch the error yourself.
- **`CheckConstraint(condition=...)`**, never `check=`: Django 6.0 removed it.
- `ADMINS` may be address strings (6.0+); read it through
  `modules.django_email.utils.get_admin_emails()`, not by unpacking pairs.

## Changing django-cfg itself

Rules for a change inside `~/djangocfg` (the package), not for a consumer:

- **No legacy, no deprecated aliases.** Delete the old name and migrate every
  caller in the same sweep (`get_logger`, the old `Icons` path and
  `modules/django_fastapi` went this way). **MUST NOT** leave a shim "for
  consumers": consumers are our own projects, and the sweep covers them.
- **Retired code goes to `@archive/django-cfg-src`** (repo root), out of
  `src/`, with its `@dev` trees. Archived code is not importable and not
  documented as available.
- **Prove a deletion by grep across every project**, not only django-cfg: `git grep -I -n` by
  class name and by module path. A `\b` in the pattern is a literal `b` for macOS git and
  returns nothing, so check a grep that finds zero against a name you know exists.
- **The facade is public.** `tests/test_public_api.py` compares
  `django_cfg.__all__` and the `django_cfg.*` paths that projects import with
  `tests/public_api_snapshot.json`. A failure means a consumer import would
  break: fix the code, or change the snapshot as a reviewed decision.
- **`import django_cfg` has a budget** (`tests/test_import_budget.py`, a module
  count). Lower it when the facade gets lazier; **MUST NOT** raise it without a
  reason in the review.
- **Layer contracts are report-only.** `make lint-imports` (import-linter, six
  contracts in `pyproject.toml`: layers, feature modules independent, product
  apps independent, core and models do not import features, core and models stay
  light, optional extras confined) is never part of `make test`. Each
  `ignore_imports` list is a baseline: shrink it, never grow it. A new upward
  import (`core` or `models` into `modules` or `apps`) is a violation even
  though nothing fails.
- **Ruff `T201` (print) and `G004` (f-string in a log call)** bind new code;
  old directories carry per-path exemptions in `pyproject.toml`. Do not add an
  exemption for new code.
- **Django is pinned `>=5.2.14,<6.2`**; the projects run 6.1. Raise the cap
  only after running the tests on the new Django line.
- **Release numbers are `X.Y.1xx`** (2.4.100, 2.4.101 ...). `devops` enforces it:
  a minor or major bump needs `DJANGOCFG_NEW_LINE=1`, set only when the owner
  asks for a new line. `make release` refuses an empty `[Unreleased]` in
  `CHANGELOG.md`: write the notes first.

### A new generator or client runtime

**MUST**: a new generator or client runtime ships only after the generated-client
smoke test passes and one real site was checked in a browser as a guest and
signed in.

*Why:* `@djangocfg/api@2.1.663` shipped with a type-check only and broke every
frontend. Its runtime read the API origin through `globalThis.process?.env`,
which is empty in a browser bundle, so every request went to the page's own
origin: 404 on `/cfg/accounts/profile/` and `/apix/...`. A type-check cannot
see that; only running the generated client can.

*How:*

1. `pnpm test:smoke` in `~/djangocfg-ui/api`; `make test-fast` in
   `~/djangocfg` runs it too, through
   `django_generator/tests/integration/test_generated_client_smoke.py`. It
   imports a generated group with `fetch` stubbed and checks the absolute URL,
   `Accept-Language`, `X-Client-Id`, the Bearer token, the 401 refresh and a
   soft Zod miss, in the browser and on the server.
2. Keep the generation type-check gate on: `DJANGO_CFG_GEN_SKIP_TYPECHECK=1`
   only for a reason outside the tree.
3. One real site, the demo first, in Chrome, as a guest and signed in: a clean
   console, API calls go to the API host, the profile loads, a realtime list
   refreshes after a write from another tab.
4. When the change moves where public pages send requests, the lead-form check
   from the workspace `CLAUDE.md` as well.

It covers `django_generator/openapi` (the Orval step, the generated shim, the
realtime query mutator), `@djangocfg/api`'s `src/runtime`, and the QueryClient
and realtime bridge in `@djangocfg/layouts`.

## `make test` checks the editable install first

`make test` runs two commands, in order:

```bash
.venv/bin/python manage.py check_editable --strict
.venv/bin/python manage.py test
```

The first is a prerequisite, not a test. `check_editable --strict` exits
non-zero when `django_cfg` resolves out of `site-packages` while a local
editable source is expected. **A reverted editable install therefore fails the
suite before a single test runs.**

What the failure means: something — usually a plain `uv sync` while adding an
unrelated dependency — reinstalled the PyPI copy over the editable link. The
error names it directly (`django-cfg loaded from PyPI copy (site-packages),
not your editable source`) and the fix is `make install-local`.

Why this is worth a startup cost: without the check, the same condition
surfaces later as an import-time pydantic error about some unrelated setting,
in every app at once — a symptom that points nowhere near the cause.

`--strict` is required. Without it the command reports the mismatch and still
exits 0, so the prerequisite would never bite. On a machine that never wanted
an editable install (no `~/djangocfg`, no `DJANGO_CFG_EDITABLE_EXPECTED`) the
check is inert and exits 0 — this is by design, not a gap.

## Inspection order before relying on an API

**MUST** inspect in this order; each step can correct the one before it.

1. **The public documentation** in `~/djangocfg-docs`. Relevant areas:
   `features/api-generation/`, `features/drf-guide/`,
   `features/modules/django-admin/`, `guides/app-design/`, `deployment/`.
2. **The installed package's public exports and the local source** under
   `~/djangocfg/src/django_cfg/`. Read the module's `__init__.py` `__all__`,
   not a docs example.
3. **This repository's own settings and tests** — principally
   `api/settings/config.py` and `api/settings/builders/`.

**Source and exports win when prose is stale.** A documentation example that
fails is a documentation defect: fix it in the owning framework workflow rather
than working around it here.

**AVOID** copying an internal module path out of a docs example. An export that
is not in `__all__` may still be a deliberate public import (see
[`admin/README.md`](./admin/README.md) for the `PydanticAdmin` case), but it
may equally be an internal that moves without notice — confirm which.

## Where a change belongs

**MUST**: decide before writing.

Change **upstream** (`~/djangocfg`) when the behaviour is framework-level, has
or should have more than one plausible consumer, and can be covered by tests
there.

Change **here** when it is product policy, a domain model, a tenant rule, a
provider integration, or a one-off composition. When in doubt, ask whether the
sentence would still be true for a different django-cfg consumer; if it names
this product, it belongs here.

**MUST NOT** patch `site-packages`, a copied package, or a generated client.
Those are outputs. An edit there survives until the next sync and then
disappears without a diff.

**MUST**: for a framework change that affects users, update the public
documentation in the owning docs workflow as part of the same change.

## A local editable fix is not shipped

**A local editable fix is not shipped until the upstream package is versioned
and published and this repository returns to the published dependency.** Until
then the change exists on one machine.

Two consequences that bite:

- **Release django-cfg before merging code here that imports a new symbol from
  it.** `pyproject.toml` requests `django-cfg[full]` unpinned, so a checkout
  can compile against a local working tree and still crash-loop on the server.
- After an upstream change, retest here against the local editable package
  **and**, before release, against the published version. Those are two
  different resolutions and only the second is what the server runs.

## Review checklist

- Was the upstream-vs-here decision made before the change was written?
- Does any new import here exist in a **published** django-cfg release, not
  only in the local editable tree?
- Was every framework path and symbol confirmed against `~/djangocfg` rather
  than recalled or copied from a docs example?
- Is the editable install still in effect (`manage.py check_editable`) after
  any dependency work in this repository?
- Did a framework change carry its upstream tests and, where the public
  contract moved, its upstream documentation?
