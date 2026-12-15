# From wireframe to render

An accepted wireframe feeds its high-fidelity reference (stage 6); it is not a
dead end. What it may do depends on where it came from.

| The wireframe was drawn | It goes to the image model as | The prompt's verb |
|---|---|---|
| **From a picked design** (the backward order, [generate first](generate-first.md)) | image 1, next to the picked screen as image 2 | "Redesign this screen to final quality": image 1 is the content and priority map, image 2 is the look |
| **Before any design** (a structure sketch, a brownfield layout) | never as an image: its block list goes into an idea-round prompt as words | "Design this page"; the wireframe is used afterwards as a checklist that nothing is missing |

Measured 2026-12-01:
- An attached wireframe anchors the composition, whatever the words say.
- "Keep every block's position" returned the wireframe in colour.
- "Redesign it" with the wireframe as the edited image still stayed close to the wireframe.

So a wireframe drawn before any design never goes as an image. The words never ask to keep positions.

## A text-heavy screen is rendered in code

A product screen, dashboard, chart, table or labelled map must show every word and number exactly, which the image
model cannot (owner, 2026-12-15). Its final render is built in code, in the same chain: either `generate_image` with
`render="code"` and `reference=[wireframe, pick]` (the model writes HTML/SVG with real fonts and returns the PNG and
its source), or the agent writes one self-contained HTML file from the wireframe and renders it with `render_html`.
Steps 1–3 and 5 below are unchanged; step 4 uses one of these two.

The source (`.source.html` / `.svg`) is filed with the wireframe revision and is the starting markup of the
hand-off story (design stage 9, delivery Stage 1, [to Storybook](to-storybook.md)). Once the story exists, its own render (`render_html` of the story iframe)
replaces the mockup as the reference; a loose HTML mockup is not kept beside it. The image model stays for
illustrations, photos, icons and mood scenes; inside a code-built screen a photo is a flat placeholder until the real
one, and a generated illustration goes in as an `<img>`.

## Steps (a wireframe drawn from a pick)

1. **Label the blocks.** Each block carries a short id chip in the SVG: `B1
   hero`, `B2 quote table`, `B3 proof band`. In `frames.mjs` a band's `label`
   is its chip, so start each label with the id. Hand-drawn SVGs use the same
   chip. Every prompt for that page uses the same names.
2. **Export the whole wireframe as a PNG** at its intended viewport width (1440 or 390).
   Follow the [wireframe export recipe](../custom-template/design/wireframes/README.md) in the build host's dev image.
   Run the renderer from the project's existing Storybook app so it can load Playwright. Keep the generated PNG out of Git.
3. **Write the prompt** in this order:
   1. Role and verb: "You are a senior product designer. Redesign this screen
      to final quality. Image 1 is only the content and priority map, not the
      design. Image 2 is the look to reach."
   2. What must survive: the blocks in priority order by id, the key texts and
      numbers, the one primary action, the honesty lines, and every row of the
      owner's requirements register (`requirements.md`) that bears on this
      page, walked in full before writing.
   3. What is free: sizes, alignment, card styles, merging or splitting
      blocks, density, micro-typography, and the numbered ideas from the
      pick's register entry.
   4. The look from the design guide: tokens, type voices, where the accent
      may appear, the exclusions.
   5. "The id chips are not part of the picture."

   Never write "keep the layout exactly", "same positions" or "do not move
   blocks".
4. **Generate** with `generate_image`, image 1 the wireframe and image 2 the
   picked screen, in the project's image tool and series (named in the
   project's custom layer). Use a fresh generation, not an edit of the
   wireframe: the image being edited anchors hardest.
5. **Review** as any candidate ([reviews](reviews.md)). Judge the render
   against the wireframe on content and priority only. Judge the design on
   the review score. A missing block is fixed by a sharper line for that
   block. Then check it against every bearing row of the requirements register,
   not only against the last accepted picture: a broken row fails the render
   unless the owner's change is recorded as a new row.

A project trial used these two inputs to produce accepted desktop and phone references for two page families.
Its records identify the wireframe, the selected concept and the reviewer's decision. Record the outcome for each
new family in its own [acceptance record](reviews.md#acceptance-record).

## Pacing and provenance

- At most two attempts per picture, then report what is still wrong. No
  variant loops "to compare".
- Next to each render, in its acceptance record or asset register entry
  ([layout](layout.md)), record:
  - the wireframe source path and its revision;
  - the exported PNG's size;
  - the picked screen attached and its numbered ideas;
  - the full prompt;
  - the image tool and series;
  - the attempt number.

  The record makes a render reproducible after the wireframe changes.
- A wireframe change after acceptance sends the page back through these steps
  for the changed blocks only.
