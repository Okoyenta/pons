---
description: "Tasks for Databases and Users"
---

# Tasks: Databases and Users

**Input**: Design documents from `/specs/004-databases/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/workflows.md](contracts/workflows.md), [contracts/network.md](contracts/network.md),
[contracts/alerts.md](contracts/alerts.md), [quickstart.md](quickstart.md)

**Tests**: included. The plan asks for them (password script, data model, secrets layout, firewall rule, Compose file,
playbook order, alert rules), because a leaked password or a login that can cross environments would fail silently.

**Organization**: one phase per user story, inside the five pull requests of plan.md "Delivery". PR 1 and PR 2 are
Phase 2; PR 3 is made by the `passwords` workflow (T020); PR 4 is Phases 3 to 8; Phase 9 ships and proves it; PR 5 is
Phase 10. Checkpoints mark each.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, nothing unfinished it depends on)
- **[Story]**: the user story it serves (spec.md)
- **(owner)**: only the owner can do it, or it needs the owner's approval first, each time
- "Step N" is the numbered step in quickstart.md. Results go in `docs/proofs/0004-databases.md`
- "Data-model `X.y`" cites the entity and field in data-model.md that holds the canonical rule
- No task decrypts a SOPS file or reads a vault value on a laptop; only workflow runs do (Constitution, Agent
  Working Agreements)

---

## Phase 1: Setup

**Purpose**: collections and tools every later phase needs

- [X] T001 Add `community.mysql` and `community.postgresql`, pinned to their current releases, with a comment naming spec 004, in `requirements.yml`; confirm `scripts/install-tools.sh run` installs them
- [X] T002 [P] Check that `sops` and `age` are installed by `scripts/install-tools.sh` for both `checks` and `run` (the `passwords` workflow encrypts with them); add them to `run` if they are only in `checks`, in `scripts/install-tools.sh`
- [X] T003 [P] Resolve the `pgvector/pgvector` PostgreSQL 18 image's index digest and confirm it lists `linux/arm64` (research.md V4); record both in `roles/databases/defaults/main.yml` with the tag as a comment

---

## Phase 2: Foundational

**Purpose**: the network rule, the password tooling and the passwords themselves. Nothing in PR 4 can run without them.

### PR 1: the AI database port on workers, and dev and uat cannot reach any database (server-level)

- [X] T004 [P] Write tests for the firewall's database lines first: with `database_clients` set, `forwarded` accepts `tcp dport 5432` from each address above the interface drop; with it empty, no such line, in `tests/test_firewall_rules.py` (contracts/network.md)
- [X] T005 Add the `database_clients` loop to the `forwarded` chain above `iifname ... drop`, with the comment from contracts/network.md, in `roles/firewall/templates/firewall.nft.j2`; document it in `roles/firewall/README.md`
- [X] T006 [P] Set `database_clients` to `app`'s private address from facts (as `monitoring_senders`) in `inventory/group_vars/role_workers.yml`, to `["{{ private_network }}"]` in `inventory/group_vars/role_uat.yml`, and default `[]` in `inventory/group_vars/all.yml`
- [X] T007 [P] Copy terra's output `server_private_ips` into `prod_private_addresses` (`app`, `workers`) with a comment naming the output, in `inventory/group_vars/all.yml` (research.md R10)
- [X] T008 Add a play to `playbooks/connect.yml` for the `uat` and `dev` server sets: `ansible.builtin.wait_for` on `10.10.2.20:3306` and on `prod_private_addresses.workers:5432` with `timeout: 10`, failing if either answers (contracts/workflows.md "connect"); extend `tests/test_connect.py`
- [X] T009 Add a uat check that the firewall's `forwarded` chain holds the 5432 line for uat's network, in `playbooks/uat-after.yml`
- [X] T010 Run `scripts/checks.sh`, open PR 1 titled "Let app reach the AI database port on workers, and prove dev and uat cannot reach any database", with its rollback path
- [X] T011 (owner) Create uat with terra and run `server` from PR 1's branch; link the run in the PR; merge
- [X] T012 (owner) Run `server` for prod from `main` after reading the preview; run `connect` for `dev` (dev started) and for `uat`; record both "no answer" results (Step 5, SC-006)

**Checkpoint**: only `app` can reach `workers:5432`; dev and uat are proved to have no path.

Implementation notes (2026-12-21): T001 and T003 move to PR 4's branch, the first to use them (Constitution XI).
T013 to T021 are #27, merged on 2026-12-21. T022's run made #28 (`passwords/1`). `passwords.py` refuses product names that would collide
with a fixed login (`ai`, `backup`, `metrics`, `keycloak`, `killbill`), and `tests/test_workflow_queues.py` now
recognises a secret by `${{ secrets.` only. research.md R4 was corrected: `workers` is in the data subnet
(10.10.2.35), so MySQL logins use the private network `10.10.0.0/255.255.0.0`, not `10.10.1.%`.

PR 4 notes (2026-12-21). #26 passed uat (run 50867538788) and is merged; #28 is merged. Where the build differs from
the tasks above:

- T025: the data model is `scripts/databases_model.py`, not `roles/databases/vars/main.yml`. The playbook, the
  tests, `passwords.py`, `check_secrets.py` and `databases_diff.py` all read the one model.
- T029: the preview's variable is `scope`, not `for`, which is a Jinja keyword. The password reading is shared with
  the proof in `playbooks/tasks/database-passwords.yml`.
- T042: no handler. A changed setting restarts the container once (`shared_buffers` needs it), and the setup's
  socket is in its own folder, `/run/pons` in the container: the image resets `/var/run/postgresql` to mode 3777
  at every start.
- T044: uat's throwaway passwords are kept in the runner's temp folder for the job, so that the second run and the
  run after the reboot log in with them.
- T059: no `compare.yml`. A preview runs the same tasks in check mode for every target it covers, with stand-in
  passwords, so each difference shows as a changed task.
- T027, research.md V2: logins do not `REQUIRE SSL` yet. pons's own MySQL connections use TLS without checking the
  certificate (`check_hostname: false`; the exporter's `tls=skip-verify`).
- T001: `ansible.mysql` 5.2.1, not `community.mysql`: the modules moved there, and `community.mysql` 5.x marks them
  deprecated (ansible-lint's `fqcn[canonical]`).
- T027: MySQL logins are made by `CREATE USER ... IDENTIFIED WITH caching_sha2_password BY %s` (the password as a
  query argument, `no_log`); `mysql_user` then sets rights and caps only, with no password and no plugin. Below MySQL
  9.7, `mysql_user` makes `mysql_native_password` logins, and given `plugin` it would later `ALTER USER ...
  IDENTIFIED WITH caching_sha2_password` with no password. `community.postgresql` 5.x names the database `login_db`.
- T062, first prod run: the managed MySQL refuses its administrator `REVOKE ALL ON *.*` (3879, no rights on the
  schema `mysql`), which `mysql_user` runs to set server-wide rights exactly. `metrics`' rights are only added
  (`append_privs`), and each run lists its grants. MySQL's `validate_password` also refused letters-and-digits
  passwords: #30 and #31.
- T049: the connection strings are in `/opt/pons/monitoring/databases/`, mounted into Alloy alone, not in
  `/opt/pons/monitoring/secrets/` beside Alertmanager's and Grafana's.

### PR 2: password generation with public keys only

- [X] T013 Amend `.specify/memory/constitution.md` to 1.2.0 as approved on 2026-12-21: Principle V and the Secrets row add `secrets/<env>/**/*.sops.yaml`; the Runtime row adds the Compose project `databases`; Last Amended set to the merge date; reason in the PR (plan.md Complexity Tracking)
- [X] T014 [P] Add one `creation_rules` entry per environment (`staging`, `prod`, `shared`) for `^secrets[/\\]<env>[/\\](mysql|postgres)[/\\][a-z0-9_]+\.sops\.yaml$`, with the same two recipients as that environment's main file, in `.sops.yaml` (data-model `Password file.path`, `Password file.recipients`)
- [X] T015 [P] Write tests first for the new layout in `tests/test_check_secrets.py`: a file under `secrets/<env>/<engine>/` passes when encrypted to that environment's key and the recovery key; fails with another environment's key, with a second key besides `password`, or under an unknown engine or environment (data-model `Password file.path`, `Password file.content`)
- [X] T016 Extend `scripts/check_secrets.py` to walk `secrets/<env>/**` with the same encryption and recipient tests, and to refuse any key but `password`
- [X] T017 [P] Create `environments/products.yml` with `products: []` and a header comment (research.md R12; data-model `Product.name`)
- [X] T018 Write `tests/test_passwords.py` first, with a stub `sops` on `PATH`: the exact set of files for a product list (data-model `Login.Password file`); nothing for logins whose file exists; `--add` refuses an invalid or existing name (data-model `Product.name`); no generated value on stdout, stderr, in any argument or environment variable passed to `sops`, or in any plain-text file; 40 characters from `[A-Za-z0-9]` reach the stub's stdin (data-model `Password file.content`)
- [X] T019 Write `scripts/passwords.py` (contracts/workflows.md "scripts/passwords.py"; research.md R3): the login list per product and the fixed logins from data-model `Login`; `secrets.choice`; `sops encrypt --filename-override <path> /dev/stdin`; prints paths only
- [X] T020 Write `.github/workflows/passwords.yml` (contracts/workflows.md): `workflow_dispatch`, input `product`, refuse refs other than `main`, `permissions: contents: write` on the job only, no environment, checkout without persisted credentials then push with the job token to `passwords/<run number>`, summary with the paths and the compare link; pin actions by commit as the other workflows do (data-model `Password file.made by`)
- [X] T021 Run `scripts/checks.sh` (actionlint included), open PR 2 titled "Generate database passwords in CI, encrypted with each environment's public key"; merge after `checks` passes (no uat: no server-level path)
- [X] T022 (owner) Start `passwords` from `main` with `product: lumen`; open PR 3 from the summary's link; check it holds one list line and the 11 files of Step 1, and that the run log shows paths only; merge after `checks`

**Checkpoint**: `lumen` is listed and all 11 passwords exist, encrypted, without any laptop having seen one.

---

## Phase 3: User Story 1 - Each service gets its own database and login, and nothing more (Priority: P1) 🎯 MVP

**Goal**: `lumen_prod`, `lumen_staging` and `keycloak` on MySQL, each login with all rights on its own database and
none elsewhere.

**Independent Test**: Step 4 for MySQL: as each login, use its own database; every other is refused.

### Tests for User Story 1

- [X] T023 [P] [US1] Write `tests/test_databases_model.py`: building the model from `environments/products.yml` gives exactly data-model `Database.Name` and `Login.Login` for each target (data-model `Database.Created by target`); every app and service login may open only its own database (data-model `Login.May open`); no login has a right outside the four read-only kinds' lists; MySQL login names stay within 32 characters (data-model `Product.name`)
- [X] T024 [P] [US1] Write `tests/test_databases_playbook.py`: `playbooks/databases.yml` imports `expected-servers.yml` first; refuses targets outside `staging`, `prod`, `shared`, `uat`; every task naming `password`, `dbadmin` or `login_password` has `no_log: true`; templates with a password have `diff: false`; `.github/workflows/databases.yml` uses queue `servers-prod` (extend `tests/test_workflow_queues.py` if it lists workflows)

### Implementation for User Story 1

- [X] T025 [US1] Write the data model as variables in `roles/databases/vars/main.yml`: databases, logins, kinds, rights, caps, password file paths per target, built from `products` (data-model `Database.Name`, `Database.Engine`, `Database.Environment`, `Database.Owner login`, `Database.Created by target`, `Login.Engine`, `Login.Kind`, `Login.May open`, `Login.Cap`, `Login.Password file`; research.md R4, R13)
- [X] T026 [US1] Write `roles/databases/tasks/packages.yml`: `python3-pymysql` and `python3-psycopg2` from Ubuntu's archive on `workers` and `app` (research.md R1)
- [X] T027 [US1] Write `roles/databases/tasks/mysql.yml` for the run's target: `ansible.mysql.mysql_db` per database (`utf8mb4`, `utf8mb4_0900_ai_ci`; `keycloak` `utf8mb4_bin`); `ansible.mysql.mysql_user` per login with host `10.10.0.0/255.255.0.0` (no `tls_requires` yet, research.md V2), `plugin: caching_sha2_password`, `update_password: on_create`, `priv` exact with `append_privs: false`, `resource_limits: {MAX_USER_CONNECTIONS: <cap>}`; `login_host` `10.10.2.20`, admin from the localhost fact; all `no_log` (data-model `Login.May open`, `Login.Cap`, `Password file.changes`; research.md R4)
- [X] T028 [US1] In `roles/databases/tasks/mysql.yml`, before any change: read `@@max_connections` and stop when the sum of data-model `Login.Cap` for MySQL plus 10 exceeds it (research.md R13)
- [X] T029 [US1] Write `playbooks/databases.yml` (contracts/workflows.md "Playbook"): checks of the target; on `localhost`, `no_log`, read `pons-mysql-admin` with `scripts/read_secret.py prod pons-mysql-admin` and assert `username` and `password`; load every file in `secrets/<target>/` with `community.sops.load_vars` (skipped in check mode); stop before any change and name the missing file when an expected login has no 40-character password (FR-024; data-model `Password file.content`); facts on every server; role `databases` on `workers`
- [X] T030 [US1] Write `roles/databases/tasks/main.yml` ordering packages, server (US3), postgres (US3), mysql, report (US5), login checks; and `roles/databases/tasks/checks.yml`: each login of the target logs in to its own database (FR-031), `no_log`
- [X] T031 [US1] Write `.github/workflows/databases.yml` (contracts/workflows.md): `workflow_dispatch` from `main`, inputs `target`, `proof`, `drill`, `search_logs`; `preview` in `staging` with `--check --diff --extra-vars scope=<target>`, no age key; `apply` in the target's environment with its `SOPS_AGE_KEY`, run report in the summary; queue `servers-prod`; `run-name` names target, proof and drill
- [X] T032 [US1] Write `playbooks/databases-proof.yml` (contracts/workflows.md "databases-proof"): from `app` and `workers`, as each login of the target, create, insert, select and drop `pons_proof` in its own database, then try every other database on both engines and require a refusal; a summary table of login, database, result; values never printed (research.md R10)
- [X] T033 [US1] Add the `proof` job to `.github/workflows/databases.yml`, after `apply`, in the same environment and queue, when `proof` is true

**Checkpoint**: on prod, each MySQL login uses its own database and is refused on every other one.

---

## Phase 4: User Story 2 - Passwords are made and kept without being seen (Priority: P1)

**Goal**: no password, the administrator's included, in any log, summary, preview or command line.

**Independent Test**: Step 8: the log search finds 0 hits for every value.

### Tests for User Story 2

- [X] T034 [P] [US2] Write `tests/test_databases_log_safety.py`: render the role's tasks and the Alloy configuration with sentinel passwords, run `ansible-playbook --check` on `localhost` against the parts that do not need a server, and assert no sentinel appears in the output, including a forced failure of a `no_log` task (skips on Windows, as other Ansible tests)

### Implementation for User Story 2

- [X] T035 [US2] Write `scripts/search_values.py`: read values from standard input (one per line, never an argument), search the given folders for each, print only counts per folder; tests in `tests/test_search_values.py`
- [X] T036 [US2] Add the `search` job to `.github/workflows/databases.yml` when `search_logs` is true: in the target's environment, `permissions: actions: read, contents: read`; decrypt `secrets/<target>/**` in memory and read the admin login with `scripts/read_secret.py`; download the logs of the repository's runs of the last 30 days with `gh run list` and `gh run view --log`; pipe the values to `scripts/search_values.py` for the logs and the checkout; fail on any count above 0 (contracts/workflows.md; SC-007)
- [X] T037 [US2] Add the runbook entries `database-password-change` (forcing one login's password with `update_password: always` for that login only, through a new `passwords` file and a reviewed run) and `database-admin-rotated`, in `docs/runbook.md`

**Checkpoint**: the search proves no value reached a log or the repository.

---

## Phase 5: User Story 3 - The AI database is split by environment and closed to everything but production (Priority: P1)

**Goal**: the AI database server on `workers` with `ai_prod` and `ai_staging`, each with its own login, reachable
from `app` and `workers` only.

**Independent Test**: uat run (Step 2), then Step 4 for PostgreSQL and Step 5.

### Tests for User Story 3

- [X] T038 [P] [US3] Write `tests/test_databases_compose.py`: `postgres` by digest, `mem_limit: 1g`, `shm_size: 128m`, ports only on `127.0.0.1` and the private-address variable (never `0.0.0.0` or a bare port), health check `pg_isready`, `restart: unless-stopped`; the PostgreSQL settings in research.md R5 fit 1 GB; `pg_hba.conf` starts with the socket line, gives each login only its own database (data-model `Login.May open`), and ends with `reject`

### Implementation for User Story 3

- [X] T039 [P] [US3] Write `roles/databases/defaults/main.yml`: folder `/opt/pons/databases`, socket folder, memory settings, `max_connections: 40`, PostgreSQL caps (data-model `Login.Cap`), the networks of contracts/network.md
- [X] T040 [P] [US3] Write `roles/databases/templates/compose.yml.j2` (project `databases`, service `postgres`, volume `postgres`, binds for the socket and the two configuration files) and `roles/databases/templates/postgresql.conf.j2` (research.md R5)
- [X] T041 [P] [US3] Write `roles/databases/templates/pg_hba.conf.j2` from the data model, in the order of contracts/network.md
- [X] T042 [US3] Write `roles/databases/tasks/server.yml` for targets `prod` and `uat`: folders (socket owned by the container's `postgres` user, mode 0700), the templates, `community.docker.docker_compose_v2` up with `wait: true`, the expected-container file `/var/lib/pons/metrics/databases.prom` (data-model "Expected service"); `roles/databases/handlers/main.yml` reloads PostgreSQL on a `pg_hba.conf` or setting change
- [X] T043 [US3] Write `roles/databases/tasks/postgres.yml` for the run's target: over the socket as `postgres`, `community.postgresql.postgresql_db`, `postgresql_ext` `vector`, `postgresql_user` with `CONNECTION LIMIT` and `no_password_changes` after creation, `postgresql_privs` revoking `CONNECT` from `PUBLIC` and giving each login its own database; the `public` schema owned by the database's login; all `no_log` (data-model `Login.May open`, `Login.Cap`)
- [X] T044 [US3] With target `uat`, make throwaway passwords in memory for `ai_prod` and `ai_staging` and skip MySQL, in `playbooks/databases.yml` (research.md R15)
- [X] T045 [US3] Add to `scripts/uat-test.sh`: `databases.yml` with target `uat`, again with `run_report.py` requiring 0 changes, then after the reboot a check that `pg_isready` answers within 5 minutes
- [X] T046 [US3] Write `roles/databases/README.md`: what it sets up per target, the socket administrator and its accepted risk (plan.md Complexity Tracking), the files it reads

**Checkpoint**: on uat, the AI database server runs, a second run changes nothing, and it comes back after a reboot.

---

## Phase 6: User Story 4 - The owner is told when a database is in trouble (Priority: P2)

**Goal**: seven alert rules and a dashboard on the metrics the collector reads.

**Independent Test**: `promtool test rules` on sample data; Step 6's drill sends `DatabaseDown`.

### Tests for User Story 4

- [X] T047 [P] [US4] Write `roles/monitoring/files/rule-tests/databases.test.yml`: each rule fires and stays silent on the samples in contracts/alerts.md

### Implementation for User Story 4

- [X] T048 [P] [US4] Write `roles/monitoring/files/rules/databases.yml`: the seven rules of contracts/alerts.md with `severity`, `runbook` and the summary; 50 GiB as a commented constant
- [X] T049 [US4] Add the MySQL and PostgreSQL exporters to the `workers` part of `roles/monitoring/templates/config.alloy.j2`: `local.file` with `is_secret = true` for each connection string, the collectors of contracts/alerts.md, labels `server`, `engine`, relabelled `database`; sent with the other metrics
- [X] T050 [US4] Write the two connection-string files in `roles/monitoring/tasks/secrets.yml` (mode 0600 root, `no_log`, `diff: false`, skipped in check mode), and read `secrets/prod/mysql/metrics.sops.yaml` and `secrets/prod/postgres/metrics.sops.yaml` with `no_log` in `playbooks/monitoring.yml`
- [X] T051 [US4] Extend `tests/test_alertmanager_log_safety.py` or a sibling test so that Alloy's configuration and logs never contain the connection strings (contracts/alerts.md)
- [X] T052 [P] [US4] Write `roles/monitoring/files/dashboards/databases.json` (contracts/alerts.md "Dashboard"); `tests/test_dashboards.py` covers it
- [X] T053 [US4] Add the `drill` input's `postgres-down` path to `roles/databases/tasks/drill.yml`: target `prod` only, stop the `postgres` service; `none` lets the server task start it again
- [X] T054 [US4] Add the runbook entries `database-down`, `database-connections`, `mysql-space`, `postgres-space`, `database-metrics-missing` in `docs/runbook.md`, each naming terra's own alarm where one exists

**Checkpoint**: every database rule is tested on sample data and links an existing runbook entry.

---

## Phase 7: User Story 5 - Adding a product is a small reviewed change, and a re-run changes nothing (Priority: P2)

**Goal**: products added by one `passwords` run; removed ones kept and reported; hand-made rights removed; drift
reported daily.

**Independent Test**: Step 7, and Step 3's second runs reporting 0 changes.

### Tests for User Story 5

- [X] T055 [P] [US5] Write `tests/test_databases_diff.py`: adding a product to the list yields exactly its two databases, two logins and the backup logins' new rights; removing one yields "kept, not listed"; output holds no secret

### Implementation for User Story 5

- [X] T056 [US5] Write `scripts/databases_diff.py` (contracts/workflows.md "Checks addition") and call it from `scripts/checks.sh` on pull requests, writing to the job summary
- [X] T057 [US5] Extend `scripts/check_secrets.py`: every login in data-model `Login.Password file` for the listed products has its file, and no file under `secrets/<env>/<engine>/` is one no login needs (research.md R12); add the cases to `tests/test_check_secrets.py`
- [X] T058 [US5] Write `roles/databases/tasks/report.yml`: list MySQL and PostgreSQL logins and databases; report those matching `*_prod` or `*_staging` not in the list as "kept, not listed" and any other unknown login as "unknown", never dropping (FR-020; data-model "States of a login")
- [X] T059 [US5] Write `roles/databases/tasks/compare.yml` for check mode: for all targets, compare databases, logins, rights and caps with the model, one changed task per difference named after it, no password read (research.md R11)
- [X] T060 [US5] Add the runbook entries `database-product-add`, `database-product-remove`, `database-password-missing`, `database-unknown-login` in `docs/runbook.md`

**Checkpoint**: adding a product is one workflow run and one reviewed pull request.

---

## Phase 8: User Story 6 - Read-only logins for metrics and backups see only what their job needs (Priority: P3)

**Goal**: `metrics`, `backup_prod` and `backup_staging` on both engines, never across environments.

**Independent Test**: the read-only rows of Step 4's proofs.

### Tests for User Story 6

- [X] T061 [P] [US6] Add to `tests/test_databases_model.py`: no read-only login may open both a prod and a staging database; `metrics` may open no app database; backup rights are exactly those of research.md R4 (data-model `Login.Kind`, `Login.May open`)

### Implementation for User Story 6

- [X] T062 [US6] Add the read-only logins to `roles/databases/tasks/mysql.yml` (target `prod`: `backup_prod` on every `*_prod` and `keycloak`, `metrics`; target `staging`: `backup_staging`) and to `roles/databases/tasks/postgres.yml` (`pg_read_all_data` is not used: `SELECT` on the schema's tables and default privileges for the database's own login; `metrics` with `pg_monitor`, database `postgres` only) (data-model `Login.May open`, `Login.Cap`)
- [X] T063 [US6] Extend `playbooks/databases-proof.yml` so read-only logins prove reads where allowed, refusal elsewhere, and refusal of every write

**Checkpoint**: the read-only logins cross no environment and write nothing.

---

## Phase 9: Ship PR 4 and prove it

- [X] T064 Run `scripts/checks.sh`; open PR 4 titled "Run the AI database on workers, and give each service its own database and login", with its rollback path and the verify list of research.md
- [X] T065 (owner) Create uat and run `server` from PR 4's branch (Step 2); link the run; merge
- [X] T066 (owner) Run `databases` for `prod`, read the preview, approve; run it again and confirm 0 changes; settle V1, V2, V3 and V5 from the run and fix by PR if needed (Step 3)
- [X] T067 (owner) Run `databases` for `staging`, then `shared`, each twice; confirm 0 changes on the second (Step 3, SC-005)
- [X] T068 (owner) Run `monitoring`; confirm the `databases` dashboard shows both engines up (Step 3)
- [X] T069 (owner) Run `databases` with `proof: true` for `prod`, `staging` and `shared` (Step 4, SC-001 to SC-004)
- [X] T070 (owner) Run the `postgres-down` drill and undo it; confirm both mails (Step 6, SC-009)
- [X] T071 (owner) Run `databases` with `search_logs: true` for each target (Step 8, SC-007)
- [X] T072 (owner) Start `passwords` with `product: probe`, read the `checks` summary, close the PR and delete the branch (Step 7, SC-008)

**Checkpoint**: every success criterion but SC-011 is shown on production.

---

## Phase 10: Polish (PR 5)

- [X] T073 Add `playbooks/databases.yml` to `scripts/compare.sh` for production's servers, in check mode with `for=all`; extend `tests/test_compare.py`
- [X] T074 [P] Write `docs/proofs/0004-databases.md`: every step, its run link, result and the verify list's answers
- [X] T075 [P] Update the memory budget, the "Databases" section and the role layout in `pons Infrastructure Repository Build Guide.md` (one role `databases`, project `databases`, Alloy's exporters, password files)
- [X] T076 [P] Update `README.md` and the "Current state" of `CLAUDE.md`
- [ ] T077 (owner) From 2026-12-30 (explained on 2026-12-23: measure the working set, not the resident size), record SC-011 (`postgres` within 1 GB; Alloy within 192 MB, V6) in `docs/proofs/0004-databases.md`
- [X] T078 Run `scripts/checks.sh`; open PR 5 titled "Compare the databases with the repository daily, and record their proofs"

---

## Dependencies & Execution Order

- Phase 1 → Phase 2. In Phase 2, PR 1 (T004–T012) and PR 2 (T013–T021) are independent; T022 needs PR 2 merged.
- Phases 3 to 8 are PR 4 and need T022 (the passwords). Within PR 4: US1's T025, T029, T030 first, since every other
  story adds tasks to the role and playbook; then US3 (the server must exist before PostgreSQL logins); US2, US4, US5
  and US6 in any order.
- Phase 9 needs PR 1 applied (T012) and PR 4 merged. Order of runs: prod, staging, shared, monitoring, proofs.
- Phase 10 needs Phase 9; T077 a week after T068.

## Parallel examples

- PR 1: T004, T006, T007 together; then T005, T008, T009.
- PR 2: T014, T015, T017, T018 together; then T016, T019, T020.
- PR 4 tests: T023, T024, T034, T038, T047, T055, T061 together.
- PR 4 files: T039, T040, T041, T048, T052 together.

## Implementation strategy

MVP is US1 on prod (Phase 3 through T066 and T069 for `prod`): each service's login confined to its own database. US3
ships in the same PR, because the role needs both engines to run once. The alerts (US4), product flow (US5) and
read-only logins (US6) complete PR 4 before any production run, so the first run is also the one that is proved.

## Phase 11: Convergence

- [X] T079 Make the daily comparison count a login or database the repository does not list ("unknown" or "kept, not listed" in `roles/databases/tasks/report.yml`) as a difference, so `drift` opens its issue, without printing a password; extend `tests/test_databases_playbook.py` per FR-023 (partial)
- [X] T080 Compare the `metrics` login's server-wide grants (`SHOW GRANTS` in `roles/databases/tasks/mysql.yml`) with `scripts/databases_model.py` and report any extra right as a difference in previews and `drift`, since the managed MySQL's administrator may not revoke rights on `*.*`; say so in runbook `database-unknown-login` per FR-022 (partial)
- [X] T081 Refuse in the repository checks a product in `environments/products.yml` that is not a valid lower-case name (`scripts/passwords.py`'s PRODUCT_NAME) or is reserved (`ai`, `backup`, `metrics`, `keycloak`, `killbill`), in `scripts/databases_model.py` or `scripts/check_secrets.py`; extend `tests/test_check_secrets.py` per FR-019 (partial)
