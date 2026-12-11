# Docker builds and deploys

One page for how every project builds and ships images, so that each project
works the same way. It does not restate [stage rule 2](../release/stages.md#rules) (a
pushed commit of `main`, a detached stage worktree, tracked secrets excluded
from the sparse set), [rule 6](../release/stages.md#rules) (builds kept) or
[rule 10](../release/stages.md#rules) (egress); it adds what they leave open. Check a
project against the [checklist](#checklist) before its first Stage 3 and
after any change to its Dockerfiles or compose files.

## Ownership: one rule in three layers

The shared Practice owns portable source, build, serving, security and
retirement contracts. The host operator's private runbook owns actual
Docker/containerd paths, disk floors, engine/OS and ingress settings,
database/pooler and backup operations, build reservations and signing
custody. Each product's custom layer owns its one stage table, checkout,
Compose services, lock/volume mapping, routes, access, data classification
and recovery procedure. Document an actual choice in its owning layer,
not in three competing copies. Neither a shared recipe nor a host
inventory transfers authority over another product's data or runtime.

## Choose the operation from the changed inputs

Start from the actual registered stage, its source revision, installed
runtime and effective mounts, not from a new release number or a healthy
container alone. The cheapest operation that can deliver the reviewed
change is the default; retain all applicable stage exit gates.

| Changed input | Operation in the existing owned environment | Required evidence |
|---|---|---|
| Only tracked regular delivery metadata within the stage's reviewed authoring-input list | Advance the existing checkout with its metadata-only operation; no build, dependency refresh, migration or restart | Exact Git types/ancestry, accepted prior state, complete smoke, identical effective serving identities before/after; no runtime/build dependency |
| Mounted story/component/fixture/CSS/reference/asset or ordinary review | Sync reviewed source, use HMR on the one live workbench; no static compilation or image build | Actual mounted source, index/story IDs, affected render and focused review/test proof ([HMR contract](../storybook/live-first.md)) |
| Mounted application code with unchanged runtime/locks | Refresh the existing checkout and use the app's actual reload mechanism | Exact served source, unchanged installed image/dependencies, affected smoke |
| Config, importer map or mount change | One supervised process restart if needed; recreate only the same affected service when Compose/mount inputs require it, without building | Effective config/source and image IDs, original dependencies/data, route/access and smoke |
| Changed baked application source | Build one exact source-owned candidate through the existing admitted image path, reuse qualified dependency layers where permitted | Source/recipe/lock and image provenance, frozen and installed checks, applicable release gates |
| Actual framework dependency update | Reviewed `make update`, mandatory cold image build for mapped affected development services and frozen dependency-volume refresh | Exact official pins, frozen locks, installed-version equality, rollback and normal gates ([development runtime](../upstream/development-runtime.md)) |
| Relevant base/OS/runtime/dependency/security-input change | Qualify affected immutable images once; reuse accepted TLS-family preflight only where its evidence matches | Exact base/architecture and security scope, final effective linked-runtime readback ([TLS reuse](../upstream/security-and-dependencies.md#qualify-each-immutable-tls-runtime-family-once)) |
| Production release or actual Stage 3 candidate | Existing release procedure, exact accepted immutable candidate; do not rebuild it merely to promote to the next stage | Source-to-image-to-serving identity, applicable isolated acceptance, backup/rollback and public route/content checks |
| Stale or failed inspection of a retained candidate | Correct/re-run the cheap read-only check on that exact artifact; hold on unknown or real failure | Same immutable identity and corrected proof; no automatic cold rebuild |

Keep the metadata list narrow, versioned and tied to the actual
registered application's input graph, not generic file suffixes.
The [delivery metadata boundary](../teamwork/plans-and-journal.md#delivery-metadata-and-runtime-inputs)
also applies to policy text and machine-readable evidence. Check actual
regular-file types and ancestry; symlink/mode drift, mixed, unknown,
runtime/config/lock/compiled docs changes retain their applicable
ordinary gates. A red metadata-only smoke restores the previous
checkout and verifies runtime identity; do not restart healthy
services merely to undo an authoring change. No global ignore rule,
new daemon or duplicate stage.

A routine Practice-only update, unrelated source commit or upstream
announcement is not by itself a reason to rebuild every image. Reuse the
existing reload/watch mechanism. If the product already uses
[Compose Watch](https://docs.docker.com/compose/how-tos/file-watch/),
keep its sync/restart actions distinct from image rebuilds; no ordinary
Storybook edit may select rebuild. Do not introduce a second watcher
or allow implicit rebuild/prune outside the owned admission and
rollback procedure. Actual
framework dependency updates retain their mandated no-cache/pull (or
reviewed local-only base) and frozen-install requirements. Use the
existing [source-bound freshness](heavy-write-window.md#source-bound-release-freshness-before-an-immutable-build)
gate when the operator has enrolled the receiving job. It checks before
the writer, not after spending the disk. Never infer enrollment merely
from a newer published Practice.

## Source to installed to serving, with the way back

Keep one source-owned receipt in the existing plan/release evidence.
Bind the reviewed Git commit and build contexts, frozen input/lock and
recipe hashes, actual base/runner and candidate image IDs, effective
Compose/mount and dependency-volume mapping, and the security/credential
gate results. Before activation, confirm the exact image ID to be
started and the previous recoverable source, image and data contract.
Activate separately from building (no implicit build after the gate).
Verify the actual interpreter/packages and served source or artifact,
not just container health. After a recreate, check the real route's
convergence and the expected content/identity, auth/tenant denials and
the affected service smoke. Preserve failure evidence before rollback.
For a source-only refresh, prove no image/dependency/data change; do not
manufacture new image or data receipts. For changed data/schema, follow
[data safety](../release/data-safety.md); image rollback alone is not a
data rollback.

Record physical write budget and start/min/end on the actual devices
when an admitted write occurs. At closure review the resulting
identities and retire only verified disposable resources using
[the retention procedure](disk-and-docker.md#fast-bounded-retirement-batches).
A receipt records a hold with its owner and next review when retirement
is not proved. Do not produce a new image or backup merely to prove
ordinary source/HMR work.

## One deploy checkout per environment

Each long-lived environment (Stage 2, 3, 4) runs from exactly one checkout.
Its path is the `Deploy checkout:` row of the project's
[stage table](../custom-template/stages.md), so nobody has to find out where
production was started from. Before a release, the compose label
`com.docker.compose.project.working_dir` of the running containers must equal
that row; a mismatch stops the release until the row or the deployment is
corrected. A writer lane never serves a shared stage; a Stage 2 development server may mount its own registered clean integration checkout.

## Every serving image says where it came from

- A Stage 3 or 4 image is built only from a pushed commit, from the clean
  deploy checkout, and carries the labels
  `org.opencontainers.image.revision=<full commit>` and
  `org.opencontainers.image.source=<repository>`, for example compose
  `build.labels` with `GIT_COMMIT=$(git rev-parse HEAD)` taken in the deploy
  checkout, after checking that `git status --porcelain` is empty and HEAD is
  on the remote. The release receipt records the commit and the image ID.
- `make update-images` is development only; a Stage 2+ image is built as on
  this page.
- An image without that label, or one whose files differ from its commit, is
  not reproducible: rebuilding it "from the commit" can silently drop a fix
  that exists only in the image. Before replacing such an image, compare its
  application files with the commit (path and content hash, no values) and
  land every difference on `main` first. Observed: a production image carried
  a security view that was in no commit of the deploy checkout.

## Build context and secrets

- Build from the reviewed directory context: the Compose `build.context`
  or `docker build <dir>`. The effective ignore file is `.dockerignore`
  at the context root, or the selected Dockerfile-specific
  `<Dockerfile>.dockerignore` beside that Dockerfile, which takes
  precedence. Check the effective rules of every admitted source context
  against `.env*` (except empty examples), keys, certificates, provider
  key JSON, VCS metadata and generated waste. Do not pipe an archive into `docker build -`: in one project
  that path did not apply the intended ignore file and keys reached
  the image again. See [Docker build context](https://docs.docker.com/build/concepts/context/#dockerignore-files).
- Secrets reach containers at run time only, never through `COPY`, `ARG` or `ENV` with a value in a
  Dockerfile. At run time any of these is fine: compose `env_file`, compose secrets, or `environment:` entries
  interpolated from an untracked `--env-file` (`KEY: ${KEY}`). What fails is a value in a tracked file
  (compose, `.env` in git) or in the image. Two projects read the earlier wording differently; this is the
  meaning.
- **Gate before every `up`** of Stage 2 and later: list the image filesystem
  and fail on credential files (`.env*` other than examples, `*.pem`, `*.key`,
  `id_*`, service-account JSON). The gate reports paths only, never contents.
  It is the invariant; the ignore file is the first line of defence. Check
  the immutable image ID that `up` will start, not a tag, so a moved tag is
  caught. A deploy target that builds before its `up` makes a new image after your gate: split build from
  `up`, or gate inside the target between them. Promote and rollback scripts gate the ID they start too.
  Observed: a redeploy target rebuilt after the gate; a swap script started its rollback image ungated. The shared companion is `credential-gate <image ID>...` (paths and
  variable names only; an allow file in the project gives a reason per line). Give it
  `--revision <commit>` at Stage 3 and 4: the image must name that commit in
  `org.opencontainers.image.revision`. A label inherited from a base image, or none, fails. Observed in three
  projects: a missing revision label, a missing source label, and a base image's revision on a project image.
- **The same check runs on the tree.** `credential-gate --tree .` lists tracked files (`git ls-files`) with
  the image rules and the same allow file; `make practice-check` runs it, and the pre-commit hook refuses a
  staged credential file (`--staged`). An env file is reported by the names of variables that hold a value,
  never the values. Fix a finding by untracking the file (values to a server-only env file outside the
  checkout, a `*.example` with empty values kept, `.gitignore` updated) or by a line in
  `@workflow/custom/credential-allow.txt` with the reason. Untracking a file that a running service reads deletes
  it from every checkout at the next pull, production included. List such files in
  `@workflow/custom/checkout.keep` and update deploy checkouts with `tools/keep-pull.py` (it saves the listed
  files, pulls or checks out, restores them and compares sha256; paths and hash prefixes only). Prove it once on
  a stage checkout before the commit that untracks the files reaches production. Two projects wrote their own
  script for this on the same day; use the shared one. From Practice 3.6.3 a project with tracked
  credential files fails practice-check until it does one of the two. Observed: tracked `.env.secrets`,
  `.env.prod` and `.env` with set values in three repositories.
- **A credential found is a credential leaked.** A key or `.env` that reached
  an image, a tracked file or git history is treated as compromised: the
  owner rotates it at the provider first; then it leaves the tree, the image
  and future builds (ignore file and gate). Deleting the file or rewriting
  history does not make the old value secret again. Reports name the file and
  the variable, never the value. Observed: credential files in two images of
  one project were also tracked in git.

## One domain, one preview, one version of shared parts

- A preview (`new.<domain>`, a private preview) serves every route the
  production domain serves. When two engines share a domain (a static site and
  an application under one host), the preview wires both, or the route that
  is missing is written in the stage table as not previewed, with its owner.
- Parts shown on more than one surface (header, menu, footer) have one source
  and one version. They ship to all surfaces in the same release, or a gate
  compares the deployed versions and fails on a difference.

## Hotfix when `main` is far ahead

When production is many commits behind `main` and a full release would wait
for unrelated gates:

0. Compare the serving image's files with its commit
   ([above](#every-serving-image-says-where-it-came-from)); anything only in
   the image lands on `main` first.
1. The fix lands on `main` first (or in the same change), through a lane as
   usual.
2. Branch from the **serving commit** (its image label), cherry-pick that fix
   and nothing else, push and tag it.
3. Build from that commit in the deploy checkout, with the same Stage 3 and 4
   gates, a backup and a rollback image, as for a full release.
4. The next full release starts from `main`, which already has the fix.

Never mark the hotfix branch as merged with `merge -s ours`: it records the
merge while dropping the content, so the next release loses the fix. Use it
only after checking that `main` already contains the same change: `git cherry`
or patch-id, or, for a slice made of several commits,
`git diff <hotfix> main -- <slice paths>` is empty or shows `main` strictly
wider. A shared release controller for this path is
planned (Django-CFG); until then a project keeps its own and links it from
its stage table.

## Small traps

- **No `umask 077` in a script that builds images or checks out code.** `COPY` keeps the file modes of the
  build context, so an entrypoint written as 700/711 cannot run under the image's non-root user ("Permission
  denied", the container never turns healthy), and a checkout leaves 600 files the app cannot read. Build and
  checkout scripts run with `umask 022`; secrets are closed one by one with `chmod 600`, and a Dockerfile sets
  the modes it relies on (`COPY --chmod=755 entrypoint.sh`). A probe run as root hides this: reproduce as the
  image's user. The shared `make update-runtime-preflight` now checks Git-tracked regular files in the
  selected Compose build contexts for physical mode drift before a cold Docker build: indexed 100644
  but checkout 0600, indexed 100755 but checkout 0644, or an untraversable nested directory all refuse.
  An exact reviewed .env file is the only supported source-mode exception and must stay out
  of the image. In a registered sparse deploy checkout, an indexed 100644
  private .env file can be physically absent only when the index carries
  the exact skip-worktree S flag and the runtime mapping declares its full
  path. Reappearing unexpectedly is a refusal, not a reason to COPY secrets.
  Missing public source still refuses; no blanket chmod and no dropped
  installed-dependency verification.
  (2026-12-08: a production deploy rolled back twice on an entrypoint built with umask 077.)
- **Multiple owner-qualified Git build contexts.** A Compose build context
  outside the coordinating checkout is not an implicit exception to
  source mode checks. The optional per-service `build_source_roots`
  contract requires the actual Git top-level, HEAD, index SHA256,
  relative subdirectory context and tracked frozen-lock hash for
  EVERY selected service. It reads each checkout's true physical
  source permissions, refuses untracked or ignored Docker inputs and
  hidden sparse/public files, and repeats the proof before build.
  A non-Git stage parent and its unmanaged Dockerfile remain refused,
  even if its nested Django source is Git-owned. See
  [cross-root provenance](../upstream/development-runtime.md#cross-root-docker-build-context-provenance-opt-in).
- **Local-only Docker FROM with --pull.** An owned development
  application based on a local-only tag must not ask Docker to pull
  that tag from an unrelated registry. The shared
  `framework-images.py` has a reviewed per-service
  `local_base_images` mapping requiring immutable image ID,
  exact Dockerfile, current clean source/lock and independently
  verified successful base pull/build receipts. Only the exact
  qualified service omits --pull, and it still uses --no-cache.
  All registry-resolvable services selected by that framework update retain --no-cache --pull. This is not the default for ordinary source or Storybook updates.
  Never trust an unqualified local tag or skip frozen dependency
  and installed-version checks. See
  [development runtime](../upstream/development-runtime.md#qualifying-a-genuinely-local-only-docker-from-opt-in).
- `docker compose` fails with `stat .: permission denied` when the current
  directory is not readable by the user running it: change into the project
  directory as that user first.
- A build or test step that generates settings needs a writable directory: give
  it a writable scratch path (tmpfs or a lab directory) instead of mounting the
  source read-write.
- Comparing an old image's environment with a new `env_file`: compare names and
  value hashes only, never print values.
- A host job that writes a lot outside the window tool (a restore test, a
  backup) registers a reservation with the window tool, so builds plan around
  it instead of failing into it. [Build host](build-host.md)

## Checklist

Run it read-only; it needs no rebuild.

- [ ] `Deploy checkout:` row per environment, matching the running compose label.
- [ ] Serving images carry the revision label; their files match that commit (`credential-gate --revision`).
- [ ] Builds use a directory context with a `.dockerignore`; no archive piped to `docker build -`.
- [ ] The credential gate runs before every `up` and passes on the serving images.
- [ ] Secrets arrive only through reviewed runtime `env_file`, Compose secrets or runtime environment interpolation, never through a tracked value or image.
- [ ] The preview covers every production route, or the gap is written with its owner.
- [ ] Shared parts have one version across surfaces.
- [ ] The stage table names the hotfix path (controller, or "full release only").
