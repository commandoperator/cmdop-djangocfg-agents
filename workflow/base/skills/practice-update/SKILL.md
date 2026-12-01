---
name: practice-update
description: Take a new release of the shared practice in a project - update the @agents submodule, review the diff, migrate the hook line and settings, install git hooks, check and commit on its own. Use when practice-status says BEHIND or EMPTY, or when told to take a practice version. Not for changing the practice itself (upstream-a-lesson) and not for framework package updates alone (make update).
---

# Take a practice release

Read: [framework updates](../../framework-updates.md) (taking a release, migration notes) and
[hooks](../../hooks.md).

## Steps

1. `make practice-status`. `EMPTY`: `git submodule update --init @agents` first. A sparse checkout:
   `git sparse-checkout add @agents .claude` first.
2. `make practice-update` (first time in a project: `make -f @agents/workflow/base/custom-template/Makefile.practice
   practice-update PRACTICE_KIND=<kinds>`, only that `-f`).
3. **Review the diff**: only the submodule pointer, the copied shared rules, `@workflow/INDEX.md` and the lock may
   change. Anything else is not from the update: stop and look.
4. **Migrate settings** if the release notes say so: compare `.claude/settings.json` with
   `custom-template/claude-settings.example.json` (the hook line, `permissions.deny`); keep the project's own
   entries. A project below the git root also carries the hook line at the root.
5. **Git hooks**: with `PRACTICE_GITHOOKS=1` they install themselves; on a build host's checkout run
   `make practice-githooks` (or `sh @agents/workflow/base/githooks/install.sh`) once.
6. `make practice-check` passes (a note about the hook is not a failure).
7. Commit the update on its own (no other work in it); drop any local workaround the release made unnecessary in
   the same commit. On every other checkout of the project: pull, `git submodule update --init @agents`.

## Done when

`practice-status` says current on every checkout of the project, `practice-check` passes, and the commit holds
only the update.
