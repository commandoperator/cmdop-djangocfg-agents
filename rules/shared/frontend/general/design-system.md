---
title: Design System and Reuse
status: current
version: "3.0"
audience: design, frontend, agents
last_reviewed: 2026-09-01
---

# Design System and Reuse

The design system is a product contract, not a component catalogue. It aligns
behavior, accessibility, tokens, and implementation across applications.

## Reuse order

Before creating UI, search the layers the project already uses in this order. A project with local components and native controls starts there. Adopting a shared package is a separate product decision.

1. Existing product pattern with the same behavior.
2. A primitive or hook from the shared primitive library.
3. A domain-shaped surface from the shared composed-surface library.
4. Composition of existing primitives in the product UI package.
5. New product-specific component.
6. New shared-library component after proving cross-product value.

A product that lacks a component builds it in its own UI package (steps 4–5);
the shared library is not the default home for one product's need. It is
changed to fix its own defect, or when its owner asks.

**The order is the rule.** Skipping a step does not merely duplicate code — it
duplicates a BEHAVIOR contract, so the two copies drift on keyboard handling and
ARIA rather than on appearance, where nobody looks.

## Library roles

Where the design system is split across packages, each has one job. Naming
varies; the split does not.

### The primitive library

Accessible primitives, layout parts, overlays, forms, feedback, navigation,
semantic tokens, the theme runtime, router adapters, and common hooks. This is
the first place to look and the layer product code depends on most.

### The composed-surface library

Expensive devtool and dashboard capabilities: chat, logs, data grids, code
editors, diffs, JSON views, charts, media, API viewers. These are heavy, so
they are normally reached through explicit subpath exports and lazy-loaded where
they are not needed at first paint.

**MUST**: verify the package's `exports` map before importing. A package may
have no root `"."` export at all, and a README example or a remembered import
path is not evidence — the exports map is. An import that does not resolve is
the cheap failure; one that resolves to a deep internal path is the expensive
one, because it keeps working until the package reorganises.

## Primitive, pattern, feature

| Level | Owns | Must not own |
|---|---|---|
| Primitive | semantics, keyboard behavior, ARIA, base variants | product workflow |
| Product pattern | repeatable composition and layout mechanics | a single feature's transport |
| Feature | product terms, data, permissions, workflow | global design tokens |

Examples:

- `Dialog` is a primitive.
- A responsive master/detail layout is a product pattern.
- An onboarding or enrollment flow is a feature.

Moving feature logic into a primitive makes the library harder to reuse.
Rebuilding primitive behavior inside a feature creates accessibility drift.

## Component admission test

Before adding to a shared package, answer yes to all relevant questions:

- Is the behavior repeated or clearly cross-product?
- Can its props be named without one feature's vocabulary?
- Can accessibility and responsive behavior be specified independently?
- Does central ownership reduce real maintenance cost?
- Can the component be tested and documented as a stable public contract?

If not, keep it local. Extraction is cheaper after the second concrete use than
repairing a premature abstraction.

## Composition rules

- Product code MUST use the shared `Button`/icon-button/link primitives when
  their contract fits. Do not hand-style a raw `<button>` for retry, refresh,
  copy, menu, dialog, or destructive actions.
- In a project with a shared control for the interaction, use a native control when the shared one cannot express the required platform semantic and document why. A project without a shared control uses the appropriate native element and preserves its keyboard and focus behavior.
- Prefer slots and semantic subcomponents over many boolean props.
- Keep controlled and uncontrolled APIs deliberate; do not mix them silently.
- Forward refs and native attributes when the primitive contract requires it.
- Preserve native semantics. A link navigates; a button performs an action.
- Variants describe product semantics (`destructive`, `warning`, `quiet`) rather
  than one screen's color.
- Use a shared `cn`/merge helper for conditional utility classes.
- Do not fork a library primitive merely to change padding or color; use tokens,
  variants, or a small composition.

## Provider contract

Shared components may require root context for tooltip, dialog, toast, theme, or
router behavior. Mount each provider once at the application boundary.

Where the library ships an all-in-one provider root, it is the convenient
default for a new host. A mature product MAY compose the individual providers
instead when it already owns error boundaries or needs a specific ordering. The
result MUST still provide exactly one functional surface for each global
service; two nested toast or dialog roots produce a surface that answers half
the calls.

## Icons

- Use one icon family per product unless brand assets require another source.
- Give icons a consistent optical size and stroke weight.
- An icon-only action MUST have an accessible name and normally a tooltip.
- Do not use an unfamiliar icon where a short label is clearer.
- Health, warning, and selection icons MUST follow the semantic status model.
- Do not hand-author SVG paths for generic actions already in the icon library.

## Tables, lists, and charts

- Use a simple semantic list for small, non-tabular content.
- Use a table when users compare values across columns.
- Adopt `DataTable`/`DataGrid` when sorting, filtering, selection, virtualization,
  or column behavior becomes product functionality.
- Charts MUST answer a question that the neighboring number cannot answer.
- Provide textual values and accessible summaries for visualizations.
- Lazy-load heavy viewers and editors outside the initial route when practical.

## Avoid component theatre

Do not add:

- a Card around every heading and value;
- a Badge for static metadata that plain text expresses better;
- a tooltip that contains essential instructions;
- a chart with too little data or no decision attached;
- a custom toast, clipboard hook, modal, or focus trap when the system owns one;
- a shared abstraction whose only consumer is the code being extracted.

## Page composition (living list)

A page is designed as one system, not assembled block by block from a
reference. These rules grow: every design critique from the owner that names a
general fault becomes a line here (or in the project's workflow when it is
project-only) in the same change that fixes it. Source: owner, 2026-12-01 ("the
blocks all look different, the icons don't match, everything competes; we
improve references, we don't copy them").

- **References are improved, not copied.** The reference gives the blocks and
  their purpose; the composition, hierarchy and consistency are ours. Every
  departure is recorded (a decision row), never silent.
- **One card anatomy per product.** A title in one style, an optional short
  summary on its right, then the body. No decorative icon per heading; colour
  in a heading only when it carries state.
- **One way to print a figure.** A muted label over the value (`Stat`), the same
  in every card; colour only for meaning (better, worse, the subject itself).
  No tinted tiles for some numbers and plain text for others.
- **One primary action per region.** Secondary actions are outline or link; no
  second filled button beside the first, no card inside a card.
- **The page header spans the content width.** The title, its subject's mark
  and the page actions never share a column with a side card.
- **Rows are paired by density, not stretched.** Cards side by side carry
  similar amounts of content; equal height is the result. A stretched card left
  with more than about a quarter blank means the row is composed wrongly.
- **Free space in a work card is where the next action goes.** When a card is
  level with a denser neighbour, its spare height belongs to the action that
  fills it (a photo card's drop target grows into the space under the photos),
  not to blank card surface. A navigation or progress column is not stretched:
  it keeps its content height and stays in view (sticky).
- **Very wide screens: the frame centres, never the page alone.** Content is
  capped by one container; with a persistent navigation rail the whole app
  frame (rail and page) centres so the menu stays beside the page; below a
  large-monitor width nothing changes (no margins on a laptop).
- **Nothing reads across the whole page.** Running text and long label/value
  lists stay within a readable measure (about 75 characters); on wide screens
  such sections sit in balanced columns. Full width is for galleries, tables
  and rows of cards.
- **Facts are lists, tags are chips.** A checked fact is a line in a list; chips
  are for filters and short tags. Embedded user content (markdown headings)
  never outranks the card title.
- **A hero is not a card.** A detail page's first screen (pictures, price, the
  one action, key facts) sits on the page background as typography; panels
  start below it. Its columns align by stretch with the closing block pushed
  down, never by a fixed minimum height: fit the content to the picture.
- **The buy box does not ride a side column.** On a long product page the
  sticky section bar carries the price and the one action once the hero's
  price is off screen; a full-height sticky column squeezes every section.
- **Every new screen passes a critique pass before "done"**: hierarchy (what is
  read first), rhythm (spacing and alignment), consistency (anatomy, figures,
  icons, buttons), density (no blanks, no crowding), against a screenshot at
  the main width and at phone width.

## Reuse review

- Did we search the real library source and exports?
- Are we reusing behavior rather than copying appearance?
- Is the new component at the correct primitive/pattern/feature level?
- Are provider, theme, and router assumptions explicit?
- Does a heavy tool load only where needed?
