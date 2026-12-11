---
name: run-gate-and-explain
description: Run one named gate once (practice-check, a doctor group, the story suite, type-check) and report every non-pass row with its evidence, owner and next action. Use when asked whether a check passed or how its result affects the owning plan. Not for fixing findings or running a suite of gates in a loop.
---

# Run a gate and explain it

Use the [status definitions](../../teamwork/working-rules.md#statuses-that-are-never-mixed) and the [report format](../../teamwork/working-rules.md#reports).

1. Identify the acceptance criterion and any exclusions in the owning plan. For frontend checks, trace wrappers, Makefiles, package scripts and local skills first. Keep direct and nested Storybook exports out of ordinary QA. Use the [live workbench](../../storybook/live-first.md) unless a standalone review or publication artifact was explicitly requested. Preserve dependency and configuration checks. Run the named gate **once**, using the project's command and designated host. Record the exact command, target (revision or live environment), time, host, exit code and output or evidence location.
2. Read the whole output. Report the counts and one table row for each non-pass check. Include the check name, exact reported state, output or evidence, effect on the criterion, owner, and next action or question. Identify a required check missing from the output as NOT RUN if its omission is known, or UNKNOWN if its result cannot be determined.
3. Record FAIL as a failed check. A required SKIP, NOT RUN or UNKNOWN leaves that criterion unverified. Preserve SKIPPED even if the command exits zero. A timeout leaves the result unknown. For WARN, give the warning and explain whether the plan permits it or which criterion it blocks. Record N/A only for a justified exclusion in the plan, and cite the reason. Preserve the gate's original state alongside that disposition.
4. State exactly what the gate verified. For example, a passing managed-file check establishes that the installed files match. Whether local INDEX links open requires its own evidence. Cite existing evidence for other required criteria or name what remains unverified, including when the gate checked a different deployment. Report the work **done** only when evidence covers all of the owning plan's acceptance criteria.

Keep the report read-only. Leave project files, gate configuration and expected values untouched. Report a flaky result as observed and give the owner the next action.

## Done when

The report identifies the gate's scope and result, explains every non-pass row and accounts for outstanding acceptance evidence. Reporting ends after this one run.
