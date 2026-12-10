# Storybook first

| Page | What |
|---|---|
| this page | Story-first development: states, references, widths, MCP, themes, locales |
| [storybook-structure.md](structure.md) | Sections and pages: the roots and their order, grouping by job, moving stories without breaking IDs, review links |
| [live-first.md](live-first.md) | Mandatory HMR-first review, source evidence, rare frozen exception and image rebuild triggers |
| [design/to-storybook.md](../design/to-storybook.md) | From an accepted reference to a story: precedence, typed mocks, the done gate |
| [build-host.md](../host/build-host.md) | Private previews of the dev server and Storybook |
| [Standalone frontend](../start/standalone-frontend.md) | Project-owned React/Vite workbench and application adapter |
| `docker-cfg/frontend/apps/storybook/WORKBENCH.md` | Django-CFG workbench runbook: dev image, harness, MCP, Compare, typed mocks, versions |

## One project, one running Storybook

A product that uses Storybook has **one canonical Story stage workbench,
one running Storybook server, one catalog and one private CMDOP preview**.
A product without Storybook need not run one. Count the actual product,
not each agent, task, lane, worktree, frontend package or platform.
A product spanning repositories designates one actual owning workbench;
integrate the relevant story sources through its existing supported
workspace or pinned source inputs, not additional running Storybooks.
Independent products keep their own workbench.

- The project's [stage table](../release/stages.md#the-projects-table) names the
  real owner, canonical source, one launch/update command, catalog,
  loopback port and private preview. All agents use this same workbench.
  Its served source is a clean, committed integration branch (normally
  main), refreshed from the canonical remote. For multi-repository source,
  record the integrated commits. Before review, verify the actual mounted
  source and index, not just a healthy container or an old image label.
- Develop stories, references, fixtures and harness changes in the
  admitted lanes. Qualify them using the existing tests, merge the
  accepted changes into main, and update the one workbench. Do not run
  a second Storybook for a lane, reviewer, test, comparison or release.
  Do not expose a dirty or diverged lane as the shared review catalog.
  A frozen reference is an artifact, not another permanent dev server.
- At session entry and batch closure, reconcile the actual running
  Storybook processes, container mounts, ports and preview names with
  the stage table. When consolidating, inventory old source and story
  IDs, retain unique accepted work and evidence in the owning source,
  verify the complete surviving catalog, static references and private
  preview, and stop superseded Storybook services. Remove obsolete
  launch definitions/preview routes under the existing authority so
  restarts do not recreate them. Do not discard unique changes, other
  active claims, rollback artifacts or data volumes. A container
  using the same toolbox image is not necessarily a Storybook.
- A one-shot story test or screenshot process is not a second
  workbench. Reuse the existing owned environment and its browser
  tooling. If a test genuinely needs a standalone Storybook listener,
  serialize it with the canonical server, restore that server and
  verify the original preview afterward. No second concurrent
  Storybook server, permanent test preview or new per-lane environment.
  Keep finite browser/process limits and close test browsers and their
  children on success, failure or cancellation.

The private preview is for interactive review in a person's or agent's
browser. It does not require Chromium on the build host just to serve
Storybook. Automated browser-mode story tests, MCP test-run and
reference-pair screenshots require a real compatible browser runner:
reuse the pinned Playwright Chromium in the existing workbench when
these checks are configured, or an already approved compatible runner.
Do not run a persistent Chromium service or a separate browser container
per agent. Browser review alone is not a substitute for the automated
tests or axe gate. Keep required browser coverage; do not remove
Chromium merely to reduce image size.

Interactive review versus browser automation, and the one-runner rule:
[build-host.md](../host/previews.md#how-an-agent-looks-at-what-is-being-built).

## Story-first development

For a new visual direction, begin in [delivery Stage 0, Design](../design/README.md#stages). Generate high-fidelity screens from the researched brief and record the selected direction.
Derive the guide and SVG wireframes from that pick. Build the story against the accepted final reference.
If the task already has an accepted visual reference for the affected states, use it directly.

Develop the UI in Storybook before wiring it to live data:

- Every page and component has stories for its states (loading, empty, error,
  long content, each role), on typed fixtures behind host seams. The live page
  and the story share the host's pure mapping from source data to view props. The source may be
  a fixture, a local data file or an API response.
- A story shows what ships. The route renders one presentational page component (data and callbacks in, no
  router or app-alias import), and the page's stories render that same component; a story never re-assembles a
  page from its parts. Each data path has at least one story that runs the real hooks, the generated client and
  its schema checks against a played backend at the host's lowest seam (fetch, IPC bridge), with the app's own
  query provider: only the backend is fake. A page or hook a story renders imports nothing through an alias
  Storybook cannot resolve (use a relative import or configure the alias). *Observed:* a workshop story that
  rebuilt a page from its parts drifted in order and wording, and wiring that never ran in Storybook was caught
  only live.
- Stories carry their design reference (Design panel), and a Compare view or
  the `pair` script shows reference and story side by side. A page is done when
  that comparison is reviewed and every departure is fixed or recorded. A
  product redesigned without new concepts takes its owner-accepted live release
  as the reference: every block it shows is in the new story or has a decision
  row.
- A page is checked at phone and desktop width (390 and 1440): no horizontal page
  scroll and no element past the viewport outside a scroller (the width probe,
  `WORKBENCH.md` section 6).
- The dev server exposes an MCP endpoint: agents find stories, read them and
  run them (render, play function, axe) as their first tool.
- Accessibility checks block on baseline stories. They find what review and
  unit tests miss.
- A dev preview that checks its dependency inputs and installs only when it starts
  hides a broken workspace until its next restart. So an edit to the workspace file,
  a lock or a package list runs the preview's own start test (a fresh start against
  the edited inputs) in that change's gate, and the preview's `status` says when the
  next start would fail (inputs changed, a package without its volume). (2026-12-08: a
  workspace edit left a combined preview down at its next start; its start test was
  already red on `main`, unrun.)
- A play function waits for what it asserts: content inside a Sheet, Popover or
  Dialog is checked with `await waitFor(() => expect(el).toBeVisible())`, not a
  bare `expect` right after the click (the portal animates in). A reflow or
  zoom matrix sets its conditions (200% font size, width) before the story
  loads, for example with `page.addInitScript`, not after the play has run.
- One version line for Storybook, its addons, Vitest and Playwright, upgraded
  together.
- Light, dark and system themes. The theme toolbar offers all three and starts
  on **system**, which follows `prefers-color-scheme` and its changes; the `.dark`
  class goes on `<html>` so portals (dialogs, popovers) follow it; the manager UI
  follows the OS too. No component forces a theme on itself: every surface takes
  its tokens from the page. Any frame or iframe that receives the theme (a
  reference page, an embedded preview) resolves **system** first, then maps
  light or dark: a bare `=== 'dark'` test turns system into light on a dark
  machine. Every visual story is checked in both themes. Recipe:
  `WORKBENCH.md` section 3.
- The workbench names its project: `.storybook/manager.ts` sets a theme with
  `brandTitle` (and `brandUrl`, optionally `brandImage`), so the sidebar and the
  browser tab say which project's Storybook is open, not "Storybook". The tab
  keeps "⋅ Storybook" whatever the theme says; the canonical `manager.ts` swaps
  it with a small title observer. After a pull/merge touching `.storybook/` or moving a `staticDirs` source, restart the dev server (the supervised wrapper restarts on configuration changes) and run the static-asset probe; a green index is not enough.
- A product with more than one locale shows each story in every Active locale from the
  same message resolver as the app (a locale toolbar), and its rendered localisation gate
  runs on the stories (shared rule `general/localisation.md`).
- The addon panel (Controls, Actions, Interactions) starts closed: `showPanel: false` in
  the same `addons.setConfig` call; open it with A when a story needs it (owner,
  2026-12-02: it opened on every start and took the bottom of the canvas).

`storybook/pair.mjs` (vendored with this base; the same file as the canonical
workbench's `scripts/pair.mjs`) writes a story beside its references as one
image. Run it from the Storybook app, so playwright resolves from that app:
`cd apps/storybook && node ../../@workflow/base/storybook/pair.mjs --story <id> --ref <image> --out pair.png`. When the reference is a live HTML page served by the same Storybook, pass the
project's story→screen map instead of `--ref`: `--screens <screens.json> --theme dark`
(shape in the file's header).
The design flow that produces the references: [design/](../design/README.md).

Use the adopted workbench's runbook for its renderer, development image and test commands.
The Django-CFG workbench uses `docker-cfg/frontend/apps/storybook/WORKBENCH.md`. A
[standalone frontend](../start/standalone-frontend.md) records those commands in its own stage table.
Page composition and card anatomy are covered by the shared design-system rules.
