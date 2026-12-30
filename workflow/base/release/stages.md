# Stages: from design to production

Owner, 2026-12-03: one line of stages for every product on this practice, so that Storybook, the dev build and
production follow one another instead of every session building its own copy. Before this, one product had 133 lab
folders and another had 34 release folders in three days. Nobody could tell which Storybook was the real one, and
the build host's data disk filled up.

Each stage below has **one environment per project**, an entry, an exit and an owner. A task goes through the
stages in order; several tasks run in parallel in their own lanes. The other pages of this practice describe how to
work inside a stage; this page is the order between them.

## Pages of the way to production

| Page | What |
|---|---|
| this page | The stages, their environments, exits, owners, labs and kept builds |
| [custom-template/release-checklist.md](../custom-template/release-checklist.md) | The release checklist, copied into the roadmap plan before stage 4 |
| [site-replacement.md](site-replacement.md) | A new site or redesign: `new.<domain>` first, cutover and search steps |
| [switch-without-a-gap.md](switch-without-a-gap.md) | Replacing a web container: the twin, the drain, the measurement |
| [data-safety.md](data-safety.md) | Data before a release: host backup versus the release dump, restore proof, the way back for data |
| [ai-agent-policy.md](ai-agent-policy.md) | Telling AI agents a site is off-limits, checked at stage 3 |
| [multi-agent-lanes.md](../teamwork/lanes.md) | Capacity, claims, retirement and coordination |
| [build-host.md](../host/build-host.md) | Previews, images kept for rollback, Docker cleanup |

## The line

| # | Stage | Environment (one per project) | Exit: what is green before the next stage |
|---|---|---|---|
| 0 | Design | references in the repository ([design flow](../design/README.md)) | accepted references cover every state the task touches. For a new direction, select the high-fidelity concept and distill the guide before drawing and accepting SVG wireframes and reviewing the final renders |
| 1 | Story | the project's sole canonical Storybook, from committed main on the build host, one private CMDOP preview ([Storybook first](../storybook/README.md), [previews](../host/build-host.md)) | compared with the reference; both themes; widths 390 and 1440; axe on the touched stories |
| 2 | Integration | the project's dev stack on the build host (API + frontend dev servers, seeded test data), one private preview | fixtures swapped for generated hooks without changing the component; gates once per batch; framework versions current ([framework updates](../upstream/framework-updates.md)) |
| 3 | Release candidate | the production build of one commit of `main`, on isolated data: `new.<domain>` for a new site or a redesign ([site replacement](site-replacement.md)), the project's staging host otherwise | the owner or the reviewing agent looked at it; search checks; redirect map on the new paths |
| 4 | Production | the live domain, by the project's release procedure; the previous build kept for rollback | post-cutover checks of the project; monitors green |
| 5 | After | — | a week of monitoring; the task's lab bulk trimmed; old builds removed (below) |

The numbered steps in the [design flow](../design/README.md#stages) describe work inside Design up to its handoff. The handoff takes the accepted references into delivery Stage 1, Story.

A small change skips the stages it does not touch (a backend fix has no stage 1); it never skips an exit it does
touch. Stage 3 for an ordinary release of an existing site is the project's staging host, or none when the project
has none: then stage 4 goes ahead with the rollback ready, and the project's custom layer says so.
An existing docs-only static publication may use isolated artifact acceptance
without a standing public RC only under its documented owner-approved direct
publication procedure (for example an existing Nextra documentation site).
Exact artifact/link/SEO, strict origin/public readback and paired asset
retention/rollback still apply. This does not waive the new-site/redesign
or changed-authentication/data release gates.

**Optional browser proxy, signed SSR and third-party public OAuth MCP have
feature-specific release gates, not automatic installation requirements.**
A product with only a protected direct `api.<domain>` business API does not
need an additional Next BFF, SSR bridge or site-origin public OAuth
deployment. When the owner ENABLES one of these features or a release
CHANGES any existing live authorization surface, its single Stage 3
must verify real Host/method/path ingress, relevant bearer/cookie
auth, Origin/CSRF/tenant denial, and real PKCE/consent/resource-bound
tokens, Redis replay, streaming or signed SSR as applicable.
A package containing newly implemented but default-OFF auth code
may replace its own new-public-OAuth external client pilot only
after the canonical security release owner explicitly accepts
**complete source + independently installed private-wheel +
external default-OFF no-public-reachability** evidence. The
new package must not auto-register public OAuth resource metadata,
consent/token routes, a signed SSR trust grant or private operator
tools without an explicitly enabled and reviewed profile.
The forward-only release contract does NOT require old MCP
protocol, historical issuer/resource/alias/token layouts,
or obsolete client parity. It DOES require frozen full
source/package/CI security tests, installed native Admin
import/export GET/POST and role/field permissions, JWT/
tenant/CORS/CSRF/Host/Origin isolation, immutable
artifact provenance, backups and rollback.
The FIRST product enabling strict third-party public OAuth
must independently pass the real external `new.<domain>`
Stage 3 PKCE/consent/issuer/resource/audience/Redis replay/
refresh/stream/Host negatives BEFORE activation. If a
release changes an already ENABLED new-standard auth path,
its existing Stage 3 also remains mandatory.
Products still serving old clients keep their CURRENT
old production service/keys/routes available until a
separate owner-approved new-stage client cutover and
rollback, then deliberately retire old routes and keys.
That is a live-data safety requirement, **not** a
legacy-package-compatibility testing obligation.
Do not silently change live users, skip staff MFA,
publish private prerelease wheels, or bypass the
existing canonical Trusted Publishing gates.

## Rules

1. **One environment per stage per project.** Respect the [three-worktree budget and lane admission](../teamwork/lanes.md). The environments of stages 1–3 are long-lived and shared; a task does
   not start its own copy of them. A lane may run a task-scoped integration dev server only where the project
   admits it, and stops it when the task ends. **Storybook is not a per-lane server**: apply
   [one project, one running Storybook](../storybook/README.md#one-project-one-running-storybook).
   Ordinary review, including milestones, uses the same live HMR workbench and source-bound evidence. Only a separate explicit
   request for a standalone review or publication artifact permits a [static export](../storybook/live-first.md).
   A stage transition alone requires no export, restart or second server.
   Other admitted labs follow rule 5.
2. **What moves forward is a commit of `main`.** Develop and test in admitted lanes;
   the shared Stage 1 catalog runs from the committed canonical integration source
   after accepted changes are merged, with its one owner refreshing the same workbench.
   Stage 2 uses its existing owned integration environment; stages 3 and 4 build from
   a pushed commit, never from a dirty tree, and stage 4 deploys the same commit that
   passed stage 3. A fix found at stage 3 goes back to the lane, lands on `main`,
   and stage 3 runs again.
   **`main` is always releasable.** A lane merges into `main` only what can ship: its gates passed and a user
   sees nothing half-done. Unfinished work is either not wired into the application (it lives in Storybook only)
   or sits behind a flag that is off. The release candidate is **HEAD of `main` when the release gates
   start** (the gates need an exact commit). The release lead does not ask other agents which commit; it
   announces once to everyone: "candidate <sha> = HEAD of main, tag after the gates", and only someone who
   knows of a problem in `main` answers. What merges during the gates goes to the next release. The candidate
   changes only on a red gate: the fix goes forward into `main` and the new candidate is the new HEAD. A break
   in `main` is fixed or reverted forward in `main` by its author; no hand-picked commit list for a release. The one
   exception is the [hotfix path](../host/docker-builds.md#hotfix-when-main-is-far-ahead) of a fix that already landed
   on `main`. Serving lines such as a shared Storybook mirror `main` plus pinned external versions; they are
   not a separate development branch.
   A long-lived stage environment builds from a **git worktree detached at its registered commit**, never from a
   copied source tree. Advance the existing stage to the reviewed commit using the [operation
   matrix](../host/docker-builds.md#choose-the-operation-from-the-changed-inputs). A reviewed authoring-metadata-only
   change may advance the existing checkout without rebuild, dependency refresh, migration or restart, when the
   registered input boundary is proved, prior runtime is accepted, and complete stage smoke and exact effective
   serving identities before/after agree. If metadata admission is uncertain, use the ordinary affected-input
   path. Public documentation artifacts retain their own build and publication gates. For changed mounted source
   with unchanged runtime inputs use refresh or bounded reload/restart and verify the actual served commit,
   installed runtime and affected gates. Do not call `make update-images` or refresh dependency volumes solely
   because HEAD moved. Actual framework/runtime dependency receiving uses the mandatory cold build/frozen
   install/installed-version check (MATCH) under its admitted host window. A data-writing change requires its
   scoped database/media backup, schema and recovery gates in [data safety](data-safety.md). Rollback restores
   the previous source/image, refreshes dependencies if they changed, and follows the reviewed data way back
   if needed. No per-release exchange scripts or duplicate stage.
   The stage worktree is prepared once so a checkout can be mounted and built as is: a sparse set that excludes
   tracked secrets (`.env*` except examples, key and certificate files, provider key JSON), so they never reach a
   bind mount or a build context; the mountpoint directories that nested mounts need (media, staticfiles);
   and group modes for containers that run as a non-owner uid (`umask 0002`, `g+rwX`, setgid directories). A
   stopped service is started again with `compose up --no-build` before the runtime check.
3. **The plan says the stage.** The plan of the task carries `Stage: <n> <name>` beside its Next action and moves it
   when an exit is green, with the evidence ([plans and journal](../teamwork/plans-and-journal.md)). The board shows tasks by stage,
   so it is visible where work waits.
4. **Exits are checked by someone else where possible.** Stage 1 and 2 exits
   may be checked by the actual owning session with evidence in the plan;
   label self-review honestly. Stage 3 requires its owner or an actually
   available qualified reviewer, and stage 4 follows the release procedure.
   Do not introduce a separate Product/Framework sign-off merely from an
   historical role title. Apply [real owner and claim reconciliation](../teamwork/lanes.md#real-owners-not-placeholder-roles).
   Required independent physical, recovery, release and human-owner checks
   remain mandatory. An unavailable reviewer is not approval; hold only
   the affected gate and continue independent eligible work.
5. **Labs.** An environment outside the line (an experiment, a validation, a frozen comparison):
   - lives in the project's own data area (`/data/<project>/<lab>` on the build host), never in another project's;
   - carries a `MANIFEST` file: owning session, purpose, expiry date, paths to keep;
   - is trimmed by its owner when the task ends, in the same task: the bulk (`source/`, toolchains, copied
     dependencies) goes, evidence and receipts stay. A folder without a manifest is reported to the owner.
6. **Builds kept.** Release and preview builds: the current one, the previous one and anything a container mounts.
   Review superseded builds for qualified retirement when a new one is accepted; do not remove protected or unknown resources. An image is also kept while an **open** plan pins it as its rollback
   or release candidate. A receipt or a closed plan that only records an image ID as history does not keep the
   image; the receipt keeps the ID as text. Follow the [exact retirement
   procedure](../host/disk-and-docker.md#fast-bounded-retirement-batches), including stopped consumers and
   code-pin proof; record actual observed physical bytes, never use prune.
   Pinned toolchain images (code generators, native SDK builders, linters) that the project lists by digest in a
   checked-in toolchain list are kept like a current build; the stage table names the list (for example
   `deploy/toolchain-images.txt`). A tool must not hide its pin inside a script where retention cannot see it.
   A build-only image may still be a required toolchain or previous reproducible input. Retain the previous
   identity while needed for rollback, active jobs, reviewed pins or recovery. An untagged ID is not
   disposable solely because a rebuild succeeded.
7. **Before a heavy build**, the build host's storage preflight; the project's custom layer names the command and the
   free-space floor ([concurrency](../teamwork/concurrency.md)).

8. **A gate after a container recreate waits for routing.** Behind the shared Traefik, the Docker
   provider publishes a router only after the container is healthy and its refresh delay passes; until
   then the edge answers its own `404 page not found` (text/plain) for every path. A release or
   activation gate therefore **polls** with a deadline (about 60-90 s): it retries only on that edge
   signature, a 502/503/504 or a connection error, fails fast on any answer from the application
   itself, and needs several consecutive passes. A single probe seconds after `healthy` is not a gate,
   and an automatic rollback on such a probe is a false failure. Record the samples in the receipt.
   Does the site's form still bring its lead to a person? [`tools/form-check-browser.mjs`](../tools/form-check-browser.mjs) fills it in with a real browser, signed as a check
   (django-cfg `django_form_check`, from 2.4.270). For many sites once a day: [`tools/form-checks-daily.py`](../tools/form-checks-daily.py), with the browser in a closed container.
   Does a release touch a form that is checked in a browser? [`tools/form-check-browser.mjs`](../tools/form-check-browser.mjs) `--look --page URL --steps form.json` walks its steps up to the last button and sends nothing,
   on localhost too: a renamed button or label is named before the release and not by the next day's red run.
   Do the languages hold? [`tools/languages-check.mjs`](../tools/languages-check.mjs) `https://site/` asks a live site from outside: whether the edge keeps `/` while it looks at the reader, whether any other
   address answers by browser or cookie, and whether canonical, hreflang and the sitemap name addresses that answer themselves. After each change of routing, proxy or edge rules.
   Which budget of rows or pages for a visitor? [`tools/budget-from-log.py`](../tools/budget-from-log.py) `access.log --host SITE --path REGEX` reads it out of the site's own log.
   Does a page send more data than it shows? [`tools/page-payload.py`](../tools/page-payload.py) `URL...` names the fields that a Next.js page carries for the browser and nobody
   sees; a copier reads them without any API. Once for each kind of page, and after a page got new data. Give a client component the fields that it shows, not the API's answer.
   Does the live page send its protective headers? [`tools/page-headers.py`](../tools/page-headers.py) `https://site/` reads the answer and names what is missing. After each release that
   touches the config, the proxy or the edge: a config can look right and send nothing.
   Do its pages live on when a reader's browser translates them? [`tools/translated-page-check.mjs`](../tools/translated-page-check.mjs) wraps the texts as Chrome does and presses
   the buttons; once after a large change of a page (`BaseApp` protects from npm core 2.1.794).
   Use [`tools/wait-routed.py`](../tools/wait-routed.py) `URL... --deadline 90 --passes 3` instead of a script
   of your own (three projects wrote one before it existed). Every probe after the swap goes through it or the
   same converge loop, page and content checks included, not only the health URL: a page check fired once right
   after a green health wait still meets the edge gap (2026-12-08: a good candidate rolled back on one page 404).
   (One project, Stage 3, 2026-12-06: a one-shot probe ~3 s after healthy saw the edge 404 and rolled back
   a good candidate.)
   **An automatic rollback saves the evidence first**: before it removes the failed containers it writes
   their `docker logs` and health history into the receipt directory, so the next attempt starts from a cause,
   not a guess. **A diagnostic run of a production image never migrates**: start it with the entrypoint
   replaced (or the image's migrate step switched off) and without write access to the production database;
   a migration runs only inside a window, after its backup. (2026-12-08: a rollback destroyed the only logs, and
   the probe that tried to reproduce the failure applied a migration to production through the image's
   entrypoint.)

9. **A browser gate waits for the page to hydrate before it acts.** After navigation, a release or
   acceptance journey presses no key and clicks nothing until the page's `load` event (or the app's own
   hydration marker) has fired; `DOMContentLoaded` is not enough. Over the real edge, script chunks arrive
   later than on loopback, and an input sent before hydration is lost. (One project, Stage 3 attempt 03,
   2026-12-07: a 390 px menu Enter right after `DOMContentLoaded` opened the menu 0/3 times; after `load`
   it opened 3/3.)
   Assert an observable result from a real interaction. A 200 response can
   serve HTML even when the controls never become interactive. For a dev
   server, check the HMR WebSocket and the configured browser origin before
   changing any origin policy.
10. **Stage 2 and later reach the internet only through an allow-list egress.** The application containers sit on an
   `internal: true` network. One egress container is on that network and on an egress network, and it is the only
   way out: [`egress-proxy.py`](../tools/egress-proxy.py) (stdlib, no decryption). Port 8888 is HTTP CONNECT. The
   application names the proxy in its configuration: in a Django-CFG project (2.4.188 and later)
   `EGRESS__PROXY_URL=http://egress:8888` (`DjangoConfig.egress`), and every outbound client of the framework
   (chat and LLM features, MCP, OAuth, payments, Telegram, S3, IndexNow, the e-mail gateway) uses it explicitly
   and ignores ambient proxy variables; compose service names, private addresses and `direct_hosts` go direct.
   Keep the ambient `HTTP(S)_PROXY`/`NO_PROXY` block for third-party tools (pip, Node). SMTP is not HTTP: use the
   HTTP e-mail gateway, or, for a mail host with TLS from the first byte (port 465), set `EGRESS_TLS_EXTRA_PORTS=465`
   on the proxy, list `host:465` in `EGRESS_ALLOW` and map the host's name to the proxy with `extra_hosts`. Port 587
   (STARTTLS) cannot go this way. Port 443 (TLS passthrough by SNI, reached through
   `extra_hosts` mapping a provider's name to the proxy's static IP) is only for a client that can be given no
   proxy at all; a project that maps provider names this way and runs Django-CFG 2.4.188 or later moves to the
   configuration instead. The client still verifies the real
   certificate. `EGRESS_ALLOW` lists exact `host:port` pairs (empty refuses to start), committed beside the
   compose file and named in the stage plan; widening it is a reviewed change. Acceptance includes the deny side:
   a non-listed `CONNECT` answers 403, and a direct connection from an application container fails. Give each
   new network an explicit `subnet` (default address pools run out on a shared build host). When recreating a
   container that others join through `network_mode: service:…`, recreate those joiners too, or they lose their
   network. Databases, caches and internal services never get an egress route. Harden the egress container:
   `read_only`, `cap_drop: [ALL]`, `no-new-privileges`, a small memory limit, a static `ipv4_address` on the
   internal network and `net.ipv4.ip_unprivileged_port_start=0` to bind 443 without root. Containers in
   `network_mode: service:X` share X's hosts file, so the `extra_hosts` mapping goes on X. The proxy logs one
   line per decision.
   One exception: the gateway that publishes the stage's loopback ports needs a non-internal network for the
   port mapping. It may sit on a small separate ingress network when it only proxies to internal service names
   and runs no outbound client; name it in the stage plan.
11. **A project that releases from `main` often keeps Stage 2 on `main` by itself, and releases only what it
   saw live there.** This is for the framework, a shared library or any project whose release is cut from `main`
   several times a week. Its Stage 2 runs from a worktree detached at `origin/main`, separate from every working
   checkout; Storybook and other serving lines mount the same worktree. A host timer (every few minutes, a light
   window job) fetches; on a new commit it selects the necessary source refresh, migration, reload/restart or actual dependency image transition by the operation matrix, then runs the smoke. On a
   failed migration or smoke the stand returns to the previous commit and records the refusal. Every run writes
   one state file: commit, previous commit, promoted and smoked times, smoke result with its checks, refusal, a
   proof that the code runs from the stage tree (the imported file of the package), receipt path. **Release gate:**
   the stand's commit equals the release candidate (HEAD of `main` when the gates start) and its smoke is green.
   The host coordinator watches the state file and opens one incident when the stand stays behind `main` for
   more than an hour, its smoke is red, a promotion was refused, or the promoter stopped. Observed: a framework
   stand frozen on a snapshot nine days old, and a release that left with no live check.
12. **A cheap check never waits for the release.** A check that runs in seconds and needs no service
   (generated-client drift, contract or version stamps, schema snapshots) runs in every commit's gate, not only
   in the release job. A test that SKIPs when its input is missing is not coverage: the gate that owns the
   check runs it with the input present, and a SKIP in that gate fails it. (2026-12-08: a drift found only at
   release time had been in `main` for days behind a skipped test.)

### Static sites behind a CDN

Compare changed pages at the origin and on the public host. Investigate
unexpected differences before accepting a release. An edge email filter
can rewrite a command example even inside a code block. Prefer a shell
variable in the example when appropriate and repeat the public check.

For versioned assets, keep a tab open across the switch and navigate
without reloading. Test both directions on the candidate and recovery
images. Include assets referenced by briefly served versions in the
retention check, since a rollback can leave those tabs open.

## After every release or promotion

Review superseded candidates, intermediate tags and lab bulk in the same task; retire only proved disposable
resources. Keep current and one recoverable previous set, plus protected/open-plan resources with review dates
([kept copies](../host/disk-and-docker.md#every-kept-copy-has-a-review-date)). The receipt lists removals and
holds.

## Who owns what

Learned on a product redesign (2026-11-30 to 12-03): the product chat, the framework chat and the supervisor each built a
piece, and steps fell between them (DNS for `new.`, a robots `Disallow` baked into the build, nginx in front of
Traefik). The split:

| Part | Owner |
|---|---|
| Design references; accepting stage 0; the look at stage 3; saying go for a redesign cutover | the product owner (the person) |
| Stories and integration (stages 1–2), the project's `stages.md`, keeping one environment per stage | the actual project owner/session, in its admitted lane |
| A framework part the product needs (ui-core, layouts, generators, the dev image) | the actual canonical framework maintainer, by merge request ([work returns upstream](../upstream/work-returns-upstream.md)); the product waits or works around it with a recorded workaround |
| The release candidate at `new.<domain>`: production build, isolated data, exact reviewed frontend + optional protected public API Host/method routers (Django process stays internal: [protected API contract](https://github.com/commandoperator/cmdop-djangocfg-agents/blob/main/rules/shared/django/general/security-and-tenancy.md#the-public-business-api-is-an-explicit-protected-door)) | the product's session |
| The edge: DNS for `new.` and the live host, noindex at the edge by hostname, certificates | the actual acknowledged holder of the project's Cloudflare plane; no assumed mailbox authority |
| Cutover and rollback (stage 4) | the project's release procedure, run by the product's session; checks confirmed by a second session |
| This practice and the shared rules | the actual canonical practice maintainer; a session reports a reusable missing rule to that owner and continues independent work |
| Labs and storage | each lab's owner; the host's watcher reports, never deletes another owner's lab |

## Roadmap and checklist

- **Roadmap.** A new site or a redesign has one roadmap plan in `@dev/active/` with a table: every page or family, its
  stage and its evidence. "How close to production" is one look at that table; the board links it.
- **Checklist.** Before stage 4 the roadmap plan copies the [release checklist](../custom-template/release-checklist.md)
  and ticks it with evidence (commit, URL, command output). A row that does not apply says why. Stage 4 starts only
  with every row ticked or explained.

## The project's table

Each project writes its stages once, in `@workflow/custom/stages.md` (template:
[custom-template/stages.md](../custom-template/stages.md)): for every stage, the address or preview name, the command
that starts or updates it, who looks at it, and the exit commands. A session reads that table instead of inventing an
environment.
