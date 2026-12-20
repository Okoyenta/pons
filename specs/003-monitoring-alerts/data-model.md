# Data Model: Monitoring and Alerts

Entities from the spec, with where each lives and the rules that keep it valid. Details of rules, routing and ports
are in [contracts/](contracts/).

## Label set

Every metric series and log stream.

| Label | Values | Where from | Rule |
|---|---|---|---|
| `server` | `app`, `workers` | the collector's own setting, from the inventory role | always present |
| `env` | `prod`, `staging`, `shared`, `monitoring` | Compose project: `ai-prod`, `ai-staging`, `ai-shared`, `monitoring` | containers only; absent on host data |
| `project` | Compose project name | Compose label | containers only |
| `service` | Compose service name | Compose label | containers only |
| `unit` | systemd unit name | journal or unit state | host services only |
| `source` | `journal`, `container` | collector | logs only |
| `level` | `error`, `warn`, `info`, `debug` | parsed from the line when it states one | logs only, optional |
| `job` | collector or scrape job name | collector | metrics only |

Validation: no other label survives the collector's relabelling (a test reads the Alloy templates). No label holds a
user id, email address, URL, path, container id or image name.

## Expected service (`/var/lib/pons/metrics/*.prom`)

One file per deploying role, written by that role, read by the collector's textfile reader.

| Metric | Labels | Value |
|---|---|---|
| `pons_expected_unit` | `unit` | 1 |
| `pons_expected_container` | `project`, `service` | 1 |

- `host.prom`, by the monitoring role, from `monitoring_expected_units` (role vars): `docker.service`,
  `containerd.service`, `pons-firewall.service`, `cloudflared.service`; plus `caddy.service` on `app`.
- `monitoring.prom`, by the monitoring role: its own containers on that server.
- `drill.prom`, only during the `service-down` drill (research.md R16); removed by the next normal run.
- Later briefs add `ai-prod.prom`, `ai-staging.prom`, `ai-shared.prom` with their deploys.

State: expected and running → fine; expected and not running for 5 minutes → `ServiceDown`; running and not
expected → no alert (the comparison and `drift` find stray services).

## Directory size (`/var/lib/pons/metrics/size.prom`)

`pons_directory_bytes{dir="prometheus"|"loki"}`, written every 15 minutes by a timer on `workers`. Feeds
`MonitoringDataLarge`.

## Alert rule

A file in `roles/monitoring/files/rules/`, each rule with:

| Field | Rule |
|---|---|
| `alert` | CamelCase name, unique |
| `expr`, `for` | tested by `promtool test rules`: fires on its sample, silent on its counter-sample |
| `labels.severity` | `critical` or `warning`; `Watchdog` has `heartbeat` instead and is never mailed |
| `annotations.summary` | one line, may use `server`, `env`, `service`, `unit`; no values of other labels |
| `annotations.runbook` | an anchor of an existing `## <entry>` in `docs/runbook.md` |

## Alert (in Alertmanager)

States: firing → (grouped by `server`) → mailed → repeated every 4 hours while firing → resolved → mailed once.
Inhibited while `ServerNotReporting` fires for the same `server`. `Watchdog` is inhibited while `MailFailing` fires.

## Test alert

`DailyTestAlert`: fires for 10 minutes from `monitoring_test_alert_hour` (UTC, default 6); mailed once, never
resolved by mail. On demand: the workflow's `test_mail` input posts a `TestAlert` to Alertmanager after the run.

## Heartbeat signal

`Watchdog` firing → webhook to the address from `pons-betterstack-heartbeat`, once a minute. Absent for 5 minutes →
Better Stack emails the owner (terra's).

## Dashboard

A JSON file in `roles/monitoring/files/dashboards/`; no `id`, a fixed `uid`, data sources by fixed uid
(`prometheus`, `loki`, `alertmanager`); `env` and `server` as variables where data has them. Loaded at start; not
editable in the web interface.

| uid | Shows |
|---|---|
| `overview` | memory, disk, processor, network and service state of both servers; firing alerts |
| `containers` | per-container memory against its limit, restarts, state; filter by `env`, `server` |
| `logs` | log volume by `service` and `level`; log lines with filters |
| `monitoring` | the stack's own health: scrape state, rule failures, mail sent and failed, heartbeat sends, data size, dropped logs |

## Secrets file (`secrets/prod.sops.yaml`)

| Key | Content | Used by |
|---|---|---|
| `alert_mail_to` | the owner's address | Alertmanager's `to` |
| `grafana_admin_password` | random, ≥ 32 characters | Grafana's admin |

Made by the owner; encrypted to prod's key and the recovery key (`.sops.yaml`). Checked encrypted by
`scripts/check_secrets.py`.

## Vault secrets (terra's, read by name at run time)

| Secret | Fields | Becomes on `workers` |
|---|---|---|
| `pons-alert-mail-smtp` | `host`, `port`, `username`, `password`, `from` | smarthost and `from` in Alertmanager's config; user and password in two files, mode 0400 |
| `pons-betterstack-heartbeat` | `url` | one file, mode 0400, Alertmanager's `url_file` |
