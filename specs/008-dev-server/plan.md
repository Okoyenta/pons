# Implementation Plan: Dev server (a browser editor and a coding-agent workspace on `dev`)

**Branch**: `008-dev-server` | **Date**: 2026-12-27 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/008-dev-server/spec.md`

## Summary

A new role `dev` sets up the development server terra hands over (terra `docs/pons/dev-role.md`).

- **The editor**: code-server 4.151.0 from its pinned arm64 `.deb`, on `127.0.0.1:8080` with `--auth none`
  (research R1).
- **The agent workspace**: T3 Code 0.1.18 from its pinned arm64 tarball, on `127.0.0.1:3773`. 3773 is T3 Code's own
  default, so terra's route stands (R2). A machine policy keeps T3 Code to local browsers and turns off its own relay
  (T3 Connect), LAN pairing, telemetry and self-updates, which would otherwise reach `dev` around Cloudflare Access
  (R3).
- **The tools**: Node.js 26 LTS from its pinned tarball; Claude Code and Codex installed once and left to update
  themselves; a few Ubuntu packages; pinned Open VSX extensions. All are listed in `inventory/group_vars/role_dev.yml`
  (R4).
- **Memory**: both tools are systemd **user** services of `ubuntu`, with lingering on, so they start at every boot.
  They sit in two slices: the editor keeps at least 1 GB, and T3 Code, its agents and every editor terminal share a
  3.5 GB ceiling (R5).
- **Server base (Q2)**: the `base` role's login rules, plus security updates that install at start and never reboot
  (R6).
- **Credentials (Q1)**: none in the repository; the owner signs in by hand (R7).

A manual `dev` workflow previews and then applies, from `main`, while `dev` runs. Its `reach` check proves `dev`
cannot connect to prod, and absorbs spec 007's cache check (R8, R9). The role is server-level, so `uat-test.sh`
rehearses it on uat, through a reboot, before merge.

## Technical Context

**Language/Version**: Ansible (ansible-core as pinned in `requirements.txt`); Python 3 for tests; Bash; GitHub Actions
YAML; systemd unit files; JSON (T3 Code policy, code-server machine settings)

**Primary Dependencies**: code-server 4.151.0 (`.deb`, arm64); T3 Code 0.1.18 (`t3-0.1.18-linux-arm64.tar.gz`);
Node.js v26.15.1 (`linux-arm64.tar.xz`); `@anthropic-ai/claude-code`, `@openai/codex` from npm; Open VSX; Ubuntu
`unattended-upgrades`; the existing `base` role's `logins.yml`

**Storage**: none of pons's. The owner's work stays on `dev`'s 50 GB disk, unbacked (out of scope).

**Testing**: `unittest` (`tests/test_dev.py`: the tool list and limits as data-model.md says; the units' bind
addresses, slices and limits; the policy's keys; no `cloudflared` name in the role or playbooks; no task touches the
owner's paths; `dev.yml` refuses other targets); `tests/test_workflow_queues.py` for `dev.yml`; `ansible-lint`, syntax
checks; the uat run; quickstart.md on `dev`.

**Target Platform**: Ubuntu 24.04 aarch64 (`dev-dev`, 1 core, 6 GB, 50 GB; uat for the rehearsal); GitHub-hosted
runners

**Project Type**: infrastructure configuration

**Performance Goals**: both tools answer within 5 minutes of a start (SC-002); the editor answers within 2 seconds
with agent work at its ceiling (SC-004); a second run 0 changes

**Constraints**: public logs; nothing listens beyond `127.0.0.1`; `cloudflared` never touched or read; no secret for
`dev` in the repository; 0 USD

**Scale/Scope**: one server, one user, two services, about a dozen listed tools and extensions

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| # | Gate | Status |
|---|---|---|
| 1 | Everything in the repository; idempotent; no manual steps (I) | **Pass, with one recorded difference.** The tools, versions, checksums, units, slices, policy and SSH rules all come from the repository, and a second run changes nothing. The agents update themselves and the owner installs things by hand, so `dev` is a workspace: the setup checks only what its list names (spec Assumptions). Signing in to the agents is a manual step, and that is the owner's decision (Q1). `dev` is not in `drift`, because it is stopped most of the time; the repeat run is its check. |
| 2 | Images by digest; rollback by revert (II) | **Pass**. No images. Each tool is pinned by version and checksum. Rollback is reverting the commit and running `dev` again; the `.deb` and the version folders are replaced. |
| 3 | Deploy path, health checks, uat run (III) | **Pass**. The workflow previews, then applies. The `dev` environment takes `main` only, so the role is a server-level path and is rehearsed on uat through a reboot before merge (R8). The services restart themselves, and their check is the listening-port test in the run and the proof. Nothing here is a shared service. |
| 4 | Environments apart (IV) | **Pass**. `dev` holds no prod, staging or shared secret, age key or data, and no push credential (FR-012). The `reach` check proves `dev` cannot connect to prod (R9). |
| 5 | Secrets (V) | **Pass**. The repository holds no secret for `dev` (Q1). The run reads only `pons-access-ci` and the uat-and-dev key, as every dev run does. |
| 6 | Nothing public; `cloudflared` untouched; admin UIs behind Access (VI) | **Pass**. Both tools are on `127.0.0.1` behind terra's Access apps. code-server's `--auth none` is allowed only because of that. T3 Code's own remote access is turned off by policy (R3). Nothing names or reads `cloudflared`, and a test enforces it. |
| 7 | Data durability (VII) | **Not applicable**: `dev` holds no prod or staging data. The runbook says unpushed work is not backed up. |
| 8 | Memory and cost (VIII) | **Pass**. There are no containers, so no `mem_limit`; the slices are the limits (R5). The build guide's dev row gains the split. The cost is 0 USD. |
| 9 | Observable (IX) | **Exempt for `dev`** (no path to prod's monitoring), as the constitution says. Runbook entries are included (FR-020). |
| 10 | Boundaries (X) | **Pass**. No terra change: the port and hostnames stand (R2). No fabrica change. |
| 11 | Simplest; problem named (XI) | **Pass**. One role, one playbook (plus the reach check) and one workflow. Nothing is containerised, and no Docker (Q2). |

**Post-design re-check**: still passes. No constitution amendment is needed. The Runtime row lists Compose projects
only, and `dev` has none.

## Project Structure

### Documentation (this feature)

```text
specs/008-dev-server/
├── spec.md
├── plan.md              # this file
├── research.md          # R1–R10, checks V1–V6
├── data-model.md
├── quickstart.md        # the proof
├── contracts/dev-setup.md
├── checklists/requirements.md
└── tasks.md             # /speckit-tasks
```

### Source Code (repository root)

```text
roles/dev/                              # new
├── README.md
├── defaults/main.yml                   # paths only; versions live in group_vars
├── tasks/{main.yml, base.yml, node.yml, code_server.yml, t3code.yml, tools.yml, services.yml}
├── handlers/main.yml                   # reload the user manager, restart a service on its unit or version change
└── templates/{code-server.service.j2, t3code.service.j2, dev-editors.slice.j2, dev-agents.slice.j2,
               policy.json.j2, machine-settings.json.j2, 52pons-unattended-upgrades.j2}
playbooks/dev.yml                       # new; targets dev and uat
playbooks/dev-reach.yml                 # new; replaces playbooks/cache-dev-check.yml
.github/workflows/dev.yml               # new; check: setup | reach
.github/workflows/cache.yml             # target dev calls dev-reach.yml
inventory/group_vars/{role_dev.yml, env_dev.yml}   # new: dev_tools, dev_limits; login_keys
                                        # dev.yml loads role_dev.yml with vars_files for the uat rehearsal too
scripts/uat-test.sh, scripts/server-level-paths.txt
tests/{test_dev.py (new), test_workflow_queues.py, test_cache.py}
docs/runbook.md                         # dev-* entries
docs/proofs/0008-dev-server.md
pons Infrastructure Repository Build Guide.md, README.md, CLAUDE.md
```

**Structure Decision**: the repository's existing layout. One new role, two new playbooks and one new workflow; the
cache's dev check moves into the reach check.

## Delivery order (pull requests)

1. **Setup** (server-level, so uat first): role `dev`, `dev.yml`, `dev-reach.yml` (with `cache.yml`'s caller moved),
   the workflow, group vars, tests, the `uat-test.sh` step, server-level paths, and the runbook entries. Rehearsed on
   uat (quickstart 1), then merged.
2. **On `dev`** (owner starts `dev`): `check: setup` twice, then the browser checks, `reach`, the memory stand-in, a
   stop and start, and the sign-ins (quickstart 2–8). Afterwards a small PR with `docs/proofs/0008-dev-server.md`,
   the build guide's dev row, `README.md` and `CLAUDE.md`.

## Complexity Tracking

No gate fails. Choices to record:

| Choice | Why | Simpler alternative rejected because |
|---|---|---|
| systemd user services in two slices, instead of the packages' own units | A runaway agent or build must be capped apart from the editor; memory pressure in one cgroup slows every process in it (R5) | One cap on code-server's own unit would freeze the editor along with the build it holds |
| T3 Code's machine policy | T3 Code ships a relay (T3 Connect) and LAN pairing that would bypass Access (R3) | Trusting the owner not to turn them on: one click in its settings would open `dev` to any device on the account |
| Agents installed once, not pinned | They update themselves, and the owner uses T3 Code to update them (R4) | Pinning would downgrade them on every run, and no run would be quiet |
| `dev` left out of `drift` | It is stopped most of the time, and hand installs are allowed | A daily comparison would fail on most days for a stopped server |
