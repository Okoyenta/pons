# Implementation Plan: Monitoring and Alerts

**Branch**: `003-monitoring-alerts` | **Date**: 2026-12-20 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/003-monitoring-alerts/spec.md`

## Summary

One new role, `monitoring`, puts a Compose project `monitoring` on both production servers: a collector (Alloy) on
`app` and `workers`, and Prometheus, Alertmanager, Loki and Grafana on `workers`. Everything listens on the server
itself. The one exception is `workers`' collector, which receives from `app` on the private network, and the firewall
admits only `app`'s address to it. Alerts go by email through terra's mail service, grouped by server and repeated
every 4 hours at most, plus a test mail each day. An always-firing `Watchdog` reaches terra's outside heartbeat every
minute. While mail fails, the `Watchdog` is held back, so the outside service tells the owner. Dashboards and rules are
files. Grafana's state lives in memory, so a restart rebuilds it from the repository. A `monitoring` workflow
deploys with a preview and the owner's approval, and offers three drills that prove the success criteria.

## Technical Context

**Language/Version**: Ansible (ansible-core as pinned in `requirements.txt`) on Python 3.13; Python and Bash for
scripts; Prometheus rule and Alertmanager YAML; Alloy configuration; Grafana dashboard JSON

**Primary Dependencies**: on the servers: Docker and Compose from spec 002; images of Prometheus, Alertmanager, Loki,
Grafana and Alloy pinned by digest (research.md R1). New collections: `community.docker` (Compose deploys),
`community.sops` (decrypting `secrets/prod.sops.yaml`). New check tools: `promtool`, `amtool`

**Storage**: Docker volumes on `workers` for Prometheus (15 days, 6 GB at most) and Loki (7 days, limited by ingestion);
Grafana's state on a 64 MB tmpfs; no backup needed (R12)

**Testing**: `promtool test rules` for every alert rule; `amtool check-config`; `unittest` for rule metadata,
dashboards, firewall rules, play order, queues, digests and memory limits; a local Alertmanager log-safety test (R8);
uat run for the firewall and `ansible.cfg`; drills on production ([quickstart.md](quickstart.md))

**Target Platform**: Ubuntu 24.04 aarch64, 1 core and 6 GB per server; GitHub-hosted `ubuntu-24.04` runners

**Project Type**: infrastructure configuration

**Performance Goals**: an alert in the inbox within 5 minutes; the outside alert within 10 minutes of the alert
sender stopping; data back within 5 minutes of a reboot

**Constraints**: stack ≤ 1.35 GB on `workers`; collectors within the system share; monitoring data ≤ 10 GB; fewer
than 10 mails a day in normal running; public logs; no inbound ports; 0 USD

**Scale/Scope**: 2 servers, about 10 containers and 6 host services today; 13 alert rules; 4 dashboards

No open clarification remains: the brief's two open questions are answered in the spec's assumptions and in
research.md R7 and R12. Six points need a real run to settle (research.md, verify list).

## Constitution Check

*GATE: passed before Phase 0 and again after Phase 1. No exception needed; this plan ends one.*

| # | Gate | Result |
|---|---|---|
| 1 | Everything in the repository; idempotent (I) | Pass. Rules, routing, dashboards, data sources and settings are files; Grafana keeps nothing between starts. A second run must report 0 changes. `drift` compares `monitoring.yml` too (R15) |
| 2 | Images by digest (II) | Pass. Five third-party images by index digest, each checked for arm64; a check refuses a tag alone. No app image |
| 3 | Deploy path, health checks, uat (III) | Pass. `monitoring` workflow: preview in `staging`, apply in `prod` after approval, from `main`, queue `servers-prod`, `app` before `workers`. Health checks on every container (R17), then a smoke check of data from both servers. The firewall and `ansible.cfg` are server-level: uat before merge (PR 1, PR 2). The stack itself holds prod secrets and is not run on uat (IV) |
| 4 | Staging and prod apart (IV) | Pass. Monitoring is its own project and network. Prometheus and Loki are unreachable from containers on either server; only `app`'s host may send to the receiver, and nothing can read it (R2, R9). Staging and prod are told apart by the `env` label |
| 5 | Secrets (V) | Pass. Mail and heartbeat credentials read by name from the vault at run time; the owner's address and Grafana's password in `secrets/prod.sops.yaml`; every task `no_log`, secret files `diff: false`; env file mode 600 root; `no_target_syslog` keeps arguments out of the journal; test proves the heartbeat address is not logged (R8, R13) |
| 6 | Nothing public; `cloudflared` untouched; admin UIs behind Access (VI) | Pass. Everything on `127.0.0.1`, except the receiver on `workers`' private address. Grafana behind terra's existing Access route, plus its own login. `cloudflared` not touched |
| 7 | Data durability (VII) | Pass, with no backup. Monitoring data is disposable and kept only 7 or 15 days; Grafana has no state. Dropping the volumes for SC-006 is agreed with the owner first |
| 8 | Memory and cost (VIII) | Pass. `mem_limit` and `GOMEMLIMIT` on every container (R11); 1,344 MB on `workers` as budgeted; Alloy from the system share, measured after a week. 0 USD |
| 9 | Observability (IX) | Pass. This is the monitoring: metrics and logs of both servers, every rule with severity and runbook entry, `Watchdog` to Better Stack, retention capped, labels bounded (R4). It ends the Active Exception for spec 002 |
| 10 | Nothing that is terra's (X) | Pass. Grafana's address, Access policy and the private network already exist. Server addresses are read from the servers, not from terra's state. Linked: terra switches the heartbeat on (its spec 009, PR 3) |
| 11 | Smallest solution (XI) | Pass. One role; drills are inputs of one workflow; no socket proxy, no extra filesystem, no second alert channel. Each choice names its problem in research.md |

## Project Structure

### Documentation (this feature)

```text
specs/003-monitoring-alerts/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── alerts.md          # rules, labels, routing, mail and heartbeat
│   ├── network.md         # what listens where; firewall rules
│   └── workflow.md        # monitoring workflow, playbook, drills, secrets file
├── checklists/requirements.md
└── tasks.md               # from /speckit-tasks
```

### Source (repository root)

```text
.github/workflows/
├── monitoring.yml                    # new: preview, apply, drills, test mail
└── drift.yml                         # unchanged; compare.sh covers monitoring
ansible.cfg                           # no_target_syslog (server-level)
requirements.yml                      # + community.docker, community.sops
inventory/group_vars/
├── role_app.yml  role_workers.yml    # + monitoring_stack, expected units, receiver/sender vars
└── role_uat.yml                      # + receiver rule with uat's own network
playbooks/monitoring.yml              # new
roles/firewall/templates/firewall.nft.j2   # receiver rule on workers; container drop on app
roles/monitoring/                     # new, with README
├── defaults/main.yml                 # images and digests, limits, retention, test hour
├── tasks/                            # secrets, config, expected files, compose, health, checks, drills
├── templates/                        # compose.yml, prometheus.yml, alertmanager.yml, loki.yml,
│                                     # alloy (app and workers), grafana.ini, expected/*.prom
├── files/
│   ├── rules/                        # alert rules and their promtool tests
│   ├── dashboards/                   # four JSON dashboards
│   ├── provisioning/                 # Grafana data sources and dashboard provider
│   └── mail.tmpl                     # alert mail template
└── handlers/main.yml                 # reload Prometheus, Alertmanager; restart others
secrets/prod.sops.yaml                # new, made by the owner (R14)
scripts/
├── read_access_token.py → vault.py   # one reader for vault secrets by name
├── read_secret.py                    # new: one named secret for the playbook
├── compare.sh                        # compares server.yml and monitoring.yml
├── install-tools.sh                  # + promtool, amtool, alertmanager
├── checks.sh                         # + rule checks
└── server-level-paths.txt            # unchanged (roles/monitoring is not server-level)
tests/                                # + alert rules, dashboards, monitoring compose, firewall receiver,
                                      #   log safety, monitoring playbook order and queue
docs/
├── runbook.md                        # an entry per alert, plus R-listed operations
├── proofs/0003-monitoring.md         # new
└── adr/                              # none needed
```

**Structure Decision**: the guide's `monitoring.yml` playbook and Compose project `monitoring`, as one role instead of
the guide's five folders (`prometheus/`, `alertmanager/` …): one job, "monitoring on this server", and one Compose
project per server. The guide is corrected in PR 3: one role, Alloy's receiver on `workers`, Grafana without a
database to back up.

## Delivery

| PR | Content | Needs first |
|---|---|---|
| 1 | Firewall receiver rule (`workers`) and container drop (every server); addresses read from facts; `no_target_syslog`. Title: "Let app send monitoring data to workers, and keep module arguments out of the journal" | uat run (O2) |
| | `server` workflow, prod | PR 1 merged; owner's approval (O3) |
| | Owner creates `secrets/prod.sops.yaml` (R14) | nothing (O1) |
| 2 | The `monitoring` role, playbook and workflow; rules with tests; dashboards; check tools; vault reader; runbook entries. Title: "Run monitoring on app and workers, with mail alerts and the outside heartbeat" | uat run, because `inventory/` and `requirements.yml` change (O2) |
| | `monitoring` workflow, prod; then the drills and the 7-day observations | PR 2 merged; owner's approval for each (O4, O5) |
| | terra switches the heartbeat on (spec 009 PR 3) | 24 hours of signals (SC-012) (O6) |
| 3 | `compare.sh` covers monitoring; proofs; the constitution's exception closed (1.1.5); memory budget, guide, README, `CLAUDE.md` | the production run and drills |

`drift` waits for PR 3 for the same reason as in spec 002: before the first run, everything would be a difference.

**Owner steps**: O0 before PR 2: confirm terra's three test mails reached the inbox (terra proof 0012, row 2). O1
create the secrets file. O2 start each uat run. O3 to O5 approve each production run and drill by name. O6 ask terra
to switch the heartbeat on.

**Rollback**: revert the PR and run the workflow again. Reverting PR 2 does not remove the containers: removing the
monitoring is a change that says so (`state: absent` for the project, then the volumes, agreed with the owner). If
the firewall change in PR 1 cuts anything, revert and run `server` (tested on uat first). No app or data depends on
monitoring, so a broken stack harms nothing but visibility. terra's alarms, site monitors and the outside heartbeat
keep reporting.

## Complexity Tracking

No violation to justify. One accepted risk is recorded in research.md R3: the collector mounts the Docker socket,
which gives it control of the host.
