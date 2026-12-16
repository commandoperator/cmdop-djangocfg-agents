# Design flow

How a product's interface goes from evidence and references to accepted
designs, then into stories and code. The flow is general; the product's brand,
pages, references and decisions live in its own design folder
([layout](layout.md)), started from
[`custom-template/design/`](../custom-template/design/README.md).

The design owns **structure and look**; existing code supplies **parts**; the
story is where the two meet ([Storybook first](../storybook/README.md)).

## Stages

The numbers below identify design milestones. The wider [delivery stages](../release/stages.md#the-line) call design Stage 0 and the Storybook handoff Stage 1. Each design milestone ends with its gate. A later discovery sends work back to the stage
that owns the problem; do not regenerate what it did not touch.

| # | Stage | What it produces | Gate |
|---|---|---|---|
| 1 | **Discover** | First, always: the product's business logic and competitor journeys observed through Chrome DevTools MCP at desktop and phone widths, distilled into a skeleton of page families and navigation ([discover](discover.md)). Greenfield: audience, goals, journeys, page families. Brownfield: rendered screens of the running product (desktop and phone, captured with `discovery/capture.mjs`), routes, components, data contracts; AS-IS strengths and friction; a retain / improve / merge / remove / add matrix; a TO-BE with rationale; the app brief for the image model ([generate first](generate-first.md#the-app-brief-comes-first)) | Representative screens and constraints understood (about 20% discovery, 80% forward design); observed defects kept apart from hypotheses |
| 2 | **Generate** | Award-level screens, generated from a written description before any wireframe ([generate first](generate-first.md)): directions that differ in hierarchy, layout, interaction or framing; each prompt constrains only the hard rules, the required elements and a few exact strings, and leaves the composition free | Three directions per key family by default, or the scope recorded by the project owner. Keep every result with its prompt and inputs, with at most two attempts per direction. |
| 3 | **Pick and take apart** | The selected screens or parts of screens, then the ideas taken apart from them: a numbered list per screen of what the image model showed that is worth keeping (a hero's anchor figure, a row's live value, a sidebar's grouping), each with the screen it came from | The actual chooser and rationale recorded beside each pick, including explicit delegation when used; every idea that goes forward is on the list; no tokens locked yet |
| 4 | **Distill** | The design guide, distilled from the picks: identity, tokens, type, spacing, layout, navigation, components, imagery, responsive rules, page families; the logo package ([brand assets](brand.md)) | One guide, no contradictions; proposed and approved decisions marked |
| 5 | **Structure** | SVG wireframes built from the picks, in levels: L1 global shell, L2 contextual shells and page frames, L3 every distinct page family, L4 the atlas assembled from the saved L3 sources | Shell and information architecture accepted before detailed pages; every journey covered without competing controls |
| 6 | **Render** | High-fidelity references, one page at a time in dependency order: the wireframe PNG plus the picked screen attached to ChatGPT ([wireframe to render](wireframe-to-render.md)); a text-heavy screen is rendered in code ([why](wireframe-to-render.md#a-text-heavy-screen-is-rendered-in-code)) | Each candidate carries every wireframe block in its priority and passes the review score ([reviews](reviews.md)) |
| 7 | **Accept** | The acceptance record per candidate, the page spec updated, the asset register entry | Recorded in the same cycle, before the next candidate ([reviews](reviews.md#acceptance-record)) |
| 8 | **Cross-page review** | Accepted screens side by side; end-to-end journeys walked | Shell, navigation, repeated actions and return paths consistent |
| 9 | **Hand off** | Stories built to the references ([to Storybook](to-storybook.md)) | The done gate: side-by-side reviewed, every departure fixed or recorded |
| 10 | **Learn** | Guide and process updated; a checkpoint when the process changed | Lessons in the page that owns them; superseded guidance archived |

Where each stage's output lands in the product (folder by folder, with file templates): the template's
[`design/README.md`](../custom-template/design/README.md), installed at `@design/` by `make practice-init-templates PRACTICE_DESIGN=1` at first setup.

**Backward design** (owner, 2026-12-01): we start from the end. First the best screens the image model can make from
a description, as we want to see the product; we look at all of them, pick, and take apart the good ideas they show.
Only then are the picks laid out as SVG wireframes, and the wireframes are turned back into the design we fixed: the
final render gets the wireframe and the pick together. A wireframe drawn before the pick freezes an admin draft; a
render made from a wireframe or a template alone copies its look (CMDOP pilot, 2026-12-01).
The same holds for characters: a mascot or recurring object is made once as an approved master picture, and every
later picture starts from that image, never from a text description again ([master first](characters.md)).

## Rules that hold at every stage

- **Evidence before opinion.** Inspect the rendered thing (a screen, a
  generated image, a story) before judging it; a tool's success is not a look.
- **Deterministic structure.** Wireframes and atlases are editable sources
  (SVG or a generator), validated and rendered, not prose or chat sketches. A
  generated picture never establishes routes, permissions or capabilities.
- **Wireframes are block compositions, not long reads.** Before drawing (Stage 5), list every
  block of the page: an ID, the user's job it serves, its priority, the real data, states and
  actions it holds, the existing component or pattern it uses, its place and weight at the wide
  width, and separately whether and where it appears in the phone composition (next rule). The drawing then shows a real hierarchy: the
  focus or decision first, then conditional attention, collections, filters, supporting context,
  and disclosure or an inspector. Blocks are told apart by spacing, alignment, dividers or a
  shared boundary that means something, not a card around every row. The render
  ([wireframe to render](wireframe-to-render.md)) carries these same block IDs (owner,
  2026-12-03; CMDOP simple-interfaces W2/W3).
- **The phone is its own composition.** A page's phone version is a separate, simpler composition
  chosen per page family, not the desktop layout stacked into one column. Phone visitors come with
  fewer, shorter tasks: the phone puts those first and defers the rest. Each page family gets its own
  phone block list, wireframe and render at 390 (Stages 5 and 6), ordered for the phone rather than
  inherited from the wide one. Content kept for search (long text, comparisons, reference blocks) is
  not removed from the phone: search engines index the phone page (mobile-first indexing), so text
  missing there is missing for search. It moves lower and collapses (a disclosure or accordion), and
  the phone block list says so. Share components between the two where reuse is easier, but not as a
  rule: sometimes the phone needs its own part. Phone and tablet are designed together, in the same
  step: for each page family, record whether the tablet uses the widened phone composition or its
  own, and review the 390 and 768 renders side by side. The desktop composition stays separate. Two
  compositions, not one layout fought over two screens (owner, 2026-12-16; one product's design
  guide, T23).
- **Shell types.** Pick the shell the product needs: an application shell (a
  rail or sidebar, workspaces) or a site shell (header, full-width bands, a
  closing band, no rail). Wireframe frames follow the chosen shell at the
  product's real widths (1440 and 390), taken from its CSS.
  A site shell can start from `design/wireframes/frames.mjs`: L2 page frames
  and a component sheet generated from a JSON file of the product's brand,
  nav, sizes and pages as lists of bands (`frames.example.json`);
  `render.mjs` renders them to PNG and fails on an SVG that does not parse.
- **An interface is a real screenshot or a code render, never an image-model picture** of finished UI: exact text and
  numbers come only from a browser drawing real fonts ([text-heavy screens](wireframe-to-render.md#a-text-heavy-screen-is-rendered-in-code)).
  Idea rounds may still compose freely; the accepted render of a text-heavy screen is code.
- **Composites prove nothing.** A board or collage summarises individually
  reviewed states; it cannot pass a state that failed alone.
- **Never invent.** Sample values in a reference are not data; a capability
  the product does not have is marked as proposed.
- **One register of the owner's requirements.** Every owner statement about
  the design becomes a row of the design folder's `requirements.md` in the same
  turn: an id, the requirement, the owner's words and date, where it is
  checked. Guides, specs and decisions explain a requirement and cite its id;
  none holds a requirement that has no row. Before each prompt, wireframe,
  render or story, walk the whole register and check the result against every
  row, not only against the last accepted picture; a departure is a recorded
  decision that names the row. A requirement spread over several documents and
  checked against the last picture is lost, and an agent's line saying the
  opposite survives (owner, 2026-12-15: a full-width layout with a collapsing
  left menu disappeared while "no left menu" stayed in a guide).
- **One owner per rule.** A decision lands in the guide or spec that owns it,
  quoted and dated ([design guides](guides-upkeep.md)); not in a chat, not
  twice. An owner requirement's one place is its register row.
- **Checkpoint at turns.** A finished phase, a reversed architecture, a failed
  hypothesis or an owner decision that changes the process gets a checkpoint
  ([reviews](reviews.md#checkpoints)).

## Pages

| Page | What |
|---|---|
| [layout.md](layout.md) | The design folder, visual intake, naming, the asset register, implementation decisions |
| [discover.md](discover.md) | Stage 1: business logic and competitor research first, then the skeleton (page families, navigation, patterns) the brief and wireframes build on |
| [characters.md](characters.md) | Master first: a mascot, character or recurring object is made once as an approved master picture, kept in the brand assets, and every later picture starts from it as the reference image |
| [generate-first.md](generate-first.md) | Stages 2 and 3, backward design: award-level screens from a description before any wireframe, the pick, the ideas taken apart |
| [wireframe-to-render.md](wireframe-to-render.md) | An accepted wireframe as the reference image of its render: block labels, PNG export, annotated prompt, provenance |
| [prompt-template.md](prompt-template.md) | The fill-in prompt for an idea-round screen and for a final render, with the lessons each line encodes |
| [reviews.md](reviews.md) | The review score, the acceptance record, checkpoints, the process review |
| [discovery/capture.mjs](discovery/capture.mjs) | Stage 1 brownfield captures: one route per family at 1440 and 390, read-only, with an `index.json`; config shape `discovery/capture.example.json` |
| [to-storybook.md](to-storybook.md) | From an accepted reference to a story and code: precedence, typed mocks, the done gate |
