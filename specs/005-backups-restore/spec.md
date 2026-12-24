# Feature Specification: Backups and Restore Drill — every database copied off the servers each night, and proved restorable every month

**Feature Branch**: `005-backups-restore`

**Created**: 2026-12-23

**Status**: Draft

**Input**: User description: "Back up every prod and staging database each night, and prove every month that the backups
can be restored. Each backup is compressed and stored outside our servers, in separate prod and staging stores, under a
unique name that is never reused, because prod backups are locked for 30 days. Login data counts as prod data. Every job
reports success to an outside service that alerts the owner when a report is missing. A restore always goes into a new
database, never over a live one. Once a month, and whenever the owner asks, last night's prod backups are restored into
scratch databases on the production side, checked, and removed. Prod data never enters a staging database. We never
delete backups ourselves; they expire on their own. Written steps cover losing one database, the workers server, or the
whole managed database. Done means: a night's backups appear in the right stores, a restored copy matches the original,
an attempt to overwrite a prod backup is refused, the staging credential cannot reach the prod store, and a skipped job
raises an alert. A job that covers several databases reports success only when every one of them was stored. The outside
checks already exist; the contract is terra's `docs/pons/backup-heartbeats.md`. Storage must stay within the free
allowance."

## Scope & Impact *(required by the constitution)*

| Item | Value |
|---|---|
| Environments affected | `prod` (prod app databases, the login service's database, the prod AI database) and `staging` (staging app databases, the staging AI database). `shared` only in that the login service's database is backed up as prod data. `uat` to rehearse the jobs with throwaway data and no store (FR-030). `dev` is not touched. |
| Servers affected | `workers` only: the backup jobs and the restore drill run there, and the drill's scratch copy of the AI database lives in the AI database server there. The managed MySQL (terra's) gains scratch databases and a drill-only login, made by the existing database setup. `app`: no change. |
| Services added or changed | Added: four nightly dump jobs, the monthly restore drill, the restore procedure, and their alert rules, dashboard panel and runbook entries. Changed: the database setup (spec 004) gains the drill's scratch databases and drill-only login; monitoring gains the jobs' results. |
| Memory impact | `workers`: none permanent. Each job runs for minutes at night under a hard memory cap (target 256 MB), taken from the share left for worker containers, and never two at once. The drill's scratch AI database is restored inside the AI database server's existing 1 GB limit. `app`: none. Measured after the first week. |
| Monthly cost | 0 USD. Backups go to terra's R2 buckets within Cloudflare's free tier (10 GB stored); terra warns at 8 GB. Nightly uploads and the monthly download stay far below the free operation counts, and R2 charges nothing for downloads. |
| uat run required | Yes: the jobs add scheduled services and tools on `workers`. uat runs them against its own throwaway AI database, with a local folder in place of a store, because uat may hold no prod or staging credential (Constitution IV). The MySQL part and the real stores are first exercised on prod, after a preview. |
| Linked changes | None needed in terra: the buckets `ai-backups-prod` (30-day lock and expiry) and `ai-backups-staging` (7-day expiry), their keys `pons-r2-backup-prod` and `pons-r2-backup-staging`, the endpoint output `r2_endpoint` and the six paused heartbeats (terra spec 013) exist. terra's owner is told as each job first reports, so its check can be switched on (contract step 5). fabrica: none. |
| Needs the owner | Approving the uat run and each production run, naming what will change. Approving the deliberate tests in the success criteria (overwrite attempt, staging key against the prod store, a skipped job). Telling terra's owner when each heartbeat first reports. |

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Every database is copied off the servers each night (Priority: P1)

Each night, every prod and staging database is copied, compressed, and stored in its environment's backup store, outside
our servers, under a name that has never been used. The login service's database goes to the prod store.

**Why this priority**: The managed MySQL keeps no backups of its own beyond one day, and the AI database lives on the
disk of one server. Without these copies, one mistake, bad release or lost server loses data for good.

**Independent Test**: The morning after the jobs are set up, list both stores. Each prod database and the login service's
database has one new copy in the prod store; each staging database has one in the staging store; nothing of one
environment is in the other's store. Each copy opens and decompresses.

**Acceptance Scenarios**:

1. **Given** the databases listed in the repository, **When** the night's jobs have run, **Then** every prod database
   and the login service's database has a new compressed copy in the prod store, and every staging database has one in
   the staging store.
2. **Given** any copy, **When** its name is read, **Then** it says which engine and database it holds and when it was
   taken (UTC), and no other copy has ever had that name.
3. **Given** a copy of a prod database, **When** the stores are listed, **Then** it is never in the staging store, and no
   copy of a staging database is in the prod store.
4. **Given** a product added to the repository's list (spec 004), **When** the next night's jobs run, **Then** its two
   databases are copied without any other change.
5. **Given** a copy is being taken, **When** apps write to the database at the same time, **Then** the copy is
   consistent as of one moment, and the apps are not blocked.

---

### User Story 2 - A job that stops is noticed (Priority: P1)

Each job reports to its own outside check only when everything it covers was copied and stored. When a report is
missing, the outside service alerts the owner, even if our servers or our monitoring are down.

**Why this priority**: The usual way backups fail is a job that quietly stopped months ago. An outside check is the only
thing that notices when the server itself is gone.

**Independent Test**: With the owner's approval, skip one night's run of one job. The outside service alerts the owner
within the check's grace. Break one database in a multi-database job (on uat, with throwaway data); that job reports
nothing even though the other databases were stored.

**Acceptance Scenarios**:

1. **Given** a job that covers several databases, **When** every one of them was copied and stored, **Then** it reports
   success once.
2. **Given** a job that covers several databases, **When** any one of them failed to copy or to store, **Then** it
   reports no success, still stores the others, and records which one failed.
3. **Given** a job that did not run at all, **When** its grace has passed (30 hours for nightly jobs, 33 days for the
   drill), **Then** the owner is alerted by the outside service.
4. **Given** a job that failed, **When** it ends, **Then** it may tell the outside service of the failure, and the
   owner is also alerted by our own monitoring, naming the job and its runbook entry.
5. **Given** a job's report address, **When** anything about the job is logged or shown, **Then** the address never
   appears, because anyone holding it could fake a success.

---

### User Story 3 - Prod backups cannot be overwritten or reached by staging (Priority: P1)

A prod backup cannot be overwritten or deleted while it is locked, not even with the key that wrote it, and the staging
key cannot read, list or write the prod store at all.

**Why this priority**: A backup that a leaked key or a bug can erase is no backup. Staging runs on the same servers as
prod, so its key must not be a way into prod data (Constitution IV).

**Independent Test**: With the owner's approval, try to write a file under the name of an existing prod backup with the
prod key, and try to delete it: both are refused and the backup is unchanged. With the staging key, try to list, read
and write the prod store: all are refused.

**Acceptance Scenarios**:

1. **Given** an existing prod backup, **When** anything tries to store a file under its name, **Then** it is refused and
   the backup is unchanged.
2. **Given** an existing prod backup younger than 30 days, **When** anything tries to delete it, **Then** it is refused.
3. **Given** the staging store key, **When** it is used against the prod store, **Then** listing, reading and writing
   are all refused.
4. **Given** a job about to store a copy, **When** the name it would use already exists in either store, **Then** it
   does not overwrite it: it stops that copy and reports no success.
5. **Given** anything in this repository, **When** it is read, **Then** nothing deletes or replaces a backup; expiry is
   the stores' own rule (30 days prod, 7 days staging).

---

### User Story 4 - Every month, last night's prod backups are proved restorable (Priority: P2)

Once a month, and whenever the owner asks, last night's prod backups are restored into scratch databases on the
production side, checked against what was backed up, and removed. The drill then reports to its own outside check.

**Why this priority**: A backup nobody has restored is a hope (Constitution VII). It ranks below the backups themselves
because there is nothing to restore until they run.

**Independent Test**: Start the drill by hand. Every prod database and the login service's database from last night is
restored into a scratch database, every check passes, the scratch databases are gone afterwards, the live databases are
untouched, and the drill's outside check receives its report.

**Acceptance Scenarios**:

1. **Given** last night's prod backups, **When** the drill runs, **Then** each is restored into a new scratch database on
   the production side, never into a live database and never into a staging one.
2. **Given** a restored scratch database, **When** it is checked, **Then** it has the same tables, and the same number of
   rows in each, as the original had at the moment it was copied.
3. **Given** every check passed, **When** the drill ends, **Then** the scratch databases are removed and the drill reports
   success; **given** any check failed, **Then** it reports no success, names what differed, and still removes the
   scratch databases.
4. **Given** the drill, **When** it runs, **Then** it uses a login that can work only in scratch databases, never the
   database administrator's and never an app's, and no staging login has rights on the scratch databases.
5. **Given** the owner wants a drill now, **When** they start it, **Then** it runs the same way as the monthly one.
6. **Given** a backup of last night is missing, **When** the drill runs, **Then** it fails, names the missing database,
   and reports no success.

---

### User Story 5 - The owner can get a database back by following written steps (Priority: P2)

The runbook says, step by step, how to get back one lost database, everything on a lost `workers` server, and every
database after the managed MySQL is lost. Every restore goes into a new database; the app is then pointed at it by a
reviewed change.

**Why this priority**: In a real loss the owner is under pressure and alone. The steps must exist before they are needed,
and the drill keeps them honest.

**Independent Test**: Follow the "one lost database" steps on uat with throwaway data, end to end, and confirm the result
matches. Review the other two procedures against the drill and the server setup; every command they name exists.

**Acceptance Scenarios**:

1. **Given** one database lost or damaged, **When** the owner follows the steps, **Then** a chosen backup is restored
   into a new database, checked, and the app is switched to it by a reviewed change; the damaged database is kept until
   the owner agrees to drop it.
2. **Given** `workers` lost, **When** the owner follows the steps, **Then** a new server from terra is set up by the
   existing workflows and the AI databases are restored from the store; the steps state what is lost (at most a day of
   AI data, and monitoring history).
3. **Given** the managed MySQL lost, **When** the owner follows the steps, **Then** after terra provides a new one, the
   database setup recreates databases and logins, and every database, the login service's included, is restored from
   its latest backup.
4. **Given** any restore, **When** it runs, **Then** prod backups go only into prod-side databases, and nothing is
   restored over a live database.

---

### Edge Cases

- **`workers` is down or rebooting at the nightly time**: the job runs once when the server is back, not twice, and not
  overlapping its daily reboot at 04:00 or 04:30 UTC; if it cannot finish, the night is missed and the outside check
  alerts after its grace.
- **The managed MySQL is in its Sunday maintenance window (05:00 UTC)**: the nightly jobs finish well before it.
- **Two runs in the same second**, or a retried run: the second gets a different name or is refused; nothing is
  overwritten.
- **An upload stops half-way**: no partial copy is counted as stored; the job reports no success; the next run uses a new
  name.
- **The store is near the free allowance**: terra's weekly check warns at 8 GB; this work states the expected size and
  alerts the owner when a night's copies grow far beyond the usual size. If storage grows, back up less, not more often.
- **The outside service is down when a job succeeds**: the job retries a few times; the backup is still stored; a missed
  report causes an alert the runbook explains.
- **A report address or a store key was rotated by terra** (runbook `backup-silent`): the next production run re-reads it,
  and the next job's report is confirmed.
- **A database is listed but missing on the server**: that job fails as a whole and names it; the others still store.
- **A drill stopped half-way left scratch databases behind**: the next drill removes them before it starts, and a
  scratch database older than a day raises an alert, so prod data does not linger.
- **Restoring would fill the managed MySQL or the disk of `workers`**: the drill checks free space first and stops with a
  clear message if it would not fit.
- **The login service's database is empty** (Keycloak arrives with brief 11): it is copied and restored all the same.
- **A copy would show personal data in a log or job summary**: jobs log names, sizes, counts and durations only.

## Requirements *(mandatory)*

### Functional Requirements

**Nightly copies**

- **FR-001**: Every database listed in the repository with prod or staging data MUST be copied each night: each prod app
  database, the login service's database `keycloak` and the prod AI database to the prod store; each staging app
  database and the staging AI database to the staging store.
- **FR-002**: The set of databases MUST come from the same lists the database setup uses (spec 004), so adding a product
  adds its backups with no other change. The repository checks MUST refuse a database with prod or staging data that no
  job covers.
- **FR-003**: Each copy MUST be consistent as of one moment and MUST NOT block the apps writing to the database.
- **FR-004**: Each copy MUST be compressed before it leaves the server.
- **FR-005**: Each copy MUST be stored under `<engine>/<database>/<UTC timestamp>` with its file type, a name never used
  before. A job MUST NOT overwrite an existing name in either store; if the name exists, that copy fails.
- **FR-006**: Jobs MUST read through the read-only backup logins of spec 004 (`backup_prod`, `backup_staging`), each
  only for its own environment.
- **FR-007**: There MUST be four nightly jobs, matching the outside checks: prod MySQL, staging MySQL, prod AI database,
  staging AI database. They MUST run one at a time and finish before the servers' daily reboots.

**Reporting**

- **FR-008**: A job MUST report success to its own outside check only after every database it covers was copied and
  stored in full. Otherwise it MUST report no success, still store the databases that worked, and record which failed.
- **FR-009**: A failed job MAY tell the outside service of the failure; the alert that is guaranteed is the silence.
- **FR-010**: Each report address MUST be read from the vault at deploy time by the production identity, and each job
  MUST receive only its own. An address MUST NOT appear in the repository, a log, a job summary, a preview or a command
  line visible in the process list.
- **FR-011**: Each job's outcome, time of last success, duration and stored size MUST reach our monitoring. Alert rules
  MUST cover a failed job and a job whose last success is older than its cadence plus grace, each with its severity and
  runbook entry, and each tested on sample data in the repository checks.
- **FR-012**: The runbook MUST say how to tell terra's owner that a job first reported, so its check can be switched on.

**Stores and keys**

- **FR-013**: The prod store key and the staging store key MUST be read from the vault at deploy time and kept on
  `workers` readable only by the jobs. The staging jobs MUST NOT hold the prod key, and the prod jobs MUST NOT hold the
  staging key.
- **FR-014**: Nothing in this repository MAY delete, replace or shorten the life of a backup. Expiry is terra's rule.
- **FR-015**: It MUST be proved, not assumed, that the staging key is refused on the prod store, and that the prod key
  cannot overwrite or delete a locked prod backup.

**Settings**

- **FR-016**: No settings export is built here. Grafana keeps nothing of its own: its database lives in memory and is
  rebuilt from the repository at every start (spec 003, research.md). The settings check (`settings_export`) stays
  paused until brief 11 adds the login service's realm export, which reports to it.

**Restore**

- **FR-017**: A restore MUST always go into a new database, never over a live one. The database it restores into MUST
  be created through the reviewed database setup, or be one of the drill's scratch databases.
- **FR-018**: A prod backup MUST be restored only into prod-side databases. The restore MUST refuse a staging database
  as the target of a prod backup.
- **FR-019**: Each copy MUST carry, from the same moment it was taken, a summary of its tables and their row counts, so
  that a restore can be checked against the original.
- **FR-020**: A restored database MUST count as good only when every table of the summary is present with the same row
  count, and the copy's own integrity check passed when it was downloaded.

**Restore drill**

- **FR-021**: Once a month, and whenever the owner starts it, the drill MUST restore last night's prod backups (every
  prod database and the login service's) into scratch databases on the production side, check them (FR-020), and then
  remove them. The monthly drill MUST start from a timer on `workers`, like the backups, without waiting for anyone. The
  owner MUST be able to start the same drill at any time from a workflow in the `prod` environment, which waits for
  their approval.
- **FR-022**: The drill MUST use a drill-only login with rights on the scratch databases only. The scratch databases and
  this login MUST be set up by the database setup in advance; the drill MUST NOT use the administrator's or any app's
  login. No staging login MAY have rights on a scratch database.
- **FR-023**: The drill MUST report to its outside check only after every restore was checked and the scratch databases
  were removed. A failed drill MUST still remove them and MUST name what failed.
- **FR-024**: The drill MUST start by removing any scratch databases a stopped drill left behind, and a scratch database
  that exists for more than a day MUST raise an alert.
- **FR-025**: The drill MUST check that the restores fit the free space of the managed MySQL and of `workers` before
  restoring, and stop with a clear message if not.

**Storage allowance**

- **FR-026**: The plan MUST estimate the stores' total size (30 nightly prod copies, 7 nightly staging copies), and it MUST stay below terra's 8 GB warning. Each night's stored size MUST be visible in monitoring, and an
  unusual growth MUST alert the owner.

**Running**

- **FR-027**: The jobs, the drill and their keys MUST be set up by a reviewed production run from `main`, with the
  owner's approval after a preview, in the `workers` run queue. A second run on an unchanged repository MUST report no
  changes.
- **FR-028**: Each job MUST run under a hard memory cap, MUST NOT run alongside another job, and MUST log only names,
  sizes, counts and durations: no data, no password, no address, no key.
- **FR-029**: The daily comparison MUST report a job, schedule or key file on `workers` that differs from the repository.
- **FR-030**: The jobs MUST pass a uat run before merge, against uat's throwaway AI database, with a local folder in
  place of a store and no prod or staging credential.

**Documents**

- **FR-031**: `docs/runbook.md` MUST have an entry for each new alert and step-by-step procedures for: restoring one
  database; recovering after `workers` is lost; recovering after the managed MySQL is lost; running the drill by hand; a
  silent heartbeat after a rotation; and the store nearing the free allowance.
- **FR-032**: The memory budget, `README.md` and `CLAUDE.md` MUST match the finished state.

### Key Entities

- **Backup**: one compressed copy of one database at one moment, in one environment's store, with a unique name and a
  summary of its tables and row counts.
- **Store**: an environment's backup bucket (terra's): prod locked 30 days and kept 30, staging kept 7.
- **Backup job**: a scheduled job covering a set of databases of one engine and environment, with one outside check.
- **Outside check (heartbeat)**: a check at Better Stack that alerts when its job has not reported within its grace.
- **Scratch database**: a prod-side database that exists only during a drill, holding a restored copy.
- **Drill-only login**: a login with rights on scratch databases only.
- **Recovery procedure**: written runbook steps for one of the three losses.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: The morning after a night's run, 100% of listed prod databases and the login service's database have a new
  copy in the prod store, 100% of staging databases have one in the staging store, and 0 copies are in the wrong store.
- **SC-002**: A drill restores 100% of last night's prod backups and finds the same tables and row counts as each
  original had when copied.
- **SC-003**: An attempt to store over an existing prod backup, and to delete one, is refused; the backup is unchanged.
- **SC-004**: The staging key is refused when listing, reading and writing the prod store: 3 of 3 attempts refused.
- **SC-005**: A deliberately skipped nightly job raises the owner's alert from the outside service within 30 hours of its
  last report; a deliberately failed job is alerted by our own monitoring within 1 hour.
- **SC-006**: A multi-database job with one failing database (on uat, throwaway data) reports no success.
- **SC-007**: Every night's jobs finish before 04:00 UTC, and a drill finishes within 1 hour.
- **SC-008**: After every drill, 0 scratch databases remain, and the live databases are unchanged.
- **SC-009**: A search of every run log, job summary and preview of this work, and of the repository, finds no report
  address, store key or password.
- **SC-010**: The stores' total stays below 8 GB, measured a month after the jobs start, and the monthly cost stays at
  0 USD.
- **SC-011**: The "one lost database" procedure, followed on uat with throwaway data, ends with a restored database
  that passes the same checks as the drill.
- **SC-012**: A second production run on an unchanged repository reports 0 changes.

## Assumptions

The owner answered two questions on 2026-12-23:

- **How the drill starts**: a monthly timer on `workers`, plus an on-demand workflow in `prod` that waits for the
  owner's approval (FR-021). The 33-day outside check catches a timer that stops.
- **Encryption**: no extra encryption by pons (below).

Others:

- **Acceptable data loss**: up to a day, since copies are nightly. Copying more often needs new outside checks (a terra
  change) and more storage; not now.
- **What proves a restore**: the same tables and row counts as the original at the moment it was copied, plus the copy's
  integrity check. Comparing content row by row is not required; brief 11 may add a check that Keycloak starts on a
  restored copy.
- **Scratch databases** are made in advance by the database setup, with a drill-only login, because the constitution
  keeps the administrator login for the setup and rotation only (V). Their names end in `_drill` (for example
  `lumen_prod_drill`).
- **Encryption**: backups are protected by the stores' own encryption, by encrypted transport, and by keys scoped to one
  environment. pons adds no encryption of its own to each copy.
- **Times**: the MySQL jobs at about 02:00 (prod) and 02:30 UTC (staging) as the build guide says, the AI database jobs
  after them, all before the 04:00 UTC reboots. Exact times are a planning matter within the checks' grace.
- **Settings export**: none for now. Spec 003 made Grafana keep nothing of its own, so there is nothing to export;
  the settings check waits for brief 11's realm export. This corrects brief 5, written before spec 003.
- **Recovery switch**: an app is pointed at a restored database by a reviewed change to its connection settings, not by
  renaming databases.
- **Kill Bill's database** (brief 12) joins the prod MySQL job when it exists, through the same lists.

### Dependencies

- Briefs 1 to 4: access, the server base, monitoring with mail alerts, and the databases with their read-only backup
  logins (spec 004).
- terra spec 013: six paused heartbeats and their addresses in the prod vault (`docs/pons/backup-heartbeats.md`).
- terra's R2 buckets, their lock and expiry rules, their keys in the prod vault, and the output `r2_endpoint`.

### Out of scope

- Media files (terra's bucket versioning covers them); copies of backups with a second provider.
- Any settings export, Keycloak's realm exports included (brief 11); Kill Bill's database (brief 12), beyond joining the
  same jobs when it exists.
- Copying more often than nightly; point-in-time recovery.
- Deleting or pruning backups.
