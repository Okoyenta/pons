---
description: "Task list for spec 008, the dev server"
---

# Tasks: Dev server (a browser editor and a coding-agent workspace on `dev`)

**Input**: Design documents from `specs/008-dev-server/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/dev-setup.md, quickstart.md

**Tests**: included. The constitution's definition of done requires `checks.yml` to pass, and every earlier spec tests
its settings, templates and workflow queues the same way.

**Organization**: by user story, delivered in the plan's pull requests:
- PR 0: the plan;
- PR 1: the setup, rehearsed on uat;
- then the runs on `dev`, and a proof PR.

The role's frame and the playbook (Phase 2) block every story. Tasks marked **(owner)** need the owner: a merge, a
start of `dev`, a browser, or a run that changes a server.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1 to US6 of spec.md

---

## Phase 1: Setup

- [x] T001 Commit `specs/008-dev-server/` (spec, plan, research, data model, contract, quickstart, tasks, checklist) on branch `008-dev-server`; open PR 0 "Plan the dev server: browser editor and agent workspace on dev (no server changes)"; merge after review **(owner)**

---

## Phase 2: Foundational (blocks every story)

- [x] T002 Create `inventory/group_vars/role_dev.yml` with `dev_tools` from research.md R1, R2, R4 (data-model.md DevTools.code_server.version, DevTools.code_server.sha256, DevTools.t3code.version, DevTools.t3code.sha256, DevTools.node.version, DevTools.node.sha256, DevTools.packages, DevTools.npm_global, DevTools.extensions) and `dev_limits` from research.md R5 (data-model.md DevLimits.editors_min, DevLimits.editors_max, DevLimits.agents_high, DevLimits.agents_max)
- [x] T003 [P] Create `inventory/group_vars/env_dev.yml` with `login_keys` as `env_uat.yml` has them, the owner's and `pons-ci-uat-dev` (data-model.md LoginKeys)
- [x] T004 [P] Create `roles/dev/README.md` (what the role installs, what it never touches: the owner's paths and `cloudflared`, data-model.md "Never written or read") and `roles/dev/defaults/main.yml` (paths only: `/opt/node`, `/opt/t3code`, `/etc/t3code`, `/etc/systemd/user`)
- [x] T005 Create `playbooks/dev.yml`:
  - import `expected-servers.yml`;
  - refuse every target but `dev` and `uat`;
  - run role `dev` on `role_dev` for `dev`, and on `role_uat` for `uat`, loading `../inventory/group_vars/role_dev.yml` with `vars_files` so uat gets the same list (plan.md);
  - `roles/dev/tasks/main.yml` imports the task files of the stories below, in order.
- [x] T006 [P] Start `tests/test_dev.py`:
  - `dev_tools` and `dev_limits` follow data-model.md's validation rules: versions and checksums well formed, no nightly T3 Code, every extension pinned `publisher.name@X.Y.Z`, no version on `npm_global`, `editors_max + agents_max` ≤ 5.5 GB, `editors_min` ≥ 1 GB;
  - `playbooks/dev.yml` refuses other targets.

---

## Phase 3: User Story 1 — The owner opens the editor and the agent workspace (P1) 🎯 MVP

**Goal**: code-server at `vscode.` and T3 Code at `code.`, each on its loopback port behind terra's Access route.

**Independent test**: after a run, `ss -ltn` shows `127.0.0.1:8080` and `127.0.0.1:3773`; in a browser each address asks for the Access login, then opens its tool (quickstart.md 3).

- [x] T007 [P] [US1] Write `roles/dev/tasks/code_server.yml`: download `code-server_<version>_arm64.deb` to a cache folder, check it against `dev_tools.code_server.sha256` (`get_url` `checksum:`), install it with `apt deb:` only when the installed version differs (research.md R1; data-model.md DevTools.code_server.version, DevTools.code_server.sha256)
- [x] T008 [P] [US1] Write `roles/dev/tasks/t3code.yml`: download `t3-<version>-linux-arm64.tar.gz`, check it against `dev_tools.t3code.sha256`, unpack to `/opt/t3code/<version>/` (`creates:`), link `/usr/local/bin/t3` (research.md R2; data-model.md DevTools.t3code.version, DevTools.t3code.sha256)
- [x] T009 [P] [US1] Create `roles/dev/templates/policy.json.j2` from research.md R3 (clients `local-browser` only; `connect`, `previewTunnel`, `webhookTasks`, `browserCookieImport`, `telemetry` false; updates off, no nightly). In `t3code.yml`, render it to a temporary file, validate with `t3 policy check`, then write `/etc/t3code/policy.json` (root, 0644); a change restarts `t3code.service`
- [x] T010 [US1] Create `roles/dev/templates/code-server.service.j2` (`ExecStart=/usr/bin/code-server --bind-addr 127.0.0.1:8080 --auth none --disable-telemetry --disable-update-check`, `Slice=dev-editors.slice`, `Restart=always`, `RestartSec=5`, `OOMPolicy=continue`) and `roles/dev/templates/t3code.service.j2` (`ExecStart=/usr/local/bin/t3 serve --host 127.0.0.1 --port 3773`, `Slice=dev-agents.slice`, the same restart settings), both installed to `/etc/systemd/user/` (research.md R1, R2; contracts/dev-setup.md Addresses)
- [x] T011 [P] [US1] Tests in `tests/test_dev.py`: both rendered units bind `127.0.0.1` only, code-server's `--auth none` appears only with `--bind-addr 127.0.0.1:`, T3 Code's port is 3773; the policy's `clients` lacks `remote` and `connect` is false

**Checkpoint**: the tools are installed and their units written; US2 starts them.

---

## Phase 4: User Story 2 — Both come back on their own after every start (P1)

**Goal**: both services start at every boot of `dev`, and after a crash, with no run.

**Independent test**: reboot (uat) or stop and start (`dev`): both are active within 5 minutes with no run (quickstart.md 1, 7).

- [x] T012 [US2] Write `roles/dev/tasks/services.yml`:
  - turn on lingering for `ubuntu` (`loginctl enable-linger ubuntu`, `creates: /var/lib/systemd/linger/ubuntu`);
  - wait for the user manager;
  - `daemon_reload` it (`scope: user`, `become_user: ubuntu`, `XDG_RUNTIME_DIR=/run/user/<uid>`);
  - enable and start both services;
  - check both ports listen on `127.0.0.1` only (`ss -ltnH`), with no change reported (research.md R1, R2, R5).
- [x] T013 [US2] Write `roles/dev/handlers/main.yml`: reload the user manager after a unit or slice changes, and restart `code-server` or `t3code` after its unit, version or policy changes, never both for one tool's change
- [x] T014 [US2] Add to `scripts/uat-test.sh`:
  - a step "The dev setup": `dev.yml` twice, the second through `scripts/run_report.py`, so it must change nothing;
  - after the existing reboot, a read-only check that both user services are active and both ports are on `127.0.0.1` only (quickstart.md 1, V4).

**Checkpoint**: on uat, both tools survive a reboot.

---

## Phase 5: User Story 3 — Nothing listens outside, and `dev` cannot reach prod (P1)

**Goal**: the tools on loopback only, `cloudflared` never named or read, no prod path, the base login rules on `dev` (Q2).

**Independent test**: `check: reach` shows every connection to prod failing; `cloudflared`'s start time and version are unchanged by the runs (quickstart.md 4, 5).

- [x] T015 [P] [US3] Write `roles/dev/tasks/base.yml` (research.md R6):
  - `include_role: base, tasks_from: logins.yml` (keys only, no root, `login_keys` from T003);
  - `unattended-upgrades` with `/etc/apt/apt.conf.d/20auto-upgrades`, and `roles/dev/templates/52pons-unattended-upgrades.j2` with Ubuntu's origins and `Automatic-Reboot "false"`;
  - `apt-daily.timer` and `apt-daily-upgrade.timer` enabled.
- [x] T016 [P] [US3] Create `playbooks/dev-reach.yml` from `playbooks/cache-dev-check.yml`. It is read-only on `role_dev` with target `dev`. A 5-second TCP connection must fail to each of these (research.md R9):
  - `prod_private_addresses` app and workers on 22;
  - the MySQL `10.10.2.20:3306`;
  - workers on 5432;
  - each `cache_stores` port.

  It prints "pass: ..." per target. Delete `playbooks/cache-dev-check.yml`, and point `.github/workflows/cache.yml`'s `dev` target at `dev-reach.yml`.
- [x] T017 [P] [US3] Tests in `tests/test_dev.py`:
  - no file under `roles/dev/`, `playbooks/dev.yml` or `playbooks/dev-reach.yml` names `cloudflared` (V6);
  - no task in `roles/dev/` writes or reads the owner's paths: `~/.config/code-server`, `~/.t3`, `~/.claude`, `~/.codex`, `.git-credentials` (data-model.md "Never written or read");
  - `dev-reach.yml` has no task that changes state.

  Move spec 007's dev check test in `tests/test_cache.py` to the new playbook name.
- [x] T018 [US3] Make `playbooks/server.yml`, `databases.yml`, `cache.yml`, `backups.yml`, `monitoring.yml`, `deploy.yml` keep refusing `dev`. Add a test in `tests/test_dev.py` that each playbook's target check rejects `dev` (FR-019).

---

## Phase 6: User Story 4 — The tools the owner codes with (P2)

**Goal**: Node.js, the packages, the agents and the extensions from `dev_tools`.

**Independent test**: each listed tool answers and each extension is listed at its version (quickstart.md 4).

- [x] T019 [P] [US4] Write `roles/dev/tasks/node.yml`:
  - download `node-<version>-linux-arm64.tar.xz` and check it against `dev_tools.node.sha256`;
  - unpack to `/opt/node/<version>/` (`creates:`) and link `node`, `npm`, `npx` in `/usr/local/bin`;
  - write `/etc/npmrc` with `prefix=${HOME}/.npm-global`.

  Cites research.md R4 and data-model.md DevTools.node.version, DevTools.node.sha256.
- [x] T020 [US4] Write `roles/dev/tasks/tools.yml`:
  - **packages**: install `dev_tools.packages` with `apt` (data-model.md DevTools.packages);
  - **agents**: as `ubuntu`, install each `dev_tools.npm_global` entry with `npm install -g` only when `npm ls -g --depth=0` lacks it (data-model.md DevTools.npm_global);
  - **extensions**: as `ubuntu`, read `code-server --list-extensions --show-versions` and install each missing `dev_tools.extensions` entry with `code-server --install-extension <id>@<version>`. A failure names the extension (FR-007; data-model.md DevTools.extensions).

  Nothing unlisted is removed (FR-008).
- [x] T021 [P] [US4] Tests in `tests/test_dev.py`: the tasks install extensions only by `id@version`; no task uses `state: absent` on a package, npm entry or extension

---

## Phase 7: User Story 5 — A busy agent cannot freeze the editors (P2)

**Goal**: the editor's slice keeps its memory; agents, T3 Code and every editor terminal share one ceiling.

**Independent test**: a stand-in allocating without limit in an editor terminal is killed near 3.5 GB while the editor answers within 2 seconds (quickstart.md 6).

- [x] T022 [P] [US5] Create `roles/dev/templates/dev-editors.slice.j2` (`MemoryMin`, `MemoryMax`) and `roles/dev/templates/dev-agents.slice.j2` (`MemoryHigh`, `MemoryMax`) from `dev_limits`, installed to `/etc/systemd/user/` in `services.yml` before the units. Cites research.md R5 and data-model.md DevLimits.editors_min, DevLimits.editors_max, DevLimits.agents_high, DevLimits.agents_max.
- [x] T023 [US5] Create `roles/dev/templates/machine-settings.json.j2`: a terminal profile `agents` running `systemd-run --user --scope --slice=dev-agents.slice --quiet -- bash -l`, set as `terminal.integrated.defaultProfile.linux`. Write it to `~ubuntu/.local/share/code-server/Machine/settings.json` as `ubuntu`, 0644; it holds only these keys (research.md R5, V3)
- [x] T024 [P] [US5] Tests in `tests/test_dev.py`:
  - the slices' limits match `dev_limits`;
  - `code-server.service` is in `dev-editors.slice` and `t3code.service` in `dev-agents.slice`;
  - the terminal profile names `dev-agents.slice`.
- [x] T025 [US5] Add the stand-in to `scripts/uat-test.sh`'s dev step, as a check on uat (V2):
  - run a memory-allocating `python3` under `systemd-run --user --scope --slice=dev-agents.slice` as `ubuntu`;
  - expect it to be killed;
  - expect `code-server` still active with an unchanged `NRestarts`.

  Done in `playbooks/uat-dev.yml` (corrected during implementation): the stand-in has its own 256 MB ceiling inside the agents' slice and stops at 1 GB by itself, so uat's databases and monitoring keep their memory, and a limit that does not hold fails the check instead of filling uat. The full 3.5 GB test is quickstart.md step 6, on `dev`.

---

## Phase 8: User Story 6 — The setup is described by the repository (P2)

**Goal**: a manual workflow from `main`, a preview first, a quiet second run, the owner's work untouched.

**Independent test**: `check: setup` twice: the second reports 0 changes and 0 restarts (quickstart.md 2).

- [x] T026 [US6] Create `.github/workflows/dev.yml` (contracts/dev-setup.md):
  - `workflow_dispatch` with input `check: setup | reach`;
  - GitHub environment `dev`, `dev`'s queue;
  - `setup`: `scripts/run-playbook.sh dev playbooks/dev.yml --check --diff` into the job summary, then the run;
  - `reach`: `playbooks/dev-reach.yml`;
  - the run name says which.
- [x] T027 [P] [US6] Add `.github/workflows/dev.yml` to `tests/test_workflow_queues.py`'s workflows; add `roles/dev/` and `playbooks/dev.yml` to `scripts/server-level-paths.txt`
- [x] T028 [P] [US6] Add runbook entries to `docs/runbook.md` (FR-020):
  - `dev-setup`: start `dev`, run `check: setup`;
  - `dev-tool-not-answering`;
  - `dev-agents-out-of-memory`: where the kill is logged;
  - `dev-disk-full`;
  - `dev-nightly-stop`: save and commit before 22:00 UTC; unpushed work is not backed up;
  - `dev-first-sign-in`: the agents' sign-ins and a read-only git token, never one that can push (Q1);
  - `dev-work-out`: fetch commits from `dev` over SSH and push from the laptop;
  - `dev-tool-add`: edit `dev_tools`.
- [x] T029 Run `scripts/checks.sh` (on Windows the Docker command in `README.md`), `ansible-lint` and syntax checks; fix what they find
- [x] T030 Open PR 1 "Set up the dev server: code-server and T3 Code behind Access, with memory limits". Create uat with terra's `uat` workflow and run `server` target `uat` from the branch (quickstart.md 1), then destroy uat. Link the run, and merge after review **(owner)**

---

## Phase 9: On `dev`, and the proof

- [x] T031 Start `dev` (terra's `dev` workflow); run `dev` `check: setup`, read the preview, then run it again: 0 changes (quickstart.md 2) **(owner)**
- [x] T032 Open both addresses in a private window and with another account (quickstart.md 3, V1); record whether T3 Code asked to pair **(owner)**
- [x] T033 Run `dev` `check: reach`; record what listens and `cloudflared`'s start time and version before and after (quickstart.md 4, 5, V6) **(owner starts dev)**
- [x] T034 Run the memory stand-in in an editor terminal while using the editor (quickstart.md 6, V3) **(owner)**
- [x] T035 Stop and start `dev`; both tools answer with no run; `check: setup` once more changes nothing (quickstart.md 7) **(owner)**
- [x] T036 Sign in to the agents and add the read-only git token (runbook `dev-first-sign-in`); search the runs' logs for token shapes (quickstart.md 8) **(owner signs in)**
- [x] T037 Write `docs/proofs/0008-dev-server.md` with every step's run and result, and V1–V6.
  - Update the build guide's dev rows (the memory split) and brief 9's row.
  - Update `README.md` and `CLAUDE.md`'s current state.
  - Open PR 2 "Record the dev server's proof", and merge after review **(owner)**

---

## Dependencies & order

- Phase 2 blocks every story. US1 (tools and units) comes before US2 (starting them) and US5 (the slices they sit in).
  US3, US4 and US6 depend only on Phase 2.
- In `roles/dev/tasks/main.yml` the order is: `base.yml`, `node.yml`, `code_server.yml`, `t3code.yml`, `tools.yml`
  (it needs Node and code-server), `services.yml` (slices, units, start).
- PR 1 holds T002–T030. Phase 9 runs after its merge, with `dev` started each time.

## Parallel examples

- Phase 2: T003, T004 and T006 alongside T002.
- US1: T007, T008 and T009 (different files), then T010; T011 alongside.
- US3: T015, T016 and T017 together.
- US5: T022 and T024 together.

## Implementation strategy

MVP = Phases 2 to 4: both tools installed, behind Access, back after every start. Then US3 (isolation proof and the
base login rules), US4 (the tools), US5 (limits) and US6 (workflow, runbook). All of it ships in PR 1, because the uat
gate tests the role as a whole; the stories are the order of work and of the checks, not separate merges.

## Phase 10: Convergence

- [x] T038 Describe the finished dev setup in `CLAUDE.md`'s "Current state" (the `dev` workflow, non-stop since terra #117 with reboots at 03:00 UTC, `docs/proofs/0008-dev-server.md`) and add the `dev` workflow to `README.md` per FR-021 (missing)
- [x] T039 Update the build guide's `dev-dev` rows (`pons Infrastructure Repository Build Guide.md`, "stopped by default") to dev running non-stop since terra #117 per FR-021 (contradicts)
- [x] T040 Look up the `ubuntu` user's uid in `playbooks/uat-dev.yml` (as `roles/dev/tasks/main.yml` does) instead of the fixed `XDG_RUNTIME_DIR: /run/user/1000`; uat's `ubuntu` is uid 1001 (run 52264597734) per FR-018, plan R5 (partial)
- [x] T041 Bring `specs/008-dev-server/contracts/dev-setup.md` in line with the limits since PR 93 (no `MemoryHigh`, agents stopped at 3 GB) per FR-009, FR-010 (contradicts)
