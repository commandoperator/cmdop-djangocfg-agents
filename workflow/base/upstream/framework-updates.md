---
title: Framework updates and change requests
status: current
version: "1.7"
audience: django, frontend, agents, maintainers
last_reviewed: 2026-12-06
---

# Framework updates and change requests

Every project builds on one framework release and never edits the framework in
place. Changes flow one way: **into the framework source by a change request,
out to every project by a release.** An authorized maintainer works in the canonical source/build environment. Consumer agents take verified published releases in their existing claimed lanes; they never publish framework packages from a consumer.

## One source of truth per thing

| Thing | Source of truth | A project holds |
|---|---|---|
| Python package | the framework source repository | a pinned version in its lock file |
| `@djangocfg/*` packages | the framework source repository | pinned versions in its `package.json`/lock |
| Workflow base and shared rules | the framework source (`@workflow/base`, `@rules`), published as the practice repository with its own version | a vendored copy, `@workflow/practice.lock` and the generated `@workflow/INDEX.md` |
| Reference app, Storybook workbench, Docker workspace | the framework source (`docker-cfg/`) | its own app built from them |
| Brand, data, hosts, release steps | the project | `@workflow/custom/`, `@rules/custom/` |

The public repository is **generated** from the source on every release. It is
read-only: a pull request against it is a proposal that a maintainer carries
into the source, never a merge.

## The practice: its own repository, a submodule in each project

The workflow, design flow and shared rules are released in their own repository
with their own version. A docs-only practice release needs no package release.
Every verified framework release (Python or npm) also publishes a new practice
release: the manifest names the latest **published** `django-cfg` version, not
an unreleased source version. An accepted upload that is not yet visible is
pending verification, never a reason to publish the same version again:

- **Written in one place:** the framework source. The public practice
  repository is generated from it through the privacy filter. Nobody commits
  there by hand, because a public push cannot be withdrawn.
- **Read from one place:** each project carries the repository as a git
  submodule at `@agents`, checked out at a release tag. It is plain
  files in the checkout, so agents search it like the project's own code;
  `@workflow/base` is a link into it. Each kind's shared rules are copied to
  `<kind>/@rules/shared`, because a dev container mounts only its app folder.
- **Kept current without a person:** the session-start hook initialises the
  submodule and calls `session-start.sh`, which runs `make practice-status`.
  It reports practice drift and independently reads PyPI and npm for the
  project's `uv.lock` and frontend `package.json` pins, including workspace
  member dependencies and peers. For example:

  ```text
  framework: BEHIND django-cfg 2.4.138→2.4.140, @djangocfg 2.1.671→2.1.678: run make update
  ```

  A frontend-only project has no Python comparison; independent widgets keep
  their own version line. A partially visible synchronized npm release is not
  a valid update target. An exact PyPI release can be visible before its
  latest endpoint catches up. Publication remains pending if latest is
  behind the submitted Python tag or a previously verified practice
  receipt; no practice downgrade or duplicate package release. Offline/unavailable registry reads print `SKIPPED`,
  never a false pass or a dependency change. The agent takes the update in its
  own lane before new work. Review the changed paths for the project's installation
  mode and configured skill links with the [Practice update checklist](../skills/practice-update/SKILL.md).
  Framework dependency pins and locks have their own update step.
- **Pages that move:** a release that moves base pages lists every old and new
  path in `moves.tsv`. After `make practice-update`, run `make practice-relink`:
  it rewrites the project's own links and mentions of moved pages (never the
  vendored layers or the generated INDEX), and `practice-check` notes any that
  remain. Review its diff with the update and commit them together.
- **Checked:** `practice.mjs check` fails when the submodule is not on the
  release tag, has local changes, or a copied rule was edited.

For every Practice release, the maintainer [reviews the public repository map](public-repositories.md#review-the-map-on-every-practice-update). Receiving projects use the same guide for linked and copied updates and review the incoming map in full on first installation. They verify any migration they take against their own dependencies.

| Considered | Why not, or what changed |
|---|---|
| A vendored copy (practice 1.x) | Worked, but the practice was a pile of copied files: agents could not see where it came from or which release it was, and every update rewrote them. Replaced by the submodule in 2.0 (owner, 2026-12-01) |
| Git submodule | Chosen in 2.0. Its known weakness, an empty folder in a fresh clone, is covered: the hook initialises it, `status` says `EMPTY`, `check` fails, and the Makefile uses `-include` |
| Live link (symlink or mount) to a central checkout | Breaks in clones, CI and the cloud; changes mid-batch; nothing to check |
| Inside the Python or npm package | Docs hidden in `site-packages`/`node_modules`; a docs change costs a framework release |
| Agents read the repository by URL | Not pinned, fails offline, cannot be checked |

Moving a 1.x project: `git submodule add <repository> @agents`, then
`make practice-update` (the 1.x `Makefile.practice` cannot do it, so run it
once from the submodule, with only that `-f` (adding the project's Makefile would run its old included
targets):
`make -f @agents/workflow/base/custom-template/Makefile.practice practice-update PRACTICE_KIND=<as before>`),
change `include` to `-include`, take the new hook, commit. In a sparse checkout run
`git sparse-checkout add @agents .claude` first, or the submodule cannot be added and the hook file is skipped.
A project on practice 2.0 (`@workflow/practice`): `make practice-update` adds `@agents` and relinks
`@workflow/base`; then `git rm @workflow/practice` removes the old submodule entry, and the hook is taken again.
A project with the 3.0–3.1 hook (`make -s practice-status` in the hook line): replace the line with the one in
`claude-settings.example.json` once; from then on the hook's logic is `session-start.sh` and moves with the tag.

## Base and custom together

A project reads both layers, in the order `@workflow/INDEX.md` gives
(generated by `sync`, linked from the root `CLAUDE.md` or `AGENTS.md`; `check`
fails until it is):

- **Shared** (`@agents/` through `@workflow/base/`, `<kind>/@rules/shared/`) is how every project
  works. It is read-only in the project.
- **Custom** (`@workflow/custom/`, `@rules/custom/`, the design folder) holds
  this project's facts and additions.

Rules for combining them:

1. **Custom adds, it does not copy.** It names the project's values where the
   base leaves them open (the image tool, the dev image, the gates) and links
   the base page instead of restating it.
2. **An override is explicit and dated.** Write the base rule, what the
   project does instead, why, and the owner's decision.
3. **A general improvement goes upstream** by a merge request ("Proposing a
   change" below), not into custom.
4. **On a conflict**, custom wins for the project's own facts. For process,
   the base wins unless an override says otherwise.

## Continuous security and dependency maintenance (mandatory)

Current supported stable releases, not a permanently frozen version number,
are the target. Security maintenance is part of delivery, not a separate
backlog. At session start/resume, check the last verified review in the
existing owning maintenance plan; before an affected release and after a
credible advisory, recheck the relevant dependencies and runtime.

- **Daily:** review new official security advisories and fixed releases for
  the stacks in use. An applicable security fix is priority work; do not
  wait for the weekly pass or an unrelated feature release.
- **At least every seven days:** verify supported release lines and EOL,
  latest stable compatible versions, exact lock and installed versions,
  direct and transitive dependency findings, yanked artifacts, base-image
  digests, runtime interpreters and operating-system maintenance. Include
  Python/Django/DRF, Node/Next.js/React and any other actual project stack,
  not dependencies a project does not use. Use the existing owner review
  and monitoring cycle; no duplicate scheduler, service or task board.
- **Evidence:** use authoritative release notes, security advisories and
  registry metadata, plus the project's established lock/installed
  dependency and image audit tools (for example pip-audit, pnpm audit or
  the appropriate language/image scanner). Read [Django supported releases](https://www.djangoproject.com/download/),
  [Python version status](https://devguide.python.org/versions/),
  [Next.js support policy](https://nextjs.org/support-policy) and upstream
  release/security feeds. For a host, use its distribution/vendor security
  notices and package manager. A current package tag, a static-code scan,
  a lock alone or a successful timer does not prove an installed runtime
  is patched. Keep private package names, credentials, and raw evidence
  out of public reports and unapproved external scanners.
- **Act:** prefer the newest non-yanked, supported stable compatible
  release. Qualify the actual coupled dependency set; a minimum supported
  framework version must not admit incompatible or vulnerable companions.
  Fix applicable security issues first. Use small owned updates, exact
  frozen locks, verified registry artifacts, builds/tests, and compatible
  rollback. Never run blind mass upgrades, force-fix a dependency tree,
  silently suppress findings or bypass existing admission/security gates.
  Incompatible major upgrades or upstream constraints belong in a bounded
  owning plan with evidence and a migration strategy.
- **Record:** observed versions, sources and coverage, advisory IDs and
  applicability, fixed target, actual installed/release/rollback proof,
  owner, unresolved findings and last/next due dates in the existing
  plan or checkpoint. A failed or unavailable check is UNKNOWN, not
  green. Keep no-change results compact; do not create a second updates
  directory or a report for every dependency. The canonical package
  owner qualifies and publishes reusable fixes; consumer owners take
  them in their existing stages.

Host owners also follow [build-host maintenance](../host/build-host.md#security-maintenance-on-the-host)
and the existing [lane and resource lifecycle](../teamwork/lanes.md#lifecycle-and-retirement).
Review resource hygiene at entry/exit, weekly and after large batches;
over-budget worktrees or disk pressure must advance qualified retirement,
never authorize deletion of unique data or rollback resources.

## Taking a release

1. Read the [Python changelog](https://github.com/commandoperator/cmdop-djangocfg/blob/main/CHANGELOG.md)
   and [frontend changelog](https://github.com/commandoperator/cmdop-djangocfg/blob/main/docker-cfg/frontend/CHANGELOG.md).
   When the Practice changes, [review the old and incoming public repository maps for your installation mode](public-repositories.md#review-the-map-on-every-practice-update) and verify any changed repository paths or pins your project uses.
2. `make update` takes the current practice, resolves exact stable versions
   from the public registries, and updates the framework pins and locks only.
   PyPI is authoritative when an older practice manifest names an older Python
   release. The manifest is a release receipt, not a cap on future upgrades.
   `uv lock --refresh-package django-cfg --upgrade-package django-cfg==<version>`
   must resolve exactly that version. An incompatible direct requirement stops
   the update for review; do not silently relax unrelated constraints.
3. The synchronized core moves as one line; independent `@djangocfg/*` widgets
   use their own published versions. Align direct dependencies, dev dependencies,
   peers and optional dependencies, then regenerate the pinned pnpm lock.
   When every framework lock already matches the verified target, leave the
   locks untouched instead of invoking solvers again.
   A mixed, missing or unverified resolution fails; no automatic downgrade on a
   registry rollback. `DJANGOCFG_NPM=keep` is a deliberate project decision.
4. Rebuild and refresh the owned development runtime as described below.
   Verify installed versions inside the application containers against the locks.
   For the Django runtime, verify the actual Django distribution/version as
   well as django-cfg. The currently supported line is Django 6.1.4+ (<6.2);
   reconcile a consumer's obsolete direct version cap before updating.
   Do not maintain a competing version policy or create another environment.
   A running Storybook or Vite dev server keeps its dependency prebundle from
   before the update and goes on serving old package code, which looks like a
   bug in the new release. After replacing a dependency, restart the workbench
   with its generated cache cleared (only that cache, e.g.
   `node_modules/.cache/storybook/`), then check that the served bundle comes
   from the new version before reporting a defect upstream.
5. Gates once on the build host: type-check, tests, stories, `make practice-check`;
   codegen and migrations only where the release notes require them. Review the
   diff and commit the update separately, then use the project's own deployment
   process. One project goes first; the others follow once it is green.

**Offline code generation (OpenAPI client, orval).** Run it in the existing
network-none container with the root and web `node_modules` mounted read-only,
and set both `npm_config_verify_deps_before_run=false` and
`pnpm_config_verify_deps_before_run=false`: pnpm 12 ignores the npm form, starts
an implicit install, clears `node_modules` and hangs. Give the inner generator a
time limit. Keep the generator's type-check and the frozen dependency and
integrity checks; the flags only stop the implicit install.

## Independent package-family updates

Normally `make update` selects the latest eligible versions of both
families. If one first-party family is intentionally held by its owning
plan while the other is independently admitted, use
`make update DJANGOCFG_PY=keep` (retain exact locked Python) or the
existing `make update DJANGOCFG_NPM=keep` (retain npm).
Record the retained family/version and reason in the owning plan.
Keep the real Python/frontend directories and runtime mapping. Do not
pretend a family is absent to avoid its checks.

The keep-Python mode requires one unambiguous existing registry-backed
django-cfg lock record. It does not select a newer PyPI release, run a
Python solver, or rewrite the Python lock. The changed npm family still
undergoes its complete synchronized registry, age and integrity checks.
Both families remain in the plan and post-lock/runtime verification;
the same owned no-cache build, frozen install and installed-version
gates apply. This is not a downgrade, a local-source exemption, a new
deployment or feature approval. Ordinary status still reports latest
versions, including the intentionally held family.

## First-party package publication admission

For the independently published Django-CFG PyPI and synchronized
`@djangocfg/*` npm release families, allow a frozen Integration update
when the **last required exact registry artifact has been published for
at least 5 minutes** and the complete selected family is independently
verified. Check the actual registry timestamps; do not start a new five-minute
timer when an agent sees the release notice. At eligibility, proceed with the
normal update immediately. If indexing or an artifact check is still pending,
record that actual blocker and recheck the existing release, not another
arbitrary sleep. This replaces the earlier ten-minute first-party floor;
it is not permission to shorten a third-party supply-chain
quarantine or an independently required incident/security hold.

The existing updater checks the exact selected version, publication time,
non-yanked Python wheel and source archive SHA-256, every synchronized
core package and selected independent widget's SHA-512 integrity and
artifact reachability before lock mutation. Unknown, missing, future,
changed or partially visible metadata holds; a timestamp alone never
qualifies a release. No source-only version or latest tag alone is enough.
Keep the exact immutable release and registry evidence in the owning plan,
and preserve package-manager integrity/frozen-lock checks on installation.
The published-package gate, first-consumer runtime acceptance and product
deployment approval are three different gates.

An existing package-manager minimum-release-age policy for unrelated
dependencies stays intact. When necessary, an exact first-party
name/version exception to that policy requires the above qualified
registry receipt and reviewed frozen graph, never a wildcard, disabling
integrity, changing registry, or globally lowering age protection.
Source-only work may proceed before eligibility; no dependency activation
or production admission follows from time alone.

A project test that guards this exception (for example an age-exception
policy test) reads the admitted exact versions from the reviewed lock and
its receipt, never from a constant edited by hand for each Core release. A
hand-edited constant fails every new Core and invites widening it to a
pattern. (CMDOP Web, Core 2.1.694, 2026-12-07: the first receiver run
stopped on such a constant.)

## Evidence of adoption, not a version claim

Record one compact receipt in the existing owning plan, not a parallel
spreadsheet or task board. Distinguish these independent states:

| State | Minimum evidence |
|---|---|
| Published | Exact immutable tag, registry artifact identity and CI result |
| Locks aligned | Reviewed source SHA, practice tag and frozen Python/npm lock hashes |
| Image verified | Rebuilt immutable image ID, exact distribution/package readback |
| Runtime verified | Actual selected running containers and mounted dependency tree agree with locks |
| Stage accepted | Existing stage-specific tests, migrations/codegen where required, rollback and observed service behavior |

A release, a lockfile and a baked image do not prove that a running
container uses the same dependencies. In particular, do not advance
the next consumer merely because its predecessor has an image-only
receipt. If the first adopter is blocked, record the exact gate and
retain the rollout hold; do not silently broaden scope or create a
second Integration environment. An optional feature may remain disabled
after the dependency upgrade. For example, database knowledge needs
actual pgvector support, native actor/collection checks and migrations;
a released provider SDK does not authorize spending or importing
customer data. Projects without Django-CFG dependency pins take practice
only, not an irrelevant Docker rebuild.

Check the actual package family's declared and installed versions before
starting new work. An offline read is UNKNOWN/SKIPPED, never green.
If the project has an independently approved incident or security hold beyond the normal first-party publication admission, preserve the held package family and record the reason explicitly. Do not override a
company registry or substitute a different index merely to make a
solver pass; a stale index/cache can be refreshed through the existing
approved registry/toolchain. An incompatible dependency is a blocker,
not permission to loosen pins. Run the no-cache rebuild and frozen
install once per actual update, not repeatedly on every status check.

## Explicit development runtime mapping

A project declares the development target in its custom layer, not in the
shared template. Set `PY_DIR` and `FE_DIR` in its Makefile (empty for an absent
family), the pinned `UV` and `PNPM` commands (including container-based commands on
a build host without those binaries), and
`FRAMEWORK_RUNTIME=@workflow/custom/framework-runtime.json` (the default).
For an existing project, take the new practice once with `make practice-update`
and review the mapping before invoking the new `make update`. The lock step checks the configured
tool commands and the frontend packageManager pin before modifying locks. The latter
re-reads the updated Makefile include before the lock and image steps.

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

## Framework release completion (maintainers)

Before publishing the Practice tag for a Python or npm release, [review the public repository map](public-repositories.md#review-the-map-on-every-practice-update) and record the result in the owning release plan.

The framework's normal PyPI release and npm core release commands on the build
host finish by verifying exact registry versions from the immutable public tag,
then publishing practice and recording its source/public gitlinks. Use the
canonical `make release` / `make npm-release` under the existing release lock
with owner authorization. For a widget-only release with reviewed, committed version changes, use
`make npm-release FRAMEWORK_RELEASE=npm-v<new-version> YES=1`; it tags without
bumping the synchronized core and uses the same finalizer. For an existing
submitted tag, `make framework-release-finish FRAMEWORK_RELEASE=<tag> YES=1`
resumes completion. It reads the tag's
committed manifests and registry, never uploads an already accepted package.
If indexing is pending, resume that command after the exact tagged versions
are visible and the PyPI latest observation is at least the submitted
Python release and every previous verified manifest/receipt. The direct
practice publisher independently rechecks this lower bound, including
npm or practice-only releases. If a registry response regresses, fail
closed without changing a tag, manifest or announcement. Do not bump
again, re-publish, move the tag or invent the latest version from source. The practice
manifest keeps completed framework tag receipts so retrying the same completion
does not create duplicate practice releases. Publication stays in Trusted
Publishing; the public CI job does not acquire private repository credentials.

### Independent package and feature admission

Publish a qualified backward-compatible package slice when its own release gates pass.
Do not hold unrelated Python/npm releases for an unfinished, default-off feature's product
activation. Keep unqualified behavior out of defaults and do not advertise it as a deployed
or accepted consumer contract. Record the exact feature hold in its owning plan. Consumer
adoption still requires the frozen installed artifact and the relevant Integration/RC
security, data and rollback gates. Never substitute a successful package upload for a
product deployment or bypass an applicable safety check to shorten a release.

## Proposing a change

When the framework is the right owner (a bug, a missing prop, a rule, a
workbench script, a lesson), start with [public upstream intake](contributing.md).
Outside the canonical framework development environment use public GitHub
Issues/PRs, regardless of hosting. The steps below apply only to authorized
canonical-source maintainers, within the [lane budget](../teamwork/lanes.md):

1. **Branch the framework source** on the build host (`<project>/<topic>`),
   never the vendored copy or `node_modules`.
2. **Make the change complete:** code, tests, docs and a `CHANGELOG`
   `[Unreleased]` line in the same commit; neutral wording (no product, host,
   path or person).
3. **Open a merge request** with: what the project needed, the change, how it
   was verified, and the project's own check that proves it (a story, a test).
4. **Meanwhile** the project may carry a narrow local workaround in its own code
   or `@rules/custom/`, marked with the merge request link and removed when the
   release lands. Never patch a vendored file: `practice.mjs check` fails.
5. **Maintainers** review, merge and release; the project takes the release
   (above) and deletes its workaround.

Several projects needing the same change share one public issue or canonical
owning plan: comment on it, do not open a duplicate.

## What never happens

- Editing `@workflow/base`, `@rules/shared` or a package in `node_modules`.
- Copying a framework file into the project to change it.
- A project releasing or publishing the framework.
- Waiting for a person to forward files: everything above runs on the build
  host.

## One command

`make practice-status` is read-only and checks both release families.
`make practice-update` takes the practice alone. `make update` takes the current
practice, verifies a published registry snapshot, aligns the locks, rebuilds
and refreshes the explicitly mapped development runtime, then prints the actual
installed versions. Review the diff and run the project's gates once before
committing. No consumer releases the framework itself.
