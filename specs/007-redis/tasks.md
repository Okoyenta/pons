---
description: "Task list for spec 007, Redis for apps"
---

# Tasks: Redis for apps (one Valkey cache per environment on `workers`)

**Input**: Design documents from `specs/007-redis/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/ (store.md, app-settings.md, alerts.md),
quickstart.md

**Tests**: included. The constitution's definition of done requires `checks.yml` to pass, and every earlier spec tests
its models, templates, firewall rules, workflow queues and alert rules the same way.

**Organization**: by user story, delivered in the plan's four pull requests: PR 1 (passwords), PR 2 (the stores,
firewall and monitoring, with a uat run), PR 3 (app settings), PR 4 (proof). The stores themselves (Phase 2) block every
story. Tasks marked **(owner)** need the owner: a merge, an approval, or a run that changes a server.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1 to US6 of spec.md

---

## Phase 1: Setup

- [x] T001 Commit `specs/007-redis/` (spec, plan, research, data model, contracts, quickstart, tasks, checklist) on branch `007-redis`; open PR 0 "Plan Redis for apps: one Valkey cache per environment on workers (no server changes)"; merge after review **(owner)**
- [x] T002 [P] Look up the newest stable `valkey/valkey` Debian tag and its index digest, check that the index lists `linux/arm64` (research.md R1, V1), and note both in `specs/007-redis/research.md` R1 for T012

---

## Phase 2: Foundational (blocks every story)

### PR 1: passwords for a third engine (no server change)

- [x] T003 [P] Teach `scripts/passwords.py` `--cache-logins`, which appends `cache: []` with its comment to `environments/products.yml`; until then the line is absent and no cache login exists, as `drill_logins` does for the drill, so `main` never lists a login without its file (data-model.md Products list; corrected during implementation: adding `cache: []` by hand would have needed the two `metrics` files in the same pull request, and the workflow runs only from `main`)
- [x] T004 Teach `scripts/databases_model.py` the engine `valkey`: read `cache:`, check its names as `product_faults` does plus the reserved `proofa`, `proofb`, and list per environment (`prod`, `staging`) one `metrics` login and one product login per name, each with `kind`, `prefix` and `file` (data-model.md Cache login.name, Cache login.environment, Cache login.kind, Cache login.prefix, Cache login.file)
- [x] T005 [P] Tests for T004 in `tests/test_databases_model.py`: an empty list gives two `metrics` logins; a name gives two product logins with prefix `<name>:`; an invalid, reserved or repeated name is refused; a name needn't be in `products:`
- [x] T006 Extend `scripts/passwords.py` (`ENGINES`, `logins()`) to make missing `secrets/<env>/valkey/<login>.sops.yaml` files, and add `add_cache(root, name)`, which edits the one-line `cache:` list as `add_product` edits `products:` (data-model.md Cache login.file)
- [x] T007 [P] Tests for T006 in `tests/test_passwords.py`: valkey files listed and made for both environments; `add_cache` keeps the file's comments, refuses a repeated or invalid name, and reads back
- [x] T008 [P] Add `valkey` to `.sops.yaml` as rules of their own for staging and prod (`secrets/<env>/valkey/`), not for shared; extend `scripts/check_secrets.py` and `tests/test_check_secrets.py` so that each valkey file has the environment's key and the recovery key, and a file without a login (or a login without a file) is refused
- [x] T009 Add the inputs `cache_logins` (once) and `cache` (a name; empty: none) to `.github/workflows/passwords.yml`, and `valkey` to `renew`; each with its pull request title; update the run name and the runbook references (`docs/runbook.md` `cache-logins-switch-on`, `cache-product-add`); `scripts/versions.py` lets one pull request add both environments' cache passwords
- [x] T010 Run `scripts/checks.sh`; open PR 1 "Teach the passwords workflow to make cache passwords (no server changes)"; merge after review **(owner)**
- [x] T011 Run the `passwords` workflow with `cache_logins` to write `cache: []` and make the two `metrics` files; review and merge its pull request **(owner)**

### PR 2, first part: the stores

- [x] T012 Create `roles/cache/defaults/main.yml`: `cache_image` from T002 (data-model.md Store.Image), the folder `/opt/pons/cache-<env>/` and the metrics folder (data-model.md Files on workers)
- [x] T013 Add `cache_stores` to `inventory/group_vars/all.yml`: prod port 6380, memory 128m, maxmemory 90mb; staging 6381, 64m, 44mb (data-model.md Store.Port, Store.Container limit, Store.Data ceiling)
- [x] T014 [P] Create `roles/cache/templates/valkey.conf.j2` from contracts/store.md `valkey.conf` (data-model.md Store.Data ceiling, Store.Eviction, Store.Persistence)
- [x] T015 [P] Create `roles/cache/templates/compose.yml.j2` from contracts/store.md `compose.yml`: project `cache-<env>`, user 999, read-only, tmpfs `/data`, no capabilities, ports on `127.0.0.1` and the private address from facts, the health check (data-model.md Store.Compose project, Store.Port, Store.Container limit, Store.Persistence)
- [x] T016 [P] Create `roles/cache/templates/users.acl.j2` from contracts/store.md `users.acl`: `default` off, `metrics`, then the product logins sorted by name, each with `#<sha256>` from the login's password (data-model.md Store.Logins, Cache login.kind, Cache login.prefix)
- [x] T017 [P] Create `roles/cache/templates/expected.prom.j2`: `pons_expected_container{project="cache-<env>",service="valkey"} 1` (research.md R10)
- [x] T018 Write `roles/cache/tasks/main.yml` and `roles/cache/handlers/main.yml` for one environment (`cache_environment`):
  - make the folder;
  - render `valkey.conf` and `compose.yml`;
  - open each login's password with `community.sops` (`no_log`, skipped in check mode), render `users.acl` (0400, owner 999) and the metrics file (0440 root:999, folder 0750);
  - start the project with `community.docker.docker_compose_v2` and wait until healthy;
  - restart only when `valkey.conf` or `users.acl` changed;
  - write the expected-container file in `/var/lib/pons/metrics/`.
  Built without a handlers file: the restart is a task after the project, as in the databases role.

  Cites data-model.md Files on workers and research.md R2, R8, R9.
- [x] T019 Create `playbooks/cache.yml`:
  - import `playbooks/expected-servers.yml`;
  - check that `target` is `staging`, `prod` or `uat`;
  - for `uat`, set up both stores with throwaway passwords made in memory and a throwaway product login, as `playbooks/databases.yml` does for uat (research.md R7);
  - otherwise set up the target's store only, on `role_workers`.
- [x] T020 [P] Create `roles/cache/README.md`: what the role does, its variables and where they come from, the restart rule (research.md R8), and that nothing is written to disk
- [x] T021 [P] Tests in `tests/test_cache.py`:
  - render `valkey.conf.j2`, `compose.yml.j2` and `users.acl.j2` with sample values and fixed sample passwords;
  - check maxmemory is at most 75% of the limit, persistence off, no `volumes:` for data, ports only on `127.0.0.1` and the private address, the health check never naming a password, `default off` first, and each product's `~<p>:*` and refused commands;
  - check `playbooks/cache.yml` refuses another target and marks every secret task `no_log`.

**Checkpoint**: the stores can be set up on uat; nothing has reached `workers` yet.

---

## Phase 3: User Story 2 - Staging and prod cannot touch each other's keys (Priority: P1)

**Goal**: separate stores, logins and passwords; a product login limited to its prefix, and no login can change the
store.

**Independent Test**: quickstart.md step 4: each environment's temporary password is refused by the other's store, a
product login gets `NOPERM` outside its prefix and on admin commands, and containers on separate networks can't reach
each other.

- [x] T022 [US2] Check in `tests/test_cache.py` that the rendered `users.acl` for staging and for prod contain no common hash from different sample passwords, and that `playbooks/cache.yml` for one target opens only `secrets/<target>/valkey/` (Constitution IV)
- [x] T023 [US2] Create `.github/workflows/cache.yml`:
  - inputs `target` (`staging`, `prod`), `drill` (`none` only for now) and `proof` (`false` only for now);
  - a `preview` job: environment `staging`, no age key, `--check --diff` through `scripts/run-playbook.sh`, queue `servers-prod`;
  - an `apply` job: environment `${{ inputs.target }}`, `SOPS_AGE_KEY`, the run lock, summary naming the store it restarts (contracts/store.md "The `cache` workflow").
  Built with `target` only; `drill` and `proof` arrive with PR 4 (contracts/store.md).
- [x] T024 [US2] Add `cache.yml` to the expectations of `tests/test_workflow_queues.py` and any workflow-list test (`tests/test_run_playbook.py`), and check the job timeouts

**Checkpoint**: each environment is set up by its own run with its own key.

---

## Phase 4: User Story 3 - Only the two production servers can connect (Priority: P1)

**Goal**: the host firewall lets only `app` reach 6380 and 6381; nothing listens publicly.

**Independent Test**: quickstart.md steps 1, 2 and 5. From `app`, `NOAUTH` (reached). From dev and uat, no connection.
`ss -ltn` shows only `127.0.0.1` and the private address.

- [x] T025 [US3] Add the `cache_clients` rule and its drop to `roles/firewall/templates/firewall.nft.j2` after the AI database's rule (contracts/store.md "Firewall"); `cache_clients` in `inventory/group_vars/all.yml` (`[]`), `role_workers.yml` (app's address from facts) and `role_uat.yml` (`["{{ private_network }}"]`)
  Corrected while building: the rule is `ct original proto-dst { 6380, 6381 }` in the forward chain, with no drop of its own (contracts/store.md "Firewall", research.md R4).
- [x] T026 [P] [US3] Extend `tests/test_firewall_rules.py`: the accept for `cache_clients` on 6380 and 6381, the drop after it, and the two rules that must never go still present
- [x] T027 [P] [US3] Document `cache_clients` in `roles/firewall/README.md`'s table and list of rules

**Checkpoint**: the firewall rule can be tested on uat.

---

## Phase 5: User Story 4 - The owner hears when a store is down, nearly full, or throwing keys away (Priority: P1)

**Goal**: metrics in Prometheus, logs in Loki, three new alerts plus `ServiceDown`, runbook entries and a dashboard row.

**Independent Test**: quickstart.md steps 3, 6 and 7: `redis_up` 1 for both stores; the fill raises `CacheEvicting`
and `CacheMemoryNearCeiling`; stopping staging raises `ServiceDown`.

- [x] T028 [US4] In `roles/monitoring/templates/compose.yml.j2`, mount `/opt/pons/cache-prod/metrics` and `/opt/pons/cache-staging/metrics` read-only into Alloy at `/etc/alloy/cache/<env>`, only where `cache_stores` is defined and on `workers` (data-model.md Files on workers)
- [x] T029 [US4] In `roles/monitoring/templates/config.alloy.j2`, add one `prometheus.exporter.redis` per environment with `redis_addr` (the private address and the store's port), `redis_user = "metrics"`, `redis_password_file`, `config_command = "-"`; scrape every 60 s; relabel `job="cache"`, `environment`, `service="valkey"`; keep only contracts/alerts.md "Metrics kept" (research.md R10, V7)
  Built with `127.0.0.1:<port>`, the password through `local.file` as a secret, label `env`, and only for stores whose metrics password exists (research.md R10).
- [x] T030 [P] [US4] Create `roles/monitoring/files/rules/cache.yml` with `CacheNotAnswering`, `CacheMemoryNearCeiling` and `CacheEvicting` exactly as contracts/alerts.md, each with `severity`, `environment` in the summary, and its `runbook` annotation
- [x] T031 [P] [US4] Create `roles/monitoring/files/rule-tests/cache.test.yml`: each alert fires on its sample and does not just under its threshold; prod's `CacheNotAnswering` is critical and staging's warning
- [x] T032 [P] [US4] Add the "Cache" row to `roles/monitoring/files/dashboards/overview.json`: memory against ceiling, evictions per minute, connected clients, hit ratio, per environment; keep `tests/test_dashboards.py` passing
- [x] T033 [US4] Make sure the monitoring role deploys `cache.yml` and its tests run in the checks (`tests/test_alert_rules.py`, `scripts/checks.sh`'s `promtool` step), and that `tests/test_monitoring_labels.py` accepts the new labels and no others
- [x] T034 [P] [US4] Add the runbook entries of contracts/alerts.md to `docs/runbook.md`: `cache-not-answering`, `cache-memory-near-ceiling`, `cache-evicting`, `cache-password-rotate`, `cache-product-add`, `cache-product-remove`, `cache-needs-persistence`, and a cache paragraph in `service-down`

**Checkpoint**: PR 2's content is complete.

### PR 2: uat, merge and the first runs

- [x] T035 Add `playbooks/cache.yml` (target `uat`) to `scripts/uat-test.sh` after `server.yml`, with the check from uat that a TCP connect to prod `workers`' private address on 6380 fails (quickstart.md step 1)
- [x] T036 Add `playbooks/cache.yml` (preview of both targets, reading no secret) to `scripts/compare.sh` for `drift`, and extend `tests/test_compare.py`
- [x] T037 [P] Update the build guide's memory budget in `pons Infrastructure Repository Build Guide.md`: the `workers` row "Valkey cache, Compose projects `cache-prod` and `cache-staging`: 128 MB + 64 MB", and the worker share falling to about 2.36 GB (research.md R13)
- [x] T038 [P] PATCH the constitution to 1.2.1 in `.specify/memory/constitution.md`: the Runtime row lists `cache-prod` and `cache-staging`; a dated line under Active Exceptions' history saying why
- [x] T039 Run `scripts/checks.sh`; open PR 2 "Run a Valkey cache for prod and for staging on workers, open to app only, with alerts"
- [x] T040 Create uat with terra's `uat` workflow; run uat from PR 2's branch (`server`, then `cache` target `uat` through `scripts/uat-test.sh`); a second run reports 0 changed; record the runs in PR 2; destroy uat **(owner)**
- [x] T041 Merge PR 2 **(owner)**; run `server` for prod (firewall, owner approves after the preview); run `cache` for `staging`, then for `prod` (owner approves); run each again and record 0 changed and 0 restarted (quickstart.md step 2, SC-005)
- [x] T042 Run `monitoring` for prod (owner approves); check `redis_up` 1 for both environments, the Cache row, and no `NOPERM` in the stores' logs in Loki (quickstart.md step 3, research.md V7) **(owner)**
  Done 2026-12-27 (run 52055287840): `redis_up` 1 and the store's statistics in Prometheus, read by each proof. The Loki search for `NOPERM` was replaced by the proof reading `INFO errorstats` as `metrics` (pull requests 85 to 87; `docs/proofs/0007-cache.md`, V5).

**Checkpoint**: both stores run, are watched, and are reachable from `app` only.

---

## Phase 6: User Story 1 - An app asks for its environment's store and uses it (Priority: P1)

**Goal**: `cache: <name>` in an app's configuration gives its containers `REDIS_URL` and `REDIS_PREFIX`.

**Independent Test**: with sample configuration in the tests, the rendered env file holds both settings for the right
environment and nothing of the other; quickstart.md step 4 stores and reads a key from `app` and `workers` through the
same address an app gets.

- [x] T043 [US1] Add `cache` to the app schema in `scripts/versions.py`: it must be a name in `environments/products.yml` `cache:` with a file `secrets/<env>/valkey/<name>.sops.yaml`; add `REDIS_URL` and `REDIS_PREFIX` to `RESERVED` (data-model.md Cache request, Store settings)
- [x] T044 [P] [US1] Tests in `tests/test_versions.py`:
  - an app with a known `cache:` passes;
  - an unknown name, or one without a file, is refused with one line naming the file and the key;
  - `REDIS_URL` or `REDIS_PREFIX` in `settings` or `secrets` is refused.
- [x] T045 [US1] In `playbooks/deploy.yml`:
  - open each `cache:` login's password (`no_log`, skipped in check mode);
  - add `REDIS_URL` (`redis://<name>:<password>@<workers' private address>:<port>/0`, the password URL-encoded) and `REDIS_PREFIX` (`<name>:`) to each of that app's containers' secret environment, next to `DATABASE_URL`;
  - take `workers`' address from facts and the port from `cache_stores`.

  Cites data-model.md Store settings, Store.Port and research.md R11.
- [x] T046 [P] [US1] Extend `tests/test_apps_playbook.py`: the settings are built only for apps with `cache:`, the task is `no_log`, and staging's run never opens a prod file
- [x] T047 [P] [US1] Update `specs/006-release-pipeline/contracts/versions.md` (the configuration example gains an optional `cache:` line) and `roles/apps/README.md`
- [x] T048 [US1] Open fabrica's pull request adding `REDIS_URL` and `REDIS_PREFIX`, and the rules of contracts/app-settings.md "What the app must do", to its runtime contract; link it in `specs/007-redis/contracts/app-settings.md` **(owner)**
- [x] T049 [US1] Run `scripts/checks.sh`; open PR 3 "Give apps that ask for it their environment's cache address and login (no server changes)", linking T048; merge after review **(owner)**

**Checkpoint**: a product can ask for the cache by configuration and one password file per environment.

---

## Phase 7: User Story 5 - Full, restarted or rebuilt, a store behaves as agreed (Priority: P2)

**Goal**: at the ceiling it evicts and stays up within its limit; a restart empties it; nothing reaches the disk.

**Independent Test**: quickstart.md steps 6 and 8.

- [x] T050 [US5] Create `playbooks/cache-proof.yml` for one target (research.md R12):
  Built so that `playbooks/cache.yml` is untouched: the proof sets the store up as the repository has it, then again with the temporary logins, then without them. The dev check is `playbooks/cache-dev-check.yml`, run by the workflow with target `dev`.
  - make `proofa` and `proofb` with passwords in memory (`no_log`);
  - re-render `users.acl` with them and restart the store;
  - run the checks below from throwaway `valkey-cli` containers of `cache_image` on `app` and on `workers`, recording pass or fail per check, never a value;
  - restart the store without the proof logins and check that `proofa` gets `WRONGPASS`.

  The checks:
  - quickstart.md step 4's table;
  - step 8's restart test (`proofa:r` gone and `DBSIZE` 0 after a container restart);
  - `docker diff` empty (research.md V2);
  - the health check, unhealthy without `metrics` (V6).
- [x] T051 [US5] Add the `fill` drill to `playbooks/cache-proof.yml`: staging only; `valkey-benchmark` as `proofa` writes `SETRANGE proofa:__rand_int__ 10239 x` until three times `maxmemory` has been written. Record `evicted_keys`, health, the container's peak memory and `mem_fragmentation_ratio`, and refuse to go on if the peak passes 90% of the limit (research.md R3, V3)
- [x] T052 [US5] Add the inputs `drill` (`none`, `fill`, `down`; `fill` and `down` refused for prod) and `proof` to `.github/workflows/cache.yml`; `down` stops `cache-staging` until the next run without a drill, which starts it again
- [x] T053 [P] [US5] Tests: `tests/test_cache.py` checks that the proof playbook marks every task holding a password `no_log`, refuses `fill` and `down` for prod, and always ends by restarting without the proof logins; `tests/test_workflow_queues.py` still passes
- [x] T054 [US5] Run `scripts/checks.sh`; open PR 4 "Add the cache's proof and drills (changes a store only when run)"; merge after review **(owner)**

**Checkpoint**: the proof can run.

---

## Phase 8: User Story 6 - The stores are described by the repository and stay that way (Priority: P2)

**Goal**: digest-pinned image, second run unchanged, drift reports any difference, passwords never changed by a run.

**Independent Test**: quickstart.md step 2's second runs; a `drift` run after a hand change on uat or staging reports
it.

- [x] T055 [US6] Extend `tests/test_cache.py`: `cache_image` has a `@sha256:` digest; the role never makes or changes a password (only `scripts/passwords.py` writes under `secrets/`); every task that could restart a store is gated on a changed file
- [x] T056 [US6] Run `drift` by hand after T041 and check that the cache previews show no difference (quickstart.md step 2) **(owner)**

---

## Phase 9: Proof runs (all stories)

- [x] T057 Run `cache`, `staging`, `proof: true`, then `prod`, `proof: true` (owner approves prod); record quickstart.md steps 4 and 8 in `docs/proofs/0007-cache.md` (US1, US2, SC-001, SC-002) **(owner)**
- [x] T058 Start dev with the `dev` workflow; from dev, `nc -z -w 5` to `workers`' private address on 6380 and 6381 through a read-only proof task; both fail; stop dev; record (quickstart.md step 5, US3, SC-003) **(owner)**
- [x] T059 Run `cache`, `staging`, `drill: fill`; record the result, the peak memory and fragmentation, and the two alert mails with times; then `cache`, `staging` to empty it and record the alerts resolving (quickstart.md step 6, US4, US5, SC-004) **(owner)**
- [x] T060 Run `cache`, `staging`, `drill: down`; record `ServiceDown`'s mail and time; then `cache`, `staging`; record it resolved (quickstart.md step 7, US4, SC-004) **(owner)**
- [x] T061 Extend the `databases` workflow's log search (`scripts/search_values.py`) to `secrets/<env>/valkey/`; search the logs and summaries of every `passwords`, `cache`, `deploy` and `monitoring` run of this work: 0 found (quickstart.md step 9, SC-008)
- [ ] T062 After seven days, record each store's peak memory from cAdvisor against 128 MB and 64 MB (SC-006) in `docs/proofs/0007-cache.md`, by a small pull request

---

## Phase 10: Polish & Cross-Cutting Concerns

- [x] T063 [P] Write `docs/proofs/0007-cache.md` from T040 to T061, with every run's address and V1 to V7's outcomes
- [x] T064 [P] Update `README.md` (the `cache` workflow, the new role) and `CLAUDE.md`'s "Current state" (since which date the stores run, the proof record) and its Commands section
- [x] T065 [P] Update the project memory's brief 13 entry and mark brief 13 built in the build guide's "Build order"
- [ ] T066 Run `scripts/checks.sh`; open PR 5 "Record the cache's proofs"; merge after review **(owner)**

---

## Dependencies & Execution Order

- **Setup (T001, T002)** first. T002 feeds T012.
- **PR 1 (T003 to T011)** blocks everything that opens a password, so T018 needs T011's files.
- **Phase 2's stores (T012 to T021)**, then **US2 (T022 to T024)**, **US3 (T025 to T027)** and **US4 (T028 to T034)**:
  together PR 2. T035 to T042 run it: uat before merge (T040), then servers. T042 needs T041 (the metrics files must
  exist before Alloy reads them).
- **US1 (T043 to T049)**, PR 3: depends on PR 1 only for the code. Its settings answer only once T041 has run.
- **US5 (T050 to T054)**, PR 4: needs PR 2 merged.
- **US6 (T055, T056)**: T055 goes with PR 2 or PR 4; T056 after T041.
- **Proof (T057 to T062)**: after PR 4 and T042. T059 and T060 need the alerts (T042).
- **Polish (T063 to T066)** last.

Stories in priority order are all P1 (US1 to US4), but US2 to US4 are delivered before US1. An app's settings are
useless before the stores they point to exist, and the stores can't merge without their isolation, firewall and alerts
(Constitution IV, VI, IX).

## Parallel Opportunities

- PR 1: T003, T005, T007, T008 alongside T004 and T006 (different files; tests follow their code).
- PR 2: the templates T014 to T017; T020 and T021; T026 and T027; T030, T031, T032, T034; T037 and T038.
- PR 3: T044, T046, T047 alongside T043 and T045.
- PR 3 (US1) can be written while PR 2 waits for its uat run.
- Polish: T063, T064, T065.

```text
# PR 2 templates together:
T014 valkey.conf.j2 | T015 compose.yml.j2 | T016 users.acl.j2 | T017 expected.prom.j2
# PR 2 monitoring together:
T030 rules/cache.yml | T031 rule-tests/cache.test.yml | T032 overview.json | T034 docs/runbook.md
```

## Implementation Strategy

**MVP**: PR 1 and PR 2, which is Phase 2 with US2, US3 and US4. That gives two watched, isolated stores reachable
from `app` only. US1 (PR 3) then makes them usable by a product through configuration. The proof (PR 4 and Phase 9)
records the brief's done criteria without waiting for a product.

Each PR passes `scripts/checks.sh`. PR 2 passes its uat run before merge. Every run that changes a server waits for
the owner's approval of that run. Rollback is reverting the PR and running `cache` and `server` again. Removing a store
deletes only rebuildable data, so it needs no fresh dump (Constitution VII).
