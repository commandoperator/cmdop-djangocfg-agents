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
Four causes, each a few lines, brought the pages without a map to 634 to 917 KB, and those with one from about 1,900 to 1,053 and 1,174, the map's
own scripts in both. The look stayed, the map on the live site included. Nobody had noticed the weight, because every page was equally heavy.

## Measure first

1. **The live site, cold:** the scripts of the front page, one list, one detail page and the main form. More than about 500 KB compressed on a page that
   only shows text and a form is a finding. **A browser driven by a program gets no analytics** (npm 2.1.821 and later), so Google's script, 185 KB in one
   product, drops out and every page looks that much lighter: set `window.__cfgCountAutomated = true` in the init script, or say that analytics is left out.
   Compare live with live, and one change at a time: a local build against last week's gave a third more than visitors got.
2. **The cause:** in the app `next analyze --output`, then `next analyze export > /tmp/analyze.jsonl`, then
   [`page-weight.py`](../tools/page-weight.py) `/tmp/analyze.jsonl '/[locale]/contact'`. It lists the packages that come with one page. Give it the name
   of one you did not expect, and it prints the way from your own file to it. Look for what the page does not draw: charts, a chat, markdown, a gallery,
   the data of another brand.

## The causes, most common first

- **A package of the workspace does not say that its files may be left out.** Without `"sideEffects": ["**/*.css"]` in its `package.json`, one import
  from its `index.ts` puts every client component of the package on every page. [`side-effects.mjs`](../tools/side-effects.mjs) names such packages. It says how many it looked at, and seeing none is an
  error: the one of practice 3.6.295 printed nothing and passed when it was called through a link such as `@workflow/base`, so run a gate built on it again. Add
  the module that sets something up merely by being imported (a generated API client) to the list.
- **A heavy part stands in the shell for everybody.** A chat, an editor or a map that a visitor may open, or may not even be allowed to. A small gate stays
  in the shell: who may use it, the button, the context in a file of its own. The rest comes with `import()` when it can be used. A press made before it
  came is remembered. Nothing in the shell may import the context from the heavy file.
- **Data for all brands or languages in one file.** Split what every page draws from what few draw, and send the browser only the words its components ask for.
- **A finished text is parsed again in the browser.** An article or a description comes drawn from the server, and the parser of its Markdown comes too, only to
  wake it up: 120 KB on a page. Draw it in a server component and hand it to a client page as a ready node. Compare the HTML of both ways, hostile texts included.
- **A part is loaded later, and on every page all the same.** A dialog behind `import()` that is mounted at once: the first load looks light and the page is
  not. Mount a small half that knows what the menu needs, and import the rest when it opens. Measure what the page loads by itself in its first seconds too.
- **One schema or one list of choices read in a shared file.** `Status.enum` or `Order.shape` beside a schema keeps the whole validation library for everybody:
  reading a property counts as something that may do work. Write the few values out with the type as their guard. Turbopack decides once for the whole app
  and not page by page: a schema that a single form takes from a package's `index.ts` brought the library to every page. The `index.ts` gives the types alone (`export type * from './models'`), and schemas have an entry of their own.
- **A library through a detour.** Often one icon, one type or one helper; the printed way shows it.

## Styles move with it

With files left out, a sheet imported by an `index.ts`, or by a component that is no longer loaded, disappears without a word. Each package has one entry of
styles, imported by the app in a fixed order. A component imports a sheet only when that sheet styles nothing but the component, so that both come and go
together. Write the order down from the live site before the change.

## Photographs: a small copy for a small place

A card of 300 px that loads the original of 1600 px is often heavier than all scripts of the page. Look in the browser at the width a picture has and the width of its file. Django-CFG has no module for the copies: three projects built
their own, each in one small app, and none wanted to change. What they agree on:

- **Two widths for a card: 400 and 800 px, WebP.** *Observed 2026-12-31, 60 covers on average:* original 186 KB, 800 px 59 KB, 400 px 19 KB, 0.05 s of processor for the 800. Never wider than the original, never touch the original.
- **A budget of bytes for each width:** lower the quality step by step until the file fits. A fixed quality lets the heavy ones through.
- **A hash of the bytes in the copy's name**, so it is cached for a year as unchangeable.
- **The outcome in a JSON field of the row**, per width `{name, width, height}`, or "needs none", or "broken", and with it the original's name: when the row gets another file, the old copies are no longer given out, and nobody has to
  clear anything. The API never asks the storage.
- **Made in the queue after commit**, and a pass every hour for "worth it and no outcome yet": `update()` and `bulk_create` send no signal. Only rows that a list shows are worth it, such as the first photograph of each record.
- **Turn by EXIF** before the size is cut, and put transparency on white.
- **In the page** `ImageWithFallback` takes `srcSet` and `sizes`, and the browser picks; without a copy the original alone. The full file stays for the record's own page and the sharing picture.
- **When originals are deleted, their copies go too**: by a command where the automatic file cleanup is off.

*Observed 2026-12-31 on a phone with Fast 4G and a processor four times slower, one width, four fifths of the rows done:* the largest picture of a search page after 1526 ms, before 2227; on the front page 672 ms, before 816.

## Prove that nothing else changed

- [`same-look.mjs`](../tools/same-look.mjs) compares the new build with the live site, element by element, at 1280 and 390 px. Every difference is explained
  or mended, and an element that is gone is a finding until it is explained: a build without the setting of its map has no map, and weighs too little. It does not see what shows only after a press: open menus, dialogs and second steps by hand.
- Two guards stay in the project's checks: `side-effects.mjs`, and a test that the shell's files do not import the heavy part.
- **Forms:** filled in and pressed before the scripts have come, the request still arrives. Catch the request, never send a real one.

## Done when

The numbers before and after stand in the plan, the look is the same at both widths, both guards are green, and the release is measured on the live site.
