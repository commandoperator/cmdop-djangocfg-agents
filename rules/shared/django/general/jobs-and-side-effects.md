---
title: Background Jobs and Side Effects
status: current
version: "2.0"
audience: backend, platform, agents
last_reviewed: 2026-12-11
---

# Background Jobs and Side Effects

A queue makes work asynchronous; **it does not make it exactly once.** A job can
be delayed, retried, duplicated, or executed after a newer state exists. Every
rule here follows from that one sentence. The project's queues, workers and
schedules are in `@rules/custom/README.md`.

## The job contract

- **Queue a small identifier and immutable input** — not a live model instance,
  a request object, a credential, or a large mutable payload. A serialized model
  is a snapshot that was already stale when it was written.
- **Commit the intent before enqueueing.** Use a post-commit hook when a
  transaction creates the record the job consumes.
- **The task reloads its state and re-validates the transition** before acting.
  The world moved between enqueue and execution; a job that trusts its arguments
  is asserting that it did not.
- **The task calls an idempotent service method.** Keep the task thin so the
  behaviour is testable without a worker.
- **Repeated execution MUST NOT duplicate** a charge, an email, a provisioning
  action, a counter, or a notification. Use unique records, state checks,
  idempotency keys, and the provider's own idempotency support.
- **Separate a retryable failure from a terminal one.** A network timeout should
  retry; a validation or authorization failure should not, and retrying it just
  burns the queue. Log enough structured context to diagnose the outcome without
  logging secrets or user payloads.

## Inspecting RQ without changing jobs

Check the installed RQ version and registry implementation before a
deployment census. In RQ 3.0.0 use `registry.get_job_ids(cleanup=False)`
and `registry.get_job_count(cleanup=False)`. Both methods default to
cleanup. The registry's `.count` property and `len(registry)` also run
cleanup. Even a truth test can call `__len__`. Finished cleanup removes
expired members with `ZREMRANGEBYSCORE`. Keep housekeeping separate.
Review `Queue.get_job_ids()` independently. Its signature differs.

Worker discovery has a separate side effect in RQ 3.0.0. For a read-only
census, avoid `Worker.all()` and `Worker.find_by_key()`. The latter calls
`SREM` on `rq:workers` when the worker hash is missing. Read the reviewed
worker set with `SMEMBERS` and each worker's state with `HGET`. A missing
state can also mean an existing hash lacks that field. Check `EXISTS`
when the distinction matters and report uncertain observations if keys
change between reads. Preserve stale members for separate housekeeping.
Test with a live worker, a missing hash and a hash without a state field.

Compare identities per queue and state before and after the operation.
Account for waiting, started (including execution IDs), scheduled,
deferred, failed and cancelled work. Equal totals can hide replacements.
Track Finished results separately against the configured `result_ttl`.
They can expire naturally. Use durable application receipts to establish
completion and investigate unexplained drift.

Test the census source with negative cases for omitted or enabled cleanup,
implicit counts, explicit `cleanup()` and Redis removals. In an isolated
Redis fixture, include an expired Finished member and compare raw queue
order, registry members and scores before and after inspection. Keep
destructive controls in that fixture.

## Scheduled work

A scheduled function MUST be idempotent and safe when a run overlaps its
predecessor or the worker was down and several fire at once.

**One `manage.py rqcron` per project runs every schedule** (django-cfg 2.4.0,
RQ native cron; `rqscheduler`, `rq_scheduler_status` and rq-scheduler are gone).
A second `rqcron` is a standby, never a second scheduler.

- **Recurring jobs keep one queued copy.** A due run whose previous copy still
  waits or still runs (heartbeat under 120 s) is skipped and the next run is
  booked. Do not work around it with your own re-enqueue loop; a job that must
  run on every tick while a copy is pending is a design error.
- **Schedules are rebuilt from config at every `rqcron` start.** Editing,
  commenting out or removing an entry in `RQConfig(schedules=[...])` takes
  effect when `rqcron` restarts, and only then: restart it in the same deploy.
- **Cron strings are UTC.** Interval and cron entries resume from the run
  history after a restart instead of all firing at once.
- **`rqcron` also moves delayed jobs** (`enqueue_in` / `enqueue_at`,
  `Retry(interval=...)`) for every queue in `RQ_QUEUES`, so a worker needs no
  `--with-scheduler`. With `rqcron` down, delayed jobs wait too.
- `rqcron --list` prints the registered schedules and the ones it refused
  (unknown queue, import error).

## Queues and workers: a long job never shares a worker with a short one

One RQ worker runs one job at a time across every queue it serves; queue
priority only picks the next job. In one product (2026-11-12) one worker served
`high` and `low`; a 13-minute LLM batch, then a country import, held it while the
30 s takedown head waited in `high` (789 s stale, container unhealthy).

- **MUST:** a long job (an LLM batch, an import, a crawl, anything that can run
  past a minute) gets its own queue and its own worker container. Never put it
  on the shared worker.
- **MUST:** a latency-bound queue (heads, reapers, probes: seconds each) gets a
  worker that serves only that queue. Another worker may also serve it; the
  dedicated one is what guarantees it.
- **Healthcheck of `rqcron`: the alive-file one-liner,
  `django_cfg.modules.django_rq.cron.HEALTHCHECK_CMD`.** `rqcron` touches
  `/tmp/rqcron.alive` (env `RQCRON_ALIVE_FILE`) every loop; the check reads its
  age with plain Python, no Django. **MUST NOT** use `rq_cron_status` as a
  container healthcheck: it boots Django (10-30 s on a busy host) and fails a working
  container on timeout.
- **Diagnose by hand:** `python manage.py rq_cron_status [--queue Q] [--max-wait S]`
  exits 1 and names the case: `cron_dead` (no live `rqcron`, or no heartbeat for
  `--max-heartbeat-age`) or `starved` (cron runs, a queue waits longer than
  `--max-wait`, and the line says which job holds which worker). Check it before
  restarting `rqcron`: a restart does not free a busy worker. Name only declared
  queues: an unknown `--queue` exits 1.
- **IndexNow** runs minutes per run: `IndexNowConfig(queue="cache")` puts the
  built-in schedule on the long-job queue (declare it in `django_rq.queues`).

```yaml
# compose: the latency-bound worker and the long-job worker are separate processes
app-rq-high:      { command: ["python", "manage.py", "rqworker", "high"] }
app-rq-describe:  { command: ["python", "manage.py", "rqworker", "describe"] }
app-rq-cron:      # exactly one per project
  command: ["python", "manage.py", "rqcron"]
  healthcheck:      # = django_cfg.modules.django_rq.cron.HEALTHCHECK_CMD
    test: ["CMD-SHELL", "python -c \"import os,sys,time; sys.exit(time.time() - os.stat(os.environ.get('RQCRON_ALIVE_FILE', '/tmp/rqcron.alive')).st_mtime > 90)\""]
```

**AVOID** letting a management command quietly become a second scheduler. An
operator-run command is a deliberate act; the same logic on a cron is a system,
and a system with two schedulers double-runs.

## A user-pressed job

A button that starts work (a "sync now") MUST be safe to press twice and from two
tabs. The single flight is a cache key taken with `cache.add(key, value, ttl)`: the
second press finds the key and joins the first instead of queueing again. A job
that finds its own guard held MUST report that and return; it MUST NOT wait for
it, because a worker that sleeps on a guard is a worker no other job can use.
Give the key a time-to-live so a dead worker's guard ends by itself, and do not
treat the key as the record of what happened: the record is a column on the row
the job changed.

## External providers and webhooks

Treat a provider call as an **unreliable boundary**.

- **Authenticate the callback and verify its signature before parsing any
  business meaning from it.** A webhook body is attacker-controlled until
  proven otherwise.
- **Record the provider event or idempotency key**, so a redelivery is
  recognised rather than reprocessed.
- **Reconciliation is the authority when the provider owns the final state.**
  Billing is the clearest case: a successful checkout *response* does not make a
  subscription active — the reconciled webhook does. Code that grants access on
  the response grants it on an outcome the provider may still reverse.

**MUST NOT** perform slow, non-idempotent network work while holding a database
transaction. Persist the intended transition, call the provider outside the
transaction, then record the authoritative result or failure.

### A notifier is a queue of rows, and the job is a nudge

For a sender such as a notification app: **the rows are the queue**; an RQ job only wakes the sender, and a periodic sweep finds any row whose nudge was lost. Therefore:

- Claim with `select_for_update(skip_locked=True)`, set a **lease** (`sending` plus `claimed_at`), and give the lease back after minutes. Delivery is at-least-once; say so.
- **Re-validate at send time**: the bot is on, the chat is active, the person still has the seat, the subscription still stands. A decision made when the event happened is not enough.
- **Every notice has an expiry.** A stale "reply ready" is dropped, never sent late; a failure notice lives a day, not a week.
- **A burst becomes one message** (a coalesce key inside a short window), held notices become **one digest** at the end of quiet hours, and quiet hours are evaluated in the **chat's IANA zone, never UTC**. Failure kinds pass quiet hours.
- **Respect the provider's limits in the sender**: a global token bucket, a gap per chat held in the database, `retry_after` honoured without charging an attempt, a 403 turning the link dead and dropping what waits.
- No transaction is held across the provider call; the job argument is an id or a fixed code, never message text.

## Review checklist

- Can this task run **twice**, and run **late**, safely?
- Is it enqueued only after the state it consumes is committed?
- Are queue choice, timeout, retry behavior and failure observation explicit?
- Does a webhook authenticate and reconcile rather than trust the payload?
- Does any provider call happen while a transaction is open?
