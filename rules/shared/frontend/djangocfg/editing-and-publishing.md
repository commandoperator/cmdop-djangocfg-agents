---
title: "Editing @djangocfg/* and publishing it with the owner's OTP"
status: current
version: "1.0"
audience: frontend, agents
last_reviewed: 2026-11-18
---

# Editing `@djangocfg/*` and publishing it

The packages are our own code, so an agent **may and should** fix them at the source
when the fix belongs there (see [README](README.md)). Publishing needs the owner for one
thing only: the npm one-time password (OTP). The agent does everything else.

## Edit

1. Work in the django-cfg monorepo clone. Aliases:
   `~/djangocfg-rules` is `projects/solution` (the frontend monorepo lives in its `frontend/`),
   `~/djangocfg-ui` is `projects/solution/frontend/packages`, `~/djangocfg` is the Python package
   (`projects/django-cfg`). Widgets are in `projects/solution/frontend/widgets/*`.
2. Tests, docs and a `CHANGELOG` line go in the same commit as the code. A fix that touches
   shared state is looked at in a browser on one real site before the update reaches
   every project (the maintainers' release runbook lists the order).
3. To try it in a project before publishing: `make sync-cfg-one PKG=<name>` in that project's
   frontend (a copy, not a link). Remove the copy after the release.
4. Commit with explicit paths in the djangocfg repo. Never `git add -A`: the repo carries other
   agents' work and a dirty submodule pointer.

## A new generator or client runtime

**MUST**: a new generator or client runtime ships only after the generated-client smoke test
passes and one real site was checked in a browser as a guest and signed in.

*Why:* `@djangocfg/api@2.1.663` shipped with a type-check only and broke every frontend. Its
runtime read the API origin through `globalThis.process?.env`, which is empty in a browser
bundle, so every request went to the page's own origin: 404 on `/cfg/accounts/profile/` and
`/apix/...`. A type-check cannot see that; only running the generated client can.

*How:*

1. `pnpm test:smoke` in `~/djangocfg-ui/api`; `make test-fast` in `~/djangocfg` runs it too,
   through `django_generator/tests/integration/test_generated_client_smoke.py`. It imports a
   generated group with `fetch` stubbed and checks the absolute URL, `Accept-Language`,
   `X-Client-Id`, the Bearer token, the 401 refresh and a soft Zod miss, in the browser and on
   the server.
2. Keep the generation type-check gate on: `DJANGO_CFG_GEN_SKIP_TYPECHECK=1` only for a reason
   outside the tree.
3. One real site, the demo first, in Chrome, as a guest and signed in: a clean console, API
   calls go to the API host, the profile loads, a realtime list refreshes after a write from
   another tab.
4. When the change moves where public pages send requests, check every public form on that
   site as well (render, validation, the request it would send), without submitting a real one.

It covers `django_generator/openapi` (the Orval step, the generated shim, the realtime query
mutator), `@djangocfg/api`'s `src/runtime`, and the QueryClient and realtime bridge in
`@djangocfg/layouts`.

## Publish (agent prepares and starts it; the owner signs in and types the OTP)

An agent never signs in to npm and never types a password or one-time code (OTP): entering
credentials is the owner's step, even when the owner sends the code in chat. The agent does
everything around it.

Owner's steps, only these:

- `npm login` when `npm whoami` answers 401 (the saved token is dead). The agent can start the
  command in the Terminal panel; the owner approves in the browser and types any code there.
- Typing the OTP in the Terminal panel tab when the publisher asks for it.

Agent's steps:

1. `make plan BUMP=patch` in `~/djangocfg-rules/frontend` (what would be published) and
   `make check-source`.
2. Start the publish in the **Terminal panel** (a tab the owner can see and type in), not in a
   background shell: the publisher asks for a code only on a real terminal.

   ```bash
   cd ~/djangocfg-rules/frontend && make publish-patch
   ```

   It builds for a few minutes, then plays a sound, shows a macOS notification and asks
   `npm OTP`. The agent tells the owner in chat: "build done, type the code in the Terminal tab".
3. If npm rejects the code, the publisher asks again and retries only the rejected packages.
4. Verify on the registry, not from the exit code: `npm view @djangocfg/ui-core version`.
   npm may take a few minutes to show a new version.

Never pass a code with `--otp` on a command line, write it into a file, a commit, a doc or a plan.

## After publishing

1. `make update` in each project's frontend, one at a time, in the order of the maintainers' release runbook.
2. Python is separate: `make release-dry BUMP=patch`, then `make release BUMP=patch YES=1` in the
   maintainers' integrator checkout on the build host (it tags the public mirror; the mirror's CI publishes
   to PyPI with Trusted Publishing, no token), when the maintainers' policy lets an agent run it, and only after the
   tests and docs for what ships are in and `make release-dry` is clean. Versions are `X.Y.1xx`
   (2.4.100, 2.4.101 ...): never `BUMP=minor` / `major` or `DJANGOCFG_NEW_LINE=1` unless the owner
   asks for a new line. `make release` refuses an empty CHANGELOG `[Unreleased]`. The npm part still needs the
   owner's OTP in the Terminal panel (see above); the agent never types it.
3. Record the release and the update sweep where the maintainers keep the release log.
