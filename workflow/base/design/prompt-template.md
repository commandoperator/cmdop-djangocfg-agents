# Prompt templates

Fill-in prompts for the two kinds of image request in the design flow. Each
line encodes a lesson, noted after it, so the template is not re-derived from
scratch. The product's image tool and series are named in its custom layer.

## An idea-round page (stage 2, default)

Three pictures per page family, one per direction, each a tall full page ([generate first](generate-first.md#three-tall-pictures-one-per-direction-default)).
Send the same prompt three times with only the direction line changed, one job at a time.

```text
Direction <A|B|C> of three for <SURFACE>'s "<page family>" page. You are the art
director: invent how this page could look at all - its structure and its look
(type, colour, imagery, density) - as a real shipped product, different from what
a typical template would give. [Direction <A|B|C>: <axis or idea, only when the
brief asks for a particular comparison>.]

Design it in depth: first think through what a person deciding here needs on the
whole page, section by section, below the fold included, then draw every detail a
shipped product has (metadata, counts, secondary actions, helper text, empty and
active states). Fill it from the data below; labels are yours, facts only from
the data.

Format: ONE tall vertical long-screenshot of the whole page, header to footer, at
<1440 | 390> px wide, portrait <2:3 | 9:19.5>, flat, no device frame, readable at
real product sizes.

The bar: image 1 is <the best competitor screen for this family, same width>. Match
or beat its quality and density; do not copy its identity, layout or text.

Product: <two sentences from brief.md>.
Data: <several real records with their real fields>.
Must read exactly: <header and footer strings>; <every string that must survive,
in quotes, the title and lead included>; exactly one primary action "<its label>".
Facts only from the data: invent the layout, the look and functional labels, never
claims, numbers or names.
Never: <the product's hard bans>; no night sky or mountains, no glass panels, no
violet or purple gradients, no glowing objects, no concept-art or illustrated maps.
```

Why: a strict prompt gave one tidy screen in every direction, and a three-column
sheet hid width and density, so a whole look read as a toy (2026-12-15). The
real competitor screen keeps the free look at product quality. A prompt that
listed only strings returned the top of the page and nothing below the fold, so
the round asks for depth and gives data, not a string list (2026-12-15).

## A quick structure sheet (optional)

Only when width and density do not matter: three directions side by side on one picture.

```text
Idea sheet for <SURFACE>'s "<page family>" page: ONE image, landscape 3:2, showing
THREE different full-page <desktop | phone> designs side by side as tall vertical
long-screenshots, labelled "A", "B", "C" in small caps above each column, on a plain
<board colour> board. Invent three structurally different pages - not three
variations of one layout.

Product: <two sentences from brief.md>.
Every page has: <every string that must survive, in quotes>; one primary action "<its label>".
Use these words only: invent the layout, never claims, numbers or names.
```

Why: one picture costs a third of a round (2026-12-02), but its columns cannot
show desktop density; never use it to choose a look.

## An idea-round screen with a named art direction

Use when the brief fixes the axes or the look for each direction.

```text
Direction <A|B|C>, <name>: <the one axis it changes, as intent>.
Now this screen: <SURFACE>, <page family>. The final reference screen of a shipped,
premium <desktop app | web panel | site> that would win an Apple Design Award;
<light | dark> theme, <3:2 | 9:19.5>, flat straight-on screenshot, no device frame.
[Led by <award>: <the quality to take>.]

Art direction: <a concrete look for this direction, e.g. "editorial print, warm
paper, one ink accent">.

It must show: <required elements, by meaning>. These read exactly:
"<string 1>", "<string 2>", "<string 3>". Use these words only: invent the
layout, not claims, numbers or history. For a single viewport, other content can sit off-screen;
composition, grouping and emphasis are yours.

Rules: exactly one primary action ("<its label>"); colour means state, status is
a dot plus its word; hierarchy through spacing and type before cards, borders or
shadows; no cards inside cards; at most two fonts; body <14–16 | 13–14> px;
no gradients, no fake logos, no lorem ipsum, no feature not named here; no night
sky or mountains, no glass panels, no violet or purple gradients, no glowing objects.
[Image 1 = style to take: its qualities, not its colours or content.]

The whole application, for context (keep the shell consistent with it):
<brief.md, whole>
```

Why each line is there:

- **The direction first.** In the 2026-12-01 trial, naming the structural difference for each separate screen helped the alternatives diverge.
- **Screen first, brief last.** The image tool may refuse a prompt whose
  start matches a recent one, and every prompt shares the brief.
- **"Shipped".** Describing the product as existing gives a product; concept
  words give concept art.
- **"Design it in depth" and a data pack.** A list of strings is drawn as a
  header and a few cards; asking the model to think the whole page through,
  with real records to fill it, gives sections below the fold, metadata,
  secondary actions and states (2026-12-15). The pack is facts, not a layout.
- **Required elements and a few exact strings, the rest off-screen.** A full
  content inventory of the layout over-constrained the result; constrain what,
  free how. (Data records are not an inventory: they say what is true, not
  where it goes.)
- **The award named in words.** It carries most of the quality even without
  images. Without a named bar, the model drifts into a generic SaaS dashboard.
- **No screenshot of the current page or a template.** It was copied twice
  even when labelled "content only".
- **"Exactly one primary action".** Otherwise the model adds a second one.
- **The anti-default list, and a real screen as the bar.** Left free with no
  bar, the look converges on the model's house style (night sky, glass, violet
  gradients, a glowing object) or on a concept-art toy; a shown competitor
  screen keeps the free look at product quality.
- **"These words only".** Free prompts invented past campaigns and a metric
  the product does not have.
- **"Dot plus its word".** Otherwise the model turns status words into tinted
  pills.
- **Numbered image roles.** An unnamed image is read as the layout to copy.

## An edit (any stage)

```text
Edit this image. Change only: <one change>. Keep exactly: <what must stay>.
```

One change per edit; restate the critical rules if the last result drifted.

## A final render (stage 6)

Use [wireframe to render](wireframe-to-render.md): the verb is "Redesign this
screen". Image 1 is the wireframe (drawn from the pick), and it is only the
content and priority map. Image 2 is the picked screen, and it gives the look.
The numbered ideas come from the pick's register entry. Never write "keep the
layout exactly" or "same positions".

## Pacing

- All sessions on one image account share its limits. Plan the key families
  first (the home, a list, a detail, activity) and budget the rest per day.
- Queue the jobs and collect each result. Do not run parallel bursts.
- After a crash, check that a collected picture is really yours before
  keeping it.
- At most two attempts per direction (or per sheet): the generation and one
  edit or refine.
- A sheet costs one picture per family, three separate directions three; the
  custom layer names the account's hourly and daily limits.
