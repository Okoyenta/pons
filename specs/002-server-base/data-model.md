# Data Model: Server Base

No database. These are the settings and records this work adds.

## Server settings

| Setting | Where | Value | Rule |
|---|---|---|---|
| Login keys | `inventory/group_vars/env_prod.yml`, `env_uat.yml` | name and public key | must include `owner` and the key the run uses; no other key survives on the server |
| Private network range | the same files | prod `10.10.0.0/16`, uat `10.20.0.0/16` | terra's output `vcn_cidr`, copied by pull request |
| Reboot time, UTC | `role_app.yml`, `role_workers.yml`, `role_uat.yml` | `04:00`, `04:30`, `04:00` | outside 02:00 to 03:30 and Sunday 05:00 to 07:00; production servers at least 30 minutes apart |
| Web proxy on this server | the same files | yes on `app` and uat, no on `workers` | |
| Software versions | each role's `defaults/main.yml` | research.md R8 to R10 | exact; tunnel software also has its SHA-256, and the previous version with its own |
| Swap, log limits | `roles/base/defaults/main.yml` | 2 GB; 500 MB; 3 × 10 MB per container | |

## Server-level paths

`scripts/server-level-paths.txt`, one prefix per line: the five roles, `playbooks/server.yml`,
`playbooks/tasks/`, the two uat playbooks, `inventory/`, `ansible.cfg`, `requirements.txt`,
`requirements.yml`, the scripts these use, `.github/workflows/server.yml`, `uat-required.yml` and the list itself.

## Test status (`uat-tested`, on a commit)

| From | Event | To |
|---|---|---|
| none | pull request opened or updated, no server-level path | success, "not server-level" |
| none | the same, with a server-level path | failure, "needs a uat run" |
| failure | uat run passed on a new server, branch holds `main`'s server-level changes | success, "passed on uat", linked to the run |
| failure | uat run failed, or did not count | unchanged |
| success, "passed on uat" | pull request checked again at the same commit | unchanged |

A new commit starts again at "none".

## Difference report (GitHub issue, label `drift`)

| Field | Content |
|---|---|
| Title | "Servers differ from the repository" |
| Body | date, link to the run, each server with its differing or failed tasks, link to the runbook. No file contents |
| Assignee | the owner |
| States | open → further findings as comments → closed by the owner. At most one open |
