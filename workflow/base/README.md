# The shared development workflow (base)

How products built on Django-CFG are developed: on a build host, story first,
reviewed through a private preview, with plans that let any person or agent
resume. This folder is the **base** every project vendors read-only; a project
adds its own **custom** layer beside it. Release: the practice repository
[commandoperator/cmdop-djangocfg-assets](https://github.com/commandoperator/cmdop-djangocfg-assets), with its own
version (`workflow/base/` next to `rules/shared/`, one `manifest.json` that also names the django-cfg release). A copy
inside a django-cfg checkout is the one shipped with that release; the latest is always that repository's `main`.

Several projects and agents work on this at once: start with
[working together](working-together.md) (who owns what, how work crosses
between projects, where things are written down).

## The cycle

0. **Current.** The session-start hook runs `make practice-status`; on
   `BEHIND`, take `make practice-update` before new work
   ([framework updates](framework-updates.md#the-practice-its-own-repository-a-pinned-copy-in-each-project)).
1. **Orient.** Read the board (`@dev/README.md`) and the plan of the track you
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
6. **Integrate.** The live host swaps fixtures for the generated hooks; the
   component does not change.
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
| Base workflow | `@workflow/base/` | nobody in the project: it is vendored from a Django-CFG release |
| Shared rules | `@rules/shared/` | nobody in the project: vendored with the base |
| Custom workflow | `@workflow/custom/` | the project: brand, data, hosts, ports, monitors, release steps |
| Custom rules | `@rules/custom/` | the project |
| Lock | `@workflow/practice.lock` | `practice.mjs sync` only |

A change the base needs is made upstream and arrives with the next sync; a
local edit inside `base/` or `shared/` fails the gate. How the layers combine: [framework updates](framework-updates.md#base-and-custom-together);
the project's generated entry page is `@workflow/INDEX.md`. Start a project with
[new project](new-project.md); the custom layer starts from
[custom-template](custom-template/README.md); its design folder from
[custom-template/design](custom-template/design/README.md).

## The gate

`node @workflow/base/practice.mjs check` (in the project's gates) fails when a
vendored file differs from the manifest, a file is missing or extra, or the
lock does not match the vendored version. `sync` vendors a newer snapshot and
rewrites the lock; review the diff like any dependency upgrade.

## Pages

| Page | What |
|---|---|
| [working-rules.md](working-rules.md) | How every session works: which rule wins, commits, statuses, reports, lessons, parallel sessions, research, production review |
| [working-together.md](working-together.md) | Read first: owners, how work crosses projects, messages between sessions, versions |
| [build-host.md](build-host.md) | All work on the build host; private previews; agents through machine tools |
| [storybook-first.md](storybook-first.md) | Story-first development; the workbench runbook |
| [design/](design/README.md) | The design flow: discover, explore, distill, wireframes L1–L4, references, reviews, hand-off to stories |
| [design-guides.md](design-guides.md) | Keeping design guides alive |
| [plans-and-journal.md](plans-and-journal.md) | Plans, the batch journal, workarounds, unattended runs |
| [work-returns-upstream.md](work-returns-upstream.md) | Closing a batch whose result another product could use |
| [framework-updates.md](framework-updates.md) | Sources of truth; taking a release; proposing a change by merge request |
| [new-project.md](new-project.md) | Bootstrap checklist |
| [custom-template/](custom-template/README.md) | What a project's custom layer holds |
