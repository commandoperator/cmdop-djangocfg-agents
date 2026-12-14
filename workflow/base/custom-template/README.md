# <Project> custom workflow

What is true only for this project. The base (`../base/`) and the shared rules
(the folders `../practice.lock` names under `kinds`) are read-only; a change
they need goes upstream.

| Topic | Write here |
|---|---|
| Hosts and paths | build host, checkout path, dev container name, ports |
| Stages | `stages.md` from [the template](stages.md): the environment, command and exit of every [stage](../release/stages.md); the roadmap plan copies [release-checklist.md](release-checklist.md) before stage 4 |
| Previews | exposure names and who opens them |
| Brand and art | where the art direction lives; generated graphics |
| Design guides | where the project's guides live |
| Data | API sources, fixtures, what is mocked and the API asks |
| Host route | how agents reach the build host: CMDOP machine tools first, SSH as the named fallback |
| Gates | the exact commands for type-check, tests, story suite, `make practice-check` |
| Update | `make update` (from `Makefile.practice`): registry-verified locks plus the explicit development runtime in `framework-runtime.json`; see [framework updates](../upstream/framework-updates.md) |
| Release | the project's release and deploy steps, and who runs them |
| Framework | which project takes a framework release first; open merge requests and their local workarounds |
| Monitors | production logs, SEO, scheduled runs |

Keep it short and current; the base's design-guides page applies to this
file too.

## Setting up (once)

1. In the project's Makefile, set the variables and include
   `@workflow/base/custom-template/Makefile.practice`.
2. Merge `claude-settings.example.json` into the project's
   `.claude/settings.json` and commit it. If `.gitignore` ignores `.claude`,
   narrow it to `.claude/*` plus `!.claude/settings.json`; local settings stay
   ignored. The hook is one stable line: it initialises `@agents` and calls
   `@agents/workflow/base/session-start.sh`, which runs `make practice-status`,
   so every agent session learns whether practice or framework dependencies are behind and the
   hook's logic updates with the practice tag (no copy to touch again).
   A session reads `.claude/settings.json` only where it starts. When the
   project sits below the git root, also put the hook in the root's
   `.claude/settings.json` with paths from the root:
   `[ -f <dir>/@agents/workflow/base/session-start.sh ] || git submodule update --init -q <dir>/@agents 2>/dev/null; sh <dir>/@agents/workflow/base/session-start.sh <dir>`.
   The submodule is initialised only when it is empty (a fresh clone): an update on every start races on the
   git index where several agents share a checkout, and resets a submodule moved on purpose.
   The example also denies edits of the shared layer and reads of the owner's
   credential files ([hooks](../teamwork/hooks-and-permissions.md)).
   The hook is opt-in: `practice-update` never writes `.claude/`;
   `practice-check` prints a note when no hook calls `session-start.sh`.
3. Link `@workflow/INDEX.md` from the root `CLAUDE.md` or `AGENTS.md`, and ignore `/.cache/` in `.gitignore`
   (update receipts and solver caches live there; `practice-check` fails until it is ignored).
4. Nothing to do for the practice git hooks: every `practice-update` installs them in the clone, and
   `practice-status`/`practice-check` report them ([hooks](../teamwork/hooks-and-permissions.md#the-practice-git-hooks)).
   A fresh clone gets them with its first `make practice-update` (or `sh @workflow/base/githooks/install.sh`).
5. Optional: `PRACTICE_SKILLS=claude,agents` in the Makefile: `practice-update`
   links the practice skills into `.claude/skills/` and `.agents/skills/`
   (commit the links); the project's own skills sit beside them
   ([skills](../skills/README.md)).

## Updating Practice

On each update, [compare the public repository map across the two Practice tags](../upstream/public-repositories.md#review-the-map-on-every-practice-update) and check any changed paths or pins your project uses.

For a linked installation, the default update chooses the highest stable
`vX.Y.Z` tag advertised by the installed submodule's origin. An explicit
`PRACTICE_REF=vX.Y.Z` selects the named tag. After reverting a committed
trial update in the project, run `git submodule update --init -- @agents`
and `make practice-check PRACTICE_STRICT=1` to verify the restored projection.

Commit or preserve any local changes to the shared rules, base, or generated
index before updating. The linked update validates the installed projection
and the selected release before switching tags. It stages the submodule pin,
the shared rules, the index and lock, and the Practice-managed skill links.
A project skill with the same name remains in place. For targets from
v3.4.100 onward, the selected release generates the INDEX and writes its
transaction journal. The newly installed release checks the result before
Git stages it. When receiving an older release, the invoking updater retains
the journal and the installed release still checks the result.

Earlier transactional Makefiles, including v3.4.115, used the previous
renderer for the whole update. When crossing a change to the INDEX format for the first time,
run a separate `make practice-check PRACTICE_STRICT=1` before committing.
If it reports a stale generated INDEX, repeat `make practice-update` with
the same explicit target and run the installed check again. Preserve any
local edits reported by the updater. To apply a target containing the fix
in a single transaction from an older transactional Makefile, use the
bootstrap below with that target tag in both the archive and the Make command.

For an installation still running the updater from v3.4.99 or earlier, use the
v3.4.100 updater for the first update. Read it from the release tag without
switching the installed submodule:

```sh
(
    set -eu
    git -C @agents fetch --tags origin
    updater=$(mktemp -d .practice-bootstrap.XXXXXX)
    trap 'rm -rf -- "$updater"' EXIT
    git -C @agents archive -o "$PWD/$updater/release.tar" v3.4.100 \
        workflow/base/practice.mjs workflow/base/custom-template/Makefile.practice
    tar -xf "$updater/release.tar" -C "$updater"
    make -f Makefile -f "$updater/workflow/base/custom-template/Makefile.practice" \
        practice-update PRACTICE_REF=v3.4.100
)
```

After the update, use the project's normal make targets. If an ordinary
update fails after switching tags, the updater restores the previous files and
checkout. A forcibly interrupted update can leave a `.practice-update` directory
with the previous and target commits, the projection journal, and backups.
Keep this directory and inspect the staged paths and submodule before
recovering. If staging completed, verify the new installation with
`make practice-check`. If staging did not complete, use the saved updater's
`restore-projection` command with `--project .` and
`--transaction .practice-update/projection`, then check out the commit in
`.practice-update/previous-head` and verify the old installation. Remove the
recovery directory only after verifying the selected installation.

## Growing this layer

- A fact about this project (a host, a port, a gate command, the brand): write
  it here, or in `@rules/custom/` when it is a coding rule.
- A departure from a base rule: write it as an override, with the base rule,
  what instead, why, and the owner's decision and date.
- Something every project could use: propose it upstream (base
  `framework-updates.md`, "Proposing a change"), and keep at most a dated
  workaround here until the practice release that carries it.
- Never copy a base page here to change it: `practice-check` cannot see the
  copy, and the two drift apart.
