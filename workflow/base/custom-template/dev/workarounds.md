# Workarounds

Every temporary fix in the code has a row here and a `WORKAROUND(UIW-NN)` tag
at each place, so a text search lists every open one. A pattern repeated
across files names the grep that finds them all.

| Id | Status | Symptom | Cause | Proper fix (where it belongs) | Grep | Remove when |
|---|---|---|---|---|---|---|
| UIW-01 | open | <what breaks> | <why> | <framework release, API change, …> | `WORKAROUND(UIW-01)` | <release or row> |

Status: `open` (still in the code), `paid` (removed; give the commit) or
`accepted` (kept on purpose, with the reason).
