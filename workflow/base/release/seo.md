# SEO: release gate and upkeep

The rules a public site keeps are in [SEO and indexing](https://github.com/commandoperator/cmdop-djangocfg-agents/blob/main/rules/shared/frontend/general/seo-and-indexing.md).
This page is when to check them and what to do when Search Console writes. Results go to the project's
`@seo/reports/YYYY-MM-DD-<slug>.md`; a decision changes `@seo/site/`; code work is a track in `@dev`.

## Registration, once per site

- Search Console: a **domain** property (covers every subdomain and scheme), the sitemap index submitted.
- Bing Webmaster: imported from Search Console, the same sitemap; IndexNow key served where the framework module
  is on.
- GA4 property and web stream, linked to Search Console; the first-party analytics on.
- The project's `@seo/README.md` names all of them.

## The release gate (any release that touches public pages, routing, headers, robots, sitemaps or edge rules)

Before (on `new.<domain>` or the candidate) and after (on production), run
`make seo-check HOST=https://<host>` from the project. Keep the resulting
report in `@seo/reports/`. The command tests the live HTTP contract and
checks the rendered Compose configuration for public Django routers.

Set up `seo.check.json` in the project root using the
[configuration example](../custom-template/seo.check.example.json).
Supply an isolated known-deleted URL, canonical samples for each page type
and locale, and the exact Django services and gateway paths. During a rehearsal,
set `missing_paths.deleted` to `null` if no deleted record has been verified. The
report marks that check blocked and the command exits with a failure status. A project with
recorded AI policy exceptions can override the relevant entries in `ai_tiers`.

Complete these checks alongside the automated report:

1. **Probes**: the home page, one hub, one item page and one localized page, with a browser, a Googlebot and an AI
   search user agent: 200, the expected canonical, no unexpected `noindex`.
2. **robots.txt and sitemap diff** against the last release: no new `Disallow` under `*`, no lost section, sample
   URLs answer 200 and are canonical.
3. **Metadata sample**: canonical, `hreflang` reciprocity, title, description, JSON-LD on one page per type.
4. **Search Console live test** (URL Inspection → Test live URL) on the home page and two deep pages: "URL is
   available to Google", the rendered HTML shows the content.
5. **Speed**: GET probe MISS then HIT; a Lighthouse run on the heaviest template.
6. **Analytics readback**: tag, Realtime visit, one test conversion, the server event.
7. **Edge**: the security event log shows no hits on verified bots; challenges only where intended.

A failure on production is rolled back or fixed like an outage, the same day.

## Schedule

| When | What |
|---|---|
| Daily for a week after an SEO-sensitive release or an edge rule change | probes, security events, crawl stats |
| Weekly | Search Console messages and the Pages report triage (below); Core Web Vitals; analytics human vs crawler numbers |
| Monthly | a full audit: indexed vs submitted per sitemap, top queries and pages, structured data reports, Bing numbers, the bot-exclusion list in GA, robots and AI tiers still current |

## When Search Console writes

Messages carry a reason and a link, never the URLs: open Pages → the reason → examples, and request the examples
as Googlebot before changing anything. Mail about URLs "in a sitemap" is our fault by definition: we submitted a URL
that redirects, 404s or errors; fix the generator first. If every sampled URL already answers 200, the mail
describes what Google held; read it in the console and change nothing.

| Reason | Usual cause | Fix | Check |
|---|---|---|---|
| Not found (404) | moved or retired URLs without a 301; sitemap listing deleted records; a transient error cached as 404 | 301 to the real successor, or let it 404/410; fix the sitemap predicate to match the page | sample examples as Googlebot |
| Page with redirect | a sitemap or internal link points at the non-canonical form | emit the final URL in sitemaps and links | sitemap sample: no 3xx |
| Server error (5xx) | cold render past the time limit, a restart, pool exhaustion, a strict client rejecting a loose schema | fix the cause, then Validate fix | examples answer 200 fast |
| Duplicate, Google chose a different canonical | near-identical pages (locale copies, filters, variants), HTTP and HTTPS both 200 | distinct value per page; align canonical signals; 301 unintended variants | URL Inspection shows our canonical |
| Duplicate without user-selected canonical | a template without `rel=canonical` | add it in the shared layout | view source on each page type |
| Crawled, currently not indexed | thin pages, very large catalogues | add real content or `noindex`; never request indexing in bulk | indexed per sitemap over time |
| Discovered, currently not indexed | crawl demand on a new or very large site | internal links, smaller bounded sitemaps, speed; submit the strongest pages first | crawl stats |
| Soft 404 | empty results or a missing record served with 200; old URLs redirected to an unrelated page | a real 404, or a reviewed successor | examples answer 404 or the successor |
| Blocked by robots.txt or 403 | an edge rule challenging Googlebot, or a third-party host | allow verified bots at the edge; ignore hosts that are not ours | Googlebot probe; security events |
| Structured data (Product, Breadcrumbs...) | fields the record does not back; wrong positions | emit only backed fields; fix the builder once in the shared package | Rich Results test |

Counts that are not defects: tens of thousands of "Page with redirect" after a move; old 5xx rows that answer 410 or
308 today (probe, then Validate fix); "Discovered, not indexed" in the tens of thousands on a new domain; 404s for
sold or removed inventory once the sitemap is clean (a new validation fails again, do not restart it).

Validation: "We're validating" takes about two weeks, note the end date; "Some fixes failed" is a new batch of
examples, not a verdict on the fix.

## Where things are written

| What | Where |
|---|---|
| A measurement or a check | `@seo/reports/YYYY-MM-DD-<slug>.md` (dated, never rewritten) |
| The site's strategy, keywords, decisions | `@seo/site/` |
| A cause that repeats across projects | reported to the practice maintainer, so it lands in this page |
| Code changes | a track in the project's `@dev` |
