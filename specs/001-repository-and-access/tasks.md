---
description: "Tasks for Repository and Access"
---

# Tasks: Repository and Access

**Input**: Design documents from `/specs/001-repository-and-access/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/commands.md](contracts/commands.md), [quickstart.md](quickstart.md)

**Tests**: included for the scripts. The plan asks for them, because these scripts decide whether a secret is safe and whether a refusal is real.

**Organization**: one phase per user story. The work ships in three pull requests (plan.md, "Delivery"), shown as checkpoints.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, nothing unfinished it depends on)
- **[Story]**: the user story it serves
- **(owner)**: only the owner can do it, or it needs the owner's approval first
- "Proof N" is the numbered proof in quickstart.md. Results go in `docs/proofs/0001-repository-and-access.md`

## Phase 1: Setup

**Purpose**: pinned tools, the same in CI and on the laptop

- [x] T001 Create `requirements.in` (ansible-core, oci) and `requirements-dev.in` (ansible-lint, yamllint, pre-commit) at the versions in research.md R10, and compile `requirements.txt` and `requirements-dev.txt` with hashes for Python 3.13 on Linux
- [x] T002 [P] Create `requirements.yml` with only `oracle.oci` 5.5.0
- [x] T003 [P] Create `ansible.cfg`: no retry files, task arguments never shown, SSH host key checking off for the reason in research.md R3
- [x] T004 [P] Create `.yamllint` and `.ansible-lint`, leaving out `.specify/`, `.claude/` and `specs/`
- [x] T005 [P] Create `.pre-commit-config.yaml` with the hooks in research.md R9, leaving out `.specify/` and `.claude/`
- [x] T006 [P] Create `.github/actionlint.yaml` ignoring only the unknown `queue` key message (research.md R5), with a comment saying when to remove it

---

## Phase 2: Foundational

**Purpose**: one place that installs tools, used by every workflow

- [x] T007 Create `.github/actions/setup/action.yml`: Python 3.13, `pip install --require-hashes`, the collection from `requirements.yml`, then SOPS and age; cloudflared only when its input `cloud` is true. Every download is checked against a pinned SHA-256, every action pinned by commit

**Checkpoint**: tools install the same way everywhere

---

## Phase 3: User Story 1 - A bad change cannot reach `main` (Priority: P1) 🎯 MVP

**Goal**: every push and pull request is checked without credentials, and `main` refuses a failing one

**Independent Test**: one throwaway pull request with deliberate faults is red for the stated reasons and cannot be merged; a clean one is green

### Tests for User Story 1

- [x] T008 [US1] Write `tests/test_check_secrets.py`: throwaway keys and files made at test time with `age-keygen` and `sops`. Cases: valid file passes; readable value, readable comment, value left readable by a SOPS option, wrong environment's key, missing recovery key, extra key, unknown file name and missing `.sops.yaml` each fail; no case prints the value. Also rules missing or keys repeated in `.sops.yaml`. Confirm they fail before T009

### Implementation for User Story 1

- [x] T009 [US1] Write `scripts/check_secrets.py` (research.md R6), enforcing data-model.md `Secrets file` (name, values, recipients) and data-model.md `Encryption key` (five different keys, recovery in every rule). It passes when there is neither a `secrets/` folder nor a `.sops.yaml`
- [x] T010 [US1] Write `scripts/checks.sh`: pre-commit on all files, ansible-lint, a syntax check of every file in `playbooks/`, `scripts/check_secrets.py`, then the tests in `tests/`. It runs everything, then fails if anything failed
- [x] T011 [US1] Write `.github/workflows/checks.yml`: every push and pull request, one job named `checks`, read-only token, no secret, 10-minute limit, newest run per branch, calling `scripts/checks.sh`
- [x] T012 [P] [US1] Write `README.md`: what pons does and does not own, and how to run the checks on Linux and on Windows through Docker
- [x] T013 [P] [US1] Correct `pons Infrastructure Repository Build Guide.md` where it allows a migration that is not backward compatible: the "Deploys" section and the "Risks" table (FR-021). Remove the matching "Known difference" note from `CLAUDE.md`
- [ ] T014 [US1] Run `scripts/checks.sh` in the Docker container on the laptop and fix what it finds. Open: Docker Desktop did not start on 2026-12-16. All but the Ansible checks passed on Windows directly, and everything passed in CI
- [x] T015 [US1] (owner) Open PR 1 "Check every change before it can merge (no server change)" with the files of T001 to T014 and `specs/`; record proof 1 from its run; the owner approves the merge
- [x] T016 [US1] (owner) Make `checks` required on `main` in GitHub, administrators included, after its first green run on `main`; read the setting back
- [x] T017 [US1] Open the throwaway pull request of proofs 2 and 3 in quickstart.md, with a made-up value only; record what each fault printed and that the merge was refused in `docs/proofs/0001-repository-and-access.md`; close it and delete its branch

**Checkpoint**: PR 1 is live. The MVP works on its own

---

## Phase 4: User Story 2 - CI can see and reach the production servers (Priority: P1)

**Goal**: a run started by hand lists the servers from terra's tags, reaches each through the gateway and changes nothing

**Independent Test**: from `main`, the connection test reaches `app` and `workers` for all three production environments with 0 changed

### Tests for User Story 2

- [x] T018 [P] [US2] Write `tests/test_read_access_token.py` with a fake cloud client: both values are masked before the file is written, the file is mode 600, an unknown target exits 2, a cloud error exits 1, and the values appear nowhere but in the masking lines
- [x] T019 [P] [US2] Write `tests/test_expected_servers.py`, running the playbook against small static lists: full list passes, extra server passes, one missing fails and names it, empty list fails, and dev's message says how to start it

### Implementation for User Story 2

- [x] T020 [US2] (owner) Provide terra's `compartment_ids` and `vault_ids` for prod, uat and dev (quickstart.md O1)
- [x] T021 [US2] Create `inventory/prod.oci.yml`, `inventory/uat.oci.yml` and `inventory/dev.oci.yml` (research.md R1), giving each server the name, groups, address and user in data-model.md `Server`. Use `filters`, never the host filter options
- [x] T022 [US2] Create `inventory/group_vars/all.yml` with the vault ids, the SSH settings of research.md R3, and each target's inventory file and roles from data-model.md `Target.Inventory file` and data-model.md `Target.Expected roles`
- [x] T023 [US2] Write `playbooks/expected-servers.yml` with the `listing:` message in contracts/commands.md; load `group_vars/all.yml` explicitly, so it also works when the list is empty
- [x] T024 [US2] Write `scripts/read_access_token.py` (research.md R4)
- [x] T025 [US2] Write `playbooks/connect.yml`: import `expected-servers.yml`; test the gateway for each server; log in; report name, system and processor type. Use the `gateway:` and `login:` messages in contracts/commands.md. One failing server does not hide the others
- [x] T026 [US2] Write `scripts/run-playbook.sh`: refuse a target outside data-model.md `Target`, write the cloud config and SSH key to the runner's temporary folder with mode 600, read the token, run the playbook, and remove the files on every exit
- [x] T027 [US2] Write `.github/workflows/connect.yml` per contracts/commands.md: input `target`, environment set from it, queue from data-model.md `Target.Queue` with `queue: max` and no cancelling, 15-minute limit

**Checkpoint**: code ready for PR 2; it is proved after the merge (Phase 8)

---

## Phase 5: User Story 3 - Unmerged work cannot touch production (Priority: P1)

**Goal**: show, as often as wanted, that the uat and dev set opens nothing in production

**Independent Test**: from an unmerged branch every attempt on production is refused, and every control works

### Tests for User Story 3

- [x] T028 [P] [US3] Write `tests/test_refusals.py` with fake answers: 403 and 404 from the cloud and 403 from the gateway count as refused; success, 401, 5xx, 530 and a timeout all fail the proof; a failing control fails the proof

### Implementation for User Story 3

- [x] T029 [US3] Write `scripts/refusals.py` with the three attempts and controls in research.md R8, printing a table and never a value
- [x] T030 [US3] Write `.github/workflows/credentials-proof.yml` with input `proof` and the `refusals` job in environment `uat`

**Checkpoint**: code ready for PR 2

---

## Phase 6: User Story 4 - Own secrets only, and the owner can recover all (Priority: P2)

**Goal**: five keys exist, each environment opens only its own value, and the recovery key opens all

**Independent Test**: 4 of 16 pairs open in CI; the recovery key alone opens all 4 on the laptop

### Tests for User Story 4

- [x] T031 [P] [US4] Write `tests/test_keys_proof.py` with throwaway keys: own key opens only its own, the recovery key opens all four, a key that opens too much or too little fails, and a missing tool is an error and not a refusal. Record SOPS's exact "no key matched" message (V4) in research.md

### Implementation for User Story 4

- [x] T032 [US4] (owner) Make the five keys, store four in GitHub and share the five public halves for `.sops.yaml` (quickstart.md O2). Keep the files until proof 10 has passed
- [x] T033 [US4] Create `.sops.yaml` with the public halves, meeting data-model.md `Encryption key.Public half`
- [x] T034 [US4] Write `scripts/keys-proof.sh` (research.md R7), working in a temporary folder that it removes
- [x] T035 [US4] Add the `keys` job to `.github/workflows/credentials-proof.yml`, once each for `staging`, `prod`, `shared` and `dev`, matching data-model.md `Target.SOPS_AGE_KEY`

**Checkpoint**: code ready for PR 2

---

## Phase 7: User Story 5 - Two runs never work on the same server at once (Priority: P2)

**Goal**: runs for the same servers wait in line, and none is lost silently

**Independent Test**: two production runs started together do not overlap

- [x] T036 [US5] Write `tests/test_workflow_queues.py`: every workflow job that calls `scripts/run-playbook.sh` sets a queue at job level, does not cancel running work, and maps `staging`, `prod` and `shared` to the same group, per data-model.md `Target.Queue`. Later briefs are then held to it

**Checkpoint**: every part of PR 2 is written

---

## Phase 8: Ship PR 2 and prove it

**Purpose**: GitHub only starts a workflow by hand once it is on `main`, so these proofs follow the merge

- [x] T037 [P] Write `docs/runbook.md` with three entries: failed connection (by `listing:`, `gateway:` and `login:`), replacing a login key, and a lost or exposed encryption or recovery key
- [x] T038 [P] Update `docs/github-settings.md` (required check, `SOPS_AGE_KEY`, queues), the connection test in `README.md`, the commands and current state in `CLAUDE.md`, and the inventory layout in `pons Infrastructure Repository Build Guide.md`
- [x] T039 End the Active Exception in `.specify/memory/constitution.md` as version 1.1.3. Only after T016
- [x] T040 (owner) Run `scripts/checks.sh`, then open PR 2 "Reach the servers from CI, read-only (no server change)"; the owner approves the merge
- [x] T041 [US2] Run `connect.yml` for `staging` from `main` (proof 4). If the inventory plugin fails on this Ansible version (V1), stop and bring the owner the two options in research.md. Record V2
- [x] T042 [US2] (owner) Finish proof 4: run `prod` and `shared`, each approved by the owner; record in `docs/proofs/0001-repository-and-access.md`
- [ ] T043 [US2] (owner) Proof 5: the owner starts dev, the test reaches it, the owner stops dev, the test says how to start it; record both runs in `docs/proofs/0001-repository-and-access.md`
- [x] T044 [US3] From a scratch branch, run proofs 6, 7 and 11; record them in `docs/proofs/0001-repository-and-access.md`
- [ ] T045 [US4] (owner) Run proof 9, approving `prod` and `shared`; the owner runs proof 10 on the laptop, stores the recovery key in two offline places, then deletes the key files
- [x] T046 [US5] (owner) Run proof 8, with one `prod` run left waiting for approval; record V3, and add its consequence to `docs/runbook.md`

**Checkpoint**: all five stories are proved

---

## Phase 9: Polish

- [ ] T047 Search the log of every run for secrets (proof 12); record the runs searched in `docs/proofs/0001-repository-and-access.md`
- [ ] T048 [P] In terra, open a documentation pull request filling row 19 of `docs/proofs/0011-split-pons-credentials.md`
- [ ] T049 Record V1 to V4 in `specs/001-repository-and-access/research.md`, tick the finished tasks here, and tick brief 1 in the build guide's "Build order"
- [ ] T050 (owner) Open PR 3 "Record the proofs of repository and access (no server change)" with `docs/proofs/0001-repository-and-access.md`, linked to the terra pull request; delete the scratch branch after the merge

---

## Dependencies & Execution Order

```text
Setup (T001-T006) -> T007 -> US1 (T008-T017) = PR 1 -> required check
                                  |
                                  v
        US2 (T018-T027)   US3 (T028-T030)   US4 (T031-T035)
                 \               |               /
                  US5 (T036) -> T037-T040 = PR 2 -> proofs T041-T046 -> T047-T050 = PR 3
```

- **US1** stands alone and ships first.
- **US3** needs the ids from T020 and the files from T021, T022 and T024.
- **US4** is independent of US2 and US3, except that T035 edits the workflow made in T030.
- **US5** needs the workflow from T027.
- **Owner inputs that block**: T020 blocks T021 onwards; T032 blocks T033. The tests, T024 and T034 can be written before either arrives.

### Parallel opportunities

- Setup: T002 to T006 together.
- US1: T012 and T013 alongside T008 to T011.
- PR 2: the tests T018, T019, T028 and T031 together; T037 and T038 together.

### Example

```text
While waiting for the owner's ids and keys:
  T018 tests/test_read_access_token.py
  T028 tests/test_refusals.py
  T031 tests/test_keys_proof.py
```

## Implementation Strategy

1. **MVP**: T001 to T017. Every later change is then checked, and a readable secret cannot be merged.
2. **PR 2**: the three remaining P1 and P2 code parts together, since they share one wrapper and setup.
3. **Proofs**, staging first. Its run needs no approval and settles the biggest unknown (V1).
4. **PR 3**: results only.

No task changes anything on a server. Tasks marked (owner) wait for the owner each time.

## Phase 10: Convergence

- [x] T051 Stop a `prod` or `shared` run that waits for approval from holding up `staging` runs in `.github/workflows/connect.yml`, without weakening the approval (FR-013) or letting two runs overlap (FR-019). If GitHub cannot do all three, bring the owner the choice and record it in `research.md` R5. Update `docs/runbook.md` `run-stays-pending` to match, and name brief 7 (automatic staging deploys) as well as brief 5 in `research.md` V3 per Edge Cases "A run waiting for approval" (contradicts)
- [x] T052 (owner) Decide about the five encryption keys, which the agent made on 2026-12-16 at the owner's request: accept them, or replace them by following `quickstart.md` O2 personally while no secrets file exists. Record the decision in `docs/proofs/0001-repository-and-access.md`; after a replacement, update `.sops.yaml` and repeat proofs 9 and 10. Decide before T045 deletes the key files per FR-018 (contradicts)
- [x] T053 Write `tests/test_connect.py` for the failures in `playbooks/connect.yml`: token refused, tunnel down and login failed each give the message in `contracts/commands.md` and name the server, the run fails, and the other server is still reported. Fix what it finds per US2/AC5 and FR-011 (partial)
- [x] T054 Make `scripts/run-playbook.sh` exit 1 when the playbook fails, keeping 2 for wrong usage or a missing input, and correct `tests/test_run_playbook.py`, which expects Ansible's own code per plan: contracts/commands.md rule 1 (contradicts)
- [x] T055 Lint and format-check the Python in `scripts/` and `tests/` from `scripts/checks.sh`, with one tool pinned in `requirements-dev.in`, and fix what it finds per FR-001 (partial)
- [ ] T056 Update "Current state" in `CLAUDE.md` to the finished state of brief 1, in the same pull request as T050 per FR-022 (partial)
- [x] T057 Add `scripts/targets.py` and `scripts/install-tools.sh` to the table in `contracts/commands.md`, or remove them if they are no longer needed per plan: Source Code (unrequested)
