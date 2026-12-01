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

Every prompt carries the brief, whole, after the screen's own part ("Now this screen: …" first, then "The whole
application, for context"), so the model sees the whole product, keeps the shell consistent and decides how the page
fits it. The screen goes first because the image tool may refuse prompts that begin the same way as a recent one. The brief changes only when the product does.

## The prompt

One screen per prompt, in the product's image series (named in the product's custom layer). In this order:

1. **The frame.** "The final reference screen of a premium <desktop app | web panel | site> that would win an Apple
   Design Award", theme, aspect (3:2 for desktop, 9:19.5 for phone), flat straight-on screenshot, no device frame.
2. **The product and the page in one sentence each**: who looks at it and what they must see, decide or do.
3. **The content inventory**: every word, fact and state the page must carry, in the product's own copy, grouped by
   meaning (subject, what needs the person, the list, what is happening now), **as words only**. Never attach a
   screenshot of the current page or template in the idea round: even labelled "content inventory only, do not copy
   its look", the model redraws it (CMDOP, 2026-12-01, twice: the panel home and the window home came back as the
   template). Ask it to invent the layout and name one or two ideas to try.
4. **The award references**, two or three, from the product's design research: for each, one line on the quality to
   take ("Tide Guide: sidebar rows that carry a live value; layered surfaces, each with one big confident figure").
   Up to two of their images may be attached (images 2 and 3), with "take their qualities, not their colours or
   content". Never ask for a copy of another product's identity.
5. **The composition, as intent, not boxes**: the anchor of the page, what reads first, what is quiet.
6. **The product's hard rules**: palette, where colour is allowed, density (body and fact sizes), what never appears
   (gradients, invented features, fake logos, lorem ipsum).

## An idea round per page family

Collect different ideas before picking: two or three generations per family, each a different direction. One is
free ("design this page as the best software of its kind would"); one or two are led by a named award quality (the
references in point 4). The awards stay in the prompt as words even when no image is attached: without a named bar
the model drifts to the generic SaaS dashboard; with one it brings the idea (CMDOP pilot, 2026-12-01: the
award-led prompt gave the page its anchor figure). Generate the shell's key families first (the home, a list, a
detail); the rest follow the picked direction.

## Pacing

At most two attempts per direction (a fresh prompt or one refine with concrete defects), one screen at a time, inside
the image tool's limits. A whole surface at once is a batch the owner agreed to; no variants "to compare".

## Pick and take apart (stage 3)

The owner looks at the generated screens side by side with the current product and picks: a whole screen, or parts
of it. For each pick, write in the asset register ([layout](layout.md)):

- the file, its prompt, inputs (attached images) and attempt number;
- the owner's words;
- **the ideas taken apart**, numbered: what the screen shows that goes forward ("1. the hero's anchor is the big
  '2 of 3'; 2. each resource is a thin inline meter, not a table cell; 3. sidebar rows carry the computer's state").
  An idea that is not on the list does not reach the wireframe. A generated picture never establishes routes,
  permissions or capabilities: an idea that needs a capability the product lacks is marked proposed.

Then distill the guide from the picks (stage 4) and lay the picks out as wireframes (stage 5).
