---
title: "@djangocfg/layouts"
status: current
version: "2.0"
audience: frontend, agents
last_reviewed: 2026-11-23
---

# `@djangocfg/layouts`

App shell and providers for the Next.js App Router. Two responsibilities, kept
separate; conflating them is the usual mistake.

| Export | Role |
|---|---|
| `BaseApp` | **Providers.** Theme, the app's QueryClient, auth, i18n, realtime and its QueryCache bridge, devtools, error tracking, toasts, route-progress bar. Mount **once** at the app root. |
| `PublicLayout` | Marketing / public shell: navbar slots (`Floating` / `Flush` / `Minimal`), footer, locale and auth controls |
| `PrivateLayout` | Authenticated shell: docked resizable sidebar, phone top bar and drawer, account footer, `requireStaff` gate |
| `AuthLayout` | Sign-in / sign-up. `variant="centered"` (default) or `"split"` |
| `SettingsLayout` | Settings sections |
| `MonitorBoundary` | Error boundary that reports to `@djangocfg/devtools` |
| `RedirectPage` | A page that only redirects |
| `LocaleSwitcher`, `UserMenu`, `UserAvatar` | Shell pieces, usable standalone |

There is **no `ProfileLayout`** and no separate admin layout. Admin is
`PrivateLayout` with an admin `sidebar` config (and `requireStaff` when the
whole route group is staff-only).

## Mounting

```tsx
// app/[locale]/layout.tsx — providers, once
<BaseApp project="…" theme={{ defaultTheme: "system" }}
         auth={{ apiUrl: "…", routes: { auth: "/auth" } }}
         i18n={{ locale, locales, onLocaleChange: changeLocale, routing }}>
  {children}
</BaseApp>

// app/[locale]/(pages)/private/layout.tsx — the shell, per route group
<PrivateLayout sidebar={sidebar} header={header} pathname={pathname}>{children}</PrivateLayout>
```

**The shell goes in a route-group `layout.tsx`, not inside a page.** There is no
runtime layout router: the route group *is* the selector.

## `BaseApp` options

| Prop | Role |
|---|---|
| `project` | Name; enables `window.monitor`; the debug panel opens on `Cmd+D` or `?debug=1` |
| `theme` | `ThemeConfig`. Owns the light/dark class only; tokens come from the CSS import |
| `auth` | `AuthConfig \| false`. `false` for a public site with no sign-in |
| `i18n` | Locale plumbing. **Pass it whenever routing is locale-prefixed**: with `routing` set a locale-aware `<Link>` adapter is mounted, without it shell links drop the prefix |
| `analytics`, `errorTracking`, `errorBoundary` | one config object each. The boundary is on by default and, since 2.1.660, reports a render error through `devtools.capture`; do not add a second top-level boundary to get reporting. There is no `swr` prop any more |
| `queryScope` | Core 2.1.716+ supports `app` (default) and `session` (authenticated routes with an owned client). |
| `queryClient` | App scope only. The app's own QueryClient. It wins and is used as it is, its defaults not merged with django-cfg's. Leave it out unless the app needs other defaults; see [the QueryClient](#the-queryclient) |
| `queryDevtools` | React Query Devtools, development builds only, loaded on demand: `queryDevtools={() => import('@tanstack/react-query-devtools')}`. The app installs the package |
| `devtools` | `DevtoolsConfig`. Capture is on by default; `{ button: false }` hides the panel button, `ingest: false` keeps events local |
| `pwaMeta` | Installed-app meta tags (`viewport-fit=cover`, apple web-app capable). On by default; `false` to opt out |
| `progressBar` | The top loading bar. On by default; `false` removes it app-wide; `{ color, height, shouldShow(from, to) }` tunes it |
| `realtime` | `RealtimeConfig \| false` (`@djangocfg/realtime`: `url`, `apiUrl`, `path`, `onGap`, `onIssue`). On by default and lazy: no socket until a `useTopic` or a query tagged with a topic mounts. URL: API origin + `/ws`. A generated query whose view is `@invalidated_by` a topic carries it in `meta.realtimeTopics`; while it has an observer the topic stays subscribed, and a message or a gap invalidates it, with no app code. A required peer. `false` removes the provider and the bridge. Never mount a second `RealtimeProvider`; see [realtime](realtime.md) |

## The QueryClient

**Choose the cache lifetime at the route boundary.** With Core 2.1.716+
and django-cfg 2.4.212+, set `queryScope="session"` on the existing
authenticated `BaseApp` for protected pages. It creates a client for
each session and rejects supplied or inherited clients. Keep the same
auth provider mounted. Use `queryScope="app"` on public pages and during
OTP, OAuth and two-factor completion so a successful sign-in does not
unmount the flow. For localized routes, match the locale-free path at
a segment boundary, including the protected root and its descendants.

Verify that a new login, even by the same user, retires the previous
cache. An ordinary refresh in the same session keeps it warm. Test a
second tab and late responses using the [API checks](api-and-others.md#session-changes).
A tenant or permission change within a session still needs application
handling and server authorization.

In the default app scope, `BaseApp` provides one client per mount, with
django-cfg's defaults: no retry on a 4xx, a validation or a configuration
error, up to two retries on a network error or a 5xx, `throwOnError: false`,
`staleTime` 30 s, refetch on window focus, mutations never retried. A
QueryClient already provided above `BaseApp` is reused, never nested.

Never create a module-scope QueryClient on an SSR server or mount
a second QueryClientProvider beside BaseApp. The server cache must be
request-scoped, not shared between visitors. A second client is a cache
the realtime bridge never watches; hooks given their own client have
the same problem. Use useQueryClient(). To customize defaults in app scope, pass
queryClient created once per app mount:

```tsx
const [queryClient] = useState(createAppQueryClient);
return <BaseApp project="…" queryClient={queryClient}>{children}</BaseApp>;
```

A genuinely client-only static-export or desktop IPC application
may use a single browser/module-local QueryClient, with deterministic
auth/tenant/logout reset, stale denied-data suppression and fencing
late responses. It must never be shared by server requests or
duplicate the BaseApp provider. One canonical client per active
application/security boundary, not one per screen. See
[query lifetime and authority](../general/state-and-data.md#query-lifetime-warm-navigation-and-authority)
for freshness, inactive retention and actual warm-navigation tests.
No change to the existing BaseApp 30-second default.

**MUST** list `@tanstack/react-query` as a direct dependency of every app that
mounts `BaseApp`. It is a peer of layouts, for the same reason as
`@djangocfg/realtime` below: one copy per app.

## The loading bar and the scroll rule

`BaseApp` mounts `RouteProgressProvider` (`@djangocfg/ui-core/route-progress`)
around the router adapter. It replaced `nextjs-toploader` and `nprogress`; do
not install either.

- The bar starts on a same-origin link click and on a router `push`/`replace`
  that changes the **pathname**, and ends when the new page's pathname arrives.
  A query or hash change never shows it.
- A page or section silences it, and the jump to the top, while mounted:
  `useNavigationBehavior({ progress: false, scroll: false })` (from ui-core).
  Opt a single link out with `data-no-route-progress`.
- The decision order is: explicit call option, then the app switch
  (`progressBar={false}` wins over everything), then the page's behaviour, then
  the app's `shouldShow`, then the default (the pathname changes).
- `PrivateLayout` scrolls its content region, not the window, back to the top
  when `pathname` changes.

## `PrivateLayout` facts that cost time

- **The shell never scrolls the document.** It is exactly one dynamic viewport
  tall; the content region scrolls. `window.scrollTo` and sticky elements relate
  to that region. Do not wrap it in `min-h-screen` / `h-screen`.
- **A phone gets a top bar** (`--layout-bar-height`); the sidebar is a drawer.
  Desktop shows the bar only while the sidebar is collapsed. `topBar={{ title,
  actions }}` configures it.
- **`requireStaff` renders a forbidden state, not the sign-in form.** The user is
  already signed in; redirecting would loop. It is presentation, not
  protection: the endpoints must withhold the data.
- `contentScroll="hidden"` + `contentPadding="none"` for full-height pages
  (kanban, split-pane editors) where child regions own their scroll.
- Safe-area insets need `viewport-fit=cover` from the host (`pwaMeta` and
  `createViewport` in `@djangocfg/nextjs` set it).

Full props: `layouts/src/layouts/PrivateLayout/README.md` upstream.

## Traps

- **`BaseApp` twice is the bug, not the fix.** A second instance gives two
  `createContext()` identities and `Tooltip must be used within TooltipProvider`
  from a component that looks correctly nested.
- **`@import "@djangocfg/layouts/styles"` is required**, after
  `ui-core/styles/full`. See [ui-core styling](ui-core-styling.md).
- **Themes come from the host's CSS import**, not from `BaseApp`; no tokens are
  injected at runtime.
- **`useRouter` is not re-exported from layouts any more.** Import the router
  hooks from `@djangocfg/ui-core`.
- **`next-intl`, `sonner` and `next-themes` are peers.** Declare each once in
  the app; they are no longer nested copies.
- **`@djangocfg/realtime` is a required peer of layouts.** List it in every
  app that uses layouts, at the same version as layouts, even if the app never
  imports it. pnpm installs a missing peer by itself, but `make update` only
  bumps what the app lists, so an unlisted realtime stays on an old version
  next to a new layouts. It stays a peer, not a dependency of layouts, so the
  app has one copy: a second copy splits the client and the cid slot, the way
  two copies of a provider package split contexts. The same rule applies to
  `@tanstack/react-query`: a second copy is a second `QueryClientContext`, and
  the generated hooks would not find `BaseApp`'s client.
