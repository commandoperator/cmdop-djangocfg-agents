# <Project> custom workflow

What is true only for this project. The base (`../base/`) and the shared rules
(the folders `../practice.lock` names under `kinds`) are read-only; a change
they need goes upstream.

| Topic | Write here |
|---|---|
| Hosts and paths | build host, checkout path, dev container name, ports |
| Previews | exposure names and who opens them |
| Brand and art | where the art direction lives; generated graphics |
| Design guides | where the project's guides live |
| Data | API sources, fixtures, what is mocked and the API asks |
| Host route | how agents reach the build host: CMDOP machine tools first, SSH as the named fallback |
| Gates | the exact commands for type-check, tests, story suite, `make practice-check` |
| Update | `make update` (from `Makefile.practice`): takes a framework release in one command |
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
   ignored. The session-start hook runs `make practice-status`, so every agent
   session started in the checkout learns whether a newer practice is out.
3. Link `@workflow/INDEX.md` from the root `CLAUDE.md` or `AGENTS.md`.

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
