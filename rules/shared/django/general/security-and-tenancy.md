---
title: Security and Tenancy
status: current
version: "2.0"
audience: backend, security, qa, agents
last_reviewed: 2026-12-04
---

# Security and Tenancy

Security is a property of the **complete request and side-effect path**, not a
decorator added to a view after its query is written. Which model is the tenant
boundary here, and which permission classes exist, is in
`@rules/custom/README.md`.

## Tenant scope is derived, never accepted

Django provides no row-level security. Every tenant-owned query and mutation
therefore MUST derive its scope from **authenticated server-side identity**,
and MUST enforce it **before** object lookup, serialization, or enqueueing
work.

The ordering matters. Filtering after fetching means the object was already
loaded; filtering after serializing means it was already rendered; filtering
after enqueueing means a worker will act on it regardless of what the response
said.

**MUST NOT** treat any of these as authorization truth when they arrive from a
client: a tenant or organization ID, a role, an entitlement, an owner, a price,
a quantity, a plan, or a return URL. Each is a server-derived fact. A client may
*request*; only the server may *decide*.

**Least privilege, spelled out.** Distinguish an authenticated user, a member of
the tenant, a manager or owner, a staff operator, and a trusted internal caller.
An endpoint that only checks "is logged in" is an endpoint that any customer can
point at any other customer's data.

**Use the endpoint's intended mechanism.** An API-key route and an
internal-secret route each need their own authentication and permission
classes; inheriting the browser session's classes silently widens who can call
them.

## Do not leak existence

Return a safe response for a record the caller may not see, and avoid
diagnostic detail that reveals whether a resource exists or how the system is
laid out. A 404 that is really a 403 is usually the right answer; an error
message naming an internal service is not.

## Secrets

- **MUST NOT** put credentials in migrations, fixtures, generated clients,
  logs, request IDs, screenshots, error responses, or task arguments. Task
  arguments are the most-forgotten of those: they are persisted in the queue
  and often shown in a dashboard.
- Whether **dotenv files** are committed is a project-level decision, not a
  universal rule. A repository may deliberately commit them so a checkout is
  runnable and a rotation shows up in a diff. **Check the project's own
  configuration contract before "fixing" what looks like a leak** — and note
  that where this is the policy, rotating a key means reissuing it at the
  provider, not merely editing the file. The decision for this service is in
  `@rules/custom/README.md`.
- **Where a credential may be, whatever the storage decision.** The
  project's storage decision (private Git, host-only file) does not change
  the boundaries below. Check each one separately; passing one proves
  nothing about the next:
  1. *Build context.* The Dockerfile-specific ignore file (or the generated
     context export) excludes every dotenv and secret file: `**/.env`,
     `**/.env.*`, `**/*.secrets`, keys. Prove it on the real context, not by
     reading the ignore file: list the exported context and fail on a match.
  2. *Image layers.* No credential file in any layer of the built image.
     Check the image itself (for example `docker run --rm --entrypoint sh
     <image> -c 'find / -name ".env*"'` plus a synthetic sentinel value
     planted for the test), not the Dockerfile. `COPY django/ .` of a tree
     that holds a tracked `.env.prod` puts it in the image.
  3. *Frontend, Storybook, generated exports.* No credential in a browser
     bundle, a story, a static export or a generated client; no `NEXT_PUBLIC_*`
     or build argument carrying one.
  4. *Runtime injection.* Values reach only the service that needs them
     (Compose `env_file`/`environment` on the Django API and its workers that
     use the provider), never Next.js, Storybook or unrelated services. A
     whole-source bind mount (`../django:/app`) exposes every tracked env file
     to the container: prefer mounting the code without the environment
     folder, or record why not.
  5. *Files on the host.* Secret files are `0600` and owned by the service
     user; a `0644`/`0664` env file is a finding.
     A `git checkout` or `pull` rewrites tracked env files with the
     process umask, so a one-off `chmod` does not hold: the project's
     deploy step sets `0600` after every checkout and checks it.
- **Fail closed.** A missing or invalid credential stops the feature that
  needs it with a clear error naming the variable, never a silent fallback
  or a default key. Tests use synthetic sentinel values only.
- **Receipt without values.** An adoption or audit receipt names paths,
  file modes, variable names, services and image IDs, never a value.
- **Changing the storage itself** (moving values out of Git, rewriting
  history, rotating) is an owner decision with a staged replacement and
  validated consumers; it is not part of this check and never done in bulk.
- **Redact before logging**: authorization headers, API keys, webhook
  signatures, payment secrets, and sensitive provider payloads.
- When comparing two credentials that should match, log a **length and a
  fingerprint** of each — never the values, and never a mask that hides the
  very difference you are trying to find.
- **Never rotate a credential to debug a mismatch.** Instrument the comparison
  point instead; rotating destroys the evidence and usually moves the failure
  rather than explaining it.

### Chat bots and button callbacks

A bot that talks to staff is a second sign-in surface, so it follows the same rules as the first.

- **A chat is linked by a one-time token, never by a name.** The Hub mints 32 random bytes, stores only the hash, and lets it live minutes. It is spent by one atomic `UPDATE ... WHERE used_at IS NULL AND expires_at > now`, so a second use fails whatever the first one did.
- **The webhook secret is the credential of the public door.** Compare it in constant time; an unknown bot address answers 404, a wrong secret 403, a switched-off bot 200 with nothing done. Cap the body. Record the provider's `update_id` so a redelivery is a no-op.
- **A button id is an opaque single-use token, not data.** Bind it to the chat and the sender's platform id inside the same atomic `UPDATE` that spends it; a forwarded message, a replay or another person in the group then finds nothing to spend. Write an audit row for every press, refused or not.
- **Re-check who is pressing at press time**: the Hub user and their current seat are read again. A removed member's old keyboard does nothing.
- **A button does only what is reversible** (snooze, mark seen, open a Hub link). Anything that sends or changes data happens in the Hub under the person's own session. No tool argument is ever taken from inbound chat text.
- **Groups are read-only.** Linking one needs an admin seat; buttons that act are refused in a group.
- The platform bot token and webhook secret are plain write-only columns where the product's decision says so: never returned by a serializer, left out of the admin, masked in `repr`, never in a log line or a job argument.

## The public business API is an explicit protected door

Owner decision, 2026-12-10: **an intentionally reachable, protected
`https://api.<domain>` is the ordinary default** for products offering
REST/JSON, browser, SDK, mobile, webhook or partner API clients.
Publicly reachable is **not** anonymously readable or authorized.
A project with no public business API can keep it closed and use
[reviewed same-origin browser routes](https://github.com/commandoperator/cmdop-djangocfg-agents/blob/main/rules/shared/frontend/djangocfg/api-and-others.md#browser-calls-when-the-api-is-closed).

- **Keep Django's process on its private container network.** An approved
  public `api.<domain>` router forwards only reviewed Host/method/path
  business operations, not the full Django URL namespace. Workers,
  databases, `/admin/`, private MCP, debug, schema of a closed API,
  `/cfg/*` and dashboards remain unavailable on every public Host.
  Never add a wildcard router to make one client work.
- **Public does not mean anonymous.** Django keeps the authority:
  deliberate session/JWT, OAuth, API key or webhook HMAC grants;
  object/tenant/field/lifecycle permissions; limits on pagination,
  queries, rate, spend and served data; privacy-safe audit.
  A public Host, browser Origin, crawler flag or signed visitor
  envelope never grants account or staff permissions.
- **A browser can use the declared public API directly.** Configure
  an explicit HTTPS typed client `api_url`, never a Docker hostname
  or private secret in `NEXT_PUBLIC_*`. Validate exact CORS origins,
  preflight and `Vary: Origin`; never reflect an arbitrary origin
  with credentials. Cookie sessions need matching SameSite,
  domain, CSRF and logout tests, and Bearer clients need controlled
  refresh and per-user tenancy tests.
- **A same-origin Next BFF or gateway is optional, not mandatory.**
  A product whose API is deliberately closed, or which needs
  a bounded first-party browser/cookie/stream surface, may
  review an exact method, typed path and query allowlist.
  Reject encoded ambiguous requests, untrusted forwarding
  headers, wrong Origin, body overrun and unlisted operations.
  Forward with private no-store by default; Django still checks
  auth, tenant, CSRF, rate and spend. No blanket `/api/*` rewrite,
  `PathPrefix(/cfg)`, or implicit server-side Next handler for
  a static export.
- **Server-side rendering stays private where used.** A real
  renderer calls Django on its private service address rather
  than via the CDN. Only an explicitly enabled signed SSR bridge
  may attribute a public site or visitor, with exact trusted
  peer/Host/path and expiry checks. It does not grant staff,
  tenant or payment privileges. Test multisite canonical/OG,
  renderer quotas and no internal URLs in HTML.
- **Public third-party OAuth MCP is independently opt-in.** Only a
  product with actual external MCP clients enables a public
  profile with approved issuer/resource, PKCE/consent/stream,
  Redis replay and negative tests. A private operator-key MCP
  and the Admin have separate trust boundaries. Installing
  Django-CFG does not auto-publish `/mcp` or `/cfg/mcp/`.
  **Forward-only protocol:** new framework packages do not have
  to emulate historical MCP issuer/resource formats, token
  audiences, keyed legacy adapters or old client versions.
  Do NOT abandon a currently SERVING endpoint before the owning
  project tests the new standard in its ONE existing `new.<domain>`
  stage with authenticated client/Host/tenant/role negatives,
  proves rollback and approves cutover. The old service can
  then be retired; its protocol need not be preserved in
  the new framework package. Package release or feature flags
  alone are NOT permission to switch production callers.
- **Protect delivered catalogue data, including caches.**
  An intentionally public API host may still require a key for
  bulk inventory, while SSR catalogue and narrow Saved/Compare
  reads use a server-only key. Use the existing Cloudflare
  E0/E1 Host/path observation and one edge list writer plus
  Django per-identity/tenant entitlement, window, row/field
  and distinct-item budgets. An origin counter misses cache-hit
  HTML/Flight; prove which identity receives cached item-bearing
  responses or hold that enforcement in shadow. Include alternate
  list/detail/export/MCP routes, verified crawlers, assistants
  and approved paid clients. Pick thresholds from seven-day
  measured replay and rollback, not a universal `30 x 20` limit.
- **Prove the chosen API boundary in the existing stages.**
  Exercise real allowed/hostile CORS and credentials, CSRF on
  cookie writes, anonymous versus logged-in tenant/field denial,
  auth expiry, token refresh, quota, SSE, cache, raw/encoded path
  negatives, public Admin 404 and source/image/ingress rollback.

## Operator surfaces are private

Owner rule, 2026-12-04. An operator surface is anything that serves the team, not the visitors: the Django admin,
job and queue dashboards, monitoring and log viewers, metrics, the realtime server's admin, the proxy's dashboard,
database consoles, the API schema and docs of a closed API, and any side service we add later for ourselves
(a monitor, a status board, a review tool).

- **No public DNS name, no Traefik router, no published port** for an operator surface, on any environment that
  faces the internet. A secret path, an unlisted subdomain, basic auth or an IP allow-list alone is not private:
  scanners find hostnames through certificate logs and DNS within hours.
- **Use a qualified private browser-capable HTTP transport.** CMDOP
  reverse preview supports browser GET/POST, cookies, WS/SSE and
  revocation, but generic preview/MCP tool access is NOT proof of
  a working Django Admin session. Its optional `cmdop.preview.name`/
  `cmdop.preview.port` labels and loopback port require machine-owner
  approval. Verify actual workspace authentication, request Host,
  Origin/Referer, cookies and CSRF, Django staff MFA/OTP, expiry,
  revocation, audit, redirects and emergency recovery on the REAL
  browser link. Until admitted, use an independently verified private
  Access ingress or authorized SSH forward; do not open Admin publicly.
- **Private transport is not Django authorization.** Keep staff login,
  OTP/TOTP/MFA, model/tenant/field permissions, CSRF and audit.
  A disabled import/export feature must deny the actual named and
  fallback routes, including on a private Admin. Do not relax an
  existing MFA challenge merely because CMDOP workspace login works,
  or treat a hidden button/global permission code as route denial.
- **Django refuses the admin on public hosts** even if a router appears by mistake: `admin_access.allowed_networks`
  can restrict the caller network. Set `operator_access.hosts` for shared staff routes and
  `admin_access.hosts` if the admin uses a different private host. Guarded routes answer 404 on public hosts.
- **A private admin keeps the standard path `/admin/`.** Once the tunnel and the host guard close it, a secret
  path protects nothing and costs configuration, a warning and confusion in checks. Owner, 2026-12-08: all our
  private admins use the admin path. The guard (`admin_access.hosts` naming only the private host) is what keeps
  `/admin/` at 404 on every public host; Django's W011 about the default path is expected on such a deployment.
  A project that moves from a secret path keeps the old path answering 404, not redirecting.
- **Verify stable native `/admin/` on the real private link.**
  The preview may rewrite upstream Host to localhost, consume
  Authorization or alter Origin/Referer. A successful bare GET
  or hand-set Host is NOT a browser authorization gate: test
  actual login/MFA, cookies/CSRF, allowed CRUD, denied transfers,
  logout/revocation and public-host 404. The product's frontend
  Admin shell is not Django's native Admin.
- **Without CMDOP** the same rule holds with another private path the owner chooses (a zero-trust access proxy, an
  SSH forward for a one-off); the choice is recorded in `@rules/custom/`. Never a public login page in front of it.
- **Check with [`tools/outside-check.py`](https://github.com/commandoperator/cmdop-djangocfg-agents/blob/main/workflow/base/tools/outside-check.py)**:
  from a workstation (`--host`) and on the server (`--container`, `--django`, `--direct-origin` with forged
  `Host`/`X-Forwarded-*`). It replaces hand checks; a finding fails the release gate.
- **Check from outside before release**: every public host answers 404 for the admin path, the schema path and the
  dashboards. Every host routed to the same Django counts, the MCP and other secondary hosts too: a guard or router
  written for the API host does not cover them (*observed 2026-12-08* in two projects: the MCP host served the
  production admin login); `docker ps` on the server shows no Traefik router label on an operator container; DNS has no name
  for an operator surface.

Run `cfg exposure check` from the build host with the public site and gateway origins and the
Compose project name. The check probes the operator URLs and inspects Docker router labels and bound ports.

## The operator surface is not an exception

Restrict admin actions with the same care as API actions. **Admin convenience
is not authority to bypass a tenant or lifecycle rule** — an action that a
service refuses must not be reachable by a staff member clicking a button, or
the service's rule is decorative.

## Money and provider-owned state

Prices, customer identity, subscription state, invoices, usage and entitlements
are **server-owned**.

- A client may request a checkout. It may not choose the amount, mark a
  subscription active, or supply a return URL that changes a trust boundary.
- **An intermediate provider response is not success.** Final state becomes
  authoritative only through reconciliation of the provider-owned event.
- Free and paid flows have different semantics — do not let one inherit the
  other's assumptions by sharing a code path that was written for only one.
- Preserve idempotency around checkout, cancellation and webhooks, and **test
  the replay**, because replay is the case that happens in production and never
  in development.

## Review checklist

- Is tenant scope derived from server-side identity **before** any object is
  loaded, rendered, or enqueued?
- Does the endpoint use its intended auth mechanism, at least privilege?
- Does the business API have an explicitly approved public Host and
  exact method/path, Django auth/tenant/field/quotas, CORS/CSRF and
  no unlisted Admin, schema or private MCP exposure?
- Is the browser's selected direct `api.<domain>` or optional bounded
  same-origin BFF supported by real client tests, without internal
  Docker URLs or credentials in built bundles?
- Is every operator surface denied on ALL public Hosts, with a
  qualified private browser HTTP transport, Django staff MFA/CSRF,
  role/field restrictions and revoked-session tests?
- Is any client-supplied value being trusted as authorization or as a price?
- Are secrets absent from responses, logs, generated artifacts and task
  arguments?
- Does provider state become authoritative only after reconciliation?

## A refusal reads as nothing

An endpoint that explains a record a person may not see answers the same 404, with the
same body, for a stranger, another tenant's id and a missing id. A distinct state (for
example "expired, 410") is allowed only after the caller has been resolved as allowed.
