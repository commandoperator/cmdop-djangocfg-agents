# Wireframes

[L1 global shell](l1-global-shell/README.md), [L2 contextual shells and page frames](l2-contextual-shells/README.md), [L3 page families](l3-page-families/README.md), [L4 the atlas](l4-atlas/README.md) assembled from the saved L3 sources. Editable sources (SVG or a generator) beside their renders, at 1440 and 390.

Start here once the project has recorded its selected screen and the ideas to keep in the asset register. For a new visual direction, follow the idea round in `@workflow/base/design/generate-first.md` first. An earlier sketch can supply a written list of required content.

For a site shell, write `@design/wireframes/frames.json` using the project's header, bands, closing band and CSS dimensions. The input shape is in `@workflow/base/design/wireframes/frames.example.json`. Regenerate the SVGs after editing the configuration.

Run the following from the project root inside the existing development environment. Set `STORYBOOK_DIR` to the project-relative path of the Storybook app with Playwright and its browser installed (for example, `projects/solution/frontend/apps/storybook`). The default is `apps/storybook`.

```sh
project_root=$PWD
tools_dir="$project_root/@workflow/base/design/wireframes"
frames_dir="$project_root/@design/wireframes"
png_dir=$(mktemp -d) &&
node "$tools_dir/frames.mjs" --config "$frames_dir/frames.json" &&
(
  cd "$project_root/${STORYBOOK_DIR:-apps/storybook}" &&
  node "$tools_dir/render.mjs" "$frames_dir/l2-page-frames" "$png_dir"
) &&
printf 'Review PNGs in %s\n' "$png_dir"
```

Inspect each PNG at its intended viewport. Keep the editable sources in Git and the generated review PNGs outside the checkout.
