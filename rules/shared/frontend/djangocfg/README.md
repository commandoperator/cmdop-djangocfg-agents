---
title: "@djangocfg packages — index"
status: current
version: "2.0"
audience: frontend, agents
last_reviewed: 2026-12-06
---

# `djangocfg/` — the shared component library

Django-CFG maintains the `@djangocfg/*` packages in its canonical frontend
workspace. Consult this catalogue when a project uses or is evaluating a named
package. Projects that adopt a package install its published version from npm. Bring shared fixes to
the package maintainer through the [editing and release procedure](editing-and-publishing.md).

These pages are a **cheatsheet, not a specification**. They answer "does this
already exist, and what is it called" in one lookup, so a `<div>` is not
written where `Stat`, `Empty` or `Item` was already available. The contract for
one component is its source and its README upstream.

Subscribed projects receive these pages in the frontend’s `@rules/shared/`
projection. The [shared frontend rules](../general/README.md) explain how to
update and verify it. Keep project-specific package choices and restrictions
in the project’s `@rules/custom/djangocfg-local/`.

## Read by task

| Work | Page |
|---|---|
| **First contact with any `@djangocfg` package** | [Overview and import rules](overview.md) |
| **Deciding whether to add a package at all** | [Choosing a package](choosing.md) |
| Does a UI component exist, what is it called | [ui-core — components](ui-core-components.md) |
| A second language: `@djangocfg/i18n` layers, the resolver, `useLocaleSwitcher` and `t.rich` traps, the gates | [Localisation](localisation.md) |
| Does a hook exist (router, query state, route progress, storage) | [ui-core — hooks](ui-core-hooks.md) |
| Theme tokens, presets, the CSS entry, dark mode | [ui-core — styling](ui-core-styling.md) |
| App shell, `BaseApp` options, the QueryClient, sidebar, auth screens, loading bar | [layouts](layouts.md) |
| Sitemap, OG images, health, PWA, i18n routing | [nextjs](nextjs.md) |
| **Favicon, apple-touch and PWA icons** | [App icons from one definition](app-icons.md) |
| Live updates over WebSocket: `useTopic`, cache refresh/invalidation, gaps, debug panel | [realtime](realtime.md) |
| Kanban, data grid, chat, player, maps, editors, MCP install | [widgets](widgets.md) |
| **A site assistant (server + browser), from scratch** | [The site assistant, A to Z](assistant.md) |
| Generated Django client (React Query hooks, query keys, errors, origin), auth, storage keys, i18n, analytics | [api and the rest](api-and-others.md) |
| A lead form whose rows reach a Notion CRM: the form calls only the project API, never Notion | [`notion.md`](https://github.com/commandoperator/cmdop-djangocfg-agents/blob/main/workflow/base/integrations/notion-crm.md) (workflow base) |
| **Maintaining and releasing a shared package** | [Editing and publishing](editing-and-publishing.md) |
| **Shipping a change to the generator or the client runtime** | [Editing and publishing](editing-and-publishing.md#a-new-generator-or-client-runtime) |

## Three catalogue pages are generated

[`ui-core-components.md`](ui-core-components.md),
[`ui-core-hooks.md`](ui-core-hooks.md) and [`widgets.md`](widgets.md) carry a
table between `GENERATED` markers, read from the upstream barrels and package
manifests. **Do not hand-edit between the markers**: the next run discards it.
Edit the surrounding prose by hand. Run the generator from the canonical
Django-CFG frontend workspace.

```bash
node @rules/shared/gen-djangocfg-catalogue.mjs           # rewrite
node @rules/shared/gen-djangocfg-catalogue.mjs --check   # fail if stale
```

The generator reads the package sources from that checkout. A subscribed
project receives the generated Markdown through its Practice update.

Why generated: the upstream `ui-core/README.md` once named `Container`, `Grid`,
`Marquee`, `Glass` and `Backdrop`, and none of the five existed. A hand-written
inventory of ~400 exports drifts silently and reads as authoritative while
wrong.

## What belongs on these pages

- **The name and the group** of something that exists upstream.
- **Which of several near-identical exports to reach for** (`MultiSelect` vs
  `MultiSelectPro`, `Sheet` vs `ResponsiveSheet`, `DatePicker` vs `DateField`).
- **A trap** that cost time and applies to every project.

**Does not belong:** prop-by-prop documentation (it rots at the first signature
change; link the upstream README), and anything about one project.

## Review

When a release adds or renames a package, a widget, a `BaseApp` option or a
router hook, update the prose here in the same change and bump
`last_reviewed`. The generated tables update themselves; the prose does not.
