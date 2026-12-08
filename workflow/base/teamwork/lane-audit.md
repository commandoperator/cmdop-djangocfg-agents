# Lane review, doctor and boundaries

The recurring read-only review, the detailed Git doctor, and repository and deployment boundaries. Part of [lanes.md](lanes.md).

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
