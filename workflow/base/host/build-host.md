# Build host and private previews

**All development work runs on the build host**, in the project's dev
container beside its checkout: dev servers, installs, type-checks, tests, story
suites, builds and screenshots. A developer's laptop runs no dev server and
compiles nothing. One environment, the same for every person and agent; a
laptop that stays free.
## Reviewing: a private preview, not a port

In [Private previews and how an agent looks](previews.md#reviewing-a-private-preview-not-a-port).

## How an agent looks at what is being built

In [Private previews and how an agent looks](previews.md#how-an-agent-looks-at-what-is-being-built).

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

A remote command that must run as the checkout owner decides the switch on the
host, never on the caller: `$([ "$(id -un)" = <owner> ] || echo sudo -u <owner>) <command>`
(escaped so the host's shell expands it). An SSH login that already is the owner
gets no prefix: `sudo -u <owner>` to oneself is refused where sudo is scoped, and
a deploy or release target that always prefixes it fails exactly there.

## Shared host infrastructure belongs to the canonical checkout

Services that several lanes use on one host (egress proxy, local registry, shared caches, the dev network) are started
only from the project's canonical checkout, at an absolute path. A lane, clone or worktree attaches to them (an
external network, a read-only cache) and never creates, recreates or reconfigures them. Mount every bind file with
`create_host_path: false` (long syntax), so a missing file is a refusal, not an empty root-owned directory that Docker
creates in its place. A lane's launcher refuses to start when the checkout lacks its submodules or a mounted file, or
when a shared service it needs is not healthy, and names the exact command that fixes it.

Why: on 2026-12-14 a hand-made release clone without its Practice submodule started a lane. The lane recreated the
host's shared egress proxy with a bind mount into that clone; Docker created an empty directory for the missing proxy
script, the proxy crash-looped, and for about an hour every dev lane on the host lost network access (package indexes,
crate registry, advisory database). The first symptom looked like an empty dependency cache and was misdiagnosed.

## The dev image: shared, built per project

A [standalone frontend](../start/standalone-frontend.md) can use its own verified Node image on the build host.
Pin the Node toolchain, install from the project's lockfile and run the workbench and gates with that toolchain.
When the host has no Node, set `DEV_IMAGE` to the local project image that supplies it.

Projects using the Django-CFG Docker workspace use its released `docker-cfg/` image recipe.
Keep the shared toolbox and Storybook layers below, and source them from the framework release.
A product image owned by another project is outside that build chain. Choose reload, restart, dependency receiving or an actual release by [changed inputs](docker-builds.md#choose-the-operation-from-the-changed-inputs), not by a blanket rebuild command.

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
`DEV_IMAGE=<project>-storybook-dev:local`. Build this dependency layer only on an actual qualified base,
Dockerfile or browser/dependency pin change, inside the existing admitted host window. Reuse an already
accepted compatible image/runner. Ordinary reviews, source and asset changes follow [HMR
first](../storybook/live-first.md).

`make update` runs `uv lock`. Verify the actual pinned toolchain and use the project's reviewed `UV` command.
If its accepted toolbox lacks uv, use an already qualified pinned tool or an explicit bounded temporary
install (`pip install --target /tmp/uv uv==<pin>` and `PATH=/tmp/uv/bin:$PATH`), not a new image solely for
that omission. An unpinned uv may rewrite the lock. See [the runtime
mapping](../upstream/development-runtime.md#explicit-development-runtime-mapping).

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

**pnpm 12 and later: scripts never install.** pnpm 12 checks the workspace state before every `pnpm <script>` and
installs when it looks stale; the state holds absolute paths and the store directory, so another mount or another
store is enough, and offline an interrupted install leaves `node_modules` empty. Every pnpm workspace sets
`verifyDepsBeforeRun: false` in `pnpm-workspace.yaml` (the environment variable does not turn it off), installs only
with an explicit `pnpm install --frozen-lockfile`, mounts the same path as at install, and never stops a running
install. *Observed 2026-12-08:* an offline `pnpm typecheck` emptied a project's `node_modules` twice in one day.
Any edit to `pnpm-workspace.yaml` changes the install inputs, so every container that installs at start
reinstalls all members on its next start: each member needs its `node_modules` mount there, and the commit that edits
the file names those containers and restarts them once (a preview container went down on the edit above, 2026-12-08).

## Security maintenance on the host

Apply [continuous security and dependency maintenance](../upstream/security-and-dependencies.md#continuous-security-and-dependency-maintenance-mandatory)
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

In [Disk and Docker on the build host](disk-and-docker.md#disk-on-the-host).

## Read-only host footprint and storage preflight

In [Disk and Docker on the build host](disk-and-docker.md#read-only-host-footprint-and-storage-preflight).

## Shared build host: one heavy-write window

In [Shared build host: the heavy-write window](heavy-write-window.md#shared-build-host-one-heavy-write-window).

## Docker during development: clean as you go

In [Disk and Docker on the build host](disk-and-docker.md#docker-during-development-clean-as-you-go).

## Before stopping a container

In [Disk and Docker on the build host](disk-and-docker.md#before-stopping-a-container).

## Fast, bounded retirement batches

In [Disk and Docker on the build host](disk-and-docker.md#fast-bounded-retirement-batches).

## Redis cache and protected state have different custody

Redis stores values in memory. A key prefix or logical DB number is
a namespace, not a separate server memory or eviction budget.
On a shared instance allkeys-lru can evict queued jobs, scheduler
state, sessions, locks and other protected keys under pressure.
volatile-lru spares non-TTL keys from pressure eviction, but
TTL-bearing sessions, expiring locks, auth/rate-limit counters and
some transient job/lease keys can still be evicted. It is NOT a
general queue/session safety boundary. Expiration and persistence
are separate from eviction.

Inventory actual clients, Redis maxmemory, policy, used memory,
evictions, key lifetime and recovery contracts before changing
capacity or storage. Keep protected queue/session/security state in
a qualified non-evicting domain with sufficient headroom, appropriate
durability/recovery and tested write-refusal behavior. noeviction is
not a backup, nor does it prevent intentional TTL expiration. Do
not change a live shared policy, flush data or assume every cache
key is disposable. Review actual lock/queue/session negative tests
with their owner, especially before release or load increase.

Prefer the existing approved disposable-data cache capacity for
bounded Django business-data projections. Use finite TTL, reviewed
key/value/byte budgets and measure hit/miss, eviction, connection
and DB/API load. A separate cache-only Redis instance is justified
only if measured need and existing isolation/capacity cannot meet
the contract; not a mandatory new service. On a fully regenerable
isolated instance, a bounded native eviction policy and disabled
persistence can be appropriate, with container memory headroom
beyond maxmemory and verified cold-miss behavior. Never put RQ,
sessions, security/lock state or unique data in that eviction domain.
A RAM-only disposable cache needs no persistent volume merely to
hold regenerable data.

Do not put media/document/photo bodies into Redis; keep authorized
storage or qualified public edge delivery. File caches are exceptional:
use existing Django-CFG cache_dir / DJANGO_CFG_CACHE_DIR when
appropriate. Place them in a reviewed separate bind/named mount
outside source and the writable container layer, with actual
physical device placement, allocated-byte and entry limits,
expiration/eviction, access, review and safe retirement. A mount
alone is not a quota or a different device. Never overlay immutable
Next build output or mix disposable files with database/media/
backup/queue data; costly or unique generated artifacts require
separate custody. The FileBasedCache entry cap is not a byte cap.

*Observed 2026-12-08:* one project's cached photo bodies (~75 KB
each, about 3 GB) filled a shared 4 GB Redis under allkeys-lru;
85 000 keys were evicted, among them another project's job records.
The response is isolation and measured capacity, not a wider
eviction policy or a global prune. Keep protected data and rollback
until the actual product recovery/pressure tests pass.

References: [Redis eviction](https://redis.io/docs/latest/develop/reference/eviction/),
[Redis persistence](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/),
[Docker volumes](https://docs.docker.com/engine/storage/volumes/).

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
