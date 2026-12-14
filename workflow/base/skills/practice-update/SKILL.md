---
name: practice-update
description: Take a shared Practice release in a project, review changes to public repository paths and skill links, check the installation and commit it. Use when practice-status reports BEHIND or EMPTY, or when asked to adopt a Practice version. Not for changing the shared Practice itself (upstream-a-lesson) or updating framework packages alone (make update).
---

# Take a Practice release

1. Identify the installation. In a new project, prepare the root INDEX link and source following the [new-project setup](../../start/new-project.md). In a sparse linked checkout, include `@agents`, `.claude` and the configured skill paths. In a clone with a registered but empty `@agents`, run `git submodule update --init @agents` before invoking the installed Make targets. For an existing installation, record the version in `@workflow/practice.lock` and run `make practice-status`.
2. Read the [repository-map review](../../upstream/public-repositories.md#review-the-map-on-every-practice-update) before updating. For a linked installation, retain the old tag. For a copied base whose previous map is outside Git history, save the old file as described in the guide.
3. Run `make practice-update` with the project's configured source. On first installation the setup guide's `make -f …/Makefile.practice` command reads only the release Makefile. Pass the project's intended `PRACTICE_KIND`, any configured `PRACTICE_SKILLS` (for example `PRACTICE_SKILLS=claude,agents`) and any required `DEV_IMAGE` on that invocation.
4. Review changes to `@workflow/INDEX.md`, `@workflow/practice.lock` and the shared rules for the installed components. In linked mode, check the `@agents` gitlink, the `@workflow/base` link and any managed skill links added or retired under `.claude/skills` or `.agents/skills`. Inspect their targets against the installed release and the project's `PRACTICE_SKILLS`. First registration can also change `.gitmodules`. In copied mode, review the managed files under `@workflow/base/`. Preserve project-owned skill directories, custom files and dependency locks. Investigate unexpected changes before staging them.
5. For Storybook consumers, verify ordinary checks and QA use the existing watcher. Trace direct and nested calls in Makefiles, package scripts, lifecycle hooks and local skills. Record catalog, type and targeted interaction results. Reserve static export for a separate explicit request for a standalone review or publication artifact. Preserve dependency and configuration gates.

   Compare the old and incoming maps using the guide's linked or copied procedure. On first install or when the previous release had no map, read the incoming map in full. Check the project's use of changed repositories, modules and artifacts. Record any affected path or pin in the owning plan and verify its build or import when taking the migration.
6. Apply settings migrations named in the [release guidance](../../upstream/framework-updates.md). Compare the hook and deny entries with the settings example and preserve project additions. Projects below the Git root also keep the hook at the root. The updater installs the practice git hooks itself and fails on a broken install (a foreign `core.hooksPath`, an unwritable hooks folder); fix it as the [hook guide](../../teamwork/hooks-and-permissions.md) says and rerun.
7. Run `make practice-check PRACTICE_STRICT=1` and inspect its result. Commit the reviewed Practice update on its own. If the release supersedes a local workaround, include its verified removal. Other linked checkouts pull the commit and run `git submodule update --init @agents`.

## Done when

The installed lock identifies the intended release, the strict check passes, and the reviewed commit contains the expected Practice changes. Check the installed version on each receiving checkout.
