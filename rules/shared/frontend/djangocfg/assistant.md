---
title: "The site assistant, A to Z"
status: current
version: "1.0"
audience: backend, frontend, agents
last_reviewed: 2026-11-11
---

# The site assistant, from A to Z

One recipe for every project: a chat that knows the product, streams its answer, keeps
sessions, dictates, plays sounds, and looks the same on a wide screen, a tablet and a
phone. It is **three pieces we own**, and a project writes only the part that is its own.

| Piece | Where | Who writes it |
|---|---|---|
| Browser: `@djangocfg/widget-chat` (transcript, composer, store; and, as the subpaths `./wire` `./session` `./shell` `./assistant`, the session layer, stream, panel, dictation, sounds and 17 locales) | npm, source in `djangocfg/projects/solution/frontend/widgets/chat` (the package `@djangocfg/widget-assistant` was folded into it on 2026-11-10) | **us, once.** A project never forks it or copies it. |
| Server plumbing: the agent plane `django_cfg.modules.django_llm.agent` (`RunDriver`, `stream_agent_run(wire="widget")`, `price_run`, `convert_history`, limits) and the chat kit `agent.chat` (tables, kind, service, HTTP routes) | PyPI `django-cfg` | **us, once.** |
| The product's server: a Django app with threads, messages, tools, payloads and policy | the project | **the project.** Domain only. |

The package's own pages are the detail: `widgets/chat/@docs/assistant.md` and its `assistant-*.md` pages (wire
contract, session, shell, server, troubleshooting). This page is the order of
work and the decisions around it. If it disagrees with the code, the code wins; fix
this page in the same commit.

## 0. Decide first (five answers)

1. **Who may chat.** Signed-in only (`requireAuth` on the frame: a guest sees the widget's
   own signed-out view with a Sign in button, no code of yours), or anonymous too
   (`visitorToken`, no `requireAuth`, no list of sessions, a menu with "New chat" only).
2. **What it can do.** Its tools, and which of them show the user a card. Each card is a
   `kind` (`citations`, a film, a document patch) the browser must know how to draw.
3. **What it costs.** Model chain, wall-clock cap, per-turn tool limit, and the user's
   daily caps. Caps belong to the **user**, never the thread: a new session must not
   reset them.
4. **What it may see.** The per-turn `context` the page sends (current page, document).
   Public chat never reveals tool names, arguments or results.
5. **Where it lives in the UI.** The frame decides, from `dockFrom` (default 1280, a host passes nothing): a docked
   column that narrows the page from that width, a floating window bottom right (tablet) or a full-screen
   sheet (phone) over the page below it. A project renders no dock and no media query of
   its own. One chat stays mounted across navigation. The host passes `onOpenChange={setOpen}`: the frame binds ⌘J / Ctrl+J (not Esc) and the button's tooltip shows it. `createAssistantUi` restores a remembered "open" only from `restoreFrom` (1280) px, so a reload in a narrow window never opens a full-screen chat.

## 1. Server (Django, ASGI, Redis): the chat kit

Since django-cfg **2.3.389** the server half is a library, `django_cfg.modules.django_llm.agent.chat`
(source and pages: `django_llm/agent/chat/@docs/`, start at `README.md`, the checklist is `wiring.md`, the
copy-paste recipe `chat-app.md`). A project does **not** write threads, messages, the run loop, the stream
view, the error format or the reaper again. It writes only what is its own:

1. **Tables.** Subclass `AbstractThread` and `AbstractMessage` in the host app (pin `db_table`,
   `related_name="messages"`). A session is a thread row; no archive, no public delete; `seq` and `client_id`
   rules and the one-running-answer constraint come from the base.
2. **A kind.** `register(ChatKind(name, prompt_version, models chain, build_instructions, build_tools,
   make_deps, payload_kinds, context_schema, limits))`. Tools return `ToolReturn(return_value=..., metadata=payload)`;
   a card may name only ids a tool returned in this run; text that tools bring back is data, not instructions.
3. **A service and routes.** One `ChatService(Thread, ChatPolicy(...))` (cap, model chain, stale window from the
   project's settings) and `urls(service, operation_id_prefix=..., tag=..., permission_classes=[...])` under the
   API prefix. The kit gives the four endpoints, problem+json errors, a versioned `trace` (TraceDoc v1, `steps`; 2.3.400 replaced `tool_calls`), the kill
   switch and daily token budget (`ChatPolicy.available` + `TokenBreaker`), a titles helper, admin mixins and an
   optional markdown knowledge base. Caps belong to the **user**, never the thread: the kit counts them across
   threads, so a new session cannot reset them.
4. **Housekeeping.** Schedule `chat_reap` every minute or two and `chat_prune` nightly; `django_llm` in
   `INSTALLED_APPS`.
5. **Edge and approved stream origin.** Never cache or buffer the
   chat stream; use an exact Cloudflare cache bypass and preserve
   cancellation/reconnect. An explicitly protected public
   `https://api.<domain>` may serve the browser stream directly if
   JWT/session/tenant permissions, credentialed CORS/Origin,
   cookie CSRF when applicable, quotas/spend, SSE framing and
   refresh/logout have real client tests. For an intentionally
   closed API, choose a single reviewed unbuffered site BFF or
   exact gateway route ([closed-API browser calls](api-and-others.md#browser-calls-when-the-api-is-closed)).
   No blanket Next rewrite, public operator tool or unbounded
   inference is authorized by either transport.
6. **Tests.** Offline with `chat.testing` (`scripted`, `Conversation`, `free_pricer`, `parse_sse`,
   `assert_on_wire`); live scenarios with the `live` marker (`ASSISTANT_LIVE=1` and a key). Keep a committed copy
   of the wire fixture if the project asserts frames itself.

The wire is fixed (`run` first; `status`; `text_delta`; `reasoning_delta`/`reasoning_end`; `ui_payload{kind,
data}`; exactly one `done` or `error`); its spec is `widgets/chat/@docs/assistant-wire-contract.md`. If the code and
the kit's pages disagree, the code wins.

**Migrating a project that wrote its own**: replace the tables with the abstract
bases (migration with the same `db_table`), the view/serializers/errors with `urls()`, keep prompts, tools and
cards as the kind; regenerate the client (3.2); deploy server and web together. Recipe: `chat-app.md`;
who adopted it and what is open: `status.md` (both in `django_llm/agent/chat/@docs/`).

## 2. Browser

```bash
pnpm add @djangocfg/widget-chat @djangocfg/widget-kit @djangocfg/widget-media
```

1. **Build.** `createNextConfig` from `@djangocfg/nextjs` already transpiles the widgets;
   a hand-written config adds the three packages to `transpilePackages`.
2. **CSS (Tailwind v4).** In the global stylesheet, all `@import`s first:
   `@import "@djangocfg/widget-chat/styles";` and
   `@source "../node_modules/@djangocfg/widget-*/src";` (path relative to that file).
   Without the `@source`, Tailwind purges the widgets' classes and the chat renders bare.
3. **The mount** (one file in the project, copied from a consumer, see below):
   `AssistantHostProvider` in the layout; `createAssistantUi` for open/width state;
   `useSession({ transport, api, storage, getContext, payloadKinds })`; `AssistantPortal`
   holding `AssistantChat`; `AssistantFrame` with `docked={open} requireAuth`
   (it owns the column, the tablet panel and the phone sheet; **no `ChatDock`, no
   `useMediaQuery` in the host**) and `AssistantFab` (closed). Publish the session controls
   once, beside the portal:
   `<AssistantHeaderActions><ChatMenu session={session} /></AssistantHeaderActions>`, where
   `ChatMenu` is the host's 40-line "..." menu: `AssistantMenu` with "New chat" and the
   earlier chats from `useSession` (see the widget's `@docs/assistant-shell.md#history`); the old two-button
   `SessionsMenu` still works. The frame shows them next to the round Help `?` and Close
   (an explicit `actions` prop wins). **Never add a second toolbar row inside the
   chat**: the header (title, Help, actions, a divider, Close) is `ChatPanelHeader`, drawn
   the same on every width.
4. **The three host files.** `api.ts`: `ThreadApi {list, create, load(id, signal)}` over
   your endpoints with the bearer, a 404 as `ThreadNotFoundError`, a token near expiry
   refreshed before the stream (a long answer cannot recover from a 401 mid-stream), and
   `SessionStorage` for the last session id (wrapped in try/catch). `renderers`: one
   function per payload `kind`; every kind is also in `payloadKinds`. The mount.
5. **Guests.** Pass `requireAuth` to the frame. The widget reads the django-cfg auth state
   (`useAuth`, so `@djangocfg/api` is installed and an `AuthProvider` sits above) and draws a
   big icon, one reason and a **Sign in** button that saves the current page and goes to
   the auth route, centred in the column (no composer). Words and icon: `lock={{ title, body,
   signInLabel, icon }}`; a router with a locale prefix: `lock.onSignIn`; your own block:
   `lock.content`. **A project writes no locked wrapper** (a host `AssistantLockedView`
   is the old way and goes away on the next update). Not signed in and no `AuthProvider`
   reads as a guest, so check the provider is mounted before blaming the widget.

### What you get without asking

| Behaviour | Default | Opt out or tune |
|---|---|---|
| Dictation language picker in the mic menu, **always**, for any language | last pick, else UI language if the browser lists it, else browser, else English (`useSpeechLanguage`, stored on the device) | host `speech={{ value, onChange }}` replaces it |
| Dictation start/stop tones | bundled (Web Audio) | `sounds={false}` or `sounds={{ play }}` |
| Message sounds: sent, answer starts, answer done, error | **on**, bundled base64 in `widget-chat`, ui-core sound bus | `messageSounds={false}`, `{ volume, muted, urls }` |
| A failed turn says why (`status.message`), never an empty box | on | host copy via the dictionaries |
| Sessions: new chat, list, switch; a session is created on the first send | on | anonymous: omit `api` |
| Unsent draft per session, prompt recall with the arrow keys | on | |
| One header for column, panel and sheet, with a round Help `?` and the host's "..." menu | on | |
| Column from `dockFrom` (1280), floating window or sheet below it, never a column that squeezes the page | on | `dockFrom={0}` turns self-docking off (the host renders its own dock) |
| Signed-out view (icon, reason, Sign in, centred) | on with `requireAuth` | `lock={{...}}` |
| Time and copy row: hover only, except under the newest message, and not while it streams | on | |
| Words in 17 languages | the page locale | `useAssistantLocale` |

A browser plays sound only after one user gesture; a first-visit silence is not a bug.

## 3. Wire it, in this order

1. Server: abstract models, the kind, the service, `urls()`, schedules (`RQConfig(schedules=[*schedules("app.Thread", stale_after_s=..., queue=...)])`, dicts from `django_cfg.modules.django_llm.agent.chat.schedules`), tests
   (offline kit; resend with the same `client_id` replays, a stranger's thread is 404, a second message
   while one runs is 409, caps survive a new session).
2. **Generate the models, do not hand-write them.** The thread endpoints are plain DRF,
   so their types come from the OpenAPI schema (see the worked example shape in section 5):
   - Django: an `OpenAPIGroupConfig(name="assistant", apps=["apps.assistant"])` in the
     project's OpenAPI config; on the chat API kit the SSE route is in the schema (a `oneOf` of frames), never `exclude=True`.
   - `generation.py`: append a `Target(lang=TYPESCRIPT, type=PACKAGES, path=<api package>/src/assistant/generated, groups=["assistant"])`
     (append only: targets are named by index). Run `make gen` under **Node 22.18+**
     (`nvm use 22`; the repository-pinned Orval step is part of the frontend lockfile).
   - Frontend: the API package exports the generated folder (`"./assistant"` in `exports`)
     and the app uses the generated Orval operation functions and React Query hooks on
     `BaseApp`'s QueryClient. No `swr`, in this or any project. The stream is not a REST
     query and stays outside the generated client.
     The host's `api.ts` and `trace.ts` take `AssistantThreadListItem`, `AssistantToolCall`
     and the message types from there with `import type`; they keep no shape of their own.
   - The generated client covers the thread endpoints only. It has no stream function: the
     old client's typed SSE stream generators were dropped with it and are not coming back.
     The stream belongs to the widget:
     `createChatTransport({ client, kind, baseUrl, mount, getToken })` returns `{ transport, api }`
     (the stream, plus list / new chat / load from the generated thread calls you pass as
     `client`). It sends the runtime's transport headers (`auth.clientHeaders()`) unless you
     pass `contextHeaders`; `streamFetch` replaces its `fetch` for the send.
     `useRememberedSession(key)` is the `storage`. A host on the chat API kit writes no `ThreadApi` and no session storage of its own (full example in the widget's `@docs/assistant.md#the-short-way`). Document or locale context on New chat is `getCreateContext`, a custom send body is `buildBody`, and hiding empty threads is `hideEmpty`: all options of `createChatTransport`, so a host never wraps `client.create` or the transport for them.
   - Tool-call trace: the thread detail returns `trace` (TraceDoc v1: `steps`), built by the kit from what the kind declares:
     `ChatKind(trace_level=..., trace_tools={tool_name: ToolTrace(label, role, summary, args, result, refs, query_arg)})`.
     A tool with no entry is shown by name only, never raw output. The host stores it in `Message.trace` (a JSONField): **add the
     migration**, or `redeploy-django` ends in Error 1 on "model changes not reflected". `summarize_call` and `agent.chat.trace.clip`
     no longer exist; a host that imported them keeps a local `clip`. The viewer reads the generated `trace` type, never a copy.
3. Packages, CSS, host files, mount. Check in Storybook (`widgets/chat`
   stories `Widgets/Chat/Assistant`: sessions, failure, dictation) before the product.
4. Deploy server and web **together** the first time: the old wire and the new frontend
   do not talk. Purge the edge cache after the web deploy.
5. Smoke in the real browser: send, stream, stop, reload (history returns), new chat,
   switch, dictate in another language, tablet and phone widths, a forced failure
   (server stopped) shows a sentence, not a box.

## 4. Where changes go

| You want | Change it in |
|---|---|
| A behaviour every assistant should have (header, sounds, languages, failure state) | the widget (`widget-chat`), tests and docs in the same commit, a `CHANGELOG` line; the owner publishes |
| The run loop, wire frames, limits, cost, lock, threads/messages tables, the HTTP kit | `django_llm/agent` and `django_llm/agent/chat` in django-cfg |
| Tools, cards, caps, retention, copy, prompts | the project |

A project holds no copy of the widget, no sessions bar and no session code of its own (`ThreadApi`, remembered id, thread transport are `createChatTransport` and `useRememberedSession`). If the widget
cannot do what the product needs, fix the widget (the worked examples below once
carried a vendored mirror; it is gone).

## 5. Worked examples

A small host is one Django app (subclassed models, `service.py`, the kit mounted in
`urls.py`, one kind with its card, `knowledge/`) and one mount folder in the
frontend (`features/assistant`). Copy that shape. `widget-assistant` and
`widget-agent` no longer exist; their subpaths live in `widget-chat`, and hosts
import from `@djangocfg/widget-chat/...`. Every host uses the "..." menu through its
own `ChatMenu` and the frame contract `docked={open}`, `onOpenChange`, no
`dockFrom` (default 1280), no `ChatDock` and no media query of its own.

## 6. Traps that already cost time

*   Styles missing -> the host `@source` line (2.2).
*   Stream buffered or cached -> the headers and the Cloudflare bypass (1.8).
*   A new session resets the daily cap -> caps counted on the thread (1.3).
*   Stale `running` rows after a restart -> no reaper (1.7).
*   Open/width keys shared between apps -> namespace them, wrap storage in try/catch.
*   A deploy that ships the new web before the new server (or the reverse) -> deploy together.
*   A hand-written copy of a thread or trace type drifts from the serializer -> generate it (3.2).
*   `make gen` fails with "Unsupported Node version" -> the shell is on Node 16; `nvm use 24`.
*   Editing the widget in a consumer's `node_modules` or a vendored copy -> edit upstream.
*   ⌘J does nothing in a host -> the frame binds it only when it gets `onOpenChange` (and the installed widget is any `widget-chat`, which holds the assistant since 8 Nov 2026); `hotkey={false}` turns it off. A host whose assistant is sometimes absent passes `onOpenChange` only then.
*   Chat opens full-screen after a reload on a narrow window -> the host restored "open" without a width check, or draws `tablet="sheet"`: pass `restoreFrom: 1280` to `createAssistantUi` (default 768: the floating window comes back, a phone's sheet does not).
*   The panel is closed after every reload -> the host keeps `docked` in its own `useState`; use `createAssistantUi()` and `ui.useRestore()`, which remember by default (`widget-chat` 0.1.87).
*   The chat competes with the page on a narrow window -> the host kept its own `WIDE` media query; delete it; the frame docks from 1280 by default.
*   Every visitor sees "Sign in" although signed in -> no `AuthProvider` of `@djangocfg/api/auth` above the assistant (outside it everyone is a guest); or `@djangocfg/api` is missing (a peer dependency of the widget).
*   A host's own hover names on the assistant's buttons -> `Button`/`ButtonLink` take `tooltip` (`TooltipHint` for a non-button), drawn only where the device can hover; the chat header's controls are `PanelIconButton` (round, label + hotkey), so Help, "...", sessions and Close look and explain themselves alike. Never wrap them in `Tooltip`/`TooltipTrigger`, never use the native `title`.
*   The floating button's icon is `AssistantMark` (theme-aware, spark loops); `icon` replaces it and is drawn at 28px. Its name and tooltip are the bundled `fabLabel` in 17 languages, so a host passes `label` only to override.
*   A host `AssistantLockedView` or a copied "locked" block -> `requireAuth` + `lock`; one signed-out view for every project.
*   The kit mounted without `permission_classes` let anonymous callers in when the project's DRF default is open -> the kit now defaults to `IsAuthenticated`; pass your own only for a visitor chat.
*   `kb_check` says "front matter is not valid YAML" -> a value with `: ` inside; quote it (the checker now names the line).
*   A host tool named `kb_search` next to the framework's -> use `Knowledge(tool_prefix=...)` or rename yours.
*   Local tests pass but the server has no chat -> the server installs the released PyPI package, the local editable django-cfg hides it; release first, then update the server.
*   Thread detail has no `tool_calls` after 2.3.400 -> it is `trace` now; regenerate the client, change the reader, add the `Message.trace` migration, deploy server and web together.
*   A switch for a capability the plan already gates (an env flag next to a `Feature`) -> do not; the gate stays the entitlement and the number goes in `apps/_configs` (for example `CHAT_PICTURES_PER_THREAD`, see `django/general/configs-layer.md`).
*   A tool that spends money (draws, sends) in the chat -> offered only when the account has the feature, capped per conversation, every refusal returned as text; the card names only ids the tool returned in this run.
*   A sent file keeps its bytes only `attachment_keep_days` (7 by default); after that the chat keeps the name and the text read from it, so a test of "open the old attachment" must expect the chip, not the picture.
