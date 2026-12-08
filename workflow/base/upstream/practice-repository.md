# The practice repository

How the practice is released in its own repository and carried by every project as a submodule. Part of [framework-updates.md](framework-updates.md).

## The practice: its own repository, a submodule in each project

The workflow, design flow and shared rules are released in their own repository
with their own version. A docs-only practice release needs no package release.
Every verified framework release (Python or npm) also publishes a new practice
release: the manifest names the latest **published** `django-cfg` version, not
an unreleased source version. An accepted upload that is not yet visible is
pending verification, never a reason to publish the same version again:

- **Written in one place:** the framework source. The public practice
  repository is generated from it through the privacy filter. Nobody commits
  there by hand, because a public push cannot be withdrawn.
- **Read from one place:** each project carries the repository as a git
  submodule at `@agents`, checked out at a release tag. It is plain
  files in the checkout, so agents search it like the project's own code;
  `@workflow/base` is a link into it. Each kind's shared rules are copied to
  `<kind>/@rules/shared`, because a dev container mounts only its app folder.
- **Kept current without a person:** the session-start hook initialises the
  submodule and calls `session-start.sh`, which runs `make practice-status`.
  It reports practice drift and independently reads PyPI and npm for the
  project's `uv.lock` and frontend `package.json` pins, including workspace
  member dependencies and peers. For example:

  ```text
  framework: BEHIND django-cfg 2.4.138→2.4.140, @djangocfg 2.1.671→2.1.678: run make update
  ```

  A frontend-only project has no Python comparison; independent widgets keep
  their own version line. A partially visible synchronized npm release is not
  a valid update target. An exact PyPI release can be visible before its
  latest endpoint catches up. Publication remains pending if latest is
  behind the submitted Python tag or a previously verified practice
  receipt; no practice downgrade or duplicate package release. Offline/unavailable registry reads print `SKIPPED`,
  never a false pass or a dependency change. The agent takes the update in its
  own lane before new work. Review the changed paths for the project's installation
  mode and configured skill links with the [Practice update checklist](../skills/practice-update/SKILL.md).
  Framework dependency pins and locks have their own update step.
- **Pages that move:** a release that moves base pages lists every old and new
  path in `moves.tsv`. After `make practice-update`, run `make practice-relink`:
  it rewrites the project's own links and mentions of moved pages (never the
  vendored layers or the generated INDEX), and `practice-check` notes any that
  remain. Review its diff with the update and commit them together.
- **Checked:** `practice.mjs check` fails when the submodule is not on the
  release tag, has local changes, or a copied rule was edited.

For every Practice release, the maintainer [reviews the public repository map](public-repositories.md#review-the-map-on-every-practice-update). Receiving projects use the same guide for linked and copied updates and review the incoming map in full on first installation. They verify any migration they take against their own dependencies.

| Considered | Why not, or what changed |
|---|---|
| A vendored copy (practice 1.x) | Worked, but the practice was a pile of copied files: agents could not see where it came from or which release it was, and every update rewrote them. Replaced by the submodule in 2.0 (owner, 2026-12-01) |
| Git submodule | Chosen in 2.0. Its known weakness, an empty folder in a fresh clone, is covered: the hook initialises it, `status` says `EMPTY`, `check` fails, and the Makefile uses `-include` |
| Live link (symlink or mount) to a central checkout | Breaks in clones, CI and the cloud; changes mid-batch; nothing to check |
| Inside the Python or npm package | Docs hidden in `site-packages`/`node_modules`; a docs change costs a framework release |
| Agents read the repository by URL | Not pinned, fails offline, cannot be checked |

Moving a 1.x project: `git submodule add <repository> @agents`, then
`make practice-update` (the 1.x `Makefile.practice` cannot do it, so run it
once from the submodule, with only that `-f` (adding the project's Makefile would run its old included
targets):
`make -f @agents/workflow/base/custom-template/Makefile.practice practice-update PRACTICE_KIND=<as before>`),
change `include` to `-include`, take the new hook, commit. In a sparse checkout run
`git sparse-checkout add @agents .claude` first, or the submodule cannot be added and the hook file is skipped.
A project on practice 2.0 (`@workflow/practice`): `make practice-update` adds `@agents` and relinks
`@workflow/base`; then `git rm @workflow/practice` removes the old submodule entry, and the hook is taken again.
A project with the 3.0–3.1 hook (`make -s practice-status` in the hook line): replace the line with the one in
`claude-settings.example.json` once; from then on the hook's logic is `session-start.sh` and moves with the tag.
