# The development runtime after an update

Which development services an update rebuilds, how installed drift is checked, and stopped stages. Part of [framework-updates.md](framework-updates.md).

## Explicit development runtime mapping

A project declares the development target in its custom layer, not in the
shared template. Set `PY_DIR` and `FE_DIR` in its Makefile (empty for an absent
family), the pinned `UV` and `PNPM` commands, and
`FRAMEWORK_RUNTIME=@workflow/custom/framework-runtime.json` (the default).
With `DEV_IMAGE` set, `UV` and `PNPM` default to the tools inside that pinned image
(`UV_IMAGE` / `PNPM_IMAGE` override the image, an explicit `UV`/`PNPM` overrides the command,
an empty image means the host tool), so a lock never depends on what the build host has installed.
For an existing project, take the new practice once with `make practice-update`
and review the mapping before invoking the new `make update`. The lock step checks the configured
tool commands and the frontend packageManager pin before modifying locks. The latter
re-reads the updated Makefile include before the lock and image steps.

### One selected frontend workspace across all update phases

`make update` passes its **top-level selected** `FE_DIR` explicitly to all
four recursive Make phases: `update-runtime-preflight`, `update-locks`,
`update-images`, `update-finish`. A target-specific Make override
for only one phase cannot change the frontend tree behind the caller's back.
Set `FE_DIR` ONCE in the host project Makefile before including the shared
targets, or invoke `make update FE_DIR=build/owned-frontend` with a reviewed
project-relative path. Do not rely on a target-only override or guess.

When an independently versioned nested Git submodule has an older package
manifest in a materialized checkout, the product's own
source/lock projection must select **only Git-parent-owned** frontend
inputs and their matching lock. Keep a validated projection (root
package/lock and every parent-owned importer) as a product prerequisite
before the shared update. The shared `frontend_manifests()` intentionally
inspects the SELECTED physical tree, not a guessed Git ownership filter:
the raw frontend tree with an unselected submodule is WRONG input, not
a reason to globally ignore `apps/*/package.json` or weaken pnpm
lock checks.

The portable source regression uses a real temporary Git index whose
`apps/independent` is a 160000 Gitlink and whose physical directory
contains an older package. The raw FE_DIR correctly fails lock
verification while the separate parent-owned projection passes
the same pin and finalizer checks. The shared update recipe is executed
with conflicting target-specific variables: every phase must still
receive the selected top-level FE_DIR. A stale/incomplete project
projection must refuse in the project's own input gate, never appear
as a successful installation. Frozen installs, mounted volume and
in-container version checks are unchanged.


Example `@workflow/custom/framework-runtime.json`, with the actual paths and
service names supplied by the project owner:

```json
{
  "compose": ["docker", "compose", "--project-name", "example-dev", "-f", "compose.dev.yaml"],
  "build": ["api", "site", "storybook"],
  "restart": ["api", "site", "storybook"],
  "refresh": [
    {
      "service": "deps",
      "command": ["sh", "-ec", "cd /workspace/django && UV_PROJECT_ENVIRONMENT=/opt/venv uv sync --frozen --no-install-project && cd /workspace/frontend && pnpm install --frozen-lockfile"]
    }
  ],
  "verify": [
    {"service": "api", "python": "/opt/venv/bin/python"},
    {"service": "site", "frontend": "/workspace/frontend"},
    {"service": "storybook", "frontend": "/workspace/frontend"}
  ]
}
```

Use only the project's explicitly owned development Compose project. No
production target, credentials, implicit project selection, or volume removal
is part of this command. The `deps` one-shot service mounts `python-deps` at
`/opt/venv` and the workspace/member `*-deps` volumes at their `node_modules`
paths, writable; applications mount those same volumes. A reviewed canonical
frozen dependency service may use its configured command by omitting
`command`. It must install from the already updated locks, not resolve new
versions. If an app uses only baked dependencies, no refresh entry is needed
for it. Separate services can refresh separate dependency trees. `verify`
checks every restarted application; an app with a pruned workspace can list
its relative manifest paths in `members`, while the union of all checks must
cover every declared framework dependency. Paths and service names are never
guessed. The helper needs host Python 3.11+ and Docker Compose, not a Docker
socket mounted into the application container.

`make update-runtime-preflight` validates the selection before lock changes.
It also checks the **physical permissions of tracked regular source files**
in the exact configured Compose build contexts. The Git index only records
100644 or 100755, but a checkout can have different modes (for example,
Git 100644 and actual 0600) without reporting a normal content change.
A Docker COPY can then bake an unreadable file into an image whose Python
or Node process runs as nonroot; a cold build can succeed and its first
application import can fail with PermissionError. The preflight reads
Git's index and file stat modes without opening file contents:
- A tracked 100644 regular file must be world-readable in the checkout;
  a tracked 100755 regular file must be world-readable and executable.
  Nested source directories need an other-executable traverse bit.
  This conservative invariant works without guessing which image UID
  Docker will use or assuming a root-run probe proves nonroot access.
- The selected build context must be an existing directory inside the
  explicitly selected project checkout, with tracked regular files.
  Missing, out-of-project or unverified contexts do not get a green
  preflight. A staged regular file replaced by a symlink is refused.
  The check repeats before the actual build, but is not a concurrent
  writer lock: the deployment owner must keep its normal stage claim.
- **Private env files are never made public by this check.** Untracked
  secrets are not read or accepted as private-source exceptions; their
  Docker exclusion is the project owner's separate credential-gate and
  .dockerignore contract. A tracked private .env or .env.* file may be
  excepted only by its **exact** project-relative path in the runtime
  mapping, for example `private_source_paths: ["config/.env.private"]`.
  No glob, public source file, tracked-executable, or directory exception
  is supported. A physically **present** exception still must be excluded
  from Docker COPY by .dockerignore; leave that file mode 0600.
- **Sparse deployment checkout:** an exact listed private .env file that
  Git tracks as regular 100644 is permitted to be physically **absent**
  only when the Git INDEX has the literal `S` skip-worktree bit
  (visible with `git ls-files -v`). The preflight checks the
  index flag **and physical absence**, without reading or materializing
  its contents. If the file unexpectedly appears on disk while the
  skip-worktree bit remains, the build **refuses**: a late generator
  might otherwise copy a secret into the image. Missing ordinary
  Python/JS source, private without the S bit, symlinks, inaccessible
  parent directories and missing/untracked private entries still fail.
  A context containing only intentionally absent private files is not
  an admissible application build input. A reviewed sparse exclusion
  can therefore keep a private file safely out of a context without
  writing fake empty files or broad chmod.
- Fix a public source checkout or generation command to use umask 022
  and restore only the intended file/parent mode. Do not run recursive
  chmod over secrets or accept a root-only smoke as installed-runtime
  acceptance. All dependency volume refresh and post-build frozen-lock
  checks remain required.

`make update-images` runs `docker compose build --no-cache --pull` for the
explicit build services, stops only the selected development apps, runs the
one-shot frozen installers, then recreates the apps with `--no-build
--no-deps --force-recreate`. The build may be shared by several apps using the
same image. A named dependency volume must be project-owned, have a writable
refresh service, and have no unlisted running consumer. The command does not
remove the database, media, application state, or dependency volumes. On a
failed installation it stops rather than starting apps with a partial update.
The actual Python distribution and resolved `node_modules` package versions
are printed from inside the restarted containers; stale or locally linked
versions fail. For django-cfg 2.4.156+ selected unconditional uv root
`ai` / `full` dependencies, the verifier also reads the locked native
`openrouter` version (and its locked JSONPath dependency when present).
It checks distribution metadata and rejects a shadowed/missing OpenRouter
module. Do not require optional AI packages for a base-only consumer.
If the installed extra is chosen by an optional group or workspace-specific
installer, explicitly list the additional locked distributions in that
service's `python_packages` verification field. The lock, not a hardcoded
SDK version or a floating latest, determines the expected version. Rebuilding the image alone is not an upgrade when old volumes
mask its dependencies. `FRAMEWORK_RUNTIME=none` is an explicit opt-out for a
non-Docker project only and prints `SKIPPED`, not a container verification.

## Cross-root Docker build context provenance (opt-in)

The normal framework updater insists that each Compose build context is
inside the **same Git-owned project checkout** as the runtime mapping.
This is intentional: reading file modes from one Git index cannot
validate Docker COPY from another checkout. Some owned developer stages
hold a Django context in one detached Git worktree and a frontend
context in an independent Git worktree. Those stages can now declare
`build_source_roots` in their **existing per-stage** runtime map:

```json
{
  "build_source_roots": [
    {
      "service": "django",
      "git_root": "/srv/owned-django-checkout",
      "git_revision": "<actual-40-character-Git-commit>",
      "index_sha256": "<SHA256-of-git-ls-files---stage---cached--z>",
      "context": "solution",
      "lock_file": "solution/uv.lock",
      "lock_sha256": "<actual-uv-lock-SHA256>",
      "private_source_paths": []
    },
    {
      "service": "frontend",
      "git_root": "/srv/owned-frontend-checkout",
      "git_revision": "<its-own-40-character-Git-commit>",
      "index_sha256": "<its-own-Git-index-SHA256>",
      "context": "frontend",
      "lock_file": "frontend/pnpm-lock.yaml",
      "lock_sha256": "<its-actual-frozen-lock-SHA256>",
      "private_source_paths": []
    }
  ]
}
```

Each selected Compose build service must have exactly one entry.
Run the same exact build selection in every stage, including the
same named containers and dependency volumes. These declarations
are **proof requests**, not arbitrary path allowlists: before preflight
or build the tool reads the actual Compose-resolved ABSOLUTE context,
requires it to match the declared canonical, ordinary Git-root child
directory, verifies the actual Git `rev-parse --show-toplevel`,
HEAD, read-only `git ls-files --stage --cached -z` inventory hash,
clean tracked worktree, and a recognized Git-tracked lock file with its
exact current SHA256. Compute the index SHA with
`git -C /srv/owned-checkout ls-files --stage --cached -z | sha256sum`
at the current accepted source revision, not by hashing .git/index
or by inferring it from the directory name.

The tool also verifies actual physical indexed source read/execute
permissions **under each independent Git root**, nested directory
traversal, and exact per-root sparse private `.env` exceptions.
An actual Gitlink inside a Docker context, a context containing
ignored or untracked files, hidden assume-unchanged public inputs,
materialized skip-worktree secrets, symlinked paths, missing public
source or a source with no present public tracked regular files
remains a refusal. In this strict cross-root mode the Docker build
context must be a **subdirectory** of its Git root: building the entire
Git root could copy its .git metadata and cannot be qualified by
the ordinary tracked-file inventory. Use an independently reviewed
subdirectory with all source input tracked; the operator must
separately enforce its .dockerignore/credential gate. The tool does
not print or open private .env values. Changing either Git revision,
index, frozen lock, context or file modes invalidates the proof and
requires the project owner to requalify it.

**Not supported:** a persistent stage parent that is NOT itself a
Git root, even if it contains a reviewed Dockerfile or files from a
nested source worktree. A path string, revision guessed from a
different checkout, manually copied lock, signed-in user or
successful old installed-version check is NOT evidence of all build
inputs. Do not enable a blanket `outside_root_allowed` flag
or create a second Stage 2 to bypass this guard. The product owner
must bring the frontend context under a separately qualified Git
root/subdirectory (or return a specifically designed and tested
generated-context provenance contract for Practices review), while
preserving the existing stage's identity and immutable rollback
assets. Consumer frameworks and images still require the frozen
update, named-volume refresh, nonroot read and version acceptance
in their own granted stage. This guard does **not** automatically
declare an old pinned 2.4.185 stage up to date with PyPI 2.4.204.

## pnpm9 lockfile-only refresh without interactive node_modules prompts

A pinned pnpm **9** workspace with an existing node_modules tree can
prompt to remove/reinstall that directory during lockfile-only repair.
In a noninteractive stage, this can return
`ERR_PNPM_ABORTED_REMOVE_MODULES_DIR_NO_TTY` before all
workspace importers move to the new framework version, leaving a
partially updated package.json and an old lock. The strict verifier
must NOT report a pass in that state.

The shared `make update-locks` now runs only the already
selected pnpm lockfile-only solver with `CI=true`:
`pnpm install --lockfile-only --ignore-scripts --no-frozen-lockfile`.
The pinned Docker solver forwards that CI environment into its
container using `-e CI`, rather than silently setting it only
on the outer Docker CLI process. The version gate still checks the
project's `packageManager` (for example, pnpm@9.15.4)
against the actual solver. This is a **lockfile refresh**, not a
package install, and must not execute lifecycle scripts, run a
forced reinstall, delete node_modules, change the frozen
dependency volumes or change pnpm major versions.

After updating manifest pins, `verify-locks` checks both:
(1) exact public framework package keys in the complete lock
graph without stale transitive versions, and (2) the exact
specifier/resolved version of each declared first-party dependency
in its own pnpm9+ `importers` member record. A stale
importer in just one of 22 members is a refusal even if the
top-level packages section is already current. When the manifest
pins and lock already match, no solver runs at all. If a
workspace with a declared pnpm9+ packageManager omits importer
records, the verifier refuses rather than pretending the lock
is complete. Peer-only declarations are not always installed
and may be absent from importer records, but any present peer
record must match its exact specifier and version.

Source regression: an isolated 22-member workspace with a
synthetic existing node_modules sentinel and fake pinned pnpm9
CLI first refused without CI, then updated all importer
entries under CI without changing the sentinel. Deliberately
stale, missing, duplicated or unowned importers then refused.
The fixture is not a real registry install: first product
receiving still needs the project's actual pinned pnpm9 solver,
fully frozen install, read-only node_modules confirmation and
in-container installed package/version checks under its own
stage and host-window claim. Never use `--force` to
silence the prompt or ignore an importer mismatch.

## Qualifying a genuinely local-only Docker FROM (opt-in)

Most applications continue to use the mandatory
`docker compose build --no-cache --pull`. One application may build
`FROM example-toolbox:dev` where that image is owner-built
locally, not a registry image. Compose `--pull` tries a public
registry and fails even though the exact qualified local image exists.
**Never remove --pull globally.** The shared runtime helper accepts one
reviewed `local_base_images` entry per selected build service:

```json
{
  "local_base_images": [{
    "service": "site",
    "ref": "example-toolbox:dev",
    "image_id": "sha256:<actual-full-64-hex-local-image-id>",
    "dockerfile_sha256": "<sha256-of-consumer-Dockerfile>",
    "receipt": "@workflow/custom/evidence/qualified-toolbox.json",
    "receipt_sha256": "<sha256-of-exact-qualification-receipt>"
  }]
}
```

Retain all existing mandatory runtime fields in the same explicit
per-stage mapping. The receipt is a project-owned, reviewed immutable
provenance record, NOT a credential or installed package:

```json
{
  "result": "QUALIFIED_LOCAL_ONLY",
  "registry_pull_qualified": true,
  "reference": "example-toolbox:dev",
  "image_id": "sha256:<actual-local-image-id>",
  "source_root": "/srv/owned-example-toolbox",
  "source_commit": "<actual-clean-Git-commit>",
  "lock_file": "uv.lock",
  "lock_sha256": "<sha256-of-current-base-lock>",
  "base_dockerfile": "Dockerfile",
  "base_dockerfile_sha256": "<sha256-of-current-base-Dockerfile>",
  "build_receipt": "/srv/receipts/base-build.json",
  "build_receipt_sha256": "<sha256-of-independent-build-receipt>"
}
```

The separate base build receipt must have result OK and a successful
phase recording literal Docker build/buildx build with **both --pull
and --no-cache**, plus an exact `-t example-toolbox:dev`.
The source owner independently qualifies local-only provenance. This
helper cannot prove a registry name does not exist by examining a
mutable Docker tag or RepoDigests; it does not query the registry.
The owner-reviewed receipt, exact digests and clean Git current source
are the basis for this intentionally narrow exception. Missing proof
means no exception, never an automatic fallback to local no-pull.

The helper verifies qualification receipt and independent build
receipt hashes, current exact clean source revision, base Dockerfile
and lock hashes, consumer Dockerfile hash, local image ID and every
literal external Dockerfile FROM. A second public/registry FROM,
dynamic ARG FROM, unknown stage or output image equal to base tag
is refused. All ordinary services still build with
`--no-cache --pull`; only a separately qualified local-only
service builds with `--no-cache` and no --pull.
Local provenance is rechecked before its build and after all builds
**before app stop**, so a changed tag or source cannot silently reach
the frozen dependency installer or running apps.

A local base update requires a NEW independently qualified base build,
lock/source receipt, immutable ID and reviewed runtime map. This is
not a production or other-repository build authorization. Preserve
host-window capacity grants, image rollbacks, frozen dependency-volume
refresh, all in-container installed-version checks and inactive-stage
separation. Never infer consumer deployment from a public Practice tag.

### Finalizer does not mutate managed Practice

After the frozen lock/build/installed check, `make update-finish`
imports the shared `framework-images.py` code to read current
version pins. The shared finalizer disables CPython bytecode generation
**only during that import**, so running plain Python 3.12 does not put
`__pycache__/framework-images.*.pyc` into the linked
`@agents` managed Practice checkout and make
`make practice-check` report dirty source.

Keep the normal strict practice-check: never ignore or whitelist the
generated file to hide a packaging defect. If a prior Practice left
one untracked bytecode file, the owning project's release agent must
verify its exact path, status and hash before removing only that file,
then rerun practice-check. A public tag does not clean consumer
worktrees automatically. This source fix does not alter UPDATE_PYTHON
or its usage as the executable for frozen runtime checks.

## Check installed drift without another rebuild

Use `make update-runtime-check` in the existing authorized development
mapping during ordinary review, before assuming the locked framework
is already installed. It uses the same Python/Node version and module
location checks as the updater, but does not build, create, start,
stop, refresh or pull anything. It executes only the installed
metadata probes in the selected already-running instances, checks all
observed replicas, and rechecks their immutable container/image IDs,
start times and Compose scope after observation. It hashes the declared
mapping, uv/pnpm locks and frontend member manifests before and after
the read. The receipt contains versions, package names, service/instance
identity, UTC observation time and input hashes, not expanded config,
credentials or logs. Keep it in the existing private plan/evidence.

- `MATCH` / exit 0: all selected running checks match the local pins.
- `DRIFT` / exit 1: at least one verified installed distribution or
  package location differs. Reconcile the owning dependency update.
- `PARTIAL` / exit 2: image-only services were intentionally not
  probed. No new temporary container is started just to get a green.
- `UNKNOWN` / exit 2: unavailable or changing scope, incomplete
  observation, lock/config mismatch or failed metadata read.
- `NOT_APPLICABLE` / exit 2: explicitly configured non-Docker project.

No stage acceptance, registry latest readback, source compatibility,
migration or mounted-data backup guarantee follows from this snapshot.
Concurrent external dependency writers remain outside this observational
check; retain the existing ownership/update lock for an actual refresh.
A nonzero result needs review, not an automatic rebuild, restart or
extra timer. Use the existing hourly/daily review only where a Docker
runtime is actually in scope.

## Active and intentionally stopped development stages

The single-stage map above is still supported. A selected `restart`
service must already be running; do not use an ordinary dependency
update to start an unadmitted or intentionally stopped stage. For separate
Story and Integration projects, supply one explicit map per existing
stage, with the same field contract and an `image_only` service list.
For example (replace service/image/member paths with reviewed project
facts):

```json
{
  "stages": [
    {
      "stage": "story",
      "compose": ["docker", "compose", "-p", "example-story", "-f", "compose.story.yaml"],
      "build": ["storybook"],
      "restart": ["storybook"],
      "refresh": [{"service": "frontend-deps"}],
      "verify": [{"service": "storybook", "frontend": "/workspace/frontend"}]
    },
    {
      "stage": "integration",
      "compose": ["docker", "compose", "-p", "example-integration", "-f", "compose.integration.yaml"],
      "build": ["django", "web"],
      "restart": [],
      "image_only": ["django", "web"],
      "refresh": [],
      "verify": [
        {"service": "django", "python": "/opt/venv/bin/python"},
        {"service": "web", "frontend": "/workspace/frontend"}
      ]
    }
  ]
}
```

All mappings and their combined Python/frontend coverage are checked
before mutation. Stopped targets require an explicit image name and
cannot be running, paused or transitioning. The tool rebuilds the
image with no-cache/pull, resolves its immutable local image ID and
runs only the version-check entrypoint in a disposable no-network,
read-only container without Compose mounts. It never starts the
stopped app or refreshes its dependency volumes. The result is
`IMAGE_ONLY_VERIFIED`, not mounted-runtime or Integration acceptance.
A failed baked-image check stops before interrupting the active Story
stage. When a stopped stage is eventually admitted, refresh its
actual dependency mounts and perform its normal runtime gate before
claiming adoption. A missing baked dependency is a failed image
check, not permission to silently start the stage.

Keep one explicitly selected Compose project per map; shared image
tags spanning separate stage builds are refused. Shared image and
volume ownership stays with the deployment manifest/owner, not the
stage name. The updater checks selected named dependency volumes
against actual running host container consumers before mutation
and again after stopping the claimed services; an external or
unlisted consumer blocks refresh. Refresh services cannot mount
unrelated named data volumes, or a named dependency volume reserved
by an image-only service. Bind-mounted dependency trees need their
existing explicit project path/consumer ownership review as well;
the named-volume check is not proof of exclusive bind ownership.
Hold the existing stage/update lock and retain prior immutable
image IDs and recoverable dependency/rollback evidence. The tool
does not promise atomic rollback across stages, create a new stage
or grant production authority. A partial failure must be recorded
and reconciled by the existing owner, not followed by a global
restart or prune.
