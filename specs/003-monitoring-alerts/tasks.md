---
description: "Tasks for Monitoring and Alerts"
---

# Tasks: Monitoring and Alerts

**Input**: Design documents from `/specs/003-monitoring-alerts/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/alerts.md](contracts/alerts.md), [contracts/network.md](contracts/network.md), [contracts/workflow.md](contracts/workflow.md), [quickstart.md](quickstart.md)

**Tests**: included. The plan asks for them (rule tests, routing, firewall, log safety, digests and limits), because a
rule that never fires or a leaked credential would fail silently, which is what this work exists to prevent.

**Organization**: one phase per user story. The work ships in three pull requests (plan.md, "Delivery"): PR 1 is
Phase 2's firewall part, PR 2 is Phases 2 (rest) to 8, PR 3 is Phase 10. Checkpoints mark each.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, nothing unfinished it depends on)
- **[Story]**: the user story it serves (spec.md)
- **(owner)**: only the owner can do it, or it needs the owner's approval first, each time
- "Step N" is the numbered step in quickstart.md. Results go in `docs/proofs/0003-monitoring.md`
- "Data-model `X.y`" cites the entity and field in data-model.md that holds the canonical rule

---

## Phase 1: Setup

**Purpose**: tools, collections and the one owner input the stack needs

- [X] T001 (owner) Confirm terra's three test mails reached the inbox, not spam (terra proof 0012, row 2); record it in `docs/proofs/0003-monitoring.md` (quickstart step 1). Stop here if they went to spam
- [X] T002 [P] Add `community.docker` and `community.sops`, pinned, to `requirements.yml`, with a comment naming spec 003
- [X] T003 [P] Add `promtool` (Prometheus release tarball) and `amtool` plus the `alertmanager` binary (Alertmanager release tarball) to the `checks` mode of `scripts/install-tools.sh`, each pinned by version and SHA-256, in the same versions as the images chosen in T019
- [X] T004 Write runbook entry `monitoring-secrets` in `docs/runbook.md`: how the owner creates or changes `secrets/prod.sops.yaml` (research.md R14) without showing the values, and that a change takes effect at the next `monitoring` run
- [X] T005 (owner) Create `secrets/prod.sops.yaml` on a laptop with data-model `Secrets file.alert_mail_to` and `Secrets file.grafana_admin_password` (research.md R14); following the runbook entry from T004, and the agent never sees the values. `scripts/check_secrets.py` must pass

---

## Phase 2: Foundational

**Purpose**: the network path from `app` to `workers`, the secrets path, and an empty stack that runs. Every story
builds on these

### PR 1: firewall and journal (server-level)

- [X] T006 Add a first play to `playbooks/server.yml` that reads every server's network facts, so that `workers`' firewall can admit `app`'s current address (research.md R9: terra's `server_private_ips` is not copied, because terra replaces servers)
- [X] T007 Add `monitoring_receiver_ports` (12346 metrics, 12347 logs) to `inventory/group_vars/all.yml`, `monitoring_senders` (app's address from facts) to `role_workers.yml`, `monitoring_senders: ["{{ private_network }}"]` to `role_uat.yml`, and an empty default in `all.yml` (contracts/network.md, variable table)
- [X] T008 Extend `tests/test_firewall_rules.py`: rendered for prod `workers`, `incoming` accepts the two receiver ports from the senders only; rendered for every server, `forwarded` drops container traffic to the receiver ports before the outside-interface drop; rendered for uat, the receiver rule uses the private network; an empty address or sender list renders no accept rule and fails the template. Confirm the new cases fail before T009
- [X] T009 Add both rules to `roles/firewall/templates/firewall.nft.j2` per contracts/network.md "Firewall changes", each with a comment naming spec 003; update `roles/firewall/README.md`
- [X] T010 Extend `playbooks/tasks/server-checks.yml` so that on `workers` exactly the two receiver ports may listen beyond `127.0.0.1` besides SSH (contracts/network.md), and add tests of the sender settings to `tests/test_server_settings.py`
- [X] T011 [P] Add `no_target_syslog = True` to `ansible.cfg`, with a comment: the journal is now collected (research.md R13)
- [X] T012 Open PR 1 "Let app send monitoring data to workers, and keep module arguments out of the journal"; `scripts/checks.sh` passes
- [X] T013 (owner) Run `server` on uat from PR 1's branch; expect a pass, 0 changes on the second run and `uat-tested` green (step 4). Merge
- [X] T014 (owner) Run `server` on prod; preview shows only the new firewall lines; approve; tunnel logins work (step 5)

**Checkpoint**: PR 1 is live. `app` can reach `workers`' receiver ports; nothing else can

### PR 2 foundations: vault reader, role, playbook, workflow

- [X] T015 [P] Write `tests/test_read_secret.py` with a fake client, as `tests/test_read_access_token.py` does: prints the secret's JSON to standard output only; a missing secret, bad JSON or cloud error prints the secret's name and the status, never a value; writes no file. Confirm it fails before T016
- [X] T016 Move the vault-reading code of `scripts/read_access_token.py` into `scripts/vault.py` (fetch by name, from the target's vault in `inventory/group_vars/all.yml`), keep `read_access_token.py`'s behaviour and tests unchanged, and write `scripts/read_secret.py <target> <secret-name>` on it (contracts/workflow.md "Secret handling")
- [X] T017 [P] Write `tests/test_monitoring_playbook.py`: `playbooks/monitoring.yml` imports `expected-servers.yml` first; refuses targets other than `prod`, and `staging` unless in check mode; refuses a `drill` outside `none`, `service-down`, `sender-stopped`, `mail-broken`, `rebuild`; one server at a time, sorted, stop on any error; every task that reads, holds or writes a secret has `no_log: true`, and every one that writes a secret file also has `diff: false` and is skipped in check mode
- [X] T018 Write `playbooks/monitoring.yml` per contracts/workflow.md "Playbook": checks, then the `localhost` play that reads `pons-alert-mail-smtp` and `pons-betterstack-heartbeat` with `scripts/read_secret.py` and decrypts `secrets/prod.sops.yaml` with `community.sops` (data-model `Vault secrets`, `Secrets file`), then the server play importing `monitoring`
- [X] T019 Create `roles/monitoring/defaults/main.yml`: the five images by index digest, each checked to hold `linux/arm64` (research.md R1), with version comments; the memory table of research.md R11 (`mem_limit`, `GOMEMLIMIT`); retention and limits of R10; `monitoring_test_alert_hour: 6`; scrape and evaluation interval 60 s
- [X] T020 Add `monitoring_stack: true` and `monitoring_expected_units` (docker, containerd, pons-firewall, cloudflared) to `inventory/group_vars/role_workers.yml`, and `monitoring_stack: false` with the same units plus caddy to `role_app.yml` (data-model `Expected service`). uat gets neither: the playbook never targets it
- [X] T021 [P] Write `tests/test_monitoring_compose.py`: renders `roles/monitoring/templates/compose.yml.j2` for `app` and `workers`; `app` has only `alloy`; every image is `name@sha256:…`; every service has `mem_limit` and, for Go programs, `GOMEMLIMIT` below it; every published port is on `127.0.0.1`; `alloy` uses the host network; Grafana's `/var/lib/grafana` is a tmpfs within its limit; project name `monitoring`
- [X] T022 Write `roles/monitoring/templates/compose.yml.j2` per research.md R2, R3, R11 and contracts/network.md "Listeners added": mounts for Alloy, named volumes for Prometheus and Loki, health checks where the image has a tool (R17, V1)
- [X] T023 Write the Alloy templates `roles/monitoring/templates/alloy-app.alloy.j2` and `alloy-workers.alloy.j2`: unix exporter with `systemd` and `textfile` (`/var/lib/pons/metrics`), cadvisor, journal and Docker logs; relabel to data-model `Label set` only (`server`, `env`, `project`, `service`, `unit`, `source`, `level`, `job`), with the project-to-`env` map; `app` sends to the receiver; `workers` receives on the two ports of its private address and writes to `127.0.0.1` Prometheus and Loki
- [X] T024 [P] Write `tests/test_monitoring_labels.py`: reads both Alloy templates and fails if any label outside data-model `Label set` can survive relabelling, or if the project-to-`env` map differs from data-model `Label set.env`
- [X] T025 Write `roles/monitoring/templates/prometheus.yml.j2` (remote-write receiver on, scrape of the stack's own parts, rule files, Alertmanager on the Compose network) and `roles/monitoring/templates/loki.yml.j2` (single binary, filesystem, retention and limits per research.md R10)
- [X] T026 Write `roles/monitoring/tasks/main.yml` and its files: folders, `/var/lib/pons/metrics/`, configs, Compose project up with `community.docker.docker_compose_v2`, health wait (polling ready pages from the host where an image has no tool), then the checks of contracts/workflow.md step 5 (data from every production server, Grafana healthy). Handlers in `roles/monitoring/handlers/main.yml` reload Prometheus and Alertmanager, restart the others
- [X] T027 Write `.github/workflows/monitoring.yml` per contracts/workflow.md: `preview` in `staging`, `apply` in `prod`, queue `servers-prod`, both through `scripts/run-playbook.sh`, `SOPS_AGE_KEY` in `apply` only, the run report in the summary, `run-name` naming the drill. `tests/test_workflow_queues.py` must pass unchanged
- [X] T028 [P] Write `roles/monitoring/README.md`: what runs where, the accepted Docker-socket risk (research.md R3), the files it writes, and how later briefs add their expected file

**Checkpoint**: the stack and collectors run, data from both servers arrives, nothing is alerted yet

---

## Phase 3: User Story 1 - The owner is emailed when something breaks (Priority: P1) 🎯 MVP

**Goal**: memory, disk, service and server faults reach the owner by email with severity and a runbook link

**Independent Test**: the `service-down` drill mails a critical alert with a working runbook link, then a resolved mail (step 11)

### Tests for User Story 1

- [X] T029 [P] [US1] Write `roles/monitoring/files/rules/hosts.test.yml` for `promtool test rules`: each of `MemoryHigh`, `DiskFilling`, `DiskAlmostFull`, `ServiceDown`, `ServiceRestarting`, `ServerNotReporting` fires on a sample past its threshold and `for`, and stays silent just under it (contracts/alerts.md "Rules", research.md R6)
- [X] T030 [P] [US1] Write `tests/test_alert_rules.py`: every rule in `roles/monitoring/files/rules/` has data-model `Alert rule.alert` unique, `Alert rule.labels.severity` and `Alert rule.annotations.runbook` naming an existing `## ` entry of `docs/runbook.md`, and `Alert rule.annotations.summary` using only data-model `Label set` labels; every rule file has a test file; `ServerNotReporting` names exactly the roles of `server_sets.prod` in `inventory/group_vars/all.yml`

### Implementation for User Story 1

- [X] T031 [US1] Write `roles/monitoring/files/rules/hosts.yml` with the six rules, thresholds per contracts/alerts.md, `ServiceDown` and `ServiceRestarting` built on data-model `Expected service` (`pons_expected_unit`, `pons_expected_container`)
- [X] T032 [US1] Write the expected files from `roles/monitoring/templates/expected-host.prom.j2` and `expected-monitoring.prom.j2` into `/var/lib/pons/metrics/` (data-model `Expected service`), atomically, mode 0644
- [X] T033 [US1] Write `roles/monitoring/templates/alertmanager.yml.j2` with the `owner` email receiver (smarthost, `require_tls`, `auth_password_file`, `from` from data-model `Vault secrets`, `to` from `Secrets file.alert_mail_to`) and a default route; tasks writing the SMTP user and password files (mode 0400, Alertmanager's user, `no_log`, `diff: false`, skipped in check mode) in `roles/monitoring/tasks/secrets.yml`
- [X] T034 [US1] Write `roles/monitoring/files/mail.tmpl`: subjects and body per contracts/alerts.md "Mail", runbook link `https://github.com/Okoyenta/pons/blob/main/docs/runbook.md#<entry>`, a link to the `overview` dashboard, nothing outside data-model `Label set`
- [X] T035 [US1] Add the `service-down` drill to `roles/monitoring/tasks/drills.yml`: writes `drill.prom` (data-model `Expected service`), removed by any run with `drill: none` (research.md R16)
- [X] T036 [US1] Add runbook entries `memory-high`, `disk-filling`, `service-down`, `service-restarting`, `server-not-reporting` to `docs/runbook.md`: what it means, what to check, what to do, each through a playbook or a PR

**Checkpoint**: alerts reach the owner by mail

---

## Phase 4: User Story 2 - Monitoring cannot fail silently (Priority: P1)

**Goal**: a stopped stack, failed mail or spam filing all reach the owner by a route outside this monitoring

**Independent Test**: `sender-stopped` and `mail-broken` drills each bring Better Stack's mail; the daily test mail arrives (steps 13 to 15)

### Tests for User Story 2

- [X] T037 [P] [US2] Write `roles/monitoring/files/rules/self.test.yml`: `Watchdog` always fires; `MailFailing` fires when every mail in 10 minutes failed and not when one succeeded or none was tried; `DailyTestAlert` fires only in its 10 minutes; `MonitoringPartDown` and `RulesFailing` fire past their `for`
- [X] T038 [P] [US2] Write `tests/test_alertmanager_log_safety.py`: renders `alertmanager.yml.j2` with made-up values, runs the pinned `alertmanager` binary from T003 for 90 seconds with a `url_file` holding a marker address at a host that cannot answer, and fails if the marker, its path or the made-up SMTP password appears in its output (research.md R8). Skips itself, with a message, when the binary is missing
- [X] T039 [P] [US2] Write `tests/test_alertmanager_routes.py`: runs `amtool check-config` on the rendered config, and `amtool config routes test` so that `Watchdog` goes to `heartbeat`, `DailyTestAlert` and `TestAlert` to the test route, everything else to `owner`

### Implementation for User Story 2

- [X] T040 [US2] Write `roles/monitoring/files/rules/self.yml`: `Watchdog`, `MailFailing`, `DailyTestAlert` (hour from `monitoring_test_alert_hour`, rendered), `MonitoringPartDown`, `RulesFailing` (contracts/alerts.md)
- [X] T041 [US2] Add to `alertmanager.yml.j2` the `heartbeat` webhook receiver with `url_file`, its route (0 s, 1 m, 1 m, no resolved), the test route (24 h repeat, no resolved) and the inhibition `MailFailing` → `Watchdog`; write the heartbeat file in `roles/monitoring/tasks/secrets.yml` (mode 0400, `no_log`, `diff: false`, skipped in check mode)
- [X] T042 [US2] Add the `test_mail` step to `roles/monitoring/tasks/main.yml`: after the run, post one `TestAlert` to Alertmanager on `127.0.0.1:9093` (contracts/workflow.md)
- [X] T043 [US2] Add the `sender-stopped` and `mail-broken` drills to `roles/monitoring/tasks/drills.yml` (research.md R16); `mail-broken` changes only the smarthost port, never a secret
- [X] T044 [US2] Add runbook entries `monitoring-silent` (how to tell "monitoring down" from "mail failing": `MailFailing` in Grafana, Alertmanager's state), `mail-failing`, `test-mail-missing`, `monitoring-part-down`, and `monitoring-credential-rotated` (re-run with `test_mail`, then tell terra's owner: alert-mail contract item 6) to `docs/runbook.md`

**Checkpoint**: silence and mail failure reach the owner from outside

---

## Phase 5: User Story 3 - One fault does not flood the inbox (Priority: P1)

**Goal**: few mails per fault: grouped by server, repeated every 4 hours at most, follow-on alerts held back

**Independent Test**: several alerts on one server arrive in one mail, and a 24-hour fault sends at most 8 (SC-007)

- [X] T045 [P] [US3] Extend `tests/test_alertmanager_routes.py`: the default route groups by `server` with 1 m, 5 m, 4 h; `ServerNotReporting` inhibits other alerts with the same `server`; a short Python count over the route's timings gives at most 8 mails for a 24-hour fault
- [X] T046 [US3] Set the default route's grouping and timings and the `ServerNotReporting` inhibition in `roles/monitoring/templates/alertmanager.yml.j2` (contracts/alerts.md "Routing")

**Checkpoint**: the three P1 stories are written; the MVP is complete

---

## Phase 6: User Story 4 - The team reads dashboards that only the team can open (Priority: P2)

**Goal**: Grafana behind Access and its own login, with both servers, both environments and searchable logs

**Independent Test**: a private window gets the Access login first, then Grafana's; dashboards show both servers (step 9)

- [X] T047 [P] [US4] Write `tests/test_dashboards.py`: every file in `roles/monitoring/files/dashboards/` is valid JSON with no `id`, a fixed data-model `Dashboard.uid` from its table, data sources only by the fixed uids `prometheus`, `loki`, `alertmanager`, and an `env` variable where its data has that label
- [X] T048 [US4] Write `roles/monitoring/templates/grafana.ini.j2` per research.md R12: `127.0.0.1:3000`, `root_url` the public address, secure cookies, sign-up, anonymous access, Gravatar, reporting, update checks and plugin installs off
- [X] T049 [US4] Write Grafana's env file task in `roles/monitoring/tasks/secrets.yml` from data-model `Secrets file.grafana_admin_password` (mode 600, root, `no_log`, `diff: false`, skipped in check mode)
- [X] T050 [P] [US4] Write `roles/monitoring/files/provisioning/datasources.yml` (Prometheus, Loki, Alertmanager with the fixed uids) and `dashboards.yml` (`allowUiUpdates: false`)
- [X] T051 [P] [US4] Write `roles/monitoring/files/dashboards/overview.json` per data-model `Dashboard` (uid `overview`)
- [X] T052 [P] [US4] Write `roles/monitoring/files/dashboards/containers.json` (uid `containers`)
- [X] T053 [P] [US4] Write `roles/monitoring/files/dashboards/logs.json` (uid `logs`)
- [X] T054 [P] [US4] Write `roles/monitoring/files/dashboards/monitoring.json` (uid `monitoring`), with mails sent and failed and heartbeat sends

**Checkpoint**: dashboards are written

---

## Phase 7: User Story 5 - Dashboards and alert rules come from the repository (Priority: P2)

**Goal**: rules and dashboards are checked in CI, and a rebuilt stack is identical

**Independent Test**: the `rebuild` drill leaves the same dashboards and rules; a second run reports 0 changes (step 19)

- [X] T055 [US5] Add to `scripts/checks.sh` a check "alert rules" running `promtool check rules` and `promtool test rules` on `roles/monitoring/files/rules/`, rendering templated rule files with test values first
- [X] T056 [US5] Add the `rebuild` drill to `roles/monitoring/tasks/drills.yml`: Compose project down with its volumes on `workers`, then the normal deploy (research.md R16); refused unless `drill` is exactly `rebuild`
- [X] T057 [US5] Add runbook entry `monitoring-rebuild` to `docs/runbook.md`: when, the owner's agreement, the `rebuild` drill, what is lost (15 days of metrics, 7 of logs)

**Checkpoint**: everything the stories need is in the repository and checked

---

## Phase 8: User Story 6 - Monitoring stays within its limits (Priority: P3)

**Goal**: 15 days of metrics, 7 of logs, at most 10 GB, within the planned memory

**Independent Test**: after 16 days, nothing older than retention and data ≤ 10 GB; after 7 days, memory within limits (steps 17, 18)

- [X] T058 [P] [US6] Write `roles/monitoring/files/rules/limits.test.yml`: `LogsDropped` and `MonitoringDataLarge` fire past their thresholds and `for`, silent under them
- [X] T059 [US6] Write `roles/monitoring/files/rules/limits.yml` with `LogsDropped` and `MonitoringDataLarge` (on `pons_directory_bytes`, data-model `Directory size`)
- [X] T060 [US6] Write the size timer on `workers` in `roles/monitoring/tasks/size.yml` (systemd service and timer, every 15 minutes, writing `/var/lib/pons/metrics/size.prom` atomically) and add its unit to `host.prom` only as a timer that must have run (no new rule)
- [X] T061 [US6] Extend `tests/test_monitoring_compose.py`: the stack's `mem_limit` on `workers` totals 1,344 MB or less; Prometheus has both retention flags; Loki's config has `retention_period: 168h` and the ingestion limits of research.md R10
- [X] T062 [US6] Add runbook entries `logs-dropped` and `monitoring-data-large` to `docs/runbook.md`

**Checkpoint**: everything in PR 2 is written

---

## Phase 9: Ship PR 2 and prove it

**Purpose**: uat for the inventory change, then production, then the drills

> As built (PR 2): rule tests are in `roles/monitoring/files/rule-tests/`; the drills are in `tasks/main.yml`, the
> stack's files in `tasks/stack.yml` and the checks in `tasks/checks.yml`, not `drills.yml`; one Alloy template
> serves both servers; Grafana's settings are a plain `files/grafana.ini`; the mail login, owner's address and
> heartbeat address are one secret file (contracts/workflow.md); `DailyTestAlert`'s hour is written in the rule.

- [X] T063 Run `scripts/checks.sh`; open PR 2 "Run monitoring on app and workers, with mail alerts and the outside heartbeat", stating the rollback (plan.md)
- [X] T064 (owner) Run `server` on uat from PR 2's branch (inventory and requirements changed); expect a pass and `uat-tested` green (step 6). Merge
- [X] T065 (owner) Run `monitoring` with `drill: none`; read the preview; approve. Expect data from both servers and `Watchdog` firing; record V1, V2, V6. Run it again: 0 changes (steps 7, 8)
- [ ] T066 [US4] (owner) Check Access then Grafana's login, 3 tries, and both servers in `overview` and `logs` (step 9); check the receiver cannot be reached from containers (step 10)
- [X] T067 [US1] (owner) `drill: service-down`, then `drill: none`; record the mails' times and runbook link (step 11, SC-001)
- [ ] T068 [US2] (owner) After 24 hours of signals, ask terra to switch the heartbeat on (terra spec 009 PR 3, SC-012). Then `drill: sender-stopped` and `drill: mail-broken`, each followed by `drill: none`; record Better Stack's mails and times (steps 12 to 14, SC-002, SC-003)

**Checkpoint**: the stack runs in production and alerts have been proven end to end

---

## Phase 10: Polish (PR 3)

- [X] T069 Extend `scripts/compare.sh` to compare `playbooks/monitoring.yml` after `playbooks/server.yml`, a failure in either counting as "could not compare", and update `tests/` for it; `drift` then covers monitoring (research.md R15)
- [ ] T070 [US2] (owner) Record 7 days of the daily test mail in the inbox (step 15, SC-008) and the mail count (step 16, SC-007)
- [ ] T071 [US6] After 7 days, record each container's peak memory and Alloy's against the system share (V4, SC-010); correct the memory budget in `pons Infrastructure Repository Build Guide.md` if it does not fit; record a day's log volume against the limit (V5)
- [ ] T072 [US5] (owner) `drill: rebuild`, then compare dashboards and rules with the repository (step 19, SC-006)
- [ ] T073 Search 7 days of Loki, every run log and summary of this work, its PRs and the repository for the three credentials and the heartbeat address's path, as proof 0002 row 13 did (step 20, SC-005, V3)
- [ ] T074 [US6] After 16 days, record the oldest metric and log and the data size (step 18, SC-011)
- [X] T075 Close the Principle IX Active Exception in `.specify/memory/constitution.md` (version 1.1.5, PATCH, with the date)
- [X] T076 [P] Update `pons Infrastructure Repository Build Guide.md`: one `monitoring` role instead of five folders, Alloy's receiver on `workers`, Grafana without a database to back up (and drop its weekly backup row), the memory budget with Alloy
- [X] T077 [P] Update `README.md` (the `monitoring` workflow and its drills) and the "Current state" of `CLAUDE.md`
- [X] T078 Write `docs/proofs/0003-monitoring.md` with every step's result and run link, and open PR 3 "Record the proofs of monitoring and compare it daily"

---

## Dependencies & Execution Order

- **Phase 1**: T001 and T005 before T065 (no mail is sent before the owner trusts the inbox; the stack needs the secrets file). T004 before T005, on PR 2's branch so the owner can follow it.
- **Phase 2**: PR 1 (T006 to T014) must be live in production before T065. T015 to T028 block every story.
- **US1 (Phase 3)**: after Phase 2. MVP.
- **US2 (Phase 4)**: after T033 (the receiver it adds to). Independent of US3.
- **US3 (Phase 5)**: after T033. Its test extends T039's file, so after T039.
- **US4 (Phase 6)**: after Phase 2 only.
- **US5 (Phase 7)**: after US1 and US2 (it checks their rules); T056 after T035.
- **US6 (Phase 8)**: after Phase 2; T061 after T021.
- **Phase 9**: after Phases 3 to 8. **Phase 10**: after Phase 9; T074 waits 16 days.

## Parallel examples

- Phase 1: T002 and T003 together.
- Phase 2: T015, T017, T021, T024 and T028 together once PR 1 is merged; T011 alongside T006 to T010.
- US1: T029 and T030 together, then T031 to T034.
- US2: T037, T038 and T039 together.
- US4: T047, T050 and T051 to T054 together; T048 and T049 in sequence.
- Across stories: US4 and US6 can be written alongside US1 to US3.

## Implementation strategy

1. **MVP**: Phases 1 to 5 (US1 to US3) give mail alerts that cannot fail silently and do not flood. Even unshipped,
   they are one PR with Phases 6 to 8, since dashboards and limits are needed before production: the plan keeps PR 2
   whole.
2. **Ship**: PR 1, then PR 2, then the drills one at a time, each approved by the owner by name.
3. **Close**: PR 3 after the 7- and 16-day observations, with the proofs and the exception ended.

## Phase 11: Convergence

- [X] T079 Add the automatic-update units (`apt-daily.timer`, `apt-daily-upgrade.timer`, `unattended-upgrades.service`) to `monitoring_expected_units` in `inventory/group_vars/role_app.yml` and `role_workers.yml`, and extend `tests/test_monitoring_labels.py` or a new test so that every service spec 002 installs is expected on both servers per FR-001 (partial). As built: the two timers only; `unattended-upgrades.service` is left out because the base role does not keep it running
- [X] T080 Add a `service` variable (and `unit` for journal lines) to `roles/monitoring/files/dashboards/logs.json`, and a row with the monitoring's own health (parts answering, mail failures, heartbeat sends) to `overview.json`; extend `tests/test_dashboards.py` to require `service` on `logs` per FR-015 (partial)
- [X] T081 Inspect the pinned Grafana and Alloy images for a health tool (research.md V1, R17) without Docker, by reading their image config and layers from the registry; add Compose `healthcheck`s for those that carry one in `roles/monitoring/templates/compose.yml.j2`, extend `tests/test_monitoring_compose.py`, and record V1 in research.md per Constitution III and plan: health checks (partial)
- [X] T082 Add a runbook entry `monitoring-maintenance` to `docs/runbook.md` for planned work longer than 5 minutes (accept the alert, or ask terra's owner to pause the heartbeat), linked from `monitoring-silent` step 4, per FR-028 (partial)
