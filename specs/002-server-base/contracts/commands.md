# Contract: commands, workflows and what later briefs can rely on

Adds to spec 001's `contracts/commands.md`; its rules for scripts still hold.

## Workflows

| Workflow | Starts | Inputs | Jobs (GitHub environment) | Queue |
|---|---|---|---|---|
| `server.yml`, `uat` | by hand, any branch | `target` | `test` (`uat`), then `record` (none) | `servers-uat` |
| `server.yml`, `prod` | by hand, `main` | `target`, `reboot` | `preview` (`staging`), then `apply` (`prod`, owner approves) | `servers-prod` |
| `uat-required.yml` | every pull request | none | one (none); never checks out the pull request | newest per pull request |
| `drift.yml` | daily 08:23 UTC, or by hand from `main` | none | `compare` (`staging`), then `report` (none) | `servers-prod` |

- Jobs that can write to GitHub (statuses, issues) hold no server credential, and the other way round.
- `main` requires `checks` and `uat-tested`.

### What the `uat` test does, in order

1. Note whether the server is new and whether the branch holds `main`'s server-level changes.
2. Install the previous tunnel software, to rehearse the upgrade.
3. Preview.
4. Set up.
5. Set up again: 0 changes, or it fails.
6. Reboot and run every check.
7. Container and firewall tests: a port published without an address, a container trying the server's cloud
   identity, a container trying a port on the server.
8. `record` sets `uat-tested`, only if step 1 was yes twice and everything passed.

## Scripts

| Command | Exit 0 means | Other |
|---|---|---|
| `scripts/run-playbook.sh <target> <playbook> [ansible options]` | it succeeded on every expected server | options are new; the first two arguments are as before |
| `scripts/run_report.py <log>` | the run finished with 0 changes; prints a table of servers and tasks | 1: failed or incomplete. 2: wrong usage. 3: finished with changes |
| `scripts/compare.sh <target> [ansible options]` | no difference; writes the result to the summary | as `run_report.py` |
| `scripts/uat-test.sh` | the whole uat test passed; says whether it counts | |
| `<names> \| scripts/server_level.py` | always; prints the names that are server-level | |

## Playbooks

| Playbook | Does |
|---|---|
| `server.yml` | sets up every server of the target, one at a time, checks it, and reboots it when `reboot=true` |
| `tasks/server-checks.yml` | the checks of FR-025, read-only. Included by `server.yml`; also part of the drift check |
| `uat-before.yml`, `uat-after.yml` | steps 1, 2 and 7 above. Refuse any target but `uat` |
| `connect.yml` | as before, and now reports listening services, firewall, time service, tunnel version and memory |

`server.yml` accepts `uat` and `prod`. It accepts `staging` only as a preview, and refuses `dev` always.

## Failure messages

| Step | Message contains |
|---|---|
| Wrong target | `target:` what is allowed |
| Key list | `keys:` which required key is missing |
| After a change | `login:` the server, and "no new login after the change" |
| Checks | `check:` the server, which check, what was found |

Each names its entry in `docs/runbook.md`.

## What later briefs can rely on

- Docker and Compose on `app`, `workers` and uat. A port without an address is local to the server.
- To let another server in the private network reach a port (brief 4's PostgreSQL), add it to the firewall's
  forwarding rules. That is a server-level change.
- A container cannot reach services on the server itself, nor the server's cloud identity.
- Caddy on `app` at `127.0.0.1:80`. An unknown name gets 404. Adding a site is a change to the Caddy role.
- Logs are in the journal and in Docker's own files. There is no `/var/log/syslog`.

## Contract with terra

Relied on: the tags, `ssh-<role>` names and tunnel routes as before; `vcn_cidr`; the public keys in
`stacks/*/keys/`; cloud-init installing `cloudflared` with its service file and `/etc/cloudflared/tunnel.env`.
A change to any of these is a linked change.
