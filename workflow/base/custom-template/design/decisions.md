# <Product> implementation decisions over references

Read before any reference audit. An `active` row wins over the references it
names; references are not edited to match.

- **Ids:** `RD-NN`, never reused.
- **Status:** `active`, `reverted` (naming the row that reverts it) or
  `retired`.
- **Changing a decision appends a new row.** An old row changes only its
  status.
- **What needs a row:** a change in structure, route, naming, content model
  or art. Fit and finish does not.
- **Open gaps are not decisions.** They stay in the plan row.

| Id | Date | References | Decision | Why | Plan row | Status |
|---|---|---|---|---|---|---|
| RD-01 | <YYYY-MM-DD> | <visual/… or wireframe> | <what the build does instead> | <reason; owner's words if theirs> | <plan#row> | active |
