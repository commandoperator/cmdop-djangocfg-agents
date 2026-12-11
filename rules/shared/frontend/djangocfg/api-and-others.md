---
title: "@djangocfg/api, i18n, analytics, devtools"
status: current
version: "2.0"
audience: frontend, agents
last_reviewed: 2026-11-23
---

# `api`, `i18n`, `analytics`, `devtools`

## `@djangocfg/api`

The generated Django client and the small runtime under it. `make gen` runs
Orval on the Django schema: operation functions, TanStack Query v5 hooks and
query keys, Zod models and MSW handlers. The hand-written runtime holds what
spans requests: the API origin, the session store and its refresh, transport
headers, errors and validation events.

| Subpath | Holds |
|---|---|
| `.` | the generated `cfg_*` operations, hooks, query keys and Zod models; the runtime (`djangoFetch`, `configureApi`, `auth`, `APIError`, `onValidationError`, `drfPageParams`) |
| `/auth` | `useAuth`, `AuthProvider` and the auth contexts |
| `/auth/server` | the server-side half |
| `/clients` | the generated operations, hooks and models with `auth`, as one import surface |
| `/hooks` | convenience hooks (`useApiKey`) and selected generated hooks |
| `/mocks` | the generated MSW handlers and Faker factories, for tests and stories |
| `/storage` | `cfg.<area>.<name>` storage keys, `createStorage` |

There is no `/query` entry: `ApiQueryProvider` and `createApiQueryClient` are
deleted. `BaseApp` provides the QueryClient ([layouts](layouts.md#the-queryclient)).

A project may also have its **own** generated client for its own backend.
Reaching for the wrong one compiles and calls the wrong host; name the client
you import. Every generated tree sends through this package's `djangoFetch`,
so it shares the session, the origin and the headers.

### Session changes

For generated protected calls, pause a read and a queued mutation under
account A, sign in as B, then resume both. Check the actual requests and
the rendered data. Even if cancellation is ignored, A's response must
never populate B's view and a delayed write or retry must never use B's
credentials. A 401 on an explicit `Authorization` header must not replay
with the browser session. Keep credentials out of query keys and logs.

Exercise logout in another tab, a partially updated token pair, blocked
browser storage and a late 401. A denied read must hide stale protected
data. Test a temporary 503 separately, since a network outage does not
establish loss of permission. Fix shared transport or generator defects
at their source and regenerate the client.

### Calling the API

**MUST NOT** add SWR to any project: no `swr` dependency, `useSWR`,
`SWRConfig` or hand-written fetch hook for a Django endpoint, and no SDK facade
or `class API` wrapper around the generated calls. *Why:* the generated hooks,
their keys and the realtime refresh are React Query; a second cache is
invisible to `BaseApp`'s realtime bridge and duplicates the request layer.
*How:* call the generated operation. The old client's SWR hooks, class
facades, `StorageAdapter` classes, typed SSE stream generators and `APILogger`
were dropped on purpose and are not coming back.

- **Imperative code** (an event handler, a route handler, server code) calls
  the operation function, `cfgAccountsProfileRetrieve(options)`. **A component**
  uses the hook, `useCfgAccountsProfileRetrieve({ query, request })`.
- **`request` is the per-call `DjangoRequestInit`**: `signal`, `headers`,
  `validation: 'strict'`, the flags below. Every query and mutation hook takes
  it. It is spread after the generated flags, so a caller's value wins.
- **Invalidate by the generated key**, through `useQueryClient()`, never by a
  hand-written array:

  ```tsx
  const queryClient = useQueryClient();
  const update = useCfgAccountsProfileUpdatePartialUpdate({
    mutation: {
      onSuccess: () => queryClient.invalidateQueries({ queryKey: getCfgAccountsProfileRetrieveQueryKey() }),
    },
  });
  update.mutate({ data: { first_name: 'Ada' } });
  ```

- **Infinite lists** come from the Target option `infinite=True` in the
  project's `generation.py`: `use<Op>Infinite` for every GET with a `page` or
  `cursor` parameter. Orval writes no `getNextPageParam`, so spread
  `drfPageParams` (page numbers) or `drfCursorParams` (cursors) into `query`.
  An infinite key starts with `'infinite'`: a mutation invalidates
  `get<Op>InfiniteQueryKey(...)` as well as `get<Op>QueryKey(...)`.
- **The locale is not in any query key.** `Accept-Language` comes from
  `auth.setLocale()`, else the `NEXT_LOCALE` cookie, else the browser. Nothing
  in the layouts invalidates on a locale switch: call
  `queryClient.invalidateQueries()` after it, or the page keeps the old
  language's data until each query refetches.

### Errors and validation

- **Every generated call rejects with `ApiClientError`**: `APIError` (a non-2xx
  answer, or a 2xx body that is not JSON where a schema expects it),
  `NetworkError`, `APIConfigurationError` (no origin), `ZodError` (only with
  `validation: 'strict'`) or the caller's own abort (`DOMException`, rethrown
  unchanged). Hooks type `error` as it.
- **Show `APIError.errorMessage`**, not `message`: it reads DRF `detail` (a
  string or an array), `error`, `message`, `non_field_errors`, then the first
  field error. `fieldErrors` maps each field to its messages. `isAuthError` is
  401, `isPermissionError` is 403 only. Branch on `instanceof APIError` or on
  `error.name`.
- **A screen tells refusals apart by their code, not their status.** Two refusals
  with one status (403 "needs a second factor" and 403 "not the owner") differ
  only in the body's machine code and details. Read `APIError.code` (the body's `code`, DRF `detail.code` or
  `error.code`) and `APIError.details`, and parse the details with their schema. A project's own wrapper over
  the client (an IPC bridge, a retry or toast layer) keeps the code and the details;
  it never reduces an error to status and message. (2026-12-08: two wrappers in one
  product dropped them, and the screens could not say which refusal it was.)
- **Zod is soft.** A response that misses its schema dispatches the
  `zod-validation-error` window event (`onValidationError`), and the call
  returns the data as the server sent it; `ErrorTrackingProvider` and devtools
  record the event. Pass `request: { validation: 'strict' }` only where a miss
  must reject. **MUST NOT** treat a `ZodError` as an expected path in UI code.

### Flags and origin

- **Per-operation flags come from the Django schema**, not from the app:
  `auth: 'none'` (a public operation: no Bearer, no refresh, and its 401 never
  signs the user out), `skipAuthRefresh: true` (a sign-in step: a 401 is a
  wrong code or password), `origin: 'direct'` (a tag in the Target's
  `direct_origin_tags`: the API host, never the proxy). A wrong flag is fixed on
  the view and regenerated; see
  [API contracts and code generation](https://github.com/commandoperator/cmdop-djangocfg-agents/blob/main/rules/shared/django/general/api-contracts-and-codegen.md).
- **A hand-written call to a sign-in endpoint passes `skipAuthRefresh: true`**
  (`djangoFetch(url, { skipAuthRefresh: true, ... })`). *Why:* without it a 401
  from a wrong password triggers a refresh and can end the session that is
  still alive.
- **The origin is read only as literal `process.env.NEXT_PUBLIC_*` text**
  (`NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_API_PROXY_URL`,
  `NEXT_PUBLIC_STATIC_BUILD`), the one form Next inlines into a browser bundle.
  **MUST NOT** read them through `globalThis.process`, an alias
  (`const env = process.env`), a destructure or `process.env[name]`: in the
  browser each of those is empty. *How:* pass `auth.apiUrl` to `BaseApp`, or
  call `configureApi({ apiUrl })`; `auth.setBaseUrl` is an alias of
  `setApiOrigin`.
- **Where a request goes.** In the browser: an explicit origin
  (`configureApi`), then `NEXT_PUBLIC_STATIC_BUILD=true` (same origin), then a
  defined `NEXT_PUBLIC_API_PROXY_URL` (`''` means same origin), then
  `NEXT_PUBLIC_API_URL`, then same origin only with `allowRelative`. On the
  server: an explicit absolute origin, else `NEXT_PUBLIC_API_URL`; never the
  proxy or a relative base. `origin: 'direct'` resolves like the server.
  Nothing resolved is an `APIConfigurationError` before `fetch`, never a
  silent request to the page's own origin.

### Browser calls to a protected public business API

A reviewed public `https://api.<domain>` is the ordinary transport
for a product's explicitly authorized browser, SDK and mobile
business API. Configure the typed client with a public HTTPS
`NEXT_PUBLIC_API_URL` or `configureApi({ apiUrl })`, never with
a private Docker address or key. Django checks each operation's
auth, tenant, object and field permissions, API quotas and
pagination. Select only trusted credentialed CORS origins,
handle preflight and `Vary: Origin`, and test cookie-domain/
SameSite/CSRF, Bearer refresh/logout, stream and retry behavior
as applicable. A public API host does **not** mean anonymous
bulk catalogue, public Admin, private `/cfg/*` or operator MCP.

Use a narrow protected SSR/catalogue projection when bulk data
needs a server-only key. Existing Cloudflare E0/E1 edge observation
must include cached item-bearing HTML/Flight delivery; a Django
origin-only counter cannot measure item coverage delivered from
cache. Enforce only after seven-day owner-approved shadow/replay
thresholds and a known rollback, preserving verified crawlers,
human readers, user-triggered assistants and paid clients.
No global BFF, extra collector or universal `30 x 20` quota
follows from choosing a separate API host.

### Browser calls when the API is closed

The remainder of this section applies **only** to a product that
intentionally keeps its business API private or opts into reviewed
same-origin browser transport. Its handler/codegen requirements
are NOT mandatory for an approved direct `api.<domain>` client
or a static export with no server runtime.

In this **closed-API** mode Django has no public business API
host, yet a reactive page may need a small authorized subset.
The browser calls only its reviewed site origin on explicit
method/path rules; all other operations return 404.
One contract with two supported enforcement points:

| Call | Goes through |
|---|---|
| Ordinary JSON calls of a site with a Next server | a **route handler on the site** (for example `app/api/[...path]/route.ts`) that checks the list and forwards to Django's internal origin |
| A static export (no Next server), WebSocket/realtime, large uploads, long streams | **gateway path routes on the site host**: Traefik routes only the listed path prefixes to Django or the realtime server; no blanket prefix |
| Reads a page needs to render | **server rendering**, not the browser: server components and server actions call Django inside the network |

- **MUST NOT** forward a whole prefix: no `rewrites` `/api/:path*` → Django, no Traefik `PathPrefix(/api)` or
  `PathPrefix(/cfg)` to Django on the site host. *Why:* that republishes the entire API under the site's name, admin
  and schema included; the closed API becomes a renamed open one.
- **This hides nothing from a determined client.** Whatever the browser may call, a script may call. The gain is a
  small designed surface, one host for the edge rules, and limits applied per visitor. So reads that only render a
  page belong in server rendering; the browser list is for interaction: sign-in and session refresh, mutations,
  incremental search and paging under the result window and budgets.
- **The list is code, reviewed like a migration**: method + path pattern per entry, kept next to the handler (or
  in the gateway labels), each entry tied to a screen that needs it. A new browser call is a new entry; an entry no
  screen uses is removed.
- **An entry limits values, not only names.** A list entry that allows known query parameter names still returns
  everything when a value is empty: the filter drops an empty `?ids=` and the lookup becomes the whole list. The
  handler validates each value (required ones present, types and counts bounded, each parameter once, page and
  page size capped), rebuilds the upstream query from the validated values instead of forwarding the query string,
  and answers 404 to anything else, so an outside probe can watch it. (2026-12-08: `?ids=` empty returned a whole
  catalogue through a site proxy.)
- **The route handler forwards, it does not trust.** It forwards `Authorization` (the session is a Bearer token from
  the generated store) and a fixed allow-list of request headers (`Content-Type`, `Accept`, `Accept-Language`,
  `If-None-Match`); it **does not pass the browser's cookies** through to Django; it strips client-sent
  `X-Forwarded-*`, `X-Real-IP` and any identity header, and sets the signed visitor header from the IP the edge
  reports, so Django's throttles and budgets see the visitor and not the frontend server; it checks `Origin` (must be
  the site) on unsafe methods; it caps the body size; it applies a timeout; it returns Django's status and body, and
  a 502 without internals when Django is unreachable.
- **Edge challenges stay off the listed API paths.** A script call cannot solve a browser challenge: bot rules
  and challenges apply to page paths, the listed API paths get per-visitor limits in Django instead.
- **Enabled cross-package flows move together.** When a product
  actually uses a frontend OAuth consent page, BFF callback or
  widget requiring matching framework and `@djangocfg` versions,
  take the compatible packages in the same qualified window
  and test that flow end to end. An API-only product with no
  enabled BFF/OAuth does not need those frontend upgrades. *Observed 2026-12-08:* a
  backend on a newer framework sent MCP consent to a frontend route the older frontend package did not have;
  the gate rolled the release back.
- **Responses are `Cache-Control: private, no-store`** unless the entry is marked public. *Why:* the API now shares
  a host whose edge cache rules were written for pages.
- **The internal origin never reaches the browser bundle.** `NEXT_PUBLIC_API_URL` is inlined into every browser
  bundle, so it **MUST NOT** hold an internal name (`http://<project>-django:8000`). Set the server's origin with
  `configureApi({ apiUrl: process.env.DJANGO_INTERNAL_URL })` in server-only code (`instrumentation.ts`, a
  `server-only` module). For the framework handler at `app/api/[...path]/route.ts`, set
  `NEXT_PUBLIC_API_PROXY_URL=/api` so the browser calls the route handler on the same origin.
- **An enabled server renderer uses the private network in every stage.**
  Server rendering and backend-to-backend calls reach Django at `DJANGO_INTERNAL_URL` (a bare `http(s)` origin on the container network, validated: no
  credentials, no path), **never** through the public origin and the CDN: that path adds the edge round trip and
  fails in bursts (`ETIMEDOUT`). Production sets it like Stage 3 does; a stage where it is unset renders through
  the public host and is not a rehearsal of production. *Observed:* about 300 failed SSR fetches in 40 minutes on a
  production that never set the variable its RC used.
- **Django knows its renderers.** An internal call carries no `CF-Connecting-IP`, so Django sees the renderer
  container as the client, and every visitor's server-rendered page lands in **one** IP-keyed throttle bucket
  (one project logged 48 414 × 429 in a day). The renderer gets a fixed private address (or a service credential)
  declared in the stage's compose, and that identity is exempt from anonymous throttles or has its own budget
  (`WEBSITE_THROTTLE_EXEMPT_IPS` or the project's equivalent). The release gate at Stage 3 and 4 checks it: an SSR
  page renders through the internal origin, Django logs the renderer's address, and a burst of SSR requests returns
  no 429.
- **An enabled multisite renderer keeps the reviewed public host.**
  A Django that picks a site, brand or tenant by `Host`, or builds
  absolute URLs (`build_absolute_uri` for canonical, `og:image`, sitemaps), sees `<project>-django:8000` on an
  internal call and serves the wrong site with internal links. The renderer sends the public host (and https) in
  a header that Django accepts only with a valid service signature and only for hosts in its own allow-list,
  applied before anything reads the host; media and every browser-facing origin stay public. Do not resolve
  public names to the edge router instead: it serves the CDN's origin certificate, which ordinary TLS does not
  trust. The release gate checks, per site: a site marker in the SSR HTML, and no internal origin or `http://` in
  canonical, `og:image` and image URLs. *Observed:* a three-brand portal served one brand on all three through a
  naive internal origin.
- **`origin: 'direct'` operations need a public host.** With the API closed, a tag in `direct_origin_tags` resolves to
  a name the browser cannot reach. Either remove the tag (the call goes through the route handler) or point it at the
  gateway host and put its paths on the gateway allow-list, recorded in `@rules/custom/`.
- **Realtime** connects to its own host or path on the gateway list with a short-lived token the server issues; the
  realtime server is never reached through the API route handler.
- **Check from outside before release**: an unlisted path under the handler and the admin path answer 404; the
  schema path answers 404; the built `.next/static` contains no internal hostname (`grep -r <project>-django`).

For an **opted-in Next server BFF**, use `createApiProxyRoute`
from `@djangocfg/nextjs/api-proxy`. Generate its method and path entries
with the TypeScript target's `browser_tags` or the schema's `x-cfg-browser: true`. Run
`pnpm exec djangocfg-check-static-origin` after building the frontend.

For a reviewed typed policy, use the same handler and opt in to the Python generator's
`browser_reviewed` output. Review the generated application operations and the explicitly selected
framework operations, and pin their semantic digest separately. One owner-approved list, not a second
proxy or a hand-written copy of generated schemas. Unsupported parameter serialization remains a
generation/adoption error; do not expand a whole namespace to make an unsupported caller pass.

The canonical request the trusted handler actually receives is the operation authority. Forward its
admitted method/path/query to the fixed internal origin, with no later reinterpretation. Duplicate
singleton queries, ambiguous typed values and unknown operations deny. Next's internal URL hostname
is not the public origin: configure the exact deployment origin on the server; do not trust browser
forwarding headers. Reuse the shared signed visitor envelope and Python verifier for metadata.
Export explicit local HEAD/OPTIONS handlers; keep auth, Origin, body, quota and no-store independent.
Test the real built runtime behind the project's existing gateway, comparing the selected operation
and forwarded target, not just status codes. If an ingress has already discarded a raw spelling, do
not claim that it can be reconstructed or refused after the fact. Exact raw-byte signatures and
uploads, streams or static-export gateways keep their separately reviewed transports.

**The generated store is the only auth engine.** Do not build a second session
layer beside it: it already refreshes before an expired token is sent and on a
401, keeps tabs in step (a `storage` signal, focus, an expiry timer), lets one
tab refresh at a time (Web Locks), and holds one session per page even when the
package is loaded more than once (a `globalThis` slot). A parallel layer hangs
on "Authenticating…" against a blacklisted token. A network error during a
refresh keeps the session; only a 400/401/403 from the refresh endpoint ends
it. `useAuth().isAdminUser` is the `is_staff || is_superuser` fold; never test
one flag alone.

### Browser storage keys

Never write a storage key string or touch `localStorage` / `sessionStorage` /
`document.cookie` directly. Framework keys are `cfg.<area>.<name>` constants
from `@djangocfg/api/storage`; an app creates `createStorage('<owner>')` and
builds keys with `storage.key('area', 'name')`. No legacy reads: a renamed key
is abandoned. For a UI value use `useLocalStorage` / `useStoredValue` from
ui-core (namespaced, quota-aware). Full rules:
`packages/api/@docs/STORAGE_KEYS.md` upstream.

## `@djangocfg/i18n`

| Subpath | Holds |
|---|---|
| `.` | runtime helpers, the provider |
| `/copy`, `/copy/testing` | `createCopy`, `Dictionaries<T>`, `checkDictionaries` |
| `/locales`, `/locales/*` | catalogues |
| `/utils` | helpers |
| `/cli` | the translation CLI |

Locale-prefixed **routing** is `@djangocfg/nextjs/i18n/*`, not this package.
When adding a nested key via the CLI, check the parent block; a hand-edited
catalogue can still diverge.

A widget owns its own translations (see [widgets](widgets.md)); an app does not
add widget namespaces to the central catalogue.

## `@djangocfg/analytics`

`.` and `/core`. GA4 pageview transport. **A pageview layer already exists**
(auto-tracks via `react-ga4`): swap the transport, do not build a second tracker.

**Never send an `application/json` Blob through `sendBeacon`.** It triggers a
CORS preflight that dies on unload while `sendBeacon` still returns `true`: the
data is lost silently. Use a same-origin proxy, or `text/plain`.

## `@djangocfg/devtools`

`.`, `/server`, `/styles`. The dev inspector and error capture;
`@import "@djangocfg/devtools/styles"` in the app CSS. `BaseApp` mounts it; it
opens on `Cmd+D` or `?debug=1` when `project` is set.

Captured errors go to `POST /cfg/monitor/ingest/`. Since django-cfg 2.4.1 the
backend stores them, one row per signature: read them in the admin or with the
MCP tools `frontend_errors_top` / `frontend_errors_recent`, not in the browser
console of one visitor.
