# Data safety: dumps, restore proof and the way back

Owner, 2026-12-03. A release can be rolled back in one command only for code: the previous image is kept
([stages](stages.md), [build host](../host/build-host.md)). Data has no such tag. A migration that ran, an import that wrote,
a media folder that was rewritten stay changed after the image goes back. This page is what every project does so
that a release never depends on luck with its data.

## Two layers, two owners

| Layer | What it is | Who owns it | What a project may assume |
|---|---|---|---|
| Host backup | nightly dumps of every registered database, pushed off the host, kept daily/weekly/monthly, a **nightly integrity check** of every archive and a **restore drill** that rebuilds each database into a throwaway server on a rotation ([large data](#large-data)); a files snapshot of registered media folders | the host operator (in this setup: the supervisor) | a safety net for disasters, at most about a day old; **not** a release rollback |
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
6. **Rehearse a schema step before release**: run [`tools/update-rehearse.py`](../tools/update-rehearse.py) on a
   copy of the standing database with the target image and every image the release may roll back to; the
   receipt must say PASS. It migrates in a throwaway database, lets the older images write in a rolled-back
   transaction and compares schema and row sets; no network, values never printed.

## Reading backup evidence

- Read the **time of the last run and its exit code**, not the unit's state: a timer that never ran reports
  `Result=success` with an empty exit time. Evidence is the run's log: snapshot id and time, which databases were
  restored, relation counts, "all checks passed".
- The host backup logs are readable by the host operator; a project asks by mail for the sanitized lines it needs
  (snapshot id and time, its databases' restore results) and records them in its plan. No archives, no secrets.
- A backup without a restore test is not a backup. A restore test that skipped a database says so by name; treat
  that database as unprotected until the next green run.

## Large data

A project with big databases follows the same two layers, but nothing waits for, or holds the host with, a full
restore of everything.

- **Release admission is scoped to the release.** A release proves the databases it changes: its own release dump
  and restore check (step 3 above). It does not wait for the host's restore drill of other databases. From the host
  it needs only that the last green drill of each database it changes is at most 7 days old, read from the drill log.
- **Data classes.** The project's custom layer lists each database (or large table group) with its class, chosen by
  the owner: `owned` (accounts, orders, payments, anything that cannot be made again) or `rederivable` (a catalog,
  scraped or imported data that a documented pipeline rebuilds). For `rederivable` data the project keeps the schema,
  a manifest of its sources (source, collector version, last run) and proof that a rebuild works (a scheduled partial
  rebuild into a throwaway database, counts compared with the live one). Release dumps and release admission skip it;
  the host may keep it weekly instead of nightly. Scripts read the class from that list, not from a flag per run.
  When one database holds both, classify by table group in `@workflow/custom/data-classes.tsv`, one row per
  group: `database<TAB>schema.table glob<TAB>owned|rederivable<TAB>reason`; a check fails on any table no row
  matches, so a new table is classified when it is created. Until the rebuild proof exists, the whole database
  stays `owned`. The host keeps backing up whole databases; once a project's proof is in, it may leave the data of
  `rederivable` groups out of the nightly dump (`--exclude-table-data`) while keeping their schema. The host
  keeps that list as one reviewed file per database (`schema.table<TAB>reason`; a line without a reason stops the
  backup), filled from the project's own declaration (for example a command that prints the exclusion lines), and
  updates it only when the project sends a changed list. Observed: about 1 GB of journals nobody references left
  a 3 GB nightly catalogue dump.
- **Checking big backups.** Every night only integrity: each archive is readable (`pg_restore --list`, object count
  compared with the previous night) and the backup repository passes its own check of a data subset. The full
  restore drill runs on a rotation, one large database per night and each at least weekly, into a throwaway server of
  the same major version: its own container, no network, data directory on the large data disk, low CPU and I/O
  priority, a disk reservation with the build host's window tool, removed afterwards. Never into the live database
  container, never on the filesystem the builds use.
  The throwaway server gets the shared memory a restore needs (`--shm-size 1g` or more): Docker's default
  64 MB `/dev/shm` fails parallel index builds (`could not resize shared memory segment`, seen on HNSW vector
  indexes), so a sound archive reads as a failed drill. The drill keeps `pg_restore`'s error output in its log.
- **When a dump gets too big** (owned data over about 20 GB, or a nightly dump over about 30 minutes): move it to
  physical backups with WAL archiving (pgBackRest or WAL-G): incremental, point-in-time recovery and checksum
  verification; the drill restores from them. The host operator plans that change with the project.

## After the change

- Keep the release dump until acceptance and its reviewed recovery window close. At the next release review it
  against the owner-approved retention policy; retire only the authorized expired copy when no incident,
  rollback or legal/data custody requirement needs it. Record the disposition and any hold in the plan. Dumps
  hold personal data: same access as the database, no copies to laptops.
- Delete nothing of the host backup and no live volume as part of a release; trimming is the host operator's.
- A rollback that needs the data way back is run by the project's release procedure: stop writes, restore the release
  dump into the live database (or apply the reverse migration), start the previous image, run the post-cutover checks.
