# Django-CFG practice

The shared way products built on [Django-CFG](https://github.com/commandoperator/cmdop-djangocfg) are developed:
the workflow, the design flow and the shared Django and frontend rules. A project vendors a pinned copy and adds its
own layer beside it; this repository is generated from the framework source on every practice release.

| Folder | What |
|---|---|
| `workflow/base/` | the cycle, build host, Storybook first, the design flow, plans, the custom-layer template, `practice.mjs` |
| `rules/shared/django/`, `rules/shared/frontend/` | the shared rules every project reads |

## Use it in a project

1. Include `@workflow/base/custom-template/Makefile.practice` from the project's Makefile (after the first sync).
2. `make practice-update` vendors `@workflow/base/` and the shared rules, writes `@workflow/practice.lock` and the
   generated `@workflow/INDEX.md` (shared first, then the project's own layer, and how they combine).
3. Link `@workflow/INDEX.md` from the project's `CLAUDE.md` or `AGENTS.md`; `make practice-check` is the gate.
4. Keep the project's own workflow in `@workflow/custom/` and rules in `@rules/custom/`.

`make practice-status` says whether a newer release is out; the custom template's session-start hook runs it.

Releases are tags (`v1.2.3`); `main` is always the latest release. `workflow/base/manifest.json` names the version
and the django-cfg release it was exported against.

Changes are proposed to the framework, not here: pull requests against this repository are read as proposals.
