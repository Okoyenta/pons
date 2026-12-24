# Implementation Plan: Server Base

**Branch**: `002-server-base` | **Date**: 2026-12-16 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/002-server-base/spec.md`

## Summary

Five Ansible roles turn terra's bare servers into safe hosts: `base`, `firewall`, `docker`, `caddy` and
`cloudflared_upgrade`. One playbook applies them to one server at a time and checks each before the next. A
required status on every pull request stops a server-level change from merging until a new uat server has taken
it twice, rebooted and passed. Production runs show a preview before the owner approves. A daily dry run opens
an issue when the servers and the repository differ.

## Technical Context

**Language/Version**: Ansible (ansible-core 2.22.1) on Python 3.13; Python and Bash for scripts

**Primary Dependencies**: on the servers: nftables, unattended-upgrades and systemd-timesyncd from Ubuntu 24.04; Docker
29.10.2, containerd 2.4.3 and Compose 5.8.1; Caddy 2.11.9; cloudflared 2026.12.0. No new Ansible collection

**Storage**: none. 2 GB of swap and up to 500 MB of logs per server

**Testing**: `unittest` for scripts, the firewall file and play order; the `uat` test run; the proofs in
[quickstart.md](quickstart.md)

**Target Platform**: Ubuntu 24.04 aarch64, 1 core and 6 GB; GitHub-hosted `ubuntu-24.04` runners

**Project Type**: infrastructure configuration

**Performance Goals**: uat test within 45 minutes; login back within 5 minutes of a reboot

**Constraints**: the run's own connection goes through the tunnel and firewall it changes; public logs; no
inbound ports; 0 USD

**Scale/Scope**: 2 production servers and 1 throwaway server

No open clarification remains. Six points need a real run to settle ([research.md](research.md), verify list).

## Constitution Check

*GATE: passed before Phase 0 and again after Phase 1, with one exception.*

| # | Gate | Result |
|---|---|---|
| 1 | Everything in the repository; idempotent (I) | Pass. uat fails if a second run changes anything. The daily check starts here |
| 2 | Images by digest (II) | Pass. No service runs as a container. uat's test container is pinned by digest. Packages have exact versions |
| 3 | Deploy path, health checks, uat run (III) | Pass. uat before merge, enforced; preview before approval; `app` then `workers`. PR 1 changes no server, so it needs no uat run |
| 4 | Staging and prod stay apart (IV) | Pass. Caddy runs outside containers, so it joins neither network. uat gets no prod key |
| 5 | Secrets (V) | Pass. The tunnel token is never read. Containers cannot borrow the server's cloud identity |
| 6 | Nothing public; `cloudflared` untouched (VI) | Pass. Only SSH listens beyond the server, limited to the private network. Package only for `cloudflared`, compared before and after |
| 7 | Data backed up (VII) | Not applicable: no data |
| 8 | Memory and cost (VIII) | Pass. Within the existing system share; measured after a day. 0 USD |
| 9 | Metrics, alerts, runbook (IX) | **Exception**: no metrics, logs or alerts until brief 3. Runbook entries are included |
| 10 | Nothing that is terra's (X) | Pass. Key list and network range copied by pull request. Linked: site monitors, proof 0011 row 20 |
| 11 | Smallest solution (XI) | Pass. No new collection; each role has one job; the problem behind each choice is in research.md |

## Project Structure

### Documentation (this feature)

```text
specs/002-server-base/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/commands.md
├── checklists/requirements.md
└── tasks.md              # from /speckit-tasks
```

### Source (repository root)

```text
.github/workflows/
├── server.yml                      # new: uat test; production preview and apply
├── uat-required.yml                # new: the merge gate
└── drift.yml                       # new: daily comparison
inventory/group_vars/
├── env_prod.yml  env_uat.yml       # new: login keys, network range
└── role_app.yml  role_workers.yml  role_uat.yml   # new: reboot time, web proxy or not
playbooks/
├── server.yml                      # new
├── tasks/                          # new: server-checks.yml, new-login.yml
├── uat-before.yml  uat-after.yml   # new
└── connect.yml                     # reports more facts
roles/                              # new; each with a README
├── base/                           # SSH, keys, updates, logs, time, swap
├── firewall/
├── docker/
├── caddy/                          # with the holding page
└── cloudflared_upgrade/
scripts/
├── run-playbook.sh                 # passes Ansible options on
├── run_report.py                   # new
└── server-level-paths.txt          # new
tests/                              # run report, gate paths, firewall rules, play order, queues
docs/
├── runbook.md  github-settings.md  # updated
└── proofs/0002-server-base.md      # new
```

**Structure Decision**: the build guide's layout and role names. The guide is corrected where this plan differs:
Caddy and `cloudflared` sources, the firewall's container rules, and the registry login, which is brief 6's.

**Order within a server**: `base`, `firewall`, new login, `docker`, `caddy`, `cloudflared_upgrade`, new login,
reboot if asked, checks. The firewall comes before anything that listens.

## Delivery

| PR | Content | Needs first |
|---|---|---|
| 1 | Gate, `server.yml` without roles, checks, run report, `connect` facts. No server change | nothing |
| | `uat-tested` becomes required on `main` | PR 1 merged; owner (O1) |
| | Facts read from production; V1 to V4 settled | PR 1 merged |
| 2 | The five roles, key lists, uat tests, runbook, the constitution's exception (1.1.4) | a uat run from its last commit (O2) |
| | Production run with reboot | PR 2 merged; owner's approval (O3) |
| 3 | Daily comparison, proof results, guide, memory budget, README, `CLAUDE.md` | the production run |

The drift check waits for PR 3 because before the production run everything would be a difference.

**Rollback**: revert the pull request, test the revert on uat, run production again. A revert does not uninstall
what a role installed; removing something needs a change that says so. If login through the tunnel is lost, use
terra's `bastion-break-glass`. If a server cannot be repaired, terra replaces it and `server.yml` sets it up again:
nothing on these servers holds data yet.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| IX: Docker, Caddy and the base run without metrics, logs or alerts | Monitoring runs on these hosts, so they must exist first. Recorded as an Active Exception that ends with brief 3 | Building monitoring here would merge two briefs. Until then terra's alarms (server, CPU, memory, tunnel) and its two site monitors cover the worst cases |
