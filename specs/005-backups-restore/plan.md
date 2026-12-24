# Implementation Plan: Backups and Restore Drill

**Branch**: `005-backups-restore` | **Date**: 2026-12-23 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/005-backups-restore/spec.md`

## Summary

A new role `backups` puts one script, `pons-backup`, on `workers`, with five systemd timers. Four nightly jobs (MySQL and
the AI database, for prod and for staging) dump each database through spec 004's read-only backup logins. Each dump is
plain SQL, compressed with zstd. The row counts per table come from the dump's own lines, which gives the exact state
at the moment of the copy. Each copy is uploaded to its environment's R2 store under a new
`<engine>/<db>/<UTC timestamp>` name, with a manifest beside it. A job reports to its own Better Stack heartbeat only
when every database it covers is stored.

On the 1st of each month a timer runs the drill. It restores last night's prod copies into `<db>_drill` scratch
databases, using `drill_prod` logins that can create and drop those databases only. It compares tables and row counts
with the manifests, removes the scratch databases and reports. The owner can start the same drill from the `backups`
workflow.

A `restore` workflow puts a chosen copy into a scratch database, or into an empty database of the model, never over
one holding data. A damaged database is replaced through a new `environments/replaced.yml`. Five alert rules, a
dashboard row and eleven runbook entries cover failures, lateness, leftovers, size and the three recovery procedures.

The planning found one correction to the spec. Grafana keeps no state (spec 003), so no settings export is built, and the
`settings_export` check waits for brief 11.

## Technical Context

**Language/Version**: Ansible (ansible-core as pinned in `requirements.txt`); Python 3.12 on `workers` (Ubuntu 24.04's,
standard library only) for `pons-backup`, tested under the repository's Python 3.13; Bash for CI scripts; Prometheus
rule YAML; Grafana dashboard JSON

**Primary Dependencies**: images by digest, arm64: `mysql:8.4` (clients), `rclone/rclone` (R2), and spec 004's
`pgvector/pgvector` PostgreSQL 18 image (clients); Ubuntu's `zstd`; systemd timers; collections already pinned
(`community.docker`, `community.mysql`, `community.postgresql`, `community.sops`)

**Storage**: R2 `ai-backups-prod` (30-day lock and expiry) and `ai-backups-staging` (7-day expiry), terra's; a work
folder on `workers`' disk while a job runs

**Testing**: `unittest` for `pons-backup` (counting, names, manifest, restore rules, failure paths, output safety), the
model additions, the no-delete rule and the workflow queues; `promtool test rules`; uat run for the PostgreSQL jobs, the
drill and the "lost database" procedure; proofs on prod ([quickstart.md](quickstart.md))

**Target Platform**: Ubuntu 24.04 aarch64 (`workers`, uat); GitHub-hosted `ubuntu-24.04` runners

**Project Type**: infrastructure configuration

**Performance Goals**: every nightly job done before 04:00 UTC; a drill within 1 hour; `BackupFailed` mail within
1 hour; a second run reports 0 changes

**Constraints**: R2 below 7 GiB (terra warns at 8 GB, free 10 GB); 256 MB per job (host) and per container, one job at
a time; public logs: no address, key or password anywhere; MySQL reachable only from `workers`/`app`; 0 USD

**Scale/Scope**: 5 databases today (`lumen_prod`, `lumen_staging`, `keycloak`, `ai_prod`, `ai_staging`), growing with
the product list; 5 timers; 2 new logins; 2 password files; 5 alert rules; 3 workflows touched or added

No open clarification: the spec's questions were answered on 2026-12-23, and [research.md](research.md) settles the
rest. Eight points need a real run (research.md, verify list).

## Constitution Check

*GATE: passed before Phase 0 and again after Phase 1. Two items recorded in Complexity Tracking; no amendment needed.*

| # | Gate | Result |
|---|---|---|
| 1 | Everything in the repository; idempotent (I) | Pass. Script, units, timers, job files and credential files written by the role; images pulled by digest; a second run changes nothing. `drift` compares `backups.yml` daily (PR 3). Nothing done by hand: proofs and drills are workflow inputs |
| 2 | Images by digest (II) | Pass. Two new third-party images, pinned by index digest and checked for arm64 (V1); the PostgreSQL one reuses spec 004's. No app image |
| 3 | Deploy path, health checks, uat (III) | Pass. `backups` workflow: preview in `staging`, apply in the target's environment from `main`, queue `servers-prod`. No long-running container is added; each job's health is its result metric and its heartbeat. uat run before merge (research.md R14), since `roles/backups/` is added to the server-level paths |
| 4 | Staging and prod apart (IV) | Pass. Separate stores, keys, heartbeat addresses, backup logins and runs; staging's run holds no prod key or password. A prod copy can be restored only to the prod side; scratch databases are prod-side, and no staging login reaches them. The staging key is proved refused on the prod store (R15). Both run as root on `workers`: accepted limit recorded in R5 |
| 5 | Secrets; least privilege (V) | Pass. Keys and addresses from the vault at run time, `no_log`, files 0600 root; addresses read by the process, never on a command line. Backups read through spec 004's read-only logins. `drill_prod` has rights on scratch databases only (MySQL), and on the AI server `CREATEDB` plus `pg_hba` lines for two databases (Complexity Tracking). The MySQL administrator is not used |
| 6 | Nothing public; `cloudflared` untouched (VI) | Pass. Nothing listens; jobs only connect out (MySQL's private address, the AI database on the Docker network, R2 and Better Stack over HTTPS) |
| 7 | Data durability (VII) | Pass. This is the principle's implementation: nightly, unique names, heartbeats, monthly drill into scratch databases, never over a live database, no deletes (tested). Replacing a damaged database keeps the old one until the owner agrees, after a fresh dump |
| 8 | Memory and cost (VIII) | Pass. `MemoryMax=256M` per job and `--memory 256m` per container, one job at a time; peak ~0.5 GB for minutes at night from `workers`' worker share; the budget gains a row. R2 within the free tier: 0 USD (R12) |
| 9 | Observability (IX) | Pass. Textfile metrics with bounded labels; journals to Loki; five rules with severity, runbook and `promtool` tests; timers in the expected units; a dashboard row; runbook entries for every rule and procedure |
| 10 | Nothing that is terra's (X) | Pass. Stores, locks, expiry, keys and heartbeats exist (terra specs 008, 013). The only terra action is switching on each check after its first report (contract step 5), not a change in terra's code. No fabrica change; briefs 7 and 11 must take database names from the model (R9) |
| 11 | Smallest solution (XI) | Pass. One role, one script, no scheduler container, no new database tool beyond the clients, no settings export (nothing to export). Each choice names its problem in research.md |

## Project Structure

### Documentation (this feature)

```text
specs/005-backups-restore/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── jobs.md            # pons-backup: commands, exit codes, restore rules, configuration, output
│   ├── workflows.md       # backups, restore; playbooks; secret handling
│   └── alerts.md          # metrics, rules, dashboard, runbook entries
├── checklists/requirements.md
└── tasks.md               # from /speckit-tasks
```

### Source (repository root)

```text
.github/workflows/
├── backups.yml                        # new: preview, apply, start, proof per target
├── restore.yml                        # new: preview, apply
└── (drift.yml unchanged; compare.sh covers backups)
environments/replaced.yml              # new: replaced: {}
playbooks/
├── backups.yml                        # new
├── backups-proof.yml                  # new
├── restore.yml                        # new
└── databases.yml                      # reads environments/replaced.yml through the model
roles/backups/                         # new, with README
├── defaults/main.yml                  # image digests, times, memory, folders
├── files/pons-backup                  # the script (contracts/jobs.md)
├── tasks/                             # main, packages (zstd), images, credentials (no_log), jobs, timers, drill-skip
└── templates/                         # job .json, unit and timer files, store.env, mysql.cnf, pgpass
roles/databases/
├── tasks/postgres.yml                 # + CREATEDB for logins of kind drill; pg_hba lines come from the model
└── tasks/report.yml                   # scratch names are known, not unknown
roles/monitoring/
├── files/rules/backups.yml            # new, and rule-tests/backups.test.yml
└── files/dashboards/databases.json    # + Backups row
inventory/group_vars/role_workers.yml  # + the five timers in monitoring_expected_units
secrets/prod/{mysql,postgres}/drill_prod.sops.yaml   # new, made by the passwords run
scripts/
├── databases_model.py                 # + drill_prod logins, scratch names, replaced.yml, `drill` reserved, backup jobs
├── check_secrets.py                   # + the drill files expected
├── compare.sh                         # + backups.yml for production's servers (PR 3)
├── uat-test.sh                        # + backups, drill, lost-database steps
├── search_values.py                   # + store keys and heartbeat addresses among the values searched
└── server-level-paths.txt             # + roles/backups/, playbooks/backups.yml
tests/                                 # + test_pons_backup, test_backups_model, test_backups_no_delete,
                                       #   test_backups_playbook; queue and alert tests cover the new files
docs/
├── runbook.md                         # contracts/alerts.md entries
└── proofs/0005-backups.md             # new (PR 3)
```

**Structure Decision**: the guide names a `backups/` role and playbooks `backups.yml`, `restore.yml` and
`restore-drill.yml`. This plan keeps the first two and folds the drill into `pons-backup drill`, started by its timer or
by `backups` `start: restore-drill`, because the owner chose a timer on `workers` and one script serves dumps, drills and
restores alike. The job list lives in `scripts/databases_model.py`, so the databases and their backups cannot disagree.
The guide's `pg_dump -Fc`, its weekly Grafana export and its `restore-drill.yml` are corrected in PR 3.

## Delivery

| PR | Content | Needs first |
|---|---|---|
| 1 | Model: `drill_prod` logins (both engines) behind `drill_logins: false` in `environments/backups.yml`, the `passwords` workflow's `drill_logins` input, scratch names, `environments/replaced.yml`, `drill` reserved, backup jobs per database; the databases report knows scratch names; `check_secrets.py`; tests. Title: "Give the restore drill its own logins, able to make and remove scratch databases only" | nothing |
| | `passwords` run with `drill_logins: true` → PR 2 | PR 1 merged |
| 2 | Made by `passwords`: `drill_logins: true` and the two `drill_prod` password files. Title: "Add the restore drill's passwords" | the owner opens it (O1) |
| | `databases` for prod (approval), twice | PR 2 merged (O2) |
| 3 | Role `backups`, `pons-backup`, playbooks `backups`, `backups-proof`, `restore`; workflows `backups`, `restore`; `uat-test.sh`; `server-level-paths.txt`; `search_values.py`; rules, tests, dashboard row, expected timers; runbook entries. Title: "Back up every database to R2 each night, and restore last night's prod copies every month" | uat run (O3) |
| | `backups` staging, then prod (approval); `monitoring` (approval); first night; tell terra's owner per heartbeat; `proof`; drill; alert drills; log search | PR 3 merged (O2, O4) |
| 4 | `compare.sh` covers `backups.yml`; `docs/proofs/0005-backups.md`; memory budget, guide, README, `CLAUDE.md`. Title: "Compare the backup jobs with the repository daily, and record their proofs" | the runs and proofs |

`drift` waits for PR 4: before the first `backups` run, every file would be a difference.

**Owner steps**: O1 open and review the `passwords` pull request. O2 approve each production run, named (`databases`
prod; `backups` prod; `monitoring`; `restore` if ever used). O3 start the uat run. O4 approve the proof (writes two proof
objects to the prod store, locked 30 days), the drill, the failure rehearsal and the skip drill, and tell terra's owner
when each heartbeat first reports.

**Rollback**: revert the PR and run its workflow again. The role writes the previous script, units and job files, so
the timers go on running the last good version. Stopping the backups altogether is never a rollback (Constitution
VII); one job can be held with the skip drill while it is fixed. No rollback deletes a backup: copies expire by terra's
rules. Reverting PR 1 leaves the drill logins in place (spec 004 never drops a login), and the report lists them.

## Complexity Tracking

| Item | Why needed | Simpler alternative rejected because |
|---|---|---|
| `drill_prod` on the AI database server holds `CREATEDB`, a right beyond "its own database" (Constitution V) | The drill must create and remove `ai_prod_drill` without the server's superuser, which spec 004 keeps for the setup (FR-015) | A permanent `ai_prod_drill`, emptied between drills, would keep a copy of prod data between drills or need its own cleanup; the superuser on the socket would give the drill every database. `pg_hba.conf` still lets `drill_prod` connect to `postgres` and `ai_prod_drill` only, so a database it might create elsewhere is unreachable, and the leftover alert covers it |
| `environments/replaced.yml`, a second list the model reads | The written "damaged database" procedure needs a restored copy under a new name, chosen by a reviewed change (spec US5, FR-017) | A fixed `<db>_restored` allows one replacement only; a database made by hand breaks Constitution I and V |
