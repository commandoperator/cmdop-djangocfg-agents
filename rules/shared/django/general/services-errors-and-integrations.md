---
title: Services, Errors, and Integrations
status: current
version: "2.1"
audience: backend, platform, agents
last_reviewed: 2026-12-11
---

# Services, Errors, and Integrations

A service is a **domain boundary with a meaningful operation**, not a folder
for every function that did not fit in a view.

## When to introduce a service

Use one for multi-model state transitions, authorization-aware domain queries,
pricing or entitlement decisions, provider calls, and workflows shared by HTTP,
admin, commands, or jobs. Keep simple model CRUD and one-off output formatting
in their natural layer.

A public service method makes its contract obvious:

- typed inputs or a validated DTO;
- **one** named domain operation;
- an explicit transaction and side-effect boundary;
- a model, typed result object, or documented result shape;
- expected domain exceptions, distinct from unexpected defects.

**AVOID**: a generic `utils.py`; service methods coupled to the HTTP
request/response objects; raw provider dictionaries flowing through the domain.
Normalize an external payload at the integration boundary, and retain the raw
payload only when audit or replay genuinely requires it.

A service coupled to a request object cannot be called by a job, a command, or
the admin — which is exactly the reuse the service existed to provide.

## Shared business-data caching belongs to the service

Prefer the existing Django cache API for measured expensive reusable
business-data projections. PostgreSQL and the domain service remain
authoritative. Django-CFG already supplies typed CacheConfig, redis_url
and named aliases using django-redis; do not add another cache framework
or a mandatory server. Select the existing qualified cache endpoint
and backend before adding infrastructure.

Cache the bounded, successfully computed projection, not the permission
decision or a second copy of the whole domain. Authenticate, authorize
and enforce applicable limits before returning cached data. Keys must
include all inputs that change the result: applicable principal/tenant,
locale, region, normalized filter/page, schema/representation and
capability epoch. Do not include secrets in keys. Reject or bypass
unbounded/high-cardinality keys and oversized values. Never cache a
401/403, one-time credential redemption or transient backend failure
as reusable successful data or not-found.

Keep one product-owned freshness policy, finite positive TTL and
value/key/memory budgets. Put policy constants in the existing
[configs layer](configs-layer.md). Target the affected key(s) after
a successful committed write (transaction.on_commit), not before
commit. Rollback must not publish an invalidation or new result.
On-commit invalidation alone is not a strict concurrent consistency
guarantee: qualify late reads and writers, race protection and
revocation. Use a generation/version or other existing bounded
coordination only when the measured consistency contract requires it.
get_or_set does not guarantee single-flight cold computation.
Measure stampedes and adopt a bounded existing coalescing/lock
mechanism only when needed. Never treat cache errors as authority.

The Next.js server may deduplicate within a request and preserve
useful bounded public rendering/ISR; do not persist the same business
data again by default. A second persistent cache needs a distinct
measured benefit, its own freshness/invalidation contract and negative
tests. See [Next.js runtime caching](https://github.com/commandoperator/cmdop-djangocfg-agents/blob/main/rules/shared/frontend/djangocfg/nextjs.md#native-runtime-caching-for-self-hosted-apps).
Browser query caching is a separate session/identity lifecycle, not a
replacement for backend authorization or business-data freshness.

Qualification: actual alias/backend and Redis capacity/eviction
custody, cold/warm hit and DB/API/CPU/latency, bounded key and payload
size, committed write and rolled-back (including nested) transaction,
concurrent refill, two distinct tenant/principal scopes, revocation
and late completion, valid/missing/outage, cache unavailable/pressure
behavior. No blanket authenticated cache_page or global cache clear.
Review queue/session/lock/throttle safety under the existing host
Redis and storage rules; do not silently turn protected state into
disposable cache. See the existing Django-CFG public CacheConfig docs
and [Django cache API](https://docs.djangoproject.com/en/6.0/topics/cache/).

## Error ownership

| Layer | Responsibility |
|---|---|
| Provider / transport | timeout, protocol, authentication, malformed response |
| Service / domain | invalid transition, conflict, unavailable capability |
| API / admin / task | map expected errors to its surface and recovery behavior |
| Observability | retain redacted diagnostic cause and correlation context |

**MUST NOT** catch `Exception` merely to continue with invented fallback data.
Catch the narrow failure you can handle, preserve causal chaining
(`raise … from err`), and let unexpected defects reach the configured error
boundary.

**A fallback is acceptable only when the domain defines it, and only when the
degraded result is honest.** A default that is indistinguishable from a real
answer converts an outage into wrong data, which is strictly worse: the outage
would have been noticed.

**Define domain exceptions where a caller must tell failures apart.** A caller
forced to inspect an error message is a caller that breaks on a reworded
string. Where a domain has no exception module at all, every failure arrives as
a generic error and every caller guesses.

## Provider clients

- **Centralize base URL, credentials, timeouts, retries and response parsing in
  the integration owner.** A caller that constructs a second client with
  different policy has forked the timeout and retry behaviour invisibly.
- **Set finite connect, read and total timeouts.** A missing timeout is an
  unbounded wait that will eventually hold a worker, a connection, or a lock.
- Retry only transient, idempotent work; apply backoff; respect rate limits.
- **Use provider idempotency keys for monetary or creation operations**, and
  reuse the same key for a retry of the same intent. A new key per retry is not
  idempotency — it is a second charge.
- **MUST NOT** log tokens, signatures, full sensitive payloads, or unredacted
  provider errors. Attach stable internal identifiers for diagnosis instead.
- Project provider-specific states into stable domain vocabulary unless the
  product contract genuinely needs the raw one; retain the raw detail for
  operators.

### Classify a provider's errors by code, not by text

Map `error_code` and `parameters.retry_after` to a small set of classes and let the caller decide by class: rate limit (wait the stated time, do not count an attempt), forbidden or chat gone (the link is dead), unauthorised (the integration is broken, not the recipient), markup refused (send the same text as plain), transient and network (back off). Transport exceptions from an HTTP library carry the URL, and the URL carries the token: convert them to a class that holds the exception type name only.

## Every entry point shares the transition

HTTP, admin, management commands, scheduled jobs and webhooks **MUST call the
same service for the same transition.** Their authentication, acknowledgement
and presentation differ; the business invariant does not.

When a transition is implemented twice — once in a view and once in an admin
action — the two will diverge, and the one with fewer callers will be the one
nobody notices is wrong.

## Review checklist

- Is the service a real domain seam, or displaced view logic?
- Can it be called without an HTTP request object?
- Are provider types and failures normalized exactly once?
- Are timeout, retry, idempotency and redaction policies explicit?
- Does any `except` continue with invented data rather than failing honestly?
- Do all entry points reuse the same transition rules?
