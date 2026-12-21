# Contract: database metrics and alerts

## Metrics

Collected by Alloy on `workers` (built-in exporters, research.md R8), sent with its other metrics. Labels added by
the collector: `server="workers"`, `engine` (`mysql` or `postgres`). Per-database series carry `database`, bounded by
the data model.

| Engine | Exporter settings | Login | Connection string file |
|---|---|---|---|
| MySQL | collectors: global status and variables, `info_schema.innodb_tablespaces`, `perf_schema` defaults off | `metrics` | `/opt/pons/monitoring/databases/mysql.dsn` |
| PostgreSQL | default collectors, database `postgres` | `metrics` | `/opt/pons/monitoring/databases/postgres.dsn` |

Both files mode 0600 root, written by the monitoring role (`no_log`, `diff: false`), read by Alloy through
`local.file` with `is_secret = true`. Alloy's own logs must not contain them: tested as spec 003's log-safety test does.

## Rules `roles/monitoring/files/rules/databases.yml`

| Alert | Severity | For | Runbook | Fires on (sample data in `rule-tests/databases.test.yml`) | Silent on |
|---|---|---|---|---|---|
| `DatabaseDown` | critical | 5m | `database-down` | `mysql_up` or `pg_up` 0 for 5 minutes | 0 for 4 minutes; 1 |
| `DatabaseConnectionsHigh` | warning | 10m | `database-connections` | connections / limit 0.85 for 10 minutes | 0.75 |
| `DatabaseConnectionsFull` | critical | 5m | `database-connections` | 0.97 for 5 minutes | 0.90 |
| `MySQLStorageHigh` | warning | 15m | `mysql-space` | 42 GiB of 50 GiB | 39 GiB |
| `MySQLStorageFull` | critical | 5m | `mysql-space` | 46 GiB | 44 GiB |
| `AIDatabaseFillsDisk` | warning | 1h | `postgres-space` | AI data growing and `workers`' free space reaching 0 within 7 days at the 24-hour rate | growing slowly; disk free falling while AI data is flat |
| `DatabaseMetricsMissing` | warning | 10m | `database-metrics-missing` | `mysql_up` or `pg_up` absent for 10 minutes | present |

`DatabaseDown` and `DatabaseMetricsMissing` are held back while `workers` itself is not reporting (spec 003's
inhibition by server). Every rule names `severity` and `runbook`; `tests/test_alert_rules.py` already refuses one that
does not, or whose runbook entry is missing.

## Dashboard `roles/monitoring/files/dashboards/databases.json`

Per engine: up or down; connections against the limit; size per database and in total against 50 GiB (MySQL) or
`workers`' disk (PostgreSQL); connections per login where the engine reports it.

## Runbook entries (`docs/runbook.md`)

`database-down`, `database-connections`, `mysql-space`, `postgres-space`, `database-metrics-missing`, plus
`database-product-add`, `database-product-remove`, `database-password-change`, `database-password-missing`,
`database-admin-rotated`, `database-unknown-login`.
