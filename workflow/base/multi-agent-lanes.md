---
title: Multi-agent worktree lifecycle
status: current
version: "1.2"
audience: agents, developers, maintainers
last_reviewed: 2026-12-05
---

# Multi-agent worktree lifecycle

One outcome, one owning plan, one writer claim. Use the canonical repository's
Git object database; a new agent session does not need a new full clone.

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

## Lifecycle and retirement

Claim -> preflight -> work -> commit/test/push -> integrate exact source
and verify main -> reconcile unique evidence -> retire eligible lane ->
close or update the owning plan. Record a deliberate parked experiment
separately from an integrated lane. Merged by SHA, patch-equivalent,
superseded, local-only, detached/broken, and active release/rollback lanes
are distinct. A clean checkout is not proof that it has no unique work.

Before any retirement, inspect all local refs (not only HEAD), current
remote reachability, staged/unstaged/untracked files, ignored data and
build/signing/rollback receipts, processes/locks and the current owner.
Preserve unique commits in verified reachable refs or verified backups;
hash and preserve private ignored receipts separately. A missing proof
means KEEP. Check the backup can be read before retirement. Follow
[data safety](data-safety.md) and [build host retention](build-host.md).
A linked tree is removed only with the ordinary `git worktree remove`
after review and authorization; never use force. If populated submodules
prevent ordinary removal, retain the checkout until the owner has
verified recoverable submodule refs and private evidence, then use the
approved source-preserving submodule reconciliation/deinitialization
procedure and ordinary removal. Do not bypass the refusal. Independent-clone
retirement is a separate reviewed operation. Irreversible data deletion
requires explicit owner approval. A timer never removes source, refs,
receipts or data.

## Existing recurring review, not another timer

Run the lightweight audit in the existing session-start/periodic workflow.
Use the actual Git root, even when the project directory is nested.
The tool needs Python 3.10+ and Git:

```bash
make lane-status
python3 @workflow/base/lane-audit.py --project .
python3 @workflow/base/lane-audit.py --project . --inventory /private/lane-inventory.json --admit --verify-remote --min-free-gib 10
```

The last command checks a prospective extra lane; choose the storage
floor declared by the project's custom workflow. It never opens a lane.
At two counted checkouts report approaching capacity, at three refuse
another lane by default. Historical overage reports a freeze.

**Coverage is explicit and fail-closed.** An isolated clone can report
one local worktree while hundreds of independent copies exist. Without
a current owner-declared canonical checkout and all approved copy roots,
the result is `capacity=unknown`, `inventory_incomplete=true`,
`admit_another=false`. The observed count and observed_capacity remain
lower bounds, not free slots. Declare complete local coverage in the
project's private `@workflow/custom/lane-inventory.json` or pass
`--inventory <file>`. Example (replace paths with the actual approved
roots; never copy an example's coverage confirmation blindly):

```json
{
  "schema": 1,
  "owner": "project-maintainer",
  "coverage_confirmed": true,
  "canonical": "/path/to/primary",
  "copy_roots": [
    {"path": "/path/to/approved-copies", "patterns": ["*", "*/repo"]}
  ],
  "copies": [],
  "known_minimum": 1
}
```

The declaration is an owner assertion about the approved local census,
not proof of off-host or unlisted copies. Patterns are bounded relative
directory components (no recursive wildcard or parent traversal); the
scanner does not follow matched directory symlinks. Missing roots,
missing declared copies, claims outside the census or a count below the
declared minimum make coverage incomplete. The invoking checkout must
belong to the census, and the canonical entry must be its primary Git
root. Common Git directories are deduplicated across declared paths.
Include other known hosts and mirrors in the owner's separate inventory.
The optional known_minimum is maintained by the owner after verified
retirement, not silently lowered to fit the budget.

`--copy` and `--scan-root` remain additive observations; a shallow
scan alone does not attest coverage. Even with sufficient local
capacity, a prospective admission also requires a fresh named remote
main comparison (`--verify-remote`), current owner claims and storage
floor. A missing tracking ref is distinguished from remote failure;
reconcile the tracking ref in the owning checkout before admission.
No implicit fetch or repair. `make lane-admit` requests this fresh
comparison. Status and Doctor are observations, not reservations:
serialize count/claim/create under the existing narrow admission lock.
The legacy credential-isolated clone opener must not be used to
bypass the cap; it needs a qualified serialized guard including
in-progress reservations before opening new lanes.

One-hour inactivity is a triage signal only. The script reports
observable Git metadata and optional last-verified claim timestamps,
not actual agent liveness. It never classifies a checkout as safe to
delete. Supply `--claims <private-json>` for a snapshot from the
existing plans (not a new authority): a JSON object keyed by absolute
checkout path; values have `owner`, `plan`, `stage`, `created_at`,
`last_verified_at`, `expires_at` in UTC, and `disposition`. Missing or
expired claims are flagged for reconciliation. The primary checkout
does not require a task-lane claim.

At least weekly and after a large multi-agent batch, run the detailed
read-only audit, confirm live remote refs, inspect ignored receipts and
actual owners/processes, and measure storage on the declared roots:

```bash
python3 @workflow/base/lane-audit.py --project . --detail --claims /private/path/claim-snapshot.json
```

The script reports counts, branch/head, status/ignored evidence signals
and refs not reachable from locally known remote-tracking refs. It
does not fetch or print remote URLs or file contents. Local tracking
refs can be stale; ignored entry counts do not prove receipt contents
are preserved. Record physical storage and growth separately with the
host's approved disk inventory. Keep audit output and claim snapshots
private. Report counts, capacity, owner/expiry gaps and unresolved risks
in the existing monitor/journal; no new per-agent timer or destructive
scheduled action.

## Detailed Git lane doctor

The same tool has a detailed diagnosis mode. Use only trusted repository
roots and Git configuration. Default operation is local/read-only.

```bash
make lane-doctor
python3 @workflow/base/lane-audit.py --project . --doctor --verify-remote \
  --remote origin --integration-branch main --patch-equivalence --docker-mounts
python3 @workflow/base/lane-audit.py --project . --doctor --summary --format markdown
```

Supply the same declared copy paths, claim snapshot and storage floor as
the lightweight audit. Keep private JSON/Markdown output in the existing
operator evidence directory. `--verify-remote` explicitly reads the named
remote's current refs without fetching or updating refs; use only approved
network access. If local tracking main differs, the remote cannot be verified,
or requested Docker coverage is unavailable, admission is refused. Reconcile
the authoritative integration ref in the owning lane, then rerun.
`--patch-equivalence` adds bounded cherry comparison: patch equivalence
is a review signal, never a substitute for SHA ancestry or backup.

Doctor reports Git common directory, physical checkout type, current HEAD
and branch/detached state, shallow status, local branches/tags/special refs
(including stash and notes), exact remote ref/tip evidence, divergent or
unavailable objects, bounded reflog-only risks, dirty/untracked and ignored
counts, Git operation/lock signals, filesystem free space and explicit owner
pins (`--owner-keep <path>`). Linked trees share a ref store, so divergent
shared refs may conservatively keep multiple rows in review. Exact remote
backup is not proof of integration; an object unavailable locally remains
a preservation concern.

Optional `--docker-mounts` reads only bind-source/container-state metadata
from the current Docker endpoint. A direct running bind is protected;
stopped builds and ancestor-directory mounts are separate review signals,
not proof of an active application. It does not inspect container secrets,
environment or logs. Process/open-file handles, external machines,
unlisted clones, off-host backups, actual ignored receipt contents and
unobserved/truncated reflogs still need separate review. Do not interpret
a missing mount or recent/old metadata as process liveness.

A report labels keep/review candidates, never authorizes deletion
(`deletion_authorized=false` on every row). A retirement candidate still
requires current owner/claim, all refs and backups, actual processes,
mounts, data and receipt checks. No command here creates a bundle, changes
Git refs, removes a worktree or deletes data. Prepare/verify any required
bundle and private evidence in the separate owner-approved preservation
step. Git's own worktree and bundle commands remain the tools for that
step, not an automatic cleanup API.

## Coordination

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
[public GitHub Issues and PRs](contributing-upstream.md), not internal
coordination channels.
