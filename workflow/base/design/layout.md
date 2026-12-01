# The design folder

One stable design folder per product, without a version suffix: `@design/`
beside `@docs/` and `@dev/` when the repository uses `@` folders. Git is its
source of truth; tools read it from the checkout (mount it read-only for
preview and build consumers), never from a second editable copy. Start it from
[`custom-template/design/`](../custom-template/design/README.md).

| Path | Holds |
|---|---|
| `README.md` | Entry: what is active, links to the roadmap and guides |
| `ROADMAP.md` | The design plan: phases, current milestone, the next action |
| `discovery/` | AS-IS evidence: route inventory, captures with URL, date, viewport and state; the audit; capture tooling |
| `guides/` | The design guide and its parts: tokens and identity, navigation, responsive contract, components |
| `specs/` | One contract per page family: goal, blocks, states, real data, acceptance tests; the wireframe atlas index |
| `wireframes/` | L1–L4 sources (SVG or generator) and their renders; the generator beside them |
| `visual/` | Accepted high-fidelity references, flat and curated |
| `visual_new/` | The owner's inbox for images from chat: inspected, then moved |
| `assets.md` | The register: every reference with family, state, score, decision, source and intake status |
| `decisions.md` | Where the build deliberately departs from a reference |
| `reviews/` | Cross-page and pilot reviews |
| `checkpoints/` | Milestone records and their index |
| `archive/` | Superseded references and retired tools, outside every active path |

## Naming

`visual/` is flat: `family--composition--state.png`, lowercase kebab-case
inside each segment. Composition is `wide` (desktop and tablet), `mobile`, or
`shared` where one image genuinely serves both. State is `default`, `initial`,
`results`, `overview`, `selected-<thing>`, `drawers` or another meaningful
state. Scores, acceptance, dates and styles go in `assets.md`, never in the
filename. A superseded original moves to `archive/` with its revision.

## Visual intake

`visual_new/` is the only drop folder for images the owner copies from chat.
At the start and end of each design cycle: inspect every image, identify its
family and revision, compare it with the accepted references, record the
decision in `assets.md`, then move it (accepted to `visual/`, superseded or
rejected to `archive/`, process illustrations to `checkpoints/assets/`). Keep
an unidentified file in the inbox; never overwrite or delete an original
silently. A decision made in chat is recorded at once with "intake pending";
the later upload reconciles that entry instead of creating a second one.

## Implementation decisions over references

The build may overturn part of an accepted reference: a page merged away, a
family renamed, a different content model, a block the API cannot feed yet.
Each such turn is a row in `decisions.md` in the same change, linked from the
plan row and the affected `assets.md` entry. Any reference audit reads
`decisions.md` first; an active row wins over the references it names.
References are not edited to match; they stay as history.

## Consolidation and archive

After each material iteration, check structure and links: one mechanism per
responsibility, superseded instructions archived once the replacement is
verified, nothing archived by age alone, no unique evidence deleted. Distinct
fidelity levels (L1–L4, mid and high fidelity) are stages, not duplicates.
