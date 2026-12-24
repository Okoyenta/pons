# Brief 5: Backups and restore drill

## Goal
Be able to get any database back after a mistake, a bad release or a lost server, and prove it every
month instead of hoping.

## What
- Every prod and staging database copied nightly to its environment's backup store, compressed, under
  a unique timestamped name.
- Login (and later billing) data goes to the prod store, even though staging uses those services too.
- Weekly copies of Grafana's settings.
- Each job reports success to its own outside heartbeat, so a job that stops is noticed. There are six:
  MySQL and PostgreSQL for each environment, the weekly settings export, and the monthly drill.
- A job that covers several databases reports only when all of them were copied and uploaded. The one
  settings heartbeat covers Grafana's settings and, after brief 11, the login settings too.
- A restore into a new database, never over a live one.
- A monthly drill, also startable by hand: restore last night's prod copies into scratch databases on
  the prod side, check them, then remove them. Prod data never goes into staging.
- Written recovery steps: one lost database, a lost `workers` server, a lost MySQL.

**In scope:** everything above. pons never deletes backups; expiry is terra's rule (30 days prod,
7 days staging).
**Out of scope:** media files, which terra's bucket versioning covers; copies of the backups with a
second provider.
**Waiting on:** briefs 3 and 4 only. The heartbeats are live and paused (terra spec 013); the contract is
terra's `docs/pons/backup-heartbeats.md`. As each job first reports, terra switches its check on.
**Open questions:**
- How the monthly drill starts by itself. Since 2026-12-16 the `prod` environment waits for the owner's
  approval. Either the owner approves it each month, or it runs on a timer on `workers` like the
  backups.
- **Who creates the scratch databases?** The constitution limits the database admin login to the setup
  and rotation playbooks, so the drill cannot use it. Setting up fixed scratch databases and a
  drill-only user in advance looks simplest.
- What proves a restore is good, beyond matching row counts.
- How much data loss is acceptable. Nightly copies mean up to 24 hours.

## Why
The free MySQL has no Oracle backups beyond one day, so these copies are the real safety net. The prod
store locks each object for 30 days, so even a leaked key cannot erase them. The usual failure is a
job that stopped months ago, which the heartbeats and the drill exist to catch.

## Prompt for /specify
Back up every prod and staging database each night, and prove every month that the backups can be
restored. Each backup is compressed and stored outside our servers, in separate prod and staging
stores, under a unique name that is never reused, because prod backups are locked for 30 days. Login
data counts as prod data. Every job reports success to an outside service that alerts the owner when a
report is missing. A restore always goes into a new database, never over a live one. Once a month, and
whenever the owner asks, last night's prod backups are restored into scratch databases on the
production side, checked, and removed. Prod data never enters a staging database. We never delete
backups ourselves; they expire on their own. Written steps cover losing one database, the workers
server, or the whole managed database. Done means: a night's backups appear in the right stores, a
restored copy matches the original, an attempt to overwrite a prod backup is refused, the staging
credential cannot reach the prod store, and a skipped job raises an alert. A job that
covers several databases reports success only when every one of them was stored. The outside checks
already exist; the contract is terra's `docs/pons/backup-heartbeats.md`. Storage must stay within the
free allowance.
