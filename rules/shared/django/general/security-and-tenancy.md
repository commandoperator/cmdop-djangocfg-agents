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

## The API is not on the internet

Owner rule, 2026-12-04, for every project from its first deploy. A public API is the widest door for bulk copying
and attacks, and behind server rendering it cannot even tell visitors apart (all of them arrive as the site's own
server).

- **Django listens only on the project's internal Docker network**: API, admin, MCP and workers have no Traefik
  router, no published port and no public DNS name of their own.
- **Server rendering calls Django inside that network** by an explicit absolute internal origin (for example
  `http://<project>-django:8000`), never through the public edge. When the API needs the visitor, the frontend
  server forwards it as a signed, short-lived header that Django trusts only from that network.
- **The browser never calls Django directly.** It calls the site's own origin, and only a listed set of method +
  path: a route handler on the site forwards those to Django's internal origin, and where there is no Next server
  (static export, realtime, large uploads) the gateway routes only the listed paths. A blanket `/api/*` rewrite or
  path prefix to Django is the public API again. Page reads go through server rendering, not the browser. The
  mechanics: [Browser calls when the API is closed](https://github.com/commandoperator/cmdop-djangocfg-agents/blob/main/rules/shared/frontend/djangocfg/api-and-others.md#browser-calls-when-the-api-is-closed).
- **Authorize the observed canonical operation, not URL spelling.** A trusted ingress may normalize a request
  before the browser handler sees it. Check the actual method, reviewed operation, typed path and complete query;
  forward exactly that admitted target to the fixed internal origin. Django applies that operation's own auth,
  tenant/object scope and limits. Do not claim to recover discarded original bytes or trust browser original-URI
  headers; an operation whose signature really binds raw bytes needs a separately proved earlier boundary.
  Keep ingress sanitation and default-deny for unknown/ambiguous operations, unsupported methods and parameters.
- **One server-issued visitor envelope.** Reuse the signed visitor receiver in the common edge layer for optional
  visitor IP and public origin attribution. Explicit trusted socket peers and a server secret are required.
  Neither a signed visitor nor an attributed origin grants account, tenant, entitlement, bot exemption or CSRF
  authority. Preserve the actual connecting peer and ordinary authorization checks.
- **Admin and operator tools are reached privately** (a CMDOP private preview), never through a public path, secret
  or not: [Operator surfaces are private](#operator-surfaces-are-private).
- **What must be public goes through one gateway host with an explicit allow-list**, path by path: a paid API by key,
  MCP, provider webhooks and OAuth callbacks. Everything else answers 404 at the gateway.
- **An exception is a recorded decision**: a project whose product is a public API writes it in
  `@rules/custom/` together with the gateway allow-list.

## Operator surfaces are private

Owner rule, 2026-12-04. An operator surface is anything that serves the team, not the visitors: the Django admin,
job and queue dashboards, monitoring and log viewers, metrics, the realtime server's admin, the proxy's dashboard,
database consoles, the API schema and docs of a closed API, and any side service we add later for ourselves
(a monitor, a status board, a review tool).

- **No public DNS name, no Traefik router, no published port** for an operator surface, on any environment that
  faces the internet. A secret path, an unlisted subdomain, basic auth or an IP allow-list alone is not private:
  scanners find hostnames through certificate logs and DNS within hours.
- **It is reached through the machine's private tunnel**: the container is labelled
  `cmdop.preview.name=<name>` (and `cmdop.preview.port=<port>` when it publishes several), its port published on
  `127.0.0.1` only, and the team opens it through the private preview address of the server's machine, signed in
  through the workspace ([previews](https://github.com/commandoperator/cmdop-djangocfg-agents/blob/main/workflow/base/host/build-host.md#reviewing-a-private-preview-not-a-port)).
  A guest gets a time-limited share link to that one surface. Adding the label on a production machine is the
  machine owner's decision, like any exposure.
- **Authenticated private transport plus ordinary application authorization.** The tunnel decides who may reach
  the operator surface and enforces workspace identity, scoped access and revocation. Django retains its normal
  staff sign-in, permissions and CSRF checks. For a verified tunnel-only deployment, an additional application-level
  OTP/TOTP challenge is optional, not a mandatory release gate. Do not require enrollment, a package upgrade or
  duplicate login infrastructure merely to add that challenge. This does not permit a public Admin route or replace
  the tunnel with BasicAuth. Preserve existing protections until the private path and external/direct-origin denial
  are actually verified.
- **Django refuses the admin on public hosts** even if a router appears by mistake: `admin_access.allowed_networks`
  can restrict the caller network. Set `operator_access.hosts` for shared staff routes and
  `admin_access.hosts` if the admin uses a different private host. Guarded routes answer 404 on public hosts.
- **A private admin keeps the standard path `/admin/`.** Once the tunnel and the host guard close it, a secret
  path protects nothing and costs configuration, a warning and confusion in checks. Owner, 2026-12-08: all our
  private admins use the admin path. The guard (`admin_access.hosts` naming only the private host) is what keeps
  `/admin/` at 404 on every public host; Django's W011 about the default path is expected on such a deployment.
  A project that moves from a secret path keeps the old path answering 404, not redirecting.
- **Verify the private path through the real tunnel link**, signed in through the workspace, never with a request
  that sets the private `Host` header by hand: the tunnel may forward another host to the application, and only
  the real link shows it. The CMDOP preview reaches the application with the loopback host of the published port, so `admin_access.hosts` lists the preview host plus `localhost` and `127.0.0.1` (loopback cannot reach Django through the public proxy). Guard by host, not by network: preview requests carry the edge address in `X-Forwarded-For`, so `admin_access.allowed_networks` set to loopback or the gateway would refuse the preview. *Observed 2026-12-08:* a forged-Host check answered 302 while the real link gave 404.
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
- Is Django reachable only on the internal network, and is every public path on the gateway allow-list?
- Does the browser reach only a listed set of method + path on the site origin (no blanket `/api/*` rewrite or prefix
  to Django), and does the built bundle contain no internal hostname?
- Is every operator surface (admin, dashboards, monitoring, side services) without a public DNS name, router or
  port, reached only through the private tunnel, and does every public host answer 404 for it?
- Is any client-supplied value being trusted as authorization or as a price?
- Are secrets absent from responses, logs, generated artifacts and task
  arguments?
- Does provider state become authoritative only after reconciliation?

## A refusal reads as nothing

An endpoint that explains a record a person may not see answers the same 404, with the
same body, for a stranger, another tenant's id and a missing id. A distinct state (for
example "expired, 410") is allowed only after the caller has been resolved as allowed.
