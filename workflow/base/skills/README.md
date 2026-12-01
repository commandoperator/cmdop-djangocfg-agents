# Skills

Task playbooks in the open Agent Skills format (`<name>/SKILL.md`: `name`, `description`, body; `references/`,
`scripts/` beside it), so Claude Code, Codex, Gemini CLI, Copilot and OpenCode can load them. An agent without
skill support reads the page this index links.

| Skill | When |
|---|---|
| [design-directions](design-directions/SKILL.md) | the idea round of concept screens for a page family |
| [practice-update](practice-update/SKILL.md) | take a practice release in a project |
| [run-gate-and-explain](run-gate-and-explain/SKILL.md) | run one gate once and report every non-pass row |
| [upstream-a-lesson](upstream-a-lesson/SKILL.md) | move a general lesson from a project into the practice |

A project links them with `PRACTICE_SKILLS=claude,agents` in its Makefile: `practice-update` then keeps relative
symlinks in `.claude/skills/` (Claude Code) and `.agents/skills/` (the other tools) pointing here, and
`practice-check` checks they resolve. A project's own skills sit beside them as real folders. A skill is added here
when two projects use it; until then it incubates in the project that wrote it. The publish gate lints every skill:
`name` equals the folder, a description of at most 1024 characters that says when to use it and when not, a body
under 500 lines.
