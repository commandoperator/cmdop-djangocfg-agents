---
title: Plans, journal, and unattended runs
status: current
version: "1.0"
audience: django, frontend, agents, maintainers
last_reviewed: 2026-12-01
---

# Plans, journal, and unattended runs

How long work stays resumable: by the next agent, after a context reset, or by
a scheduled run with nobody watching. Proven in a product workspace over many
batches; the shape is framework-independent. A workbench that implements it
for Storybook is described in the framework's Storybook `WORKBENCH.md`.

## Plans

- `@dev/` is a kanban board on the file system. A project starts it from
  [custom-template/dev](../custom-template/dev/README.md): the board
  (`README.md`), its contract (`CLAUDE.template.md`, installed as `CLAUDE.md`), and the plan and decision templates. Use `make practice-init-templates` at first setup.
- One outcome, one folder: `@dev/{active,planned,blocked,completed}/<outcome>/PLAN.md`,
  plus `decisions/`, `research/` and `_archive/`. Moving the folder is the
  status change (ACTIVE, PLANNED, BLOCKED, DONE, PARKED). Keep at most three
  tracks active. A track that waits only on the owner is BLOCKED, with the
  exact question.
- Before any new lane, follow [multi-agent lanes](lanes.md): one owner/claim, at most three worktrees including primary, record creation/expiry and disposition. A plan is not a reason to make another checkout.
- A plan has a status header (opened, parent plan, what it does not own),
  numbered rows with a status each, an evidence table (date, row, what was
  measured or decided) and a final **Next action**.
- **Next action overrides the order in a prompt.** A prompt says what to work
  on; the plan says where that work stands. When they disagree, the plan wins
  and the disagreement is reported.
- A row is done only with evidence: a command and its result, a screenshot
  reviewed against its reference, or a decision row quoting who decided.
- An owner's decision is quoted in their words with a date; a paraphrase is
  re-read as a new decision by the next agent.

## Delivery metadata and runtime inputs

An authoring plan or reviewed evidence receipt is not automatically
a runtime input. Declare a narrow, versioned list of the registered
stage's delivery metadata paths, verified against the actual app,
Storybook, docs artifact, generated inputs and image recipe. Keep
executable reproductions, live fixtures, public documentation content
and configuration in their owning input contract. If a new runtime or
build reader consumes a former authoring path, re-review the input
graph and reclassify it before selective promotion.

Do not infer runtime irrelevance from a Markdown/JSON extension or
any directory named @dev. For a proved metadata-only change use
the existing stage's [operation matrix](../host/docker-builds.md#choose-the-operation-from-the-changed-inputs).
This is not a release, archive or verification exclusion.

## Journal and workarounds

- One checkpoint per batch: what changed, why, where it stumbled, what was
  skipped and why. Short; it is read before the next batch starts.
- A workaround gets a register row (`UIW-nn`: symptom, cause, the proper fix,
  owner) and a `WORKAROUND(UIW-nn)` tag at every place in the code, so a text
  search lists every open one and closing the row removes them all.
- **Insights are written as they are found**, into the rule, plan or register
  that owns them, in the same change as the code that needed them. A lesson
  that lives only in a chat, a report or an agent's context is lost at the
  next reset.

## Checks and live review

- While someone reviews live (hot reload, preview), check only what was
  touched: one story, one test file. Type-check, the package tests and the full
  suites run once, at the end of the batch (see Agent-ready development).
- A surprising result from a cached or watched tool is confirmed with a fresh
  run before it is reported or acted on.

## Unattended runs

A scheduled run (hourly loop, nightly pass) works with nobody to ask:

- Include the [read-only lane review](lanes.md) in the existing periodic pass; an idle or expired claim is never deletion authority.
- Its prompt names the rows it may take, in order, and what it must never do:
  deploy, release, push, delete, message anyone, change shared configuration.
- It starts from the plan's Next action and the last journal checkpoint, takes
  one row, finishes it with evidence or records why it stopped, and updates
  Next action before it ends.
- A step that needs a person (a decision, a credential, an external action) is
  written down as blocked with the exact question, and the run moves on; it is
  never guessed.
- It leaves the tree clean or its changes committed as its own files only; it
  never commits, reverts or formats another owner's work.
- Its report is short: rows done, rows blocked with their question, checks run
  and skipped.

## Review questions

- Could someone resume this work from the plan and journal alone?
- Does every done row point at evidence?
- Is every workaround in the register and tagged in the code?
- Was each lesson written where the next reader will look, in this change?
