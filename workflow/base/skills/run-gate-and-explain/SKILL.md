---
name: run-gate-and-explain
description: Run one named gate once (practice-check, a doctor group, the story suite, type-check) and report every non-pass row in a table with its owner and the fix, changing nothing. Use when asked whether something passes, before reporting a batch done, or to explain a red check. Not for fixing the findings (that is the next batch) and not for running every gate in a loop.
---

# Run a gate and explain it

Read: [working rules](../../working-rules.md) (statuses that are never mixed, reports).

## Steps

1. Take the gate command from the project's custom layer (gates table); run it **once**, on the host the custom
   layer names (the build host for builds, tests and suites).
2. Read the whole output. For each row that is not a plain pass, one table row: check, state (FAIL, WARN, SKIP,
   not run), what it means in one line, whose it is (this change, another project, the framework, the owner), the
   fix or the question.
3. Change nothing while reporting: no edit to make a row green, no rerun to chase a flaky row, no edit of the
   gate's configuration or its expected values.
4. Say the status in the practice's words: **done** only when the gate ran against the change and nothing is red;
   **not done** when a row is red, the gate did not run, or the change is not deployed where the gate reads the
   live system. Name which.

## Done when

The report holds the gate's command, when and where it ran, the counts, and the table; nothing in the project
changed.
