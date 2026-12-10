---
title: Multi-agent worktree lifecycle
status: current
version: "1.10"
audience: agents, developers, maintainers
last_reviewed: 2026-12-05
---

# Multi-agent worktree lifecycle

One outcome, one owning plan, one writer claim. Use the canonical repository's
Git object database; a new agent session does not need a new full clone.
## Every agent's entry and exit contract

Parallel agents are teammates of the same project, not owners of competing
copies of it. The following is required on every new or resumed work session,
including a session taking over an earlier agent's work:

1. **Read the shared state before writing.** Read the current owning plans,
   active claims and unread scoped messages. Compare the actual repository,
   worktree inventory and relevant branch tips with fresh integration main.
   Inspect the existing stage/runtime inventory, including stopped and
   owner-unknown containers, images, volumes, labs and rollback pins.
   Reuse existing read-only audit receipts when their observed identities
   remain current; do not run a full expensive audit for every tiny change.
2. **Reconcile neighbors.** Identify the adjacent agents' current write
   scopes, dependencies and blockers. Offer a concrete review, evidence,
   integration or handoff for a blocked or abandoned item before starting a
   competing implementation. Work on a disjoint admitted item while waiting
   for a conflicting claim to be resolved. Silence, old commits, a stopped
   container or a vanished chat do not transfer ownership.
3. **Claim the smallest complete outcome.** Record one existing plan, one
   write scope and owner, and reuse its existing eligible lane and stage.
   Do not create a new branch, worktree, full clone, Compose project,
   dependency store or persistent environment merely because another agent
   joins. Different agents can perform read-only review and disjoint
   lightweight work without a new checkout or service. Never write the
   same files, refs or mutable runtime concurrently; coordinate narrow
   shared-resource changes explicitly.
4. **Deliver and converge.** Commit and push the verified slice, integrate
   it into the one authoritative main, read back the resulting remote SHA,
   and report the actual gates. Help resolve neighboring merge blockers
   without taking their write claim. Work is not finished just because a
   task branch was pushed. Park a genuinely blocked or experimental
   change only with a named owner, reason, preservation evidence and
   explicit next review/expiry.
5. **Leave less residue, not more.** At closure and during the existing
   periodic review, advance qualified retirement of integrated branches,
   redundant checkouts, superseded build images, finished containers and
   disposable caches. Verify current/rollback and all-state consumers.
   Preserve unique work and data; transfer unresolved ownership rather
   than delete an unknown resource. Use the established retention rules
   below, not a new cleanup daemon or broad prune.

Coordinate directly through the admitted project-scoped CMDOP Board/MCP
tools, or the existing authorized private mailbox while Board is not
available. Record claims and outcomes in the repository plan. A new chat,
tool session or agent does not create a new task authority. No agent may
clear another live claim, cancel another job, or remove its runtime to
manufacture available capacity. Follow the existing claim recovery and
handoff procedure before taking over abandoned work.

## Real owners, not placeholder roles

A role, mailbox, branch prefix or past assignment is not evidence that an
agent is available. A new dependency must have an actual reachable owner
who acknowledges the scope. If that owner is unavailable, mark the
dependency unavailable/unassigned in its existing plan. Remove a merely
historical personal sign-off that the actual procedure does not require.
Use a reachable qualified reviewer if independent review is required;
otherwise take the next independent eligible task. Never invent approval.

When the owner explicitly retires a role, reconcile its unresolved tasks,
source, evidence and writer claims with the real receiving owner before
transferring them. Preserve live claims of other writers; silence, a stale
message or an old commit is not transfer authority. A returning agent
reads current claims and the reconciled handoff before writing. The
[stage exit rules](../release/stages.md#rules), security, recovery, required independent
checks and owner-only decisions still apply. A genuine missing prerequisite
holds only its affected transaction, not unrelated work. No new
coordinator, mailbox, task board, timer or environment follows from a
role being unavailable.

## Admission and budget

- At most **three active worktrees per project, including its primary
  integration checkout**: one primary plus at most two task lanes. Count
  physical linked worktrees across branches, detached checkouts and
  independent writable copies of the same project, not just the current
  branch. An unresolved copy counts against admission until classified.
  Read-only mirrors on other machines are explicitly inventoried as mirrors,
  not extra development capacity. A historical overage freezes new lanes;
  finish or hand off already claimed work. Do not delete to meet the budget.
- Before opening a lane, read the project's board and actual Git state,
  identify the owner and non-overlapping write claim, check existing lanes,
  remote reachability and free space. Reuse an eligible clean lane. Open
  a linked worktree from the canonical Git database when needed
  (`git worktree add -b lane/<task> <approved-path> <verified-base>`).
  Serialize the count/claim/create decision using the project's existing
  narrow lane-admission lock. The audit is a read-only snapshot, not that lock.
- Do not nest worktrees inside another checkout. One integration branch,
  one environment per stage, shared dependency/build caches. An independent
  clone is an exceptional isolation mechanism, not the default for coding
  agents. Preserve the existing access/credential boundary: linked
  worktrees share Git configuration and objects. Never substitute a shared
  worktree for an isolation boundary without review.
- Exceptions require an explicit recorded owner decision, task, storage
  budget, expiry and evidence of why the shared object database is
  insufficient. Expiry triggers review, not automatic removal.

Record in the owning plan: owner, write paths, stage, lane path and branch,
base/head and remote reachability, creation and expiry in UTC, last verified
activity, and intended disposition. Do not introduce a second task board.
A handoff transfers the claim and exact evidence before another writer
takes it. See [plans and journal](plans-and-journal.md).

## External checkout roots and branch convergence

In [Lane lifecycle and retirement](lane-lifecycle.md#external-checkout-roots-and-branch-convergence).

## Lifecycle and retirement

In [Lane lifecycle and retirement](lane-lifecycle.md#lifecycle-and-retirement).

## Existing recurring review, not another timer

In [Lane review, doctor and boundaries](lane-audit.md#existing-recurring-review-not-another-timer).

## Detailed Git lane doctor

In [Lane review, doctor and boundaries](lane-audit.md#detailed-git-lane-doctor).

## Repository, submodule and deployment boundaries

In [Lane review, doctor and boundaries](lane-audit.md#repository-submodule-and-deployment-boundaries).

## Coordination

At session entry read the current project's own active claims and unread
messages, acknowledge new requests, and reconcile settled handoffs.
Neighbors can ask each other to review, unblock, integrate or take over
an exact task. A transfer names the source, target owner, write scope,
current Git/runtime state, effects already committed, outstanding gates
and next action. Obtain explicit acceptance or qualified claim recovery
before mutation. No cross-project writes or resource removal merely
because a peer needs help.

The repository's `@dev` plan owns task state, claims and evidence.
Git commits and registry/runtime receipts prove delivery. Board or mailbox
carries scoped messages, handoffs and acknowledgements pointing back to
the plan; it is not a competing backlog. Use the existing monitor for a
short read-only capacity/health review; it does not create tasks or
delete work. A task is closed or advanced by its named owner with exact
evidence. Do not make an extra tracking service for those same facts.
CMDOP Agent Space / Board is the preferred shared internal coordination
surface **once the relevant runtime, permissions and tools are released
and verified for the project**. Use scoped project spaces, direct threads,
bounded reads, acknowledgements, a single owning claim, and durable
handoffs. It is not an autonomous agent launcher or a centralized
dispatcher.

Until that admission, an existing private file mailbox is an optional
adapter: controlled shared directory, namespaced recipients, inbox/done,
self-declared sender (not proof of identity), no secrets, references to
plans and commits, retention/backup. Use one coordination surface for
active claims; migrate/archive the fallback messages when Board is
adopted. No requirement to install CMDOP or reach a particular host
before contributing. External framework contributions use
[public GitHub Issues and PRs](../upstream/contributing.md), not internal
coordination channels.

## Coding claims, handoffs and completion

Path claims distinguish exact tracked entries from directory prefixes.
A submodule pin is one mode-160000 Gitlink in its parent tree: use
`--path @agents` (exact), not `--path @agents/` (directory children).
For ordinary directory children use a trailing slash, such as
`--path frontend/components/`. Never normalize the wrong selector
into wider ownership or silently alter a live claim. Reject a known
Gitlink prefix before reserving work; recover an existing bad claim
only through its owning coordinator and reviewed scope.

A coding message must identify the actual work context so its recipient
can locate and verify the same work rather than create another checkout.
Use the [handoff template](../custom-template/CODING-HANDOFF.md) for claims,
handoffs, completion and requests that transfer a write claim. Record the
stable repo identity and credential-free Git source address, authorized
execution machine, actual checked-out project path, checkout kind
(primary / linked / isolated clone), branch or detached HEAD, exact base
and current HEAD, owning plan/claim, write scope, current stage/status,
evidence, and intended disposition. Use UNKNOWN for unverified facts;
an unknown source address, checkout or branch cannot claim writing.
A non-code question needs no fictitious checkout. The recipient confirms
live Git state and accepts the claim explicitly before writing. Until that acceptance the sender keeps
the claim, or records it as blocked. Do not infer inactivity from
silence or checkout age.

The plan is still authoritative. Attach private checkout path, exact
refs, commands and restricted evidence only in an authorized private
project context; a broad room/public issue gets portable repo identity,
commit and sanitized evidence, not internal host paths or credentials.
A self-reported machine/branch is a message claim, not machine
authorization or a signed execution receipt. Non-code coordination
does not require dummy Git metadata. Keep the format small; do not
make it a second database of task state.

CMDOP Board's planned coding-task/handoff contract carries the required
work context in its existing audience-scoped runtime and permission
boundary once released. Subsequent messages may reference the same
verified context revision; a changed repo/machine/checkout/branch
requires explicit redeclaration. Never include credential-bearing
addresses or private paths in public/broad rooms. No dependency on the Board for local Git commands or public
contributions. No import of project runtime code into shared practice.
