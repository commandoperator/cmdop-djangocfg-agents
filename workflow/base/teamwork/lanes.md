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

Use one owner-declared worktree root per logical source repository,
outside the primary checkout, other task lanes, any submodule checkout
and Git administrative directories. The portable recommended layout is
`<development-workspace>/wt/<stable-repo-id>/<task-lane>`. Record actual
roots in the private lane inventory and exact paths/claims in the
owning plan. Git's internal .git/worktrees directory holds metadata,
not working directories. Prefer a stable plan/task identifier in the
branch name (for example lane/owner-task), not a branch per agent
session or command. Reuse existing eligible worktree paths. Keep
historical locations in the census until reviewed retirement; never
bulk-migrate them merely to conform to the layout.

Treat branch count as a delivery backlog, not parallelism capacity.
Review local and remote task heads together; resolve integrated/superseded
refs, explicitly parked changes and abandoned claims with their owners.
Do not let a successful merge leave a permanent development branch and
worktree behind. The three-checkout cap is not a license to accumulate
unlimited unmerged branches.

Default to one protected integration trunk (normally main). A temporary
migration/integration or release-support branch needs an explicit
purpose, owner, expiry and convergence/retirement criterion. Immutable
release artifacts are not competing development trunks. Keep active
task branches short-lived; aim for daily safe integration of small,
independently tested changes. A physical checkout cap does not excuse
unbounded remote branch growth. Review an idle claim after an hour,
require a mergeable slice or explicit blocker after 24 hours without
integration, and review exceptional continuation after 72 hours.
These are review defaults, not deletion, merge deadlines or a reason to
integrate unsafe work. Keep feature activation, migrations, publication
and deployment subject to their independent stage gates.

Before integration, verify the exact source and fresh target SHA,
write claim, scope, compatibility and tests against the actual target.
Serialize the final integration using the existing narrow lock or
protected merge-request gate; recheck both tips. A changed target
requires reconciliation and affected tests on the new result, never
force-push. Prefer exact ancestry where suitable. Squash and cherry-pick
are valid with a receipt identifying the original tip, integrated SHA,
reviewed final content and post-integration checks. Patch equivalence
alone is not proof of the final tree. Read back the actual remote target
and record the tested result. A pushed feature branch is not integration.

At closure review actual local and remote branch refs, dependent merge
requests, release/rollback support, current owner, unique refs and
reflogs, child source, ignored data and runtime evidence. Close the task
ref using the approved repository procedure only after the preservation
and retirement gates below. No automatic ref deletion, age-based merge,
or changes to protected-branch/CI settings. Existing monitor should
report live remote heads, integration ancestry, active/parked/release
exceptions, missing current claims, time since verified integration and
completed-ref backlog. Do not infer branch age or owner from commit
timestamps. The current audit provides ref evidence; actual serialized
creation/integration and branch-lifecycle enforcement must be qualified
by their existing owner, not assumed from this rule.

## Lifecycle and retirement

Claim -> preflight -> work -> commit/test/push -> integrate exact source
and verify main -> reconcile unique evidence -> retire eligible lane ->
close or update the owning plan. Record a deliberate parked experiment
separately from an integrated lane. Merged by SHA, patch-equivalent,
superseded, local-only, detached/broken, and active release/rollback lanes
are distinct. A clean checkout is not proof that it has no unique work.

**Continuous reduction is part of delivery.** During normal work and
task closure, review the actual checkout, local/remote branch and
Docker resource backlog in the existing owning plan. Keep the default
three-checkout budget including primary, integrate small verified
changes regularly, and advance safe retirement of redundant resources.
If over budget, do not create another lane to work around it. Record
before/after counts, independently verified preservation and retirement
receipts, measured allocated bytes (not guessed reclaimable size), and
the next owner/blocker. Use the existing periodic review for outstanding
work; do not create a separate cleanup timer or defer all hygiene to
the end of a project. Preserve active and rollback dependencies,
unique history, child source and private evidence. An unobserved
consumer or incomplete census is not authority to remove anything.
Reproducible generated scratch/cache may be trimmed within the owning
completed lab after preserving and verifying its artifact and receipts;
this is not a license to delete unique data, branches or shared volumes.


**Retire in qualified batches, not repeated full audits.** For each owner-scoped
cohort, take one bounded fresh inventory of source identity, refs/reflogs,
active claims, ignored evidence, all-state container mounts and relevant
rollback/publisher pins. Rank by independently reclaimable space, checkout
count and proof cost. Reuse common-store/ref evidence; use one bounded
`git cat-file --batch-check` process for exact commit-object checks instead
of spawning a process for every OID. Object existence is not ancestry,
remote preservation or deletion authority. Missing or malformed results
remain a hold. Keep expensive independent proof preparation bounded;
serialize conflicting mutations, then recheck the exact target, claims,
locks, processes, consumers and source identity immediately before each
retirement. A held item must not stall a disjoint qualified cohort.

Use one private machine-readable batch receipt (before, per-item evidence,
after): exact identity, disposition/reason, preservation and restoration
proof, counts, exclusive allocated bytes where provable, retained archive
bytes, per-device free space and elapsed inventory/proof/apply/verify time.
Compare equivalent cohorts and timing boundaries before claiming a speedup;
do not equate an accelerated substep or a shared filesystem delta with
end-to-end improvement. Prioritize actual retirement over repeated
inventory-only reports, without weakening any retention gate.

Before any retirement, inspect all local refs (not only HEAD), current
remote reachability, staged/unstaged/untracked files, ignored data and
build/signing/rollback receipts, processes/locks and the current owner.
Preserve unique commits in verified reachable refs or verified backups;
hash and preserve private ignored receipts separately. A missing proof
means KEEP. Check the backup can be read before retirement. Follow
[data safety](../release/data-safety.md) and [build host retention](../host/build-host.md).
A linked tree is removed with ordinary `git worktree remove` after review
and authorization. Never use force for ordinary retirement, dirty, locked,
active, unknown, primary or independent checkouts. Git's native removal
guard for initialized submodules also considers per-worktree `modules/`
metadata; deinit alone can leave the refusal in place. The
`native_remove_gate_counts` field in the read-only lane census separates
this known blocker from other dispositions. Absence of the blocker is not
deletion admission. Do not retry the same refused operation per checkout
or change shared submodule registration to bypass it.

**Exceptional linked Gitlink cohort.** Git documents one native
`git worktree remove --force` for a worktree containing submodules. It
also skips the normal dirty-worktree safety check. It is therefore not an
automatic remedy and is not permitted by a normal hygiene claim. Use it
only for the specific, recoverably archived, clean, unlocked linked
checkouts in an explicitly owner-approved cohort receipt, after all the
following gates:

1. Freeze the exact store, cohort paths/admin identities, HEADs, branches,
   current remote refs, parent and child pins, active claims and all
   consumer/rollback/publisher dependencies. Reject unknown, nested
   independent or shared child stores, shallow/incomplete object stores,
   foreign admin paths, symlinks into other stores, Git locks/operations,
   unmerged indexes, and any dirty tracked or untracked source. Prove
   complete authorized process/open-file and all-state mount coverage.
   Neither age nor an empty status alone grants retirement.
2. Preserve the original common object/ref/reflog store once per cohort;
   preserve each complete original per-worktree admin directory (including
   initialized **and orphan/deinitialized** child object stores) and all
   tracked/ignored/unique evidence. Proven regenerable dependency caches
   may be trimmed separately. Never discard child objects because their
   Gitlink is pinned or their refs appear upstream. Private archive mode
   0600; record content, file types/modes/symlinks, object/ref/reflog
   inventory and archive SHA-256. Reserve capacity for archive and restore.
3. Actually extract and compare the complete retained source and admin
   payload in isolated scratch. Validate archive paths and link destinations
   before extraction; preserve original modes (some archive safety filters
   normalize Git's read-only object modes). Reconnect only the restored
   copy's Gitfiles/back-references, verify no pointer or alternate escapes
   the restore, then check parent/child HEADs, pins, refs, reflogs, all
   originally unreachable objects and ignored evidence. Record successful
   recovery of every affected checkout; one common-store restore can
   serve multiple target restores. A hash without recovery is insufficient.
4. Obtain one explicit owner approval of that exact verified cohort and
   its receipt hash. Immediately before each removal, under the existing
   lifecycle lock, revalidate identity, clean/unlocked state, child stores,
   preserved archive and consumer proof. Confirm ordinary removal refuses
   specifically because of submodules; only that exact target may use one
   documented `--force`. Never double-force, run `rm -rf` on Git metadata,
   alter shared registration, or delete refs as part of this exception.
   If anything changes, hold that item; continue only disjoint admitted
   items. Retain progress after each native removal.
5. Verify exact absence of the retired tree/admin, unchanged common
   config/refs, other worktrees and protected runtime identities; retain
   the private restore receipt and measure exclusive bytes and elapsed
   phases. Restoration proof and the exact owner approval are separate
   gates. No unattended force mode, no timer and no blanket approval.

The disposable fixture in `lane-audit.test.py` exercises the native
submodule guard and keeps the audit read-only. The published procedure
does not itself grant permission to retire any real checkout. See the
[Git worktree manual](https://git-scm.com/docs/git-worktree#Documentation/git-worktree.txt-remove).

Independent-clone retirement is a separate
reviewed operation: keep nested Git sources denied by default. A dedicated,
explicitly owner-authorized exact-source procedure may qualify an independent
clone with Gitlinks only by restoring its original complete parent and
initialized child object stores, refs/reflogs, reachable and originally
unreachable objects, tracked/ignored files and symlink/mode evidence, verifying
the restored identities and original uninitialized states. This is not a
procedure for removing linked worktrees or permission to discard their
shared object database. Irreversible data deletion
requires explicit owner approval. A timer never removes source, refs,
receipts or data.

## Existing recurring review, not another timer

Run the lightweight audit in the existing session-start/periodic workflow.
Use the actual Git root, even when the project directory is nested.
The tool needs Python 3.10+ and Git:

```bash
make lane-status
python3 @workflow/base/tools/lane-audit.py --project .
python3 @workflow/base/tools/lane-audit.py --project . --inventory /private/lane-inventory.json --admit --verify-remote --min-free-gib 10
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

Shared roots often contain many unrelated repositories. The inventory
matches discovered checkouts by canonical Git common directory or
normalized configured fetch-remote identity, not by basename, path
prefix, Docker stack name or shared ancestry alone. Reviewed
`remote_aliases` in the private declaration can identify historical
mirror/source URLs. Exact `copies` / `--copy` paths are an explicit
owner attestation (also for intentionally remote-less isolated clones),
not an automatic identification method. Do not attest a foreign repo.
Readable nonmatching source stores are counted separately as excluded;
unreadable, unsupported or remote-less unclassified discoveries keep
coverage UNKNOWN. This reads remote configuration locally, not a live
remote query; remote reachability remains a separate gate. Never print
raw remote URLs or credentials. Owner declarations must cover aliases
and any other approved roots; a matching URL is a useful identity
signal, not proof of ownership or permission.

An independent clone may have a local-path fetch origin pointing to
another checkout of the same source project. For an indirect local
origin, Doctor follows only exact observed/owner-declared checkout
paths, at most eight levels and 32 visited nodes. It verifies actual
Git root/common-dir metadata, current HEAD and shared reachable
history at each local hop, then compares terminal normalized source
identity against the declared canonical source/aliases. It rechecks
the observed checkout state before returning. Local path/name or
file-content resemblance alone is insufficient. No network fetch
or repair, symlink traversal, unsupported helper or credentialed
HTTP origin is admitted along the chain. Missing/unlisted/replaced
source, broken Gitfile, cycles, conflicting/unknown identities or
unavailable history remain UNKNOWN/KEEP. An unlisted child source
is not assumed foreign simply because its immediate origin is local.
This is bounded local identity evidence, not proof of remote backup,
complete off-host census or permission to retire a checkout.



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
python3 @workflow/base/tools/lane-audit.py --project . --detail --claims /private/path/claim-snapshot.json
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
python3 @workflow/base/tools/lane-audit.py --project . --doctor --verify-remote \
  --remote origin --integration-branch main --patch-equivalence --docker-mounts
python3 @workflow/base/tools/lane-audit.py --project . --doctor --summary --format markdown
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

## Repository, submodule and deployment boundaries

The worktree budget applies to a logical source project, not a Docker
container, Compose project, monorepo directory or host. Multiple
ordinary modules in one Git repository share its writer claims and
worktree budget. A Git submodule or nested independent repository has
its own Git identity, refs, pinned source, ownership and lifecycle.
Use an explicit separate inventory for a submodule that is itself
under active development; a populated dependency checkout in a parent
worktree is a pinned dependency relation, not another worktree of the
parent project. Do not silently exclude an actively writable module
from its own project's census.

Doctor reads tracked gitlink mode 160000 and declared paths from
.gitmodules, recursively follows only initialized real Git submodules
(up to eight levels and 512 links per root), and records each pin,
actual HEAD/branch, common directory, local non-tracking refs,
dirty/untracked and ignored-entry counts. The superproject relation
and independently discovered nested source boundaries are reported.
Missing, mismatched, unmerged, unreadable or truncated topology is
explicit review/incomplete evidence. A clean or exact pin does not
prove the child's objects or ignored evidence are backed up. Each
child's actual owner, fresh remote backup and private ignored contents
must still be reconciled in its own project inventory; the parent's
remote proves none of those. Independent nested repositories are
covered only by the explicitly declared census, not by the gitlink
traversal. Never initialize, update, deinitialize or rewrite submodule
pins as a side effect of an audit. Generated and vendor submodule source
publication remains with its canonical owner.

A Compose stack or even one container may build/run code from several
repositories, submodules and modules. Maintain the existing deployment
manifest/plan mapping project identity and exact source SHA/pin to
build context, services, image IDs, volumes and retained rollback
evidence. This is a many-to-many mapping: a container ID, image or
volume can occur under several owners. Doctor separates direct and
ancestor bind mounts, distinct container consumers and bind counts.
Compose project/service labels are observation metadata, not source
ownership or permission;
neither a shared parent mount nor a matching path grants exclusive
ownership. Build-time sources may have no runtime bind at all.
For physical storage count unique resources per host/device rather
than summing project rows. A shared or unknown consumer is KEEP until
all owners and actual runtime/rollback dependencies are reconciled.
No per-project global prune or app-container Docker socket.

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
