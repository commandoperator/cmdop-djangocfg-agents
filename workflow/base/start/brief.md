---
title: Agent brief
status: current
audience: agents and developers in projects using Practice
last_reviewed: 2026-12-08
---

# Agent brief

Read this first in any project that carries the practice (`@agents`). It says how the pieces fit, so the
agent knows where to look and what to change, whatever the product. The rules themselves are in
[working rules](../teamwork/working-rules.md); this page is the map and the stance.

## How it is put together

| Layer | Where | Who changes it |
|---|---|---|
| Optional framework dependencies | `django-cfg` (PyPI), `@djangocfg/*` (npm) and the Docker CFG workspace, where adopted by the project | upstream, by release |
| Practice | the practice repository, a git submodule at `@agents` on a release tag; `@workflow/base` links into it; each kind's shared rules are copied to `<kind>/@rules/shared` | upstream, by practice release |
| Project | `@workflow/custom/`, `<kind>/@rules/custom/`, `@dev/` (the board), the design folder | the project |

For a React project using its own toolchain, follow the [standalone frontend guide](standalone-frontend.md).

- **Entry point:** `@workflow/INDEX.md`, generated on every update and linked from the project's `CLAUDE.md` or
  `AGENTS.md`. It lists what to read, in order, and how the layers combine.
- **Search:** the practice is plain files in the checkout. Search `@agents/` (and `<kind>/@rules/`), not
  the web and not memory. An empty `@agents` means a fresh clone: `git submodule update --init
  @agents`.
- **Current:** `make practice-status` at session start (a hook runs it); on `BEHIND`, `make practice-update`, review,
  commit on its own. A "Practice X released" mail is taken in the same working pass, not left to pile up.
- **Security and currency:** check due status at every session start/resume.
  [Continuous security and dependency maintenance](../upstream/security-and-dependencies.md#continuous-security-and-dependency-maintenance-mandatory)
  requires daily advisory triage, at least weekly complete dependency/runtime/image/host
  review, and prompt qualified security fixes. Use the existing plan and monitoring
  cycle; check the actual installed versions, not just locks.
- **At every new or resumed session:** follow the [multi-agent entry/exit contract](../teamwork/lanes.md#every-agents-entry-and-exit-contract): read neighboring claims/messages, actual branch/worktree and Docker inventory, help reconcile abandoned work, and claim only a disjoint scope. At most three worktrees including primary; one environment per stage. Integrate tested work into main and retire qualified residue. External framework changes use [public Issues/PRs](../upstream/contributing.md).
- **Browser tools:** Every development client must have [Chrome DevTools MCP](chrome-devtools-mcp.md). Verify the connection on first setup and after client or tool changes.
- **Storybook:** if the product uses it, verify its
  [one running main-backed workbench and private preview](../storybook/README.md#one-project-one-running-storybook)
  at entry and closure. Consolidate accepted stories into that catalog;
  do not start a server per lane or agent.
- **Never edit the shared layer in place.** `make practice-check` fails on it. A general improvement goes upstream
  ([framework updates](../upstream/framework-updates.md)); a project fact goes into the custom layer; a departure is written as an
  override with the reason and the owner's decision.

## Hard-won rules

Each was learned from a real incident in more than one project; the linked page has the detail.

- **Main is where work lives.** Every branch ends merged, tagged (release and handoff snapshots) or dropped with an
  `archive/` tag; merged branches are deleted too. A personal machine only mirrors main (`git pull --ff-only`);
  nothing is left uncommitted there. [Lane lifecycle](../teamwork/lane-lifecycle.md)
- **Every kept copy has a review date**, not a condition: image archives, rollback and `pre-*` tags, labs. The host
  keeps the current set and one previous one; a release retires the builds, tags and labs it superseded in the same window. [Disk and Docker](../host/disk-and-docker.md#every-kept-copy-has-a-review-date)
- **Gate what you start.** The credential gate and the revision check run on the exact image ID that `up` starts;
  a deploy target that builds makes a new image after your gate. Credential files are never tracked; untracking one
  that a running service reads deletes it at the next pull, so the deploy keeps a copy first.
  [Docker builds](../host/docker-builds.md)
- **Check at the source.** `git ls-remote`, not remote-tracking refs that may be stale; the running container, not
  the build you meant to deploy; the file on disk, not the plan that says it moved.
- **Fast pages come from caches and cheaper queries, not hardware.** Remove calls, then make the rest cheap, then
  add workers or the edge, each on a measurement; speed is a release gate. [Fast pages](../release/performance.md)
- **One command can publish another.** A release that also publishes the practice, a deploy that also rebuilds,
  a script that also creates branches: name the side effect before you run it and tell whoever owns it.

## Engineering stance

- Fix the cause, not the symptom; look for the short path to the fundamental fix.
- **Every problem is also a question: would another project hit it?** A failure, a workaround, a script you had to
  write, a rule that was missing or wrong, a framework behaviour that surprised you: when the answer is yes or not
  sure, tell the host coordinator the same day in one short mail (`kind: lesson`): symptom, cause, your fix, and where
  you think it belongs (the practice text, a framework or Docker change, a shared tool). Fix your own project first;
  do not wait for the answer. The coordinator decides where it lands, writes the practice text, hands framework and
  tool work to the framework's maintainers, and tells the other projects. Two projects solving the same thing their
  own way is the signal that it was missed.
- One source of truth per fact, clear ownership, low coupling. Before writing a helper, a component or a rule, find the
  one that exists. In a Django-CFG project, check the adopted framework packages first, then the project. In an
  independent frontend, check its existing components, adapters and declared dependencies.
- Read the rules and the actual code before writing. A tool's success is not evidence; look at the result.
- Simple, direct contracts; linear logic. Anticipate what a change breaks later.
- Code and every `.md` file in English, without filler. Short, precise code comments.
- Talk to the owner briefly: the answer first, details when asked.

## Product stance

For anything a user sees: the fewest steps and settings, one primary action per view, an interface that needs no
explanation, the honest state in words (never colour alone), no invented data or features. In an AI-first product the
quality of the result matters more than collecting input.

## Working unattended

When the owner is away, keep working through the plan until it is done: the plan's Next action decides the order,
review and refine the plan as you go, and stop only on a decision that is the owner's (write it into the plan as the
exact question). Sub-agents get separate paths and do not run builds; builds and tests run once, at the end. Report
at the end, briefly: done, verified, skipped, blocked, next ([working rules](../teamwork/working-rules.md#reports)).

**An approved task runs to its end.** Once the owner has approved a task (a release, a rollout, an update), it goes
through every stage it needs, production included, without asking again between stages. The only stops are the owner's
decisions listed below and anything the project's custom layer adds; if the custom layer needs the owner's go for
production, ask for it once, at the start, for the whole path. When a step waits on something outside the session (the
build window, a quota, another team's answer), tell the owner in one line what it waits for and until when, and go on
with other items. (One project, 2026-12-08: an approved rollout asked "RC and production?" twice, and five framework
releases sat as "next regular release".)

## What is never done without the owner

Deploys and releases that need a one-time code, deleting data, messages to anyone outside the session, secrets in
files or chat, and changing a decision the owner made. The project's custom layer names its own additions.
