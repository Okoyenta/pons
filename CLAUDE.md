# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Current state

Briefs 1 to 5, 7 and 8 are built, and brief 9 for programs from an image. Since 2026-12-19 `app` and `workers` run the server base from `playbooks/server.yml`:
key-only logins, the `pons-firewall` service, daily security updates with reboots at 04:00 and 04:30 UTC, Docker,
and Caddy with a holding page on `app` (`docs/proofs/0002-server-base.md`). Since 2026-12-21 the
`monitoring` workflow runs a collector on both servers and Prometheus, Alertmanager, Loki and Grafana on `workers`,
with mail alerts and the outside heartbeat (`docs/proofs/0003-monitoring.md`). Since 2026-12-23 the `databases`
workflow runs the AI database (pgvector, Compose project `databases`) on `workers` and gives `lumen`, Keycloak, the
backups and the collector their own databases and logins there and on the managed MySQL; the `passwords` workflow
makes their passwords (`docs/proofs/0004-databases.md`). Since 2026-12-24 the `backups` workflow runs `pons-backup` on
`workers`: nightly copies of every prod and staging database to R2 from 02:00 UTC, and the monthly restore drill on
the 1st; the `restore` workflow puts a copy into an empty database (`docs/proofs/0005-backups.md`). Since 2026-12-26 the
`deploy` workflow runs each environment's apps from `environments/<env>/versions.yml` and `config.yml` (role `apps`,
Compose projects `ai-staging` and `ai-prod`); `release-merge` merges the release bot's staging bump; jobs that wait
for approval take a run lock on the servers (spec 006). Both version files are still empty: the test-app proof waits
for fabrica's `pons-test` image and release bot. Since 2026-12-27 the `cache` workflow runs a Valkey cache per
environment on `workers` (Compose projects `cache-prod` on 6380 and `cache-staging` on 6381, open to `app` only, no
data on disk, one login per product limited to its key prefix); an app gets `REDIS_URL` and `REDIS_PREFIX` by naming
its cache in `config.yml` (`docs/proofs/0007-cache.md`). No product has a cache login yet. `drift` compares all of it
with the repository daily. Since 2026-12-28 the `dev` workflow sets up the dev server (role `dev`): code-server and
T3 Code on `127.0.0.1` behind Access, the tools and extensions in `inventory/group_vars/role_dev.yml`, and memory
limits so agent work cannot freeze the editor (`docs/proofs/0008-dev-server.md`). dev runs non-stop (terra #117) and
reboots at 03:00 UTC on a day an update needs it. Since
2026-12-31 a merge to `environments/prod/sites.yml` deploys hosted sites (role `sites`, Compose projects `site-<name>` on
`app`): software that is not a fabrica product, from a public image, kept away from everything of ours; CyberChef is the
first (`docs/proofs/0009-hosted-sites.md`). Static sites and sites from source are not built. No fabrica
application runs yet. Other paths, playbooks and workflows named
below are the planned design; check that one exists before relying on it. Update this section as build steps land.

- `.specify/memory/constitution.md`: the binding rules. Read it before any spec, plan or change.
- `pons Infrastructure Repository Build Guide.md`: the design: repository layout, terra's handover,
  memory budget and deploy flow. Where the two differ, the constitution wins.
- `brainstorm/NN-brainstorm-*.md`: 19 briefs, one spec each: built first, then by importance (2026-12-29); brief 16 and drafts 17 to 19 added 2027-01-02.
  They hold decisions later than the guide and win over it. The guide's "Build order" lists them with what each waits on, terra changes included.

Work follows the briefs, one at a time, each through Spec Kit, starting from the brief's
"Prompt for /specify":
`/speckit-specify` → `/speckit-clarify` → `/speckit-plan` → `/speckit-tasks` → `/speckit-implement`.
Specs go in `specs/NNN-name/`. Every plan must pass the constitution's 11-point Constitution Check,
which also lists what every spec must state.

## What pons is

Ansible, run by GitHub Actions, that installs and configures everything on the servers. It is one of
three repositories:

- **terra** (`../terra`, Terraform): anything rented: servers, networks, DNS, tunnels, Access apps,
  buckets, the MySQL system, alarms. A need for a new hostname, port route, bucket or vault secret is
  a linked terra change, never done here. `../terra/docs/pons/` holds the contracts, one file per
  topic (credentials, alert mail, heartbeats, login addresses, registry, product addresses, dev). They
  win over the guide on names, addresses and secrets. Read the one your brief names.
- **pons**: the software running on those servers.
- **fabrica**: application code and images, web apps on Cloudflare Pages, mobile apps.

pons learns about terra only through instance tags (`env`, `role`, `managed_by = terra`, read by the
`oracle.oci.oci` dynamic inventory), terra outputs copied into `inventory/group_vars/` by PR, and
`pons-*` OCI Vault secrets read at run time. Never read terra's state.

## Architecture

**Servers.** Prod and staging are not separate machines. Both run on two 6 GB Arm servers, kept apart
by Compose project, network, database, secrets file and age key:

- `app`: Caddy, `ai-prod` and `ai-staging` APIs, and `ai-shared` (Keycloak, split by realm;
  later Kill Bill, split by tenant, once a product charges money).
- `workers`: `<app>-worker` containers, PostgreSQL with pgvector, the `monitoring` project, and the
  nightly backup jobs.
- `uat` is a throwaway server terra creates to test server-level changes; `dev` hosts code-server and
  T3 Code and runs non-stop since 2026-12-28 (terra #117), rebooting at 03:00 UTC when an update needs it. Neither can reach prod, its MySQL, or its monitoring.

**Traffic.** Cloudflare Tunnel → `cloudflared` on the server → Caddy on `127.0.0.1:80` → container,
routed by `Host`. No inbound ports are open. SSH uses the same tunnel
(`cloudflared access ssh`, host `ssh-<role>.appliedintelligent.com`, user `ubuntu`).

**Release flow.** fabrica builds an image → its bot bumps `environments/staging/versions.yml` →
staging deploys automatically from `main` → a PR copies the same digest to
`environments/prod/versions.yml` → the owner starts the prod deploy by hand. Rollback is reverting
the version commit. Migrations run before the switch; a failure leaves the old containers running.

**Secrets come from two places.** App secrets are in `secrets/<env>.sops.yaml` (generated database passwords one per file under
`secrets/<env>/`), with one age key each
for `staging`, `prod`, `shared` and `dev`, plus the owner's offline recovery key. Infrastructure
credentials stay in the OCI Vault.

## Traps

- `cloudflared` carries every route, SSH included. Upgrade its package only; never touch its config,
  token or service, and on dev do not touch it at all.
- `ai-backups-prod` locks objects for 30 days, so every backup needs a unique timestamped name.
- The MySQL at `10.10.2.20:3306` is reachable only from `app` and `workers`, not from CI or a laptop.
- A change to base, Docker, Caddy, firewall or `cloudflared` upgrades, or to a Keycloak or Kill Bill
  version, needs a uat run before merge.
- Restore drills put prod dumps in scratch databases on the prod side, never in staging.
- The repository is public, and so are its workflow logs and job summaries. Never print a secret, and
  treat `--check --diff` output as published. `main` takes pull requests only; `prod` and `shared` need
  the owner's approval (`docs/github-settings.md`).
- All images must be arm64.
- Health pages are `/health` with `"status":"ok"`, as terra's monitor expects. fabrica's guide still
  says `/healthz`.
- uat has no registry login, so app deploys cannot be tested there.
- `uat-required.yml` follows `checks` through `workflow_run`: GitHub blocks `pull_request_target` in public
  repositories. A new uat needs a minute after terra is done; `playbooks/uat-before.yml` waits for it.
- `prod_private_addresses` is a copy that goes stale when terra replaces a server (`drift` reports it): read addresses from
  facts, and give every "cannot reach" check a control that can (proof 0009).
- A step that installs packages sets `NEEDRESTART_SUSPEND: "1"`: otherwise Ubuntu restarts the network and SSH under the run
  (`tests/test_packages.py`, proof 0009).
- A key or setting added on a server by hand is removed by the next `server` run, and `drift` reports it first.

## Commands

- All checks: `scripts/install-tools.sh checks`, then `scripts/checks.sh`. Linux only; `README.md` has the
  Docker command for Windows. CI runs the same script, and `main` requires it to pass.
- One test file: `python -m unittest tests/test_refusals.py`. Tests that need Ansible or Linux file modes skip
  themselves on Windows.
- Connection test: the `connect` workflow, by hand, per target. Credential proofs: `credentials-proof`.
- Server setup: the `server` workflow. `uat` from a branch (create uat with terra's `uat` workflow first),
  `prod` from `main` with the owner's approval after the preview. Daily comparison: `drift`.
- Caches: the `cache` workflow per environment (`proof` and the staging drills: runbook `cache-proof-and-drills`).
- Hosted sites: `site-prepare` writes the entry, merging it deploys (`sites`; runbook `site-*`, drills `site-drill`).

Every playbook that reaches a server imports `playbooks/expected-servers.yml` first, and every workflow runs it
through `scripts/run-playbook.sh` in the server's queue (`tests/test_workflow_queues.py` enforces the queue).

Spec Kit's scripts in `.specify/scripts/bash/` are bash; on Windows run them through the Bash tool.

## Working agreements

- Linting, syntax checks and `--check --diff` runs are always allowed. Anything that changes a server,
  database, backup or shared service needs the owner's explicit approval for that specific change.
- Never decrypt SOPS files or read vault values, private keys, rendered env files or `.env*` files.
  If a value is missing, ask.
- Never deploy to prod or shared from a laptop, and never run state-changing commands on a server
  outside a reviewed playbook.
- PR titles say what changes on the servers: "Deploy Peel 1.4.2 to prod".
