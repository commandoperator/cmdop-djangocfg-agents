# Shared build host: the heavy-write window

How several projects share one Docker disk: classes, grants, priority, holding and releasing the window. Part of [build-host.md](build-host.md).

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
- **Queue freshness.** Every newly admitted `QUEUED`/`GRANTED` item must
  carry a complete UTC timestamp (for example, `114. example-app: QUEUED 2026-12-09T15:00Z build`).
  The existing long-lived queue also supports historical `HH:MM` items
  using its UTC-dated `updated 2026-12-08T01:04Z` header, including
  midnight rollover. Do not use the queue file's mtime to infer a row's age:
  a fresh append must not resurrect old requests. Automatic handoff skips
  entries older than **12 hours**, future-dated or without a verifiable UTC
  timestamp, and names these rows in the coordinator's release mail.
  The same freshness rule applies when a heavy grant is admitted: an
  old or undated row cannot authorize a new write window. Crucially,
  **QUEUED is a request, not an authorization**: only an exact first-token
  **GRANTED** line from the operator permits a heavy run. FAILED, DONE,
  ROLLED BACK, BLOCKED and similar history must never be accepted as grants.
  The explicit `--next` name is only a hint and never overrides queue order.
- **One run, one grant.** With several open `GRANTED` lines for one project (a
  stage, then its release), each run names its row: `host-window run --grant
  <number>`. An unnamed run is refused (rc 76, the open row numbers listed), so
  a second run of one stage can never consume the next stage's grant.
- **Close the exact queue line on release.** An admitted heavy run writes its
  private receipt and SHA-256 first, then changes **only its own original**
  `QUEUED`/`GRANTED` line to `DONE` or `FAILED`
  with a UTC finish, rc, receipt path and hash. It keeps the historical queue
  timestamp and prose for chronological review. Both the replacement and the
  next-recipient selection hold `QUEUE.md.lock`, a separate stable
  inode because `QUEUE.md` itself is atomically replaced. Any manual
  queue edit must take that same lock (CLI example:
  `flock /path/to/QUEUE.md.lock vi /path/to/QUEUE.md`).
  A modified or withdrawn claim is left untouched, with a clear conflict
  note sent to the coordinator. Light runs and denied lock/no-grant admission
  do not mutate queue lines. A window admitted but later failing a floor or
  phase check records `FAILED` with its receipt, never auto-retries.
  The host operator deploys the versioned tool before relying on this behavior;
  publishing Practice alone does not replace an installed host executable.
- **Exclusive mutable Docker image output tags.** Aggregate LIGHT capacity
  does NOT make two builds writing one mutable `repo:tag` safe. Every
  build producer must explicitly declare each output with
  `--write-image repo:tag` in addition to optional `--image repo:tag`
  (read-only receipt lookup). The tool takes a nonblocking **per-ref**
  kernel flock under one host-state directory; `image:tag`,
  `docker.io/library/image:tag` and `index.docker.io/library/image:tag`
  select the same output. Two projects writing the same tag refuse
  **77 OUTPUT_IMAGE_BUSY** before rollback or phases, including the
  owning project where its reservation is available. Different tags
  may use separate LIGHT slots in parallel when budget permits.
  Repeat `--write-image` for every image the phase creates/retags.
  A `--rollback source=backup` reserves source and backup mutable
  tags before touching Docker; an immutable sha256 source needs only
  the backup tag. Output locks stay held through receipt completion.
  The phase inherits the kernel descriptor, so even SIGKILL to its
  host-window parent does not free the lock while the phase still
  writes; SIGTERM/SIGINT stop the phase group and record failure.
  This is **opt-in for phase outputs**: `--image` remains a
  read-only receipt lookup and is not automatically exclusive.
  Undeclared outputs are not protected, and parsing arbitrary shell
  phase text is NOT a reliable substitute. The product owner adds
  explicit `--write-image` to each image-producing run; there
  is no second host-window, daemon or global serial build lock.
- **Hold.** Take the lock with `flock -n` only (never wait or retry), check
  free space against the floor plus the planned write before the first
  write, sample the Docker and data filesystems every 2 s, and stop the
  running phase when the Docker filesystem falls below the floor. Tag the
  rollback images before any build. Run phases one at a time.
- **Release.** Release the lock directly to the next holder named in the
  queue, by mail to its inbox with a copy to the coordinator. Include the
  result, start/min/end bytes of both filesystems, phases and a receipt
  path with its SHA-256. The receipt distinguishes accepted results from incomplete/failed outputs, retained
  immutable artifacts with promotion HOLD and required recovery. Never activate or automatically delete an
  incomplete output merely because the capacity lock was released.
- **Read the answer, not only the exit code.** The current `retire` requires
  the exact ID/TAG list and matching reviewed proposal; malformed, bare-ID
  and unqualified lists are refused. Verify each actual removal and the
  absence of the retired identity, not just a successful exit or logical
  byte count. The window has five
  reserved admission outcomes: 75 (lock or slots busy), 76 (no grant),
  77 (OUTPUT_IMAGE_BUSY, machine-readable JSON), 78 (FRESHNESS_HOLD for enrolled build-only receiving), and 3
  (`/var` headroom short). A phase's own exit code is passed through, so use the
  receipt/log to distinguish a true admission refusal before any phase
  from a failed or partial phase. One bounded wait loop in the existing
  project wrapper retries genuine admission 75 or 3 only when no phase
  started; any other code is a refusal
  to read and fix, never a reason to run again two minutes later. (2026-12-08: a retire that removed nothing was
  reported done, and a gate refused for running from a worktree was retried ten times.)
- **Archives from a Mac.** A tar made on macOS carries `._*` resource files and
  the Mac's uid. Create it with `COPYFILE_DISABLE=1 tar --no-xattrs`, extract with
  `--no-same-owner`, and delete any `._*` that still arrives before a build reads
  the tree.
- **One tool, not per-project wrappers.** [`host-window.py`](../tools/host-window.py)
  with the host's JSON config (`--config` or `$HOST_WINDOW_CONFIG`: state
  directory, queue file, mail root, coordinator mailbox, floor and its
  reason, Docker and data filesystems, light limit and slots, priority
  projects and their wait). The host may
  install it under a short name with its config; it installs it where a
  non-login shell finds it (`/usr/local/bin`), and a window script still calls it
  by its absolute path: `ssh host 'cmd'` reads no login profile, a user `bin`
  is not on `PATH`, and `command not found` (rc 127) burns the queue line. Run
  `host-window run --project <mailbox> [--next <mailbox>] --out <lab>
  --planned-bytes N [--heavy] [--rollback src=dst] --phase name=command ...
  [--image ref] [--write-image ref]`. It checks the class and the grant, admits atomically
  against the shared reservations, samples, stops the running phase at the
  floor (each phase in its own process group, with the caller's umask),
  writes a private `receipt.json` and mails the release. `retire <list>`
  removes images by exact ID from `ID TAG` lines (the list file comes from `mktemp`
  or the project's own directory, never a fixed `/tmp` name: a write refused on
  another user's file leaves their list in place, and retire reads it; tag still on the ID, one
  tag, no container; no force, no prune); `plan-retire --prefix <repo>
  --plans <open plan dir> [--toolchain <list>] [--pin-coverage <proof.json>]
  [--write <list>]` proposes rule-6 KEEP/HOLD/RETIRE for the owner to confirm.
  Without a **fresh reviewed executable release-code pin proof**, every
  otherwise unclaimed image is **HOLD**, not RETIRE; `--write` refuses before
  examining Docker. A free-format `--toolchain` list protects known refs
  but does **not** by itself prove completeness. A source-backed pin proof
  binds the owner's monitored release files and all reviewed rollback/previous
  tags to their current SHA-256, so an outdated or incomplete manifest is a
  refusal. `status` shows holders, headroom and the queue. The project's
  phases stay its own commands; the tool adds no build logic.

### Source-bound release freshness before an immutable build

A capacity grant admits disk use, not a particular release forever.
For enrolled framework receiving jobs, the existing host-window checks
official release identities after acquiring the window, before the
first write. It covers build-only immutable transactions, not stage
activation, deployment, publication or customer data changes.
Unenrolled jobs preserve their current behavior and do not claim
freshness qualification.

The existing framework.mjs tool has a read-only freshness command:

    node @workflow/base/tools/framework.mjs freshness --project "$PWD" --py-dir solution/projects/django --fe-dir solution/projects/frontend

It checks the selected Python registry lock, npm manifests/importers/
package pins, generator pin and installed Practice manifest; reads
official PyPI/npm and exact public Practice tag/manifest identities.
Its JSON schema 1 contains started_at, observed_at, pinned and latest.
Each release identity contains version and identity (SHA-256 of
official artifact metadata, or Practice tag commit and manifest hash).
All synchronized core members must be visible together. This is not
a replacement for publication-age, frozen install/integrity,
strict Practice, installed-runtime or provenance gates.

Operator setup in the existing trusted host configuration:
release_freshness.required_projects lists enrolled mailboxes;
public_key is an absolute trusted reviewer public key path and
public_key_sha256 its hash. reader_argv is a fixed argument vector
with absolute executable, ending in the pinned framework.mjs freshness
command or a reviewed equivalent runner. reader_files maps absolute
source/executable paths to SHA-256 (include framework.mjs,
generator-pins.json and actual runtime/wrapper pins). The reader receives
--project, --py-dir and --fe-dir; read the source without changing it.
No credential in argv, no project-controlled registry command, and
no network lookup from inside an active image build.

The receiving owner prepares a review JSON (schema 1); the coordinator
signs the exact bytes using OpenSSL dgst -sha256 with a reviewed RSA
or ECDSA signing key. The private key stays with the coordinator,
never the receiving builder or Git. Enrolled invocations require
--release-review and --release-signature absolute regular paths.
The review keys are:

- project, source (canonical absolute Git checkout), commit (full HEAD),
  python_dir/frontend_dir (relative configured directories; empty only
  for an absent framework family);
- locks (relative file paths and SHA-256: every configured uv.lock,
  pnpm-lock.yaml and @workflow/practice.lock), runner_files (nonempty
  tracked executable/build inputs and hashes, separate from locks);
- phase_sha256 (SHA-256 of compact JSON ordered pairs [name, command],
  Python json.dumps ensure_ascii=True, separators=(",", ":"); strip
  both values as host-window does), reader_sha256 (SHA-256 of compact
  sorted-key JSON object with argv=reader_argv and files=reader_files);
- write_images (sorted normalized mutable claims, including rollback
  refs), rollback (exact ordered SRC=DST arguments), images (runner,
  current and previous, each a nonempty exact ref-to-sha256-ID map);
- pinned (complete frozen identity map from the trusted reader),
  issued_at and expires_at (UTC), build_only=true, waiver=null or the
  exact reviewed unrelated-change exception.

The signer owns complete applicable family and runner scope, the
reviewed actual image/lock pins and the build-only phase contract.
Arbitrary shell command semantics cannot be inferred by this gate.
Phases run from the reviewed checkout. This is the existing trusted
host-operator configuration/execution boundary, not isolation against
a hostile same-UID operator. Do not trust a project-substituted config.
Provision signing custody through the existing authorized operator.

For an isolated HTTPS rehearsal, sign schema 2 with the same fields,
replacing `build_only` with `scope`. For example:

```json
{"kind":"isolated_rehearsal","runner":"ops/rehearse.sh","plan":"ops/plan.json","port":9443}
```

Both files must be distinct tracked inputs in `runner_files`. Supply one
phase named `isolated_rehearsal` with the exact command below (canonical
Python shlex.join quoting). Both write_images and rollback must be empty.

```sh
/bin/sh ./ops/rehearse.sh --plan ./ops/plan.json --listen https://127.0.0.1:9443 --postgres-storage tmpfs --synthetic-requests 2
```

The gate executes this argv directly. The signer reviews the runner, its
dependencies and plan for loopback-only TLS, tmpfs PostgreSQL, two synthetic
requests, exact reviewed image IDs, cleanup on exit and absence of image
builds, tags, standing services or persistent data writes. The runner must
implement these arguments and reject unsupported settings. The gate verifies
input identity and freshness; the runner owns runtime isolation and cleanup.
All schema 1 freshness, signature, single-use and post-run checks also apply.

For a standing private Web release candidate, schema 5 binds the exact
source checkout, commit, runner path and SHA-256, plan path and SHA-256,
and loopback port in `release_freshness.private_web_rcs[project]`. The
enrollment keys are `source`, `commit`, `runner`, `runner_sha256`, `plan`,
`plan_sha256` and `port`. Set the signed scope to kind `private_web_rc`,
action `provision-private` or `stop-private`, and the enrolled runner, plan
and port. Review the two actions separately. Supply empty write-image and
rollback lists. Use one phase named `private_web_rc` with this exact argv:

```text
/usr/bin/python3 -I -B ./RUNNER ACTION --plan ./PLAN --listen 127.0.0.1:PORT --synthetic-only --no-public-router
```

The receiving project pins the complete Compose inputs and image IDs,
uses a dedicated synthetic database, and enforces the private topology
before starting services. Check the actual host binding, disabled public
router and network membership after startup. On failure the controller
stops its own candidate. Use the host's private preview for qualification.

A private production receiver on a shared host can use the project's production
deployment controller under a schema 4 review. The host operator binds its
commit, runner and plan SHA-256, internal network name and ID, and local volume
name and creation time in `release_freshness.production_receivers[project]`.
The fields match the retained resource inventory below. Use a dedicated production
network and volume. Review the project's rendered service definitions, immutable
images, backup scope and recovery command in its DEPLOYMENT.md.

The scope kind is `private_production_receiver`. Sign each action separately.
`provision-readback` prepares the receiver with its ingress closed.
`activate-receiver` starts its private listener after the project's recovery
check. `disable-binding` stops delivery while preserving accepted records.
The host checks the bound resources and invokes the exact argument vector:

```text
/usr/bin/python3 -I -B ./RUNNER ACTION --plan ./PLAN --internal-network NETWORK_ID --retain-volume VOLUME --production --no-published-ports
```

The project controller verifies its complete inputs, admission state, allowed
peers and mounts, and scoped database results for the selected action. Its
result goes in the existing window receipt. This enrollment applies only to
the named project and receiver.

For a retained private integration, the operator enrolls one controller and
one plan per project in `release_freshness.retained_integrations[project]`.
Required keys are the reviewed Git `commit`, `runner_sha256`, `plan_sha256`, `network`, `network_id`
(full Docker ID), `volume` and its exact Docker `volume_created_at`. The signed schema 3 scope contains
`kind=retained_private_integration`, tracked `runner` and `plan` paths,
the same network and volume identities and one action, either
`qualify-restart-readback` or `disable-binding`. Each action consumes its
own signed review. Use empty write and rollback claims, the complete image
map and one phase named after the kind. Its exact direct argv is:

```text
/bin/sh ./RUNNER ACTION --plan ./PLAN --internal-network NETWORK_ID --retain-volume VOLUME --synthetic-only --no-published-ports
```

The gate checks the local internal bridge and external local database volume
before and after the operation. The operator qualifies the controller and
plan before enrollment. They must bind both Compose files, helpers, mount
identities, exact service/sender images and synthetic binding, and check
the rendered Compose definition. The controller owns bounded execution,
peer and port inspection, restart and durable receipt readback. On failure
it must disable the scoped binding, stop the scoped listener and preserve
the database and evidence. The disable action must verify refusal after
revocation. A refused freshness review authorizes no cleanup command.
Enrollment and signing are separate from source review and publication.

#### First deployment of a retained private integration

Schema 3 admits actions against existing resource identities. First allocation
requires a separate, recorded authorization from the host operator for the
target Docker daemon, project, network name, subnet, gateway and volume name.
None of the signed build, rehearsal or retained actions grants first allocation.
The operator performs this step under exclusive coordination with other
network and volume writers on that daemon.

1. Record the approved values and Docker daemon ID in a private receipt.
   Enumerate and inspect all Docker networks and host addresses and routes
   (including policy routing tables). Check the proposed subnet for conflicting
   allocations and more-specific routes, and verify that the gateway lies in
   the approved subnet. Stop on an incomplete inventory, ambiguous routing or
   either proposed resource name already in use.
2. Create only the internal bridge, with the approved name, subnet and gateway.
   Inspect it immediately. Record its full ID, local scope, bridge driver,
   internal flag, IPAM settings and empty endpoint list before proceeding.
3. Create only the named local volume with default driver options. Record its
   exact name, driver, scope, options and Docker CreatedAt value. Verify no
   container (including stopped containers) references it. On the daemon
   host verify the inspected local mountpoint is an empty directory, including
   hidden entries; do not mount the volume in a helper container.
4. Re-read both identities, configuration and absence of attachments on the
   same daemon. Save the timestamped receipt with the independent operator
   readback. Only this completed pair can enter the project enrollment.
   Allocation ends here. Runtime startup requires a fresh signed schema 3 review.
5. On any error, including a lost Docker response, stop. Record a fresh
   inventory of both names and any observed IDs. Leave the enrollment absent
   and retain partial resources. Before retrying, the operator must reconcile
   the original receipt, ownership, exact identities, emptiness and current
   routes. Obtain a recorded decision to complete only the missing allocation
   or remove only the positively identified empty resource. An unknown or
   previously occupied resource stays on hold. Never remove or adopt it by name.

A review lasts at most 30 minutes, a fresh marker at most 60 seconds
with a 45-second reader timeout. Exact pinned/latest identities accept.
Unknown, stale, regressed, mixed or same-version changed identities
hold. A newer release requires source qualification if it affects
enabled security/codegen/runtime/transport. Only an explicitly reviewed
unrelated delta may be waived, with waiver containing impact="unrelated",
a nonempty reason naming the impact review, and latest equal to the
exact new identity map. The review lifetime is then at most 15 minutes.
A signed review is consumed once, atomically in the existing host-state
namespace before its write attempt, not a reusable retry allowance.

Before rollback-tag writes and again just before the first phase if
tagging occurred, verify the actual source, lock/runner hashes, images
and fresh readback. Refusal writes a private receipt and exits
78 FRESHNESS_HOLD; never automatically retry this code. After all
successful build-only phases, re-read the official markers. Publication
during the transaction, unknown readback or drift holds promotion.
Keep the immutable result and rollback, with artifact_result=OK and
freshness.promotion=HOLD where the actual phases succeeded. Do not
abort/delete in-flight artifacts for publication churn, or infer
deployment approval from a freshness PASS.

Tests cover equality, no writer on stale/unknown/applicable changes,
signature and source/phase/runner/image drift, single-use unrelated
waiver, and publication after the writer. Separately qualify the
trusted reader, signing custody, source-specific admission and
installed executable before enrolling a production project. Practice
publication alone does not change the installed host tool or authorize
a signing key.

### Publish a synthetic Web release candidate on its approved host

Schema 6 admits an existing synthetic Web RC for one public hostname. Enroll the project separately in
`release_freshness.public_web_rcs` with its absolute `source`, exact `commit`, relative `runner` and
`plan`, both file SHA-256 values (`runner_sha256` and `plan_sha256`), lowercase `host` and immutable
`web_image`. Include that image in the signed current images. Use one signed action per window:

```text
public_web_rc=/usr/bin/python3 -I -B ./RUNNER publish-web --plan ./PLAN --host HOST
public_web_rc=/usr/bin/python3 -I -B ./RUNNER restore-private --plan ./PLAN --host HOST
```

The scope fields are `kind`, `action`, `runner`, `plan` and `host`. Both image write claims and rollback
tag lists are empty. The enrolled product controller owns the Web-only switch, checks the retained
backend identities and verifies public HTTPS, access isolation and the indexing policy. Verify the
private restore path before publication.

### Admit a project's production Web on its exact deployment plan

Schema 7 admits a production Web on real data: a private provision with migrations, a Web-only public
switch and its rollback. Scope kind `production_web`, fields `kind`, `action`, `runner`, `plan` and
`host`; both image write claims and rollback tag lists are empty. One signed action per window:

```text
production_web=/usr/bin/python3 -I -B ./RUNNER provision-private --plan ./PLAN --host HOST
production_web=/usr/bin/python3 -I -B ./RUNNER publish-web --plan ./PLAN --host HOST
production_web=/usr/bin/python3 -I -B ./RUNNER unpublish-web --plan ./PLAN --host HOST
```

The host operator enrolls the project in `release_freshness.production_webs[project]` with exactly:
absolute `source`; full `commit`; relative `runner` and `plan` with `runner_sha256` and `plan_sha256`;
`publish` (`null` until the recovery check, then `{"commit", "plan_sha256"}` of the recovery-bound plan);
lowercase `host`; loopback `port` of the private listener; `images` `{web, django, postgres, cache}` and
optionally `meet` (the guest page of the project's calls, an ID of its own) as `sha256:` IDs, all in the signed current images; `networks` `{backend, egress, preview}`, each
`{"name", "id"}` with the full Docker ID; `volume` and its exact `volume_created_at`; absolute `secret_dir`.

For a deployment with reply chat, enroll a fourth network in `networks.chat` with a distinct name
and ID. Keep the three base IDs in the plan's `networks`. Set `chat.enabled` to `true` and
`chat.network_id` to the enrolled chat ID. When chat is off, omit the extra network and its ID. The plan may omit `chat` or set
`chat.enabled` to `false`. Use JSON booleans for this switch.

Before the writer the host checks, for every action:

- source, commit, controller, plan and host equal the enrollment (`publish-web` uses the `publish` binding);
- each network has its own enrolled ID and is a local bridge. The backend and optional chat networks
  are internal. Egress and preview are external. The volume has its
  creation time, local driver and no options; every container using the volume sits on the enrolled backend
  network (otherwise: foreign consumer, refused);
- the plan names the enrolled images, network IDs, volume creation time and `secret_dir`, and lists the
  secret file names in `secret_files`;
- `secret_dir` is a `0700` folder of the runner user and each listed file is a non-empty `0600` file of
  that user. The host reads metadata only, never a value.

`publish-web` additionally requires the plan to bind `recovery_file` (absolute) and its `recovery_sha256`;
the record must say `result: PASS` with the enrolled volume creation time and images. A recovery-bound plan
is refused for the other two actions. The host records the backend containers (the backend network without
the Web image) before the switch and holds the run as `PRODUCTION_WEB_BACKEND_CHANGED` if any differ after
it. A container of the enrolled `meet` image on the backend network is refused before the switch and held after it; the
network that image does use is checked by the product controller. When the controller fails, the host checks that it restored the private Web (the Web container only on
the backend, preview and optional enrolled chat networks). Otherwise it holds as `PRODUCTION_WEB_NOT_RESTORED`.

The product controller owns migrations, the resume of its own partial provision, the Web-only switch, its
automatic private restore and the public checks. Image writes, cleanup, volume removal and DNS changes
are not admitted. Enrollment and installing the published tool on the host stay with the host operator.

### Image retirement release-code pin proof

Create a checked-in `image-pin-coverage.json` in the **owning project root**,
with paths relative to that file. The product's independent source guard and
its owner must review the full list of executable release monitors/deploy
scripts, including dynamic image references, PREVIOUS, rollback and validation
image pins. The shared tool cannot prove dynamic language semantics by
searching file names or Markdown.

```json
{
  "format": "host-window-code-pin-coverage-v1",
  "reviewed_complete": true,
  "sources": [
    {
      "path": "@workflow/custom/check-production.py",
      "sha256": "<exact-64-char-SHA-256-of-current-script>",
      "pins": [
        "myapp-web:release-known-rollback",
        "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      ]
    }
  ]
}
```

Before a deletion-qualified proposal, run the product's independent guard
that proves the manifest names *all* required code-backed pins, then:

```bash
host-window plan-retire --prefix myapp --plans @dev/active \
  --plans @dev/blocked --pin-coverage image-pin-coverage.json
host-window plan-retire --prefix myapp --plans @dev/active \
  --plans @dev/blocked --pin-coverage image-pin-coverage.json \
  --write ./retirement-candidates.txt
# Review the proposed candidates, read-only. Then, ONLY as a separate
# explicitly authorized owner action, with all current release pins intact:
host-window retire ./retirement-candidates.txt
```

**The deletion step now verifies the proposal as well as the image.**
`plan-retire --write` writes the caller-owned, private
`retirement-candidates.txt` plus
`retirement-candidates.txt.proposal.json`. The second file binds the
**exact list bytes**, reviewed executable release-source manifest,
all current source file SHA-256 hashes, declared plan directories,
other protected toolchain lists, `newest2` rollback floor and the
approved repository prefixes. Direct `retire LIST` fails **before any
Docker request** without a matching, current proposal; hand-written
`ID TAG` files and the older `TAG repo:tag` alias shortcut are no
longer deletion-authorizing. A proposal expires after one hour.
Changes to release monitor code, plan Markdown, manifest/list bytes,
toolchain pins, image tags, newest two images or container use require
**a new reviewed proposal**. At deletion time, the tool recomputes
current Docker classifications, verifies that every image/tag remains
eligible, refuses newly attached aliases, then checks the release
sources again immediately before each `docker image rm`. A rejected
candidate aborts the entire operation rather than silently skipping
it after some other image has been removed.

This is deliberately stricter than the previous trusted-operator
`retire LIST`; it is **not** an unattended garbage collector.
Dynamic code-assembled image tags still need the separate product's
reviewed source guard. There is no `--unsafe` switch to bypass
pin coverage in an AI-driven cleanup.

The manifest must be an owner-controlled regular file, must list at least one
current release-code source and must be explicitly reviewed complete.
The tool verifies exact source SHA-256, rejects missing/symlinked/stale or
duplicated source paths, and requires that every literal image-looking tag or
digest in those declared source files appears in `pins`. A generated or
concatenated image reference is **not discoverable** by this generic scan:
the owning project's source guard must enumerate it and attest the full set.
Without that proof, `--write` is refused and no images are deletion-qualified.
A written list is still only a candidate: image/container/rollback identity,
private receipts and the owner's explicit ordinary `retire` decision must be
independently verified just before mutation. No prune, daemon, timer or
automatic image deletion is implied.
