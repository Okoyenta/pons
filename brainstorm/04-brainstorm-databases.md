# Brief 4: Databases and users

## Goal
Give every service its own database and its own login, so a leaked or faulty service can damage only
its own data and staging can never touch prod.

## What
- One database and one user per app per environment on the managed MySQL, plus one for Keycloak. Each
  user can reach its own database only.
- Adding a product is a short, reviewed change that can be re-run safely.
- Named read-only users, the only exceptions: one for metrics, and one each for prod and staging
  backups. None can read both prod and staging app data.
- A PostgreSQL database for AI data on `workers`, split into prod and staging, reachable only from the
  prod servers.
- Passwords generated once, stored encrypted, never shown in logs or on a command line.
- Alerts for database down, connections near the limit, and storage growth (the MySQL is fixed at
  50 GB and `workers` has a 50 GB disk).

**In scope:** everything above. Memory on `workers`: 1 GB for PostgreSQL.
**Out of scope:** backups (brief 5); tables and migrations, which belong to each app (fabrica); admin
password rotation (brief 13); the dashboard user (brief 12); Kill Bill's database (brief 15).
**Waiting on:** briefs 1 to 3.
**Open questions:**
- ~~Whether the AI PostgreSQL is needed now~~ Resolved 2026-12-14: yes, it stays in this brief.
- How a generated password gets into the encrypted file without passing through a laptop in plain
  text.
- Which products exist on day one. Databases are created only for those that do.

## Why
The managed MySQL is shared by everything we run. Without separate users, one staging bug could read
or delete customer data. Setting the boundaries before any app connects is easy; separating apps that
already share a login is not.

## Prompt for /specify
Give each of our services its own database and its own login on our managed database. Every app has a
separate database and user for prod and for staging, and the login service has its own. Each user can
reach only its own database. The only exceptions are named read-only users for metrics and for
backups, and none of them can read both prod and staging app data. AI data lives in a separate
database on our workers server, also split between prod and staging, reachable only from our production
servers. Adding a product is a small reviewed change. Passwords are generated, stored encrypted, and
never appear in logs. The database administrator login is used only for this setup work, never by an
app. Alerts cover a database being down, running short of connections, or running out of space. Done
means: each user can log in and use its own database, is refused on every other one, a staging user is
refused on prod data, a second run changes nothing, and the development server cannot connect at all.
The cost is zero.
