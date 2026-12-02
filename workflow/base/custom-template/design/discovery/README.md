# Discovery (stage 1)

Choose the track and say it here: **greenfield** (audiences, goals, journeys, page families, reference research) or
**brownfield** (the running product: rendered screens first, then source).

| File | Holds |
|---|---|
| [product-model.md](product-model.md) | **first, always**: roles and their jobs, core objects, money, journeys, never-show list, success (base `design/discover.md`) |
| [competitors.md](competitors.md) | **first, always**: five to eight competitors and references, observations per page family with evidence, the skeleton |
| [route-inventory.md](route-inventory.md) | every route, its role and family |
| [as-is.md](as-is.md) | the audit per family: strengths, friction, retain / improve / merge / remove / add, TO-BE |
| `capture.json` | the capture config: origin, widths, one representative path per family |
| `captures/<YYYY-MM-DD>/` | screenshots and `index.json` (URL, status, time, viewport, page metrics); pictures out of Git |

Capture (brownfield), read-only GET, run from the Storybook app so Playwright resolves:

```sh
cd apps/storybook && node ../../@workflow/base/design/discovery/capture.mjs --config ../../@design/discovery/capture.json
```

Config shape: `@workflow/base/design/discovery/capture.example.json` (a family is a path, or `{ "path", "status" }`
for a page whose right answer is not 2xx, such as the 404 page). Inspect the pictures before writing the audit; a
narrow screenshot alone does not prove an overflow (compare `scrollWidth` with `clientWidth` in the index).
