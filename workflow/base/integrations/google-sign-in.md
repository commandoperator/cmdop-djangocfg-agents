---
title: Google sign-in and One Tap
status: current
version: "1.0"
audience: agents, developers, maintainers, operators
---

# Google sign-in and One Tap

The settings themselves are in the framework's guide
([Google](https://djangocfg.cmdop.ai/features/integrations/oauth/google)). This page is the order, the proof and what goes wrong.

1. **One Google web client for each Django.** Name it in the project's guide by its name and the last characters of its id. One Google project may hold
   the clients of several products: compare the full id with the running server's before you edit one.
2. **Django:** `GoogleOAuthConfig.from_env()`, then `one_tap_enabled`, `one_tap_signup_enabled` and `one_tap_link_verified_gmail` as the project wants them.
   Without a client id there is no button and no prompt. Staff do not get in by One Tap before they have connected Google in their settings.
3. **Edge:** on each site's own host exactly two paths go to Django, `/cfg/accounts/oauth/google/one-tap/challenge/` and `.../exchange/`, not the whole of
   `/cfg/`. The cookie belongs to the site, so an API on another host cannot serve them. Write down what the other `/cfg/` paths answer before, compare after.
4. **Page:** `googleOneTap` on public front pages, in every language, for guests. Never on the sign-in page, beside a form or in a checkout. A CSP allows
   only the addresses of Google Identity.
5. **Google's console:** JavaScript origins (scheme and host, no path) as well as redirect URIs. After saving **reload the page and read the list
   again**: a banner over the Save button can swallow the click, and nothing says so. A change takes from five minutes to a few hours.
6. **Proof:**
   - `manage.py oauth_check --one-tap` (django-cfg 2.4.272) prints the origins to compare and asks both paths of every site from outside;
   - the page's own request to `accounts.google.com/gsi/status` answers 200: Google accepts the origin;
   - the prompt seen **by a person** in a browser with a Google account and on a phone, where it covers neither the search nor a form. In Chrome the
     browser draws it outside the page, so no screenshot of the page shows it: an agent that does not see it has proved nothing;
   - one sign-in by a person, still signed in after a reload.

**No prompt?** Look in this order: the origins, the two paths, the CSP, whether the visitor is a guest at all, and Google's own pause after somebody closed it.
Several sites on one client show one app name on Google's screen.

A new site gets its origin and redirect URI at Google together with its DNS, before the release.

## Settings that no commit shows

Google, Search Console, DNS and the like are set by hand. What was set, where, when and how it was read back goes into the project's guide the same day.
