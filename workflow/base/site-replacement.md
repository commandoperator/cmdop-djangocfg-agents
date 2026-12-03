# Replacing a live site: `new.<domain>` first

A new version of a public site never replaces the live one in one step. It is
published first at **`https://new.<domain>`**, looked at there by the owner and
the agents, and only then takes over the main hostname. A private preview
([build host and previews](build-host.md)) is a short-lived share for review
during development; `new.<domain>` is the standing staging address of the
release candidate.

## What `new.<domain>` is

1. **A production build**, not a dev server: the frontend built and started
   (`next build` + `next start` or the static export), Django without reload,
   `DEBUG=false`. A dev contour (hot reload, file watchers) never gets a public
   hostname.
2. **Isolated data**: its own database and Redis with test or synthetic data,
   its own secrets, mail to the console or a test inbox, no real payments, no
   real leads into the CRM, no writes to production storage. Public URLs in
   the build (`NEXT_PUBLIC_*`, site/API URL settings, `ALLOWED_HOSTS`,
   CSRF/CORS) point to `new.<domain>`, never to `localhost` or the production
   API.
3. **The same path as production**: a proxied DNS record in the project's
   Cloudflare configuration, the host's shared reverse proxy (Traefik) routing
   by labels **on the app containers themselves**: the frontend for
   `Host(new.<domain>)`, the backend for its API path prefixes with a higher
   priority. No nginx or other proxy container between Traefik and the app;
   path blocks, header rules and cookie stripping are Traefik middlewares. The
   zone's existing origin certificate covers it (`*.<domain>` is one level
   deep: use `new.<domain>/api/`, not `api.new.<domain>`). No direct port, no
   tunnel. The app's server-side calls use the same public URL.
4. **Closed from indexing at the edge, by hostname**: a Cloudflare Transform
   Rule `http.host eq "new.<domain>"` that sets the response header
   `X-Robots-Tag: noindex, nofollow, noarchive`, kept in the project's
   Cloudflare configuration in Git; a Traefik header middleware on the same
   routers is the second lock.
   - **Never in the build**: no `noindex` meta and no `robots.txt`
     `Disallow: /` baked in. The same build becomes the live site at cutover,
     and a forgotten flag deindexes it. (If the app must set it, it decides
     from the request host at runtime.)
   - `Disallow` also stops crawlers from reading the noindex, so the URL can
     still be listed from links.
   - Not in any sitemap, not in Search Console, not linked from the live site;
     canonical tags point to `new.<domain>` itself, never to the live page.
   - A login wall (Cloudflare Access) only when the staging shows private
     content.

## Order

1. **Before**: a search baseline (Search Console clicks, indexed pages, top
   URLs) and the redirect map: every live URL whose path changes -> its new
   path (301), checked against the live sitemap and the top-traffic URLs.
2. **Staging**: the project chat or session builds and routes the service on
   the build host; the router answers at the origin for `Host: new.<domain>`;
   then the DNS record and the edge noindex rule are applied from the
   operator that holds the Cloudflare tokens; then the public check: status,
   `x-robots-tag`, `cf-ray`, a data page in a real browser, the live site
   unchanged.
3. **Cutover**: one reviewed change moves the main hostname's routing to the
   new build; the old one is kept for rollback. Right after: no
   `x-robots-tag: noindex` and no noindex meta on the live domain,
   `robots.txt` allows crawling and names the sitemap, canonicals point to the
   live domain, the redirect map answers 301, sitemap URLs return 200, lead
   forms work (without sending a real lead).
4. **After**: resubmit the sitemap in Search Console and Bing, watch coverage
   daily for a week (404, redirects, soft 404), write the report. Then
   `new.<domain>` either stays as the next staging address or its DNS record,
   edge rule and labels go in one change.
5. A move to a **different domain** adds Change of Address in Search Console,
   Bing Site Move and 301s kept for at least twelve months.

Record the staging host, the source revision and the cutover in the project's
deployment notes and its `@dev` plan.
