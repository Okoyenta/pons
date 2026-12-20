# Contract: alerts, mail and heartbeat

What the owner receives, and what every later brief must follow to add an alert.

## Rules

The first set (research.md R6). Each names its runbook entry in `docs/runbook.md`.

| Alert | Severity | For | Runbook entry |
|---|---|---|---|
| `MemoryHigh` | warning | 10 m | `memory-high` |
| `DiskFilling` | warning | 15 m | `disk-filling` |
| `DiskAlmostFull` | critical | 5 m | `disk-filling` |
| `ServiceDown` | critical | 5 m | `service-down` |
| `ServiceRestarting` | warning | 0 | `service-restarting` |
| `ServerNotReporting` | critical | 5 m | `server-not-reporting` |
| `MonitoringPartDown` | warning | 10 m | `monitoring-part-down` |
| `RulesFailing` | warning | 10 m | `monitoring-part-down` |
| `LogsDropped` | warning | 10 m | `logs-dropped` |
| `MonitoringDataLarge` | warning | 15 m | `monitoring-data-large` |
| `MailFailing` | critical | 0 | `mail-failing` |
| `DailyTestAlert` | warning | 0 | `test-mail-missing` |
| `Watchdog` | heartbeat | – | `monitoring-silent` |

Every later service adds, in the same change: its `pons_expected_*` file (so `ServiceDown` and `ServiceRestarting`
cover it), any rule of its own following the fields in [data-model.md](../data-model.md), and its runbook entry.

## Routing

| Route | Matches | Receiver | Group by | Wait / interval / repeat | Resolved mail |
|---|---|---|---|---|---|
| heartbeat | `alertname="Watchdog"` | `heartbeat` (webhook) | – | 0 s / 1 m / 1 m | no |
| test | `alertname=~"DailyTestAlert\|TestAlert"` | `owner` | `alertname` | 0 s / 5 m / 24 h | no |
| default | everything else | `owner` (email) | `server` | 1 m / 5 m / 4 h | yes |

Inhibitions:

- `ServerNotReporting` inhibits every other alert with the same `server`.
- `MailFailing` inhibits `Watchdog`. The heartbeat goes silent, and the outside service tells the owner.

## Mail

- Through terra's service (`docs/pons/alert-mail.md`): STARTTLS required, `from` exactly the secret's `from`, to
  `alert_mail_to` only.
- Subject: `[CRITICAL] app: ServiceDown (prod caddy)`, or `[WARNING] workers: 2 alerts`, or `[RESOLVED] …`, or
  `[TEST] Daily test alert`.
- Body, per alert: name, severity, server, `env` and `service` or `unit` where present, start time (UTC), summary,
  runbook link `https://github.com/Okoyenta/pons/blob/main/docs/runbook.md#<entry>`, and a link to the `overview`
  dashboard.
- Never in a mail: label values outside the label set, log lines, secrets.
- Budget: fewer than 10 mails a day in normal running; at most 8 for one fault lasting 24 hours (SC-007), against
  terra's warning at 80.

## Heartbeat

- `Watchdog` (`expr: vector(1)`) is sent to the address in vault secret `pons-betterstack-heartbeat` every minute
  (terra spec 009 contract: 60 s period, 300 s grace).
- Silence comes from: `workers` down, Alertmanager down, Prometheus down (`Watchdog` resolves), or `MailFailing`.
- The address appears in no log, config file in the repository, run output or mail.
