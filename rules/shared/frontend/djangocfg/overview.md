---
title: "@djangocfg packages — overview and import rules"
status: current
version: "2.0"
audience: frontend, agents
last_reviewed: 2026-11-20
---

# Overview and import rules

Read this once before touching any `@djangocfg` package. The per-package pages
assume it. All packages share one version line (`2.1.x`); the widgets version
independently (`0.x`).

## Core packages

| Package | What it is | Page |
|---|---|---|
| `@djangocfg/ui-core` | ~400 component exports, ~66 hooks, the route-progress bar and the theme, on Radix and Tailwind v4. **The one you reach for by default.** | [components](ui-core-components.md) · [hooks](ui-core-hooks.md) · [styling](ui-core-styling.md) |
| `@djangocfg/layouts` | App shell for the Next.js App Router: `BaseApp` providers (the app's one QueryClient among them), `PublicLayout`, `PrivateLayout`, `AuthLayout`, `SettingsLayout` | [layouts](layouts.md) |
| `@djangocfg/nextjs` | Next-only *server* utilities: sitemap, OG image, health, PWA, i18n routing | [nextjs](nextjs.md) |
| `@djangocfg/api` | Orval-generated Django REST operations, React Query v5 hooks and query keys, Zod models, MSW mocks, the session store and origin resolver, storage keys. No SWR anywhere | [api and the rest](api-and-others.md) |
| `@djangocfg/i18n` | Locale catalogues, the `createCopy` registry, the translation CLI | [api and the rest](api-and-others.md) |
| `@djangocfg/analytics` | GA4 / pageview transport | [api and the rest](api-and-others.md) |
| `@djangocfg/devtools` | Dev inspector panel, error capture with backend ingest | [api and the rest](api-and-others.md) |
| `@djangocfg/realtime` | One lazy WebSocket per tab: `useTopic` with generated typed topics, replay, refetch on a gap, `RealtimePanel`. Mounted by `BaseApp`; never a second provider | [realtime](realtime.md) |
| `@djangocfg/payments` | Provider-agnostic checkout. **Stripe-first but never depends on the SDK**: the host injects an adapter, and `createMockPaymentAdapter()` lets the whole checkout UX be built before a backend exists | — |
| `@djangocfg/widget-*` | Eighteen feature packages: chat, assistant, MCP install, player, data grid and kanban, editors, maps, charts, forms, overlays … | [widgets](widgets.md) |
| `@djangocfg/eslint-config`, `@djangocfg/typescript-config` | Shared lint and TS config for projects that adopt them | — |

`@nextra/seo-engine` lives in the same monorepo but is **private and
un-publishable**, and it is a Nextra-docs tool. It cannot be installed in an app.

Which of these a project installs is in that project's `package.json`; whether
it must not install one is in its `@rules/custom/`.

## Import paths

**Import from the package root.** `@djangocfg/ui-core` re-exports `./components`,
`./hooks` and `./lib` wholesale, so the flat path always works.

```tsx
import { Button, Card, Stat, useMediaQuery } from "@djangocfg/ui-core";
```

The subpath entries (`/components`, `/hooks`) resolve to the same modules.
**Do not mix both in one file**: two entries for one symbol read as two symbols.

**A subpath is required only where the root does not re-export it:**

| Subpath | For |
|---|---|
| `@djangocfg/ui-core/route-progress` | the loading bar engine and provider (normally only `BaseApp` uses it) |
| `@djangocfg/ui-core/adapters/nextjs`, `/adapters/react-router` | router adapters |
| `@djangocfg/ui-core/lib/dialog-service`, `/lib/pretext`, `/chart`, `/theme`, `/providers`, `/utils` | the pieces that are not in the root barrel |
| `@djangocfg/ui-core/styles/*` | CSS entries |
| every `@djangocfg/nextjs` and `@djangocfg/widget-*` subpath | listed on their pages |

**Group folders are organisational, not import paths.** `components/forms/` is
where `Button` lives upstream; `@djangocfg/ui-core/components/forms` is not an
entry point.

## The rules that break silently

Each of these produces no error, which is what makes them worth writing down.

### 1. `styles/full`, never `styles`

```css
@import "@djangocfg/ui-core/styles/full";   /* FIRST style import */
```

The plain `…/styles` entry emits its CSS **unlayered** and does not import
Tailwind. In Tailwind v4 an unlayered rule beats anything in `@layer utilities`,
so the base resets defeat `gap`, `space-y`, `divide`, `flex`, `border` and
`padding`. Colours survive (they are `var()` lookups). The page looks themed
and lays out wrongly.

### 2. One `<BaseApp>`, at the root only

Tooltip, Dialog and Toast providers (and the route-progress provider) are
mounted once by the host. A component that mounts its own nested
`TooltipProvider` produces `Tooltip must be used within TooltipProvider`: two
`createContext()` instances, and the consumer reads the wrong one. If a provider
is missing, it belongs at the root.

### 3. Tailwind must scan the package source

Packages are consumed as **source, not `dist`** (`exports` point at `./src/*`).
A class used only inside package source is absent from the generated CSS unless
the app's Tailwind `@source` globs reach that directory. The failure is a
component that renders **unstyled, with no error anywhere**. A widget also has
to join `transpilePackages` in `next.config`.

### 4. Never reach for a second copy of a transitive dependency

`ui-core` depends on `clsx`, `tailwind-merge`, `class-variance-authority`,
`sonner`, `next-themes`, `@radix-ui/*`, `recharts`, `date-fns` and more. Install
the same package in the app and **two versions resolve**: a duplicated React or
`@types/react` is the documented failure. Use the ui-core export (`cn()`,
`Toaster`). `next-intl`, `sonner` and `next-themes` are **peers** of the shell
packages: the app declares them once.

### 5. Route changes go through the router hooks

`useRouter` / `useNavigate` / `useQueryState` from ui-core know the adapter, the
loading bar and the scroll rule. `next/navigation` called directly bypasses all
three. `@djangocfg/layouts` no longer re-exports `useRouter`; import it from
`@djangocfg/ui-core`.

## Local development against unpublished changes

`package.json` keeps the published range. A project that wants a local build
uses its own sync script (for example `scripts/sync-djangocfg.mjs`), which **builds
and copies** into `node_modules` rather than symlinking: a link resolves the
package's dependencies against the djangocfg repo's own `node_modules`, and
resolvers see ~40 spurious "Two different types with this name exist" errors
from a doubled `@types/react`. **Peers must be synced together**; restart the
dev server afterwards.

To move a project to a new release use `make update` (it runs
`scripts/update-djangocfg.mjs`; Node 22 arm64, it exits 1 on an older Node). The order across projects is in the maintainers' release runbook.
