---
title: Fast pages
status: current
audience: agents and developers shipping public pages
last_reviewed: 2026-12-08
---

# Fast pages come from caches and cheaper queries, not hardware

This page is about the server's answer. What the browser then has to load and run: [page weight](page-weight.md).

A slow public page is fixed in this order: remove calls (cache), make the remaining calls cheap (queries and
indexes), and only then add workers or an edge cache, each on a measurement. More hardware first hides the
cause and comes back under the next crawl.

*Observed (one product, production, 2026-12-08):* crawlers at about 5 pages/s; every render asked the API again
for the same data (in 30 minutes: 9 571 detail, 8 519 similar, 8 252 translation calls); one line in a shared
layout made every page dynamic and uncacheable; 6 API workers queued, so calls took 4-60 s; a paginator counted
3.6 M rows per shelf (1.7 s for a number nobody shows); a sort on a computed value had no index (1.6 s).

## Rules

1. **Every public page family states its cache budget** in its plan or route: static, ISR with its revalidate
   time, or dynamic with the reason. The release checks the build output (static / ISR / dynamic per route)
   against it. A shared layout reads no request headers or cookies: that one read makes every page below it
   dynamic. Per-request facts come from runtime configuration or a client island.
2. **Cache what is shared, measure before you cache.** Count in the access log how many distinct keys and how
   many repeats a call has. Data many pages use (per model, per brand, per locale) goes through the framework
   data cache with a TTL and tags. Repeats on unique pages (millions of keys, a wide crawl) are absorbed only by
   the edge; on the origin, make each call cheaper instead. Never cache millions of keys on the container disk.
3. **Lists never count what they do not show.** A shelf uses limit+1 or a cursor; a total that is displayed
   uses a cached or estimated count (the framework pagination's count mode).
4. **Every hot sort and filter has an index that serves it.** A computed sort key becomes a stored column; list
   queries select card columns only. Check with `EXPLAIN` on the view's own queryset: no external merge sort, no
   sequential scan of the big table on a hot endpoint.
5. **Workers come last and only with a measurement**, sized against the database pool and memory.
6. **The edge cache is the last layer.** It works only after the origin sends `public, s-maxage,
   stale-while-revalidate` on anonymous HTML; bot rules come after analytics names the crawler.
7. **Speed is a release gate**, like the 429 gate ([stages](stages.md)): per page family, origin TTFB warm and
   cold; API calls per page (load a second item of the same group and count); the cache status of a repeated
   anonymous request. Count calls on the release candidate, where production traffic does not blur them.

## Tools that worked

- A read-only `EXPLAIN` probe over the view's own queryset.
- Timing the API from the site container over the private network, so the edge does not blur the number.
- Calls per page counted from the release candidate's access log.
