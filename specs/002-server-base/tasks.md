---
description: "Tasks for Server Base"
---

# Tasks: Server Base

**Input**: Design documents from `/specs/002-server-base/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/commands.md](contracts/commands.md), [quickstart.md](quickstart.md)

**Tests**: included for the scripts, the merge gate, the firewall file and the play order. The plan asks for them, because a fault there locks everyone out or lets an untested change through.

**Organization**: one phase per user story. The work ships in three pull requests (plan.md, "Delivery"), shown as checkpoints.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, nothing unfinished it depends on)
- **[Story]**: the user story it serves
- **(owner)**: only the owner can do it, or it needs the owner's approval first, each time
- "Proof N" is the numbered proof in quickstart.md. Results go in `docs/proofs/0002-server-base.md`

## Phase 1: Setup

**Purpose**: one way to run a playbook with options and to read what it did

- [x] T001 Let `scripts/run-playbook.sh` pass any arguments after the playbook on to Ansible, keeping its exit codes, and extend `tests/test_run_playbook.py`
- [x] T002 [P] Write `tests/test_run_report.py` with short sample logs: no change exits 0; changes exit 3 and name the server and task; a failed, unreachable or cut-off run exits 1; a missing file exits 2; file contents from a diff never appear in the table. Confirm they fail before T003
- [x] T003 Write `scripts/run_report.py` per contracts/commands.md "Scripts"

---

## Phase 2: Foundational

**Purpose**: the playbook every story fills, and facts about the real servers

- [x] T004 Write `tests/test_server_playbook.py`: `playbooks/server.yml` refuses `dev`, and refuses `staging` unless it is a preview, with the `target:` message; its play sets one server at a time, sorted order and stop on any error; with two pretend servers and those same settings, a failure on `prod-app` leaves `prod-workers` untouched (SC-011)
- [x] T005 Write `playbooks/tasks/server-checks.yml` with only the new login through the tunnel (drop the connection, log in again, `login:` message). Read-only, also in a preview
- [x] T006 Write `playbooks/server.yml`: import `expected-servers.yml`, refuse wrong targets, then one play with the settings of research.md R3 that has no role yet and includes `server-checks.yml` under the tag `checks`
- [x] T007 [P] Extend `playbooks/connect.yml` to report listening services, the image's firewall rules, the time service and its source, the tunnel-software version, and total and available memory (research.md R1). Read-only, 0 changed, no file that holds a secret is read. Update `tests/test_connect.py`

**Checkpoint**: a run through the new playbook works and changes nothing

---

## Phase 3: User Story 1 - A server-level change is proven before it can be merged (Priority: P1) 🎯 MVP

**Goal**: `main` refuses a server-level change until its newest commit has passed on a new uat server

**Independent Test**: a server-level pull request is refused, accepted after a passing uat run, and refused again after another commit

### Tests for User Story 1

- [x] T008 [P] [US1] Write `tests/test_server_level.py` with fake lists of changed files: a listed path, a renamed file that left a listed path and the list itself count as server-level; documents and `playbooks/connect.yml` do not; every path in the list exists in the repository or is named in plan.md

### Implementation for User Story 1

- [x] T009 [US1] Create `scripts/server-level-paths.txt` with the prefixes in data-model.md "Server-level paths", and `scripts/server_level.py`, which reads changed file names and prints those that match
- [x] T010 [US1] Write `.github/workflows/uat-required.yml` per research.md R2 and the transitions in data-model.md "Test status": `workflow_run` after `checks` (first `pull_request_target`, which GitHub blocks), only `main`'s code checked out, changed files read from GitHub with every page and both names of a renamed file, token limited to statuses, contents and pull requests (read). An existing "passed on uat" on the same commit is kept
- [x] T011 [US1] Write `playbooks/uat-before.yml`: refuse any target but `uat`, and report whether the server is new, meaning `/etc/ssh/sshd_config.d/00-pons.conf` is absent
- [x] T012 [US1] Write `.github/workflows/server.yml` per contracts/commands.md "Workflows": `test` in `uat` (new server or not, `main`'s server-level changes contained or not, preview, set up, second run through `scripts/run_report.py`), `record` without credentials setting `uat-tested`; `preview` in `staging` writing to the summary, then `apply` in `prod` with the `reboot` input. 60-minute limit for `test`
- [x] T013 [US1] Check that `tests/test_workflow_queues.py` covers every job of `.github/workflows/server.yml`, and add a test there that no job holds both a server credential and the right to write to GitHub
- [x] T014 [P] [US1] Add `uat-test` to `docs/runbook.md` (how to run it, why a pass may not count), and `uat-tested` to `docs/github-settings.md`
- [x] T015 [US1] (owner) Run `scripts/checks.sh`, then open PR 1 "Require a uat run for server-level changes (no server change)" with the files of T001 to T014 and `specs/002-server-base/`; the owner approves the merge
- [x] T016 [US1] (owner) Make `uat-tested` required on `main`, administrators included; read the setting back and record V5 in `specs/002-server-base/research.md`
- [x] T017 [US1] Run `connect` for `staging` (proof 1). Record V1 to V4 in `specs/002-server-base/research.md`. If V1 or V2 differs from R4 or R7, correct those before Phase 4; stop and ask if it changes a requirement
- [x] T018 [US1] (owner) Run `server.yml` for `prod` with nothing in it (proof 2), approved by the owner; record in `docs/proofs/0002-server-base.md` that the preview came before the approval

**Checkpoint**: PR 1 is live. Nothing at server level can be merged untested. Phases 4 to 6 are one pull request, PR 2

---

## Phase 4: User Story 2 - The production servers are set up from the repository (Priority: P1)

**Goal**: one run sets up a bare server; a second changes nothing

**Independent Test**: two runs on a new uat server, the second with 0 changes, and every setting matches the repository

- [x] T019 [US2] Create `inventory/group_vars/role_app.yml`, `role_workers.yml` and `role_uat.yml` with data-model.md `Server settings.Reboot time, UTC` and data-model.md `Server settings.Web proxy on this server`, and add a test of the reboot time rule in `tests/test_server_settings.py`
- [x] T020 [P] [US2] Write `roles/base/tasks/updates.yml` and its settings file: daily security updates, reboot in the server's window, only Ubuntu's own sources (research.md R6)
- [x] T021 [P] [US2] Write `roles/base/tasks/logs.yml`: journal limit and removal of `rsyslog` (research.md R7), with data-model.md `Server settings.Swap, log limits` in `roles/base/defaults/main.yml`
- [x] T022 [P] [US2] Write `roles/base/tasks/time.yml`: UTC and the time service, as settled by V2
- [x] T023 [P] [US2] Write `roles/base/tasks/swap.yml`, using data-model.md `Server settings.Swap, log limits`, still there after a reboot
- [x] T024 [US2] Write `roles/base/tasks/main.yml` (logins first, then T020 to T023; switch off services that V2 found listening) and `roles/base/README.md`. Package steps wait for the package lock
- [x] T025 [P] [US2] Write `roles/docker/` with its README (research.md R8): Docker's signing key kept in `roles/docker/files/`, settings before the package, versions per data-model.md `Server settings.Software versions`, ports local by default, container log limits
- [x] T026 [US2] Add the roles to `playbooks/server.yml` in the order of plan.md "Order within a server", and the reboot when `reboot=true`, with 5 minutes to come back
- [x] T027 [US2] Extend `playbooks/tasks/server-checks.yml` with the rest of FR-025 and the settings of FR-014 to FR-018: container runtime answering, nothing listening beyond the server except SSH (and what V4 allows), update sources, reboot time, swap, clock. Use the `check:` message

**Checkpoint**: `base` (without logins) and `docker` are written

---

## Phase 5: User Story 3 - Administrative access is never lost (Priority: P1)

**Goal**: login through the tunnel works after every change and reboot, and terra's emergency access stays open

**Independent Test**: on uat, log in through the tunnel after everything is applied and after a reboot, then once through the bastion

### Tests for User Story 3

- [x] T028 [P] [US3] Write `tests/test_firewall_rules.py` on the rendered file: it fails without the loopback rule, the port 22 rule for the private network, Oracle's `169.254.0.0/16` or DHCP; nothing in it flushes other tables; containers cannot reach `169.254.0.0/16` except name lookups
- [x] T029 [P] [US3] Extend `tests/test_server_settings.py`: each key list has `owner` and its own CI key, and neither list holds the other set's CI key, per data-model.md `Server settings.Login keys`

### Implementation for User Story 3

- [x] T030 [US3] Create `inventory/group_vars/env_prod.yml` and `env_uat.yml` with data-model.md `Server settings.Login keys` from terra's `stacks/prod/keys/` and `stacks/uat/keys/`, and data-model.md `Server settings.Private network range`
- [x] T031 [US3] Write `roles/base/tasks/logins.yml` (research.md R5): stop with the `keys:` message if the owner's key or the key this run uses is missing, then the SSH settings, tested before they load, the whole key list for `ubuntu`, and no key for root
- [x] T032 [US3] Write `roles/firewall/` with its README (research.md R4): the rules, the `pons-firewall` service without a stop action, a test of the file before loading, then removal of the image's incoming and forwarding rules only, keeping `InstanceServices`
- [x] T033 [US3] Write `roles/cloudflared_upgrade/` with its README (research.md R10): versions and fingerprints per data-model.md `Server settings.Software versions`, install only if older, restart that outlives the connection, new login, running version checked, service file and `/etc/cloudflared` compared before and after without reading the token
- [x] T034 [US3] Add a new login right after the firewall role and after the tunnel upgrade in `playbooks/server.yml`, and to `playbooks/tasks/server-checks.yml`: firewall in force, effective SSH settings, a real password login and a real root login both refused
- [x] T035 [US3] Add the upgrade rehearsal (previous version first) to `playbooks/uat-before.yml`
- [x] T036 [US3] Write `playbooks/uat-after.yml`, step 7 of contracts/commands.md "What the uat test does", with a small arm64 test container pinned by digest and removed afterwards. Each refusal has a control that works, so a broken test does not count as a refusal
- [x] T037 [US3] Add the rehearsal, the reboot and `uat-after.yml` to the `test` job in `.github/workflows/server.yml`

**Checkpoint**: all five roles but `caddy` are written

---

## Phase 6: User Story 4 - Both site names answer with a holding page (Priority: P2)

**Goal**: both names show the holding page through the tunnel only

**Independent Test**: both names answer 200 from outside, `auth` answers 404, and the server's network address does not answer

- [x] T038 [US4] Write `roles/caddy/` with its README (research.md R9): Caddy's signing key in `roles/caddy/files/`, configuration before the package, version per data-model.md `Server settings.Software versions`, the holding page without tracking, form or personal data
- [x] T039 [US4] Add `caddy` to `playbooks/server.yml` where data-model.md `Server settings.Web proxy on this server` says yes, and to `playbooks/tasks/server-checks.yml`: both names 200, another name 404, no answer on the server's network address

**Checkpoint**: everything in PR 2 is written

---

## Phase 7: Ship PR 2 and prove it

**Purpose**: uat first, then production, one server at a time

- [x] T040 [P] Add to `docs/runbook.md`: unreachable after a change, failed update or reboot, site not answering, upgrading the tunnel software. Rewrite `login-key-replace` to use the key list, and name the matching runbook entry in every failure message
- [x] T041 [P] Record the monitoring exception in `.specify/memory/constitution.md` as version 1.1.4, ending with brief 3 (FR-031)
- [x] T042 [P] Correct `pons Infrastructure Repository Build Guide.md` where plan.md "Structure Decision" says it differs
- [x] T043 [US1] (owner) Run `scripts/checks.sh` and open PR 2 "Set up app and workers: logins, firewall, updates, Docker, holding page"; record the refused merge (proof 3)
- [x] T044 [US3] (owner) The owner creates uat from a terra branch with their address in the bastion list; run `server.yml` for `uat` and fix what it finds (proof 4); the owner logs in through the bastion (proof 6); uat and the terra branch are removed. Record in `docs/proofs/0002-server-base.md`
- [x] T045 [US1] (owner) After the last commit, record that the gate is red again, run the full test on a new uat and record the pass (proof 5); the owner destroys uat and approves the merge
- [x] T046 [US2] (owner) Run `server.yml` for `prod` with `reboot` from `main`, approved by the owner after reading the preview (proof 7); record both servers in `docs/proofs/0002-server-base.md`
- [x] T047 [US4] Try both site names ten times each and `auth` once from outside (proof 8)
- [x] T048 [US2] (owner) Run `server.yml` for `prod` again: 0 changes (proof 9)

**Checkpoint**: both production servers are set up and proven

---

## Phase 8: User Story 5 - Differences are noticed without anyone looking (Priority: P2)

**Goal**: a daily dry run tells the owner when a server and the repository differ, and changes nothing

**Independent Test**: one deliberate difference is reported by the next scheduled run and is still there afterwards

### Tests for User Story 5

- [ ] T049 [P] [US5] Write `tests/test_drift_report.py` with a stand-in for GitHub's command: no open issue creates one with label and assignee, an open one gets a comment, a failed or cancelled comparison is reported, and only server and task names appear

### Implementation for User Story 5

- [ ] T050 [US5] Write `scripts/drift_report.py` with the fields in data-model.md "Difference report"
- [ ] T051 [US5] Write `.github/workflows/drift.yml` per research.md R11 and contracts/commands.md: `compare` in `staging`, always a preview, then `report` without server credentials, whenever the comparison did not end clean
- [ ] T052 [P] [US5] Add `servers-differ` to `docs/runbook.md`: what to do, a merged change still waiting for its production run, and schedules that GitHub switches off after 60 quiet days
- [ ] T053 [P] Update `README.md` and the "Current state", "Commands" and "Traps" sections of `CLAUDE.md` to the finished state
- [ ] T054 [US5] (owner) Run `scripts/checks.sh`, create the `drift` label, and open PR 3 "Report differences between the servers and the repository daily (no server change)"; the owner approves the merge
- [ ] T055 [US5] Run `drift.yml` by hand from `main`: clean, no issue (proof 10)
- [ ] T056 [US5] (owner) Proof 11: the owner makes the difference on `workers`, the next scheduled run reports it by email, a second run adds a comment, the owner undoes it. Record in `docs/proofs/0002-server-base.md`

**Checkpoint**: all five stories are proved

---

## Phase 9: Polish

- [ ] T057 A day after T046, run `connect` for `staging`, record V6, and correct the memory budget in `pons Infrastructure Repository Build Guide.md` if it does not fit (proof 12)
- [ ] T058 Search every log, summary and issue of this work for secrets (proof 13); record the runs searched in `docs/proofs/0002-server-base.md`
- [ ] T059 [P] (owner) In terra, open the pull requests of proof 14: `site_monitors_enabled` for both names in `stacks/prod`, and row 20 of `docs/proofs/0011-split-pons-credentials.md`; the owner applies the first
- [ ] T060 (owner) Tick the finished tasks here and brief 2 in the build guide's "Build order", and open the closing pull request "Record the proofs of the server base (no server change)"

---

## Dependencies & Execution Order

```text
Setup (T001-T003) -> Foundational (T004-T007) -> US1 (T008-T018) = PR 1, gate required, facts read
                                                        |
                                                        v
                     US2 (T019-T027) -> US3 (T028-T037) -> US4 (T038-T039)
                                                        |
                                                        v
                     PR 2: uat, merge, production (T040-T048) -> US5 (T049-T056) = PR 3 -> T057-T060
```

- **US1** stands alone and ships first.
- **US2, US3 and US4** ship together. A server with containers and no firewall, or with a firewall nobody checked for access, must not reach production. Each can still be tested alone on uat while developing.
- **US3** fills `base`'s login step, which T024 already calls, so T031 comes before any uat run.
- **US5** needs production to be set up first; before that everything is a difference.
- **Blocking**: T017 settles facts that T022, T024, T027 and T032 depend on. T016 must come before T043.

### Parallel opportunities

- Setup and Foundational: T002 beside T001; T007 beside T004 to T006.
- US2: T020 to T023 and T025 together, after T019.
- US3: T028 and T029 together; T032 and T033 are separate roles and can be written side by side.
- Shipping: T040 to T042 together. US5: T049, T052 and T053 together.

### Example

```text
Once T017 has settled the facts:
  T020 roles/base/tasks/updates.yml
  T021 roles/base/tasks/logs.yml
  T023 roles/base/tasks/swap.yml
  T025 roles/docker/
  T028 tests/test_firewall_rules.py
```

## Implementation Strategy

1. **MVP**: T001 to T018. No untested server-level change can be merged, and we know what the servers look like.
2. **PR 2**, developed against uat. A first uat server can take many runs; only the last, on a new one, counts.
3. **Production** straight after the merge, while the emergency access test is fresh.
4. **PR 3** and the closing proofs.

Server changes happen only in T044 and T045 (uat) and T046 and T056 (production). T018 and T048 are production runs expected to change nothing. Each waits for the owner's approval for that run.

## Phase 10: Convergence

- [ ] T061 Prove the merge gate on its new trigger (`workflow_run` after `checks`): on PR 3, record that `uat-tested` turns red before the uat run, that GitHub refuses the merge, and that a new commit turns it red again; complete proof 3 in `docs/proofs/0002-server-base.md` per SC-001, FR-002 (partial)
- [ ] T062 Ship the first-boot wait (`playbooks/uat-before.yml`) and the package-lock wait (`roles/cloudflared_upgrade/tasks/package.yml`) through PR 3 as server-level changes: retitle T054's pull request to say what changes on the servers, pass a new uat at its head commit, and after the merge run `server.yml` for `prod` (expected 0 changes) per FR-024, FR-003 (partial)
- [ ] T063 (owner) In terra, apply the dev root for PR 106 (`dev-sl-bastion`, reviewed counts 0 to import, 1 to add, 1 to change, 0 to destroy) and record it in `docs/proofs/0002-server-base.md` per SC-006 (partial)
