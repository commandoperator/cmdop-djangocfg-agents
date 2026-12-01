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
