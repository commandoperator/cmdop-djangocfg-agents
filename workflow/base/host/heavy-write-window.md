# Shared build host: the heavy-write window

How several projects share one Docker disk: classes, grants, priority, holding and releasing the window. Part of [build-host.md](build-host.md).

## Shared build host: one heavy-write window

On a build host shared by several projects, anything that writes to the
Docker storage filesystem (image build or pull, frozen install into a
volume, a large export) runs only inside one host-wide heavy-write window.
Read-only and network-none gates that write only to their own lab need no
window.

- **Two classes, one budget.** Every job declares its expected peak write
  (measure it: the last window's start minus min). The window tool also learns:
  it records each run's measured dip per project and job label, and plans
  with the larger of the declared and the recently measured dip, so an
  under-declared job does not take a light slot it does not fit. A *light* job (up to
  about 15 GiB, for example one cold image build or a frozen install) needs
  no queue grant: it runs beside others in a small number of light slots
  when free space minus the floor minus every other holder's reservation
  is at least twice its write. A *heavy* job (several cold rebuilds, a
  large toolchain pull, anything over the light limit) takes the one
  exclusive lock by grant. Light and heavy holders count against the same
  reservations, and every holder still stops at the floor. The floor is a
  reviewed number with a recorded reason (share of the filesystem, the
  host's block line, the largest measured dip), not an inherited one.
- **Grant (heavy class).** The project asks the host coordinator named in the host's
  custom layer, with the scope, the expected write and the minutes. The
  coordinator keeps one queue file with the order and the next holder for
  each item. A free lock is not a grant.
- **Priority projects.** The host config may name priority projects
  (`priority_projects`, with the reason): the shared framework and runtime
  whose releases every consumer waits for. Their heavy line goes directly
  after the current holder, ahead of every other waiting line; a running
  job is never interrupted. When a priority project finds the lock busy,
  the window tool records a waiting mark, and until it runs (or the mark is
  older than `priority_wait_s`, default 30 minutes) no other project's heavy
  run takes the free lock. Between two priority projects, the order of
  their queue lines decides.
- **Queue freshness.** Every newly admitted `QUEUED`/`GRANTED` item must
  carry a complete UTC timestamp (for example, `114. example-app: QUEUED 2026-12-09T15:00Z build`).
  The existing long-lived queue also supports historical `HH:MM` items
  using its UTC-dated `updated 2026-12-08T01:04Z` header, including
  midnight rollover. Do not use the queue file's mtime to infer a row's age:
  a fresh append must not resurrect old requests. Automatic handoff skips
  entries older than **12 hours**, future-dated or without a verifiable UTC
  timestamp, and names these rows in the coordinator's release mail.
  The same freshness rule applies when a heavy grant is admitted: an
  old or undated row cannot authorize a new write window. Crucially,
  **QUEUED is a request, not an authorization**: only an exact first-token
  **GRANTED** line from the operator permits a heavy run. FAILED, DONE,
  ROLLED BACK, BLOCKED and similar history must never be accepted as grants.
  The explicit `--next` name is only a hint and never overrides queue order.
- **Close the exact queue line on release.** An admitted heavy run writes its
  private receipt and SHA-256 first, then changes **only its own original**
  `QUEUED`/`GRANTED` line to `DONE` or `FAILED`
  with a UTC finish, rc, receipt path and hash. It keeps the historical queue
  timestamp and prose for chronological review. Both the replacement and the
  next-recipient selection hold `QUEUE.md.lock`, a separate stable
  inode because `QUEUE.md` itself is atomically replaced. Any manual
  queue edit must take that same lock (CLI example:
  `flock /path/to/QUEUE.md.lock vi /path/to/QUEUE.md`).
  A modified or withdrawn claim is left untouched, with a clear conflict
  note sent to the coordinator. Light runs and denied lock/no-grant admission
  do not mutate queue lines. A window admitted but later failing a floor or
  phase check records `FAILED` with its receipt, never auto-retries.
  The host operator deploys the versioned tool before relying on this behavior;
  publishing Practice alone does not replace an installed host executable.
- **Exclusive mutable Docker image output tags.** Aggregate LIGHT capacity
  does NOT make two builds writing one mutable `repo:tag` safe. Every
  build producer must explicitly declare each output with
  `--write-image repo:tag` in addition to optional `--image repo:tag`
  (read-only receipt lookup). The tool takes a nonblocking **per-ref**
  kernel flock under one host-state directory; `image:tag`,
  `docker.io/library/image:tag` and `index.docker.io/library/image:tag`
  select the same output. Two projects writing the same tag refuse
  **77 OUTPUT_IMAGE_BUSY** before rollback or phases, including the
  owning project where its reservation is available. Different tags
  may use separate LIGHT slots in parallel when budget permits.
  Repeat `--write-image` for every image the phase creates/retags.
  A `--rollback source=backup` reserves source and backup mutable
  tags before touching Docker; an immutable sha256 source needs only
  the backup tag. Output locks stay held through receipt completion.
  The phase inherits the kernel descriptor, so even SIGKILL to its
  host-window parent does not free the lock while the phase still
  writes; SIGTERM/SIGINT stop the phase group and record failure.
  This is **opt-in for phase outputs**: `--image` remains a
  read-only receipt lookup and is not automatically exclusive.
  Undeclared outputs are not protected, and parsing arbitrary shell
  phase text is NOT a reliable substitute. The product owner adds
  explicit `--write-image` to each image-producing run; there
  is no second host-window, daemon or global serial build lock.
- **Hold.** Take the lock with `flock -n` only (never wait or retry), check
  free space against the floor plus the planned write before the first
  write, sample the Docker and data filesystems every 2 s, and stop the
  running phase when the Docker filesystem falls below the floor. Tag the
  rollback images before any build. Run phases one at a time.
- **Release.** Release the lock directly to the next holder named in the
  queue, by mail to its inbox with a copy to the coordinator. Include the
  result, start/min/end bytes of both filesystems, phases and a receipt
  path with its SHA-256. Images, volumes and services are left as the
  receipt says; nothing is half-built.
- **Read the answer, not only the exit code.** `retire` proves each removal with a
  `removed <tag> <id>` line; a list of bare IDs exits 0 and removes nothing, so check
  for those lines (or that the tags are gone). The window has four
  reserved admission outcomes: 75 (lock or slots busy), 76 (no grant),
  77 (OUTPUT_IMAGE_BUSY, machine-readable JSON), and 3
  (`/var` headroom short); a phase never
  exits with one of them, because the window passes a phase's code through. One
  bounded wait loop in the project's window wrapper (callers write none) retries 75,
  and 3 only when the window log shows no failed phase; any other code is a refusal
  to read and fix, never a reason to run again two minutes later. (2026-12-08: a retire that removed nothing was
  reported done, and a gate refused for running from a worktree was retried ten times.)
- **Archives from a Mac.** A tar made on macOS carries `._*` resource files and
  the Mac's uid. Create it with `COPYFILE_DISABLE=1 tar --no-xattrs`, extract with
  `--no-same-owner`, and delete any `._*` that still arrives before a build reads
  the tree.
- **One tool, not per-project wrappers.** [`host-window.py`](../tools/host-window.py)
  with the host's JSON config (`--config` or `$HOST_WINDOW_CONFIG`: state
  directory, queue file, mail root, coordinator mailbox, floor and its
  reason, Docker and data filesystems, light limit and slots, priority
  projects and their wait). The host may
  install it under a short name with its config; it installs it where a
  non-login shell finds it (`/usr/local/bin`), and a window script still calls it
  by its absolute path: `ssh host 'cmd'` reads no login profile, a user `bin`
  is not on `PATH`, and `command not found` (rc 127) burns the queue line. Run
  `host-window run --project <mailbox> [--next <mailbox>] --out <lab>
  --planned-bytes N [--heavy] [--rollback src=dst] --phase name=command ...
  [--image ref] [--write-image ref]`. It checks the class and the grant, admits atomically
  against the shared reservations, samples, stops the running phase at the
  floor (each phase in its own process group, with the caller's umask),
  writes a private `receipt.json` and mails the release. `retire <list>`
  removes images by exact ID from `ID TAG` lines (the list file comes from `mktemp`
  or the project's own directory, never a fixed `/tmp` name: a write refused on
  another user's file leaves their list in place, and retire reads it; tag still on the ID, one
  tag, no container; no force, no prune); `plan-retire --prefix <repo>
  --plans <open plan dir> [--toolchain <list>] [--pin-coverage <proof.json>]
  [--write <list>]` proposes rule-6 KEEP/HOLD/RETIRE for the owner to confirm.
  Without a **fresh reviewed executable release-code pin proof**, every
  otherwise unclaimed image is **HOLD**, not RETIRE; `--write` refuses before
  examining Docker. A free-format `--toolchain` list protects known refs
  but does **not** by itself prove completeness. A source-backed pin proof
  binds the owner's monitored release files and all reviewed rollback/previous
  tags to their current SHA-256, so an outdated or incomplete manifest is a
  refusal. `status` shows holders, headroom and the queue. The project's
  phases stay its own commands; the tool adds no build logic.

### Image retirement release-code pin proof

Create a checked-in `image-pin-coverage.json` in the **owning project root**,
with paths relative to that file. The product's independent source guard and
its owner must review the full list of executable release monitors/deploy
scripts, including dynamic image references, PREVIOUS, rollback and validation
image pins. The shared tool cannot prove dynamic language semantics by
searching file names or Markdown.

```json
{
  "format": "host-window-code-pin-coverage-v1",
  "reviewed_complete": true,
  "sources": [
    {
      "path": "@workflow/custom/check-production.py",
      "sha256": "<exact-64-char-SHA-256-of-current-script>",
      "pins": [
        "myapp-web:release-known-rollback",
        "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      ]
    }
  ]
}
```

Before a deletion-qualified proposal, run the product's independent guard
that proves the manifest names *all* required code-backed pins, then:

```bash
host-window plan-retire --prefix myapp --plans @dev/active \
  --plans @dev/blocked --pin-coverage image-pin-coverage.json
host-window plan-retire --prefix myapp --plans @dev/active \
  --plans @dev/blocked --pin-coverage image-pin-coverage.json \
  --write ./retirement-candidates.txt
# Review the proposed candidates, read-only. Then, ONLY as a separate
# explicitly authorized owner action, with all current release pins intact:
host-window retire ./retirement-candidates.txt
```

**The deletion step now verifies the proposal as well as the image.**
`plan-retire --write` writes the caller-owned, private
`retirement-candidates.txt` plus
`retirement-candidates.txt.proposal.json`. The second file binds the
**exact list bytes**, reviewed executable release-source manifest,
all current source file SHA-256 hashes, declared plan directories,
other protected toolchain lists, `newest2` rollback floor and the
approved repository prefixes. Direct `retire LIST` fails **before any
Docker request** without a matching, current proposal; hand-written
`ID TAG` files and the older `TAG repo:tag` alias shortcut are no
longer deletion-authorizing. A proposal expires after one hour.
Changes to release monitor code, plan Markdown, manifest/list bytes,
toolchain pins, image tags, newest two images or container use require
**a new reviewed proposal**. At deletion time, the tool recomputes
current Docker classifications, verifies that every image/tag remains
eligible, refuses newly attached aliases, then checks the release
sources again immediately before each `docker image rm`. A rejected
candidate aborts the entire operation rather than silently skipping
it after some other image has been removed.

This is deliberately stricter than the previous trusted-operator
`retire LIST`; it is **not** an unattended garbage collector.
Dynamic code-assembled image tags still need the separate product's
reviewed source guard. There is no `--unsafe` switch to bypass
pin coverage in an AI-driven cleanup.

The manifest must be an owner-controlled regular file, must list at least one
current release-code source and must be explicitly reviewed complete.
The tool verifies exact source SHA-256, rejects missing/symlinked/stale or
duplicated source paths, and requires that every literal image-looking tag or
digest in those declared source files appears in `pins`. A generated or
concatenated image reference is **not discoverable** by this generic scan:
the owning project's source guard must enumerate it and attest the full set.
Without that proof, `--write` is refused and no images are deletion-qualified.
A written list is still only a candidate: image/container/rollback identity,
private receipts and the owner's explicit ordinary `retire` decision must be
independently verified just before mutation. No prune, daemon, timer or
automatic image deletion is implied.
