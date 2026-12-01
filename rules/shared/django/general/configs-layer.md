---
title: The configs layer — `apps/_configs`
status: current
version: "1.0"
audience: backend, platform, agents
last_reviewed: 2026-11-11
---

# The configs layer: `apps/_configs`

Every Django service keeps its code-level policy in **one typed, declarative folder**, `apps/_configs/`, instead of numbers and flags
scattered through modules, settings classes and model defaults. A reader answers "what is the limit, the TTL, the default, who may"
by opening one file; a change to a number is one diff with its reason beside it.

Typical modules: `catalog`, `llm`, `translations`, `api_keys`, `limits`, `cache`, `flags`, `markets/`. A new service starts with the folder; an existing one adopts it one module per commit.

## What belongs

**MUST** be in `_configs`: a number or name that is **policy** and the same in every environment unless overridden.

| Here | Not here |
|---|---|
| Limits and ceilings (per-account, per-thread, per-day), batch sizes, retry and backoff numbers | Origins, URLs, credentials, data roots: environment |
| Cache TTLs, timeouts that express a product decision | The live value of an environment switch (`X__KILL_ALL=false`) |
| Feature-flag **names and their safe defaults** (`*_DEFAULT: Final`) | Model fields, migrations, per-workspace or per-tenant data |
| Value packs for a market or vertical (frozen dataclasses) | Anything that needs a Django import or the database |
| The set of allowed names (`QUOTA_WINDOWS`, `QUOTA_UNITS`) | Secrets of any kind |

**MUST NOT** add a switch where a policy already decides. If a capability is already gated by a plan feature, an entitlement or a
permission, a second env flag is a second place to forget: the cap (a number) goes here, the gate stays where it is. (Example: a
`CHAT__PICTURES` flag was removed for this reason: the `draw` feature is the gate, `CHAT_PICTURES_PER_THREAD` is the number.)

## The rules of the folder

1. **Pure Python.** No Django import, no environment read, no side effect at import. A pure function and its test then need no settings.
2. **Typed and final.** `NAME: Final = value`, tuples for sets, frozen dataclasses for packs. Nothing mutable.
3. **One comment per number**, saying where the value came from or what it protects. A number without a reason is a guess the next
   reader will not dare to change.
4. **Defaults here, live values elsewhere.** A settings class (`api/settings/configs/*`) takes its default from the constant, so
   each number exists once: `quota: int = Field(default=SEND_QUOTA_DEFAULT)`. A per-workspace override is data, not a constant.
5. **Import from the module**, not the package: `from apps._configs.limits import X`. `__init__.py` holds a docstring only.
6. **Imports nothing, imported by anyone.** It sits below every app; an import of an app from `_configs` is a layering error.
7. **One home per number.** Moving a constant into `_configs` deletes the original in the same commit, no alias.
   A test greps the consolidated names and fails when one is redefined elsewhere.

## Env pass-through, when a number needs a live override

Most constants never need one. When one does (a limit an operator raises on a host, a switch an owner flips), the live value is read by
a typed settings class, never by `_configs`: `api/settings/configs/<domain>.py`, a pydantic `BaseSettings` with an env prefix
(`CHAT__`, `OUTBOX__`), whose field **takes its default from the constant** and carries a `description` naming the variable:

```python
class ChatConfig(BaseSettings):
    attachment_max_mb: int = Field(default=ATTACHMENT_MAX_MB_DEFAULT, ge=1, le=50, description="`CHAT__ATTACHMENT_MAX_MB` ...")
```

So the constant is the policy, the env variable is an optional override with bounds, and the bounds (`ge`, `le`) live beside the field.
**SHOULD** expose an env override only for a number someone has a real reason to change per host; the rest stay constants.
A `configs/chat.py` module and `outbox`/`connectors` classes are the usual shape.

## Layout

```text
apps/_configs/
  __init__.py     docstring: what lives here, the import rule
  limits.py       quotas, per-thread and per-day caps, batch sizes, retry numbers
  cache.py        TTLs
  flags.py        flag NAMES and safe defaults
  <domain>.py     a family that is large enough to deserve its own file (catalog, llm, translations)
  markets/        packs, one module per market, a registry in __init__.py
  tests/          sanity (ceiling >= default), packs validate, an import test that proves no Django import
```

`apps/_configs` is a top-level directory under `apps/` and **MUST** be on the project's allow-list of top-level directories.

## Defaults that are safe by construction

A default is the value a fresh install, a new environment or an unreadable setting gets. **MUST** be the safe one: outbound sends
paused, kill switches on, quotas small, features off until an explicit owner step turns them on. Raising a number is a deliberate
environment or per-tenant decision; the file holds the starting point.

## Adopting it in an existing service

1. Create the folder with `limits.py`, `cache.py`, `flags.py` and the layout test.
2. Move the numbers a change you are making reads or duplicates. Do not sweep the whole service in one commit.
3. Point the settings defaults at the constants; delete the originals in the same commit.
4. Write down the remainder as "left, because it is an implementation detail of one module" in the service's plan, so the next reader
   does not mistake the gap for an omission.
