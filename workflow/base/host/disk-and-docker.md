# Disk and Docker on the build host

Keeping the build host's disks healthy: footprint, preflight, cleaning as you go, stopping and retiring safely. Part of [build-host.md](build-host.md).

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

## Docker during development: clean as you go

Owner rule (2026-12-03), after a shared build host's Docker disk fell to 7 % free in one day: about 80 GB of unused
image tags (a rollback tag per deploy, qa, pilot and experiment tags), 170 stopped containers (one-off runs without
`--rm`, finished test stacks) and their cache volumes. Every task cleans up what it made, in the same task:

- Use `--rm` for disposable one-off checks, generators and scripts. Write required results to a retained
  destination before the process exits. For a container you expect to restart, [check its lifecycle](#before-stopping-a-container).
- **Name everything after the project** (`<project>-<purpose>`: images, compose projects, volumes), so anyone can
  see whose it is.
- **Test stacks and sandboxes:** retire only a finished, explicitly owned disposable lab after reconciling its
  exact Compose project, all containers, mounts and data. Use ordinary scoped down; volume/orphan removal is
  allowed only when each affected resource is proven disposable and within the task's authority. Never infer
  that from a test-like name.
- **Images:** retain current and one recoverable previous per component, plus protected candidates, all
  running/stopped consumers and open plan/toolchain pins. Advance eligible old QA/pilot/rollback retirement in
  the same task only after [exact scoped proof](#fast-bounded-retirement-batches). A newer tag is not deletion
  authority.
- **Volumes:** retire only proven regenerable, unmounted dependency/build volumes of a finished owned task,
  after checking all container and rollback consumers. Use exact identity, never volume prune. A merged lane
  alone is insufficient.
- **Build cache** is a shared host resource under its existing operator retention policy. Confirm actual
  limits and [GC activity](https://docs.docker.com/build/cache/garbage-collection/), not a presumed timer.
  Verify by the bytes it actually freed: read the retention job's own result per run (`journalctl -u <prune
  unit>` "Total:") next to the build-cache size. Repeated 0 B runs while the cache grows mean the cap is not
  working, whatever the configuration says. *Observed 2026-12-14:* on a shared host the 6-hourly
  `docker builder prune --max-used-space 40GB` freed 0 B on all 13 runs after 2026-12-11 while the cache grew to
  141 GB, and the daemon `builder.gc` policy (max 60 GiB) did not hold either. An unfiltered prune of unused
  records freed 35 GB at once. The host's retention now prunes by age first (`--filter unused-for=24h`), then
  applies the size cap. An age filter is the reliable floor; a size cap alone is not.
  `--no-cache` adds a full set of layers: use it for the mandated framework receiving or another specifically
  qualified cold build, not by default. Follow the [operation
  matrix](docker-builds.md#choose-the-operation-from-the-changed-inputs).
- **Dev servers run on demand outside registered stages.** Review idle task-owned servers for safe retirement;
  do not stop the sole registered Storybook or Integration server merely because it has not been opened for a
  day. Before stopping, prove lifecycle, data/rollback and actual ownership. Its start command and preserved
  state belong in the custom layer.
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

## Runtime cache is not a build cache

For an affected self-hosted Next service prefer the existing native
frontend cache profile before introducing infrastructure. Review
actual installed configuration, route/data/optimizer file bytes and
physical device headroom. A separate mount or TTL alone does not
bound disk use. Do not mount over immutable build seeds, hot-purge
live cache or change shared Redis eviction for disk relief. Qualify the
product's existing release and retire only a proved disposable old
writable layer, retaining its recoverable previous image and all
protected data. Record measured physical before/min/end, not logical
image size alone.

## Fast, bounded retirement batches

Reuse the [lane lifecycle](../teamwork/lane-lifecycle.md#lifecycle-and-retirement)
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
  Use the existing exclusive operator admission that actually covers
  competing build/GC/retirement writers. If automatic GC or another
  worker can change the reviewed DAG during the operation, HOLD; changed
  parents/children or unexpected added/disappeared IDs are an incident,
  not proof of attributed savings. Multiple IDs in one filter are not
  assumed supported. Shared/ambiguous records stay protected. A
  zero-byte/no-op removal is not success.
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

## Every kept copy has a review date

A kept copy is anything left on the host on purpose: an image archive (`docker save`, OCI tar, restic repository),
a rollback, `previous`, `pre-*` or `rescue-*` tag, a lab or evidence directory. Each one names a date, not a
condition: a `review: YYYY-MM-DD` line in its text MANIFEST, or a top-level `"review": "YYYY-MM-DD"`
string in a JSON MANIFEST, or the date in the tag name with the receipt that made it.
The JSON field must be on the root object, not nested in a receipt; invalid or non-string dates are undated.
The date is checked as a real calendar date and is due **on** the review day, not the day after.
"While needed for history" is not a date.

- A rollback copy (archive or tag) becomes eligible after the next successful update only when the owner proves it is no longer required. Keep the current and one previous recoverable set, plus any additional protected/open-plan reference under rule 6.
- **A newer accepted build triggers a retirement review in the same task.** Qualify superseded
  intermediate/RC/retry/preview tags and lab bulk using the exact cohort proof above, preserving all protected
  references and open review links. Remove only proved eligible resources by exact identity and non-force
  operation, never prune. The receipt names removals, retained resources and explicit holds.
  *Observed 2026-12-08:* after three releases in a day one project still held four superseded candidate tags,
  an old RC pair and two retry builds.
- A lab or evidence directory: 14 days unless its MANIFEST gives another date and the reason.
- Anything else: 30 days.
- A stopped service the owner keeps on purpose (an exited container and its image, not a rollback): the
  project records the owner's decision with a review date, e.g. 2026-12-15: crawler/fastapi kept by the owner.

On the review date the owner verifies eligibility and retires only a proved disposable resource, or records
the hold, owner, reason and new review date. A date alone does not authorize deletion of unique data, backup,
rollback or open evidence. `tools/host-footprint.py kept --root
<path>` lists what has no date or is past it (MANIFESTs, image archives, rollback and `pre-*` tags); the
coordinator runs it on the host, each project before its own cleanup. Observed 2026-12-08: a 2.2 GB archive of
superseded dev images kept "while needed for history" outlived two framework updates; a host scan the same day
found 8 more image archives without a date (7.9 GB), 3 past their expiry, and over 400 MANIFESTs without a date
across every project.
