# Notion: leads in a CRM database

How a project on this practice sends form submissions (leads) to a Notion database. One page for every project: the
setup, the stages, the backend, the frontend, delivery and monitoring. The project's own ids, names, owners and
commands live in its custom layer (`@workflow/custom/`), never here.

The framework module is `django_cfg.modules.django_notion`. Its README and `@docs/operations.md` beside it are the
reference for every setting; this page says how a project uses it and what the project must decide itself.

## The model in one paragraph

The lead is saved in the project's own database first. That row is the source of truth. Notion is a one-way copy for
the people who work the leads. A Notion failure never breaks the save, never reaches the visitor, and never loses
the lead: the copy waits and is retried. The browser talks only to the project's API. The Notion token lives only in
the backend's environment.

## What the library does and what the project decides

| Concern | The library (`django_notion`) | The project |
|---|---|---|
| Config | `NotionConfig` / `NotionTarget` (Pydantic, validated when settings load); token from `NOTION__TOKEN` or per target, never shown in `repr`, logs or errors | which targets exist; which integration (one may serve all); the env names and the secret store |
| Wiring | `connect(Model, adapter=..., route=..., notify=...)`: fires once per created row | the lead model, the adapter, the route (which rows go where, which never go) |
| Schema | default column names and types; per-target renames; `notion_doctor` checks columns and types | the database itself, its options, who owns which columns |
| Project and brand | `project_keys` (site to project key); the Brand option is matched from the live schema | the key per site; adding the Brand option in Notion |
| Delivery | outbox row in the lead's transaction, RQ job after commit, backoff, sweeper, retention, admin **Retry** | running the RQ worker and the scheduler with the token in their environment |
| Duplicates | an idempotency key per row in the run id column; `lookup_before_retry` | whether the integration may read (needed for the lookup) |
| Test rows | `route()` returning `None` skips a row | what a test row is (a canary, a seed) and marking it at birth |
| Failure | `failed` / `dead` rows, a `django_notion` log warning, the admin list | the alert and the person who answers it |
| Frontend | the generator writes the operation and the mutation hook for the project's endpoint | the endpoint, the serializer, the form, the messages |

Anything in the right column is project policy. A project writes its choices in its custom layer once.

## 1. Notion: integration and permissions

- **One integration is enough.** One internal integration may serve every project and stage of the same owner's
  Notion workspace (owner, 2026-12-03: "one Notion, the same integration"). Separate integrations per project or
  stage are optional hardening, not a requirement. The project writes which integration it uses in its custom layer.
- **Least capability.** Creating a page needs **Insert content**. **Read content** is needed for the schema check in
  `notion_doctor`, for matching the Brand option, for a target given only as a database id, and for
  `lookup_before_retry`. Without it the page is still created, Brand stays empty and the doctor warns. The module's
  operations notes mark these capability claims as not yet verified against a real integration: check them on staging.
- **Share only the target database** with the integration. Nothing else in the workspace.
- **Use the data source id**, not the database id: delivery then makes no read call.
- **The token is a secret.** It lives in the stage's secret store and the backend's environment only: never in the
  repository, a seed, a log, a plan, a chat message or the frontend's environment.
- The workspace owner creates the integration and shares the database. An agent asks; it does not create one.

## 2. Stages and credentials

| Stage | Notion | Why |
|---|---|---|
| 1 Story | none | stories run on fixtures; components never fetch |
| 2 Integration | off (no token), or a test database (marked rows, own prefix) | the dev stack proves form, API and database; it writes no CRM |
| 3 Release candidate | a separate staging data source with synthetic records and a stage-specific project prefix | verify delivery with the production build against the isolated destination |
| 4 Production | the production database and integration | real leads only |

- **A stage that does not need Notion has no token.** A non-production stage that does write to Notion marks its
  rows as test rows and uses its own `project` prefix (below).
- **A prefix identifies the stage's rows.** The idempotency key is `<project>:<app.model>:<pk>`. Keep separate prefixes
  when test installations share an isolated test destination. A target's `data_source_id` chooses where pages are
  created. Record the release candidate's staging source in the project's custom configuration and check it before
  running a delivery test.
- **A staging lead is visibly not real.** With `enrich=True` the environment, site and API host go into Details. A
  project may also prefix the name of a staging lead in its adapter.
- **No real people in test data.** Seeds and fixtures use invented names and reserved example addresses. No
  production rows are copied into a staging database or a staging Notion copy.

## 3. Schema mapping

The default Leads columns and the type each needs (`notion_doctor` checks both):

| Logical field | Default column | Notion type |
|---|---|---|
| `name` | Name | title |
| `status` | Status | select (set to `New` on create) |
| `source` | Source | select (`Website` by default) |
| `brand` | Brand | multi_select |
| `email`, `phone` | Email, Phone | email, phone_number |
| `message`, `form` | Message, Form | rich_text |
| `page_url` | Page URL | url |
| `received_at` | Received at | date |
| `details` | Details | rich_text |
| `run_id` | the run id column | rich_text (holds the idempotency key) |

- A target renames a column with `NotionTarget(columns={...})`, or switches it off with `None`; that value then goes
  to Details.
- Everything else from the form goes into `extra` and becomes one `Label: value` line in Details. Field names that look
  like secrets (password, token, api key, cookie, captcha) are never copied.
- **The module writes; people own the rest.** It creates pages and never edits them. Columns such as owner, next step
  and notes belong to the people working the leads.
- A changed column type is a `dead` row with a validation error. Run `notion_doctor`, fix the schema or the mapping,
  then **Retry** in the admin.
- Notion is never read back into Django. A backfill of existing rows is `manage.py notion_export` (one way, dry run
  first, safe to re-run).

## 4. Projects and brands

- **One project key per site**, a lowercase slug, set by the server in `project_keys`. It is attribution: never a form
  field, a hidden input or a query parameter.
- The key becomes the first Details line and selects the Brand option whose name matches it. People add that option
  in Notion; the module never invents one. No match or two matches: Brand stays empty and the page is still created.
- **One target per CRM database.** `route(instance)` picks the target; several targets need a route.
- **Separate workspaces, separate tokens.** A brand whose CRM lives in another workspace gets its own target with its
  own `token`.
- `notion_doctor` lists site to key, and warns about a site without a key or a key that matches no Brand option.

## 5. Backend configuration

Build the config in the settings builders, and keep the module off until the stage has a token:

```python
def build_notion() -> NotionConfig | None:
    token = env.notion.token.strip()           # from the stage's secret store
    if not token:
        return None                             # module off: leads are stored, nothing is mirrored
    return NotionConfig(
        enabled=True,
        project=PROJECT_KEY,                    # prefix of the idempotency key
        project_keys={"default": PROJECT_KEY},  # site key -> project key
        targets={"leads": NotionTarget(
            data_source_id=LEADS_DATA_SOURCE,   # a constant in the project's config, not a secret
            token=SecretStr(token),
            lookup_before_retry=True,           # only with Read content
        )},
    )
```

Wire the model once, in the app's `AppConfig.ready()`, only when the config is on:

```python
def route(lead) -> str | None:
    return None if is_test(lead) else "leads"   # a test row never reaches the CRM

connect(Lead, adapter=to_notion_lead, route=route, notify=False)
```

- The adapter maps the project's model to `NotionLead`. Facts come from the server (the stored quote, the plan, the
  page), never from what the form claims about them.
- `notify=False` when the project already announces each lead itself; otherwise the module also sends a Telegram
  message, an admin email and an acknowledgement to the visitor (see the module README).
- **Validation at startup.** The library validates the config's shape when settings load: ids, column names, slugs.
  It does not call Notion at startup. `enabled=True` with no token still records rows, and each fails with "no Notion
  token" until it is `dead`. So: return `None` without a token, and run `python manage.py notion_doctor` as a deploy
  step on every stage that has a token. It exits non-zero on any error; a warning (an Insert-only token cannot be
  verified) is read and accepted in the plan.
- The token must be in the RQ worker's environment too, not only the web process.
- Mention in the privacy policy that contact details are processed in Notion.

## 6. Frontend: the form calls the project API

- **The browser never talks to Notion.** No Notion token, Notion URL, Notion SDK or database id in frontend code, its
  environment or its bundle. The frontend never writes to Notion.
- **The project owns the endpoint.** A lead model, a serializer with the validation, a view with throttling and spam
  checks. The library ships none of these.
- **The frontend uses the generated client.** The generator writes the operation and the mutation hook for that view;
  the form calls the hook. No hand-written `fetch`, no second client ([api and the rest](https://github.com/commandoperator/cmdop-djangocfg-agents/blob/main/rules/shared/frontend/djangocfg/api-and-others.md)).
- **Success means "saved", not "in Notion".** The API answers once the row is stored; Notion happens later in a job.
  The form shows success on that answer and never waits for, or mentions, the CRM.
- **Errors come from the API.** Field errors from the serializer are shown on their fields; anything else is one
  general message with a way to try again. The visitor never sees a Notion error.
- **The form sends only what the person typed** and what the page legitimately knows (the page path, a quote id).
  Project key, brand, environment and status are set by the server.
- **Story first.** The form is a story with fixtures and a mocked mutation for success, field errors and a network
  failure. Integration swaps in the generated hook without changing the component.

## 7. Reliable delivery

What the library does (see the module README for numbers and settings):

1. The outbox row is written **inside the lead's transaction** (in a savepoint), with the payload and the key.
2. After commit an RQ job creates the page and stores its page id. A row with a page id is never created again.
3. A failure sets `failed` with a growing pause. A rate limit waits the stated time and is not counted. A validation
   error is `dead` at once. After `max_attempts` a row is `dead`.
4. A scheduled sweeper re-queues due rows, recovers rows stuck in `sending`, and purges sent rows after
   `retention_days`. If Redis was down when the lead was saved, the sweeper still delivers it.
5. Notion has no idempotency key, so delivery is **at least once**. After a timeout the page may already exist. With
   Read content and `lookup_before_retry=True` the retry looks the key up first; without it a rare duplicate is
   possible and searchable by the run id column. Never promise "exactly once".

What the project does:

- Runs an RQ worker on the module's queue and the one scheduler (`rqcron`) that runs the sweeper. Both carry the token.
- Uses the job and provider rules: [jobs and side effects](https://github.com/commandoperator/cmdop-djangocfg-agents/blob/main/rules/shared/django/general/jobs-and-side-effects.md),
  [services, errors and integrations](https://github.com/commandoperator/cmdop-djangocfg-agents/blob/main/rules/shared/django/general/services-errors-and-integrations.md).
- Decides who looks at a `dead` row and how fast. A `dead` row is fixed (schema, token, sharing) and retried with
  **Retry** in the admin; it is never deleted to make an alert go away.
- Keeps a reconciliation path for a backlog (rows saved while the module was off or broken): find what is missing by
  key and send only that, without repeating announcements.

## 8. Canary and a real CRM write

Two different checks. Neither stands in for the other.

- **A canary** proves the form path: browser or monitor, API, validation, the row in the database. It is marked as a
  test **by the server at birth** (for example a signed request header), so `route()` returns `None` and nothing
  reaches Notion. Test rows are purged after a short time. A header that does not verify is an ordinary bad request,
  so a broken canary never becomes a real lead.
- **Verify external delivery on the release candidate.** Create one synthetic lead through the route configured for
  the isolated staging source. Check the outbox's sent state and saved page ID, then open that page in the staging
  source and verify its parent, mapped columns and Details. Rehearse a recoverable failure and retry against the
  same staging target. A production delivery check requires the owner's explicit authorization for a marked test
  lead. The CRM owner archives the resulting page.
- **A schema read is not delivery.** `notion_doctor` passing, or a data source read answering, proves access only.
  The plan records CRM delivery as proven only after a page was written and seen.

## 9. Monitoring

- **Outbox health:** on framework versions with `python manage.py notion_outbox_health --json`, collect local pending, failed,
  sending and dead counts and oldest backlog age from the outbox write database. Nonzero exit means dead rows or unknown
  metrics; alert on either. Alert also on an oldest backlog age beyond the longest backoff. This is an operator command, not
  a public readiness probe or proof of remote CRM delivery.
- **Dead-row event:** when your installed Django-CFG version provides `notion_outbox_dead`,
  connect it to your existing operator alerting. Use its row ID and database alias.
- **Logs:** the `django_notion` logger warns on every failed attempt, without the token.
- **Doctor:** `notion_doctor` after every deploy that changes the token, the target or the schema.
- **Canary:** on a schedule, through the real form endpoint, on every stage that takes leads.
- An operator alert goes through the project's alert channel ([observability and incidents](https://github.com/commandoperator/cmdop-djangocfg-agents/blob/main/rules/shared/django/general/observability-and-incidents.md)).
  The module's own Telegram and admin email announce leads, not delivery failures.

## Not in the library yet

Project code covers these today; each is a framework task, proposed upstream ([work returns upstream](../upstream/work-returns-upstream.md)):

- no startup or system check of the Notion config against Notion (`notion_doctor` is run by hand or by the deploy);
- no test-row concept or canary helper (`route()` returning `None` is the only switch);
- no reconciliation command for leads missing from Notion;
- no stage marker in the idempotency key.

## Bootstrap checklist

Copy into the project's plan and tick each row with evidence.

- [ ] The lead model, serializer and view exist; the row is saved before anything else happens.
- [ ] The form is a story (success, field errors, network failure), then uses the generated mutation hook.
- [ ] No Notion token, id or URL anywhere in the frontend or its environment (grep the bundle).
- [ ] The integration is chosen (one shared integration is fine) and the target database is shared with it; the choice is written in the custom layer.
- [ ] Each stage's token is in its secret store and in both the web and worker environments; none in the repository.
- [ ] The staging database is a copy; production ids appear only in production config.
- [ ] `project_keys` set per site; the Brand option exists in each target.
- [ ] `build_notion()` returns `None` without a token; `connect()` in `ready()`; `route()` skips test rows.
- [ ] `python manage.py migrate` created the outbox; an RQ worker and the scheduler run.
- [ ] `notion_doctor` has no error on every stage with a token; warnings accepted in the plan.
- [ ] Canary: a test row is stored, answered as a test and never mirrored.
- [ ] Real write on the staging copy: one page as expected; a broken token gives `failed`; **Retry** recovers it.
- [ ] Alert on `dead` rows and on old pending rows, with a named person who answers it.
- [ ] Privacy policy names Notion as a processor of contact details.
- [ ] The project's custom layer records its targets, env names, owners and commands.
