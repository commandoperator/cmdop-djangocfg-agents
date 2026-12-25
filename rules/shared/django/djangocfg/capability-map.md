---
title: django-cfg Capability Map
status: current
version: "2.0"
audience: backend, platform, agents
last_reviewed: 2026-11-20
---

# django-cfg Capability Map

Before adding infrastructure code, check whether django-cfg already owns the
capability. **MUST**: reuse public APIs; **MUST NOT** copy internals into this
repository. Inspect the current source under `~/djangocfg/src/django_cfg/` —
module docs and published versions can lag local behaviour.

## The table

What the framework **offers**, checked against `src/django_cfg/` on 2026-11-18 (realtime row 2026-11-20).
Presence here is never evidence that a project uses it: this page is shared by
every django-cfg project, and a project's own usage belongs in its
`@rules/custom/` (`custom/djangocfg-local/`). Count usage with a grep of that
project, not from this page.

| Need | Capability (`django_cfg.<path>`) | Note |
|---|---|---|
| Users, OTP, JWT, OAuth | `apps.system.accounts` | |
| TOTP second factor | `apps.system.totp` | |
| Transactional email content and locales | `apps.system.mailer` | `load_email_content` command |
| Payments, checkout, subscriptions | `apps.payments` | Billing authority is product policy: a product with its own money paths keeps them |
| First-party analytics | `apps.tools.analytics` | |
| Ready assistant chat | `apps.tools.chat` over `modules.django_llm.agent.chat` | `ChatConfig()`; use it for any assistant chat, do not write another copy |
| Countries, states, cities | `apps.tools.geo` | |
| Currency rates and `MoneyField` | `apps.tools.currency`, `modules.django_currency` | `MoneyFieldWidget` is `modules.django_currency.widgets` |
| Admin screens | `modules.django_admin` (`PydanticAdmin`, `AdminConfig`) | Main admin class; see [`admin/`](./admin/README.md) |
| Admin site, navigation, theme | `modules.admin_site` (`AdminSiteConfig`, `AdminSidebar`) | Stock Django admin plus the django-cfg theme; `DjangoConfig.admin_site`, emitted as `settings.CFG_ADMIN_SITE`. No django-unfold since 2.4.0 |
| Admin dashboard tabs | `modules.django_dashboard` | Tabs from `DjangoConfig.dashboard`. The `/cfg/dashboard/api/` REST API and `SystemHealthStatusEnum` are removed; a tab view needs an active staff user plus the tab's own permission |
| OpenAPI / client / ORM generation | `modules.django_generator` | TypeScript targets go through pinned Orval: operations, React Query v5 hooks, Zod, MSW, on the `@djangocfg/api` runtime; no SWR, no class facades. Typed realtime topics come out as `realtime.ts` per group, and an `@invalidated_by` GET tags its query with them. FastAPI generation is `django_generator.fastapi` (`generate_fastapi`); `modules/django_fastapi` is removed |
| Push to the browser (WebSocket topics) | `modules.django_realtime` | `RealtimeConfig(enabled=True)` + `realtime_asgi()` in `asgi.py`; topics in an app's `realtime.py`, `publish()` / `broadcasts()` after commit. Needs `redis_url` outside DEBUG. Rules: [`realtime.md`](./realtime.md) |
| Background work | `modules.django_rq` | `RQConfig(schedules=[...])` takes dicts or `RQScheduleConfig`; one `manage.py rqcron` per project runs them (rq-scheduler removed in 2.4.0) |
| LLM / vision / embeddings | `modules.django_llm` | The largest surface |
| MCP server and tools | `modules.django_mcp` | `mcp_install`, `mcp_doctor` |
| Email delivery | `modules.django_email` | |
| Operator alerts | `modules.django_telegram` | Identical text to one chat is sent once per window; see below |
| Errors, slow queries, RQ failures, browser errors (`POST /cfg/monitor/ingest/`) | `modules.django_monitor` | Flat JSON lines on stdout; read with `monitor_tail` |
| Stored browser errors | `modules.django_frontend_errors` | On by default since 2.4.1: one row per signature, read-only admin, MCP `frontend_errors_top` / `frontend_errors_recent`, 30-day retention. Run `migrate`; `FrontendErrorsConfig(enabled=False)` opts out |
| Logging | `modules.django_logging` | Generates `LOGGING`; call-site rules in [`../general/logging-call-sites.md`](../general/logging-call-sites.md) |
| Public sitemap | `modules.django_sitemap` | |
| Notion sync and model export | `modules.django_notion` | `notion_export` is one-way and dry-run first; leads, stages, canary and monitoring: [Notion](https://github.com/commandoperator/cmdop-djangocfg-agents/blob/main/workflow/base/integrations/notion-crm.md) |
| File lifecycle | `modules.django_cleanup` + `StorageConfig` | |
| Health endpoints | `modules.django_health`, `apps.api.health` | |
| Multi-database migration and drift | `modules.django_migrator` | `migrate_all` is the operational entry point |
| Import / export | `modules.django_import_export` | Opt-in |
| DRF browsing theme | `modules.django_drf_theme` | |
| Tailwind layouts | `modules.django_tailwind` | |

**Retired — do not look for these, do not recreate them.** `modules/django_fastapi`
(use `django_generator.fastapi`), the dashboard REST API, `django_ogimage`
(Next.js renders its own OG images), `django_ngrok`, the Centrifugo module,
gRPC, Streamlit admin, the cancelled thin admin core `modules/admin`,
`modules/django_unfold` (now `modules.admin_site`) and rq-scheduler
(`rqscheduler`, `rq_scheduler_status`; now `rqcron`, `rq_cron_status`). Retired
source is kept in `@archive/django-cfg-src` of the django-cfg repo: read it for
history, **MUST NOT** import from it or copy it back.

**Telegram duplicates.** `TelegramConfig.dedupe` (default on) and
`dedupe_window_seconds` (default 60, 1..86400) drop the same text to the same
chat inside the window and send one "Repeated N times" summary after it.
Amounts and ids are not folded (`Payment 12000` and `Payment 5000` stay two
messages); only timestamps, UUIDs and hex hashes are. Pass `dedupe=False` on
the call for a message that must always go out (the OTP notification does).
Photos and documents are not deduped. The state is in the Django cache: a
per-process cache dedupes per process.

**Schedules.** A module that ships schedules returns plain dicts shaped like
`RQScheduleConfig`; the host puts them in `RQConfig(schedules=[...])`. The chat
housekeeping is `django_cfg.modules.django_llm.agent.chat.schedules.schedules(...)`:
import it from that module, not from `ops`, because settings are built before the
app registry.

## Adoption decision

Six steps, in order, before enabling a module the framework offers and this
project does not yet use.

1. **Confirm the module is active and configured.** The registry is
   the project's `DjangoConfig` subclass and its builders (reference project:
   `api/settings/config.py` plus `api/settings/builders/`) — apps in `builders/applications.py`
   (`build_project_apps()`), OpenAPI groups and `enum_name_overrides` in
   `builders/openapi.py`, RQ queues and schedules in `builders/background.py`.
   Confirm the installed package version too.

2. **Read its public exports, current tests and non-archived docs.** Exports
   win over prose; see the inspection order in
   [`working-with-the-framework.md`](./working-with-the-framework.md).
3. **Decide whether the behaviour is reusable framework policy or this
   product's domain policy.** This is the upstream-vs-here question and it is
   answered before code is written, not after. The default is this project:
   [the test](./working-with-the-framework.md#in-the-framework-or-in-this-project).
4. **Prefer composition through a small adapter** over deep or internal
   imports. An adapter is one file to change when the framework moves; a
   scattered internal import is a search.
5. **Verify the security, tenant, failure and operational contracts.** A
   framework default is a default, not a decision about this service's tenancy.
6. **If changing the framework**, use `make install-local` (see `working-with-the-framework.md`), update the upstream
   tests and public docs, then verify here against **both** the local editable
   and the published package.

## Enabling a module is not free

**MUST NOT** enable a module merely because it exists. Every enabled runtime
module adds some of: startup hooks, middleware, signals, URL routes, scheduled
jobs, dependencies, or data exposure. Each of those is a surface that must be
operated, and several are invisible until something fails.

**MUST**: record the owner when a module is enabled, and disable an unused
surface rather than leaving it configured. A configured module nobody owns is
the row that becomes wrong on this page next.

## Review checklist

- Did you check this table — and the module's current source — before writing
  new infrastructure code?
- Is the capability genuinely absent from the framework, or offered and not yet
  adopted by this project?
- For a newly enabled module: what startup hooks, middleware, signals, routes,
  schedules and data exposure does it add, and who owns them?
- Does the adoption reach the framework only through public exports, via an
  adapter rather than scattered internal imports?
- If the framework gained, renamed or retired a module, was this page updated
  in the same change?
