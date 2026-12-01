# Hooks, permissions and who they reach

An agent setting only governs the agent that reads it. Before writing a rule as a hook, ask who writes in the
project: a Claude Code session on a laptop, an agent on the build host through machine tools, a chat assistant on a
connector, a person. Each rule goes to the layer every one of those writers passes through.

| Layer | Reaches | Use for |
|---|---|---|
| Git hooks of the checkout | everyone who commits | what may enter history |
| `practice-check` and the project gates | every batch, any writer | drift, lints, structure |
| Skills and the pages `INDEX.md` links | every agent that reads | how to do a task well |
| Claude Code `permissions` (declarative) | Claude Code only | protected paths, secret files |
| Claude Code hooks | Claude Code only | convenience; never the only guard |

## The hook contract

Every hook we ship or a project writes:

- **Never takes the session down.** On its own failure it exits 0 and stays silent (or prints one short line);
  only exit 2 refuses an action, and only on purpose. Exit 1 does not block in Claude Code.
- **Fails open.** A crash, a missing tool or a timeout lets the action through unless the hook sets
  `onFailure: "block"`, so a hook is not a security boundary: the boundary is permissions and git hooks.
- **Fast and local.** Its own deadline well under the client's timeout; no network, no package install, no build
  from a hook. Work that takes seconds belongs in a gate or a skill.
- **Reads JSON on stdin and tolerates unknown fields**; other agents' hook inputs differ, so a hook is
  written for one client.
- **Short, factual output.** Injected context is facts, not commands, and a few lines: long or imperative text is
  truncated or treated as suspicious.
- **Logs to a file, not to the conversation.**
- **Pinned code only.** A hook runs a script from the practice tag or the project, reviewed like code; a hook line
  in settings stays one stable line that calls it (`session-start.sh`).
- **Tested** by piping sample JSON into it, and checked to load (`/hooks`, `--debug`).

## Where Claude Code reads settings

- `.claude/settings.json` is read from the directory the session starts in, not from its parents: a project below
  the git root carries the hook line at the root as well (custom template, step 2).
- With a `CLAUDE.md` present, Claude Code does not read `AGENTS.md`: a project with both imports it from
  `CLAUDE.md` with a line `@AGENTS.md`.
- Project skills are found in `.claude/skills/` from the start directory up to the git root; an entry may be a
  symlink into the practice.

## Declarative denies (in the settings example)

`permissions.deny` refuses before any hook runs and needs no script: edits inside the practice submodule, the base
link and the copied shared rules, and reads of the owner's credential files (the settings file itself stays
editable: a practice update may replace its hook line). A project adds its own (generated clients, lockfiles) in its settings.
