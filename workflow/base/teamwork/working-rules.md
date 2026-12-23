---
title: Working rules
status: current
version: "1.0"
audience: agents, developers, maintainers
last_reviewed: 2026-12-23
---

# Working rules

How every session works, whatever the task. The cycle ([README](../README.md))
says what to do in order; this page says how to do each part well. A project
adds its own facts in `@workflow/custom/` and never restates these rules there.

## Which rule wins

1. The owner's explicit decision, quoted and dated.
2. The project's custom layer, for the project's own facts and for an override
   it writes out explicitly ([framework updates](../upstream/framework-updates.md#base-and-custom-together)).
3. This base.

Rule strength: **MUST** is a gate and the work stops if it fails. **SHOULD**
is the default; a departure is written down with the reason. **MAY** is
optional. A conflict nobody has decided goes to the owner as one question with
a recommendation. It is never settled by improvising.

## What the owner has closed

- **GDPR, cookie banners and consent** are the owner's to raise (2026-12-23). Start no work, question, proposal or
  hold because of them; when the owner asks, do it. Unchanged: private data stays private (access rights, secrets, no
  customer data to outsiders), a page never says something untrue about what the site does, and whoever unsubscribed or
  asked not to be contacted is left alone.

## Mindset

- Fix the cause, not the symptom. Look for the short path to a fundamental
  fix.
- Keep one source of truth per fact, with clear ownership.
- Read the rules and the actual code before writing.
- The answer comes first; details only when asked.
- For anything a user sees: the fewest steps, one primary action per view,
  the honest state shown in words (never colour alone), no invented data or
  features.

## Choosing the next batch

Pick from current evidence, not from the last numbered substep:

| Priority | What |
|---|---|
| P0 | Outage, data loss, a security hole, unbounded spend |
| P1 | A broken core journey or revenue path |
| P2 | Systemic prevention: a gate, a monitor, a rule that stops a class of bugs |
| P3 | Polish |

Work comes in through one intake (the board, fed by bug reports and the
owner). Do not start a second backlog in a chat or a note.

## Changes to production

- A production change is reported as **applied, acceptance pending** until
  its acceptance check passes. It is not DONE before that.
- Every batch is bounded and reversible: a manifest of what it touches, a
  rollback, and a receipt of what was applied.
- Never reapply a change that is already committed. After an interruption,
  read the receipt first.

## Commits

- Commit only your own paths: `git add <paths>`, never `git add -A`. Check
  `git diff --cached --stat` before every commit.
- The owner or another session may commit while you work, so check `HEAD`
  before you commit, and never revert or reformat someone else's work.
- Never `git stash` in a shared checkout: the stash belongs to nobody.
- One coherent change per commit, with its docs, its test and its changelog
  line.
- A contract change (API schema, MCP tool, SDK surface) carries its regenerated
  clients, SDK snapshot and fixtures in the same commit.
- MCP tool descriptions are a budget shared by every tool a client loads
  (about 200 characters each, about 8 k together): a new tool means shorter
  text, never a higher limit.

## Statuses that are never mixed

A change is **implemented**, **tested**, **integrated**, **pushed**,
**published** or **deployed**. Each word claims exactly that much. A gate that
did not run is reported as not run, never as green. "Done" means the plan's
acceptance is met with evidence.

## Reports

Every report, handoff or checkpoint has the same parts, in this order:

1. **Done.** What changed, with commits and paths.
2. **Verified.** The commands run and what they showed.
3. **Skipped.** What was not checked, and why.
4. **Blocked.** The exact question, and who answers it.
5. **Next.** The one next action, also written into the plan.

A checkpoint also records the branch and SHA, and whether the tree is clean.
A dirty tree is not a handoff. A command that timed out has an unknown
result: say so. Never retry it blindly.

## Lessons and keeping the rules small

- A lesson goes into the rule, plan or register that owns it, in the same
  change. A lesson that lives only in a chat is lost.
- Before adding a rule, challenge it:
  1. Is there evidence?
  2. Does an existing page already own it?
  3. Is there a simpler option?
  4. What is the smallest reversible change?
  5. How will it be verified?

  A rule that fails this is not added.
- Review the workflow itself about weekly, at a natural break:
  - Which rule nobody followed?
  - Which page contradicts another?
  - What did a session have to rediscover?

  Fix the owning page, and archive what is proven obsolete, with the reason.
  Do not archive by age.

## Parallel sessions

- One session integrates: it owns the main checkout, shared dependencies,
  migrations and releases. Other sessions work on branches or worktrees.
- Before writing, a session claims its paths in the plan or board. Two
  writers never touch the same files.
- A worker hands back its branch, SHA, the paths it touched and the gates it
  ran. The integrator reviews before merging.
- A session that looks stale is asked, never taken over silently.
- Two sessions are kept apart by the paths they claim, never by the project: a session does not
  wait because another one is working. Locks, budgets and paid calls: [concurrency](concurrency.md).

## Research and experiments

- Research before building. Prefer, in this order: no change, an existing
  tool, a maintained library, custom code.
- Write an experiment down before running it: the hypothesis, what would
  falsify it, the result (pass, fail or inconclusive) and what changes because
  of it. Keep it in `@dev/research/` with its date.
- A measurement means something only on the real population after the real
  change. One read of one row is an example, not a measurement.

## Production and monitoring

Production review is a duty, not an emergency step:

- Read the production logs daily, after every deploy and after every
  incident.
- Group errors by signature and fix the cause in the owning project.
- Silence is not proof of health: check that the monitor itself ran.
- Hosts, cadence and monitors are named in the project's custom layer.
