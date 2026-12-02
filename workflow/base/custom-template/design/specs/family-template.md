# <Family> — page family contract

Copy per family to `specs/<family>.md`. The contract the wireframe, the render and the story are checked against.

- **Routes:** </path>, </path/:id> (from `../discovery/route-inventory.md`).
- **Person and goal:** <who arrives, what they must see, decide or do>.
- **Picks used:** <assets.md pick ids and the numbered ideas this family takes>.
- **AS-IS parity:** <bands and facts of the live page that must survive; a cut is a decision row, not a silence>.

## Blocks, in priority

1. <block>: <job>, <real data source / API field>.
2. <block>: …

## States

| State | Wide | Mobile | Story |
|---|---|---|---|
| default | | | |
| loading / empty / error | | | |
| <interaction state: menu open, filter applied> | | | |

## Data and capabilities

- Real data: <endpoint and fields>; sample values in a reference are not data.
- Proposed (not in the product yet): <capability> — marked, never shown as real.

## Acceptance tests

- <one primary action; keyboard path; no overflow at 390; contrast; every state has a story>.
- Evidence: wireframe `../wireframes/l3-page-families/<family>--wide.svg`, render `../visual/<family>--wide--default.png`.
