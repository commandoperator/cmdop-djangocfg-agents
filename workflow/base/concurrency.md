# Resource-aware execution and concurrency

**Lock the resource, not the workflow.** Independent work runs at the same time when the machine has the budget. A
block is allowed only with a concrete technical reason, a named resource and an owner; "another task is running" is
not a reason. This page is the standard; a project names its own locks, budgets and hosts in its custom layer.

## Classify by what the operation does

Classify each stage by its real resource profile, not by its name: an HTTP call to a local model is heavy, the same
call to a provider is not.

| Class | Examples | Policy |
|---|---|---|
| External API | a speech, image or LLM provider | parallel within the provider's concurrency, rate and quota limits; never holds a local render or build slot |
| Lightweight | reading files, status, validation, preparing JSON | no lock at all |
| Network I/O | downloads, rsync, cloud drives | bandwidth limit when measured contention exists |
| CPU-heavy | ffmpeg, transcoding, builds, test suites | a slot from the host's CPU and RAM budget |
| GPU-heavy | 3D render, a local model | a slot from GPU and VRAM, only on a host that has a GPU |
| Memory-heavy | large models or datasets | a slot from the RAM budget |
| Shared-state mutation | migrations, a catalogue write, a release, a claim file | a narrow lock on that one resource, held only for the write |
| Exclusive | genuinely incompatible system operations (a swap of a deployed tree, an image tag rebuild) | exclusive, with the reason written beside the lock |

## Rules

The [worktree budget](multi-agent-lanes.md) bounds new task checkouts, not
independent lightweight work. Serialize lane admission/claim/create only;
do not turn the cap into a machine-wide execution lock.

1. **Narrowest resource.** Lock one file, artefact, record, directory, device, image tag or publication, never the
   whole workflow. Prefer a key-scoped database lock (an advisory lock on a key, a row lock) or a per-item file lock
   over a machine-wide one.
2. **Per stage.** A multi-stage job takes and releases its resources stage by stage; nothing is held across a wait
   it does not need. The usual order:
   1. prepare and validate the inputs (no lock);
   2. reserve the operation: a unique id and a reservation record, before any paid call;
   3. the external call, holding only the provider slot;
   4. store the result in the job's own isolated storage;
   5. acquire local resources (a render slot from the budget);
   6. process locally;
   7. register the result with a short atomic write (the catalogue or registry lock).
3. **Budget, not a global "one at a time".** Heavy local work is admitted against the host's budget: cores, RAM and
   memory pressure, swap activity, GPU/VRAM, free disk and I/O, the declared limits of the containers already
   running. Thresholds are configured per host and come from measurement, never from a universal guess. When the budget
   allows, two heavy jobs run together.
4. **Paid external calls.** Keep the provider's concurrency and rate limits, quota control, an operation id,
   idempotency keys where the provider has them, an immutable result with its receipt, and credentials mounted only
   where the call runs. **A paid request whose outcome is uncertain is never retried automatically**; it is reconciled
   against the provider's record first.
5. **Locks release on every exit.** Success, error, cancel, signal and a crashed launcher (an advisory file lock dies
   with its process; a container it started does not, so the container carries the job id and is reaped or recorded).
6. **Machine-readable owner.** Every lock records the resource, the reason, the owner (process identity, session or
   job id), the stage and the start time. Status output shows for each job its stage, the resources it holds, what it
   waits for, the owner of the conflicting lock and how long it has waited, so an agent can say why, not "busy".
7. **Interactive first.** A person's interactive operation has priority over background work when both wait for the
   same budget; running work is not interrupted to make room.
8. **Extend, do not add.** Use the existing queues, schedulers, locks and monitors; a new scheduler or monitor needs a
   reason the existing ones cannot serve.

## Never block because

- another workflow is running, or another agent is working in the project (two writers are kept apart by **files**,
  claimed per path, not by the project);
- a render, build or ffmpeg is running, when this stage needs none of its resources;
- a network request is in flight;
- a shared `render.lock` (or any global lock) exists for unrelated reasons;
- another task is waiting.

## Serializations that are justified (keep them, and write the reason beside them)

- A measured machine limit, such as the number of dev servers a small laptop holds before it swaps.
- One image build per project at a time when a second build in the same context failed; different projects may build
  in parallel within the host budget.
- A deploy that swaps a deployed tree; a release per version; a scheduler leader.
- Gates run once per batch, at the end: it saves the machine and the result is the batch's.
- Owner-gated actions (a production rebuild, a deploy, a release): the gate is a decision, not a lock, and is written as
  such.

## Accept a change to a lock with tests

- An external-API stage runs while a heavy local job holds its slot.
- Two independent jobs do not block each other; two jobs writing the same resource are coordinated.
- Heavy jobs respect the budget (a third job waits with a stated reason when two fill it).
- Lightweight operations stay available while the heavy slot is taken.
- Errors, cancels and signals release every lock; a crashed launcher's container is detected.
- No lost data, no corrupted artefact, no duplicate paid request.

## Audit an existing project

List every lock, lease, claim, "one at a time" rule, queue and container limit with: the resource it protects, the
scope it holds (whole workflow or one stage), whether the reason is written, and the narrower scope. Fix the
over-broad ones in the project; write the justified ones' reasons beside them; remove duplicated copies of the same
rule so one page owns it.
