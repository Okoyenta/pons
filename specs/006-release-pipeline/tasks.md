---
description: "Tasks for Release Pipeline"
---

# Tasks: Release Pipeline

**Input**: Design documents from `/specs/006-release-pipeline/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/versions.md](contracts/versions.md), [contracts/deploy.md](contracts/deploy.md),
[contracts/runtime.md](contracts/runtime.md), [contracts/registry-cleanup.md](contracts/registry-cleanup.md),
[contracts/alerts.md](contracts/alerts.md), [quickstart.md](quickstart.md)

**Tests**: included. The plan asks for them (version and promotion checks, the run lock, the merge rule, queues and
timeouts, alert rules, log safety), because a wrong check here ships an untested image to prod or lets two runs collide.

**Organization**: one phase per user story. The three P1 stories are ordered by what they need: US3 (the run lock) comes
first, because staging may not deploy by itself while a prod approval can block it. Each task names its pull request
from plan.md "Delivery" (PR 1 to PR 10). Checkpoints mark where a pull request is complete.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, nothing unfinished it depends on)
- **[Story]**: the user story it serves (spec.md)
- **(owner)**: only the owner can do it, or it needs the owner's approval first, each time
- "Step N" is the numbered step in quickstart.md. Results go in `docs/proofs/0006-release-pipeline.md`
- "Data-model `X.y`" cites the entity and field in data-model.md that holds the canonical rule
- No task decrypts a SOPS file or reads a vault value on a laptop; only workflow runs do (Constitution, Agent Working
  Agreements)

---

## Phase 1: Setup

**Purpose**: the linked requests and terra's values every later phase needs

- [X] T001 (owner) Ask terra for the clean-up change of `contracts/registry-cleanup.md` (its code and `docs/pons/image-registry.md`), and for proofs 7 and 12 of terra `docs/proofs/0015-app-image-registry.md` to be recorded; link the issue or pull request in `specs/006-release-pipeline/research.md` "Owner actions" O3
- [ ] T002 (owner) Ask fabrica for the release bot (a GitHub App with `pull_requests: write` on pons only, pushing from its own fork), `pons-test` releases 1 to 5 of `contracts/runtime.md`, and the guide corrections listed there; link the request in `specs/006-release-pipeline/research.md` O3
- [X] T003 [P] Copy terra's prod outputs `registry_host` and `registry_repositories` into `inventory/group_vars/all.yml` with a comment naming terra spec 015 (values from terra's recorded outputs; ask the owner if they are not in terra's docs); no secret is involved (owner's decision 2026-12-26: `registry_host` and the repositories' names only; the path `<namespace>/fabrica/` is read from `pons-registry-fetch`'s `repository_prefix` at run time and never shown)
- [X] T004 [P] Add `scripts/run_lock.py` and `scripts/run-lock.sh` to `scripts/server-level-paths.txt` (plan.md Source), on PR 1's branch

---

## Phase 2: Foundational

**Purpose**: the files every story reads and the check that guards them (PR 4, first half). Nothing deploys until it exists.

- [X] T005 [P] Write tests first in `tests/test_versions.py` for the schema: an image key not in `registry_repositories`, a digest not matching data-model `Version file.digest`, an image unused or missing (data-model `Version file.images.<image>`), an app name outside data-model `App configuration.apps.<app>`, a container without `memory` (data-model `App configuration..memory`), a `server` outside data-model `App configuration..server`, a `port`/`host_port` on a worker or a `host_port` used twice across both environments (data-model `App configuration..port`), a `settings` key named like a secret (data-model `App configuration.settings`), a `database` not in `environments/products.yml` (data-model `App configuration.database`), a `migrate.image` not in the version file (data-model `App configuration.migrate`), `wait` not a positive integer (data-model `App configuration..wait`); each refused with one line naming file, key and reason
- [X] T006 Implement the schema mode of `scripts/versions.py` (contracts/versions.md, mode "(none)"): standard library and PyYAML only, exit 0 or 1, output names files, keys, images and digests only
- [X] T007 [P] Create `environments/staging/versions.yml` and `environments/prod/versions.yml` with `images: {}`, and `environments/staging/config.yml` and `environments/prod/config.yml` with `apps: {}`, each with the header comment of contracts/versions.md
- [X] T008 [P] Accept `secrets/<env>/apps/<app>.sops.yaml` in `scripts/check_secrets.py` (data-model `App secrets`): recipients are that environment's key and the recovery key; extend `tests/test_check_secrets.py`
- [X] T009 Call `python3 scripts/versions.py` from `scripts/checks.sh` as check "version files"; make the checkout in `.github/workflows/checks.yml` fetch `main`'s full history (`fetch-depth: 0`) for the promotion mode

**Checkpoint**: `scripts/checks.sh` passes with empty files; T005's tests pass.

---

## Phase 3: User Story 3 - A waiting prod deploy never holds up staging, and runs never overlap (Priority: P1)

**Goal**: approval jobs leave GitHub's queue; every server run takes the run lock (research.md R1). PR 1.

**Independent Test**: on uat, two `server` runs started at once never overlap and neither is cancelled; in prod (V1,
Step 6 and Step 8), a `prod` run left unapproved does not stop a staging run.

### Tests for User Story 3

- [X] T010 [P] [US3] Write tests first in `tests/test_run_lock.py`, against a local folder standing in for the server: the first taker gets the lock (data-model `Run lock.taken`); a second waits and gets it after release; a waiter gives up after its limit naming the holder (data-model `Run lock.wait`, with the limit shortened by a variable); a lock older than its stale age is taken over with a warning (data-model `Run lock.stale`); the lock is released after a failing command (data-model `Run lock.released`); two processes started together never hold it at once
- [X] T011 [P] [US3] Change `tests/test_workflow_queues.py`: jobs in environment `prod` or `shared` have no `concurrency`; every other job that reaches a server keeps its queue; every job that runs `run-playbook.sh`, `compare.sh` or `uat-test.sh` has `timeout-minutes` of 60 or less; `run-playbook.sh` calls `scripts/run_lock.py` before `ansible-playbook` and releases in its `trap`

### Implementation for User Story 3

- [X] T012 [US3] Implement `scripts/run_lock.py` (`take`, `release`): runs `ansible` ad hoc with the same inventory, gateway and key as `run-playbook.sh` against the first server of the target's set (data-model `Run lock.place`); through `scripts/run-lock.sh`: `mkdir /var/lib/pons/run-lock` with mode 0700 under a short `flock`, and a `holder` file (token, run address from `GITHUB_SERVER_URL`/`GITHUB_REPOSITORY`/`GITHUB_RUN_ID`, start, the holder's limit `PONS_RUN_LOCK_HOLD`); wait, stale and release rules as T010; prints holder address and age only; writes a line to `GITHUB_STEP_SUMMARY` when it waited or took over
- [X] T013 [US3] Call `scripts/run_lock.py take` in `scripts/run-playbook.sh` after the credentials are written and before `ansible-playbook`, and `release` in its `trap` (before the work folder is removed)
- [X] T014 [US3] Remove `concurrency` from every job that may run in environment `prod` or `shared` and reaches servers: `server` `apply`, `connect`, `databases` `apply` and `proof`, `monitoring` `apply`, `backups` `apply`, `start` and `proof`, `restore` `apply` in `.github/workflows/`; give `backups` `start` and `restore` `apply` (240 minutes) a job-level `PONS_RUN_LOCK_HOLD` of their timeout and 5 minutes; a comment in each points to research.md R1
- [X] T015 [US3] Replace runbook entry `run-stays-pending` with `run-waiting-approval`, and add `run-lock-held`, in `docs/runbook.md` (contracts/alerts.md); update `docs/github-settings.md` "Runs on the same servers wait in one queue" to describe the queue and the lock
- [X] T016 [US3] Run `scripts/checks.sh`; open PR 1 "Let a run that waits for the owner's approval stop holding up every other run" with its rollback path (revert)
- [X] T017 [US3] (owner) Run `server` for uat from PR 1's branch (terra's `uat` first), with a second `server` run for uat started while the first runs: the second waits on the lock, then passes (`uat-tested` green); destroy uat; merge PR 1

**Checkpoint**: PR 1 merged. V1's production half is Step 6 and Step 8 (Phase 9).

---

## Phase 4: User Story 1 - A release reaches staging by itself (Priority: P1) 🎯 MVP

**Goal**: the deploy for staging, the proxy's per-environment routes, and the bot's bumps merged by `release-merge`
(PR 2, PR 4 second half, PR 5).

**Independent Test**: Step 2 to Step 4: a staging deploy of `pons-test` 1, a second deploy with 0 changes, and a bot bump
to 2 that merges and deploys with no owner action.

### PR 2: the proxy

- [X] T018 [US1] Add `import /etc/caddy/sites/*.caddy` to `roles/caddy/templates/Caddyfile.j2` before the 404 catch-all, create `/etc/caddy/sites/` (0755 root) in `roles/caddy/tasks/`, and document it in `roles/caddy/README.md` (research.md R6)
- [X] T019 [US1] Add `tests/test_caddy.py` to render the template and assert the import precedes the catch-all; run `scripts/checks.sh`; open PR 2 "Let each environment add its own routes to the proxy on app"
- [X] T020 [US1] (owner) Run `server` for uat from PR 2's branch: Caddy validates and serves the holding page with an empty `sites/` folder; destroy uat; merge PR 2; run `server` for prod after its preview

### PR 4 (second half): the bot's bumps

- [X] T021 [P] [US1] Write tests first in `tests/test_versions.py` for `--pull-request`: a pull request by data-model `Release rule.bot` changing anything but entries of data-model `Release rule.file` is refused; the owner's pull requests are not limited by that rule
- [X] T022 [P] [US1] Write tests first in `tests/test_release_merge.py` for `scripts/release_merge.py` as a function over recorded API answers: merges only for the bot (data-model `Release rule.bot`), exactly the one file (data-model `Release rule.file`), `checks` passed on the current head, open and not a draft; anything else returns "skip" with a reason
- [X] T023 [US1] Implement `--pull-request <base>`'s bot rule in `scripts/versions.py`, and run it from `scripts/checks.sh` on pull requests with the author from the event (`GITHUB_EVENT_PATH`)
- [ ] T024 [P] [US1] Create `environments/release.yml` (data-model `Release rule`; the bot's login from fabrica, T002)
- [X] T025 [US1] Implement `scripts/release_merge.py` and `.github/workflows/release-merge.yml` (contracts/deploy.md "release-merge.yml"): `workflow_run` of `checks`; permissions `contents: write`, `pull-requests: write`, `actions: write`; no environment; never checks out the pull request; squash-merges with the workflow token, then `gh workflow run deploy.yml -f environment=staging`; its summary says what it did and why
- [ ] T026 [US1] (owner) Change the repository setting for fork workflows to "first-time contributors" (research.md O1) and record it in `docs/github-settings.md`, with `release-merge` and its rights
- [ ] T027 [US1] Run `scripts/checks.sh`; open PR 4 "Check version files, and merge the release bot's staging bumps by themselves" (T005 to T009 and T021 to T026); merge after review

### PR 5: the deploy

- [X] T028 [P] [US1] Write tests first in `tests/test_apps_playbook.py` that render the role's templates for a sample configuration: one Compose file per server with project `ai-<env>`, network `ai-<env>`, containers `<app>-<name>` (data-model `App configuration` "Derived"), images as `<registry>/<repository>@<digest>` (data-model `Version file.digest`), `mem_limit` from data-model `App configuration..memory`, ports only on `127.0.0.1` with data-model `App configuration..port`, label `pons.metrics.port` from data-model `App configuration..metrics_port`, health check from data-model `App configuration..health` when set; env files carry `APP_ENV`, `PORT`, `LOG_LEVEL`, settings and the database URL key, and no value appears in the Compose file; the site file routes `<app>-api-staging.appliedintelligent.com` for staging and `<app>-api.appliedintelligent.com` for prod to `host_port`, and answers 404 to `/metrics`
- [X] T029 [US1] Create `roles/apps/` with `README.md`, `defaults/main.yml` (folders of data-model "On the servers", default wait 300) and `tasks/main.yml` in the order of research.md R4 and data-model `Deploy run`
- [X] T030 [US1] Implement `roles/apps/tasks/login.yml`: read `pons-registry-fetch` on the runner with `scripts/read_secret.py` (as `playbooks/backups.yml` does), then `community.docker.docker_login` on each server; `no_log: true` on both; no token on a command line (FR-016)
- [X] T031 [US1] Implement `roles/apps/tasks/render.yml` and `roles/apps/templates/compose.yml.j2`, `container.env.j2`: files and modes of data-model "On the servers"; env files `no_log`, `diff: false`; `DATABASE_URL` built from `mysql_address`, `mysql_port` and `secrets/<env>/mysql/<product>_<env>.sops.yaml` (data-model `App configuration.database`); app secrets from `secrets/<env>/apps/<app>.sops.yaml` keys named in data-model `App configuration.secrets`; with `preview=true` no secret is read and env files are reported "not compared"
- [X] T032 [US1] Implement `roles/apps/tasks/pull.yml`: pull each image by digest (`community.docker.docker_image_pull` or Compose pull with `pull: missing`); refuse an image whose architecture is not `arm64` and an app container with neither an image `HEALTHCHECK` nor data-model `App configuration..health` (FR-014, FR-017), naming the image and container
- [X] T033 [US1] Implement `roles/apps/tasks/up.yml`: `community.docker.docker_compose_v2` per project with `pull: never`, `wait: true`, `wait_timeout` from data-model `App configuration..wait`, `remove_orphans: true`; and the removal of `/srv/pons/ai-<env>/` files for apps no longer in the configuration
- [X] T034 [US1] Implement `roles/apps/tasks/routes.yml` and `roles/apps/templates/site.caddy.j2` on `app`: write `/etc/caddy/sites/<env>.caddy`, `caddy validate` the whole configuration, put the old file back and fail if invalid, otherwise `caddy reload` (research.md R6)
- [X] T035 [US1] Implement `roles/apps/tasks/smoke.yml`: for each API, `GET http://127.0.0.1/health` with its `Host`; success only for status 200 and `"status":"ok"` (FR-011)
- [X] T036 [US1] Implement `roles/apps/tasks/expected.yml`: write `/var/lib/pons/metrics/apps-<env>.prom` with `pons_expected_container{project,service}` for each container (contracts/alerts.md)
- [X] T037 [US1] Create `playbooks/deploy.yml` (contracts/deploy.md): imports `expected-servers.yml`; runs `scripts/versions.py` on the runner first; `target` must be `staging` or `prod`; plays on both servers with `any_errors_fatal: true`; the smoke check on `app` last
- [X] T038 [US1] Create `.github/workflows/deploy.yml` job `staging` (contracts/deploy.md): triggers push to `main` under `environments/staging/` or `secrets/staging/`, `workflow_dispatch` with `environment`; environment `staging`; queue `servers-prod`; timeout 60; checks out `main`'s head; preview with `scripts/compare.sh`-style `--check --diff` of `playbooks/deploy.yml`, then `scripts/run-playbook.sh staging playbooks/deploy.yml --diff`; summary per contracts/deploy.md through `scripts/run_report.py`
- [X] T039 [P] [US1] Add `roles/apps/` and `playbooks/deploy.yml` to `ansible-lint`'s scope if excluded, and run `ansible-lint` and the syntax check clean
- [X] T040 [US1] Add runbook entries `deploy-failed`, `rollback-staging`, `registry-login` to `docs/runbook.md` (contracts/alerts.md)

**Checkpoint**: PR 5 is opened with Phase 5 to 8's tasks (it merges once, after terra proofs 7 and 12: T060).

---

## Phase 5: User Story 2 - Prod changes only on the owner's word, with an image staging has run (Priority: P1)

**Goal**: the promotion check in `checks` and in the deploy; the prod preview and approved apply (PR 4, PR 5).

**Independent Test**: Step 5, Step 7 and Step 12.

- [X] T041 [P] [US2] Write tests first in `tests/test_versions.py` for `--promotion` over a scratch git repository: a prod digest (data-model `Version file.digest`) found in staging's history on `main` passes, one never there fails naming image and digest; a digest only on a side branch fails; and for `--pull-request`: a change under both `environments/staging/` and `environments/prod/`, or both `secrets/staging/` and `secrets/prod/`, is refused (FR-004)
- [X] T042 [US2] Implement `--promotion` and the both-environments rule of `--pull-request` in `scripts/versions.py`; run both from `scripts/checks.sh` (PR 4)
- [X] T043 [US2] Add jobs `preview` (environment `staging`, queue `servers-prod`, `versions.py --promotion`, preview of prod with `preview=true`, records the commit as an output) and `apply` (environment `prod`, no queue, timeout 60, refuses if `git diff --quiet <preview commit> origin/main -- environments/prod secrets/prod` fails, `versions.py --promotion`, deploys the previewed commit) to `.github/workflows/deploy.yml` (contracts/deploy.md; research.md R5)
- [X] T044 [US2] In `playbooks/deploy.yml`, run `scripts/versions.py --promotion` on the runner before any server is reached when `target=prod`
- [X] T045 [P] [US2] Add runbook entries `rollback-prod` and `promotion-refused` to `docs/runbook.md`

---

## Phase 6: User Story 4 - A bad release is stopped, reported, and undone by a revert (Priority: P1)

**Goal**: migrations before the switch, failure reporting, and the `AppUnhealthy` alert (PR 3, PR 5).

**Independent Test**: Step 9 to Step 11.

### PR 3: the alert

- [X] T046 [P] [US4] Write `roles/monitoring/files/rules/apps.yml` with `AppUnhealthy` (contracts/alerts.md) and its `promtool` tests in `roles/monitoring/files/rule-tests/apps.test.yml`: fires after 5 minutes, silent at 4, silent for a healthy container
- [X] T047 [US4] Add `roles/monitoring/files/pons-container-health` (writes `pons_container_unhealthy{project,service}` from `docker ps --filter health=unhealthy` with Compose labels, atomically into the textfile folder) with a one-minute systemd service and timer installed by `roles/monitoring/tasks/`; add the timer to `monitoring_expected_units` in `inventory/group_vars/role_app.yml` and `role_workers.yml`
- [X] T048 [US4] Add to `roles/monitoring/templates/config.alloy.j2` a scrape of containers labelled `pons.metrics.port` (discovery already present), keeping `project` and `service` only, as the existing relabel rules do; extend `tests/test_monitoring_labels.py`
- [X] T049 [US4] Add runbook entry `app-unhealthy` to `docs/runbook.md`; run `scripts/checks.sh`; open PR 3 "Alert when an app container stays unhealthy"; (owner) merge and run `monitoring` for prod after its preview; confirm 0 changes on a second run

### PR 5: migrations and failures

- [X] T050 [US4] Implement `roles/apps/tasks/migrate.yml`: for each app whose data-model `App configuration.migrate` image digest differs from the running container's, run its command once on the server of its first container with the new image and the new env file (`community.docker.docker_compose_v2_run` or a one-off `docker_container` with `auto_remove`, `mem_limit` 64m); a non-zero exit fails the play on every server before `up.yml` (data-model `Deploy run` "migrated")
- [X] T051 [US4] Make every failure in `roles/apps/` name the app, container and step (data-model `Deploy run`), and make `up.yml`'s wait failure name the unhealthy container; no task rolls back (FR-013)
- [X] T052 [P] [US4] Extend `tests/test_apps_playbook.py`: `migrate.yml` runs before `up.yml` and only for a changed digest; `any_errors_fatal` is set on every play of `playbooks/deploy.yml`
- [X] T053 [P] [US4] Add runbook entry `deploy-migration-failed` to `docs/runbook.md`

---

## Phase 7: User Story 5 - Staging and prod stay apart, and a product is added by configuration (Priority: P2)

**Goal**: isolation by construction and the configuration-only product path (PR 5).

**Independent Test**: Step 13; review that PR 7 (the test app) changes configuration and secrets only.

- [X] T054 [P] [US5] Extend `tests/test_apps_playbook.py`: a staging render reads only `environments/staging/`, `secrets/staging/` and staging's database password file; a prod render the same for prod; no template names the other environment; ports bound to `127.0.0.1` only (FR-020, FR-021, FR-023)
- [X] T055 [P] [US5] Add a test in `tests/test_apps_playbook.py` that adding a second sample app to a configuration changes no file outside `environments/` and `secrets/` for the render to include it (FR-003)
- [X] T056 [US5] Add runbook entries `product-add` and `product-remove` to `docs/runbook.md` (contracts/alerts.md), pointing to `database-product-add` and `playbooks/database-remove.yml`
- [X] T057 [US5] Implement `playbooks/database-remove.yml` (contracts/deploy.md): `prod` only; refuses a listed product and one whose databases lack a same-day backup in their stores (listed with the store keys as `playbooks/backups.yml` reads them, `no_log`); drops `<product>_prod`, `<product>_staging` and their logins with the administrator's password from the vault; add it to `.github/workflows/databases.yml` as `action: remove` with input `product`, environment `prod`, no queue (R1); test its refusals in `tests/test_databases_playbook.py`; rewrite step 2 of runbook `database-product-remove`

---

## Phase 8: User Story 6 - What runs, and what we would roll back to, is never cleaned away (Priority: P2)

**Goal**: pons's half of the clean-up contract and the daily check (PR 5).

**Independent Test**: Step 14 and Step 15.

- [X] T058 [P] [US6] Write tests first in `tests/test_versions.py` for `--protected` over a scratch git history: for each environment, the current digest and the digest before the last change of each entry (data-model `Version file` "Protected set"); an entry never changed has no previous; a revert's previous is the digest it reverted from
- [X] T059 [US6] Implement `--protected` in `scripts/versions.py`; add to `scripts/compare.sh`, for production's servers, `playbooks/deploy.yml` with `--check` for `staging` and `prod`, and a check on `app` that each protected line answers `docker manifest inspect` (a missing one is a difference); add runbook entry `image-not-protected`
- [X] T060 [US6] Wait for terra proofs 7 and 12 (T001); then run `scripts/checks.sh` and open PR 5 "Deploy apps to staging and prod from their version files" (T028 to T059's PR 5 tasks) with its rollback path; merge after review. No version file names an image yet, so `deploy` and `drift` change nothing (confirm with `drift` by hand)
- [ ] T061 [US6] (owner) Confirm terra's clean-up change is merged and its dry-run proof recorded (contracts/registry-cleanup.md "Proof") before Phase 9's Step 5

---

## Phase 9: User Story 7 - The test app proves the path, then leaves (Priority: P2)

**Goal**: quickstart.md Steps 1 to 21, recorded (PR 6 to PR 10).

**Independent Test**: the proof record lists every step with its run and result; Step 21's `drift` is clean.

- [X] T062 [US7] (owner) Step 1: start `passwords` for product `ponstest`, merge its pull request (PR 6), run `databases` for staging and prod after their previews
- [ ] T063 [US7] Make `secrets/staging/apps/pons-test.sops.yaml` and `secrets/prod/apps/pons-test.sops.yaml`, each with one generated `PONS_TEST_TOKEN`, encrypted with the environment's public key by a command that never prints the value (data-model `App secrets`)
- [ ] T064 [US7] PR 7: `pons-test` in `environments/staging/config.yml` (contracts/versions.md example: database `ponstest`, secret `PONS_TEST_TOKEN`, API and worker 64m each) and release 1's digest in `environments/staging/versions.yml`, with the staging secret file; memory budget rows for the test app in the build guide; title "Deploy the pipeline's test app to staging"
- [ ] T065 [US7] (owner) Merge PR 7; Step 2 and Step 3: the staging deploy runs by itself; a second one by hand reports 0 changes (SC-008); record both in `docs/proofs/0006-release-pipeline.md`
- [ ] T066 [US7] Step 4: the bot opens a bump to release 2; record times from pull request to answering (SC-001), and that no owner action was needed (V2, V3) in `docs/proofs/0006-release-pipeline.md`
- [ ] T067 [US7] (owner) Step 5 to Step 7: PR 8, the promotion of release 1 with prod's configuration and secret file; start `deploy` prod and leave it unapproved while the bot bumps staging to 1 and back to 2 (SC-007); approve; then promote release 2 and deploy (SC-002); record in `docs/proofs/0006-release-pipeline.md`
- [ ] T068 [US7] (owner) Step 8: two `server` runs for prod approved together; record their start and end times (SC-007) in `docs/proofs/0006-release-pipeline.md`
- [ ] T069 [US7] (owner) Step 9 to Step 11: revert prod's promotion and deploy; revert staging's bump; bump staging to 3, then 4, reverting each; a `/health` loop during Step 10; record failures, times and the `AppUnhealthy` mail (SC-003 to SC-005) in `docs/proofs/0006-release-pipeline.md`
- [ ] T070 [US7] (owner) Step 12: the promotion of release 5, refused by `checks` and by `deploy`; close it (SC-006) in `docs/proofs/0006-release-pipeline.md`
- [ ] T071 [US7] (owner) Step 13: from the staging API container, the prod API's address refused and a login to `ponstest_prod` with staging's login refused, through a reviewed proof playbook task (`playbooks/deploy-proof.yml`, read-only) (SC-009). The playbook and the deploy workflow's `proof` input are built (2026-12-26); the test image's `probe` command is in contracts/runtime.md; the run itself waits for Step 13
- [ ] T072 [US7] Step 14 to Step 16: `drift` clean; terra's dry-run keeps every `versions.py --protected` line (SC-011); `scripts/search_values.py` over every run log and summary finds nothing (SC-010) in `docs/proofs/0006-release-pipeline.md`
- [ ] T073 [US7] (owner) Step 17 to Step 20: PR 9a removes `pons-test` from prod's files and deploys prod; PR 9b the same for staging; PR 9c takes `ponstest` off `environments/products.yml`; `backups` start for both MySQL jobs; `databases` `remove` with `product=ponstest`; a PR removes the password and app secret files; memory budget rows removed
- [ ] T074 [US7] Step 21: `drift` the next day reports no difference (SC-012); record in `docs/proofs/0006-release-pipeline.md`

---

## Phase 10: Polish & Cross-Cutting Concerns

- [ ] T075 [P] Write `docs/proofs/0006-release-pipeline.md` from T065 to T074, with every run's address and the verify list V1 to V10's outcomes
- [X] T076 [P] Correct the build guide (`pons Infrastructure Repository Build Guide.md`): "versions.yml" (`images:` form), "Deploys" (role `apps`, run lock), "CI/CD" (`release-merge`, deploy jobs, approval jobs out of the queue), release flow step 3
- [X] T077 [P] Update `README.md` and the "Current state" of `CLAUDE.md` (brief 6 done; `deploy`, `release-merge`, the run lock; the `/health` trap stays)
- [X] T078 Update the build order and brief 6's open questions as settled in `brainstorm/06-brainstorm-release-pipeline.md`
- [ ] T079 Run `scripts/checks.sh`; open PR 10 "Record the release pipeline's proofs"; merge after review

---

## Dependencies & Execution Order

- **Setup (T001 to T004)**: T001, T002 start now; they gate T060, T061 and Phase 9.
- **Foundational (T005 to T009)**: before Phases 4 to 8 (part of PR 4).
- **US3 (PR 1)**: first; needs nothing but uat. Must be merged before `release-merge` (PR 4) is.
- **US1**: PR 2 any time; PR 4 after PR 1 and T026; PR 5 after PR 4 and terra proofs 7 and 12.
- **US2, US4, US5, US6**: their PR 5 tasks go into PR 5 with US1's; PR 3 (US4) any time.
- **US7**: after PR 5 merges and T061.
- **Polish**: after US7.

## Parallel Opportunities

- T001, T002, T003, T004 together.
- PR 1 (T010 to T017), PR 2 (T018 to T020) and PR 3 (T046 to T049) are independent of each other and of PR 4.
- Within PR 4: T005, T007, T008, T021, T022, T024 together.
- Within PR 5: T028, T041, T052, T054, T055, T058 (tests) together; then T030, T034, T035, T036 touch separate files.
- T075 to T077 together.

```text
# PR 5's tests, together:
T028 tests/test_apps_playbook.py rendering
T041 tests/test_versions.py promotion
T058 tests/test_versions.py protected set (same file as T041: one after the other)
```

## Implementation Strategy

- **MVP**: Phase 3 (US3) and Phase 4 (US1): staging deploys itself without a prod approval able to block it. Proved by
  Steps 2 to 4 with the test app in staging only.
- **Then**: US2 (prod), US4 (failures), with US5 and US6 in the same PR 5; then US7's drills, proof and removal.
- Each pull request passes `scripts/checks.sh` and states its rollback path; PR 1 and PR 2 pass uat first.
