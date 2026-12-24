# Implementation Plan: Databases and Users

**Branch**: `004-databases` | **Date**: 2026-12-21 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/004-databases/spec.md`

## Summary

A `databases` role and playbook, run from `workers`, set up the managed MySQL and a new AI database server
(PostgreSQL 18 with pgvector). On MySQL they create `lumen_prod`, `lumen_staging` and `keycloak`, each with its own
login that may open only its own database. On the AI database server, which runs on `workers`, they create `ai_prod`
and `ai_staging` the same way. Named read-only logins exist only for metrics and for backups, and each backup login
covers one environment. A `databases` workflow runs one target at a time (`staging`, `prod`, `shared`). Each run holds
only that environment's key, after a preview and, for prod and shared, the owner's approval.

A `passwords` workflow generates each password and encrypts it with the environment's public key into its own file
under `secrets/<env>/`. It pushes a branch, and the owner opens the pull request. Adding a product means starting
`passwords` with its name, then reviewing and merging the pull request it prepares. Alloy, the collector that already
runs on `workers`, reads both databases with its built-in exporters, and seven alert rules cover a database being
down, running short of connections or running short of space. Only `app` may reach the AI database (firewall). dev
and uat are proved to have no path.

## Technical Context

**Language/Version**: Ansible (ansible-core as pinned in `requirements.txt`) on Python 3.13; Python and Bash for
scripts; Prometheus rule YAML; Alloy configuration; Grafana dashboard JSON; SQL only through modules

**Primary Dependencies**: collections `community.mysql` and `community.postgresql` (new, pinned in
`requirements.yml`), `community.docker`, `community.sops`; on the servers Ubuntu's `python3-pymysql` and
`python3-psycopg2`; image `pgvector/pgvector` (PostgreSQL 18) by digest; `sops` and `age` in CI (already installed
for checks)

**Storage**: managed MySQL (terra's, 50 GB fixed); the Docker volume `databases_postgres` on `workers`' 50 GB disk

**Testing**: `unittest` for the password script (no value on any output, nothing in plain text on disk), the data
model (no read-only login across environments, names, caps), the secrets layout, the firewall rule, the Compose file
(digest, `mem_limit`, binds), playbook order and queues; `promtool test rules` for the database alerts; uat run for
the AI database server and the firewall; refusal proofs and drills on production ([quickstart.md](quickstart.md))

**Target Platform**: Ubuntu 24.04 aarch64 (`workers`, `app`, uat); GitHub-hosted `ubuntu-24.04` runners

**Project Type**: infrastructure configuration

**Performance Goals**: database-down mail within 10 minutes; AI database back within 5 minutes of a reboot; a
second run reports 0 changes

**Constraints**: the AI database ≤ 1 GB; no new container but `postgres`; public logs; no inbound port beyond `app` →
`workers:5432`; each run holds one environment's key; 0 USD

**Scale/Scope**: 1 product (2 MySQL databases), `keycloak`, 2 AI databases; 13 logins; 11 password files; 7 alert
rules; 1 dashboard

No open clarification: the brief's two open questions were answered in the spec, and the research settles the rest.
Six points need a real run (research.md, verify list).

## Constitution Check

*GATE: passed before Phase 0 and again after Phase 1, with one amendment (Complexity Tracking), which the owner
approved on 2026-12-21.*

| # | Gate | Result |
|---|---|---|
| 1 | Everything in the repository; idempotent (I) | Pass. Databases, logins, rights, caps, `pg_hba.conf` and PostgreSQL settings are files and module parameters; passwords set on creation only, so a second run changes nothing (V5). Rights set exactly; hand-made rights removed, unknown logins reported. `drift` compares databases daily (R11) |
| 2 | Images by digest (II) | Pass. One third-party image by index digest, checked for arm64 (V4). No app image |
| 3 | Deploy path, health checks, uat (III) | Pass. `databases` workflow: preview in `staging`, apply in the target's environment, from `main`, queue `servers-prod`. `pg_isready` health check, then a login check of every login (FR-031). The firewall and the AI database server pass a uat run with throwaway logins before merge (R15). MySQL cannot be reached from uat: its part is shown in the preview first |
| 4 | Staging and prod apart (IV) | Pass. Separate databases and logins per environment on both engines; separate password files and keys; each run holds one key; the staging run creates staging logins without anything that opens prod (no PostgreSQL superuser password, R5). Proved by the refusal proofs (R10) |
| 5 | Secrets; least privilege (V) | Pass with an amendment. Passwords generated in CI and encrypted with public keys only; every task `no_log`; admin login read from the vault at run time and never written; each login has rights on its own database only; the read-only logins are named and never cross environments; the admin password used only by `databases.yml`. **Amendment**: secrets in `secrets/<env>/**/*.sops.yaml` as well as `secrets/<env>.sops.yaml` (R2) |
| 6 | Nothing public; `cloudflared` untouched (VI) | Pass. PostgreSQL on `127.0.0.1` and `workers`' private address only; the firewall admits `app` only. MySQL is terra's private endpoint. `cloudflared` not touched |
| 7 | Data durability (VII) | Pass for this work, with backups in brief 5. Nothing is dropped by a run; removal is a separate change with a fresh dump. The backup logins exist for brief 5. Until brief 5, the databases are empty (no app connects yet, brief 7) |
| 8 | Memory and cost (VIII) | Pass. `postgres` `mem_limit: 1g` with buffers set to fit (R5), already in the budget. No exporter container: Alloy's built-in ones, within its 192 MB (V6). 0 USD |
| 9 | Observability (IX) | Pass. Metrics through Alloy; container logs already collected; seven rules, each with severity, runbook entry and a `promtool` test; one dashboard; labels bounded by the product list |
| 10 | Nothing that is terra's (X) | Pass. MySQL, its admin secret, the network rules and the private network exist. `server_private_ips` is copied by PR into `inventory/group_vars/all.yml` for the dev and uat proof. No terra or fabrica PR needed |
| 11 | Smallest solution (XI) | Pass. One role; no exporter containers; no superuser password; no GitHub App; the product list is one file. Each choice names its problem in research.md |

## Project Structure

### Documentation (this feature)

```text
specs/004-databases/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── workflows.md       # passwords, databases, connect; playbooks; secret handling
│   ├── network.md         # who reaches which database; firewall; pg_hba.conf
│   └── alerts.md          # metrics, rules, dashboard, runbook entries
├── checklists/requirements.md
└── tasks.md               # from /speckit-tasks
```

### Source (repository root)

```text
.github/workflows/
├── passwords.yml                     # new: generate, encrypt with public keys, push a branch
├── databases.yml                     # new: preview, apply per target, proof, drill, log search
├── connect.yml                       # unchanged; its playbook gains the dev/uat reach check
└── drift.yml                         # unchanged; compare.sh covers databases
.sops.yaml                            # + rules for secrets/<env>/**
.specify/memory/constitution.md       # 1.2.0: the secrets layout (R2)
environments/products.yml             # new: products: [] in PR 2, [lumen] by the passwords run
requirements.yml                      # + community.mysql, community.postgresql
inventory/group_vars/
├── all.yml                           # + prod_private_addresses (terra's server_private_ips)
├── role_workers.yml                  # + database_clients (app's address from facts), expected units
└── role_uat.yml                      # + database_clients (uat's network)
playbooks/
├── databases.yml                     # new
├── databases-proof.yml               # new
└── connect.yml                       # + dev/uat cannot reach the databases
roles/firewall/templates/firewall.nft.j2   # + database_clients lines in `forwarded`
roles/databases/                      # new, with README
├── defaults/main.yml                 # image digest, memory settings, caps, folders
├── vars/main.yml                     # the data model: logins, rights, files, per target
├── tasks/                            # packages, server (Compose), postgres, mysql, report, compare, checks, drill
├── templates/                        # compose.yml, pg_hba.conf, postgresql.conf, expected .prom
└── handlers/main.yml                 # reload PostgreSQL
roles/monitoring/
├── templates/config.alloy.j2         # + MySQL and PostgreSQL exporters on workers
├── tasks/secrets.yml                 # + the two connection-string files
├── files/rules/databases.yml         # new, and rule-tests/databases.test.yml
└── files/dashboards/databases.json   # new
playbooks/monitoring.yml              # + read secrets/prod/*/metrics.sops.yaml
secrets/{staging,prod,shared}/{mysql,postgres}/*.sops.yaml   # new, made by the passwords run
scripts/
├── passwords.py                      # new (R3)
├── databases_diff.py                 # new: what a PR adds, offline
├── check_secrets.py                  # + the new layout, and every expected file exists, no stray one
├── compare.sh                        # + databases.yml for production's servers
├── uat-test.sh                       # + databases.yml with target uat, twice, and after reboot
└── checks.sh                         # + databases_diff, data-model checks
tests/                                # + passwords, data model, secrets layout, firewall database rule,
                                      #   databases compose, playbook order and queue, alert rules
docs/
├── runbook.md                        # an entry per alert and per operation (contracts/alerts.md)
└── proofs/0004-databases.md          # new
```

**Structure Decision**: the guide names a role `mysql_provision/` and one `postgres_ai/`. This plan uses one role,
`databases`: one job, "the databases and logins pons owns", and both engines share the data model, the password files
and the per-target split. The guide is corrected in the last PR.

## Delivery

| PR | Content | Needs first |
|---|---|---|
| 1 | Firewall: `database_clients` on `workers` and uat; `prod_private_addresses`; `connect` checks that dev and uat cannot reach the databases. Title: "Let app reach the AI database port on workers, and prove dev and uat cannot reach any database" | uat run (O2) |
| | `server` workflow, prod; `connect` for dev and uat (SC-006) | PR 1 merged; owner's approval (O3) |
| 2 | Constitution 1.2.0 (secrets layout); `.sops.yaml` rules; `check_secrets.py`; `environments/products.yml` with `products: []`; `scripts/passwords.py` and the `passwords` workflow, with tests. Title: "Generate database passwords in CI, encrypted with each environment's public key" | nothing |
| 3 | Made by `passwords` with `product: lumen`: `lumen` in the list and the 11 password files. Title: "Add lumen's and the shared databases' passwords" | PR 2 merged; the owner opens it (O1) |
| 4 | Role `databases`, both playbooks, the `databases` workflow, `community.mysql` and `community.postgresql`; Alloy exporters, rules, tests and dashboard; `checks` requires every expected file; `databases_diff.py`; `uat-test.sh`; runbook entries. Title: "Run the AI database on workers, and give each service its own database and login" | uat run (O2), since `inventory/` and `requirements.yml` change |
| | `databases` for prod, then staging, then shared, each twice; `monitoring`; proofs; drill; log search | PR 4 merged; owner's approval for each (O3, O4) |
| 5 | `compare.sh` covers databases (drift); `docs/proofs/0004-databases.md`; memory budget, guide, README, `CLAUDE.md` | the production runs and proofs |

`drift` waits for PR 5: before the first run, every login would be a difference.

**Owner steps**: O1 open the pull request from each `passwords` run, and review it. O2 start each uat run. O3 approve
each production run (`server`, then `databases` for `prod` and `shared`), each named. O4 approve the
`postgres-down` drill and the proofs, which write a test table into each database and drop it.

**Rollback**: revert the PR and run the workflow again. Reverting PR 4 does not remove the databases, logins or the
AI database server: removing any is a change that says so, after a fresh dump (Constitution VII). A login's rights can
be put back by reverting and re-running, since rights are set exactly. If PR 1's firewall line cuts anything, revert
and run `server` (tested on uat first). No app connects yet (brief 7), so a broken run harms no service; terra's
`mysql-unreachable` and storage alarms keep reporting.

## Complexity Tracking

The owner approved both amendments below on 2026-12-21. They are made in PR 2, as constitution 1.2.0: Principle V
and the Technical Constraints' Secrets row gain `secrets/<env>/**/*.sops.yaml`, and the Runtime row gains the Compose
project `databases`.

| Violation | Why needed | Simpler alternative rejected because |
|---|---|---|
| Secrets outside `secrets/<env>.sops.yaml` (Constitution V, Technical Constraints): one file per password under `secrets/<env>/` | The owner chose generation with public keys only (FR-012). SOPS cannot add a value to an existing file without the private key | Editing the main file needs the private key in the generating job: prod and shared approval just to generate, and a diff that re-encrypts every value. Resolved by amending the constitution (1.2.0) in PR 2, not by a standing exception |
| A new Compose project `databases` on `workers`, not in the constitution's list (`ai-prod`, `ai-staging`, `ai-shared`, `monitoring`) | The AI database server holds both environments' data and is set up by pons, not deployed by an app release | `ai-shared` is the shared services on `app`, deployed with `shared`'s key; the AI database's prod run needs prod's. Added to the list in the same amendment |

One accepted risk, recorded in research.md R5: `trust` for the `postgres` login on the local socket. Only root on
`workers` and the container can open the socket, and root on `workers` can read the data files anyway.
