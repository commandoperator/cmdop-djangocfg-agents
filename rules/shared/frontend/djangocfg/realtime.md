---
title: "@djangocfg/realtime"
status: current
version: "2.0"
audience: frontend, agents
last_reviewed: 2026-11-23
---

# `@djangocfg/realtime`

The browser half of django-cfg realtime: one lazy WebSocket per tab,
reference-counted topics, replay after a reconnect, refetch on a gap. Public
docs: `features/modules/django-realtime/frontend` on docs.djangocfg.com. The
server half: [`../../django/djangocfg/realtime.md`](https://github.com/commandoperator/cmdop-djangocfg-agents/blob/main/rules/shared/django/djangocfg/realtime.md).
Push data in general: [`../general/state-and-data.md`](../general/state-and-data.md)
("Read-model store for push data").

| Import | For |
|---|---|
| `@djangocfg/realtime/react` | `useTopic`, `useRealtimeState`, `useRealtimeClient` |
| `@djangocfg/realtime/debug` | `RealtimePanel` (`@import "@djangocfg/realtime/styles"` after `ui-core/styles/full`) |
| `@djangocfg/realtime/testing` | `createMockServer()` for tests and stories |
| `@djangocfg/realtime` | the framework-free client, for code outside React |

## Rules

**MUST NOT** open a WebSocket by hand (`new WebSocket`, `partysocket`,
`centrifuge`, a custom hook). *Why:* the client already does auth, origin,
backoff, keepalive, replay with `since` and the close-code policy, over one
socket per tab; a second socket doubles connections and skips all of it.
*How:* `useTopic`, or `createRealtimeClient` outside React.

**MUST NOT** mount a `RealtimeProvider`. *Why:* `BaseApp` already mounts it
inside its QueryClient and `AuthProvider`, with the QueryCache bridge; a second
one is a second client and a second socket, and its hooks read the wrong
context. *How:* configure it through
`BaseApp`'s `realtime` prop (`{ url, apiUrl, path, onGap, onIssue }`, or `false`).

**MUST** subscribe with the generated topic builders:
`useTopic(ordersTopic({ orderId }), onEvent)` from the group's `realtime.ts`.
*Why:* the event is typed and checked against its zod schema in development,
and a renamed topic fails `tsc` instead of going silent. *How:* `make gen`
after a topic changes; never write `` `orders:${id}` `` in a component.

**SHOULD** let a cached read refresh itself instead of folding an event into
local state. *Why:* REST stays the source of truth and applies its own
permissions; a refetch cannot drift from it. *How:* ask for
`@invalidated_by("topic")` on the backend GET view and run `make gen`. The
generated query then carries the concrete topic names in
`meta.realtimeTopics`; `BaseApp` keeps each topic subscribed while such a query
has an observer, and invalidates the query on a message, a gap and a fresh
subscription going live. The page writes no code: no `useTopic` just to
refetch, no hand-written key match. `useTopicRefresh`, `isKeyForTopic` and
`topicsInKey` are deleted with SWR.

**MUST** refetch on a gap, never fold events as the only copy of the data.
*Why:* `recovered: false` means messages were lost (history trimmed, a new
epoch, the bus trimmed); the events you have are incomplete. *How:* a tagged
query is invalidated on a gap by `BaseApp`. A `useTopic` subscription without
its own `onGap` falls back to the provider's, which invalidates the queries
tagged with that topic; state built from events refetches its REST source in
`onGap`.

**SHOULD** read connection and topic state from the store, not from the
socket. *How:* `useRealtimeState()` (phase), `useRealtimeState(s =>
s.topics[name])` (a slice; return a value already in the snapshot, never a new
object), and `RealtimePanel` for debugging, mountable as a `@djangocfg/devtools`
custom tab.

**MUST NOT** add your own reporting for socket drops or retries. *Why:* the
client reports what a person has to fix (4401/4403/4500, five failed
handshakes in a row, a `sub_err` forbidden/invalid/unknown_topic, a protocol
`error`, a dev schema failure) through `onIssue`, and `BaseApp` sends it to
`@djangocfg/devtools`; 1006/1011/1012/1013 drops and 4419 refreshes are normal
and never reported. *How:* read issues in the devtools monitor; pass
`realtime.onIssue` only for an extra sink.

## Traps

- **No socket appears.** Nothing subscribed. The socket is lazy by design: no
  `useTopic` and no mounted query with `meta.realtimeTopics`, no connection.
  A tagged query is missing when the view has no `@invalidated_by`, the tree
  was not regenerated, or the hook runs on a QueryClient other than
  `BaseApp`'s.
- **The sender refetches its own write.** `BaseApp` installs the
  `X-Realtime-Cid` provider in `@djangocfg/api`'s shared slot, and every
  generated tree sends through its `djangoFetch`, so generated writes carry the
  header. A transport that does not go through `djangoFetch` (a hand-written
  `fetch`, an SSE adapter) adds it itself on writes, from `getRealtimeCid()`.
- **A selector that builds an object** re-renders on every frame.
- **The frame log is empty.** It records only while a `RealtimePanel` is
  mounted; that is deliberate, not a bug.
- **4429** is not terminal: the client waits 30 s plus jitter and retries.
- **Tests and stories** run on `createMockServer()`
  (`drop`, `trim`, `bumpEpoch`, `restart`, `closeAll`), not on a live backend.
