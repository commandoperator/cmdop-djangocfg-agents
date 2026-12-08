---
title: "@djangocfg widgets"
status: current
version: "3.0"
audience: frontend, agents
last_reviewed: 2026-11-05
---

# `@djangocfg/widget-*`

Eighteen packages of heavy, self-contained features. Each is separate so an app
pays only for what it imports. The purpose of this page is that nobody builds a
kanban, a data grid, a chat, a file upload, a product tour, a lightbox or an
MCP install button by hand without first knowing one ships.

Which of them a project installs is in its `package.json`; a fork or a ban is in
its `@rules/custom/djangocfg-local/widgets.md`.

## The full catalogue

Check here before building a surface by hand. Generated from the upstream
manifests: a release that adds a widget or a subpath shows up here after the
generator runs.

<!-- GENERATED:start -->
_17 publishable widgets. Generated from their `package.json` manifests — do not hand-edit._

| Package | What it is | Subpaths |
|---|---|---|
| `widget-avatar` | Seeded avatars: one seed picks one style and draws one face, forever, with nothing persisted | `./server` |
| `widget-charts` | Small data visualisations: activity and commit graphs, sparkline, smooth line, gauge, FPS, rating and status indicators | `./activity-graph` `./commit-graph` `./gauge` `./smooth-line` `./sparkline` `./fps` `./rating` `./status-indicator` |
| `widget-chat` | A transport-agnostic chat surface: a pure core, a store, primitives, a composer and the assembled components a host mounts, plus the site assistant over SSE (wire, session, shell, dictation, 17 locales) | `./styles` `./core` `./store` `./primitives` `./media` `./content` `./composer` `./ui` `./utils` `./i18n` `./testing` `./page-snapshot` `./browser-bridge` `./copilot` `./wire` `./session` `./shell` `./assistant` |
| `widget-chat-dev` | Developer data on screen: viewers for an OpenAPI schema, a request, a log, an environment and an API reference table | `./openapi` `./request-viewer` `./api-ref-table` `./log-viewer` `./log-viewer/full` `./env-table` |
| `widget-code` | Code surfaces: a Monaco editor, a diff viewer, a JSON editor and the markdown renderer that embeds them | `./editor` `./json-editor` `./diff-viewer` `./diff-viewer/full` `./markdown-message` `./role-tokens` |
| `widget-data` | Data surfaces: file tree, JSON viewer, data grid and table, kanban, listbox, masonry and timeline | `./tree` `./file-icon` `./file-icon/get-file-icon` `./json-tree` `./data-grid` `./data-table` `./kanban` `./listbox` `./masonry` `./timeline` `./styles` |
| `widget-diagram` | Mermaid diagrams: typed builders that write the source, and a full-parser renderer that draws it | `./builders` |
| `widget-editor` | TipTap editors: a markdown field with mentions and chips, and a Notion-style block editor with slash commands, tables and embedded blocks | `./markdown` `./notion` `./blocks` `./link-preview` `./chips` `./tiptap` |
| `widget-forms` | Input surfaces: a JSON-Schema form, an uploader, a cron builder, a combobox, a sortable list, a scroller and speech dictation | `./json-form` `./json-form/full` `./upload` `./file-upload` `./cron-scheduler` `./combobox` `./sortable` `./scroller` `./speech-recognition` `./composer-registry` `./sounds` |
| `widget-kit` | Shared ground for the djangocfg widgets: formatters, lazy-loading placeholders and the one code block (Prism) every surface must agree on | `./format` `./lazy` `./pretty-code` `./pretty-code/lazy` |
| `widget-map` | Interactive maps on MapLibre GL: markers, clustered GeoJSON, layer factories, key-free basemaps, terrain, geocoding and measuring behind one provider | `./eager` |
| `widget-mcp` | Connect an AI assistant to a django-cfg MCP server in one press, with the user's own key; plus the OAuth consent page. 17 locales. | `./install` `./marks` |
| `widget-media` | Media viewers for a conversation or a file preview: zoom/pan image lightbox, mermaid diagrams, markdown and code listings | `./image-viewer` `./diagram` `./markdown` `./code` `./i18n` |
| `widget-ogimage` | Open Graph cards for Next.js apps: one satori renderer, vendored Plus Jakarta Sans, and the brand/content card fabrics every opengraph-image route calls | — |
| `widget-overlay` | Surfaces that sit over the page: a responsive dialog, a scroll spy, a selection toolbar and a product tour | `./responsive-dialog` `./scroll-spy` `./selection-toolbar` `./tour` |
| `widget-player` | One media element that plays audio and video, and the surfaces that borrow it: a footer dock, a route stage, and a transcript row | `./element` `./surfaces` `./model` `./domain` `./i18n` |
| `widget-visual` | Presentation pieces: a colour picker and palette, a marquee, a QR code, an image gallery and a Lottie player | `./color-picker` `./color-palette` `./marquee` `./qr-code` `./gallery` `./lottie-player` |
<!-- GENERATED:end -->

Deliberate variants are omitted from the table above only where the manifest
itself is the better reference: several packages also ship a `/full` entry (the
eagerly-bundled build) and `widget-chat` ships `./testing`.

## Traps

- **MUST: look up this table before drawing a primitive by hand.** A code
  listing, a JSON view, a gallery, a map, a chart, a QR code or a copy-to-clipboard
  field already exists here; a hand-written one drifts in theme, copy button,
  i18n and a11y. Code on screen (a request example, a quick start, a snippet,
  a config) is `PrettyCode` from `@djangocfg/widget-kit/pretty-code` (`language`,
  `variant="plain"` inside another card, `inline` for an identifier chip), never
  a `<pre>`. Enforce it where a package can: a source-text test that fails on a
  new `<pre>` (2026-12-01: two hand-written quick-start blocks shipped
  because the work loop read `choosing.md` but not this table).

- **The assistant is not built from `widget-chat` by hand.** A site assistant (sessions, stream, panel, dictation, sounds) is `widget-chat/assistant` plus a small server on the agent plane; the whole recipe, server and browser, is [`assistant.md`](assistant.md).

- **`@djangocfg/widget-map` is already the lazy entry.** `LazyMapContainer`
  defers the MapLibre chunk (~800 KB gzipped) until it mounts. Import `./eager`
  only when you have a reason to pay that up front.
- **Every widget component is `'use client'`.** Never render one on the Next.js
  server.
- **Subpath, not root.** `widget-visual`, `widget-code`, `widget-data` and
  `widget-forms` export little from `.`; the feature lives at its subpath.
- **`widget-kit/lazy` is deliberately not in the root.** The root is pure
  TypeScript; `./lazy` pulls React and `ui-core` behind it. Importing
  `formatBytes` must not cost a component tree.
- **Adding a widget is three checks, each silent when forgotten.** It must join
  `transpilePackages` in **every** app's `next.config.ts` — a missing entry is
  `Unknown module type`, naming the file but not the cause. The Tailwind
  `@source "../node_modules/@djangocfg/widget-*/src"` glob covers its utility
  classes; keep it a glob. And if the package exports `./styles`, `@import` it in
  `globals.css` before the `@source` lines
  ([stylesheet entry](ui-core-styling.md#the-stylesheet-entry-in-order)): the
  glob does not carry its contract CSS.

## Before you hand-roll one

A widget existing is not automatically the right answer. The rule is **decide,
don't default**: check the catalogue, then either import it or write down why
not, in the file.

## Language in a widget

A widget owns its translations: `src/i18n/` with a typed `XCopy` schema, one
file per locale, and a registry built with `createCopy` from
`@djangocfg/i18n/copy`. The locale comes from the `@djangocfg/i18n` provider
(English without one), or from the `locale` argument of the hook.

- All 17 locales ship; `Dictionaries<T>` makes a missing one a `tsc` error.
- Never copy the locale list, a resolver, `fill` or `plural` into a widget; import them.
- Never add a widget namespace to the central `I18nTranslations`.
- Test with `checkDictionaries` from `@djangocfg/i18n/copy/testing`.

Full rules: `packages/i18n/@docs/SELF_CONTAINED_COPY.md`.
