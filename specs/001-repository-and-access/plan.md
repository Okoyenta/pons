# Implementation Plan: Repository and Access

**Branch**: `001-repository-and-access` | **Date**: 2026-12-16 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-repository-and-access/spec.md`

## Summary

Give pons its checks, its server list, a read-only connection test, its encryption keys and the proof that
the two credential sets stay apart. Nothing on any server changes.

The checks run one script without credentials and become required on `main`. The server list comes from
Oracle's inventory plugin, one file per target, always followed by a test that the expected servers are
there, because the plugin turns a lost right into an empty list. One wrapper reads the gateway token, hides
it from the public logs, runs the playbook and cleans up; later briefs reuse it.

## Technical Context

**Language/Version**: Ansible (ansible-core 2.22.1) on Python 3.13; Bash and Python for scripts

**Primary Dependencies**: `oracle.oci` 5.5.0, `oci` 2.195.0, SOPS 3.13.3, age 1.4.0, cloudflared 2026.12.0;
checks: ansible-lint 26.11.1, yamllint 1.38.0, pre-commit 4.7.0, shellcheck, actionlint 1.7.12

**Storage**: none

**Testing**: Python's built-in `unittest` for the scripts; playbook syntax checks; the proofs in
[quickstart.md](quickstart.md)

**Target Platform**: GitHub-hosted `ubuntu-24.04` runners; servers on Ubuntu 24.04 aarch64; the owner's
Windows laptop through a Docker container

**Project Type**: infrastructure configuration

**Performance Goals**: checks within 5 minutes; a connection test within 10

**Constraints**: logs are public; no inbound ports; 0 USD; nothing changes on a server

**Scale/Scope**: 5 environments, 2 credential sets, 4 servers at most

No open clarification remains. Four points need a real run to settle ([research.md](research.md), verify list).

## Constitution Check

*GATE: passed before Phase 0 and again after Phase 1.*

| # | Gate | Result |
|---|---|---|
| 1 | Everything in the repository; idempotent (I) | Pass. The connection test changes nothing. GitHub's settings cannot live in code, so `docs/github-settings.md` records them. The scheduled drift check belongs to brief 2, when there is something to drift |
| 2 | Images by digest (II) | Not applicable: no image |
| 3 | Deploy path, health checks, uat run (III) | Pass. No deploy and no server-level change, so no uat run. Runs on one server are queued |
| 4 | Staging and prod stay apart (IV) | Pass. Separate keys, proved by 16 attempts. `uat` has no key |
| 5 | Secrets (V) | Pass. The vault is read at run time, values are masked before use and never on a command line |
| 6 | Nothing public; `cloudflared` untouched (VI) | Pass. The runner uses its own copy; the servers' is not touched |
| 7 | Data backed up (VII) | Not applicable: no data. The build guide's migration wording is corrected |
| 8 | Memory and cost (VIII) | Pass. No memory on servers; 0 USD |
| 9 | Metrics, alerts, runbook (IX) | Pass. No service runs, so no metrics or alert. Runbook entries are included |
| 10 | Nothing that is terra's (X) | Pass. terra's values are copied by pull request. One linked terra change, documentation only |
| 11 | Smallest solution (XI) | Pass. Only what this spec uses is added: one collection of five, no empty folder |

**The exception on record** (checks not yet required on `main`) ends with this work.

## Project Structure

### Documentation (this feature)

```text
specs/001-repository-and-access/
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
.github/
├── actions/setup/action.yml        # pinned tools, installed in one place
└── workflows/
    ├── checks.yml
    ├── connect.yml
    └── credentials-proof.yml
inventory/
├── prod.oci.yml  uat.oci.yml  dev.oci.yml
└── group_vars/all.yml              # vault ids, expected roles, SSH settings
playbooks/
├── expected-servers.yml
└── connect.yml
scripts/
├── checks.sh
├── run-playbook.sh
├── read_access_token.py
├── check_secrets.py
├── keys-proof.sh
└── refusals.py
tests/                              # unittest for the scripts; makes its own throwaway keys
docs/
├── github-settings.md              # updated
├── runbook.md                      # new
└── proofs/0001-repository-and-access.md
README.md
ansible.cfg  .ansible-lint  .yamllint  .pre-commit-config.yaml  .sops.yaml
requirements.in  requirements.txt  requirements-dev.in  requirements-dev.txt  requirements.yml
```

**Structure Decision**: the build guide's layout, with only the parts this work uses. Two differences, both
corrected in the guide: the inventory is one file per target (the plugin ignores the guide's
`inventory/oci.yml`), and scripts have tests in `tests/`.

## Delivery

| PR | Content | Needs first |
|---|---|---|
| 1 | Checks, script tests for secrets files, README, migration wording in the guide | nothing |
| | `checks` becomes required on `main` | PR 1 merged; owner (O3) |
| 2 | Inventory, connection test, keys, both proofs, runbook; constitution 1.1.3 ends the exception | owner's ids and public keys (O1, O2) |
| 3 | Proof results, final documents; linked terra pull request | the proofs run from `main` |

GitHub only lets a workflow be started by hand once it is on `main`, so the proofs come after PR 2. That is
safe: nothing in PR 2 starts by itself, and nothing in it changes a server.

**Rollback**: revert the pull request. No server or data is involved. If `checks` ever blocks every merge
by mistake, the owner removes the requirement in GitHub, fixes it and puts it back.

## Complexity Tracking

No gate fails, so there is nothing to justify.
