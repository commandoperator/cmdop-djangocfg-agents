---
title: Brand assets — logo, wordmark and icons in one package
status: current
audience: agents, developers, designers
last_reviewed: 2026-12-01
---

# Brand assets

How a project gets its logo: the mark, the lettering, the light and dark
lock-ups, the favicon and app icons, all from one package. This runs at stage 4
(**Distill**, [design README](README.md)) once the owner has picked the screens
that show the mark. The project's image tool and its rules for generated
pictures are named in its custom layer.

## The result (MUST)

One workspace package `@<project>/assets`. Nothing brand-shaped lives anywhere
else:

```
packages/assets/
  src/brand/palette.ts     brand hex for output that cannot read CSS variables
  src/brand/icon.ts        MARK geometry, LOCKUP, logoSvg(), MARK_SVG, WORDMARK_SVG, ICON_SVG, brandFiles()
  src/brand/wordmark.ts    WORDMARK: the traced lettering, ONE path, normalised (cap height 100, no transform)
  src/brand/mark.tsx       Logo / Mark / Wordmark React components (currentColor, sized by font-size)
  src/brand/files.test.ts  svg/ must equal brandFiles(); an env flag rewrites it
  src/brand/stories/       the identity board for Storybook
  svg/                     logo.svg, logo-on-dark.svg, mark.svg, wordmark.svg, icon.svg (generated, committed)
  icons/                   favicon.ico (16/32/48), apple-touch-icon.png (180, opaque), icon-192/512.png
  source/                  the generated lettering PNG the wordmark was traced from (provenance)
  README.md                exports, the owner's decision and its date, what is not here yet
```

Apps import `@<project>/assets/brand/mark` or the SVG files. No app keeps its
own logo component, PNG or copied SVG.

A product that carries a parent brand (a tool of a larger product) builds no
package of its own: it consumes the parent's assets package or files, and its
custom layer names where they come from. This page applies to the product that
owns the brand.

## Steps

1. **Find the mark in the picked screens.** The owner's accepted references
   already show it. Crop it at 3x and note the proportions. A mark the
   references do not show is a question for the owner, not an invention.
2. **Draw the mark as geometry in `icon.ts`.** A mark made of bars, circles or
   polygons is written as numbers on a 100-unit height. Never trace or
   generate a geometric mark: generated edges wobble and do not hold at 16px.
3. **Generate the lettering once, then trace it.**
   - Prompt: the exact spelling letter by letter; custom bold lettering; one
     detail that echoes the mark (a terminal cut at the mark's angle, its
     corner rounding); pure `#000000` on flat `#FFFFFF`; no symbol, gradient
     or shadow; one line; 3:1.
   - Check the spelling and the letter shapes at full size. At most two
     regenerations, then the owner chooses.
   - Trace:
     `magick src.png -colorspace gray -resize 400% -threshold 50% -trim +repage -bordercolor white -border 8 wm.pbm`,
     then `potrace wm.pbm -s --turdsize 20 --alphamax 1.0 --opttolerance 0.4`.
   - Normalise the path: apply potrace's transform, absolute start points,
     cap height 100, two decimals. The result is one `d` with no `transform`.
     Render it again and compare it with the source before accepting.
4. **Build the lock-up from code.** Mark height = cap height = 100, a fixed gap,
   the wordmark after it. `logoSvg(ink)` writes the light (`ink`) and dark
   (white) files; the mark keeps the brand colour on both.
5. **Make the icons.** `ICON_SVG` is the mark in the brand colour on a dark
   tile (rounded, rx about 22 of 100), the mark about 64% of the width so it
   stays inside the maskable safe zone. Rasters from it with ImageMagick:
   `favicon.ico` (16+32+48), `apple-touch-icon.png` 180 flattened on the tile
   colour (iOS ignores alpha), `icon-192.png`, `icon-512.png`. An app that uses
   `@djangocfg/nextjs/app-icon` gets the mark path, not a stock glyph.
6. **Write the components.** `Logo` (mark in the brand colour, wordmark in
   `currentColor`), `Mark`, `Wordmark`; `height: 1em`, so callers size them
   with the font size; decorative unless given a label. The surface's own
   foreground does the light/dark switch; the page holds no per-theme variant.
7. **Add the Storybook board** (`Brand/Logo`): the lock-up at 48, 28 and 18px
   on the light canvas and on the dark surface, the one-colour variant, mark
   and wordmark alone, the icon at 96, 48, 32 and 16px. Add the package's
   `src/**` to the Storybook stories glob and to the Tailwind `@source`, or
   the story's classes are dropped.
8. **Wire and check.** A `workspace:*` dependency in each consumer; the
   lockfile diff limited to the new importer blocks. The package test (svg/
   in sync), the type check, then the browser: the header at wide, tablet and
   phone widths, the board on both grounds. Restart the Storybook dev server
   after adding a package (Vite caches a failed resolve).
9. **Replace the old mark everywhere**, one batch per app: header, footer,
   favicons and manifest, share cards, emails. Search for the old component
   and icon files until none remain; record what is left in the package README.

## Rules

- The mark is geometry and the lettering is traced; neither is redrawn by
  hand after acceptance. A change means regenerating or re-tracing and
  repeating step 3's comparison.
- No third-party marks, no generated text inside illustrations, and never a
  generated "logo plus name" picture as the master.
- Exact colours come from `palette.ts`: the page uses tokens, the files use
  hex.
- The owner's choice (which lettering, which proportions) is recorded with a
  date in the package README. Technical success is not brand approval.
- A project's own logo rules (a fixed mark, a vector it must composite) go in
  its custom layer and win over this page for that project.

Mascots, characters and recurring objects: [master first](characters.md).
