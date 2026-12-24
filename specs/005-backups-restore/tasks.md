---
description: "Tasks for Backups and Restore Drill"
---

# Tasks: Backups and Restore Drill

**Input**: Design documents from `/specs/005-backups-restore/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/jobs.md](contracts/jobs.md), [contracts/workflows.md](contracts/workflows.md),
[contracts/alerts.md](contracts/alerts.md), [quickstart.md](quickstart.md)

**Tests**: included. The plan asks for them (row counting, names, restore rules, output safety, the model additions,
the no-delete rule, alert rules, queues), because a backup that silently counts wrong, crosses environments or leaks an
address fails without anyone noticing.

**Organization**: one phase per user story, inside the four pull requests of plan.md "Delivery". PR 1 and PR 2 are
Phase 2; PR 3 is Phases 3 to 7; Phase 8 ships and proves it; PR 4 is Phase 9. Checkpoints mark each.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, nothing unfinished it depends on)
- **[Story]**: the user story it serves (spec.md)
- **(owner)**: only the owner can do it, or it needs the owner's approval first, each time
- "Step N" is the numbered step in quickstart.md. Results go in `docs/proofs/0005-backups.md`
- "Data-model `X.y`" cites the entity and field in data-model.md that holds the canonical rule
- No task decrypts a SOPS file or reads a vault value on a laptop; only workflow runs do (Constitution, Agent Working
  Agreements)

---

## Phase 1: Setup

**Purpose**: images and paths every later phase needs

- [X] T001 [P] Resolve the index digests of `mysql:8.4` and of the current `rclone/rclone` release, confirm each lists `linux/arm64` (research.md V1), and record both, with the tag as a comment, as `backups_images` in `roles/backups/defaults/main.yml` (with PR 3's branch, its first user)
- [X] T002 [P] Add `roles/backups/` and `playbooks/backups.yml` to `scripts/server-level-paths.txt` (research.md R14), on PR 3's branch

---

## Phase 2: Foundational

**Purpose**: the drill's logins and passwords, and the model every job is built from. Nothing in PR 3 can run without them.

### PR 1: the drill's logins, scratch names, replacement numbers, backup jobs in the model

- [X] T003 [P] Write tests first in `tests/test_backups_model.py`: every prod, shared and staging database of the model is in exactly one dump job (data-model `Backup job.Databases`); `keycloak` is in `mysql-prod` and uses the prod folder; no job's credentials folder belongs to another environment (data-model `Files on workers`, `/etc/pons/backups/<job>.json`); `drill_prod` exists on both engines with the rights and caps of data-model `Login and database additions`; scratch names are `<db>_drill`, and no staging login has a right or `pg_hba` line on one; `drill` is a reserved product name
- [X] T004 [P] Write tests first for `environments/replaced.yml` in `tests/test_backups_model.py`: a listed database is named `<database>_<n>` with its login, backup job and scratch name following; an unknown key, a non-integer, a number below 2 and a name above 64 characters are refused (data-model `Replacement number.Key`, `Replacement number.Value`, `Replacement number.Checks`); a number lower than `main`'s copy is refused by `scripts/checks.sh` (compare with `git show origin/main:environments/replaced.yml`)
- [X] T005 Create `environments/replaced.yml` with `replaced: {}` and the comment of data-model `Replacement number`
- [X] T006 Extend `scripts/databases_model.py`: read `environments/replaced.yml`; add `drill` to `RESERVED`; add `drill_prod` on MySQL (kind `drill`, `ALL` on each prod and `keycloak` scratch name, cap 2) and on PostgreSQL (kind `drill`, `databases: [postgres, ai_prod_drill]`, cap 2, attribute `CREATEDB`); add a `scratch` list per engine; add a `backups.jobs` list per data-model `Backup job` (job, engine, environment, databases, store, heartbeat key, timer); keep `MYSQL_CAPS`/`POSTGRES_CAPS` within the limit check of `roles/databases/tasks/mysql.yml`
- [X] T007 Add `replaced.yml`'s checks (T004) and the "every database in one job" check (T003) to the model's fault function and call it from `scripts/checks.sh`
- [X] T008 [P] Give logins of kind `drill` their `CREATEDB` attribute (`role_attr_flags`) and nothing else in `roles/databases/tasks/postgres.yml`; confirm `roles/databases/templates/pg_hba.conf.j2` renders the two `drill_prod` lines from the model with no template change (extend `tests/test_databases_model.py` to assert the rendered lines)
- [X] T009 [P] Treat the model's scratch names as known in `roles/databases/tasks/report.yml` (MySQL and PostgreSQL), so a leftover is the alert's to report, not `drift`'s; and treat a database replaced through `replaced.yml` as "kept, no longer listed" (spec 004 FR-020 wording)
- [X] T010 [P] Expect the two `drill_prod` password files in `scripts/check_secrets.py` (they come from the model's `file` fields), and extend `tests/test_check_secrets.py`
- [X] T011 Run `scripts/checks.sh`, open PR 1 titled "Give the restore drill its own logins, able to make and remove scratch databases only", with its rollback path (plan.md); merge after review

### PR 2: the drill's passwords

- [X] T012 (owner) Run `passwords` from `main` with `drill_logins: true`; open its pull request, which switches on `drill_logins` in `environments/backups.yml` and adds `secrets/prod/mysql/drill_prod.sops.yaml` and `secrets/prod/postgres/drill_prod.sops.yaml` only (quickstart Step 3.1); review and merge it
- [X] T013 (owner) Run `databases` for prod from `main` after reading the preview (two logins, two `pg_hba.conf` lines); run it again and confirm 0 changes (Step 3.2)

**Checkpoint**: `drill_prod` exists on both engines and can log in; the model lists every job; `drift` still reports no difference.

---

## Phase 3: User Story 1 - Every database is copied off the servers each night (Priority: P1) 🎯 MVP

**Goal**: four nightly jobs store a compressed, uniquely named copy and manifest of every database in its own store.

**Independent Test**: the morning after, each prod database and `keycloak` has a new pair in the prod store, each
staging database in the staging store, none in the wrong one (Step 5, SC-001).

### Tests for User Story 1

- [X] T014 [P] [US1] Write `tests/test_pons_backup.py` row-counting tests on sample dumps in `tests/data/backups/`: MySQL `--skip-extended-insert` (empty table, strings holding `INSERT INTO` and escaped newlines, a view) and PostgreSQL plain (empty table, partitioned table counted per leaf, a value holding `\.` inside a line, a view), checking data-model `Manifest.tables` and `Manifest.views`
- [X] T015 [P] [US1] Write tests in `tests/test_pons_backup.py` for names and manifests: data-model `Backup (object pair).Copy` and `.Manifest` from a fixed clock; every field of data-model `Manifest` present, and no value beyond names and counts; SHA-256 and sizes from a sample file
- [X] T016 [P] [US1] Write tests in `tests/test_backups_playbook.py`: `playbooks/backups.yml` imports `playbooks/expected-servers.yml` first; refuses a target outside `prod`, `staging`, `uat`; every task writing a credential is `no_log: true` and mode `0600`; units have `MemoryMax=256M` and timers `Persistent=true` with the data-model `Backup job.Timer (UTC)` times

### Implementation for User Story 1

- [X] T017 [US1] Write `roles/backups/files/pons-backup` (Python 3.12, standard library only) with importable pure functions: the two streaming row counters (research.md R3), object names (research.md R4), the manifest (data-model `Manifest`), the job configuration reader (data-model `Files on workers`, `<job>.json`), the lock with a 2-hour wait, and exit codes of contracts/jobs.md "Exit codes"
- [X] T018 [US1] Add `pons-backup dump <job>` to `roles/backups/files/pons-backup`: per database, `docker run --rm --memory 256m` of the job's client image with the option file or `PGPASSFILE` mounted (contracts/jobs.md "Containers it starts"), the dump flags of research.md R3, stream through the counter into `zstd -6` in `/var/lib/pons-backup/work/`; then upload copy and manifest with `rclone copyto --immutable` after checking the name does not exist (research.md R4); a database that fails does not stop the others; work folder emptied at the end
- [X] T019 [US1] Filter every client error through "error code and first line" and log one line per step with names, sizes, counts and seconds only (contracts/jobs.md "What it prints"), in `roles/backups/files/pons-backup`; add tests in `tests/test_pons_backup.py` that no output line holds a sample password, key or address
- [X] T020 [P] [US1] Write `roles/backups/defaults/main.yml` (folders, times, memory, images from T001) and the templates in `roles/backups/templates/`: `job.json.j2` (data-model `Files on workers`, `<job>.json`; no secret), `pons-backup.service.j2`, `pons-backup.timer.j2`, `store.env.j2`, `mysql.cnf.j2`, `postgres.pgpass.j2`
- [X] T021 [US1] Write `roles/backups/tasks/` (`main.yml`, `packages.yml` for `zstd`, `images.yml` pulling by digest, `credentials.yml` with every task `no_log: true`, `jobs.yml`, `timers.yml`) so a target installs only its own jobs and its own `/etc/pons/backups/<env>/` folder (research.md R5); in check mode compare presence, owner and mode of credential files without reading a secret (data-model `Files on workers`)
- [X] T022 [US1] Write `playbooks/backups.yml`: expected servers first; refuse other targets; build the jobs from `scripts/databases_model.py`; read `pons-r2-backup-<target>` with `scripts/read_secret.py` (`no_log`); read the target's backup passwords from `secrets/<target>/{mysql,postgres}/backup_<target>.sops.yaml` (and prod's `drill_prod` ones); run role `backups` on `role_workers` (and `role_uat` for target `uat`, with a local store and no key: research.md R14)
- [X] T023 [US1] Write `.github/workflows/backups.yml` jobs `preview` (environment `staging`, `--check --diff`, summary via `scripts/run_report.py`) and `apply` (environment = target) with the inputs of contracts/workflows.md, queue `servers-prod`; make `tests/test_workflow_queues.py` pass
- [X] T024 [P] [US1] Write `roles/backups/README.md`: what each file on `workers` is, its mode and writer (data-model `Files on workers`), the timers, and how a target's run differs

**Checkpoint**: on uat (Phase 8), a PostgreSQL job stores a copy and manifest; a second run reports 0 changes.

---

## Phase 4: User Story 2 - A job that stops is noticed (Priority: P1)

**Goal**: each job reports to its own heartbeat only when everything it covers is stored, and monitoring alerts on a
failure, a late job and an unusual size.

**Independent Test**: one database of two missing on uat → exit 1, nothing reported (SC-006); `start:
postgres-staging-failure` → `BackupFailed` within 1 hour; a skipped night → `BackupLate` at 26 h and Better Stack by
30 h (Step 8, SC-005).

### Tests for User Story 2

- [X] T025 [P] [US2] Write tests in `tests/test_pons_backup.py`: with a fake heartbeat server, success sends one `GET` only when every database is stored; one failed database sends only `/fail` and exits 1; three tries 10, 30, 90 s apart (time mocked); a missing address file on `prod`/`staging` exits 2 before any dump, on uat logs "no heartbeat on uat" (contracts/jobs.md "Heartbeat calls"); `--rehearse-failure` fails before any upload
- [X] T026 [P] [US2] Write `roles/monitoring/files/rule-tests/backups.test.yml`: each rule of contracts/alerts.md fires and stays silent on sample series, including `BackupLate` for the drill at 32 days and `BackupGrewSharply` below 50 MB staying silent

### Implementation for User Story 2

- [X] T027 [US2] Add the heartbeat calls (research.md R6: address read from `<env>/heartbeat-<key>` inside the process with `urllib`, never logged) and `--rehearse-failure` to `roles/backups/files/pons-backup`
- [X] T028 [US2] Write the metrics of contracts/alerts.md "Metrics" to `/var/lib/pons/metrics/backup-<job>.prom` atomically, and the store total from `rclone size` after each upload, in `roles/backups/files/pons-backup`; labels limited to `job`, `database`, `store`
- [X] T029 [US2] Read the target's heartbeat secrets in `playbooks/backups.yml` (staging: `mysql_staging`, `postgres_staging`; prod: `mysql_prod`, `postgres_prod`, `restore_drill`; never `settings_export`) and write each to its own `0600` file with `no_log: true` in `roles/backups/tasks/credentials.yml`
- [X] T030 [P] [US2] Write `roles/monitoring/files/rules/backups.yml` with the five rules, severities and runbook names of contracts/alerts.md "Rules"
- [X] T031 [P] [US2] Add the five `pons-backup-*.timer` units to `monitoring_expected_units` in `inventory/group_vars/role_workers.yml`
- [X] T032 [P] [US2] Add the "Backups" row of contracts/alerts.md "Dashboard" to `roles/monitoring/files/dashboards/databases.json`; extend `tests/test_dashboards.py` if it lists metric names
- [X] T033 [US2] Add the `start` job (start one service on `workers`, wait, show its journal lines) and the `drill: skip-postgres-staging` / `none` input (disable or enable that timer: research.md R16, spec 004's `postgres-down` pattern) to `.github/workflows/backups.yml` and `roles/backups/tasks/drill-skip.yml`, with the refusals of contracts/workflows.md
- [X] T034 [P] [US2] Write runbook entries `backup-failed`, `backup-late`, `backup-silent`, `backup-first-report`, `backup-store-large`, `backup-grew` in `docs/runbook.md` (contracts/alerts.md "Runbook entries")

**Checkpoint**: rule tests pass; a failed job on uat sends nothing.

---

## Phase 5: User Story 3 - Prod backups cannot be overwritten or reached by staging (Priority: P1)

**Goal**: no repository file deletes or replaces a backup; the stores' rules are proved.

**Independent Test**: `proof: true` gives the five refusals of quickstart Step 6 (SC-003, SC-004).

### Tests for User Story 3

- [X] T035 [P] [US3] Write `tests/test_backups_no_delete.py`: no file in the repository but `playbooks/backups-proof.yml` contains an rclone or S3 `delete`, `deletefile`, `purge`, `move`, `moveto`, `sync`, `rmdir` or `rmdirs`, and that file only against `proof/` names (research.md R15, FR-014)
- [X] T036 [P] [US3] Write tests in `tests/test_pons_backup.py`: an existing name in the store fails that copy with exit 3 and stores nothing; upload always uses `--immutable` (research.md R4)

### Implementation for User Story 3

- [X] T037 [US3] Write `playbooks/backups-proof.yml` (research.md R15): upload `proof/<timestamp>.txt` with the prod key, try overwrite and delete with it, then list, read and write the prod store with the staging key; print `PROOF | case | expected | result` lines; fail if any case was allowed
- [X] T038 [US3] Add the `proof` job (environment `prod`, refused for staging) to `.github/workflows/backups.yml`, writing the table to the summary
- [X] T039 [P] [US3] Extend `scripts/search_values.py` and the `databases` workflow's `search` job in `.github/workflows/databases.yml` so the store keys and heartbeat addresses are searched with the passwords, counts only (SC-009)

**Checkpoint**: the no-delete test passes; the proof playbook passes `--syntax-check`.

---

## Phase 6: User Story 4 - Every month, last night's prod backups are proved restorable (Priority: P2)

**Goal**: the monthly timer (and the owner's `start: restore-drill`) restores, checks, removes and reports.

**Independent Test**: on uat, `ai_prod` restored into `ai_prod_drill`, counts equal, nothing left after; on prod, Step 7
(SC-002, SC-008).

### Tests for User Story 4

- [X] T040 [P] [US4] Write tests in `tests/test_pons_backup.py` for the drill with fakes: leftovers dropped first; a copy older than 26 h fails that database; no answer from Prometheus stops before any restore; a SHA-256 mismatch fails; a count mismatch fails and names the table; scratch databases dropped whatever the result; `restore_drill` reported only when all passed and none is left; `pons_restore_drill_scratch_since_seconds` set and cleared; `DEFINER=` removed from a MySQL stream

### Implementation for User Story 4

- [X] T041 [US4] Add `pons-backup drill` to `roles/backups/files/pons-backup`, steps 1 to 7 of research.md R8, using the `[drill]` option group and `drill_prod`'s pgpass line; scratch names from the job configuration (data-model `Login and database additions`, scratch names); MySQL scratch created with data-model `Manifest.collation`; PostgreSQL scratch with `REVOKE CONNECT ... FROM PUBLIC`; checks against data-model `Manifest.tables` and `Manifest.sha256`
- [X] T042 [US4] Add the `restore-drill` service and monthly timer (the 1st, 10:00 UTC) to `roles/backups/tasks/timers.yml`, installed by target `prod` only; add `start: restore-drill` to the `start` job of `.github/workflows/backups.yml` (prod only)
- [X] T043 [P] [US4] Write runbook entries `restore-drill-by-hand` and `restore-scratch-left` in `docs/runbook.md`

**Checkpoint**: drill tests pass; on uat the drill leaves no scratch database.

---

## Phase 7: User Story 5 - The owner can get a database back by following written steps (Priority: P2)

**Goal**: a `restore` workflow that only restores into a scratch or empty database of the right side, and three
written recovery procedures.

**Independent Test**: on uat, the "one lost database" procedure end to end (SC-011); the other procedures name only
workflows and inputs that exist.

### Tests for User Story 5

- [X] T044 [P] [US5] Write tests in `tests/test_pons_backup.py` for contracts/jobs.md "Restore rules": prod or `keycloak` copy into a staging database refused; staging copy into a prod one refused; a model database holding a table or a view refused; an unknown database refused; its own scratch name accepted; an empty model database accepted (and one named through data-model `Replacement number.Effect`)

### Implementation for User Story 5

- [X] T045 [US5] Add `pons-backup restore` and `pons-backup list` to `roles/backups/files/pons-backup` (contracts/jobs.md "Commands", "Restore rules"), reusing the drill's download, check and restore steps, and keeping the scratch database after an inspection restore
- [X] T046 [US5] Write `playbooks/restore.yml`: expected servers first; target `prod`, `staging` or `shared`; read only the `into` database's own password from `secrets/<target>/`, write it to a run folder on `workers` (`0600`, `no_log`), run `pons-backup restore`, remove the folder in an `always` block; in check mode, run `pons-backup list` and the rule check only
- [X] T047 [US5] Write `.github/workflows/restore.yml` with the inputs and jobs of contracts/workflows.md "restore workflow", queue `servers-prod`
- [X] T048 [P] [US5] Write runbook entries `backup-restore-lost`, `backup-restore-damaged`, `backup-recover-workers`, `backup-recover-mysql` in `docs/runbook.md` (contracts/alerts.md "Runbook entries"), each naming only workflows, inputs and files that exist, and what is lost
- [X] T049 [US5] Extend `scripts/uat-test.sh` (research.md R14): `backups` with target uat twice; one listed database made missing (SC-006); the drill; the "one lost database" procedure on `ai_staging`

**Checkpoint**: PR 3 is complete.

- [ ] T050 Run `scripts/checks.sh` and `ansible-lint`; open PR 3 titled "Back up every database to R2 each night, and restore last night's prod copies every month", with its rollback path (plan.md)

---

## Phase 8: Ship and prove

**Purpose**: quickstart Steps 2 and 4 to 10, each with the owner's approval where marked.

- [ ] T051 (owner) Create uat with terra; run `scripts/uat-test.sh` from PR 3's branch (Step 2); link the run in the PR; settle V4 (PostgreSQL) and V5 in research.md; merge
- [ ] T052 (owner) Run `backups` target staging, then target prod after reading the preview; run each again and confirm 0 changes (Step 4, SC-012)
- [ ] T053 (owner) Run `monitoring` from `main` after reading the preview (rules, dashboard row, expected timers)
- [ ] T054 Check the first night (Step 5): both stores' contents, last successes before 04:00, V2 and V7; record in `docs/proofs/0005-backups.md`
- [ ] T055 (owner) Tell terra's owner that `mysql_prod`, `mysql_staging`, `postgres_prod`, `postgres_staging` reported (runbook `backup-first-report`)
- [ ] T056 (owner) Run `backups` target prod with `proof: true` (Step 6, V8); record the table
- [ ] T057 (owner) Run `backups` target prod with `start: restore-drill` (Step 7); record per-database results and the time (V3, V4 for MySQL); tell terra's owner that `restore_drill` reported
- [ ] T058 (owner) Run `backups` target staging with `start: postgres-staging-failure`, then (with its check switched on) `drill: skip-postgres-staging` and later `drill: none` (Step 8); record when each alert arrived
- [ ] T059 (owner) Run `databases` for prod and staging with `search_logs: true` (Step 9); record the counts

**Checkpoint**: every success criterion but SC-010 is proved.

---

## Phase 9: Polish (PR 4)

- [ ] T060 [P] Add `playbooks/backups.yml` with `scope=all` for production's servers to `scripts/compare.sh` and extend `tests/test_compare.py` (FR-029)
- [ ] T061 [P] Update the memory budget (a backup jobs row), the "Backups" section (plain SQL, manifests, no Grafana export, the drill in `pons-backup`) and the build order in `pons Infrastructure Repository Build Guide.md`
- [ ] T062 [P] Update `README.md` and the "Current state" of `CLAUDE.md` (brief 5 built; `backups` and `restore` workflows; the drill timer)
- [ ] T063 Finish `docs/proofs/0005-backups.md` with every step's result and the verify list's outcomes; open PR 4 titled "Compare the backup jobs with the repository daily, and record their proofs"
- [ ] T064 (owner) A month after the jobs start: record the stores' totals (SC-010), the first timer-started drill and each unit's peak memory (V6) in `docs/proofs/0005-backups.md`, and correct the memory budget if needed (Step 10)

---

## Dependencies & Execution Order

- Phase 1 → Phase 2 (PR 1 → `passwords` → PR 2 → `databases` prod) → Phases 3 to 7 on one branch (PR 3) → Phase 8 →
  Phase 9.
- US1 (Phase 3) comes first in PR 3: US2's reporting, US3's refusals, US4's drill and US5's restore all extend
  `pons-backup` and `backups.yml` from it.
- US2 and US3 can be built in parallel after T018; US4 needs T018 and T028; US5 needs T041.
- Inside each story: tests first, then `pons-backup`, then role and playbook, then workflow, then runbook.

## Parallel Examples

- Phase 2: T003, T004, T008, T009, T010 together (different files).
- US1: T014, T015, T016 together; T020 and T024 alongside T017.
- US2: T025, T026, T030, T031, T032, T034 together.
- US3: T035, T036, T039 together.
- US4/US5: T040, T043, T044, T048 together once T018 is done.

## Implementation Strategy

MVP is US1 plus US2's heartbeat (T027, T029): nightly copies that someone notices when they stop. US3's proof and
no-delete test come before the first prod run. Everything ships in PR 3 because the jobs, their alerts and their
recovery steps are reviewed together. The drill and the restore are tested on uat before merge and proved on prod right
after.

## Phase 10: Convergence

- [X] T065 Strip quoted values from every client error line `pons-backup` logs (`first_line` in `roles/backups/files/pons-backup`: a MySQL `Duplicate entry '<value>'` or a PostgreSQL `Key (<column>)=(<value>)` must print without the value), since the `backups` workflow's `start` job and the `restore` workflow copy these lines into public run logs; add tests in `tests/test_pons_backup.py` per FR-028 (contradicts)
- [X] T066 Make every nightly job end before `workers`' 04:30 UTC reboot: a lock wait of 2 hours plus `TimeoutStartSec=4h` lets a 03:00 job run past it; bound the wait and the run (e.g. no start after 04:00, a run cap that ends by 04:20) in `roles/backups/files/pons-backup` and `roles/backups/templates/pons-backup.service.j2`, and test it per FR-007 and SC-007 (partial)

## Phase 11: Convergence

- [X] T067 Say in `docs/runbook.md` what to do when a `restore` stops partway (exit 1, including a run stopped at the reboot deadline): the database now holds tables, so another restore into it is refused; follow `backup-restore-damaged` from step 2 (a new name through `environments/replaced.yml`, then restore into it), and do not start a restore or a `start` run in the 25 minutes before the server's reboot (exit 3 "too close to the reboot") per FR-031 (partial)
- [X] T068 Test in `tests/test_pons_backup.py` that a drill stopped at the reboot deadline still removes every scratch database, reports failure and names what was left unchecked per FR-023 (partial)
