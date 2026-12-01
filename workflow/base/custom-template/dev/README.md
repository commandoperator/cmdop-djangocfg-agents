# <Project> board

Copy this folder to the project root as `@dev/` once, at project start
([new project](../../new-project.md)), and create the empty status folders:
`active/ planned/ blocked/ completed/ decisions/ research/ _archive/ journal/checkpoints/`.
Rename `CLAUDE.template.md` to `CLAUDE.md` (the template keeps its suffix so
public mirrors that ignore `CLAUDE.md` still carry it). Then delete this
paragraph. The contract is in [CLAUDE.md](CLAUDE.md); the plan
format is in [PLAN.template.md](PLAN.template.md).

Checked: <YYYY-MM-DD> by <session>

| Track | State | Owner | Next action |
|---|---|---|---|
| [<outcome>](active/<outcome>/PLAN.md) | ACTIVE | <session or person> | <one concrete step, with what proves it done> |
| [<outcome>](blocked/<outcome>/PLAN.md) | BLOCKED | <who unblocks> | <the exact question or the condition that unblocks it> |
| [<outcome>](planned/<outcome>/PLAN.md) | PLANNED | — | <first step when it starts> |

Counts: active 1 of 3, planned 1, blocked 1, completed 0.

## Decisions

| # | Decision | Date |
|---|---|---|
| [0001](decisions/0001-<topic>.md) | <the rule, in one line> | <YYYY-MM-DD> |
