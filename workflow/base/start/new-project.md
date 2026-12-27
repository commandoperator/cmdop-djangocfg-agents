# Starting a project

If the project needs a public name, use [Choosing a domain name](choosing-a-domain.md) to compare available options with the owner.

A React or Next.js application with its own package manager can start in its own
repository. Use the [standalone frontend setup](standalone-frontend.md) for its
first install and application checks. Projects using the Django-CFG Docker
workspace follow the steps below.

1. **Workspace.** Start from the Django-CFG Docker workspace on the build host;
   the checkout lives there. Confirm the toolbox is available. In a sparse
   checkout, include the root instructions, `@workflow`, `@agents`, `@dev`,
   `.claude`, the selected component paths and any applicable `@design` tree
   before writing or staging them.
   Before the first Practice update, link `@workflow/INDEX.md` and
   `@dev/README.md` from the project's root `AGENTS.md` or `CLAUDE.md`. The installer requires the INDEX
   reference even though it generates the target later. Preserve existing root
   instructions. When using both clients, have `CLAUDE.md` import `@AGENTS.md`
   and give it a direct route to the board and INDEX as well. [Client hooks](../teamwork/hooks-and-permissions.md)
2. **Practice.** Add the practice repository (public, own version) as a git
   submodule and take its newest release:
   `git submodule add https://github.com/commandoperator/cmdop-djangocfg-agents.git @agents`,
   then `make -f @agents/workflow/base/custom-template/Makefile.practice practice-update PRACTICE_KIND=frontend`
   (or `django`). A repository with both apps keeps one base at its root and a
   rules folder per app: `PRACTICE_KIND=frontend=frontend/@rules/shared,django=django/@rules/shared`.
   `@workflow/base` becomes a link into the submodule; each kind's shared rules
   are copied, because a dev container mounts only its app folder. A host
   without Node can pass `DEV_IMAGE=<existing project dev image>` on the
   first Make invocation. Run it from the project directory, including when
   the directory name contains spaces. Pass a local `PRACTICE_SRC` with spaces
   as one quoted Make argument. [Build host](../host/build-host.md)
   - In the project's Makefile, set the practice variables and
     `-include @workflow/base/custom-template/Makefile.practice` (`-include`:
     a fresh clone has an empty submodule until it is initialised). Do not
     copy it. From then on `make practice-update` takes new releases.
   - For Claude Code, merge `@workflow/base/custom-template/claude-settings.example.json` into
     `.claude/settings.json`. Its session-start hook initialises the
     submodule and calls `session-start.sh`; its `permissions.deny` keeps
     agents out of the shared layer and the owner's credential files. Commit that file, or the hook
     reaches only the one checkout where it was merged: where `.claude/` is
     ignored, ignore `.claude/*` and add `!.claude/settings.json`; personal
     settings stay in the ignored `settings.local.json`.

   - Register [Chrome DevTools MCP](chrome-devtools-mcp.md) in each development client and call `list_pages` to verify the installation.

   *Check:* run `make practice-check PRACTICE_STRICT=1` and read its installed
   version and managed-file result.
3. **Project guide, board and plan.** From the project root, run
   `make practice-init-templates` once. For a UI project, run
   `make practice-init-templates PRACTICE_DESIGN=1` to include the
   [design workspace](../design/README.md). This creates the local
   `@workflow/custom/` and `@dev/` files, names the board contract
   `@dev/CLAUDE.md`, and rewrites relative links for those locations.
   The Makefile and Claude settings example stay in the installed base.
   A repeat accepts identical template files and reports local edits
   before writing. Subsequent Practice updates preserve project-owned files.
   Fill the project guide and stage table. Use the board README to create
   the status folders and replace its example rows.
   Create `@dev/active/<outcome>/PLAN.md` from the plan template. Record the
   actual owner, the next action and what will prove it complete. Link the
   plan from the board and put the applicable check command and working
   directory in the project's custom guide or the owning component.
4. **Resume check.** From each supported client's root entry, open the generated
   INDEX, the project guide and the board. Follow the active row to the plan
   and identify its owner, next action and check. Repeat from an affected
   component when present. Run the recorded project check from that directory
   and record its result in the plan.
5. **Storybook workbench.** If the product uses Storybook, designate its one main-backed
   [canonical workbench](../storybook/README.md#one-project-one-running-storybook)
   in its stage table. Use the shared dev image
   ([build host](../host/build-host.md#the-dev-image-shared-built-per-project)),
   harness with MCP, story suite and reference beside the story
   (`WORKBENCH.md`). Reuse its browser tooling for automated checks.
   *Check:* one running catalog, current integrated source, `/mcp` answers
   and the suite passes once.
6. **Preview.** For a project with a dev preview, its operator uses the
   [build host guide](../host/build-host.md). Check the private route end to end. Record
   any inapplicable stage and its reason in the project's stage table.
7. **Gates.** Add `practice.mjs check --project .` (or `make practice-check`) to the project's gates beside
   the applicable type-check, tests and story suite. Run them once per batch on the host.
8. **Sign-in and the authenticator.** Sign-in by a one-time code sent to the
   email is mandatory and universal in every Django-CFG project: never disable,
   bypass or make it optional. Separately, the authenticator app (TOTP,
   `TwoFactorConfig`) is pinned
   `two_factor = TwoFactorConfig(enabled=True, enforcement="optional")` with a
   one-line reason: each user's own choice, required of nobody, staff
   included. Strict staff Admin MFA (`AdminAccessConfig`) stays off.
   TOTP `required`, `admin_only` or Admin MFA need the owner's decision for
   that project, recorded in its guide. A project that already enforces keeps
   its setting until the owner changes it; never relax it as a cleanup.
   With Google: [its order and proof](../integrations/google-sign-in.md); each new site's origin
   and redirect URI are added there together with its DNS, before the release.
9. **Docker and data.** Before the first Stage 3, run the
   [Docker builds checklist](../host/docker-builds.md#checklist) and fill the stage
   table's `Deploy checkout:`, `Hotfix path:` and `Data classes:` rows
   ([large data](../release/data-safety.md#large-data)).
