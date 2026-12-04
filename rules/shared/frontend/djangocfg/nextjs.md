---
title: "@djangocfg/nextjs"
status: current
version: "2.0"
audience: frontend, agents
last_reviewed: 2026-11-05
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
