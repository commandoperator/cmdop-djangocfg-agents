---
title: Page weight
status: current
audience: agents and developers shipping public pages
last_reviewed: 2026-12-30
---

# Page weight: what a page loads before it answers

A server-rendered page is on the screen long before it answers a press. On a phone the wait is the scripts. [Fast pages](performance.md) is about the
server; this is about what the browser has to fetch and run.

*Observed (one product, 2026-12-30):* every page of three sites carried 1,560 to 1,900 KB of compressed scripts, a sister site of the same stack 380.
Four causes, each a few lines, brought them to 640 to 920 KB with the same look. Nobody had noticed, because every page was equally heavy.

## Measure first

1. **The live site, cold:** the scripts of the front page, one list, one detail page and the main form. More than about 500 KB compressed on a page that
   only shows text and a form is a finding.
2. **The cause:** in the app `next analyze --output`, then `next analyze export > /tmp/analyze.jsonl`, then
   [`page-weight.py`](../tools/page-weight.py) `/tmp/analyze.jsonl '/[locale]/contact'`. It lists the packages that come with one page. Give it the name
   of one you did not expect, and it prints the way from your own file to it. Look for what the page does not draw: charts, a chat, markdown, a gallery,
   the data of another brand.

## The causes, most common first

- **A package of the workspace does not say that its files may be left out.** Without `"sideEffects": ["**/*.css"]` in its `package.json`, one import
  from its `index.ts` puts every client component of the package on every page. [`side-effects.mjs`](../tools/side-effects.mjs) names such packages. Add
  the module that sets something up merely by being imported (a generated API client) to the list.
- **A heavy part stands in the shell for everybody.** A chat, an editor or a map that a visitor may open, or may not even be allowed to. A small gate stays
  in the shell: who may use it, the button, the context in a file of its own. The rest comes with `import()` when it can be used. A press made before it
  came is remembered. Nothing in the shell may import the context from the heavy file.
- **Data for all brands or languages in one file.** Split what every page draws from what few draw, and send the browser only the words its components ask for.
- **A library through a detour.** Often one icon, one type or one helper; the printed way shows it.

## Styles move with it

With files left out, a sheet imported by an `index.ts`, or by a component that is no longer loaded, disappears without a word. Each package has one entry of
styles, imported by the app in a fixed order. A component imports a sheet only when that sheet styles nothing but the component, so that both come and go
together. Write the order down from the live site before the change.

## Prove that nothing else changed

- [`same-look.mjs`](../tools/same-look.mjs) compares the new build with the live site, element by element, at 1280 and 390 px. Every difference is explained
  or mended. It does not see what shows only after a press: open menus, dialogs and second steps by hand.
- Two guards stay in the project's checks: `side-effects.mjs`, and a test that the shell's files do not import the heavy part.
- **Forms:** filled in and pressed before the scripts have come, the request still arrives. Catch the request, never send a real one.

## Done when

The numbers before and after stand in the plan, the look is the same at both widths, both guards are green, and the release is measured on the live site.
