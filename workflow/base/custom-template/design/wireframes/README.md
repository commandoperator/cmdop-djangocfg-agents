# Wireframes

L1 global shell, L2 contextual shells and page frames, L3 page families, L4 the atlas assembled from the saved L3 sources. Editable sources (SVG or a generator) beside their renders, at 1440 and 390.

For a site shell (header, bands, closing band, no rail), keep a `frames.json` here
(shape: `@workflow/base/design/wireframes/frames.example.json`, sizes from the
product's own CSS) and generate, never edit an SVG by hand:

```sh
node @workflow/base/design/wireframes/frames.mjs --config @design/wireframes/frames.json
cd apps/storybook && node ../../@workflow/base/design/wireframes/render.mjs <svg dir> <png dir>
```

The PNGs are review evidence: out of Git, each one inspected before scoring.
