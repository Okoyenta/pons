# Role `backups`

Nightly copies of every prod and staging database to R2, and the monthly restore drill, on `workers` (spec 005). Run
by `playbooks/backups.yml`, one target at a time; which jobs, databases and logins comes from
`scripts/databases_model.py`.

## What each target installs

| Target | Jobs | Credentials folder | Store |
|---|---|---|---|
| `prod` | `mysql-prod` (every `<product>_prod`, `keycloak`), `postgres-prod` (`ai_prod`), `restore-drill` | `/etc/pons/backups/prod/` | `ai-backups-prod` (locked 30 days) |
| `staging` | `mysql-staging`, `postgres-staging` | `/etc/pons/backups/staging/` | `ai-backups-staging` (7 days) |
| `uat` | `postgres-prod`, `postgres-staging`, `restore-drill` on the AI database only, with throwaway logins | both | a folder on uat, `/var/lib/pons-backup/uat-store/`; no key, no heartbeat |

A target touches only its own jobs and its own folder: a staging run never changes prod's.

## Files on the server

| Path | Mode | Holds | Written by |
|---|---|---|---|
| `/usr/local/sbin/pons-backup` | 0755 | the script (standard library Python) | either target |
| `/etc/pons/backups/<job>.json` | 0644 | the job's databases, store, images, connection; no secret | the job's target |
| `/etc/pons/backups/<env>/` | 0700 | that environment's credentials | its target |
| `.../<env>/store.env` | 0600 | rclone's settings for the store, read by `docker --env-file` | its target, from `pons-r2-backup-<env>` |
| `.../<env>/mysql.cnf` | 0600 | `[client]`: `backup_<env>`; prod's `[client_drill]`: `drill_prod` | its target |
| `.../<env>/postgres.pgpass` | 0600 | the same two logins for the AI database | its target |
| `.../<env>/heartbeat-<key>` | 0600 | one outside check's address | its target, from the vault |
| `/var/lib/pons-backup/work/` | 0700 | a dump or a download while a job runs; emptied at its end | `pons-backup` |
| `/var/lib/pons/metrics/backup-*.prom` | 0644 | the jobs' metrics, read by the collector | `pons-backup` |

A preview reads no secret: it compares each credential file's presence, owner and mode, and shows every other file's
difference.

## Units

`pons-backup-<job>.service` (oneshot, `MemoryMax=256M`, every container it starts `--memory 256m`) and its
`pons-backup-<job>.timer` (`Persistent=true`): `mysql-prod` 02:00, `mysql-staging` 02:30, `postgres-prod` 02:45,
`postgres-staging` 03:00 UTC daily; `restore-drill` the 1st at 10:00 UTC. One job runs at a time (`/run/pons-backup.lock`).

## By hand

`pons-backup list <job>` prints a job's copies and their ages. Everything else goes through a workflow: `backups`
(`start`, `drill`, `proof`) and `restore`. The runbook's `backup-*` and `restore-*` entries say which.
