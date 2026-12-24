# Research: Backups and Restore Drill

Spec: [spec.md](spec.md). Each decision names the problem it solves (Constitution XI). Items marked **verify** need a
real run; they are listed at the end with the run that settles them.

## R1. Where the jobs run, and how they are started

**Decision**: systemd timers on `workers`, each starting a oneshot service that runs one script, `pons-backup`, written
by a new role `backups`. Four nightly timers (prod MySQL, staging MySQL, prod AI database, staging AI database) and one
monthly timer for the drill. Every timer has `Persistent=true`, so a night missed while `workers` was down runs once at
the next boot, not twice. All of them take one lock (`flock` on `/run/pons-backup.lock`): a job that finds it held waits
up to 2 hours, then fails, so two jobs never overlap (FR-007, FR-028).

**Times (UTC)**: prod MySQL 02:00, staging MySQL 02:30, prod AI database 02:45, staging AI database 03:00. All end
before `app`'s 04:00 and `workers`' 04:30 reboots (FR-007), and well before MySQL's Sunday 05:00 maintenance. The drill:
the 1st of each month at 10:00, in daylight, after `drift` (08:23), so that a failure is seen the same day; "last
night's" backups are then 7 to 8 hours old.

**Why**: the guide already says "from a systemd timer" on `workers`; MySQL is reachable from `app` and `workers` only,
never from CI (CLAUDE.md), so the jobs cannot run in GitHub. The owner chose the timer for the drill (spec,
Assumptions). spec 003's `pons-monitoring-size` timer is the same pattern.

**Alternatives**: a long-running scheduler container (rejected: memory all day for minutes of work); cron (rejected:
no `Persistent`, no per-unit memory cap, no unit state for the collector's `systemd` metrics).

## R2. Dump tools: one-off containers of pinned images

**Decision**: the dump and restore clients run as one-off containers (`docker run --rm --memory 256m`), from images
pinned by digest in `roles/backups/defaults/main.yml`:

- MySQL: `mysql:8.4` (the LTS), for `mysqldump` and `mysql`. The client works against the 8.4 and 9.x servers Oracle
  upgrades the managed MySQL to. **verify** (V1): its index digest holds `linux/arm64`, and a dump of the managed MySQL
  succeeds.
- PostgreSQL: the AI database server's own image, `databases_image` of spec 004 (PostgreSQL 18), for `pg_dump` and
  `psql`. Ubuntu 24.04's client is 16, and `pg_dump` refuses a newer server. No new image.
- Upload and download: `rclone/rclone` (**verify** V1: arm64), configured for R2 by environment variables from a
  root-only file (`--env-file`), never by arguments.

Compression is Ubuntu's `zstd` package on the host (main archive, covered by the daily security updates).

**Why**: images by digest are what the constitution asks of third-party software (II), `--memory` gives every container
its limit (VIII), and the clients match the servers' versions. Ubuntu's `mysql-client-8.0` is 8.0, past its end of life
upstream; Ubuntu's `rclone` is in `universe`, outside the security updates the server base relies on.

**Alternatives**: host packages for everything (rejected for the reasons above, and PostgreSQL 18's client would need
the PGDG apt repository); `docker exec` into the AI database container (rejected: its `pg_hba.conf` admits logins only
from the private and Docker networks, and the dump would share the database's 1 GB limit).

## R3. What a copy is, and how its rows are counted at the moment it was taken

**Decision**: every copy is a plain SQL dump, compressed with zstd, plus a small JSON manifest beside it:

- MySQL: `mysqldump --single-transaction --skip-extended-insert --no-tablespaces --set-gtid-purged=OFF --events
  --triggers --hex-blob --default-character-set=utf8mb4 <db>` (no `--databases`, so the dump holds no `CREATE DATABASE`
  or `USE` and can be restored under any name). With `--skip-extended-insert`, each row is one `INSERT` line.
- PostgreSQL: `pg_dump --format=plain --no-owner --no-privileges <db>`. Each row is one line of a `COPY` block.

The dump streams from the container through `pons-backup`, which counts rows per table as they pass (one line each, as
above) and records each table and view it sees created, then on to `zstd` and a file on `workers`. The counts therefore
come from the dump itself, which is one consistent moment of the database (FR-003, FR-019). The manifest also records
the compressed file's SHA-256 and size, the uncompressed size, the database's default collation (MySQL), the client and
server versions and the dump's duration.

**Why**: "a restored copy matches the original" needs a record of the original at the moment of the copy. MySQL cannot
share `mysqldump`'s snapshot with another session, and a count taken a second later may differ. Counting the dump's own
lines is exact for both engines, needs no second session, and is ~30 lines of tested Python.

**Costs**: one `INSERT` per row makes a MySQL dump larger before compression and its restore slower; zstd removes most
of the first, and the drill measures the second (SC-007). If a restore grows past the hour, the fallback is extended
inserts with a quote-aware tuple counter (same tests). **verify** (V3): drill time on the first prod drill.

**Alternatives**: `pg_dump -Fc` (the guide's), rejected because its rows cannot be counted without restoring, and the
same format for both engines keeps one counter and one restore path; `pg_export_snapshot` plus a counting session
(PostgreSQL only); MySQL Shell's dump utility (another tool, another image).

## R4. Names that are never used twice, and no overwrite

**Decision**: a copy is `<engine>/<database>/<UTC timestamp>.sql.zst`, its manifest `<engine>/<database>/<UTC
timestamp>.json`, with the timestamp to the second (`20261224T020003Z`) taken when the dump starts. Before uploading,
`pons-backup` lists the exact name: if it exists in the store, that copy fails. Uploads use `rclone copyto
--immutable`, which also refuses to replace an existing object. The prod store's 30-day lock refuses overwrite and delete
on the server side whatever the client does (terra spec 008: HTTP 409 `ObjectLockedByBucketPolicy`). A copy counts as
stored only when both objects are there and the uploaded file's size and hash match (rclone checks the MD5 of each part;
the manifest's SHA-256 is checked again on every download, R9).

**Why**: FR-005, US3. The lock is the real guarantee; the client checks make staging behave the same, where nothing
else would stop an overwrite.

## R5. Keeping prod's and staging's keys apart

**Decision**: the `backups` playbook runs per target, like `databases` (spec 004 R2):

- target `staging` (GitHub environment `staging`, no approval, from `main`): installs the two staging jobs, with the
  staging store key (`pons-r2-backup-staging`), the staging heartbeat addresses (`mysql_staging`, `postgres_staging`)
  and the staging backup logins' passwords, which only staging's age key opens.
- target `prod` (environment `prod`, owner's approval): the two prod jobs, the drill and the shared role code, with the
  prod store key, the prod and drill heartbeat addresses, and the prod backup and drill logins' passwords.

`shared` needs no run: `keycloak` is read by `backup_prod` (spec 004), whose password is prod's.

On `workers` each target's credentials live in their own folder, `/etc/pons/backups/<env>/`, root-only (0700 folder,
0600 files), and each job's configuration names only its own environment's folder. A prod job never opens the staging
folder and the other way round; a check in the repository proves that no job's configuration points across.

**Accepted limit**: both run as root, because they start containers, and root can read both folders. Separate system
users would not help: the `docker` group is root by another name. The boundary between environments is therefore the
key's own reach: the staging key is refused on the prod store (terra's token, proved in FR-015), and the prod key
cannot delete what it wrote (the lock). A root compromise of `workers` is outside what either environment can defend,
as it already is for the AI database (spec 004).

## R6. The heartbeat addresses

**Decision**: each target's run reads its own heartbeat secrets (terra's contract table) with the `pons` identity at
deploy time, through `scripts/read_secret.py` (`no_log`), and writes each address into its own file,
`/etc/pons/backups/<env>/heartbeat-<key>` (0600). `pons-backup` reads the file and calls the address with Python's
`urllib` from inside the process: the address never appears in an argument, an environment variable, a log line or the
process list (contract step 1). On success: one `GET <address>` after everything the job covers is stored, with 3 tries
10, 30 and 90 seconds apart. On failure: one `GET <address>/fail` (contract step 3, optional), then exit non-zero.

A missing address file stops the job before it dumps anything, except on uat (R14), which has none by design.

**Why**: contract steps 1 to 3. The staging run reads only `mysql_staging` and `postgres_staging`; the prod run reads
`mysql_prod`, `postgres_prod` and `restore_drill`. `settings_export` is read by nobody until brief 11 (spec FR-016).

## R7. The drill's login and scratch databases (FR-022)

**Decision**: spec 004's model (`scripts/databases_model.py`) gains two logins and their scratch databases, set up by
the `databases` workflow for target `prod`, as every other login:

- MySQL `drill_prod`: `ALL` on each scratch name, `<db>_drill` for every prod database and `keycloak`
  (`lumen_prod_drill`, `keycloak_drill`), and nothing else; connection cap 2. MySQL lets a login with `CREATE` and
  `DROP` on a database name create and drop that database, so the scratch databases do not exist between drills and the
  administrator is never needed (Constitution V).
- PostgreSQL `drill_prod`: `CREATEDB`, no other attribute; `pg_hba.conf` lets it connect only to `postgres` (to issue
  `CREATE DATABASE`) and to `ai_prod_drill`. It owns what it creates and reads nothing else.

Their passwords are made by the `passwords` workflow and stored in `secrets/prod/{mysql,postgres}/drill_prod.sops.yaml`.
The repository checks refuse a listed login without its password file, and `passwords` runs only from `main`, so the
logins cannot enter the model before their files exist. They wait behind a switch, `drill_logins: false` in
`environments/backups.yml`; `passwords` with its new `drill_logins` input sets it to `true` and adds the two files in
one pull request, as `--add` does for a product and its passwords (found while building PR 1). `drill` is added to the reserved product names. The daily
comparison counts a scratch name as known, so a leftover is reported by its own alert (R11), not as an unknown
database.

**Accepted**: `CREATEDB` lets `drill_prod` create a database of any name on the AI server. It can connect to none but its
two, and the alert on a leftover scratch database covers its own; recorded in the plan's Constitution Check.

**Why**: the brief's open question "who creates the scratch databases". The constitution keeps the MySQL administrator
for `databases.yml` and the rotation playbook (V), and the AI server's superuser for the setup on `workers` (spec 004
FR-015). Fixed, always-present scratch databases would hold a copy of prod data between drills, or need emptying rather
than removing.

## R8. The drill, step by step

**Decision**: `pons-backup drill`:

1. Writes `pons_restore_drill_scratch_since_seconds` (now) to its metrics file, and drops any `*_drill` database a
   stopped drill left (FR-024).
2. For each prod database and `keycloak`: finds its newest copy in the prod store, younger than 26 hours, or fails for
   that database (US4 scenario 6).
3. Checks room: the uncompressed sizes from the manifests, twice over, against MySQL's free space (50 GiB less the
   stored size the collector already reads, asked of Prometheus on `127.0.0.1:9090`) and against `workers`' free disk.
   Without an answer from Prometheus it stops: it never restores blind (FR-025).
4. Downloads each copy to `/var/lib/pons-backup/work/` (0700), checks its SHA-256 against the manifest, creates the
   scratch database (MySQL: with the manifest's collation; PostgreSQL: `REVOKE CONNECT ... FROM PUBLIC` at once), and
   restores into it as `drill_prod` with `ON_ERROR_STOP`/`--abort` behaviour. A MySQL dump's `DEFINER=` clauses are
   removed as the stream passes, since `drill_prod` may not act as another login. **verify** (V4).
5. Checks: the scratch database's tables are the manifest's tables, and `SELECT count(*) FROM ONLY <table>` (PostgreSQL)
   or `SELECT COUNT(*)` (MySQL) equals each manifest count (FR-020).
6. Drops every scratch database and the downloaded files, whatever the result, then clears the scratch metric.
7. Reports to `restore_drill` only if every database passed and every scratch database is gone (FR-023), and writes
   per-database results to its metrics file and the journal (names, sizes, counts, durations only).

**Why**: US4, FR-021 to FR-025. pgvector's `vector` extension is marked trusted, so the scratch database's owner may
create it during the restore. **verify** (V5).

## R9. Restoring for real, and switching an app to the restored copy

**Decision**: `playbooks/restore.yml`, started by a `restore` workflow with three inputs: the target (`prod`,
`staging`, `shared`), the copy (`<engine>/<db>/<timestamp>` or `latest`) and the database to restore into. It runs
`pons-backup restore` on `workers`, which refuses unless:

- the copy comes from the target's own store (a prod or `keycloak` copy only into a prod-side database, a staging copy
  only into a staging one: FR-018);
- the database is either that copy's scratch database (as `drill_prod`; kept for inspection until the next drill, and
  the leftover alert reminds) or a database of the repository's model for that target that **holds no table** (as its
  own login, whose password the target's age key opens).

"No table" is what makes a restore never go over a live database (FR-017). A lost database is made again, empty, by the
`databases` workflow (it is in the model), then filled by `restore`. A damaged database is replaced: the owner adds it to
a new file, `environments/replaced.yml` (`lumen_prod: 2`), and the model then names that environment's database
`lumen_prod_2`, with the same login, the same backups and the same drill. `databases` creates the new, empty database
and moves the login's rights to it; `restore` fills it; the damaged one keeps its data, loses every login's rights, and
is reported as unknown until the owner agrees to drop it, after a fresh dump (Constitution VII).

**Consequence for briefs 7 and 11**: apps and Keycloak must take their database's name from the model, not write
`lumen_prod`; brief 7's connection settings and brief 11's Keycloak settings read it. No fabrica change: the name comes
through the environment file pons writes.

**Why**: US5, FR-017, FR-018. A switch "by a reviewed change" needs the new name to be in the repository; one optional
number per database is the smallest form of that.

**Alternatives**: a fixed `<db>_restored` database per environment (rejected: one replacement only, and the drill's
scratch names are already the pattern for temporary copies); restoring into a database the administrator creates by hand
(rejected: a step outside a reviewed playbook).

## R10. What the jobs tell monitoring

**Decision**: `pons-backup` writes one file per job into the textfile folder the collector already reads
(`/var/lib/pons/metrics/backup-<job>.prom`, spec 003), atomically (temporary file, then `mv`):

- `pons_backup_last_run_timestamp_seconds{job}`, `pons_backup_last_success_timestamp_seconds{job}`,
  `pons_backup_last_result{job}` (1 or 0), `pons_backup_duration_seconds{job}`, `pons_backup_stored_bytes{job}`;
- per database: `pons_backup_database_ok{job,database}` (1 or 0);
- after each upload, the store's total from `rclone size`: `pons_backup_store_bytes{store}`;
- the drill: `pons_restore_drill_scratch_since_seconds` (0 when none).

Labels are bounded by the model: `job` (5), `database` (product list), `store` (2). The journal of each unit reaches
Loki through the collector's existing `systemd` journal source.

**Why**: FR-011, FR-026, Constitution IX. A local alert is faster than the outside check for a failure and covers what
the outside check cannot (size, a leftover scratch database).

## R11. Alert rules

**Decision**: `roles/monitoring/files/rules/backups.yml`, each with severity, summary and runbook entry, each tested
with `promtool test rules` in `rule-tests/backups.test.yml`:

| Rule | When | Severity |
|---|---|---|
| `BackupFailed` | `pons_backup_last_result == 0` (any job, drill included) | critical |
| `BackupLate` | a nightly job's last success older than 26 h; the drill's older than 32 days | warning |
| `RestoreDrillScratchLeft` | `pons_restore_drill_scratch_since_seconds > 0` for more than 24 h | warning |
| `BackupStoreLarge` | the two stores together above 7 GiB (terra warns at 8 GB) | warning |
| `BackupGrewSharply` | a job's stored bytes more than twice its 7-day average, and above 50 MB | warning |

The five timers join `monitoring_expected_units` on `workers`, so a stopped timer fires spec 003's existing unit alert.
The databases dashboard gains a "Backups" row: last success per job, its size, the stores' totals, the last drill.

## R12. Storage within the free allowance (FR-026)

**Estimate**: today's databases are almost empty (no app writes yet; `keycloak` waits for brief 11). Compressed copies
are a few kilobytes each. Steady state: `30 × (prod copies per night) + 7 × (staging copies per night)`. For the free
10 GB with terra's 8 GB warning and our 7 GiB alert, a night's prod copies must stay under about 230 MB compressed.
SQL dumps of this kind compress about 5 to 10 times with zstd, so prod databases of roughly 1 to 2 GB in total fit. The
monthly drill downloads, which R2 does not charge for. Operations: about 40 writes and lists a night, far below the free
1 million a month. **Cost: 0 USD.** If the alert fires, terra's runbook `r2-usage` applies: back up less, not more often.

## R13. Memory

**Decision**: each service has `MemoryMax=256M` (the host side: `pons-backup` and `zstd -6`), each one-off container
`--memory 256m`; the lock keeps one job at a time. Peak about 0.5 GB for minutes at night, from the share of `workers`
the memory budget leaves for worker containers (none run yet). The drill's PostgreSQL restore runs inside the AI
database server's existing 1 GB limit. The budget gains a row; **verify** (V6) after the first week from the units'
memory metrics.

## R14. uat

**Decision**: `scripts/uat-test.sh` gains a backups step: uat's AI database (spec 004, throwaway logins) is backed up by
the PostgreSQL jobs into a local folder (`rclone`'s `local` back end, `/var/lib/pons-backup/uat-store/`), with no
heartbeat file, then the drill restores from it into `ai_prod_drill` with a uat-only drill login, and the "one lost
database" procedure is followed end to end (SC-011). A second run reports no change. uat holds no store key and no
heartbeat address (Constitution IV). The MySQL half cannot run on uat (no MySQL); it is first exercised by the prod
run after a preview, with the owner's approval.

`roles/backups/` and `playbooks/backups.yml` join `scripts/server-level-paths.txt`.

## R15. Proving the stores' rules (FR-015, SC-003, SC-004)

**Decision**: `playbooks/backups-proof.yml`, started by the `backups` workflow's `proof` input for target `prod`, runs on
`workers`:

1. uploads a small proof object `proof/<timestamp>.txt` to the prod store with the prod key (it lives out its 30 days);
2. tries to overwrite it and to delete it with the prod key: both must be refused (409);
3. with the staging key: list, read (the proof object) and write (`proof/staging-<timestamp>.txt`) on the prod store:
   all three must be refused.

The proof never touches a real backup, so a broken lock could cost a proof file only. It prints a table of case and
result. This is the only file in the repository allowed to call a deleting command, and only against its own proof
object; `tests/test_backups_no_delete.py` holds every other file to "no `delete`, `deletefile`, `purge`, `move`,
`sync` or `rmdirs`" (FR-014).

## R16. Drills of the alerts (SC-005, SC-006)

**Decision**: two inputs of the `backups` workflow, both on staging's jobs (staging data, lowest risk):

- `drill: skip-postgres-staging` disables that timer until a run with `drill: none` enables it again (spec 004's
  `postgres-down` pattern). After 30 hours without a report, Better Stack alerts; `BackupLate` fires first, at 26 hours.
- `start: postgres-staging-failure` runs that job once with `--rehearse-failure`, which fails it after the dump and
  before any upload: `BackupFailed` mails within minutes, the outside service records `/fail`, nothing is stored.

A multi-database failure (SC-006) is shown on uat, where a listed database is made missing on purpose.

## Verify list

| # | What | Settled by |
|---|---|---|
| V1 | `mysql:8.4` and `rclone/rclone` index digests hold `linux/arm64` | PR 2, image inspection |
| V2 | `mysqldump` 8.4 dumps the managed MySQL with `backup_prod`'s rights (`--no-tablespaces`, `--set-gtid-purged=OFF`, `--events`) | first prod run |
| V3 | A restore of `--skip-extended-insert` dumps fits the drill's hour | first prod drill |
| V4 | Removing `DEFINER=` lets `drill_prod` restore views, triggers and events | uat for PostgreSQL; first prod drill for MySQL |
| V4a | `drill_prod` can restore an AI database copy: settled 2026-12-24 by reading pgvector's `vector.control` (0.8.1, 0.8.7): not `trusted`, so only a superuser creates it. The databases role installs it in `template1`; scratch databases inherit it, and a copy's `COMMENT ON EXTENSION` line is dropped on the way in | uat |
| V5 | `CREATE EXTENSION vector` succeeds as the scratch database's owner | uat |
| V6 | Each job's peak memory under 256 MB, host and container | first week's metrics |
| V7 | `pons_backup_*` reaches Prometheus through the textfile collector | first prod run |
| V8 | The staging key is refused on the prod store; the prod key cannot overwrite or delete | `backups-proof`, prod |
