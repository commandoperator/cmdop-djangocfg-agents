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

## Steps (a wireframe drawn from a pick)

1. **Label the blocks.** Each block carries a short id chip in the SVG: `B1
   hero`, `B2 quote table`, `B3 proof band`. In `frames.mjs` a band's `label`
   is its chip, so start each label with the id. Hand-drawn SVGs use the same
   chip. Every prompt for that page uses the same names.
2. **Export a PNG** of one viewport at the frame's real width (1440 or 390),
   on the build host, in the dev image:
   `node design/wireframes/render.mjs <svg dir> <png dir>`, run from the
   Storybook app. Image models take raster files, not SVG. Keep the PNG out of
   Git; it is regenerated from the SVG.
3. **Write the prompt** in this order:
   1. Role and verb: "You are a senior product designer. Redesign this screen
      to final quality. Image 1 is only the content and priority map, not the
      design. Image 2 is the look to reach."
   2. What must survive: the blocks in priority order by id, the key texts and
      numbers, the one primary action, the honesty lines.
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
   block.

Status: the two-image render (wireframe from a pick, plus the pick) has no
measured result yet. The first project to run it records the outcome here.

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
