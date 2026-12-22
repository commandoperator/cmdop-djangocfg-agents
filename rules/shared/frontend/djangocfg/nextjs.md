---
title: "@djangocfg/nextjs"
status: current
version: "2.1"
audience: frontend, agents
last_reviewed: 2026-12-22
---

# `@djangocfg/nextjs`

Next-only **server** utilities. Everything here is a subpath import; the root
does not re-export them.

| Subpath | For |
|---|---|
| `/sitemap` | `createDjangoSitemap`, `createSitemapIndex`, `tenantSources`: the Django-backed sitemap |
| `/og-image` | Page metadata, not card rendering: `makeMetadataFactory` / `createMetadata` write title templating, canonical, hreflang, OpenGraph, Twitter and icons from one bound factory (the cards themselves are `opengraph-image` routes built with `widget-ogimage`) |
| `/health` | Health endpoint |
| `/navigation` | Navigation helpers |
| `/config` | App config; `createViewport`, `createManifestMetadata` |
| `/pwa`, `/pwa/manifest`, `/pwa/worker`, `/worker` | PWA manifest and service worker |
| `/auth` | server-side auth helpers for the App Router |
| `/human-check` | bot-check helpers |
| `/monitor` | Error reporting endpoint |
| `/ai` | AI route helpers |
| `/i18n`, `/i18n/server`, `/i18n/client`, `/i18n/proxy`, `/i18n/navigation`, `/i18n/routing`, `/i18n/request`, `/i18n/components` | `next-intl` wiring |

SEO policy (canonical, robots, redirects, sitemaps, structured data) is [SEO and indexing](../general/seo-and-indexing.md)
plus the project's own rule page; this page only says which import provides the mechanism.

## Backend-first business-data ownership

When a read originates in Django, first qualify its existing authorized
service-level cache. Keep the source of truth and invalidation there,
rather than another persistent copy of every API result in Next.
Use request-local React deduplication and explicit no-store where
Next must retain no shared data; verify the resulting rendering mode.
Remove redundant unstable_cache wrappers only when the corresponding
backend contract and load are qualified. Preserve useful public
HTML/ISR, distinct CDN representations and session-scoped browser
query caching. Any duplicate persistent data cache must justify its
own latency/availability benefit, complete keys, invalidation and
bounded lifetime. See [shared business-data caching](https://github.com/commandoperator/cmdop-djangocfg-agents/blob/main/rules/shared/django/general/services-errors-and-integrations.md#shared-business-data-caching-belongs-to-the-service).
Do not globally disable useful rendering caches, introduce a new
proxy/cache service or connect Next directly to Django's internal
Redis storage.

## Native runtime caching for self-hosted apps

Prefer native settings for a single production standalone instance
with measured ISR/data filesystem growth. Independently qualified Next
16.4.6 and 16.5.1 work with the existing Core 2.1.715 factory:

    export default createBaseNextConfig({
      cacheMaxMemorySize: 50 * 1024 * 1024,
      experimental: { isrFlushToDisk: false },
    });

50 MiB is an illustrative payload budget, not a total Node RSS cap.
Disk flush is experimental. Qualify the actual installed Next version
and topology; do not extrapolate to dev, static export, Cache Components,
custom handlers/adapters or multiple replicas. No new package/service.

Distinguish the caches:

- ISR/HTML/RSC freshness is not eviction. Open route keyspaces can
  retain control metadata even when payload entries are evicted.
  Preserve useful public ISR; qualify complete finite admission and
  selective dynamic/no-store without truncating valid catalogues or
  interpreting upstream outages as real 404.
- Explicit server data/fetch: force-no-store read bypass may still
  write through unstable_cache in these versions. Keep useful bounded
  fixed-family reads and review redundant retention against Django.
- A cached `fetch` (`next.revalidate`) is keyed by its URL, body and all request
  headers except `traceparent`/`tracestate`. One header that changes per call
  (request id, timestamp, signature) means no hit ever: each answer is a new
  file and Django gets every request. Check both sources: headers your code or
  service identity adds, and the generated client's own (`@djangocfg/api`
  up to 2.1.760 sends `X-Client-Time` from the server too; there pass
  `headerPolicy: 'explicit'` on public calls and set `Accept-Language` yourself).
  Where a header must change, cache the result by name and parameters
  (`unstable_cache`), never drop a required signature. `Authorization` is in the
  key as well: signed-in answers are stored per token, so keep private reads
  `no-store`. Prove it with two identical requests and one hit on Django.
- Route/tag metadata and process RSS require their own measured
  bounds. A payload LRU or custom handler is not a universal cap.
- The image optimizer has a separate disk budget. In these tested
  versions isrFlushToDisk=false also disables native image disk caching.
  Verify existing unoptimized/CDN paths or cold/warm image CPU/latency.
  images.maximumDiskCacheSize does not limit ISR/data files.
- Webpack/Turbopack/BuildKit are build caches, not runtime ISR.
- Browser query/Router cache and CDN have different ownership. Follow
  [State and Data](../general/state-and-data.md) for client reads and
  [SEO and indexing](../general/seo-and-indexing.md) for public HTTP
  cache safety, cookies, locale, private responses and canonical/RSC.

Adopt in the existing product stages. Bind exact source/lock/image;
read actual deployed .next/required-server-files.json, not only source.
Verify cold/warm valid/unknown/error, canonical redirects, locale/SEO/RSC,
private/tenant/authorization, load/CPU/API/DB/RSS, invalidation and
actual generated files. Confirm post-cutover runtime, retain a recoverable
previous image, retire only the proved disposable old writable layer
under the existing host disk/retirement rules. Measure physical device
free space rather than Docker logical size. No hot purge, global prune
or routine Storybook build.

Only when measured multi-instance/persistence needs justify it evaluate
an existing version-supported handler with bounded storage, serialization,
isolated eviction and cross-instance invalidation. Do not install
compulsory Redis for Next, add a daemon/cron, patch private Next internals
or globally force dynamic. See
[Next self-hosting](https://nextjs.org/docs/app/guides/self-hosting) and
[Firebase server caching](https://firebase.google.com/docs/app-hosting/configure-server-caching).

## Traps

- **The locale is shared across the family's hosts.** `createProxy` and `useChangeLocale` write `NEXT_LOCALE` with `Domain=` the
  registrable domain (`hub.example.com` and `team.example.com` share `example.com`) and expire the host-only twin; localhost
  and IPs stay host-only. A multi-label public suffix not in the built-in list needs `NEXT_PUBLIC_COOKIE_DOMAIN`. Needs
  `@djangocfg/nextjs` with `i18n/shared-locale`; do not write `NEXT_LOCALE` by hand.
- **File-convention routes bypass the locale proxy only if you say so.** `app/icon.tsx`, `apple-icon.tsx`, `manifest.ts` have
  no file extension; exclude them in `proxy.ts` `matcher` (see [app-icons](app-icons.md)).
- **This is not `@djangocfg/ui-core`.** Router *adapters* live in ui-core
  (`@djangocfg/ui-core/adapters/nextjs`); server utilities live here.
- **`/i18n/client` is a client entry, `/i18n/server` is not.** Importing the
  server one into a client component pulls `server-only` into the browser graph
  and fails the build with a message about the wrong file.
- **Check the export map before importing a subpath.** The list above can lag a
  release; `package.json` `exports` is the truth.
