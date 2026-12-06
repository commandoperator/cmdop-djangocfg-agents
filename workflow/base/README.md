# The shared development workflow (base)

The shared development practice for Django-CFG products and independent frontends: work on a build host, story first,
reviewed through a private preview, with plans that let any person or agent
resume. This folder is the **base** every project carries read-only (a git submodule at `@agents`); a project
adds its own **custom** layer beside it. Release: the practice repository
[commandoperator/cmdop-djangocfg-agents](https://github.com/commandoperator/cmdop-djangocfg-agents), with its own
version (`workflow/base/` next to `rules/shared/`, one `manifest.json` that also names the django-cfg release). A copy
inside a django-cfg checkout is the one shipped with that release; the latest is always that repository's `main`.

Start with the [agent brief](brief.md). A React project with its own toolchain follows the [standalone frontend guide](standalone-frontend.md).

Several projects and agents work on this at once: start with
[working together](working-together.md) (who owns what, how work crosses
between projects, where things are written down), the [three-worktree lifecycle](multi-agent-lanes.md)
and [public upstream contribution path](contributing-upstream.md).

## The cycle

The cycle is how a session works inside one step; [stages](stages.md) is the order of environments a task
passes through from design to production (Story, Integration, Release candidate, Production), one environment per
stage per project.

0. **Current.** The session-start hook calls `session-start.sh` (`make practice-status`; [hooks](hooks.md)); on
   `BEHIND`, take `make practice-update` before new work
   ([framework updates](framework-updates.md#the-practice-its-own-repository-a-submodule-in-each-project)). On shared build hosts, verify [hourly monitoring and outstanding capacity incidents](monitoring/README.md#check-coverage).
1. **Orient.** Check [lane capacity and claims](multi-agent-lanes.md), then read the board (`@dev/README.md`) and the plan of the track you
   take: real Git state, who claims which paths, the Next action
   ([plans and journal](plans-and-journal.md)). The plan names the row, its
   evidence and the Next action; it beats the order in a prompt.
2. **Story.** Build the page or component as a Storybook story with typed
   fixtures behind host seams; components never fetch ([Storybook first](storybook-first.md)).
3. **Reference beside it.** Compare the story with its approved reference
   (Compare view, Design panel, `pair`); improve the reference, never copy it.
   References come from the [design flow](design/README.md).
4. **Check one story.** While someone reviews live, run only the touched story
   (MCP `test-run`: render, play, axe).
5. **Review through a private preview** of the build host's dev server, never a
   forwarded or public port ([build host and previews](build-host.md)).
6. **Integrate.** Connect the same view to the project's data source through its host adapter. Where the project uses a generated client, use its hooks or methods. A fixture-driven app can use its validated local data in the host.
7. **Gates once per batch:** type-check, package tests, the whole story suite,
   on the build host.
8. **Record and return.** Lessons go into the rule or guide that owns them in
   the same change; general work returns upstream
   ([work returns upstream](work-returns-upstream.md), by a merge request:
   [framework updates](framework-updates.md)).
   Design guides are kept alive ([design guides](design-guides.md)).
9. **Hand off.** Plan rows, evidence and Next action updated; the report in the
   one format ([working rules](working-rules.md#reports)); the tree clean or your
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
local edit inside `base/` or `shared/` fails the gate. How the layers combine: [framework updates](framework-updates.md#base-and-custom-together);
the project's generated entry page is `@workflow/INDEX.md`. Start a project with
[new project](new-project.md); the custom layer starts from
[custom-template](custom-template/README.md); its design folder from
[custom-template/design](custom-template/design/README.md).

## The gate

`node @workflow/base/practice.mjs check` (in the project's gates) fails when
the submodule is not on its release tag or has local changes, a copied rule
differs from the manifest, a file is missing or extra, or the lock and the
index are stale. `make practice-update` moves the submodule and rewrites the
rest; review the diff like any dependency upgrade.

## Pages

| Page | What |
|---|---|
| [working-rules.md](working-rules.md) | How every session works: which rule wins, commits, statuses, reports, lessons, parallel sessions, research, production review |
| [external-service-usage-alerts.md](external-service-usage-alerts.md) | Optional provider quota/cost evidence, owner acknowledgement and safe action boundary |
| [multi-agent-lanes.md](multi-agent-lanes.md) | Three-worktree budget, linked lanes, read-only recurring audit, safe retirement, internal coordination |
| [CMDOP public repositories](cmdop-public-repositories.md) | Owners, public mirrors, Docker and SDK source pins, receiving a Next.js starter and verifying rollback |
| [contributing-upstream.md](contributing-upstream.md) | Public Issues/PRs for Python/npm improvements from any external development environment |
| [working-together.md](working-together.md) | Read first: owners, how work crosses projects, messages between sessions, versions |
| [stages.md](stages.md) | Hub of the way to production. The line from design to production: one environment per stage per project, who owns what, roadmap, release checklist, promotion by commit, labs and kept builds |
| [ai-agent-policy.md](ai-agent-policy.md) | Telling AI agents a site is off-limits: when to turn `ai_agents` on, what robots.txt, headers, TDMRep, the visible notice and the optional refusal do and do not do, the owner's terms clause, checks from outside |
| [seo.md](seo.md) | SEO release gate and upkeep: registration, the gate before and after a public release, daily / weekly / monthly checks, what to do when Search Console writes |
| [site-replacement.md](site-replacement.md) | Replacing a live site: the release candidate first at `new.<domain>` (production build, isolated data, Traefik labels only, noindex at the edge by hostname), cutover and search steps |
| [data-safety.md](data-safety.md) | Data before a release: host backup versus the release dump, MANIFEST with object counts, restore proof, the data way back, retention of dumps |
| [Host monitoring](monitoring/README.md) | Hourly coverage, immediate storage recovery, build windows and incident routing |
| [build-host.md](build-host.md) | All work on the build host; private previews; read-only host footprint and per-device capacity; Docker cleaned as you go |
| [storybook-first.md](storybook-first.md) | Story-first development; the workbench runbook |
| [storybook-structure.md](storybook-structure.md) | Storybook sections and pages: roots in order, grouping by the user's job, groups of at most about 20, moving stories with stable IDs, review links |
| [design/](design/README.md) | The design flow: discover, explore, distill, wireframes L1–L4, references, reviews, hand-off to stories |
| [design-guides.md](design-guides.md) | Keeping design guides alive |
| [plans-and-journal.md](plans-and-journal.md) | Plans, the batch journal, workarounds, unattended runs |
| [work-returns-upstream.md](work-returns-upstream.md) | Closing a batch whose result another product could use |
| [framework-updates.md](framework-updates.md) | Sources of truth; taking a release; proposing a change by merge request |
| [new-project.md](new-project.md) | Bootstrap checklist |
| [Choosing a domain name](domain-search.md) | Generate names, check availability and renewal costs, and shortlist a favorite |
| [notion.md](notion.md) | Leads into a Notion CRM database: integration and permissions, credentials per stage, schema, brands, backend config, the form through the project API, outbox delivery, canary versus a real write, monitoring, checklist |
| [custom-template/](custom-template/README.md) | What a project's custom layer holds |
