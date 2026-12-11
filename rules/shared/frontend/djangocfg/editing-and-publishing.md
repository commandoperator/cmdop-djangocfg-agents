---
title: "Editing and releasing @djangocfg/*"
status: current
version: "1.0"
audience: frontend, agents
last_reviewed: 2026-12-05
---

# Editing `@djangocfg/*` and publishing it

The packages are our own code, so an agent **may and should** fix them at the source
when the fix belongs there (see [README](README.md)). Ordinary package releases use the canonical build-host workflow and CI Trusted
Publishing. No owner login or one-time code is needed.

## Edit

1. Develop on the maintainer-designated build host in the canonical
   Django-CFG checkout or an owned lane. Follow its current frontend and
   Python workspace entrypoints. A consumer checkout is not a release host.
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

1. `pnpm test:smoke` in the canonical frontend workspace's `packages/api`;
   `make test-fast` in the Python package workspace runs it too,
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

## Publish

Use the canonical Django-CFG integrator on the build host, its release
runbook and existing mirror lock. Prepare and integrate the tested source
first. The normal npm command is `make npm-release BUMP=patch YES=1`
under the mirror lock. Python uses the separate canonical `make release`
procedure. Core package versions stay synchronized; widgets use reviewed,
committed independent versions.

The build host prepares the immutable public mirror tag; cloud CI publishes
via Trusted Publishing. The publisher only uploads missing committed
versions, always builds, and verifies exact registry identity and integrity.
No local direct upload, token/OTP fallback, or version mutation during upload.
Never store credentials or generate an owner's one-time code. One-time
trust/access administration for a new package belongs to the owner.

A submitted tag is not a completed release. Verify all exact registry
versions and provenance, then finalize the practice release using the
canonical procedure. If registry indexing is pending, resume verification
for the same tag; never move it or upload already accepted versions.

## After publishing

1. Communicate the exact published versions and release evidence.
   When workspace links resolve to source, repeat the affected consumer
   tests with the published archives. Verify registry integrity, package
   versions and the resolved import paths. Exercise the shipped entry
   points with the consumer's locked dependencies and record which
   modules came from the archives.
2. Adopt the current practice, then update the dependent projects in their
   owning lanes in the documented order. Preserve their admission,
   frozen-lock, no-cache rebuild, installed-version and acceptance gates.
3. Record package publication, practice adoption and runtime deployment
   separately. Regenerate and test affected generated clients, rather than
   hand-editing generated code.
