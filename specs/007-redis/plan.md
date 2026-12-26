# Implementation Plan: Redis for apps (one Valkey cache per environment on `workers`)

**Branch**: `007-redis` | **Date**: 2026-12-26 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/007-redis/spec.md`

## Summary

A new role `cache` runs one Valkey store per environment on `workers`: Compose projects `cache-prod` (128 MB, data
ceiling 90 MB) and `cache-staging` (64 MB, 44 MB), each read-only, with no volume and nothing written to disk, evicting
the least recently used keys when full. Each listens on `workers`' private address (6380 prod, 6381 staging). A new
`cache_clients` firewall list lets only `app` in, so dev, uat and the internet cannot connect.

Logins come from a file of SHA-256 hashes:
- the default login is off;
- each product named in `environments/products.yml` `cache:` gets a login limited to keys and channels `<name>:*`, with
  admin, flush, scan and database-switch commands refused;
- a `metrics` login reads statistics only.

The `passwords` workflow makes the passwords as a third engine, `valkey`, one encrypted file per login per environment.

A `cache` workflow sets up one environment per run, in that environment's GitHub environment, with only its age key:
preview first, and prod only after the owner's approval. An app asks with `cache: <name>` in its environment's
`config.yml`, and the deploy gives it `REDIS_URL` and `REDIS_PREFIX`.

For monitoring, Alloy's embedded Redis exporter reads each store with `metrics`, whose password the cache run writes on
`workers` for the health check and Alloy. The stores join the expected-container list, so `ServiceDown` covers them.
`CacheNotAnswering`, `CacheMemoryNearCeiling` and `CacheEvicting` are new, with tests and runbook entries. `drift`
compares the new playbook.

No product needs the store yet, so the proof (quickstart.md) uses temporary logins whose passwords exist only in the
run's memory.

Planning changed the draft reviewed with the owner in two places. Worker containers do not join the cache networks:
every app uses the private address, the way it reaches the AI database (research R4). The `metrics` password reaches
Alloy as a file the cache run writes, so monitoring needs no staging key (R9).

## Technical Context

**Language/Version**: Ansible (ansible-core as pinned in `requirements.txt`); Python 3 with PyYAML for
`scripts/databases_model.py`, `scripts/passwords.py`, `scripts/versions.py`, `scripts/check_secrets.py`; Bash; GitHub
Actions YAML; Prometheus rule YAML; Alloy configuration; nftables

**Primary Dependencies**: Valkey image `valkey/valkey` (9.0 or later, pinned by index digest, arm64; research R1);
`community.docker` (`docker_compose_v2`, `docker_container` for the proof's throwaway clients), `community.sops`;
Alloy's `prometheus.exporter.redis` (spec 003's Alloy)

**Storage**: none for data (in-memory caches, research R2). Repository: `environments/products.yml` `cache:`,
`inventory/group_vars/all.yml` `cache_stores`, `secrets/<env>/valkey/<login>.sops.yaml`. `workers`:
`/opt/pons/cache-<env>/`, `/var/lib/pons/metrics/cache-<env>.prom`

**Testing**: `unittest`: the model and passwords with `valkey` (`tests/test_databases_model.py`,
`tests/test_passwords.py`), the rendered `users.acl` and `valkey.conf` from fixed sample hashes (`tests/test_cache.py`),
the firewall rule (`tests/test_firewall_rules.py`), `versions.py`'s `cache:` checks and reserved names, the workflow
queue test for `cache.yml`, and the secrets check for the new path. Also `promtool` for `cache.test.yml`,
`ansible-lint` and syntax checks, the uat run, and quickstart.md in staging and prod.

**Target Platform**: Ubuntu 24.04 aarch64 (`workers`, `app` for the proof's client, uat); GitHub-hosted runners

**Project Type**: infrastructure configuration

**Performance Goals**: the alerts reach the owner within 15 minutes (evictions, ceiling) and 10 minutes (down); a
second run 0 changes

**Constraints**: public logs; no password on any command line, in any file other than the encrypted ones, the
`metrics` file and apps' env files; arm64; 192 MB on `workers` in all; 0 USD

**Scale/Scope**: 2 stores, 1 login per product per environment (0 products now), 256 connections each

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| # | Gate | Status |
|---|---|---|
| 1 | Everything in the repository; idempotent; no manual steps (I) | **Pass**. Role, playbook, workflow, rules and passwords all live in the repository. A second run changes nothing, because the hashes are deterministic and passwords never change on a run. `drift` previews the playbook daily. The two secret files on the server can't be compared without the key, so the next apply rewrites them (data-model.md). |
| 2 | Images by digest; rollback by revert (II) | **Pass**. The third-party image is pinned by index digest and checked for arm64 (R1). There is no app image. Rollback is reverting the commit and running `cache` again. |
| 3 | Deploy path, health checks, uat run (III) | **Pass**. Each run previews first, and prod applies only after the owner's approval. The health check logs in as `metrics` (R9). uat runs the firewall and both stores before merge (quickstart 1). The stores are not a shared service in the constitution's sense, so there is no prod-dump rehearsal. One PR never changes both environments' config files. |
| 4 | Staging and prod apart (IV) | **Pass**. Separate projects, networks, memory, logins, passwords, age keys and GitHub environments. A staging password does not open prod's store (quickstart 4). uat uses only throwaway passwords. |
| 5 | Secrets (V) | **Pass**. One generated password per file under `secrets/<env>/valkey/`, made with public keys only (1.2.0). The server holds hashes plus one statistics-only password file. Every task that touches them uses `no_log`. Apps' env files are mode 600. Each product login is limited to its own keys (Q2). |
| 6 | Nothing public (VI) | **Pass**. The stores are published only on `127.0.0.1` and the private address, and the host firewall lets only `app` in. There is no tunnel route, and `cloudflared` is untouched. |
| 7 | Data durability (VII) | **Pass, nothing to back up.** The stores hold only rebuildable data (Q1), keep nothing on disk, and no product may rely on them surviving a restart (contracts/app-settings.md). A product needing durable data needs a new spec first (FR-004). |
| 8 | Memory and cost (VIII) | **Pass**. `mem_limit` 128m and 64m, with `maxmemory` at 70% of each (R3). The budget gains 192 MB on `workers`; the planned total is 56% of 6 GB. The cost is 0 USD. |
| 9 | Observable (IX) | **Pass**. The exporter, logs through Alloy, three new alerts plus the existing `ServiceDown` and `ServiceRestarting`, rule tests, runbook entries and a dashboard row (contracts/alerts.md). Labels are bounded and no key names are collected. |
| 10 | Boundaries (X) | **Pass**. No terra change: the `internal` security group already allows `app` to reach `workers`, and dev and uat are other networks (R4). fabrica's runtime contract gains `REDIS_URL` and `REDIS_PREFIX`, through a linked PR (contracts/app-settings.md). |
| 11 | Simplest; problem named (XI) | **Pass**. One store per environment and no persistence; the problem is named in the spec. The only new entry points are the role, playbook and workflow. The proof logins are temporary, and nothing is scaffolded for a product that doesn't exist yet. |

**Post-design re-check**: still passes. The design adds one PATCH amendment, listing the two Compose projects in the
constitution's Runtime row (research R13).

## Project Structure

### Documentation (this feature)

```text
specs/007-redis/
├── spec.md
├── plan.md              # this file
├── research.md          # R1–R13, checks V1–V7
├── data-model.md
├── quickstart.md        # the proof
├── contracts/
│   ├── store.md         # valkey.conf, compose.yml, users.acl, firewall, the cache workflow
│   ├── app-settings.md  # REDIS_URL, REDIS_PREFIX: the fabrica contract
│   └── alerts.md
├── checklists/requirements.md
└── tasks.md             # /speckit-tasks
```

### Source Code (repository root)

```text
roles/cache/                       # new: one store per run
├── README.md
├── defaults/main.yml              # cache_image (digest), file paths
├── tasks/main.yml                 # folder, conf, acl (no_log), metrics file (no_log), compose up, health, expected file
├── handlers/main.yml              # restart the store on conf/acl change
└── templates/{compose.yml.j2, valkey.conf.j2, users.acl.j2, expected.prom.j2}
playbooks/cache.yml                # new; imports expected-servers.yml; targets staging, prod, uat
playbooks/cache-proof.yml          # new; quickstart 4–8
.github/workflows/cache.yml        # new; preview → apply per target
.github/workflows/passwords.yml    # input `cache`
roles/firewall/templates/firewall.nft.j2, roles/firewall/README.md   # cache_clients rule
roles/monitoring/templates/{config.alloy.j2, compose.yml.j2}         # exporter blocks, metrics mounts
roles/monitoring/files/rules/cache.yml, files/rule-tests/cache.test.yml, files/dashboards/overview.json
playbooks/deploy.yml, roles/apps/…  # REDIS_URL, REDIS_PREFIX for apps with cache:
inventory/group_vars/{all.yml, role_workers.yml, role_uat.yml}       # cache_stores, cache_clients
environments/products.yml          # cache: []
.sops.yaml                         # valkey paths for staging and prod
scripts/{databases_model.py, passwords.py, versions.py, check_secrets.py, compare.sh, uat-test.sh}
tests/{test_cache.py (new), test_databases_model.py, test_passwords.py, test_firewall_rules.py, test_versions.py, test_workflow_queues.py}
docs/runbook.md, docs/proofs/0007-cache.md, pons Infrastructure Repository Build Guide.md (budget), README.md, CLAUDE.md
.specify/memory/constitution.md    # 1.2.1: Runtime row
```

**Structure Decision**: the repository's existing layout. One new role, two new playbooks and one new workflow. The
rest changes existing files.

## Delivery order (pull requests)

1. **Passwords** (no server change): the `valkey` engine in the model and `passwords.py`, `cache: []`, `.sops.yaml`,
   `check_secrets.py`, the workflow's `cache` input, and tests. Then the owner runs `passwords` to make the two `metrics`
   files, and merges that PR.
2. **Stores** (server-level, so a uat run comes first): the firewall rule, role `cache`, `cache.yml`, the workflow,
   the Alloy blocks, rules and tests, the dashboard row, runbook entries, `drift`, the budget, and the constitution
   PATCH. After merge, run `cache` for staging, then prod, then `monitoring` for prod (quickstart 2 and 3).
3. **Apps** (no server change until a product asks): `cache:` in the config schema, `REDIS_URL`/`REDIS_PREFIX` in the
   deploy, the `versions.py` checks and their tests, and the linked fabrica PR for its runtime contract.
4. **Proof**: `cache-proof.yml`, the workflow's `proof` and `drill` inputs, then the runs of quickstart 4 to 9,
   `docs/proofs/0007-cache.md`, and `README.md` and `CLAUDE.md`'s current state. The week of memory (SC-006) is
   recorded in a later small PR.

## Complexity Tracking

No gate fails. Two choices to record:

| Choice | Why | Simpler alternative rejected because |
|---|---|---|
| A new workflow `cache` rather than adding to `databases` | Each run restarts one store and holds one environment's key | `databases` previews and applies all databases together, so a cache change would ride on every database run |
| `SCAN` refused to product logins | Key names of one product, which may contain user ids, must not show to another (Q2) | Allowing it is one word in `users.acl`, and can be done later if every product agrees |
