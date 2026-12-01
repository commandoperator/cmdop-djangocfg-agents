# Board contract (`@dev/`)

`@dev/` is a kanban board on the file system. Every agent and person follows
these rules; the plan format is [PLAN.template.md](PLAN.template.md), the
practice behind it is the base's `plans-and-journal.md`.

## Folders are the status

| Folder | State | Means |
|---|---|---|
| `active/` | ACTIVE | being worked on; **at most 3 tracks** |
| `planned/` | PLANNED | accepted, not started |
| `blocked/` | BLOCKED | the next step belongs to someone else: the plan names who and the exact question |
| `completed/` | DONE | acceptance met, with evidence |
| `_archive/` | PARKED | stopped on purpose; the plan says why; never cited as status |
| `decisions/` | — | `NNNN-<topic>.md`, one decision each |
| `research/` | — | `<topic>-<YYYY-MM-DD>.md`, dated findings and experiments |

- One outcome, one folder: `<state>/<outcome>/PLAN.md`, kebab-case. Phases are
  `PLAN-<nn>-<topic>.md`, evidence is `reports/<nn>-<topic>.md`.
- Moving the folder (`git mv`) is the status change; update the board row in
  the same commit. If a plan's header and its folder disagree, the folder wins.
- A track whose only remaining step is the owner's moves to `blocked/`, so
  `active/` shows what is really being worked on.
- Never delete a plan: abandoned work moves to `_archive/` as PARKED with the
  reason. Blocked is not abandoned.
- After a move, find and fix links to the old path (`rg <outcome>`), and
  check `git diff --check`.
- **Where a track lives:** a track that touches several projects (or apps in
  one repository) lives on the root board; a track inside one app lives on
  that app's own `@dev/` board. Each board links its parent.
- Beside the board: `journal/` (one checkpoint per batch), `workarounds.md`
  (every temporary fix, tagged in the code) and `deprecations.md` (what goes
  away, in three stages).

## Every session

1. Read [README.md](README.md) (the board) and the plan of the track you take.
2. The plan's **Next action** beats the order in a prompt; report a conflict.
3. A row is done only with evidence: a command and its result, a reviewed
   screenshot, or a quoted decision.
4. Before ending: update the plan's rows, evidence and Next action, and the
   board row with its `Checked:` date.
