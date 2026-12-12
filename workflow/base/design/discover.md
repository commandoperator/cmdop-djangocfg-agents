# Discover (stage 1): the product and its competitors before any picture

Owner rule (2026-12-02): **every new design starts with research**: what the product's business is and how its
competitors' interfaces solve the same jobs. The result is a skeleton (page families, the navigation tree, what each
page must let a person decide or do) that the app brief, the idea round and the wireframes build on. Generating screens
before this skeleton exists produces a nice picture of the wrong product.

This applies to greenfield and brownfield alike. A brownfield product adds its own AS-IS audit
([capture tool](discovery/capture.mjs), the template's `discovery/as-is.md`); it does not replace looking outward.

## Before starting discovery

At the start of every design project, call `list_pages` through
[Chrome DevTools MCP](../start/chrome-devtools-mcp.md) in the isolated development profile.
If it fails, follow the setup guide and retry before starting design work.
Use this connection for the live competitor walkthroughs below.

## 1. Business logic of the product

Written in the product's `discovery/product-model.md` (template provided), from the owner, the plans, the API and
the data, not from guesses:

- who uses it (roles, including staff and partners), and the job each comes to do;
- the core objects (what the product sells, lists, tracks) and their states;
- how money flows: what is paid, by whom, when, for what limit;
- the main journeys, start to finish, with the decision points and where a person drops out today;
- what the product must never show or promise (legal, data it does not have);
- what is measured as success.

Unknowns are written as questions; a capability the product does not have is marked proposed.

## 2. Competitors and references

Written in the product's `discovery/competitors.md` (template provided). Aim for five to eight products: the direct
competitors, one or two adjacent leaders in the same kind of task, and one or two award-level products as the bar.

How to look:

- **Live competitor sites.** Open each available site through Chrome DevTools MCP. Follow a representative
  visitor task at 1440 and 390 CSS pixels. For example, open a listing from filtered results, then return
  and check whether the filters persist. Record the URL, date, viewport, action, visible result and a
  screenshot of the state that informed the design. Use the existing capture tool for repeatable page sets.
  Browse signed out unless the owner provides an account. If a screen is inaccessible, record that limit
  and identify the source of any gallery or store image used for that screen.
- **Image search** (Google Images and similar) for screens behind a sign-in, for app screens, and for older versions:
  search the product name with the page ("<product> dashboard", "<product> pricing page", "<product> mobile app").
  Keep the source URL of every picture.
- **Stores and galleries**: app store screenshots, design galleries and award pages for the bar.

What to record, per product and per page family: the layout and hierarchy, the navigation, how the primary action is
placed, how lists, filters and detail are done, empty and error states, the copy tone, what works and what does not
for our audience. One line per observation, each with its evidence.

**The best of them become references.** For each page family, mark the one or two competitor screens that solve it
best and say which qualities make them best. They are the first reference images of the idea round (stage 2,
[generate first](generate-first.md), "Images by numbered role"); award products stay the secondary reference for the
craft bar. Register them in `assets.md` with their source URL, as references, not as our designs.

Rules: references are studied, never copied (no logo, no layout clone, no copied text); pictures of other products
stay in the research folder and out of the product and its stories; nothing private is sent to an image tool.

## 3. The skeleton

From the two documents, write the structure the next stages use:

- the page families and, for each, the person, the goal, what they must see first and the one primary action;
- the navigation tree and the shell type (application or site);
- the patterns chosen for lists, filters, detail, forms and empty states, each with the competitor evidence behind it
  and what we do differently;
- the journeys mapped onto the families.

The skeleton goes into the app brief (`brief.md`, the navigation tree and the style rules) and into the family specs
(`specs/<family>.md`). The idea round (stage 2) starts only when the skeleton exists; its directions differ on purpose
within it.

Before the first ImageGen prompt, check that the competitor study includes observations from the MCP
walkthrough and that the brief links the chosen references to a page family, a visitor goal and a primary
action. Record the owner's open questions. Use that brief to generate directions, select the strongest
ideas and carry them into the editable wireframes.
