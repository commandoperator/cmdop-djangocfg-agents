---
title: Models, Migrations, and Transactions
status: current
version: "2.0"
audience: backend, data, agents
last_reviewed: 2026-11-18
---

# Models, Migrations, and Transactions

The database is the durable authority for persisted invariants. Model code,
constraints, migration history, and deployed data evolve as **one contract**.
The project's own migration commands and multi-database story are in
`@rules/custom/README.md`.

## Model design

- Use model fields and `TextChoices` for persisted vocabulary. Reuse an enum
  across domains only when its meaning **and lifecycle** are genuinely shared —
  two domains that happen to have the same three states today will diverge.
- **MUST**: put uniqueness, check rules and referential integrity in database
  constraints when the database can enforce them. **Serializer-only validation
  is race-prone**: two concurrent requests both pass the check and both write.
  Write `CheckConstraint(condition=...)`; `check=` was removed in Django 6.0.
- Use explicit `related_name` and explicit deletion behavior. **A cascade is a
  business decision**, not Django's convenient default — decide whether the
  child should die with the parent, and say so.
- **Store canonical facts.** Derive cheap deterministic presentation values
  rather than persisting a second copy that can drift from the first.
- Public identifiers should be stable and non-secret. A UUID or slug reduces
  enumeration risk but **does not replace authorization**.
- Index measured query paths and integrity lookups. Every index costs writes and
  storage; do not add one for an imagined future filter.

**QuerySets and managers own composable, database-shaped reads** — tenant
scope, published state, relation loading. Services own workflows, external
calls, and multi-model decisions.

**MUST NOT** hide a write or a provider call inside something that looks like a
harmless queryset filter. A reader who sees `.for_org(org)` expects a `WHERE`
clause, not a network round trip.

## Cross-database relationships

When a service uses **multiple databases** (e.g., operational + catalog), Django
**does not support ForeignKey across databases**. The physical constraint cannot
exist, and `select_related()` will fail.

### Pattern: BigIntegerField + @property

**Replace the ForeignKey with an integer ID field** and document which database
and table it references:

```python
# ❌ WRONG - ForeignKey across databases fails
class Video(models.Model):
    owner = models.ForeignKey(CustomUser, on_delete=CASCADE)  # CustomUser on 'default'

# ✅ CORRECT - BigIntegerField with help_text
class Video(models.Model):
    owner_id = models.BigIntegerField(
        help_text=(
            "django_cfg_accounts.CustomUser.pk on `default`. "
            "Unenforced by design: catalog lives in a separate database."
        )
    )
```

**Add a `@property` for backward compatibility and cleaner code:**

```python
    @property
    def owner(self):
        """Dynamically load owner (CustomUser from default database)."""
        if not hasattr(self, '_owner_cache'):
            if self.owner_id:
                from django_cfg_accounts.models import CustomUser
                try:
                    self._owner_cache = CustomUser.objects.using('default').get(pk=self.owner_id)
                except CustomUser.DoesNotExist:
                    self._owner_cache = None
            else:
                self._owner_cache = None
        return self._owner_cache
    
    @owner.setter
    def owner(self, value):
        """Allow setting owner object (extracts ID automatically)."""
        if value is None:
            self.owner_id = None
            self._owner_cache = None
        else:
            self.owner_id = value.pk
            self._owner_cache = value
```

**Benefits**: Code reads naturally (`video.owner`), lazy loading, caching, type safety.

### Restrictions

**MUST NOT** use these patterns with cross-database fields:

```python
# ❌ select_related - will raise FieldError
Video.objects.select_related("owner")

# ❌ Field lookups - will raise FieldError
Video.objects.filter(owner__email="test@example.com")
Video.objects.order_by("content__rank")

# ❌ F() expressions - will raise FieldError
videos.annotate(user_email=F("owner__email"))

# ❌ Passing objects - expects integer
Video.objects.filter(content_id=film)  # Use film.id
```

**DO instead:**

```python
# ✅ Filter by ID
Video.objects.filter(owner_id=user.pk)

# ✅ Order by own fields
Video.objects.order_by("-created_at")

# ✅ Load separately if needed
videos = Video.objects.filter(owner_id__in=user_ids)
users = {u.pk: u for u in CustomUser.objects.filter(pk__in=user_ids)}
for v in videos:
    v._owner_cache = users.get(v.owner_id)  # Pre-cache to avoid N+1
```

### Validation

- **MUST** document the cross-database reference in `help_text`
- **SHOULD** validate the ID exists in application code (serializers, services)
- **MAY** add integrity checks as monitoring queries, not constraints
- **MUST** handle `DoesNotExist` gracefully in `@property` (return None)

See project-specific docs for multi-database configuration and routing.

**An app that moves to another database** (a new or corrected routing rule) is switched in this order, before anything runs with the new rule:

1. Look what the other database believes: `python manage.py showmigrations <label> --database=<other>`. While no rule sent the app there, `migrate --database=<other>` made no table and
   still marked its migrations as done.
2. Take the false record away: `migrate <label> zero --fake --database=<other>`. Only when its tables are really not there.
3. `migrate <label> --database=<other>`.
4. **Look at the table itself**, not at the record: a query on the model.
5. Move the rows, then switch.

*Observed 2026-12-31:* the name in a rule was corrected and the app switched at once. `migrate` had nothing to do, the table was missing, and every write of that app would have failed for some minutes.

## Migration discipline

- **Generate migrations from the owning app and read the file before running
  it.** A generated migration is code, not an unquestioned artifact.
- **MUST NOT** edit or replace a migration that may have run in any shared
  environment. Move the schema forward with a new migration instead. A rewritten
  migration produces a database whose history no longer describes it, and
  nothing detects that until a fresh environment diverges from production.
- **Split risky changes into compatible stages:** add nullable or
  default-safe schema → deploy compatible code → backfill in bounded batches →
  enforce the constraint → remove the old field once consumers have migrated.
  Old and new code MUST be able to run simultaneously at every stage.
- **Use historical models inside `RunPython`.** Never import today's model class
  into a data migration: it carries today's fields and today's defaults, and it
  will fail — or worse, silently do the wrong thing — when replayed.
- Keep data migrations deterministic, resumable where practical, and mindful of
  locks and table size. **AVOID loading an entire table into memory.**
- A nested app owns its own label and migration package. Preserve explicit
  labels; do not relocate migrations into an umbrella app.

The routine safety checks:

```bash
manage.py makemigrations --check --dry-run   # does the code have unmigrated changes?
manage.py showmigrations                     # what is applied where?
manage.py sqlmigrate <app_label> <name>      # what SQL will this actually run?
```

`sqlmigrate` before a risky migration is the cheapest way to discover that an
"add a column" also rewrites the table.

## Transactions and concurrency

- **Put a transaction around a domain invariant that spans multiple writes** —
  not around an entire request, and never around a slow provider call. A
  transaction held open across a network call holds locks for the duration of
  someone else's outage.
- **A Python `if` before `save()` is not concurrency control.** Where concurrent
  workers or requests can transition the same record, use `select_for_update()`
  or an atomic conditional update, so the database decides the winner.
- **Register a post-commit side effect with `transaction.on_commit()`** when it
  consumes newly committed state. Enqueueing inside the transaction races the
  commit: the worker can start, read, and find nothing there.
- Make transaction retries safe, and keep external idempotency keys stable
  across those retries.

## `Meta.ordering` and `.distinct()`

**Call `.order_by()` before any `.distinct()` on a model that declares
`Meta.ordering`.** Django must put an ordering column into a `SELECT DISTINCT`,
so

```python
Asset.objects.values_list("country", flat=True).distinct()
```

becomes `SELECT DISTINCT country, created_at` — distinct by the pair, which is
one row per asset. Measured 2026-09-18: **26 427 rows where there are 42
countries.**

It is worth a rule because it hides three ways at once:

- The SQL is only wrong if you remember the model declares an ordering.
- **`.count()` still answers correctly.** Postgres collapses a
  `COUNT(DISTINCT …)` on its own, so a call site that counts is right and one
  that iterates is not. A survey of ten call sites using `count()` reported all
  ten clean; materialising them found two broken.
- Where the result is only iterated, nothing fails — it is merely slow.

One of the two was a public surface: `apps/seo/api/views.py` reads `[:2]`
countries and stays silent unless exactly one, so with pair-distinct it read
two *rows*, and 63 of 300 sampled developers on production returned
`["Cayman Islands", "Cayman Islands"]` and lost the location line from their
page.

**The boundary, measured against Django 5.2.17 and pinned in
`apps/catalog/tests/test_distinct_survives_meta_ordering.py`:**

| Shape | Leaks the ordering column |
|---|---|
| `.values_list(...).distinct()` | **yes** |
| `.values(...).distinct()` | **yes** |
| `.values(...).annotate(...)` | no — `GROUP BY 1` |
| `.values(...).annotate(...).distinct()` | **yes** |

`.annotate()` is safe. Older Django did drag `Meta.ordering` into the
`GROUP BY` and much advice still says so; sixteen `values().annotate()` call
sites here were checked against real data and every one was correct, four of
them public (storefront facets, map points). Do not add a defensive
`order_by()` to a grouped count — it is noise that implies a bug that is not
there.

`.distinct("field")` (Postgres `DISTINCT ON`) is unaffected: it requires a
matching leading `ORDER BY`, so it cannot be written wrong silently.

## A slice needs an order

`qs[:5000]` on a queryset with no `ORDER BY` returns whatever the plan returns.
Two slices of the same table, taken with different filters, can land on
different rows — not a subset of each other, and neither a sample of the whole.

This cost two wrong measurements on 2026-09-18, in probes rather than in
shipped code: the same rule over `AssetSimilarity` scored 255 matching pairs
from `[:60000]` filtered on `signals__comparator_version`, and 8 from
`[:120000]` unfiltered. The JSON filter changes the plan, so the two slices
read different parts of a 669 046-row table. They disagreed with each other,
which is the only reason the mistake surfaced; either one alone would have been
believed. Answered properly in SQL over every row: 353.

**A rule's population is the whole table.** When a statement is about "how
often does X happen", count in the database — `.count()`, an aggregate, or raw
SQL — rather than iterating a slice.

`Meta.ordering` makes a slice deterministic, and most models here declare one,
which is why this is a rule about measurement rather than a defect hunt: the
14 models with no ordering (`AssetSimilarity`, `AssetCanonical`, the nine
`Asset` extension tables, `APIRequestStat`, `UserProfile`,
`AssetLinkCandidate`) are sliced in **no** shipped call site, checked
2026-09-18.

## Review checklist

- Is the invariant enforced at the strongest appropriate layer — the database
  where the database can do it?
- Is deletion behavior deliberate, and safe across tenants?
- Can old and new code coexist during every stage of the migration?
- Could two concurrent requests or jobs both pass the check and both write?
- Is post-commit work triggered only after durable state exists?
- Does every `.distinct()` on an ordered model have an `.order_by()` before it,
  and was it checked by materialising rather than by `.count()`?
- Is every measured claim counted over the whole table, rather than over a
  slice of an unordered queryset?
