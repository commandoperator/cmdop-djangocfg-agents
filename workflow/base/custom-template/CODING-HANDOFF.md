# Coding handoff — private project context

Use only for a coding claim, transfer or completion. Send one compact
message, referring to the owning plan rather than copying its contents.
Use UNKNOWN when not verified. Omit private checkout paths/machine names
from public or broad rooms; send restricted evidence separately.

```text
kind: claim | handoff | completion
repo: <stable repo identity>
machine: <authorized execution host or UNKNOWN>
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

Private addendum where authorized: exact checkout path, existing
remote reachability receipt, claim creation/expiry, and any protected
runtime/ignored receipts. Recipient rechecks Git and current owner,
acknowledges the transfer explicitly, and uses the same lane unless
the owning plan admits a different one. Completion distinguishes
source committed, published, installed and verified; never closes a
consumer gate from a source-only receipt. No age-based cleanup.
