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

The brief is written from the stage 1 skeleton ([discover](discover.md)): the product model and the competitor
study decide the page families and the navigation tree before any screen is generated. Use the linked observations and reference screens from the Chrome DevTools MCP walkthrough when briefing ImageGen.

Before the first screen, write one brief of the whole application for the image model (owner, 2026-12-01), kept in
the product's design folder as `brief.md`:

- what the product is and who uses it, in two sentences;
- each surface (desktop window, web panel, site, phone) and its shell: sidebar, header, what is always visible;
- the navigation tree: every page family, one line each on what the person sees and decides there;
- the style requirements: palette, type, density, where colour is allowed, what never appears;
- the bar: the award references and the quality taken from each.

Each idea-round screen prompt carries the whole app brief after the direction and the screen ("Direction B, …. Now this screen: …" first, then "The whole
application, for context"), so the model sees the whole product, keeps the shell consistent and decides how the page
fits it. The screen goes first because the image tool may refuse prompts that begin the same way as a recent one. The brief changes only when the product does.

## Three named directions per page family

Use three distinct compositions per key page family by default. Record the scope and count if the project owner chooses a different comparison. The model normally chooses the structures and labels them A, B and C.
When the brief calls for a particular comparison, name the alternatives before generating. These axes describe what can differ.

| Axis | What changes |
|---|---|
| Information hierarchy | what reads first and what is quiet |
| Layout strategy | how the page is divided and grouped |
| Interaction model | how the person acts: browse, ask, act on objects |
| Product framing | what the product is to the person on this page |

Example, a home of a computers product: (A) instrument-first, one anchor figure and meters; (B) timeline-first, what
happened and what is next; (C) spatial, the computers as objects you act on. A direction may be led by a named award
quality: without a named bar the model drifts to the generic SaaS dashboard, with one it brings the idea (CMDOP pilot,
2026-12-01: the award-led prompt gave the page its anchor figure). Generate the shell's key families first (the home,
a list, a detail, activity); the rest follow the picks.

## Three tall pictures, one per direction (default)

The round is **three separate pictures, one per direction, each a tall vertical full page** from header to footer
(owner, 2026-12-15). The model is the art director: it invents how the page could look at all, its structure and its
look, so the three are different products, not three skins of one layout. Template:
[prompt template](prompt-template.md#an-idea-round-page-stage-2-default).

Why it replaced the one-picture sheet (two products, 2026-12-02 and 2026-12-15):

- **A sheet hides density.** Three columns on one 3:2 picture read as narrow pages: few cards per screen, large type,
  oversized logos. A whole look was rejected as a toy on such a sheet, while the same page drawn alone at full width
  with a portal screen as the bar was accepted at first sight.
- **A strict prompt gives one tidy screen.** A fixed palette, every string and a block list returned the same page in
  every direction. The owner asked for more freedom so the model proposes what a page can be.
- **Cost.** Three pictures cost three jobs and three uploads (about 14 minutes in a queue, against under 2 for a
  sheet). Plan the round within the image account's limits.

So:

- **Free the how, fix the what.** Fixed: the required strings and facts, one primary action, the product's hard
  bans. Free: composition, grouping, emphasis, type, colour, imagery. Name axes or an art direction only when the
  brief calls for a particular comparison.
- **Ask for depth.** Ask the model to think the page through as its product designer before drawing: every section
  a person deciding on this page needs, top to bottom and below the fold, and every detail a shipped product has
  (metadata, counts, secondary actions, helper text, empty and active states, trust cues). A hero and a few cards
  is not a page: a prompt that listed only strings returned only the top of the page, with nothing below the fold
  (2026-12-15). Give a data pack rather than a string list: several real records with their real fields.
  Functional labels and section names are the model's; facts, numbers and names come only from the pack.
- **The bar is a real screen.** Attach the family's best competitor screen of the same width as image 1 (stage 1,
  [discover](discover.md)): it anchors quality and density without being copied. A look invented with no shown bar
  drifts to the model's house style or to a concept-art toy.
- **Give every string that must survive**, the lead included: where the brief leaves a gap, the model writes copy.
- **A sheet is the index, not the round.** Compose the three pictures side by side afterwards for the owner if useful;
  generate a one-picture sheet only for a quick structure check where width and density do not matter.
- If one direction needs a closer look, edit it alone. Record the pick and its useful ideas, distill the guide, then
  draw the wireframe.

## Choosing a complete screen or task

Choose the surface that lets the reviewer make the actual decision. For a new public homepage whose section order, discovery and contact path are in question, generate each direction as a separate, readable page from header and navigation through the final section and footer. Give A, B and C the same audience, brand, required content, language and primary task. Vary structure and emphasis. Inspect each at readable width and compare the first viewport as well as the complete scroll. A contact sheet can index the originals.

For a dashboard, compare the working view and the state in which the operator must decide. For a native app or a focused transaction, compare the relevant screen or short sequence through its outcome. An accepted reference that still covers the task can go directly to the handoff.

Label each candidate with a file or revision. Record concrete tradeoffs and any requested editorial ratings beside the options. Record the chooser's decision separately. If the project's brief reserves final approval for the owner, record their approval of the identified wide and phone renders before building the story or page.

## The prompt: constrain what, free how

One screen per prompt, in the product's image series (named in the product's custom layer). Template and the reason
for each line: [prompt template](prompt-template.md). Before writing it, walk the whole owner's requirements register
(`requirements.md`, [design flow](README.md#rules-that-hold-at-every-stage)): every row that bears on this family goes
into the prompt as a hard rule or a must-read string. In this order:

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
   - **Look left free with no bar converges on the model's house style.** Three free home directions came back in one
     skin (a night sky with mountains, glass panels, violet gradient buttons, a glowing object); only their
     structural devices were useful. So the look stays free but is anchored by a real competitor screen (image 1),
     and every prompt carries the anti-default list: no night sky or mountains, no glass panels, no violet or purple
     gradients, no glowing objects.
   - **Everything fixed converges on one tidy screen.** A prompt with the hex palette, every string and a block list
     gave the same screen in every direction, with no character. Fix the hard rules and a few strings, not the whole
     page.
   - **Free prompts invent claims.** Content is "these words only": invent the layout, never claims, numbers,
     history or metrics the product does not have.
6. **Craft rules**, the same in every prompt: hierarchy through spacing and type before cards, borders or shadows; no
   cards inside cards; one primary action; at most two fonts; body 14–16 px for the web (13–14 for a dense desktop
   instrument).
7. **Give each reference a numbered role.** Image 1 is the best competitor screen for this page family from
   [discovery](discover.md). Name the qualities to take, such as how it groups filters or makes the primary action visible.
   Image 2 is an award reference for the quality of execution. Use at most two images in this round. Never ask for a copy of another product's identity, layout or text.

## Iterate by edit

A result that is close is improved by editing it, not by a new generation: pass the picture back with **one** change
and say what must stay. Use refine or edit for defects only; when the result drifts, restate the critical
constraints. Count the attempts per direction: at most two (the first generation and one edit or refine), then make the pick below.

## Revise a selected reference

After choosing a direction, an optional edit can answer a remaining design question. Attach the actual selected image to ChatGPT ImageGen. In your own words, name the improvement you want, what works in the chosen design, and the product behaviour the revision must preserve. Leave room for the model to change the composition.

Save both original images, identify their revisions and keep the brief. Show them side by side at a readable scale and walk through the same task in both. Record what the reviewer would keep, reject or try again, and why. At any approval point assigned to the owner, record the owner's choice of the exact revision. Repeat with the selected image when a new question warrants another comparison. When the task is clear, continue to the editable wireframe.

For example, a booking screen may show both the selected date and nearby availability. Ask a reviewer to identify the date they would actually reserve in each version. If clearer labels help them complete the task, record those labels and their grouping in the editable wireframe, then link that decision to the date-selected Storybook state. Keep unresolved alternatives in the design record.

## Pacing

A round costs three pictures per family. Plan the key families first and spread the rest over
days, inside the image account's limits (all sessions on one account share them; the custom layer names the
numbers). Work on one screen at a time and keep to the agreed directions.

## Pick and take apart (stage 3)

The owner picks a whole screen or parts of several directions. The owner may explicitly delegate that choice to a reviewer.
The person choosing compares the candidates side by side and with the current product where one exists.
For each pick, write in the [asset register](layout.md):

- the file, its prompt, inputs (attached images) and attempt number;
- who made the choice, what they chose and why. Preserve the owner's words when supplied.
  For a delegated pick, record the delegation and identify any direct owner approval separately.
- **the ideas taken apart**, numbered, each with the direction it came from: what the screen shows that goes forward ("1. the hero's anchor is the big
  '2 of 3'; 2. each resource is a thin inline meter, not a table cell; 3. sidebar rows carry the computer's state").
  An idea that is not on the list does not reach the wireframe. A generated picture never establishes routes,
  permissions or capabilities: an idea that needs a capability the product lacks is marked proposed.
- **the register check**: each row of `requirements.md` that bears on the family, met or not. A pick that breaks a
  row goes forward only with the owner's change recorded as a new row, or the break listed as a fix for the render.

Then distill the guide from the picks (stage 4) and lay the picks out as wireframes (stage 5).
