# Django-CFG practice

The shared way products built on [Django-CFG](https://github.com/commandoperator/cmdop-djangocfg) are developed:
the workflow, the design flow and the shared Django and frontend rules. Each project carries it as a git submodule
pinned to a release tag and adds its own layer beside it; this repository is generated from the framework source on
every practice release. Agents start at [AGENTS.md](AGENTS.md).

| Folder | What |
|---|---|
| `workflow/base/` | the agent brief, the cycle, build host, Storybook first, the design flow, plans, the custom-layer template, `practice.mjs` |
| `rules/shared/django/`, `rules/shared/frontend/` | the shared rules every project reads |

## Use it in a project

1. Link `@workflow/INDEX.md` from the project's `CLAUDE.md` or `AGENTS.md`.
2. Once: `git submodule add https://github.com/commandoperator/cmdop-djangocfg-agents.git @agents`, then
   `make -f @agents/workflow/base/custom-template/Makefile.practice practice-update PRACTICE_KIND=<kinds>`
   (for example `frontend=frontend/@rules/shared,django=django/@rules/shared`).
3. In the project's Makefile: set `PRACTICE_KIND`, then `-include @workflow/base/custom-template/Makefile.practice`.
4. `make practice-update` moves the submodule to the newest release tag, links `@workflow/base` into it, copies each
   kind's shared rules, and writes `@workflow/practice.lock` and the generated `@workflow/INDEX.md`.
   [Compare the public repository map across the two tags](workflow/base/upstream/public-repositories.md#review-the-map-on-every-practice-update)
   and check affected dependencies. Verify the installation with `make practice-check`. For existing installations using an older updater, follow
   the [one-time upgrade procedure](workflow/base/custom-template/README.md#updating-practice).
5. For a new project, follow [Starting a project](workflow/base/start/new-project.md) to fill
   `@workflow/custom/`, create the board and first plan, and verify a fresh reader can
   reach its next action. Keep component-specific local rules in the project's custom rules folder.

A fresh clone needs `git submodule update --init @agents` (the custom template's session-start hook runs it,
then `make practice-status`).

Releases are tags (`v1.2.3`); `main` is always the latest release. `workflow/base/manifest.json` names the version
and the django-cfg release it was exported against.

Changes are proposed to the framework: [public contribution guide](workflow/base/upstream/contributing.md).
The [three-worktree lifecycle](workflow/base/teamwork/lanes.md) governs internal development. This practice
repository is a generated release projection, not a second public issue tracker.
