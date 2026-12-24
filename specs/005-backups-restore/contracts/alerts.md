# Contract: metrics, alert rules, dashboard, runbook

## Metrics (textfile, `/var/lib/pons/metrics/backup-<job>.prom`)

| Metric | Labels | Meaning |
|---|---|---|
| `pons_backup_last_run_timestamp_seconds` | `backup` | end of the last run, any result |
| `pons_backup_last_success_timestamp_seconds` | `backup` | end of the last fully successful run |
| `pons_backup_last_result` | `backup` | 1 success, 0 failure |
| `pons_backup_duration_seconds` | `backup` | the last run's time |
| `pons_backup_stored_bytes` | `backup` | compressed bytes the last run stored (0 for the drill) |
| `pons_backup_database_ok` | `backup`, `database` | 1 if that database was stored (or, for the drill, restored and checked) |
| `pons_backup_store_bytes` | `store` | the store's total after the last upload to it |
| `pons_restore_drill_scratch_since_seconds` | none | when scratch databases were made; 0 when none exist |

The collector adds `server`; no other label. The job's label is `backup`, not `job`: the collector sets `job` on
every host metric itself (`job="host"`), which would replace it.

## Rules (`roles/monitoring/files/rules/backups.yml`)

| Alert | Expression (sketch) | For | Severity | Runbook |
|---|---|---|---|---|
| `BackupFailed` | `pons_backup_last_result == 0` | 0m | critical | `backup-failed` |
| `BackupLate` | `time() - pons_backup_last_success_timestamp_seconds{backup!="restore-drill"} > 26*3600` or `{backup="restore-drill"} > 32*86400` | 15m | warning | `backup-late` |
| `RestoreDrillScratchLeft` | `pons_restore_drill_scratch_since_seconds > 0 and time() - pons_restore_drill_scratch_since_seconds > 86400` | 15m | warning | `restore-scratch-left` |
| `BackupStoreLarge` | `sum(pons_backup_store_bytes) > 7 * 1024^3` | 1h | warning | `backup-store-large` |
| `BackupGrewSharply` | `pons_backup_stored_bytes > 2 * avg_over_time(pons_backup_stored_bytes[7d]) and pons_backup_stored_bytes > 50e6` | 0m | warning | `backup-grew` |

`ServerNotReporting` for `workers` inhibits them, as it does every rule there. Tests in
`roles/monitoring/files/rule-tests/backups.test.yml` show each firing and staying silent.

A timer that stops: the five `pons-backup-*.timer` units join `monitoring_expected_units` in
`inventory/group_vars/role_workers.yml`, so spec 003's unit rule fires.

## Dashboard

`roles/monitoring/files/dashboards/databases.json` gains four panels titled "Backups: ...": last success per job (age), stored bytes per
job over 30 days, the two stores' totals against 7 GiB, the last drill's result per database.

## Runbook entries (`docs/runbook.md`)

| Entry | Covers |
|---|---|
| `backup-failed` | read the unit's journal; usual causes (MySQL maintenance, a key rotated, a name taken, no room); run the job again with `backups` `start` |
| `backup-late` | timer stopped or `workers` down; the outside check will follow at 30 h |
| `backup-silent` | terra's alert with no local one: a heartbeat address rotated (contract step 6): re-run `backups` for the target and watch the next report |
| `backup-first-report` | tell terra's owner a check can be switched on (contract step 5), one per heartbeat |
| `restore-scratch-left` | a stopped drill or an inspection restore: run the drill, which removes it first |
| `backup-store-large`, `backup-grew` | what grew; terra's `r2-usage`: back up less, never more often |
| `restore-drill-by-hand` | `backups`, target prod, `start: restore-drill` |
| `backup-restore-lost` | one lost database: `databases` makes it again, empty; `restore` fills it; checks |
| `backup-restore-damaged` | one damaged database: fresh dump, `environments/replaced.yml`, `databases`, `restore`, switch, keep the old one until the owner agrees |
| `backup-recover-workers` | `workers` lost: terra's new server; `server`, `monitoring`, `databases` (prod, staging), `backups` (prod, staging); `restore` `ai_prod` and `ai_staging` from their latest copies; what is lost (up to a day of AI data, monitoring history) |
| `backup-recover-mysql` | the managed MySQL lost: terra's new system and admin secret; `databases` for prod, staging, shared; `restore` every MySQL database from its latest copy, `keycloak` with target shared; then the apps |
