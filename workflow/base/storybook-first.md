# Storybook first

| Page | What |
|---|---|
| this page | Story-first development: states, references, widths, MCP, themes, locales |
| [storybook-structure.md](storybook-structure.md) | Sections and pages: the roots and their order, grouping by job, moving stories without breaking IDs, review links |
| [design/to-storybook.md](design/to-storybook.md) | From an accepted reference to a story: precedence, typed mocks, the done gate |
| [build-host.md](build-host.md) | Private previews of the dev server and Storybook |
| `docker-cfg/frontend/apps/storybook/WORKBENCH.md` | The runbook: dev image, harness, MCP, Compare, typed mocks, versions |

A product's UI is developed in Storybook before it is wired to live data:

- Every page and component has stories for its states (loading, empty, error,
  long content, each role), on typed fixtures behind host seams. The live page
  and the story share the host's pure mapping from the API answer to props, so
  they cannot drift.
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
The design flow that produces the references: [design/](design/README.md).

Runbook (dev image, harness, MCP, previews, Compare, typed mocks, versions):
the framework's `docker-cfg/frontend/apps/storybook/WORKBENCH.md`. Page
composition and card anatomy: the shared rules' design-system page.
