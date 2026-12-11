# Standalone React and Next.js projects

A React application can subscribe to the frontend rules from its own Git checkout.
This installs the Practice workflow and frontend rule pages. Application dependencies,
the choice of backend and the package manager stay with the project. A static or
file-backed application can use this setup without Django, PostgreSQL, Redis or RQ.

## Install the frontend rules

The example has an independently locked npm app in `apps/web`, with both
`package.json` and `package-lock.json` in that directory. Choose the actual app
directory in your repository. A single app at the root can use
`PRACTICE_KIND := frontend`, which places its shared rules in `@rules/shared/`.

1. From the Git root, link `@workflow/INDEX.md` and `@dev/README.md` in the existing
   root `AGENTS.md` or `CLAUDE.md` before the first update. The installer checks
   the INDEX link and creates its target. Keep the rest of the root instructions.
2. Add the following to the project's Makefile. Leave `PY_DIR` empty for an app
   without a Python workspace. Set `FE_DIR` to the frontend workspace that owns
   the package manifest and lockfile.

   ```makefile
   PRACTICE_KIND := frontend=apps/web/@rules/shared
   PY_DIR :=
   FE_DIR := apps/web
   -include @workflow/base/custom-template/Makefile.practice
   ```

3. Choose a published Practice release and export its reviewed tag as `PRACTICE_TAG`
   (format `vMAJOR.MINOR.PATCH`). The first install below checks out that exact
   public tag before executing its Makefile. Run it from the root with Git, Make
   and Node on the build host. Where Node runs in Docker, set `DEV_IMAGE` to a
   locally available Node-capable development image for each Make command.

   ```sh
   set -eu
   : "${PRACTICE_TAG:?export a reviewed Practice release tag}"
   printf '%s\n' "$PRACTICE_TAG" | grep -Eq '^v[0-9]+\.[0-9]+\.[0-9]+$'
   git submodule add https://github.com/commandoperator/cmdop-djangocfg-agents.git @agents
   git -C @agents fetch origin "refs/tags/$PRACTICE_TAG:refs/tags/$PRACTICE_TAG"
   git -C @agents checkout --detach "refs/tags/$PRACTICE_TAG"
   make -f @agents/workflow/base/custom-template/Makefile.practice practice-update \
     PRACTICE_KIND=frontend=apps/web/@rules/shared PRACTICE_REF="$PRACTICE_TAG"
   make practice-check PRACTICE_STRICT=1
   ```

   Use the same selector in the first Make command and in the project Makefile.
   The strict check must report the installed release and matching frontend files.
   Review and commit `.gitmodules`, the `@agents` gitlink, `@workflow/base` link,
   generated `@workflow/INDEX.md`, `@workflow/practice.lock`, projected shared
   rules and project-owned files. For a new board and design workspace run
   `make practice-init-templates PRACTICE_DESIGN=1` once. The initializer
   accepts identical template files and stops before writing if a destination
   has local edits. With an established board or guide, keep its plans, claims
   and working links. Compare the templates under `@workflow/base/custom-template/`
   and integrate the missing parts into the existing project-owned files.
   [Board, local guide and stage table](new-project.md)

4. From a fresh clone, run `git submodule update --init -- @agents` and
   `make practice-check PRACTICE_STRICT=1`. For a later update, use
   `make practice-update` for the latest stable release on the configured origin,
   or pass `PRACTICE_REF` with the reviewed tag. Repeat the strict check and review
   the Git diff. The committed gitlink records the exact revision for other clones.

## Which rules apply

Start at `apps/web/@rules/shared/general/README.md` in the example layout.
The sibling `djangocfg/` pages document optional framework packages. Open the
applicable page when evaluating or using such a package. Put the app's actual
choices, imports, scripts and exceptions in `apps/web/@rules/custom/`. The
generated INDEX points to the installed shared and custom paths.

| Decision | How to apply the general rules |
| --- | --- |
| Build a feature view | Search product patterns, then the existing accessible primitives and composed surfaces. Reuse components with the right behavior. An icon library such as Lucide supplies glyphs. The app's button or link supplies keyboard behavior and an accessible name. Put product-specific composition beside the feature. |
| Choose state and navigation | Let the router own shareable URLs and filters, local state own temporary input, and the existing data layer own remote data. In Next App Router, keep route loading and server-only imports in the route or adapter. Give the view a TypeScript props contract for data and actions. A Storybook story can supply those same props with synthetic fixtures. |
| Style and verify interactions | Use the project's semantic tokens for surfaces, text, focus and status. Exercise keyboard activation, visible focus, dialog focus return and accessible names. Check the same component in its supported themes and motion settings. |
| Review a screen | Place the accepted reference beside the corresponding story. Cover empty, loading, ready and error states where the product supports them. Compare at 390 and 1440 pixels, check overflow, and run the interaction and axe checks on the actual rendered view. |

## Application and Storybook checks

A project can run portable component stories with `@storybook/react-vite` while
Next.js owns its App Router host. Keep router, file and network access behind the
host adapter. Verify actual routing and server integration in the application tests.
A project using Next-specific Storybook features can use its compatible framework
adapter. Record the chosen runner, commands and private preview in
`@workflow/custom/stages.md`. Use the project's one [Storybook workbench](../storybook/README.md)
for visual and interaction review.

For the independently locked app, run the following in a clean checkout. The
sample package declares `check`, `build` and an explicit `build:storybook` script. Use the actual app scripts.
An admitted new app/frozen dependency receiving or actual application release qualifies the app build. Run
configured story interaction and accessibility tests on the single live workbench. Ordinary story/source
reviews do not call `build:storybook`; use [HMR first](../storybook/live-first.md). Reserve that script for a separate explicit
request for a standalone review or publication artifact. Inspect nested check scripts and lifecycle hooks
so routine QA never invokes the export indirectly.

```sh
cd apps/web
npm ci
npm run check
npm run build
```

If a root npm workspace owns the lock, set `FE_DIR := .`, run `npm ci` at the
root, and invoke the declared root scripts or select the app with `--workspace`.

`practice-update` and `practice-check` operate on the rules without changing the
npm lockfile. The shared full-framework `make update` path validates pnpm and
`pnpm-lock.yaml`. Keep application dependency updates and frozen npm installs
in the npm project's own workflow. For projects using the full framework, see
[Framework updates](../upstream/framework-updates.md).

## Publishing an example

Keep an inventory of the source, asset and dependency notices that belong with the material you distribute.
A Git submodule records an upstream URL and commit. The normal installation also **copies** shared rule files
into the component. Before including those copies in a public example, check the terms for their exact source
revision and retain the applicable copyright and permission notices. A neighboring repository or dependency
may have different terms. [GitHub's licensing guide](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository)

One publication option is an application-only example with a link to the reviewed Practice release in its
README. Export the reviewed app source, synthetic fixtures, its npm lock, and applicable notices from an
explicit file list. Keep the development checkout's copied rules, private plans, Git history and actual
records outside that export. Verify the application builds from a clean copy of the export. Contributors
who want the development rules can install the pinned Practice in their own checkout with the steps above.
