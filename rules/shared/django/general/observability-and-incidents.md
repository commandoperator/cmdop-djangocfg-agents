---
title: Observability and Incident Response
status: current
version: "2.1"
audience: backend, platform, support, agents
last_reviewed: 2026-12-22
---

# Observability and Incident Response

Observability answers five questions: **what failed, who was affected, where
the work stopped, whether retry is safe, and how recovery can be verified.** A
log that answers none of them is noise. Which log store this service has, and
the commands to read it, are in `@rules/custom/README.md`.

## Structured events

Emit stable event names and fields for the request, job and provider lifecycle
rather than relying on prose search. Include timestamp, environment, subsystem,
operation, outcome, duration, and a safe correlation identifier.

For tenant-owned work include a **non-secret** tenant reference, and only when
the logging policy permits it.

**MUST NOT** log authentication headers, raw API keys, webhook signatures,
payment secrets, full sensitive payloads, or model and prompt content by
default. **Redaction happens before the line is written**, not before it is
read — a redacting log viewer protects nobody once the bytes are on disk.

**AVOID** logging the same exception at several layers unless each event adds a
distinct lifecycle fact. Three copies of one traceback make an incident look
like three.

## Where logs go (django-cfg projects)

The standard from django-cfg 2.3.392. The container's stdout is the record.

- **PREFER** one JSON object per line on stdout, which is the default off a
  terminal. **AVOID** a log file: there is no `django.log` unless
  `DjangoConfig.logging.dir` / `DJANGO_CFG_LOG_DIR` is set, and then outside the
  project tree. The one default file is a small bounded `djangocfg/monitor.log`
  (10 MB x 5) in `/var/log/<app>` or the per-user state dir, if writable; when
  neither is, events stay on stdout and one warning is logged.
- **MUST NOT** write logs or caches inside the project tree, and **AVOID** a
  `/app/logs` mount or a `logs/` folder in a Dockerfile or compose file. The
  `<cwd>/logs` and `<cwd>/.cache` fallbacks no longer exist; a mount only hides
  that nothing is written there.
- **PREFER** `logging.getLogger(__name__)`. **AVOID** `get_logger` /
  `DjangoLogger`: removed, no alias.
- **Retention is Docker's.** **MUST** give every service a `logging:` block with
  `json-file` and `max-size` / `max-file` (recommended `50m` x `10`). Docker's
  default has no limit, and a size cap on a busy service holds hours, not days.
- **Browser errors** (devtools) arrive at `POST /cfg/monitor/ingest/` as flat
  JSON lines on the logger `django_cfg.monitor.frontend`: bounded body and rate,
  repeats counted instead of logged. **Since 2.4.1 they are also stored**, one
  row per signature by `modules.django_frontend_errors` (app
  `django_cfg_frontend_errors`; count, first and last seen,
  latest url, message, stack), on by default. **MUST** run `migrate` after the
  upgrade; `FrontendErrorsConfig(enabled=False)` opts out. **PREFER** the admin
  changelist or the MCP tools `frontend_errors_top` / `frontend_errors_recent`
  over the container log for "what breaks in the browser". **MUST** set
  `DJANGO_CFG_MONITOR_CLIENT_IP_HEADER` to the header of **your own** proxy
  (`CF-Connecting-IP` behind Cloudflare); unset, every limit keys on the proxy's
  address. **AVOID** trusting the first `X-Forwarded-For` entry. The real-IP header and the throttles are a
  pair: a call from inside (server rendering, a worker) has no such header, so `REMOTE_ADDR` is the calling
  container. **MUST** give each internal caller a fixed address or credential and exempt it or give it its own
  budget; otherwise every user behind that caller shares one limit.
  A signed-in user appears as `user_id` (primary key only, never an e-mail or a
  name); say so on the privacy page.
- **Read events** with
  `docker logs <container> 2>&1 | python manage.py monitor_tail --stdin [--user ID --fingerprint HEX --session ID -n N]`.
  **AVOID** reading a file that this service does not write. The framework's logging
  documentation carries the commands and the adoption checklist.

## Know what your log retention actually is

**A log store with a retention window is not an event store.** Where server-side
evidence is only the container log, an exception that scrolled out of the window
is **gone** — there is no query language over it and no way to recover it.

Two rules follow, and they are the most practically important on this page:

- **Treat it as a constraint on how much a single line must carry.** If you
  cannot go back and join against another record, the line has to be
  self-sufficient: what operation, what outcome, which correlation id.
- **Never treat the absence of a log line as proof that nothing failed.** It is
  equally consistent with "it failed before logging was configured", "it was
  logged at a level nobody captures", and "it scrolled away". A zero means *I
  could not see*, until a control in the same query proves otherwise.

Where a durable, queryable event store does exist, know **what it covers**. A
store that receives client-side crashes says nothing about server-side ones, and
reading it as though it covered both produces a confident, wrong all-clear.

## Alerting is notification, not ownership

A standing health signal is worth having, but **alerting is not durable
incident ownership**. Two constraints:

- A failure in the alerting channel MUST NOT affect the request or job being
  observed. Telemetry is a side effect; it never gets to break the work.
- An alert that fires on a single bad sample trains people to ignore it. Alert
  on a sustained condition.
- The same alert text to the same chat is a duplicate, not a second event.
  Suppress repeats at the one send point with a window and one "repeated N
  times" summary, and never fold an amount, an id or a code into "the same":
  `Payment 12000` and `Payment 5000` are two facts. A message that must always
  go out (a one-time code) opts out per call. In django-cfg this is
  `TelegramConfig.dedupe`; see [the capability map](../djangocfg/capability-map.md).

## A process that runs and answers nobody

An ASGI worker can hang with its event loop blocked: it is alive, uses no CPU, logs nothing and answers no request.

- **MUST** have `asgiref` 3.12.1 or later, **PREFER** 3.14.0, in the lock of every ASGI project (`grep -A1 'name = "asgiref"' uv.lock`). With an
  older one a visitor who leaves at an unlucky moment hangs the worker for good; anybody can provoke it from outside.
  Raise it alone: `uv lock --upgrade-package asgiref`.
- With asgiref before 3.14.0 a broken-off request may leave an ERROR line "CurrentThreadExecutor already quit or is
  broken" from Django's `request_finished`. It is noise: with the django-cfg middleware no database connection is lost.
  Raise asgiref to 3.14.0 instead of filtering it: no such line in 162,000 aborted requests.
- **MUST** let the health check make a real HTTP request to the application, with a timeout of a few seconds. A check that
  the port is open or the process exists says nothing here.
- Docker's `healthcheck` only marks the container `unhealthy`. It restarts nothing, and `restart: unless-stopped` acts only
  when the process ends. **MUST** name what does the restart.
- **PREFER** a timer on the host that restarts containers marked `unhealthy`, logs each restart and sends an alert.
  **MUST NOT** mount the Docker socket into a container for this: that is root on the host.
- With several workers a check may reach a healthy one while another hangs. Do not take one good answer for all of them.
- uvicorn's own worker check does not see it: the worker answers the ping from another thread.
- Before the restart, save the stacks if you can (`kill -ABRT` with `PYTHONFAULTHANDLER=1`): a restart erases the cause.

## Health is a column on the row it describes

"Is this connection working" has one owner: the row of the connection. Keep its
last good time, last attempt time, a stable failure code and the count of
failures in a row as columns of that row, written by the code that already makes
the call (the schedule, the webhook and a manual button alike). A second table
that mirrors the same fact will disagree with the first one the day a writer
forgets it. A reader that needs "stale" computes it on read from the last good
time and the expected cadence, so a dead scheduler shows as an old timestamp
without any extra alarm.

## Incident workflow

1. Define the **symptom**, the user impact, the first known time, and the
   affected runtime path — before opening any log.
2. Read the **smallest relevant window** of the most relevant log. Start narrow;
   widening is cheap, and starting wide buries the signal.
3. Correlate HTTP, job, provider and client evidence — without treating absence
   of logs as health.
4. **Separate containment from root-cause repair.** Say which one you are doing.
   Avoid destructive queue or database actions unless explicitly authorized.
5. Verify recovery through the **user contract** plus structured evidence, not
   through the absence of new errors.
6. Record a durable invariant or check only when it prevents recurrence.

**MUST NOT restart everything as a diagnostic experiment.** A restart also
destroys the in-memory state that would have explained the failure — it converts
a diagnosable incident into an unexplained one that will recur.

## Jobs and providers

Record enqueue, start, completion, retry, terminal failure, and the relevant
provider event identity — without sensitive content. An operator needs to
distinguish **queued, running, delayed, duplicate, reconciled and failed** work;
a single "job finished" line distinguishes none of them.

**A success log emitted before commit or before provider confirmation is
misleading.** It will be read as evidence the thing happened.

### Notices must not carry content

A notice to a chat names the thing (kind, project, a short safe label such as a connection's address) and links to the Hub where the person signs in. It does not carry message text. Logs of the bot carry ids and error codes: the Telegram `description` and the request URL (which holds the bot token) never reach a log line, an exception message or a job result. A static test (`apps/notify/tests/test_architecture.py`) scans the logging calls for secret-bearing names.

## Review checklist

- Can one failed workflow be traced across its entry points?
- Do logs distinguish an expected rejection or degradation from a defect?
- Are sensitive fields redacted **before** leaving the process?
- Does any success line get written before the state it claims is durable?
- Is each health fact stored once, on the row it describes?
- Is there a safe verification and recovery path that does not require editing
  data by hand?

## An answer's step trail

A trail that explains an automated answer ("why this answer?") is an event log with
one narrow text exception: a scrubbed stated reason and the titles of the owner's own
content, kept 30 days and shown only to the people the department names.

- Store steps as ids, counts, code words and that scrubbed text. Never hidden
  reasoning, message bodies, addresses, raw tool output or prompts.
- Apply the privacy level when a step is **added**, not when it is read.
- Write the trail once, in `finally`, so a failed or cancelled answer still has one;
  a fault in the recorder is logged by code and never fails the answer.
- Join the header (outcome, cost, model) from the subject's own row; never copy it.
