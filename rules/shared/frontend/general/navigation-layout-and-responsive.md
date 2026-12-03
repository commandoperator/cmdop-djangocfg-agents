---
title: Navigation, Layout, and Responsive Behavior
status: current
version: "3.0"
audience: product, design, frontend, agents
last_reviewed: 2026-09-01
---

# Navigation, Layout, and Responsive Behavior

Navigation is product state. Layout must preserve the user's task across route,
viewport, input mode, and refresh.

## URL as durable state

Use a stable URL when a state should survive reload, browser history, a shared
link, or direct entry.

Good URL state:

- selected entity or detail route;
- major section or tab with independent content;
- search/filter/sort that changes the result set;
- active conversation or work session;
- pagination cursor when shareability matters.

Keep hover, temporary disclosure, draft input, and one-off animation state out of
the URL.

## One route registry

A product MUST define route identity, path roots, shell metadata, navigation
labels, and active-state relationships in one typed declarative registry
(TypeScript configuration), and every internal route, router target and
address value comes from it through typed path builders (owner, 2026-12-03,
after dead cabinet links, duplicate route roots and inline paths shipped in a
product's plans pages).

- **Every consumer reads the registry:** links and navigation, page metadata
  and canonicals, redirects and rewrites, response headers keyed by path,
  auth and OAuth callbacks and return URLs, sitemap, mail templates, story
  fixtures and their checkout or destination links. A story never invents a
  destination the registry does not have.
- **A release-blocking parity gate:** a source check fails on an internal
  path literal outside the registry, a second definition of a route root, or
  a link to a route the registry does not define; a route test resolves every
  registry entry the product ships. The gate runs with the other gates of the
  batch.
- Moving to the registry is a reviewed change per consumer, never a blind
  search-and-replace of literals.
- Never concatenate internal URLs across features.
- Encode dynamic segments and query values.
- Centralize query-key names.
- Preserve intentional aliases and canonicalize old forms.
- A feature emits navigation intent; the shell applies product routing.
- Use real links for destinations so open-in-new-tab and accessibility work.

## Navigation hierarchy

Use the smallest hierarchy that matches the product:

1. Global rail or top navigation for durable product areas.
2. Area-level master navigation for a family of related destinations.
3. Tabs for sibling views of the same object or task.
4. Disclosure for optional detail inside one view.

Do not use tabs as a substitute for routes when users need history or deep links.
Do not put rare diagnostics into global navigation merely because space exists.

## Selection and status

Selection MUST remain visually distinct from health or attention.

- Active navigation uses shape, surface, and `aria-current`.
- Health uses a small semantic indicator with an accessible label.
- Unread/attention uses a count or dot only when it represents real unseen
  content.
- Never add decorative dots to every item.
- Tooltips may add detail but do not replace the accessible name.

## Master/detail

Master/detail works well for settings, resources, and operational consoles when
users repeatedly move between peers.

Desktop:

- keep master navigation stable;
- let detail own its scroll region;
- use one clear detail heading;
- maintain a consistent content width by content type.

Compact viewport:

- show master and detail as separate views;
- direct links MAY open detail immediately;
- provide a clear Back action;
- restore focus to the selected master item;
- preserve browser history when selection is URL-backed.

Sharing layout mechanics does not mean sharing domain content policy.

### Detail in a side panel (application shells)

In an application shell (a cabinet, a console, a desktop or panel app), the detail of one thing opens in the right
panel beside the list, not on a separate page. A detail is the facts of one record plus one or two actions: a
record, a source, a connection.

- The panel holds one item; opening another detail replaces it.
- When the panel also hosts a tool (an assistant, agents), the detail covers it without stopping it.
- The detail stays open across navigation until Close, Escape or Back, and the URL names it (`?panel=<kind>:<id>`),
  so it survives reload and can be shared.
- Lists, settings, whole objects with their own sections and multi-step flows stay pages; confirmations stay dialogs.
- At narrow widths the panel becomes a drawer, with the same Close, Escape and Back.

This does not apply to a public site's records: a record a search engine indexes or a reader shares (a listing, an
article, a product) is its own route with its own metadata.

## Layout primitives

- Use a persistent shell for global navigation and status when route changes
  should not remount them.
- Define recurring reading, wide, and breakout widths as layout tokens.
- Prefer CSS Grid for multi-axis page structure and flex for one-dimensional
  alignment.
- Every scroll region needs an explicit owner. Avoid nested scrolling unless the
  inner region is a real tool such as a terminal or log viewer.
- Reserve space for lazy content to prevent layout shift.
- Cards side by side in one row share one height: the grid stretches its items
  (`items-stretch`, never `items-start` for a card row), each card is a flex
  column with its content at the top and any action pushed to the bottom
  (`mt-auto`). A ragged row reads as broken (owner, 2026-12-01). Sticky panels
  are the exception and sit outside such rows. Verify by measuring the cards'
  heights per row, not by eye. Stretching is the last step: pair cards of
  similar density first; a stretched card left largely blank is a composition
  fault (`design-system.md`, "Page composition").
- Use `min-height: 100dvh` semantics for viewport layouts; account for browser
  chrome and safe areas.

## Responsive design is task adaptation

For each multi-column region, specify behavior below the breakpoint:

- what remains visible;
- what becomes a separate step or route;
- what changes order;
- what can scroll horizontally;
- where actions move;
- how focus and context are preserved.

Do not rely on "everything stacks". A dense table may need column priority,
row detail, or horizontal scroll. A toolbar may need a menu. A master/detail
view needs two compact states.

## Breakpoints and input modes

- Choose breakpoints where the content stops working, not by named devices.
- Test narrow touch, wide touch, keyboard/mouse, and zoomed desktop.
- Hover cannot be the only way to discover or perform an action.
- Touch targets SHOULD be at least 44 by 44 CSS pixels where space allows;
  compact desktop controls MAY be smaller with sufficient spacing and keyboard
  access.
- Do not infer touch capability from viewport width alone.

## Scroll and focus continuity

- Route changes normally reset the detail scroll, not persistent shell scroll.
- Back navigation SHOULD restore prior selection and useful scroll position.
- Opening and closing compact detail restores focus.
- Lazy-route fallbacks replace only the changing content region.
- Background refresh MUST not steal focus or scroll.

## Navigation review

- Can every durable destination be bookmarked and reopened?
- Is URL construction centralized and typed?
- Are active, healthy, and unread visually and semantically separate?
- Does compact layout preserve the workflow and focus path?
- Is there exactly one intentional scroll owner per region?
- Does the shell remain stable while feature chunks and data load?

