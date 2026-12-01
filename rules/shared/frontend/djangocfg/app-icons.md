---
title: "App icons from one definition"
status: current
version: "1.1"
audience: frontend, agents
last_reviewed: 2026-11-06
---

# App icons are drawn from code, never copied as PNGs

Every app's tab icon, apple-touch icon and PWA icons come from **one definition**: the glyph and colour the product already
has in its switcher or sidebar. No hand-made PNG, no `cp` of four files into every `public/`, no icon that drifts from the
brand mark on the left.

## The mechanism (Next.js file conventions, one helper in django-cfg)

The drawing is `@djangocfg/nextjs/app-icon` (pure: `appIconElement({ glyph, hue, size, shape })`, `appIconGradient(hue)`,
`appIconPaths`) and `@djangocfg/nextjs/app-icon/next` (`createAppIcon({ glyph, hue })`, which pulls in `next/og`). The glyph is
a lucide icon module (`import * as workflow from "lucide-react/icons/workflow"`), the hue an OKLCH number. The picture is the
glyph in white on a two-stop gradient of that hue, **full-bleed, no border**; `rounded` for the tab, `square` for iOS and maskable.

Each app has two small files, written by `dcfg icons generate --glyph Workflow --hue 55 [appDir]`
(`~/djangocfg/scripts/dcfg`):

- `app/icon.tsx`: `export const generateImageMetadata = icon.generateImageMetadata; export default icon.icon;` Ids `tab`, `192`,
  `384`, `512`, served at `/icon/<id>`.
- `app/apple-icon.tsx`: `size`, `contentType` and `export default icon.appleIcon` (180, square).
- The manifest: `createManifest({ icons: appIconPaths })`.
- `dcfg icons check [appDir]` verifies the files, the manifest paths, the proxy matcher and that no hand-made PNG is left.

A product family keeps the glyph and hue in its product list: `createAppIcon(productIconSpec("hub"))` (`packages/common`), and the
switcher tile uses `productGradient(hue)`, which is `appIconGradient`. Apps outside the list (calls, draw) pass
`{ glyph, hue }` directly. A new product is one row in the list; its icons follow.

## Rules

- **No border or ring near the edge.** iOS and Android cut their own corner curves (iOS about 22%); anything drawn at the edge
  never matches them. Keep the glyph in the inner 60% (the maskable safe zone).
- **`next/og` renders host elements only.** A lucide icon is a client component: read its drawing data
  (`lucide-react/icons/<name>` exports `__iconData.node`) and emit a plain `<svg>`. `oklch()` is not parsed: convert to hex.
- **The locale proxy must let the routes through.** Add `icon$`, `icon/` and `apple-icon$` to the `matcher` exclusions of
  `proxy.ts`, or `/icon/192` is rewritten to `/en/icon/192` and 404s. Next rejects capture groups in a matcher.
- **Docker copies `public/`.** If the last file leaves a `public/` folder empty, keep a `.gitkeep` so the `COPY` does not fail.
- Check in a browser: `<link rel="icon">` and `apple-touch-icon` in `<head>`, the manifest icons, and `/icon/tab` returning 200.

Plan and evidence: `djangocfg/@dev/planned/app-icons-and-scripts`.
