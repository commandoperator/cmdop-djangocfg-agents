# Lane lifecycle and retirement

Where lanes live, how branches converge, and how a finished lane is retired safely. Part of [lanes.md](lanes.md).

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

Main is where finished work lives. A branch ends in one of three ways, and the project agent decides which:

1. **Merged.** Rebase or merge onto fresh main, run the project's checks, push main, delete the branch.
2. **Kept as a record.** A release, candidate or handoff snapshot (`release/*`, `handoff/*`, `*-candidate`)
   becomes an annotated tag on the same commit; the branch is deleted.
3. **Dropped.** Superseded, already in main in another form, or abandoned. Delete it and write one line in
   the plan or journal saying why. Before deleting, push a tag `archive/<branch>` if anything in it is
   not in main.

Count branches with `git ls-remote --heads origin`: remote-tracking refs in an old checkout can miss most of
them (one sweep saw 5 where the server had 244). A branch already fully in main is deleted with the others. A
script that hands off a build or a release makes an annotated tag, not a branch.

Personal machines (the owner's laptop) only mirror main with fast-forward. Work found there uncommitted
is saved to a `mac-local/<date>` branch or a patch on the build host, and then follows the same three
endings. Observed 2026-12-08: 250 unmerged remote branches across 12 repositories, and uncommitted work
1 to 10 days old in 9 laptop checkouts.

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
