---
title: Django Admin
status: current
version: "2.0"
audience: backend, support, operations, agents
last_reviewed: 2026-11-18
---

# Django Admin

Django Admin is an **operator surface** for inspecting records and carefully
performing domain actions that already exist. It is **not** a shortcut around
authorization, lifecycle rules, services, or auditability.

That framing decides most design questions on the sibling pages. An admin
screen is a view onto a domain, so the domain must be able to do the thing
without the admin — see
[`../../general/architecture-and-ownership.md`](../../general/architecture-and-ownership.md),
where Admin owns "an operator interface over existing domain actions" and
explicitly does not own "being the only place an action is implemented".

## `PydanticAdmin` and `AdminConfig`

The admin base classes come from django-cfg
(`django_cfg.modules.django_admin`). Standalone model screens here inherit
`PydanticAdmin` so the operator experience, widgets and framework behaviour
stay consistent. `AdminConfig` is the preferred declaration for new screens and
for meaningful redesigns.

**Status (decided 2026-11-18): `PydanticAdmin` / `AdminConfig` is the admin class
and stays it.** Since 2.4.0 the base is the stock Django admin with the
django-cfg theme; django-unfold is gone. The "thin
core" `modules/admin` and its codemod were cancelled and moved to
`@archive/django-cfg-src`: **MUST NOT** describe them as a coming replacement,
import from them, or write code "ready for" them.

**No Unfold (2.4.0).** **MUST NOT** import `unfold` or set an Unfold-only admin
attribute (`compressed_fields`, `list_filter_submit`, ...; it raises
`DroppedUnfoldAttributeWarning`). The renames have no alias:

| Old | New |
|---|---|
| `UnfoldConfig` | `AdminSiteConfig` |
| `UnfoldSidebar` | `AdminSidebar` |
| `DjangoConfig.unfold` | `DjangoConfig.admin_site` |
| `settings.UNFOLD` | `settings.CFG_ADMIN_SITE` |
| `modules.django_unfold.*` | `modules.admin_site.*` |
| `get_link_for_unfold()` | `.resolved_link` |

`NavigationSection`, `NavigationItem`, `SiteDropdownItem`, `PydanticAdmin` and
`AdminConfig` keep their names. App pages (`/admin/<app_label>/`) are stock;
only `/admin/` is the Overview, set as `CfgAdminSite.index_template`. To replace
the Overview, set `index_template`; **MUST NOT** override `admin/index.html`,
because `app_index.html` extends it.

**Removed from `modules/django_admin`** (verify against the module's current exports): `Flash*`
messages (`FlashMixin`, `one_time_flash_fields`), `AvatarField`, `VideoField`,
`CounterBadgeField`, `ToonField`, `ResourceConfig`, `BackgroundTaskConfig`,
`UnfoldPydanticAdmin`, `django_unfold.SystemMonitor`, and the registry handlers `avatar`,
`counter_badge`, `video`, `toon_viewer`. A screen that names one fails at import:
use a plain `BadgeField` / `self.html.*` helper or a native Django message.
`self.html` (`HtmlBuilder`), `WidgetRegistry`, `ActionConfig`, `FilterConfig`,
`FieldsetConfig` and `DocumentationConfig` are live.

**The two names are imported from different places, and this is deliberate:**

```python
from django.contrib import admin

from django_cfg.modules.django_admin import AdminConfig, BadgeField
from django_cfg.modules.django_admin.base import PydanticAdmin
```

- **`AdminConfig` is exported from the package** — along with `ActionConfig`,
  `BadgeField`, `FieldsetConfig` and `DocumentationConfig`. Import these from
  `django_cfg.modules.django_admin`. `Icons` comes from `django_cfg`
  (`from django_cfg import Icons`); the old
  `django_cfg.modules.django_admin.icons` path and re-export are gone, with no
  alias. `MoneyFieldWidget` lives in `django_cfg.modules.django_currency.widgets`.
- **`PydanticAdmin` is deliberately NOT in the package `__all__`.** It is
  commented out there with the reason: importing it at package level would
  touch the model layer during import and raise `AppRegistryNotReady`. Import
  it from `django_cfg.modules.django_admin.base`.

**MUST**: use `.base` for `PydanticAdmin`. **MUST NOT** "fix" this by adding it
to the package export or by importing it from the package — the omission is the
guard, and the failure it prevents appears at Django startup, far from the
import that caused it. This is the one case in this repository where importing
a name absent from `__all__` is correct; it is not licence to do so generally
(see the inspection order in
[`../working-with-the-framework.md`](../working-with-the-framework.md)).

Existing complex screens **MAY** retain native `ModelAdmin` attributes and
methods on top of `PydanticAdmin` until a focused redesign; that keeps service
actions and permissions stable. Django inline classes remain native inlines.

**Dates.** Admin date-time columns render in `DjangoConfig.admin_timezone`
(e.g. `"Asia/Seoul"`); unset, they fall back to the server's local zone. Set it
once in config; **MUST NOT** convert time zones inside a column method.

## Read next

- [Patterns and safety](./patterns-and-safety.md) — design, read-only records,
  actions, query performance, verification.
- [Composition and decomposition](./composition.md) — file boundaries, operator
  workflows, progressive disclosure, migration policy.
- [django-cfg reference map](./reference.md) — the upstream docs and source
  route map, and the framework change loop.
- [Working with the framework](../working-with-the-framework.md) — aliases,
  local source, editable install.

The primary upstream reference is
`~/djangocfg-docs/features/modules/django-admin/`; app-level guidance is
`~/djangocfg-docs/guides/app-design/admin.mdx`. The implementation is
`~/djangocfg/src/django_cfg/modules/django_admin/`.

## Review checklist

- Is every action on this screen also reachable without the admin, through a
  service?
- Is `PydanticAdmin` imported from `.base` and `AdminConfig` from the package?
- Does the screen expose only what an operator needs — no secrets, key
  material, raw payment payloads, or cross-tenant data?
- Was every framework symbol used here confirmed against the current exports in
  `~/djangocfg`, not copied from an older example?
