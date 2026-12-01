---
title: "Which package to add, and which not to"
status: current
version: "2.0"
audience: frontend, agents
last_reviewed: 2026-11-05
---

# Choosing a package

The catalogue pages answer *what exists*. This one answers *whether to add it*,
and, more often the useful question, **whether you already have it**.

## Before adding anything: you probably already have it

**1. It is already in `ui-core`.** ~400 component exports and ~66 hooks.
Buttons, fields, dialogs, menus, tables, empty states, stats, toasts, query
state, storage, hotkeys, the loading bar: all there. Check
[components](ui-core-components.md) and [hooks](ui-core-hooks.md) **first**, not
after writing the component.

**2. It is a transitive dependency you must not redeclare.** `clsx`,
`tailwind-merge`, `class-variance-authority`, `sonner`, `next-themes`,
`@radix-ui/*`, `recharts`, `date-fns`, `embla-carousel-react` and ~40 more are
`ui-core`'s own. Importing them directly means your version and its version
both resolve. Use the ui-core export: `cn()` instead of `clsx` +
`tailwind-merge`, `Toaster` instead of `sonner`.

**3. The project already wraps it.** A project package that owns a transport, a
page region or a widget decision should be extended, not wrapped a second
time. Which packages those are is in the project's `@rules/custom/`.

**4. We replaced it.** The route-progress bar replaced `nextjs-toploader` and
`nprogress`. Do not add either, and do not add a router-progress library.

A dependency nothing imports is not free: it pins a version, joins the
resolution graph, and reads as a decision somebody made. Removing one that
`ui-core` also declares changes nothing today and breaks the day ui-core drops
it, so decide deliberately and say so in the commit.

## When adding a widget is right

Add it when the surface is **a feature, not a component**: a kanban board, a
data grid with virtualisation, a chat, a media player, a Mermaid renderer, a
product tour, a JSON-Schema form, a TipTap editor, an MCP install button. Those
cost weeks to build and a line to install. The [widgets](widgets.md) page lists
all eighteen; adding one is two edits (`transpilePackages`, the Tailwind
`@source` glob).

## When writing it yourself is right

When the widget's behaviour is not the behaviour you want, for example a plain
scroll container with buttons instead of a carousel (native touch momentum, real
links in the document, no hydration layout shift).

**Decide, don't default.** Either import it, or write down in the file why not.

## Packages that need a decision

| Package | Rule |
|---|---|
| `@djangocfg/eslint-config`, `@djangocfg/typescript-config` | Adopt as a pair or not at all. A project with its own config sets gets two answers per file if it mixes them |
| `@nextra/seo-engine` | `private: true`: unpublishable, a Nextra-docs tool. Not installable |
| `@djangocfg/api` *as a replacement for* a project's own generated client | Different backends. Both compile; the wrong one calls the wrong host |
| A forked widget | A project that forks a widget must say so in its local rules; importing the upstream one as well puts two copies in the graph |

## The one rule that decides most cases

**Prefer the package that already owns the decision.** A value that lives in one
place has one answer; in two places it has two, and the second is discovered at
a build that fails somewhere unrelated.
