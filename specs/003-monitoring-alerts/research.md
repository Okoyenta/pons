# Research: Monitoring and Alerts

Spec: [spec.md](spec.md). Each entry: decision, why, alternatives. The verify list at the end names what only a
real run can settle.

## R1. Components and versions

**Decision**: Prometheus (metrics, rules), Alertmanager (routing, mail, heartbeat), Loki (logs, single binary,
filesystem storage), Grafana (dashboards), Grafana Alloy (collector on both servers). The constitution and the
guide name them. Each runs from its publisher's image, pinned by the multi-architecture index digest, after checking
that the index holds `linux/arm64`. Versions: the current stable release of each on the day PR 2 is written (at
the time of planning: Prometheus 3, Alertmanager 0.28 or later, Loki 3, Grafana 12, Alloy 1), recorded in
`roles/monitoring/defaults/main.yml` with their digests.

**Why**: fixed by the constitution's Technical Constraints. The index digest is what `docker pull` resolves on an
arm64 host; the check that it holds arm64 keeps "arm64 only" true.

**Alternatives**: Grafana Cloud's free tier (no server memory, but logs leave our servers and the free limits may
change: rejected for now; VIII prefers managed only when it saves memory, and the budget already holds the stack);
Promtail (replaced by Alloy, as the guide notes).

## R2. Where data flows, and what listens

**Decision**: one Compose project `monitoring` per server, from one role.

- `app`: `alloy` only.
- `workers`: `alloy`, `prometheus`, `alertmanager`, `loki`, `grafana`.

Alloy runs with the host's network and process namespace on both servers. `app`'s Alloy pushes metrics and logs to
`workers`' Alloy on its private address, on two ports (R9). `workers`' Alloy writes into Prometheus (remote-write
receiver) and Loki (push API) on `127.0.0.1`. Prometheus, Alertmanager, Loki and Grafana publish on `127.0.0.1` only;
Grafana on `127.0.0.1:3000`, where terra's tunnel route already points.

**Why**: The firewall's `forwarded` chain drops every connection from another machine to a container (spec 002). If
Prometheus and Loki listened on the private address, a rule would have to admit them, and any container on `app`
(staging's included) could then read prod's logs from Loki: a breach of Constitution IV. With a single host listener
on `workers`, the firewall admits `app`'s address on two input ports, and on `app` it drops container traffic to
those ports (R9). Only host processes on `app` can send, and nothing can read. Host networking also gives Alloy the
host's real interfaces and lets it scrape Caddy's metrics on `app`'s `127.0.0.1:2019`.

**Alternatives**: Prometheus pulling from `app` (makes `app` listen, and logs still need a push); OTLP on one port
(another format conversion for no gain); Alloy as an apt package (an extra source and service unit to keep, and a
server-level change; the container is pinned by digest like the rest).

## R3. What the collector reads, and the risk it carries

**Decision**: Alloy reads host metrics (`prometheus.exporter.unix` with the `systemd` and `textfile` collectors),
container metrics (`prometheus.exporter.cadvisor`, 60 s housekeeping, only the metrics the rules and dashboards use),
the journal, and container logs through the Docker socket (`discovery.docker`, `loki.source.docker`). Mounts:
`/` at `/rootfs` read-only, `/sys`, `/proc` through host PID, `/var/log/journal` read-only, `/run/dbus` (for unit
state), the Docker socket.

**Why**: unit state covers what spec 002 installed (FR-001); cAdvisor gives per-container start times, which detect
restarts (R6); the Docker socket gives container names and Compose labels, which give `env` and `service`.

**Risk accepted**: the Docker socket gives Alloy control of the host. A read-only mount does not narrow Docker's API.
Alloy is the publisher's image pinned by digest, listens on `127.0.0.1` except for the receiver on `workers`, and has
no route in from the internet. Recorded in the role's README. A socket proxy was rejected: one more container and
memory for a solo team (XI), and Alloy also needs the host's `/` and journal anyway.

## R4. Labels

**Decision**: every series and stream carries `server` (`app`, `workers`). Containers also carry `project` and
`service` from Compose's labels, and `env` from the project: `ai-prod` → `prod`, `ai-staging` → `staging`,
`ai-shared` → `shared`, `monitoring` → `monitoring`. Host series carry no `env`. Log streams carry `server`, `source`
(`journal` or `container`), `unit` or `service`, `env`, and `level` where the line states one. Nothing else becomes a
label: container ids, image names, paths and request fields are dropped or kept in the line.

**Why**: Constitution IX (bounded values), FR-002. Values come from the repository's own names.

## R5. Expected services

**Decision**: a directory `/var/lib/pons/metrics/` on each server. The monitoring role writes one file per server
there, `host.prom`, listing the systemd units spec 002 installed (`docker`, `containerd`, `pons-firewall`,
`cloudflared`, and `caddy` on `app`), and `monitoring.prom`, listing its own containers. Alloy's textfile collector
reads the directory. Later briefs' deploys write their own file (`ai-prod.prom` …). Metrics:
`pons_expected_unit{unit}` and `pons_expected_container{project,service}`.

**Why**: "down" means "expected but not running"; a container that is gone leaves no metric to alert on. The list
belongs to whoever deploys the service, so each later brief adds its alert by adding its file, with no change here.
The textfile format is plain and needs no new component.

**Alternatives**: hard-coded names in alert rules (every brief would edit the monitoring rules); `absent()` per
service (same problem, and one rule per service).

## R6. First alert rules

**Decision** (exact expressions are written and unit-tested in PR 2; thresholds from the spec):

| Alert | Condition | For | Severity |
|---|---|---|---|
| `MemoryHigh` | available memory below 15% | 10 m | warning |
| `DiskFilling` | root filesystem predicted full within 24 h (6 h trend), or above 80% used | 15 m | warning |
| `DiskAlmostFull` | root filesystem above 90% used | 5 m | critical |
| `ServiceDown` | an expected unit not active, or an expected container not seen | 5 m | critical |
| `ServiceRestarting` | more than 3 starts of a container, or restarts of a unit, in 15 m | 0 | warning |
| `ServerNotReporting` | no host data from `app` or from `workers` | 5 m | critical |
| `MonitoringPartDown` | a monitoring part's scrape failing | 10 m | warning |
| `RulesFailing` | rule evaluations or Prometheus→Alertmanager sends failing | 10 m | warning |
| `LogsDropped` | Loki discarding lines (rate limit, size) | 10 m | warning |
| `MonitoringDataLarge` | monitoring data above 9 GB of its 10 GB share | 15 m | warning |
| `MailFailing` | every mail sent in the last 10 m failed, and at least one was tried | 0 | critical |
| `Watchdog` | always | – | none (heartbeat only) |
| `DailyTestAlert` | during 10 minutes from 06:00 UTC | 0 | warning (marked test) |

`ServerNotReporting` lists the two production servers by name. A check compares that list with
`inventory/group_vars/all.yml`, so a new production server cannot be left out silently.

**Why**: The spec's thresholds; the rest covers the monitoring itself (FR-006). A static server list is simpler than a
"seen an hour ago but not now" trick, which forgets a server after an hour.

## R7. Mail: grouping, repeats, the test, and failure

**Decision**:

- One receiver `owner`, email: smarthost from the vault secret, `require_tls: true`, `smtp_auth_password`, `from`
  exactly the secret's `from`, `to` from `secrets/prod.sops.yaml` (`alert_mail_to`). A custom template puts
  `[CRITICAL]` or `[WARNING]`, server and alert names in the subject, and the runbook link in the body.
- Grouped by `server`: `group_wait` 1 m, `group_interval` 5 m, `repeat_interval` 4 h, `send_resolved` on.
- Inhibition: `ServerNotReporting` silences every other alert with the same `server`.
- `DailyTestAlert` goes to `owner` on its own route with `repeat_interval` 24 h and no resolved mail: one mail a day.
  Hour: 06:00 UTC, written in the rule (clear of backups at 02:00 and reboots at 04:00 to 05:00).
- `MailFailing` inhibits `Watchdog`. The heartbeat then falls silent, and Better Stack emails the owner after
  5 minutes. When mail works again, `MailFailing` resolves and the heartbeat resumes by itself (FR-013).

**Why**: SC-007's count: a 24-hour fault sends the first mail, five repeats and the resolved mail, 7 in all. The
test alert is the only way to see spam filing (alert-mail contract, item 5). Silencing the heartbeat reuses the one
outside route we already have, costs nothing and needs no new secret.

**Alternatives**: the heartbeat's `/fail` address (faster, but terra's contract for this heartbeat promises only the
silence, and a second receiver adds a second secret file); a GitHub issue from a workflow (needs a token on the
server, or polling from CI).

**Owner's address**: in `secrets/prod.sops.yaml`, not in the public repository, to keep it out of spam harvesting.

## R8. Heartbeat

**Decision**: receiver `heartbeat`, webhook with `url` (the address from vault secret `pons-betterstack-heartbeat`, in the secret settings file),
`send_resolved` off. `Watchdog` routed there with `group_wait` 0 s, `group_interval` 1 m, `repeat_interval` 1 m, as
terra's contract (spec 009) states. If Prometheus stops, Alertmanager resolves `Watchdog` within about 4 evaluation
intervals and stops sending, so the heartbeat covers Prometheus, Alertmanager and `workers` together.

**Log safety**: the address is a credential. Alertmanager logs failed webhook calls; it must not log the address.
PR 2 adds a test that runs the pinned Alertmanager binary locally with a made-up address holding a marker, at a host
that cannot answer, and fails if the marker appears in its output (SC-005).

## R9. Firewall

**Decision** (in the `firewall` role, server-level, uat before merge):

- `workers`, `incoming` chain: accept TCP to the two receiver ports from `app`'s private address only. Variables:
  `monitoring_receiver` (`address`, `ports`) and `monitoring_senders` (addresses).
- `app`, `forwarded` chain: drop container traffic to `workers`' receiver ports. Host processes (Alloy) are not
  forwarded traffic, so they still send.
- uat gets the `workers` rule with uat's own private network as sender, so the template runs on a real server; nothing
  listens there.
- Addresses come from facts read at the start of each run (`server.yml` and `monitoring.yml` gather every server's
  network facts first). terra's output `server_private_ips` is not copied: terra replaced both servers on
  2026-12-10, and terra's proof 0004 and the build guide already disagree on `workers`' address, so a copy would go
  stale. The rule on `app` needs no address: it drops container traffic to the two ports, wherever it goes.

**Why**: FR-021 and R2. The private network (terra's `internal` group) already allows traffic between the two servers,
so terra changes nothing.

## R10. Retention and disk

**Decision**:

- Prometheus: `--storage.tsdb.retention.time=15d`, `--storage.tsdb.retention.size=6GB`.
- Loki: `retention_period: 168h`, compactor retention on; limits per tenant: `ingestion_rate_mb: 0.03` sustained
  (about 2.6 GB a day before compression), `ingestion_burst_size_mb: 4`, `max_line_size: 64KB`, per-stream limits.
  Lines over the limits are dropped and counted (`LogsDropped`).
- A systemd timer from the monitoring role writes `pons_directory_bytes{dir}` for both data folders every 15 minutes
  into the textfile directory, for `MonitoringDataLarge`.
- Data in named volumes under Docker's root on `workers`' 50 GB disk.

**Why**: The constitution asks for time and size on metrics, time and ingestion limits on logs. At the sustained limit,
7 days of compressed logs fit in about 4 GB; real volume today is a small fraction. A separate fixed-size filesystem
would enforce the share by force, but adds a loop device and an fstab entry for a risk the limits and the alert already
cover.

## R11. Memory

**Decision**: `mem_limit` and Go's `GOMEMLIMIT` set per container, at about 80% of the limit:

| Container | Server | `mem_limit` | `GOMEMLIMIT` |
|---|---|---|---|
| prometheus | workers | 512m | 400MiB |
| loki | workers | 512m | 400MiB |
| grafana | workers | 256m | 200MiB |
| alertmanager | workers | 64m | 48MiB |
| alloy | app, workers | 192m | 150MiB |

Stack on `workers`: 1,344 MB, as budgeted. Alloy comes out of the system share (0.5 GB on `app`, 0.4 GB on `workers`).
Scrape and evaluation interval 60 s keeps memory and the single core's load low; alert durations are 5 minutes or more.
Grafana's `/var/lib/grafana` is a 64 MB tmpfs, inside its limit (R12).

**Why**: Constitution VIII: every limit set, internal limits fitting. The system share was never measured with Alloy
in it: SC-010 measures it after a week, and the budget is corrected if it does not fit.

## R12. Grafana: access, login and what lasts

**Decision**:

- Listens on `127.0.0.1:3000`, reached through terra's tunnel route behind Access (people). Its own login: one admin,
  user name and password from `secrets/prod.sops.yaml` (`grafana_admin_password`), given through a mode-600 env file
  owned by root. Sign-up, anonymous access, Gravatar, usage reporting, update checks and plugin installs off.
  `root_url` is the public address; cookies secure.
- State on a tmpfs: every start creates Grafana's database afresh from the repository's provisioning (data sources
  with fixed ids, dashboards with `allowUiUpdates: false`) and the admin password. Nothing made in the web interface
  survives a restart (FR-016), the password always matches the encrypted file, and there is nothing to back up.
- Dashboards (JSON in `roles/monitoring/files/dashboards/`): overview (both servers, filtered by `env`), containers,
  logs, monitoring health.

**Why**: FR-014, FR-016, SC-006, and the brief's open question on the admin password (the spec's assumption). A
persistent database would need a backup and would keep web-only edits.

**Alternatives**: identity from Access headers (`auth.proxy`), which would drop the second login the guide asks for;
the password in the vault (a terra change, and the vault holds terra's credentials, not app secrets).

**Consequence for brief 5**: the guide's weekly backup of Grafana's database is no longer needed. PR 3 notes it.

## R13. Secrets on the way to the server

**Decision**:

- Vault secrets (`pons-alert-mail-smtp`, `pons-betterstack-heartbeat`) are read by name from the prod vault at run
  time, on the runner, by a small script built from `scripts/read_access_token.py`'s code (one shared reader, the same
  error handling). The playbook calls it in a `no_log` task. Values go into files on `workers`, `no_log` and `diff:
  false`: SMTP user and password, heartbeat address. Owned by the container's user, mode 0400, since Alertmanager runs
  as `nobody`; the constitution's root-owned mode-600 rule is for env files, which the Grafana file follows.
- `secrets/prod.sops.yaml` (new; owner creates it, R14) is decrypted by `community.sops` (added to `requirements.yml`,
  as the constitution's constraints list) in the `prod` environment's run, which holds `SOPS_AGE_KEY`.
- The preview and the daily comparison run in `staging`, which holds no prod key. Tasks that need a secret are skipped
  in check mode and show as skipped. Their files are not compared; the rotation runbook covers them.
- `ansible.cfg` gets `no_target_syslog = True`, so no module's arguments reach the servers' journal, which Loki now
  collects. A server-level change (uat).

**Why**: Constitution V, FR-004, the alert-mail contract item 1. Reading with the existing code keeps one tested path
to the vault.

**Alternatives**: `oracle.oci`'s secret-bundle module (would work, but returns base64 into Ansible's facts through a
second code path and needs the secret's id, not its name).

## R14. The owner's values

**Decision**: the owner creates `secrets/prod.sops.yaml` on a laptop with two keys, `alert_mail_to` and
`grafana_admin_password` (random, 32 characters or more), encrypted to prod's key and the recovery key by `.sops.yaml`.
Encrypting needs only the public keys. The agent never sees either value. The runbook gives the command.

## R15. Deployment

**Decision**: `playbooks/monitoring.yml` (imports `expected-servers.yml`, refuses targets other than `prod`, or
`staging` in check mode), `app` before `workers`, one at a time. Workflow `monitoring.yml`: `preview` in `staging`, then
`apply` in `prod` with the owner's approval, queue `servers-prod`, through `scripts/run-playbook.sh`, as `server.yml`
does. Inputs: `drill` (R16) and `test_mail` (send one test alert after the run; used after a rotation, FR-026). The
deploy waits for each container's health (R17), then checks: Prometheus has `up` from both servers, Loki has a line
from both, Alertmanager has `Watchdog` firing, Grafana answers `/api/health`.

`scripts/compare.sh` compares `monitoring.yml` as well as `server.yml`, so the daily `drift` covers the monitoring (I).

**Why**: Constitution III (prod by hand from `main`, preview before approval, queue), I (daily comparison).

## R16. Drills for the success criteria

**Decision**: the `drill` input of the `monitoring` workflow makes one deliberate, reviewed deviation; the next run
with `drill: none` undoes it, and `drift` reports it in between.

| `drill` | What the run does | Proves |
|---|---|---|
| `service-down` | adds `pons_expected_container{project="drill",service="probe"}` | SC-001: rule to mail, then resolved |
| `sender-stopped` | stops Alertmanager | SC-002: outside alert |
| `mail-broken` | points mail at a port the mail host does not serve, so every send fails | SC-003: `MailFailing`, heartbeat silent, outside alert |
| `rebuild` | removes the project's containers and volumes, then deploys as normal; leaves no deviation | SC-006: same dashboards and rules |

**Why**: Agents must not change servers outside a reviewed playbook; each drill is a prod change the owner approves by
name. No secret changes and no data is touched.

## R17. Health checks

**Decision**: Compose health checks where the image has a tool (Prometheus and Alertmanager carry BusyBox `wget`;
Grafana and Alloy are checked the same way if their images have it, PR 2 confirms). Where an image has none (Loki's is
expected to have none), the deploy polls the ready page from the host, as the constitution allows.

## R18. Checks in the repository

**Decision**: `scripts/install-tools.sh checks` adds `promtool` and `amtool` (with the Alertmanager binary, for R8's
test), pinned with SHA-256. New checks: `promtool check rules` and `promtool test rules` on every rule file;
`amtool check-config` on the Alertmanager config rendered with made-up secrets; Python tests that every rule has a
severity and a runbook link to an existing `## <entry>` in `docs/runbook.md`, that every dashboard is valid JSON with
known data-source ids and no `id`, that `ServerNotReporting` names every production role, that image references are
pinned by digest, and that no container lacks a `mem_limit`.

Loki's and Alloy's configs are checked by the deploy's health wait, not in CI: their binaries are large and the checks
must run on a laptop too.

## Verify list (settled by a real run)

| # | Question | Where |
|---|---|---|
| V1 | Alloy and Grafana images carry a tool for a health check | PR 2, image inspection. **Settled 2026-12-20** from the arm64 images' build history on Docker Hub: Grafana 13.4.0 (Alpine) installs `curl`, so it has a Compose health check; Alloy v1.23.0 (Ubuntu with `ca-certificates`, `libsystemd0`, `tzdata` only) and Loki 3.7.11 (distroless) have no tool, so the deploy polls their ready pages |
| V2 | Alloy's systemd collector reads unit state through the mounted bus as expected | first prod run |
| V3 | Alertmanager never logs the heartbeat address (R8's local test, then the live log) | PR 2 checks; SC-005 |
| V4 | Measured memory of Alloy on `app` within the system share | SC-010 |
| V5 | A real day's log volume, against the ingestion limit | after a week |
| V6 | Grafana's start time with a tmpfs database stays under the health-check window | first prod run |
