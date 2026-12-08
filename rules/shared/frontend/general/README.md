---
title: General Frontend Standard — index
status: current
version: "1.0"
audience: product, design, frontend, agents
last_reviewed: 2026-12-06
---

# `general/` — the shared standard

Rules that hold in **every** frontend of this organisation, whatever the
framework. They are copied byte-for-byte between repositories, so a page here
must survive being read in a codebase that shares none of your dependencies.

Django-CFG maintains this standard and publishes the shared copy in
[Practice](https://github.com/commandoperator/cmdop-djangocfg-agents).
Subscribed projects pin a release in `@agents` and record it in
`@workflow/practice.lock`. Run `make practice-update` to update the pinned
release and the projected `@rules/shared` directory. Run
`make practice-check` to verify the tag, lock, generated index and shared
files. A [standalone React or Next.js project](https://github.com/commandoperator/cmdop-djangocfg-agents/blob/main/workflow/base/start/standalone-frontend.md)
can use this profile with its own package manager and backend. Its pinned setup guide
is `@workflow/base/start/standalone-frontend.md` at the project root. Start with the general
task table below. The sibling [Django-CFG catalogue](../djangocfg/README.md) applies
when choosing or using those packages. Keep project-specific rules in the local
`custom/` directory beside the projected `shared/`, and workflows in `@workflow/custom/`.

## Read by task

| Work | Page |
|---|---|
| **Any task, before starting** | [Working agreement](working-agreement.md) |
| A product or architecture decision | [Google and Apple principles](google-apple-product-principles.md) |
| Any feature or UX change | [Product UX](product-ux.md) |
| Planning a new feature end to end | [Feature workflow](feature-workflow.md) |
| Package and layer boundaries, one-owner questions | [Architecture and ownership](architecture-and-ownership.md) |
| Which folder, what name, when to split, barrels, dead code | [Code organization and naming](code-organization-and-naming.md) |
| Where a value lives, caches, live data, mutations | [State and data](state-and-data.md) |
| Telling one layer that something happened | [Events and notifications](events-and-notifications.md) |
| Adding an internal URL or a link | [Declarative routes and links](declarative-routes.md) |
| Routes, shell, master/detail, responsive | [Navigation and layout](navigation-layout-and-responsive.md) |
| Choosing or admitting a shared component | [Design system and reuse](design-system.md) |
| Forms, dialogs, component contracts | [Components and interactions](components-and-interactions.md) |
| Tokens, themes, programmatic colors | [Tokens, themes, and styles](tokens-themes-and-styles.md) |
| A class list that no longer reads, or a stylesheet to split | [Stylesheets and class lists](stylesheets-and-class-lists.md) |
| Copy, accessibility, locale, time formats; translating record content from an API | [Accessibility, content, and i18n](accessibility-content-and-i18n.md) |
| Shipping several languages: locale tiers, one message resolver, the structure / value / rendered gates, design faults that leak English | [Localisation](localisation.md) |
| A public page found and kept in search and AI search: URL contract, status codes, structured data, locales, catalogues and facets, sitemaps, robots and AI tiers, staging, speed, analytics, protection | [SEO and indexing](seo-and-indexing.md) |
| Types, `any`, boundaries, narrowing | [Typing and type safety](typing-and-type-safety.md) |
| Scenarios, interaction contracts, evidence | [Executable UI specifications](executable-ui-specifications.md) |
| Verifying a change, definition of done | [Delivery and verification](delivery-and-verification.md) |
| Comments and doc comments | [Comments and code narration](comments-and-code-narration.md) |
| Agent instructions, skills, delegation | [Agent-ready development](agent-ready-development.md) |
| Plans, the batch journal, workarounds, scheduled runs with nobody watching | Moved to the workflow base: `@workflow/base/teamwork/plans-and-journal.md` |
| Closing a batch that produced something another product could use | Moved to the workflow base: `@workflow/base/upstream/work-returns-upstream.md` |
| Using the Django-CFG reference workbench (dev container, MCP, story tests, reference beside the story) | [`apps/storybook/WORKBENCH.md`](https://github.com/commandoperator/cmdop-djangocfg/blob/main/docker-cfg/frontend/apps/storybook/WORKBENCH.md) in the framework frontend |

Read the **whole page**, not a match inside it. A search returns the lines that
agree with the phrasing you already had in mind and hides the clause that would
have changed what you did.

## What belongs here, and what does not

A page qualifies only if it stays true in a repository with a different
framework, different packages, and a different backend.

**Belongs:** the decision order, what a comment must carry, the accessibility
baseline, how to choose between a dialog and a route, what makes copy
actionable, how state is classified by how it arrives.

**Does not belong**, and is the recurring failure mode:

- A package, alias, or import path. `@acme/ui-core` means nothing next door.
- A command. `make ship`, `pnpm check:jsx-boundary`, the name of a gate script.
- A framework assumption. Server components, `go:embed`, a store library, a
  workbench that one repository has and another does not.
- A worked example built on a domain the other repository has never heard of.

Where a rule is universal but its *enforcement* is local, state the rule here
and let the repository profile in `custom/` name the command. "A gate SHOULD
enforce this" is portable; "`pnpm check:x` enforces this" is not.

**The test before adding a line:** would this sentence be *false* — not merely
irrelevant — in the sibling repository? If yes, it belongs in `custom/`.

## Why this directory exists

These pages previously lived twice, once per repository, with no link between
the copies. They drifted for two months in both directions: the same page ran
127 lines in one tree and 89 in the other, and neither was a subset of the
other. Worse, whole pages described a codebase that was not the one containing
them — a routing page whose worked example was a property-search product, a
specifications page devoted to a test runner the repository did not have.

A rule that describes the wrong codebase is not merely stale. It is followed,
and it produces code shaped for a system that does not exist.
