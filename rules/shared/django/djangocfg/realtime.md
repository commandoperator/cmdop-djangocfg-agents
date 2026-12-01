---
title: Realtime (WebSockets) — django_realtime
status: current
version: "2.0"
audience: backend, platform, agents
last_reviewed: 2026-11-20
---

# Realtime: `django_cfg.modules.django_realtime`

Push to the browser goes through one module: topics declared in Python,
`publish()` from sync code, one WebSocket per tab served by the project's own
uvicorn. Public docs: `features/modules/django-realtime/` on docs.djangocfg.com
(source `~/djangocfg/projects/solution/frontend/apps/docs/content/`). The
browser half: [`../../frontend/djangocfg/realtime.md`](https://github.com/commandoperator/cmdop-djangocfg-agents/blob/main/rules/shared/frontend/djangocfg/realtime.md).

## Rules

**MUST** declare every topic in the owning app's `realtime.py`, with
`topic(...)`. *Why:* it is autodiscovered like `admin.py`, feeds the OpenAPI
`x-realtime` metadata and the dedicated realtime adapter, and a broken declaration fails at
import instead of at a subscription. *How:* one module per app; import the
`Topic` objects from it where you publish. Never build a topic name from a
string in a view.

**MUST** give every topic an explicit `allow(user, **params)`, and set
`anonymous=True` only on a topic whose events any visitor may see. *Why:*
without `allow` every signed-in user may subscribe, which leaks per-user and
per-object events silently. *How:* a plain sync function next to the topic; it
may use the ORM (it runs in the hook pool). For a topic that really is open to
every signed-in user, write `allow=lambda user: True` so the choice is visible.

**MUST** publish only through `publish()`, `broadcasts(Model, topic)` or
`touch()`, and only after the commit. *Why:* they validate the event, raise on
an unknown topic, and wait for `transaction.on_commit`; a rolled-back write
then sends nothing. *How:* keep the default `on_commit=True`. Use
`broadcasts()` for model changes (one hint per topic per transaction),
`touch()` after `update()` / `bulk_*` / raw SQL, `suppress()` around imports.
Never write to the `rt:*` Redis keys or call the backend directly.

**MUST** treat an event as a hint; REST stays the source of truth. *Why:* a
gap (`recovered: false`) drops events by design, and the REST endpoint applies
its own permissions again. *How:* default to the empty `Hint` event. A payload
carries only what every subscriber may read through REST; the client refetches
on a gap.

**MUST** test publishes with `realtime_outbox` and sockets with
`WebSocketDriver` (it runs `allow` and the authenticators inline).
*Why:* no server, no Redis, and `TestCase` data stays visible. *How:* inside a
`django_db` test wrap the code in `captureOnCommitCallbacks(execute=True)`, or
the outbox stays empty. Test `allow` as a plain function.

**MUST NOT** touch the ORM from async code: not in the socket path, not in an
async test body. *Why:* async ORM calls run on another thread, outside the
test's transaction (Django #32409), and on the event loop they block every
socket of the process. *How:* ORM work belongs in `allow` and the
authenticators, which the module runs in its own thread pool; create test data
in the sync part of the test.

**MUST NOT** add Channels, Centrifugo, or a hand-written WebSocket endpoint or
consumer. *Why:* each earlier attempt failed on a second system with its own
identity (a process, a token, a config format); this module keeps identity,
permission and config inside Django. *How:* a need the module does not cover
is a change to `django_realtime` upstream, with tests and docs.

## Where it bites

- **`@invalidated_by` on a GET view is how a page refreshes.** The generated
  React Query query carries the topic names in `meta.realtimeTopics`, and
  `BaseApp` refetches it on each hint; the hint is not a second REST data
  layer. A `{param}` in the pattern must be a path parameter of that GET, or
  `make gen` stops: see
  [`../general/api-contracts-and-codegen.md`](../general/api-contracts-and-codegen.md#what-the-typescript-client-reads-from-a-view).
- **`enabled` outside DEBUG needs `redis_url`** (`django_cfg.E050`): the memory
  backend is per process, so a publish from an RQ worker never reaches a
  socket.
- **Run flags are part of the contract**: `--ws-max-size` equal to
  `max_frame_bytes`, `--ws-per-message-deflate false`,
  `--timeout-graceful-shutdown`, and a `stop_grace_period` 5 s longer. See the
  public deployment page.
- **A frontend on its own host goes in `allowed_origins`.** A host listed
  only in `ALLOWED_HOSTS` is not a trusted origin: a page from it gets close
  4403. List every frontend origin (`https://app.example.com`) explicitly.
- **A replay has to fit the send queue**: `default_history`, and a topic's own
  `history`, must be at most `send_queue - 8`, or the config refuses to load.
  Raise `send_queue` rather than cutting history to fit.
- **Do not kick sockets by hand on logout or a password change.** accounts
  sends `user_sessions_revoked` on refresh-token logout, `logout_all` and any
  save that changes `tokens_valid_after`; realtime closes those sockets (4419,
  the client refreshes and reconnects). A new way to revoke sessions sends the
  same signal.
