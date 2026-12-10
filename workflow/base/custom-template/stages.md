# <Project> stages

The project's environments for the [stages](../release/stages.md): one per stage. Fill every row; a stage the project
does not have says "none" and why.

| # | Stage | Address or preview name | Start or update | Who looks | Exit commands |
|---|---|---|---|---|---|
| 0 | Design | `<path to references>` | — | owner | — |
| 1 | Story | sole private preview `<name>` (loopback port `<port>`) | `<update committed main; one launch command>` | `<actual workbench owner>` | `<source/index/static/preview, story suite, axe>` |
| 2 | Integration | preview `<name>` | `<command>` | the session | `<type-check, tests, story suite>` |
| 3 | Release candidate | `https://new.<domain>` or `<staging host>` | `<build and deploy from a commit>` | owner / reviewer | `<checks>` |
| 4 | Production | `https://<domain>` | `<release procedure>` | release step | `<post-cutover checks>` |
| 5 | After | — | — | monitors | `<monitor names>` |

Storybook source: `<canonical repository/main or integrated source pins>`.
One running catalog; use [the shared consolidation rule](../storybook/README.md#one-project-one-running-storybook) and [HMR first](../storybook/live-first.md).
Runtime mapping: `<actual frozen input/lock, services, image IDs, dependency volumes, reload/restart/build path and rollback>` ([operation matrix](../host/docker-builds.md#choose-the-operation-from-the-changed-inputs)).
Browser automation: `<existing pinned browser runner or none with reason>`.
Deploy checkout: `<path per environment; must equal the running compose working_dir label>`.
Hotfix path: `<controller, or full release only>`.
Data classes: `<database: owned | rederivable>` ([large data](../release/data-safety.md#large-data)).
Looked at with: `<preview_open | owner share link | owner extension | not looked at: reason>` (never runner screenshots).

Labs: `/data/<project>/` with a `MANIFEST` each. Storage preflight before a heavy build: `<command>`, floor
`<GiB>` free.
