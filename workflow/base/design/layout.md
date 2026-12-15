# The design folder

One stable design folder per product, without a version suffix: `@design/`
beside `@docs/` and `@dev/` when the repository uses `@` folders. Git is its
source of truth; tools read it from the checkout (mount it read-only for
preview and build consumers), never from a second editable copy. Start it from
[`custom-template/design/`](../custom-template/design/README.md).

| Path | Holds |
|---|---|
| `README.md` | Entry: what is active, links to the roadmap and guides |
| `requirements.md` | The owner's requirements register: one row per owner statement about the design (id, requirement, the owner's words and date, where it is checked); superseded rows struck through with a link to their replacement. Every other design document cites these ids ([design flow](README.md#rules-that-hold-at-every-stage)) |
| `brief.md` | The app brief for the image model: product, surfaces and shells, navigation tree, style rules, the award bar ([generate first](generate-first.md#the-app-brief-comes-first)) |
| `ROADMAP.md` | The design plan: phases, current milestone, the next action |
| `discovery/` | `route-inventory.md`, `as-is.md` (the audit and the retain / improve / merge / remove / add matrix), `capture.json` and `captures/<date>/` from the base `design/discovery/capture.mjs` |
| `guides/` | The design guide and its parts: tokens and identity, navigation, responsive contract, components |
| `specs/` | One contract per page family (`<family>.md` from `family-template.md`): goal, picks used, blocks, states, real data, acceptance tests; `route-coverage.md`, `state-matrix.md` |
| `wireframes/` | `l1-global-shell/`, `l2-contextual-shells/`, `l3-page-families/`, `l4-atlas/`: sources (SVG or a generator); renders out of Git |
| `explorations/` | Stages 2–3: one folder per idea round, `<YYYY-MM-DD>-<family>/` with its README (candidates, picks), `prompts/` as sent, and `family--composition--direction.png`; never edited |
| `visual/` | Accepted high-fidelity references (stage 6 renders), flat and curated |
| `visual_new/` | The owner's inbox for images from chat: inspected, then moved |
| `assets.md` | The register: every reference with family, state, score, decision, source and intake status |
| `decisions.md` | Where the build deliberately departs from a reference |
| `reviews/` | Cross-page and pilot reviews |
| `plans/` | Plans bigger than a roadmap row; `handoff.md` for stage 9 |
| `checkpoints/` | Milestone records and their index |
| `archive/` | Superseded references and retired tools, outside every active path |

## Pictures live in Git

Owner rule (2026-12-02): design pictures are committed, so the owner's laptop, the build host and every agent see
the same files and nothing is lost when a session or a machine goes away. In Git: the owner's inbox (`visual_new/`),
accepted references (`visual/`), idea-round pictures (`explorations/`), discovery captures of the product and of
competitors (they cannot be taken again once the sites change), checkpoint pictures, the archive. Only renders that a
committed source regenerates stay out: the PNG of an SVG wireframe (its SVG and generator are in Git).

Keep them light: references and idea-round pictures as PNG at their real size (no 4x exports), captures as JPEG
quality 70 (the capture tool's default); a picture over about 5 MB is resized or converted before it is committed. No
ignore rule may hide a design folder; an inbox is committed, emptied by intake, never ignored.

## Naming

`visual/` is flat: `family--composition--state.png`, lowercase kebab-case
inside each segment. Composition is `wide` (desktop and tablet), `mobile`, or
`shared` where one image genuinely serves both. State is `default`, `initial`,
`results`, `overview`, `selected-<thing>`, `drawers` or another meaningful
state. Scores, acceptance, dates and styles go in `assets.md`, never in the
filename. A superseded original moves to `archive/` with its revision.

## Generated pictures in the product

Art the product ships (heroes, illustrations, empty states) follows the
product's `guides/art-direction.md`:

- **Measure the slot first,** at 1440, 768 and 390, and generate for its real
  size and crop.
- **Prefer a cutout** with alpha over a baked background, trimmed to its
  alpha bounds, so it sits on both themes.
- **Never generate** listing or product photos, logos, flags, avatars or
  third-party brands. The project's own logo is made by
  [brand assets](brand.md): geometry plus traced lettering, never a generated master.
- **Keep provenance** in a `README.md` beside the art: the tool, the job,
  the prompt, the source size, the sha256, and the check on light and dark.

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
