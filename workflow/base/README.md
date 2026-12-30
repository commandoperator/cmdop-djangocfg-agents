# The shared development workflow (base)

The shared development practice for Django-CFG products and independent frontends: work on a build host, story first,
reviewed through a private preview, with plans that let any person or agent
resume. This folder is the **base** every project carries read-only (a git submodule at `@agents`); a project
adds its own **custom** layer beside it. Release: the practice repository
[commandoperator/cmdop-djangocfg-agents](https://github.com/commandoperator/cmdop-djangocfg-agents), with its own
version (`workflow/base/` next to `rules/shared/`, one `manifest.json` that also names the django-cfg release). A copy
inside a django-cfg checkout is the one shipped with that release; the latest is always that repository's `main`.

Start with the [agent brief](start/brief.md). A React project with its own toolchain follows the [standalone frontend guide](start/standalone-frontend.md).

Several projects and agents work on this at once: start with
[working together](teamwork/working-together.md) (who owns what, how work crosses
between projects, where things are written down), the [three-worktree lifecycle](teamwork/lanes.md)
and [public upstream contribution path](upstream/contributing.md).

## The cycle

The cycle is how a session works inside one step; [stages](release/stages.md) is the order of environments a task
passes through from design to production (Story, Integration, Release candidate, Production), one environment per
stage per project.

0. **Current.** The session-start hook calls `session-start.sh` (`make practice-status`; [hooks](teamwork/hooks-and-permissions.md)); on
   `BEHIND`, take `make practice-update` before new work
   ([framework updates](upstream/practice-repository.md#the-practice-its-own-repository-a-submodule-in-each-project)). On shared build hosts, verify [hourly monitoring and outstanding capacity incidents](host/monitoring.md#check-coverage).
1. **Orient.** Check [lane capacity and claims](teamwork/lanes.md), then read the board (`@dev/README.md`) and the plan of the track you
   take: real Git state, who claims which paths, the Next action
   ([plans and journal](teamwork/plans-and-journal.md)). The plan names the row, its
   evidence and the Next action; it beats the order in a prompt.
2. **Story.** Build the page or component as a Storybook story with typed
   fixtures behind host seams; components never fetch ([Storybook first](storybook/README.md)).
3. **Reference beside it.** Compare the story with its approved reference
   (Compare view, Design panel, `pair`); improve the reference, never copy it.
   References come from the [design flow](design/README.md).
4. **Check one story.** While someone reviews live, run only the touched story
   (MCP `test-run`: render, play, axe).
5. **Review through a private preview** of the build host's dev server, never a
   forwarded or public port ([build host and previews](host/build-host.md)).
6. **Integrate.** Connect the same view to the project's data source through its host adapter. Where the project uses a generated client, use its hooks or methods. A fixture-driven app can use its validated local data in the host.
7. **Gates once per batch:** type-check, package tests, the whole story suite,
   on the build host.
8. **Record and return.** Lessons go into the rule or guide that owns them in
   the same change; general work returns upstream
   ([work returns upstream](upstream/work-returns-upstream.md), by a merge request:
   [framework updates](upstream/framework-updates.md)).
   Design guides are kept alive ([design guides](design/guides-upkeep.md)).
9. **Hand off.** Plan rows, evidence and Next action updated; the report in the
   one format ([working rules](teamwork/working-rules.md#reports)); the tree clean or your
   own paths committed.
10. **Release** is the owner's step.

## Base and custom

| Layer | Lives in the project at | Who edits it |
|---|---|---|
| Practice | `@agents/` (git submodule on a release tag); `@workflow/base/` links into it | nobody in the project: it comes from a practice release |
| Shared rules | `<kind>/@rules/shared/` | nobody in the project: copied from the submodule on every update |
| Custom workflow | `@workflow/custom/` | the project: brand, data, hosts, ports, monitors, release steps |
| Custom rules | `<kind>/@rules/custom/` | the project |
| Lock | `@workflow/practice.lock` | `practice.mjs sync` only |

A change the base needs is made upstream and arrives with the next sync; a
local edit inside `base/` or `shared/` fails the gate. How the layers combine: [framework updates](upstream/framework-updates.md#base-and-custom-together);
the project's generated entry page is `@workflow/INDEX.md`. Start a project with
[new project](start/new-project.md); the custom layer starts from
[custom-template](custom-template/README.md); its design folder from
[custom-template/design](custom-template/design/README.md).

## The gate

`node @workflow/base/practice.mjs check` (in the project's gates) fails when
the submodule is not on its release tag or has local changes, a copied rule
differs from the manifest, a file is missing or extra, or the lock and the
index are stale. `make practice-update` moves the submodule and rewrites the
rest; review the diff like any dependency upgrade.

## Map

Pages are grouped by the question a reader has. Companion tools sit in [tools/](#tools), each beside its test;
`practice.mjs`, `session-start.sh` and `manifest.json` stay at the top level for good. Every path that moved
(pages in 3.5.0, tools in 3.6.0) is listed in [moves.tsv](moves.tsv); `make practice-relink` rewrites a project's
links and commands to them.

**[start/](start/brief.md): beginning work or a project**

| Page | What |
|---|---|
| [brief.md](start/brief.md) | Read first: how framework, practice and project fit, and the stance every agent works with |
| [new-project.md](start/new-project.md) | Bootstrap checklist for a new project |
| [chrome-devtools-mcp.md](start/chrome-devtools-mcp.md) | Set up and verify the required browser tool in each development client |
| [standalone-frontend.md](start/standalone-frontend.md) | A React project with its own toolchain |
| [choosing-a-domain.md](start/choosing-a-domain.md) | Generate names, check availability and renewal costs, shortlist |

**[teamwork/](teamwork/working-rules.md): how sessions and agents work together**

| Page | What |
|---|---|
| [working-rules.md](teamwork/working-rules.md) | Every session: which rule wins, commits, statuses, reports, lessons, parallel sessions, research, production review |
| [working-together.md](teamwork/working-together.md) | Owners, how work crosses projects, messages between sessions, versions |
| [lanes.md](teamwork/lanes.md) | Every agent's entry and exit, owners, admission and budget, coordination, claims |
| [lane-lifecycle.md](teamwork/lane-lifecycle.md) | Where lanes live, branch convergence, lifecycle and safe retirement |
| [lane-audit.md](teamwork/lane-audit.md) | The recurring read-only review, the detailed Git doctor, repository boundaries |
| [concurrency.md](teamwork/concurrency.md) | Lock the resource, not the workflow: classes, budgets, per-stage locks, paid calls |
| [plans-and-journal.md](teamwork/plans-and-journal.md) | Plans, the batch journal, workarounds, unattended runs |
| [hooks-and-permissions.md](teamwork/hooks-and-permissions.md) | Which layer a rule must live in so every writer meets it |

**[host/](host/build-host.md): the build host**

| Page | What |
|---|---|
| [build-host.md](host/build-host.md) | All work on the build host: one branch of truth, agents, the dev image, security maintenance; the hub of this folder |
| [previews.md](host/previews.md) | Reviewing through a private preview, and how an agent looks at what is built |
| [heavy-write-window.md](host/heavy-write-window.md) | One heavy-write window for several projects: classes, grants, priority, release |
| [disk-and-docker.md](host/disk-and-docker.md) | Disk, footprint and preflight, Docker cleaned as you go, stopping and retiring safely |
| [docker-builds.md](host/docker-builds.md) | Portable ownership and operation matrix; source-to-installed-to-serving proof, credential gate, hotfix path |
| [monitoring.md](host/monitoring.md) | Hourly coverage, immediate storage recovery, build windows and incident routing |
| [local-origins.md](host/local-origins.md) | One fixed `http://127.0.0.1:<port>` origin per app: bind, scripts, port registry, origin-bound tokens |

**[release/](release/stages.md): the way to production**

| Page | What |
|---|---|
| [stages.md](release/stages.md) | Hub: one environment per stage per project, owners, roadmap, release checklist, promotion by commit, labs and kept builds |
| [data-safety.md](release/data-safety.md) | Backups versus the release dump, MANIFEST, restore drills, large data, retention |
| [site-replacement.md](release/site-replacement.md) | Replacing a live site: the candidate at `new.<domain>`, cutover, search steps |
| [switch-without-a-gap.md](release/switch-without-a-gap.md) | Replacing a web container behind Traefik so that no visitor gets a 404 |
| [performance.md](release/performance.md) | Fast pages: cache and cheaper queries before hardware, and the speed gate |
| [page-weight.md](release/page-weight.md) | Light pages: which scripts a page loads, what brings them in, and the proof that the look stayed |
| [seo.md](release/seo.md) | SEO gate before and after a public release, and its upkeep |
| [ai-agent-policy.md](release/ai-agent-policy.md) | Telling AI agents a site is off-limits, and what each signal does and does not do |

**[storybook/](storybook/README.md) and [design/](design/README.md): building the interface**

| Page | What |
|---|---|
| [storybook/README.md](storybook/README.md) | Story-first development; the workbench runbook (the scripts beside it) |
| [storybook/structure.md](storybook/structure.md) | Sections and pages: roots, grouping by the user's job, stable IDs, review links |
| [storybook/live-first.md](storybook/live-first.md) | Mandatory HMR, source-bound live reviews, rare frozen interactive exception and dependency-image receiving |
| [design/README.md](design/README.md) | The design flow: discover, explore, distill, wireframes L1–L4, references, reviews, hand-off to stories |
| [design/guides-upkeep.md](design/guides-upkeep.md) | Keeping a project's design guides alive |

**[upstream/](upstream/framework-updates.md): the framework, packages and public repositories**

| Page | What |
|---|---|
| [framework-updates.md](upstream/framework-updates.md) | Sources of truth; taking a release; evidence of adoption; proposing a change |
| [practice-repository.md](upstream/practice-repository.md) | The practice in its own repository, a submodule in each project |
| [security-and-dependencies.md](upstream/security-and-dependencies.md) | Continuous security and dependency maintenance, package families, publication admission |
| [development-runtime.md](upstream/development-runtime.md) | Development runtime mapping after an update, installed drift, stopped stages |
| [work-returns-upstream.md](upstream/work-returns-upstream.md) | Closing a batch whose result another product could use |
| [contributing.md](upstream/contributing.md) | Public Issues/PRs for Python/npm improvements from outside |
| [publishing-packages.md](upstream/publishing-packages.md) | A project's own npm and PyPI packages: Trusted Publishing, a release is a tag |
| [public-repositories.md](upstream/public-repositories.md) | Owners, public mirrors, Docker and SDK pins, receiving a starter, verifying rollback |

**[integrations/](integrations/notion-crm.md): outside services**

| Page | What |
|---|---|
| [notion-crm.md](integrations/notion-crm.md) | Leads into a Notion CRM database, from credentials to monitoring |
| [service-usage-alerts.md](integrations/service-usage-alerts.md) | Provider quota and cost evidence, owner acknowledgement, safe actions |
| [lead-with-its-visit.md](integrations/lead-with-its-visit.md) | A lead brings where the person is, how they came and what they saw: the order, the proof |
| [google-sign-in.md](integrations/google-sign-in.md) | Google sign-in and One Tap: the order, the proof, and why no prompt comes |

<a id="tools"></a>**tools/: companions run by the Makefile or the host** (read-only unless named otherwise)

| Tool | What | Page |
|---|---|---|
| `framework.mjs` | framework versions: status, update, finish, read-only source-bound release freshness | [framework-updates.md](upstream/framework-updates.md) |
| `framework-images.py` | development images and runtime check after a framework update | [framework-updates.md](upstream/framework-updates.md) |
| `lane-audit.py` | worktree budget, admission, doctor | [lanes.md](teamwork/lanes.md) |
| `host-footprint.py` | host footprint and retention classes; `kept`: kept copies without a live review date | [build-host.md](host/build-host.md), [disk-and-docker.md](host/disk-and-docker.md#every-kept-copy-has-a-review-date) |
| `host-window.py` | the shared heavy-write window: classes, admission, floor, priority, retire | [build-host.md](host/heavy-write-window.md#shared-build-host-one-heavy-write-window) |
| `credential-gate.py` | fails when an image carries credential files or values | [docker-builds.md](host/docker-builds.md#build-context-and-secrets) |
| `keep-pull.py` | `git pull` that keeps the host-only files in `checkout.keep` (writes the checkout) | [docker-builds.md](host/docker-builds.md#build-context-and-secrets) |
| `tls-version-floor.py` | strict stable runtime release comparator and reviewed immutable TLS qualification reuse check | [security-and-dependencies.md](upstream/security-and-dependencies.md#linked-tls-release-floors-before-expensive-receiving) |
| `stack-versions.py` | read-only fleet report: Python dependency versions each running container uses vs its project lock vs the version baseline; flags below-baseline, lock-mismatch, bad pairs, containers without a project | [working-with-the-framework.md](https://github.com/commandoperator/cmdop-djangocfg-agents/blob/main/rules/shared/django/djangocfg/working-with-the-framework.md) |
| `page-weight.py`, `same-look.mjs`, `side-effects.mjs` | what a page's scripts weigh and what brings them in; a new build beside the live site; packages that do not say `sideEffects` | [page-weight.md](release/page-weight.md) |
| `egress-proxy.py` | allow-list egress for Stage 2 and later | [stages.md](release/stages.md#rules) |

**Also here:** [skills/](skills/README.md) (playbooks), [custom-template/](custom-template/README.md) (what a
project's own layer holds), `githooks/`.
