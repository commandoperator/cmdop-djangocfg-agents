---
title: External service quotas and cost warnings
status: current
version: "1.0"
audience: agents, developers, maintainers, operators
---

# External service quotas and cost warnings

Optional practice for projects that actually depend on a metered external
service, on free or paid plans. This is not a mandatory runtime app, vendor
integration, billing database or agent with purchasing authority.

## Configuration and evidence

Use the provider's native warning/limit controls first. Maintain a private
operator-owned inventory of the services actually used, account aliases,
plan, metric and unit, authoritative quota and reset/billing period,
approved budget, observation source and lag, alert recipient and
acknowledgement owner. Prefer scoped read-only analytics/billing grants.
Use a provider-specific collector only when native warning delivery or
coverage is insufficient; run it in an existing approved operator review,
not a new timer per app.

Distinguish hard quota, rate limit, metered usage, estimated cost and
actually billed money. A free quota nearing exhaustion does not prove a
charge. A spend alert is not a hard cap unless the exact product documents
and enforces it. Never assume the same rules apply across Free/Paid/Pro.
Provider plans and prices change: verify current official docs and account
configuration privately. Unknown permissions, unavailable/stale observations,
missing configuration, conflicting period or unverified billing are
UNKNOWN, not green.

## Warning and acknowledgement

Use the existing project/operator incident workflow with one event per
provider/account alias/product/metric/reset-or-billing window. Include
observed value/limit/unit, observation and reset UTC timestamps, freshness
and source quality (quota / estimate / billed / unknown), severity,
stable dedupe key, acknowledged owner/status and private evidence ref.
Use thresholds chosen for the actual service and growth rate (for example
60/80/90/100 percent of a known hard daily quota), not universal defaults.
Escalate an unacknowledged relevant warning before exhaustion/reset;
repeat notifications only for meaningful severity or period changes.
Acknowledgement is not resolution. Close after verified recovery or an
explicit authorized disposition. Keep renewal/duplicate invoice/anomaly
events separate from quota usage and distinguish suspected from verified
charges. No raw query text, keys, account identifiers or invoices in
public practice or broad rooms.

A synthetic example: a 100,000 daily write quota at 79,000 is 79% used,
21,000 remaining, with its stated UTC reset. Compare current observation
with the provider's delayed billing data separately; investigate the
workload and the actual provider counting rules, not just cost. Do not
create a paid request to test an account limit. Timezone display should
retain the exact UTC reset and source timestamp.

## Action boundary

A warning authorizes investigation and a recommendation only. Do not buy
credits, change plan, increase spend limits, rotate credentials, alter
production data/schema or grant broader cloud access without the
applicable explicit authority. No app-container cloud operator keys or
Docker socket. Operator-owned evidence stays private. CMDOP Board may
carry a sanitized ordinary problem/acknowledgement in its existing
authorized scope after runtime acceptance; no new billing subsystem.

Before adopting an adapter, verify source/period/units and read-only
permissions, synthetic threshold and dedupe/reset tests, missing/stale
data behavior, anomaly/renewal handling, correct account binding, and
actual owner acknowledgement. Pilot on one approved account without
mutation; retain evidence and explicit coverage limits. The current
practice is the rule/contract, not a claim that any provider collector
or notification system has been installed.
