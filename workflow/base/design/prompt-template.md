# Prompt templates

Fill-in prompts for the two kinds of image request in the design flow. Each
line encodes a lesson, noted after it, so the template is not re-derived from
scratch. The product's image tool and series are named in its custom layer.

## An idea sheet (stage 2, default)

One picture per page family: three directions side by side ([generate first](generate-first.md#the-idea-sheet-three-directions-in-one-picture-default)).

```text
Idea sheet for <SURFACE>'s "<page family>" page: ONE image, landscape 3:2, showing
THREE different full-page <desktop | phone> designs side by side as tall vertical
long-screenshots (each the whole page from header to footer, scaled down), labelled
"A", "B", "C" in small caps above each column, on a plain <board colour> board with
even gutters. You are the art director: invent three structurally different pages
(hierarchy, layout, framing, how the content is shown) - bold and different, not
three variations of one layout. [Directions: A <axis>, B <axis>, C <axis>.]
[Image 1 = style to take: its qualities, not its layout.]

Product: <two sentences from brief.md>.
Fixed look: <palette, type, rules, where the accent goes, the never-list>.
Every page has: <header and footer strings>; <every string that must survive, in
quotes, the title and lead included>; one primary action "<its label>".
Use these words only: invent the layout, never claims, numbers or names.
```

Why: one picture costs a third of the round and one upload; the three structures
are compared on one sheet; the model chose structures that differ (2026-12-02).
Strings left out are written by the model, so every one that matters is given.

## An idea-round screen (one direction alone)

Use one picture per direction when the decision needs a [complete screen or task](generate-first.md#choosing-a-complete-screen-or-task). For a whole homepage, ask for every agreed section through the footer in one legible composition. Give every direction the same content and task.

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
- **Required elements and a few exact strings, the rest off-screen.** A full
  content inventory over-constrained the result; constrain what, free how.
- **The award named in words.** It carries most of the quality even without
  images. Without a named bar, the model drifts into a generic SaaS dashboard.
- **No screenshot of the current page or a template.** It was copied twice
  even when labelled "content only".
- **"Exactly one primary action".** Otherwise the model adds a second one.
- **A named art direction and the anti-default list.** Left free, the look
  converges on the model's house style (night sky, glass, violet gradients,
  a glowing object); the freedom should go into structure.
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
