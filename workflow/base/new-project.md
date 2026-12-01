# Starting a project

Each step ends with its check.

1. **Workspace.** Start from the Django-CFG Docker workspace on the build host;
   the checkout lives there. *Check:* the toolbox container runs.
2. **Practice.** Vendor the base and the shared rules:
   `node <django-cfg>/workflow/base/practice.mjs sync --project . --kind frontend`
   (or `django`). `<django-cfg>/workflow/base` is the public mirror's path; in a
   framework source checkout it is `projects/docker-cfg/@workflow/base`. A host
   without node runs it in the dev image (`build-host.md`). A repository with both apps keeps one base at its root and a rules
   folder per app: `--kind frontend=frontend/@rules/shared,django=django/@rules/shared`.
   In a sparse checkout run `git sparse-checkout add @workflow` first, or `git add`
   refuses the new files. Replacing an old `@rules/shared` link with the vendored
   folder breaks `git commit -- <dir>` ("does not have a commit checked out"):
   stage the paths, confirm `git diff --cached --name-only` lists only them, then
   commit without a pathspec. Copy `custom-template/` (without `design/`) to `@workflow/custom/`
   and fill it; copy `custom-template/design/` once to `@design/` when the
   product has UI ([design flow](design/README.md)). In the project's Makefile
   set the practice variables and `include @workflow/base/custom-template/Makefile.practice`
   (do not copy it); give `PRACTICE_SRC` as a real path.
   *Check:* `node @workflow/base/practice.mjs check --project .` passes.
3. **Instructions.** The project's `CLAUDE.md`/`AGENTS.md` sends readers to
   `@workflow/base/README.md`, then `@workflow/custom/README.md`, then
   `@rules/`. *Check:* a fresh agent reaches the Next action from them alone.
4. **Plan.** `@dev/active/<outcome>/PLAN.md` with rows, evidence and Next
   action. *Check:* it names the first row.
5. **Storybook workbench.** The shared dev image built for this project
   ([build host](build-host.md#the-dev-image-shared-built-per-project)), harness with the MCP endpoint, story
   suite, reference beside the story (`WORKBENCH.md`). *Check:* `/mcp` answers;
   the suite passes once.
6. **Preview.** The dev server is exposed privately by a person at the host
   (`build-host.md`). *Check:* the end-to-end probe passes.
7. **Gates.** Add `practice.mjs check --project .` (or `make practice-check`) to the project's gates beside
   type-check, tests and the story suite; they run once per batch on the host.
