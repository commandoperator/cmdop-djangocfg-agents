---
title: API Contracts and Code Generation
status: current
version: "2.0"
audience: backend, platform, agents
last_reviewed: 2026-11-23
---

# API Contracts and Code Generation

An API whose clients are generated is a **contract with a compiler on the other
end**. A change that reads as cosmetic here can fail a build in a repository
you have never opened. The concrete pipeline, targets, and commands are in
`@rules/custom/README.md`.

## The generated client is downstream of a schema, not of your intent

**MUST NOT** hand-edit a generated client, ORM, or schema artifact. It is
overwritten by the next generation, and the edit is lost with no diff to
explain why behaviour changed back.

**MUST**: regenerate from the source of truth and commit the result in the same
change as the code that altered it. A schema change committed without its
regenerated clients leaves every consumer describing an API that no longer
exists.

**Read the generated output before believing a change landed.** A serializer
edit that produces no schema diff has changed nothing a client can see — and it
compiles, passes tests, and looks done.

## A closed vocabulary MUST be pinned as an enum

This is the single most expensive class of contract defect, because the failure
is silent and lands downstream.

A field documented as "one of three values" and typed as a free string
generates a client typed `string`. Every consumer then re-narrows it by hand,
each in its own way, and none of them fails when a fourth value appears.

- **MUST**: declare the closed set in the schema so the generator emits an
  enum.
- **MUST**: treat an enum value as **wire vocabulary**. Renaming one is a
  breaking change for every generated consumer even when the Python constant it
  came from was internal.
- **MUST**: distinguish two values that mean different things. When one field
  can carry both "why this was granted" and "why this was withdrawn", a
  consumer branching on it cannot tell an award from a penalty. Pin the set, and
  if two meanings share a field, split the field.
- The **empty string or null is a value** when clients branch on its absence.
  Declare it rather than leaving the client to infer.
- **A nullable enum is `ChoiceField(allow_null=True)`, nothing more.** django-cfg
  runs spectacular with `ENUM_ADD_EXPLICIT_BLANK_NULL_CHOICE` off, and its
  `postprocess_schema_enums_keep_null` hook publishes the field as
  `oneOf [Enum, null]`, which generates `EnumSchema.nullable()`. Do not add
  `None` to `choices` (spectacular asserts "Invalid nullable case") or
  hand-write a schema extension. Read the generated zod schema to confirm: a bare
  `EnumSchema` on a field the server sends as null rejects every such response
  at runtime ("Invalid data received").
- **A blank-allowed enum still drops `""`.** A model `CharField(choices=…,
  blank=True)` that stores `""` publishes the bare enum; map `""` to null
  in the serializer and declare it nullable.

## Serializers own the wire, not the rules

- A serializer validates and shapes the DTO. It does **not** decide whether the
  actor is permitted — that is a permission, and putting it in a validator
  hides it from every non-HTTP caller.
- **AVOID** a serializer that reaches into the database per row. A field that
  issues a query is an N+1 the moment the endpoint returns a list; annotate or
  prefetch instead.
- Keep the response shape stable and additive. Removing or retyping a field is
  breaking; adding an optional one is not.

## Additive by default

**SHOULD**: evolve a contract by addition. Add the new field, populate both,
migrate consumers, then remove the old one in a later change.

A change is **breaking** if it removes a field, narrows a type, makes an
optional field required, renames anything, or changes the meaning of an
existing value. Breaking changes are a deliberate decision with a consumer
migration plan, not a side effect of a rename.

## Generation crosses repository boundaries

Where generated artifacts land in **other repositories**, two things become
true that are easy to miss:

- **The blast radius of a schema edit is not visible in this repository's
  tests.** Nothing here fails when a downstream client stops compiling.
- **A generation run is a write into someone else's tree.** Know which
  repositories a run touches before starting one, and do not leave a partial
  generation behind — a half-regenerated consumer is harder to diagnose than an
  entirely stale one, because part of it agrees with you.

**SHOULD**: a drift check exists that regenerates and compares, so a schema
edited without regeneration is caught. Its command belongs in `custom/`.

## Review checklist

- Was every generated artifact regenerated from source rather than patched, and
  committed in the same change?
- Was the generated output actually read, not assumed?
- Does every closed set of values carry an enum, with values that distinguish
  meanings a consumer must branch on?
- Is the change additive — or is it breaking, deliberately, with a named
  consumer migration?
- Which other repositories does this generation write into?
- Does a public or sign-in view publish the `security` and `x-cfg-auth` its
  client needs, and does every `@invalidated_by` parameter name a path
  parameter of its GET?

## A generated client says which CFG it was made for

`manage.py gen` stamps every `openapi.json` of a target with
`info["x-cfg-version"]` (the django-cfg that generated it) and
`info["x-cfg-contract"]` (the django-cfg release in which the client-visible
contract last changed). A TypeScript tree carries the same stamp as code:
`runtime/cfg.ts` exports `CFG = { version, contract }`, and every generated
file opens with a banner naming the contract. The old `helpers/cfg.ts` is
gone.

- **MUST**: after a generator or contract change, regenerate every affected
  target and commit the generated tree with the schema change.
- **SHOULD**: run `manage.py gen --check-stamp` where the backend and clients
  are both present (developer machine or CI).
- **MUST NOT** hand-edit `openapi.json`, `x-cfg-*`, or any Orval-generated
  endpoint/model/hook/mock file. Fix the Django schema, generator config, or
  handwritten runtime boundary and regenerate.

## TypeScript REST generation

The Django OpenAPI contract is consumed by the repository-pinned Orval
toolchain. It generates Fetch operation functions, TanStack Query v5 hooks and
query keys, Zod schemas, and MSW handlers. Python owns target selection and
group slicing: `Target.groups` selects OpenAPI tags for one target, while
`tags-split` keeps endpoint modules separate inside one shared generated tree.

Authentication, refresh, error normalization, and runtime transport belong in
the handwritten runtime (`@djangocfg/api`). WebSocket, SSE/NDJSON, and other
protocol adapters remain separate from ordinary REST generation. Python, Go,
Swift, and FastAPI ORM targets remain valid independent generator backends.

### Orval version, installation and gates

**MUST** pin Orval to the generator's `ORVAL_VERSION` of the django-cfg you have
installed (`django_cfg/modules/django_generator/openapi/tools/external/orval.py`;
8.48.0 for 2.4.181 and 2.4.182). Pin it as an exact `devDependency` (`"orval": "8.48.0"`,
no range) in the frontend workspace that runs `make gen`. Add it through a frozen pnpm lock
update with a supply-chain check. *Why:* the generator stamps the installed workspace version
into every generated file, and only the pinned version is tested (`test_orval_snapshot.py`
fails on a mismatch). Any other version is drift, not a second canon.

**MUST** move the Orval pin only when receiving a django-cfg release that changes
`ORVAL_VERSION`, in that same receiving commit. Never bump it on its own. Never run
`npx orval@latest`.

**MUST** keep Prettier as an exact frontend `devDependency` (3.10.1 today, the version the
adopting projects use). *Why:* the generator does not pin Prettier; it loads `prettier` from the
frontend workspace and formats the output with the frontend's own Prettier config, the same
formatter the editor and lint use. Under pnpm isolation Orval's optional peer is not reachable,
and generation stops at the format step (`Cannot find module 'prettier'`). Only Orval is pinned
by the generator (`generator-pins.json`).

**MUST**, when generation runs in a container: mount the parent folders of the output
(`openapi/`, the API client folder) read-write, not the leaves, because the generator swaps each
output in by rename; and set `DJANGO_CFG_GEN_NO_CACHE=1` when the source is read-only, or it
still writes `openapi/.cache`.

**MUST** treat generation as build-time only:
- run with `npm_config_verify_deps_before_run=false` and
  `pnpm_config_verify_deps_before_run=false`;
- keep `node_modules` read-only and set a time limit;
- commit the generated tree;
- gate with `manage.py gen --check` and the frontend `pnpm check`.

**Docker-only consumers** (no host venv) generate in a build-only stage of their own
Dockerfile or compose profile. The stage uses Node 22.18+ with pnpm, plus the project's locked
Python dependencies via `uv sync --frozen`. It is used only by `make gen` and never shipped:
bind-mount the repository read-only except the output directories. Mount each output's
**parent** read-write (for example `openapi/` and the client's `api/` folder), not the leaf: the generator
stages beside the output and swaps it in by rename, so a leaf bind mount fails. Ignore its
`.cache/` and stage folders in Git, and set `DJANGO_CFG_GEN_NO_CACHE=1` for `gen --check` so every
check regenerates instead of trusting a cache. **NEVER** add Node to the
Django runtime image for generation. Django-CFG publishes no shared generator image; until it
decides on one, each consumer owns its builder stage.

## What the TypeScript client reads from a view

The generator turns three facts of an operation into flags on the generated
call. They belong on the Django view, never in a frontend: a hand-written
client exception is lost at the next `make gen`, and every other consumer of
the schema still gets it wrong.

**MUST** let the view's OpenAPI `security` say whether an operation takes
credentials. *Why:* `security: [{}]` (or `[]`, or none while the document
declares none) becomes `auth: 'none'` on the generated call: no Bearer, no
token refresh, and a 401 never ends the visitor's session. A public endpoint
that publishes an auth requirement sends the visitor's token and treats its
401 as a dead session. *How:* drf-spectacular derives `security` from the
view. `authentication_classes = []` with `permission_classes = [AllowAny]`
publishes `[{}]`. `AllowAny` with authenticators publishes optional auth
(`[{"jwtAuthWithLastLogin": []}, {}]`), which gets no flag: the session is sent when there
is one. Read the generated `security` in `openapi.json` after the change.

**MUST** mark every sign-in step with `extend_schema(extensions=SIGN_IN_STEP)`
(`from django_cfg.core.contract import SIGN_IN_STEP`, which publishes
`x-cfg-auth: sign-in`). *Why:* the client then sends the call with
`skipAuthRefresh: true`. A 401 from a sign-in step is a wrong password or
code, not an expired session; unmarked, the client refreshes first and can
end a session that is still alive. *How:* django-cfg marks password login,
OTP request and verify, the GitHub and Google OAuth callbacks and the 2FA
verify steps; a project's own sign-in view takes the same mark. Any other
`x-cfg-auth` value stops generation and names the operation.

**MUST** fill every `{param}` of an `@invalidated_by(...)` pattern
(`x-realtime-invalidates`) from a path parameter of the GET it marks, with the
same name. *Why:* the generated query names the concrete topic from its own
arguments (`orders:{order_id}` from the `order_id` path parameter) and
`@djangocfg/layouts` refetches it on that topic. A list has no `order_id` to
watch, so generation stops and names the view. *How:* the parameterised
pattern on `retrieve` (a router's default lookup is `{id}`; set
`lookup_url_kwarg` for another name), a topic without the parameter
(`orders.all`) on `list`. Only GET operations get a query; a mark on a write
changes nothing in the client.

OpenAPI `security` and per-view Django permission/tenant/field
checks remain authoritative for either direct public `api_url` or
an explicitly opted-in site BFF. Generated `x-cfg-browser` and
`browser_reviewed` operation metadata describes a selected
transport; it NEVER grants public ingress, account rights,
anonymous catalogue export, staff access or `/cfg/*`.
Direct-API clients do not need the optional reviewed BFF
compiler, but their actual published Host/method/auth/CORS/
CSRF/quotas and installed rollback still need qualification.

Before any external client tool runs, django-cfg validates the generated
document with the equivalent of `manage.py spectacular --validate
--fail-on-warn`. `DJANGO_CFG_GEN_ALLOW_SCHEMA_WARNINGS=1` is an explicit,
temporary migration escape hatch only; it must not be used as the normal CI or
production generation mode.

## Inspecting the contract

Every configured OpenAPI group exposes the same three inspection routes under
`/cfg/openapi/{group}/`: `schema/` for the machine-readable document, `docs/`
for Swagger UI, and `redoc/` for ReDoc. These routes are for inspecting the
contract and must not be confused with the generated API transport.

Set `OpenAPIGroupConfig(auth_required=True)` for any group whose schema must
not be anonymous in production. That flag applies DRF `IsAuthenticated` to all
three inspection routes; the API views' own `permission_classes` remain the
authority for endpoint access. Do not make a schema public merely because a
generated client needs it during a local generation run: generation uses the
in-process schema pipeline and does not require an unauthenticated production
route.

