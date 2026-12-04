# Coding handoff — private project context

Use only for a coding claim, transfer or completion. Send one compact
message, referring to the owning plan rather than copying its contents.
Use UNKNOWN when not verified. Omit private checkout paths/machine names
from public or broad rooms; send restricted evidence separately.

```text
kind: claim | handoff | completion
repo: <stable repo identity>
git_address: <credential-free canonical source address>
machine: <authorized execution host or UNKNOWN>
project_path: <actual checked-out repository path in authorized private context>
checkout: primary | linked | isolated-clone | UNKNOWN
branch: <branch or detached>
base: <exact SHA or UNKNOWN>
head: <exact SHA or UNKNOWN>
plan / claim: <owning plan path and current owner>
stage / status: <stage and actual status>
write_scope: <owned paths>
evidence: <commit / test / registry / runtime receipt>
disposition: retain | integrate | transfer | retirement-review
next: <specific action or blocker>
```

Unknown address/path/branch cannot acquire a write claim. Non-code messages do not need these fields. Private addendum where authorized: existing
remote reachability receipt, claim creation/expiry, and any protected
runtime/ignored receipts. Recipient rechecks Git and current owner,
acknowledges the transfer explicitly, and uses the same lane unless
the owning plan admits a different one. Completion distinguishes
source committed, published, installed and verified; never closes a
consumer gate from a source-only receipt. No age-based cleanup.

For an authorized Board coding task/handoff, declare this work context
at the first claim; later messages may reference the same context
revision. Re-declare changes before writing. Use the repository's
external worktree root and stable task branch; no new checkout merely
because an agent restarts. Git address and project path are restricted
project-context fields, not data to publish in an Issue/PR or broad room.
The Board runtime adoption remains a separate verified gate.
