---
title: Logging at the call site
status: current
version: "1.0"
audience: backend, agents
last_reviewed: 2026-11-18
---

# Logging at the call site

django-cfg configures the whole logging path (one handler, one format, repeats collapsed,
secrets masked, third-party libraries quiet). Your code only has to log well. Nothing here
needs a logging config in the project.

- **Use `logging.getLogger(__name__)`.** No wrapper, no second logger library.
- **No `INFO` (or lower) inside a loop or per row.** Count in the loop, log one summary line
  after it. A per-row line at scale is the single largest source of noise; the collapse filter
  hides repeats but cannot know which row mattered.
- **No log-and-raise.** Either handle the error (and log it once, where it is handled) or let
  it propagate to the layer that owns the decision. Logging at every layer prints one failure
  three times.
- **No `print` in library code.** `print` bypasses level, format, redaction and collapsing.
  Management commands and CLI scripts may print their own output. Enforced by ruff `T201`.
- **Lazy arguments, never an f-string:** `logger.info("fetched %s rows", n)`. The string is not built
  when the level is off. The collapse key is the formatted line, so a line repeats only when it is
  identical; pass `extra={"collapse_key": "..."}` when the arguments are noise and the line must fold. Enforced by ruff `G004`.
- **Do not add a request id by hand.** django-cfg sets one per request (the trusted
  proxy's `X-Request-ID` if well-formed, else generated), echoes it in the response
  header and puts `request_id` on every JSON line, RQ jobs included. Quote it in a
  bug report; do not format it into the message.
- **Secrets and personal data are not arguments.** Fields named `password`, `token`, `secret`,
  `authorization`, `cookie`, `api_key` are masked in `extra`, but a secret inside the message text
  is not found. Log an id, not the payload.
- **ERROR means someone should look.** ERROR is never collapsed, so a loop that logs ERROR per
  item floods the stream. Log one ERROR for the batch with the count, the first failure's
  exception and `extra={"failed": n}`.
- **`extra={"no_collapse": True}`** opts a record out of collapsing, for a line that must repeat.
- **Collapse is per process and per 60 s window.** N workers each print the first line, and the
  repeat count (`repeated N times`) arrives with the next record of that line. A new traceback
  (other exception type or other innermost frame) always prints, so one handler catching two
  different errors is two lines.

Diagnose a noisy service with `docker logs <c> 2>&1 | python manage.py log_noise --stdin`.
