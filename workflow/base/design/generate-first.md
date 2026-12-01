# Generate first (backward design, stages 2 and 3)

The owner's order (2026-12-01): we generate how we want the product to look before we draw a single wireframe, look
at all of it, pick, and take the good ideas apart. Only then come the SVG wireframes ([layout](layout.md)), and the
final render turns each wireframe back into the picked design ([wireframe to render](wireframe-to-render.md)).

## Why this order

A render asked to "keep every block of this draft and raise the craft" gives the draft back, larger (CMDOP, first
pilot of 2026-12-01: the template screen came back almost pixel for pixel with website-sized type). The image model
designs well only when it is free to compose, and it composes toward what it is shown. So it is shown the bar (award
references) and told the content, never a layout to keep.

## The app brief comes first

Before the first screen, write one brief of the whole application for the image model (owner, 2026-12-01), kept in
the product's design folder as `brief.md`:

- what the product is and who uses it, in two sentences;
- each surface (desktop window, web panel, site, phone) and its shell: sidebar, header, what is always visible;
- the navigation tree: every page family, one line each on what the person sees and decides there;
- the style requirements: palette, type, density, where colour is allowed, what never appears;
- the bar: the award references and the quality taken from each.

Every prompt carries the brief, whole, after the direction and the screen ("Direction B, …. Now this screen: …" first, then "The whole
application, for context"), so the model sees the whole product, keeps the shell consistent and decides how the page
fits it. The screen goes first because the image tool may refuse prompts that begin the same way as a recent one. The brief changes only when the product does.

## Three named directions per page family

Divergence is designed, not hoped for (owner, 2026-12-01: one direction per screen converged; the model was given too
little freedom). Before generating, name **three directions** for the family, each differing on purpose on one axis:

| Axis | What changes |
|---|---|
| Information hierarchy | what reads first and what is quiet |
| Layout strategy | how the page is divided and grouped |
| Interaction model | how the person acts: browse, ask, act on objects |
| Product framing | what the product is to the person on this page |

Example, a home of a computers product: (A) instrument-first, one anchor figure and meters; (B) timeline-first, what
happened and what is next; (C) spatial, the computers as objects you act on. A direction may be led by a named award
quality: without a named bar the model drifts to the generic SaaS dashboard, with one it brings the idea (CMDOP pilot,
2026-12-01: the award-led prompt gave the page its anchor figure). One call per direction, never batched in one
prompt. Generate the shell's key families first (the home, a list, a detail, activity); the rest follow the picks.

## The prompt: constrain what, free how

One screen per prompt, in the product's image series (named in the product's custom layer). Template and the reason
for each line: [prompt template](prompt-template.md). In this order:

1. **The direction and the screen** ("Direction B, timeline-first. Now this screen: …"). The brief goes last.
2. **The frame**: a shipped product, described as if it already exists ("the final reference screen of a premium
   <desktop app | web panel | site> that would win an Apple Design Award"), theme, aspect (3:2 desktop, 9:19.5
   phone), flat straight-on screenshot, no device frame. No concept-art words (concept, mockup, render, Dribbble).
3. **The product and the page in one sentence each**: who looks at it and what they must see, decide or do.
4. **Constrain only what must hold**:
   - the product's hard rules: palette, colour means state, one primary action, the never-list;
   - the required elements, by meaning (the subject, what needs the person, the list, what is happening now);
   - three to six strings that must read exactly, in quotes, in the product's own copy.

   The rest of the content "exists off-screen": do not inventory every row and fact. A full inventory over-constrains
   the result. Never attach a screenshot of the current page or a template in this round: even labelled "content only,
   do not copy its look", the model redraws it (CMDOP, 2026-12-01, twice).
5. **Leave the how open**: composition, grouping and emphasis are the model's. Say what reads first as intent, never
   boxes. Two measured failures bound this freedom (2026-12-01):
   - **Look left free converges on the model's house style.** Three free home directions came back in one skin (a
     night sky with mountains, glass panels, violet gradient buttons, a glowing object); only their structural devices
     were useful. So each direction also names a concrete art direction, and every prompt carries the anti-default
     list: no night sky or mountains, no glass panels, no violet or purple gradients, no glowing objects.
   - **Everything fixed converges on one tidy screen.** A prompt with the hex palette, every string and a block list
     gave the same screen in every direction, with no character. Fix the hard rules and a few strings, not the whole
     page.
   - **Free prompts invent claims.** Content is "these words only": invent the layout, never claims, numbers,
     history or metrics the product does not have.
6. **Craft rules**, the same in every prompt: hierarchy through spacing and type before cards, borders or shadows; no
   cards inside cards; one primary action; at most two fonts; body 14–16 px for the web (13–14 for a dense desktop
   instrument).
7. **Images by numbered role**: "image 1 = layout map", "image 2 = style to take: its qualities, not its colours or
   content". At most two award images in this round. Never ask for a copy of another product's identity.

## Iterate by edit

A result that is close is improved by editing it, not by a new generation: pass the picture back with **one** change
and say what must stay. Use refine or edit for defects only; when the result drifts, restate the critical
constraints. Count the attempts per direction: at most two (the first generation and one edit or refine), then the
owner chooses.

## Pacing

Three directions cost about three times the pictures of one. Plan the key families first and spread the rest over
days, inside the image account's limits (all sessions on one account share them; the custom layer names the
numbers). One screen at a time; no variants "to compare" beyond the three directions.

## Pick and take apart (stage 3)

The owner looks at the three directions side by side with the current product and picks: a whole screen, or parts
of different directions. For each pick, write in the asset register ([layout](layout.md)):

- the file, its prompt, inputs (attached images) and attempt number;
- the owner's words;
- **the ideas taken apart**, numbered, each with the direction it came from: what the screen shows that goes forward ("1. the hero's anchor is the big
  '2 of 3'; 2. each resource is a thin inline meter, not a table cell; 3. sidebar rows carry the computer's state").
  An idea that is not on the list does not reach the wireframe. A generated picture never establishes routes,
  permissions or capabilities: an idea that needs a capability the product lacks is marked proposed.

Then distill the guide from the picks (stage 4) and lay the picks out as wireframes (stage 5).
