# Data safety: dumps, restore proof and the way back

Owner, 2026-12-03. A release can be rolled back in one command only for code: the previous image is kept
([stages](stages.md), [build host](build-host.md)). Data has no such tag. A migration that ran, an import that wrote,
a media folder that was rewritten stay changed after the image goes back. This page is what every project does so
that a release never depends on luck with its data.

## Two layers, two owners

| Layer | What it is | Who owns it | What a project may assume |
|---|---|---|---|
| Host backup | nightly dumps of every registered database, pushed off the host, kept daily/weekly/monthly, and a **daily restore test** that rebuilds the newest dump into a throwaway database and counts its relations; a files snapshot of registered media folders | the host operator (in this setup: the supervisor) | a safety net for disasters, at most about a day old; **not** a release rollback |
| Release dump | a dump the project takes itself right before a change that writes data (stage 4, a data migration, a bulk import, a cleanup) | the project's session | the exact state before the change, minutes old, with its own proof |

A new database or media folder is not in the host backup until the host operator registers it: ask for it when the
project creates one (`help` mail), and the project's custom layer lists what is registered.

## Before a change that writes data

1. **Write down the way back first**, in the roadmap plan: either the migration is reversible and the reverse was run
   once on a copy, or the rule is **forward-fix only** and the release dump is the only way back (say so). The code
   rollback (previous image) and the data way back are written as two lines.
2. **Take the release dump** of every database the change touches, from the running container with the database's
   own tool (`pg_dump -Fc`), minutes before the change, into the project's data area
   (`/data/<project>/release-dumps/<date>-<sha>/`), never into git, an image or a shared temp folder.
3. **Prove it**: a `MANIFEST` beside the dump with database, server version, time, commit, size, SHA-256, and the
   **count of objects** (tables, sequences, indexes) read from the dump's table of contents. Count objects, not
   bytes: a dump of a few kilobytes that held only an extension's definition once passed as a backup for weeks.
   For stage 4 of a site or a migration that rewrites tables, also restore it into a throwaway database and compare
   relation counts with the live one; drop the throwaway database afterwards.
4. **Media**: a change that moves, renames or deletes files keeps a list (paths and SHA-256) or a snapshot of what
   it changes; an additive change needs nothing.
5. Name the dump path and its MANIFEST in the release checklist row.

## Reading backup evidence

- Read the **time of the last run and its exit code**, not the unit's state: a timer that never ran reports
  `Result=success` with an empty exit time. Evidence is the run's log: snapshot id and time, which databases were
  restored, relation counts, "all checks passed".
- The host backup logs are readable by the host operator; a project asks by mail for the sanitized lines it needs
  (snapshot id and time, its databases' restore results) and records them in its plan. No archives, no secrets.
- A backup without a restore test is not a backup. A restore test that skipped a database says so by name; treat
  that database as unprotected until the next green run.

## After the change

- Keep the release dump until the release is accepted (stage 5) and at most the next release after it; then delete
  it in one step and note it in the plan. Dumps hold personal data: same access as the database, no copies to laptops.
- Delete nothing of the host backup and no live volume as part of a release; trimming is the host operator's.
- A rollback that needs the data way back is run by the project's release procedure: stop writes, restore the release
  dump into the live database (or apply the reverse migration), start the previous image, run the post-cutover checks.
