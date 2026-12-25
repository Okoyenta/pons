# monitoring

Spec 003. Run by `playbooks/monitoring.yml` (the `monitoring` workflow) on production's servers only; never on uat
or dev.

## What runs where

| Server | Compose project `monitoring` | Reached at |
|---|---|---|
| `app` | `alloy`: host and container metrics, the journal and container logs, pushed to `workers` | `127.0.0.1:12345` (its own page) |
| `workers` | `alloy` (also the receiver for `app`, on the private address, ports 12346 and 12347), `prometheus`, `alertmanager`, `loki`, `grafana` | `127.0.0.1` only: 9090, 9093, 3100, 3000 |

Grafana is reached through terra's Access route and then its own login. Its database is in memory (64 MB): each
start rebuilds it from `files/provisioning/` and `files/dashboards/`, so nothing made in the web interface lasts.

Images are pinned by digest in `defaults/main.yml`; each has its memory limit there, and Go's `GOMEMLIMIT` below it.

## Accepted risk: the Docker socket

Alloy reads `/var/run/docker.sock` (read-only mount, which does not limit the API) to name containers and read their
logs. Whoever controls Alloy controls Docker. Accepted in research.md R3: the image is pinned by digest, listens on
`127.0.0.1` and on the private address for `app` only, and runs nothing it receives.

## Files it writes

| Path | Server | Mode |
|---|---|---|
| `/opt/pons/monitoring/compose.yml`, `alloy/config.alloy` | both | 0644 |
| `/opt/pons/monitoring/{prometheus,loki,alertmanager,grafana}/…` | workers | 0644 |
| `/opt/pons/monitoring/secrets/alertmanager.yml` (mail login, owner's address, heartbeat address) | workers | 0400, uid 65534 |
| `/opt/pons/monitoring/secrets/grafana.env` (admin password) | workers | 0600, root |
| `/var/lib/pons/metrics/host.prom`, `monitoring.prom` | both | 0644 |
| `/var/lib/pons/metrics/size.prom`, from `pons-monitoring-size.timer` every 15 minutes | workers | 0644 |
| `/var/lib/pons/metrics/health.prom`, from `pons-container-health.timer` every minute (spec 006, `AppUnhealthy`) | both | 0644 |
| `/var/lib/pons/metrics/drill.prom`, only during the `service-down` drill | both | 0644 |

Secret files are written with `no_log` and `diff: false`, and not at all in a preview.

## Adding an expected service (later briefs)

A brief that deploys something writes its own file into `/var/lib/pons/metrics/`, named after it (`ai-prod.prom`),
with one line per container or unit that must run:

```
pons_expected_container{project="ai-prod",service="api"} 1
pons_expected_unit{unit="pons-backup.timer"} 1
```

`ServiceDown` and `ServiceRestarting` then cover it, with no change to the rules. Remove the file with the service.

A container with a Compose health check is also covered by `AppUnhealthy` (spec 006), with nothing to add. One that
serves Prometheus metrics gets the Compose label `pons.metrics.port: "<port>"`: if its project is `ai-prod`,
`ai-staging` or `ai-shared`, Alloy scrapes `/metrics` there every minute as job `apps`, adding `project`, `service`,
`env` and `server`. The app keeps its own labels bounded (fabrica's contract).

## Drills

`drill` (workflow input): `service-down` expects a container that does not exist; `sender-stopped` stops
Alertmanager; `mail-broken` points mail at port 2; `rebuild` deletes the stack and its data first (runbook
`monitoring-rebuild`). `none` undoes each.
