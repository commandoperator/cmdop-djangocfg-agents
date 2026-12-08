# Build host and private previews

**All development work runs on the build host**, in the project's dev
container beside its checkout: dev servers, installs, type-checks, tests, story
suites, builds and screenshots. A developer's laptop runs no dev server and
compiles nothing. One environment, the same for every person and agent; a
laptop that stays free.

## Reviewing: a private preview, not a port

- The dev server listens on the host's loopback; a person opens it through a
  private preview address (with CMDOP: `cmdop expose <port> --name <name>`,
  printed as `https://<name>-<workspace address>.cmdop.page`).
- **Or declare it on the container**, with no command (CMDOP machine 0.1.28+):
  label the dev container `cmdop.preview.name=<name>` (1–20 characters,
  a–z and 0–9, no dashes), and add `cmdop.preview.port=<container port>` when
  it publishes several. The port must be published on `127.0.0.1`. The
  preview opens with the container, stays 60 s after it stops, and keeps its
  address and sign-ins across restarts. A name opened with `cmdop expose`
  wins over the label. The machine's owner can turn labels off in its access
  policy. Adding the label is the same decision as exposing: the person who
  owns the machine makes it.
- A person at the host opens the exposure and confirms it; an agent never
  opens a port by itself. The machine's access policy lists which ports may be
  exposed; widening it is the owner's decision.
- Previews are private by default, signed in through the owner's workspace
  session; a guest gets a time-limited share link to one preview. A public
  exposure is a deliberate, separate switch and never carries an MCP endpoint.
- One preview per dev server and port; list before adding. The canonical
  [Storybook](../storybook/README.md#one-project-one-running-storybook) keeps
  its one private preview as the shared workbench. Retire obsolete
  Storybook exposures with their superseded services; close temporary
  noncanonical previews when their review ends. A preview is development
  access, not hosting.
- **The same tunnel serves production operator surfaces** (admin, dashboards, monitoring, side services): a
  label on the server machine's container, never a public hostname. Rule:
  [Operator surfaces are private](https://github.com/commandoperator/cmdop-djangocfg-agents/blob/main/rules/shared/django/general/security-and-tenancy.md#operator-surfaces-are-private).
- **Expose it on the build host's own machine**, never from a laptop through a
  tunnel back to the host. A dev page loads hundreds of modules; through a
  laptop's single link they queue, time out, and one failed module leaves the
  story blank.
- Every project reviews its dev servers and Storybook this way; no SSH tunnel
  from a laptop. A link carries a few page loads and WebSockets at a time and
  answers a "busy" page with `Retry-After` on overload: one tab per Storybook.
- Before telling anyone a preview is ready, run an end-to-end probe (sign-in,
  app by cookie and by bearer, token revoked in a trap).

## How an agent looks at what is being built

- **The viewer is the agent's own browser**, never a headless browser started on
  the build host to look at pages. On the host, Linux fonts differ from a
  person's machine, waits break on portals and lazy images, there is no hover,
  it loads the shared server, and a private preview answers 401 to a browser
  that is not signed in.
- Ways in, in order: the platform's one-time preview link for the agent's
  browser (CMDOP MCP `previews_list`, then `preview_open{name}`: one preview,
  a few opens, minutes, signed in as the agent) where the platform offers it
  and the owner has turned previews on for that agent (opt-in, like screen
  access; a refusal means it is off, so ask the owner);
  a share link to one preview that the owner makes; a browser extension reading
  the owner's already signed-in browser, read-only.
- **Turning `preview_open` on for an agent** (CMDOP machine 0.1.35+): add the
  owner's CMDOP MCP connector once at user scope on the machine where the
  sessions run (`claude mcp add --scope user --transport http cmdop <the
  owner's contour>/mcp/`), sign in with `/mcp`; the owner allows it on the
  consent page and then grants the `http` class on that agent's row under
  Connections. Without `http`, `preview_open` is not listed at all;
  `previews_list` works with the ordinary grant. The agent may add the
  connector; the consent and the `http` grant are the owner's.
- Host browser automation is for **bounded automated checks and batch pictures**
  (browser-mode story tests, MCP test-run, axe, reference pairs, regression
  shots), not another interactive review environment. Ship fonts as webfonts
  and wait for the story's own ready signal. Reuse the pinned browser runner
  in the one workbench; no resident Chromium service or duplicate Storybook.
  Release browser processes on success, failure and cancellation.
- **Interactive review never uses Playwright.** Looking at a page, clicking
  around, checking a layout or a theme is done in the agent's own browser
  through the private preview. A Playwright or Puppeteer script, a host
  Chromium or a screenshot loop is not a substitute for that look, and is
  not started for it. A screenshot that the agent opens to judge a layout is such a
  look, whatever the script is called: automated screenshots are allowed only
  when a machine compares them (reference pairs, regression diffs, a visual
  matrix with its own assertions) inside a gate named in the
  `Browser automation:` row. Before any look, the agent tries the ways in
  above in their order and stops at the first that works; when none works,
  it follows "No preview, no bypass" and does not fall back to the runner.
- **Browser automation only for an explicit automated need**: browser-mode
  story plays, axe or other browser assertions, deterministic reference
  pairs and screenshots, responsive or end-to-end regressions. The stage plan
  names the need and the runner (`Browser automation:` row of the project's
  [stage table](../custom-template/stages.md)): the workbench's pinned runner,
  or `none` with the reason. A remote interactive review does not waive a
  required automated gate, and an automated gate does not replace the look.
- **One runner.** Reuse the pinned Playwright Chromium in the one canonical
  workbench. A separate runner is allowed only when that one cannot do the
  job: one-shot (`docker run --rm`), pinned by version and digest, bounded
  CPU, memory and time, scoped read-only mounts, removed in the same task.
  Never a persistent browser service, and never a per-agent or per-lane
  Playwright container.
- **Runner network.** A one-shot runner reaches the workbench through its
  network namespace (`--network container:<storybook>`) or the project
  network, not `--network host`: on the build host, Docker interface changes
  abort host-network page loads (`ERR_NETWORK_CHANGED`, 2-3 of 16 loads in
  CMDOP UI, 2026-12-07). Keep one bounded retry for that error only.
  When the dev server checks the Host header (Vite `allowedHosts` answers
  403 for `Host: storybook`), keep the check: the browser opens
  `http://localhost:<port>` and Chromium gets
  `--host-resolver-rules="MAP localhost <workbench container IP>"`; read
  `index.json` through the page, not a Node fetch. A gateway that listens
  only on host loopback is not a runner target: check it through the
  private HTTPS edge readback with a temporary grant, and run the browser
  matrix on the workbench origin (CMDOP UI Try: 1024/1024 loads, 0 retries).
- **Keep the pinned Chromium** in the canonical Storybook dev image while
  test-run and the required browser gates depend on it. A split image is
  acceptable only if it keeps one workbench and adds no second resident
  browser.
- **No preview, no bypass.** When the agent's own preview is unavailable
  (the platform lacks `preview_open`, or the owner has not granted it),
  ask the owner to review or use an already approved runner for the
  automated part. The look itself then waits for the owner; it is not done
  with the runner's screenshots. Never get around the grant with raw CDP, a new browser
  profile, a copied cookie or a public route.
- **Acceptance check** for a task with a UI change: the plan records the
  preview opened for review (name, commit, who looked), plus the automated
  gates and their runner, or `none` with the reason. Process listing after
  the task shows no leftover browser or runner container from it. The release report says
  what the page was looked at with (`preview_open`, owner share link, owner
  browser extension, or `not looked at: <reason>`); a PNG from the runner is
  not an answer.
- The owner chooses which machines a connected agent may reach; a machine
  left out is out of reach for its previews too.

For the Django-CFG workbench, `docker-cfg/frontend/apps/storybook/WORKBENCH.md` sections 2 and 4 describe the image and private preview. A standalone frontend records its own commands in its stage table.

## One branch of truth; the laptop mirrors it

Owner rule (2026-12-02): the code lives in **one integration branch on the build host**, normally `main`. Sessions
work in lanes (a worktree and a `lane/<name>` branch each) and land by fetch, rebase and push; a rejected push is the
compare-and-swap. A long-lived second branch (a "design" or "v2" branch beside `main`) is a temporary migration
state, not a model: while one exists, whoever lands in it also merges it into `main` at the end of the batch, so
the two never drift (a laptop once fell 71 commits behind because nobody did).

The laptop is a **mirror**: `git pull --ff-only`, no commits of its own once the project's build host carries the
whole cycle (a hook may refuse laptop commits then). The one exception is the owner's inbox: a file the owner drops on
the laptop into `visual_new/` is committed from the laptop (that path only) and pushed, and an agent on the host does
the intake.

## Agents on the host

Agents reach the host through CMDOP first: the machine tools of its MCP server
(`machines_list`, `exec_run`, `task_*`, `fs_*`), with long jobs as tasks, and
private previews for review. **SSH is the fallback**: a sound route when the
machine tools are unavailable or the owner chose it for that host, named in the
project's custom layer; it does not replace CMDOP for previews. A review
preview is a private exposure, never an SSH forward; an SSH forward is
acceptable only for a deployed app's owner-facing view. Each call is checked against the machine's access policy: a refusal
is the answer, never routed around. No AI is launched or messaged through a
machine. Details: `WORKBENCH.md`, section 5.

## The dev image: shared, built per project

A [standalone frontend](../start/standalone-frontend.md) can use its own verified Node image on the build host.
Pin the Node toolchain, install from the project's lockfile and run the workbench and gates with that toolchain.
When the host has no Node, set `DEV_IMAGE` to the local project image that supplies it.

Projects using the Django-CFG Docker workspace use its released `docker-cfg/` image recipe.
Keep the shared toolbox and Storybook layers below, and source them from the framework release.
A product image owned by another project is outside that build chain.

1. **Toolbox** (node, pnpm, Python; `uv` is not in it yet, see below): `docker-cfg/toolbox/`, the verified
   image compose names as `CANONICAL_TOOLBOX_IMAGE`. A shared build host keeps
   one built (`docker-cfg-toolbox:<version>`); tag it for your project rather than
   rebuilding it.
2. **Storybook dev image** on top of it: Playwright Chromium pinned equal to the
   `playwright` package for the browser-mode story suite, MCP `test-run` and
   screenshot tools, polling watcher env, a 4 GB Node heap. Serving and
   interactive review through the private preview do not themselves need a
   server-side browser. Retain required test tooling in this one image or
   reuse an already approved compatible runner; never launch a persistent
   separate browser service:
   `docker-cfg/frontend/apps/storybook/docker/Dockerfile`.

Build the second layer from the release copy (or the build host's framework
checkout), tagged with your project's name:

```bash
docker tag docker-cfg-toolbox:<version> <project>-toolbox:dev
docker build --build-arg BASE_IMAGE=<project>-toolbox:dev --build-arg PLAYWRIGHT_VERSION=<package pin> -t <project>-storybook-dev:local <docker-cfg>/frontend/apps/storybook/docker
```

`BASE_IMAGE` must be a tag (BuildKit reads a bare image id as a registry name).
Run it with the checkout mounted at the same path, the same port inside and out,
`--ulimit nofile=65536:65536`, the polling env, and your uid. The full recipe is
in `WORKBENCH.md`, section 2. Pass the image to the practice targets as
`DEV_IMAGE=<project>-storybook-dev:local`. Rebuild after a release that changes
either Dockerfile or the Playwright pin.

`make update` runs `uv lock`, and the toolbox has no `uv` yet (a framework gap, reported 2026-12-01). Until it
ships, run it with a pinned uv: `pip install --target /tmp/uv uv==<pin>` inside the container and
`PATH=/tmp/uv/bin:$PATH`. An unpinned uv may rewrite `uv.lock` to a newer lock revision.

On a fresh `node_modules`, the first story-suite run can fail with "Vitest
failed to find the current suite" while Vite fills its deps cache. Run it once
more before reading anything into it.

Something missing from the shared Django-CFG image is a framework gap: report it upstream
([framework updates](../upstream/framework-updates.md)). Do not fork the Dockerfile.

## Node on a host without node

The host may have no node of its own. Run the practice and other scripts in the
project's dev image, with the checkout mounted at the same path:

```bash
docker run --rm -u "$(stat -c %u .)" -v "$PWD:$PWD" -w "$PWD" --entrypoint node <dev image> @workflow/base/practice.mjs check --project .
```

A gate that finds neither node nor the image prints `SKIPPED ... not a pass`
and exits 0, because nothing else runs it; `PRACTICE_STRICT=1` makes it fail
(`custom-template/Makefile.practice`).

## Security maintenance on the host

Apply [continuous security and dependency maintenance](../upstream/framework-updates.md#continuous-security-and-dependency-maintenance-mandatory)
to the actual build and serving hosts. The host operator owns OS security
updates, kernel and system library maintenance, container engine/runtime,
reverse proxy, database/client packages and base-image refresh. Check
vendor advisories daily; at least weekly compare installed versions,
supported release lines, package-manager candidates, last successful update
and the running versus installed kernel. A pending reboot or service restart
is outstanding work, not a patched runtime.

Use existing authorized update and maintenance mechanisms, including the
distribution's existing security-update service where configured. No new
privilege, app Docker socket, automatic broad restart or second timer.
Apply qualified security patches promptly within the existing operational
procedure; coordinate disruptive restarts/reboots with affected service
owners, preserve recovery and verify actual services afterward. The latest
version is not permission to perform an unrelated incompatible major
migration. Record evidence and the next due action in the existing
maintenance plan. Keep lane, Docker and disk retention checks in their
existing lifecycle below; never use global prune to meet a capacity target.

## Disk on the host

Use [multi-agent lanes](../teamwork/lanes.md) for the default three-worktree
cap, admission checks, and read-only hourly/weekly evidence triage.

- Gates and builds refuse when free space on the data disk is below the floor
  the project's custom layer names; free space first, then run.
- Cleaning follows the owner's retention through the platform's own command.
  For checkouts, the [lane lifecycle](../teamwork/lanes.md) requires reviewed
  unique refs, ignored receipts and ownership before retirement; merged or
  idle alone is insufficient. Heavy artifacts live in the project's own data
  location.
- Product agents clean their own scoped resources. A host operator with an explicit cross-project cleanup assignment follows the [monitoring and incident procedure](monitoring.md#act-during-the-same-pass) for proven reproducible artifacts. Preserve project data and rollback. Use exact resource identities.

## Read-only host footprint and storage preflight

The host operator can use the shared `host-footprint.py` companion to
lane-audit. It observes local filesystem counters and optionally Docker
metadata; it never authorizes removal, runs a build or grants a Docker
socket. The project supplies the actual data and Docker storage paths,
reviewed percentage floor and expected write reserve. Use the operator's
declared local Docker endpoint, not an application's container.

```bash
make host-status
python3 @workflow/base/tools/host-footprint.py --root /data --root /var
python3 @workflow/base/tools/host-footprint.py --capacity-only \
  --reserve /data 10.5 4294967296 --reserve /var 10.5 5368709120
```

The numbers above are illustrative (4 and 5 GiB transaction writes);
they are not a new universal capacity policy. Use the project's
existing floor, actual Docker storage filesystem and reviewed expected
write demand. For an exact floor gate set `HOST_CAPACITY_ARGS` in the
custom layer or invoke the command with explicit `--reserve` values;
`make host-capacity` fails without them. Multiple declared roots on
one filesystem share the same free space. The tool groups by device,
uses the highest declared floor and sums distinct planned writes.
It uses non-root available bytes, rounds the retained percentage floor
up to whole bytes, and blocks observed inode exhaustion. Exit 0 for
capacity_ok, 1 for blocked, 2 for unavailable/invalid requirements.
A passing snapshot is not a reservation or build authorization:
other processes can consume capacity immediately. Hold the existing
build/stage admission and recheck just before writing.

Host status reports container states, image rows versus unique image
IDs and named volume count; it does not print full inspect data,
environment, command lines or logs. Unavailable/invalid observations
remain UNKNOWN. For an optional deeper review use `make host-audit`
or explicitly request `--cache --builder <approved-builder>` and
the desired roots. BuildKit logical reclaimable-record sums can
double-count shared layers and are not measured physical savings.
No docker system df on the routine path, no automatic prune, source
attribution or eligibility claim. Use existing project/host monitors
only; do not add a timer or another agent for this script. Keep
`--output` receipts private (create-only, mode 0600); never publish
private path or resource identity evidence. Non-Unix filesystems
without statvfs are UNKNOWN, not a zero free-space guess.

## Shared build host: one heavy-write window

On a build host shared by several projects, anything that writes to the
Docker storage filesystem (image build or pull, frozen install into a
volume, a large export) runs only inside one host-wide heavy-write window.
Read-only and network-none gates that write only to their own lab need no
window.

- **Two classes, one budget.** Every job declares its expected peak write
  (measure it: the last window's start minus min). The window tool also learns:
  it records each run's measured dip per project and job label, and plans
  with the larger of the declared and the recently measured dip, so an
  under-declared job does not take a light slot it does not fit. A *light* job (up to
  about 15 GiB, for example one cold image build or a frozen install) needs
  no queue grant: it runs beside others in a small number of light slots
  when free space minus the floor minus every other holder's reservation
  is at least twice its write. A *heavy* job (several cold rebuilds, a
  large toolchain pull, anything over the light limit) takes the one
  exclusive lock by grant. Light and heavy holders count against the same
  reservations, and every holder still stops at the floor. The floor is a
  reviewed number with a recorded reason (share of the filesystem, the
  host's block line, the largest measured dip), not an inherited one.
- **Grant (heavy class).** The project asks the host coordinator named in the host's
  custom layer, with the scope, the expected write and the minutes. The
  coordinator keeps one queue file with the order and the next holder for
  each item. A free lock is not a grant.
- **Priority projects.** The host config may name priority projects
  (`priority_projects`, with the reason): the shared framework and runtime
  whose releases every consumer waits for. Their heavy line goes directly
  after the current holder, ahead of every other waiting line; a running
  job is never interrupted. When a priority project finds the lock busy,
  the window tool records a waiting mark, and until it runs (or the mark is
  older than `priority_wait_s`, default 30 minutes) no other project's heavy
  run takes the free lock. Between two priority projects, the order of
  their queue lines decides.
- **Hold.** Take the lock with `flock -n` only (never wait or retry), check
  free space against the floor plus the planned write before the first
  write, sample the Docker and data filesystems every 2 s, and stop the
  running phase when the Docker filesystem falls below the floor. Tag the
  rollback images before any build. Run phases one at a time.
- **Release.** Release the lock directly to the next holder named in the
  queue, by mail to its inbox with a copy to the coordinator. Include the
  result, start/min/end bytes of both filesystems, phases and a receipt
  path with its SHA-256. Images, volumes and services are left as the
  receipt says; nothing is half-built.
- **One tool, not per-project wrappers.** [`host-window.py`](../tools/host-window.py)
  with the host's JSON config (`--config` or `$HOST_WINDOW_CONFIG`: state
  directory, queue file, mail root, coordinator mailbox, floor and its
  reason, Docker and data filesystems, light limit and slots, priority
  projects and their wait). The host may
  install it under a short name with its config. Run
  `host-window run --project <mailbox> [--next <mailbox>] --out <lab>
  --planned-bytes N [--heavy] [--rollback src=dst] --phase name=command ...
  [--image ref]`. It checks the class and the grant, admits atomically
  against the shared reservations, samples, stops the running phase at the
  floor (each phase in its own process group, with the caller's umask),
  writes a private `receipt.json` and mails the release. `retire <list>`
  removes images by exact ID from `ID TAG` lines (tag still on the ID, one
  tag, no container; no force, no prune); `plan-retire --prefix <repo>
  --plans <open plan dir> [--toolchain <list>] --write <list>` proposes that
  list by stage rule 6 (KEEP with the reason: container, newest two, open
  plan, toolchain; RETIRE otherwise) for the owner to confirm; `status` shows holders, headroom
  and the queue. The project's phases stay its own commands; the tool adds
  no build logic.

## Docker during development: clean as you go

Owner rule (2026-12-03), after a shared build host's Docker disk fell to 7 % free in one day: about 80 GB of unused
image tags (a rollback tag per deploy, qa, pilot and experiment tags), 170 stopped containers (one-off runs without
`--rm`, finished test stacks) and their cache volumes. Every task cleans up what it made, in the same task:

- Use `--rm` for disposable one-off checks, generators and scripts. Write required results to a retained
  destination before the process exits. For a container you expect to restart, [check its lifecycle](#before-stopping-a-container).
- **Name everything after the project** (`<project>-<purpose>`: images, compose projects, volumes), so anyone can
  see whose it is.
- **Test stacks and sandboxes** (acceptance runs, pilots, a lane's own stack): when done, `docker compose -p
  <name> down -v --remove-orphans`. `-v` only on a stack made for that run, never on one that holds real data.
- **Images: the current one and one rollback per component.** Making a new rollback tag removes the older one by
  exact name (`docker image rm <repository>:<tag>`, no `-f`). Qa, pilot and experiment tags go in the task that made
  them.
- **Volumes**: dependency caches, `node_modules` and build-target volumes of a merged lane or a finished sandbox
  are removed by exact name.
- **Build cache** is shared and capped by the host's own timer. `--no-cache` adds a full set of layers: use it only
  where the practice asks (a framework update), not by default.
- **Dev servers run on demand.** A dev server, watcher or Storybook that nobody has opened for a day is stopped
  and started again when needed; only the environments in the stage table stay up. Observed: a documentation dev
  server held about half a CPU core for nine days and a long-lived dev container about 6.5 GB of memory, unseen.
  Its start command is in the project's custom layer, so stopping it loses nothing.
- **End of every task**: list your running dev servers and your stopped containers, tags and volumes (`docker ps -a --filter
  name=<project>`, `docker images "<project>*"`, `docker volume ls --filter name=<project>`), remove what the task
  made and no longer needs, and name what you removed in the final message.
- **Before a heavy build** check the Docker disk too, not only the data disk. Below the floor: clean your own first;
  still short, ask the host's owner.
- **Never** `docker system prune -a`, `docker volume prune`, project resources outside the operator's delegated scope, a
  database volume, or anything a live or rollback container uses.

## Before stopping a container

When a rollback requires the same container, set `container_id` to its verified full ID and inspect it on the owning Docker endpoint immediately before the stop.

```bash
docker container inspect --format 'id={{.Id}} state={{.State.Status}} image={{.Image}} autoRemove={{json .HostConfig.AutoRemove}} restart={{.HostConfig.RestartPolicy.Name}}' "$container_id"
```

Match the ID and image to the owner's record. Check how the service manager or orchestrator handles a stopped container. With `autoRemove=true`, Docker removes the container and its writable layer on exit. Associated anonymous volumes can also be removed. Named volumes and bind mounts have their own lifecycle. Files written outside mounts can be unique even when the mount list is empty.

If inspection fails, the flag is missing, or the reported value is anything other than the Boolean `false`, treat the container as subject to removal. If the plan depends on restarting that same ID, keep it running. A plan that permits replacement needs a verified image and configuration, recovery of the required writable-layer files and mounted data, and a tested way to reconnect consumers. Confirm those with the owner before stopping. A `false` flag still requires the owner's drain and rollback checks, including whether a controller can replace the container.

[Docker container lifecycle and volume cleanup](https://docs.docker.com/reference/cli/docker/container/run/)

## Fast, bounded retirement batches

Reuse the [lane lifecycle](../teamwork/lanes.md#lifecycle-and-retirement)
for source and claim evidence. Take one fresh inventory for a cohort, not
one expensive full-host scan per candidate. Include stopped as well as
running containers and exact image, volume, mount, builder and rollback
identities. Rank eligible resources by likely exclusive bytes and proof
cost, and group independent candidates by owning project and resource
class. An ambiguous image, worktree or volume stays protected while other
qualified work advances. Recheck the affected identities, usage and
ownership immediately before each native removal; serialize conflicting
operations under existing host/owner admission. Do not run parallel heavy
scans or create new builds merely to benchmark cleanup.

### Classify before retiring: no archive for disposable generated waste

- **Regenerable/disposable:** completed QA/test/pilot image tags, generated
  dependency/build directories or volumes, registry caches and qualified
  BuildKit records. Bind the exact resource to its owner, completed task,
  retained source commit, recipe and frozen dependency identity (or retained
  accepted output), prove it has no unique data or evidence and no active
  or stopped consumer, build/process/mount or publisher dependency. Keep
  the current image and one required rollback per component. Then remove
  the exact obsolete resource with the native non-force operation. **No
  archive, Docker save, tar, full restore exercise or duplicate rebuild is
  required for a proven disposable generated resource.** Rebuilding from
  retained inputs is sufficient; do not archive garbage by default.
  Retain only the compact identity, proof and measured before/after receipt.
- **Protected or unique:** current/required rollback, immutable published
  asset, last evidence copy, uncommitted or unmerged source, database,
  media, secrets, unproven input or unknown consumer: keep by default.
  Archive/restore only for an explicitly authorized unique-data
  disposition. An archive does not convert unknown ownership into
  retirement authority. Do not retroactively purge existing backups.
- **Git source:** use the separate lane lifecycle and its stricter
  exceptional Gitlink cohort. A disposable dependency inside a checkout
  is not permission to remove the checkout or its Git admin store.

The read-only `host-footprint.py` retention classifier can express a
completed evidence review; it does not discover or grant deletion
authority. Unknown facts remain a hold. One bounded cohort inventory,
immediate exact identity rechecks, and one final source/runtime review
are enough for qualified generated resources; do not repeat full restore
rituals per candidate.

- Generated dependency/build trees: require the exact frozen source/lock,
  retained artifacts and private receipts, and no current consumer or
  unresolved mount. For allocated bytes, walk metadata once per cohort,
  deduplicate by device/inode and account for external hardlinks. Trim
  only proven generated paths, retaining unique files and package/build
  evidence. Content-addressed cache duplicates require a complete retained
  keeper, byte-level identity, unchanged exact paths and no active consumer;
  a matching basename or shared hash index is not enough.
- BuildKit: shared cache is a host-operator resource. An optional
  owner-authorized retirement may target an exact cache ID on the approved
  builder only after a fresh bounded inventory proves source/step ownership,
  reclaimability, non-shared state, dependencies and no active build or
  protected runtime/rollback use. Use the builder's native exact-ID filter,
  one ID at a time, in dependency-safe leaf-first order. Recheck before
  removal, verify absence and preserved runtime identities afterward.
  Multiple IDs in one filter are not assumed supported. Shared/ambiguous
  records stay protected. A zero-byte/no-op removal is not success.
- Report actual work in one compact private receipt: inventory, candidates
  and holds, exact before/after identities, preservation/rebuild references (actual recovery proof only when required),
  monotonic phase durations, retired counts, exclusive allocated bytes,
  retained archives, tool-reported cache bytes and separately observed
  filesystem deltas. Compare like-for-like full passes before claiming
  throughput improvements. Concurrent writers and shared layers mean
  logical reclaimable bytes are not necessarily physical savings.

Do not add a global prune command, timer, daemon or application Docker
socket to accelerate this procedure. Continue using the existing host
retention policy, exact ordinary retirement commands and live service
protections.

## What stays with the owner

Exposing a port, widening the access policy, tokens, deploys, releases and
pushes.

For projects that rely on metered providers, use the optional
[quota and cost-warning practice](../integrations/service-usage-alerts.md) in
the existing operator review. Provider alerts are distinct from Git,
disk and Docker capacity; do not launch a separate per-app monitor.

### Generated directory aftercare

For an already admitted generated directory, verify exact absence after
native removal. A directory-only ignore rule may no longer match the
absent directory itself. Check the preserved ignore rule against an exact
former child path with `git check-ignore --no-index`; independently verify
no tracked paths were removed and the source/index/lock and retained
evidence are unchanged. `--no-index` is not proof of untracked status.
Reuse the immutable before receipt rather than rerunning a preflight
that requires the retired directory to exist. Full doctor requirements
remain unchanged until incremental aftercare is independently qualified.
