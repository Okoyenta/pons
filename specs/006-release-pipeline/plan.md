# Implementation Plan: Release Pipeline

**Branch**: `006-release-pipeline` | **Date**: 2026-12-24 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/006-release-pipeline/spec.md`

**Blocked before merge, not before tasks**: terra's registry proofs (terra `docs/proofs/0015`) are unrecorded. Nothing
that logs a server in to the registry (PR 5) is merged until proofs 7 and 12 are recorded, and no prod deploy runs until
terra's clean-up change (contracts/registry-cleanup.md) is merged and proved.

## Summary

Two version files (`environments/<env>/versions.yml`) name each image by digest; two configuration files
(`environments/<env>/config.yml`) say everything else about each app. One role `apps` and one playbook `deploy.yml`
bring an environment to what its files say: log in to the registry, render Compose and env files, pull by digest, refuse
non-arm64 images and containers without a health check, run changed apps' migrations before the switch, start with
Compose's wait, and check `/health` through Caddy. A failed migration stops before any container changes; a container
that never becomes healthy fails the run and is left for a revert.

The `deploy` workflow runs staging by itself after every change on `main`, and prod only when the owner starts it, after
a preview and an approval. `scripts/versions.py` refuses a prod digest that staging's file never named, a pull request
touching both environments, and a bot pull request touching anything but staging's version file. fabrica's release bot
proposes from its own fork; pons's `release-merge` workflow merges its pull requests once `checks` passes, then starts
the staging deploy.

So that a prod run waiting for approval no longer blocks staging, approval jobs leave GitHub's queue and every run takes
a lock on the servers in `run-playbook.sh` instead. terra's clean-up keeps every image the version files name now or
named just before (owner's decision). A container-health timer and an `AppUnhealthy` alert join spec 003's
`ServiceDown`. The test app `pons-test` with database `ponstest` goes through the drills of quickstart.md and is then
removed, its databases through a new reviewed `database-remove` playbook after a fresh backup.

Planning corrected the spec in four places (marked there): a late prod approval refuses rather than deploying an
unpreviewed commit; the test databases are named `ponstest_*`; they are dropped after a fresh dump instead of by an
exception; staging is kept out of prod's database by login rights, not by network.

## Technical Context

**Language/Version**: Ansible (ansible-core as pinned in `requirements.txt`); Python 3 standard library and PyYAML for
`scripts/versions.py` and the lock; Bash for CI scripts; GitHub Actions YAML; Prometheus rule YAML; Caddyfile

**Primary Dependencies**: `community.docker` 5.4.2 (`docker_login`, `docker_compose_v2`, `docker_compose_v2_run`),
`community.sops`, `community.mysql` (already pinned); Docker Compose plugin (spec 002); Caddy (spec 002); Alloy (spec 003)

**Storage**: files in the repository (version files, configuration, encrypted app secrets); on servers `/srv/pons/ai-<env>/`,
`/etc/caddy/sites/`, `/var/lib/pons/metrics/`, `/var/lib/pons/run-lock`; the test app's MySQL databases while it exists

**Testing**: `unittest` for `versions.py` (schema, promotion over a scratch git history, pull request rules, protected
set), the run lock (two processes, stale takeover, release on failure, against a local stand-in), the workflow queues and
timeouts, `release-merge`'s rule (as a function over recorded API answers), and log safety; `promtool` for `AppUnhealthy`;
`ansible-lint` and syntax checks; uat runs of PRs 1 and 2; the proof steps of quickstart.md in staging and prod

**Target Platform**: Ubuntu 24.04 aarch64 (`app`, `workers`, uat); GitHub-hosted `ubuntu-24.04` runners

**Project Type**: infrastructure configuration

**Performance Goals**: staging live within 20 minutes of the bot's pull request; prod within 15 minutes of approval;
an unhealthy version reported within 5 minutes; a second deploy 0 changes

**Constraints**: public logs (no secret, token or env value anywhere); MySQL reachable from servers only; arm64 only; job
timeouts of 60 minutes or less for anything that reaches a server; 0 USD

**Scale/Scope**: 2 environments; 1 test app (2 containers each) for the proof, then 0; built for the four or so products
the guide plans; 3 new workflows or playbooks, 1 new role, 1 alert, 12 runbook entries

No open clarification: the spec's question was answered on 2026-12-24 and [research.md](research.md) settles the rest.
Ten points need a real run (research.md, Verify list).

## Constitution Check

*GATE: passed before Phase 0 and again after Phase 1. One item in Complexity Tracking; no amendment needed.*

| # | Gate | Result |
|---|---|---|
| 1 | Everything in the repository; idempotent (I) | Pass. Version and configuration files decide everything; the deploy changes nothing on a second run (SC-008); `drift` compares both environments' apps and the protected images daily. No manual step left: the repository setting O1 is recorded in `docs/github-settings.md` |
| 2 | Images by digest; staging before prod; rollback by revert (II) | Pass. This is the principle's implementation: digests only, `versions.py --promotion` in `checks` and again in the prod deploy, rollback by revert in both environments, no automatic rollback |
| 3 | Deploy path, health checks, uat (III) | Pass. Preview in the summary before any change; migrations before the switch, a failure leaves the old containers; every container has a health check, the deploy waits for it and then checks `/health` through Caddy. Runs never overlap (run lock, R1). One environment per pull request. uat runs for PR 1 (`run-playbook.sh`) and PR 2 (Caddy); the deploy itself cannot run on uat (no registry login), so it is proven in staging first, as brief 6 says |
| 4 | Staging and prod apart (IV) | Pass. Separate projects, networks, env files, configuration files, secrets files and keys; ports on `127.0.0.1`; separate databases and logins; proof step 13. The staging job holds no prod key; prod's preview, which runs in `staging`, reads no secret |
| 5 | Secrets; least privilege (V) | Pass. Registry token from the vault at run time, through the Docker API, stored only in Docker's credential file; env files 0600 root, `no_log`, `diff: false`, shown only as changed/unchanged. The bot has no write right in pons; `release-merge` holds no server credential; the job holding credentials never may write (test). App databases through spec 004's per-product logins |
| 6 | Nothing public; `cloudflared` untouched (VI) | Pass. Containers on their networks and `127.0.0.1`; Caddy still on `127.0.0.1:80`; `/metrics` not routed; no tunnel or `cloudflared` change |
| 7 | Data durability (VII) | Pass. Migrations expand only (fabrica's contract, test release 2 then rollback to 1); the test databases are backed up nightly while they exist and once more before `database-remove` drops them, with the owner's approval |
| 8 | Memory and cost (VIII) | Pass. Every container has `memory` (required by the schema); the test app is 128 MB per server, temporary, in the budget while it exists; the health timer is negligible. 0 USD |
| 9 | Observability (IX) | Pass. Expected containers feed `ServiceDown` and `ServiceRestarting`; new `AppUnhealthy` with tests and runbook; logs and container metrics through Alloy already; app `/metrics` scraped by label with bounded labels; failed runs mail the owner |
| 10 | Nothing that is terra's or fabrica's (X) | Pass. The clean-up change is terra's, linked (contracts/registry-cleanup.md); the images, the bot and the guide's corrections are fabrica's, linked (contracts/runtime.md). terra outputs `registry_host`, `registry_repositories` copied into `inventory/group_vars/all.yml` by PR. No new hostname |
| 11 | Smallest solution (XI) | Pass with one recorded item: the run lock (Complexity Tracking). One role for all apps, no per-product code, no deploy script on servers, GitHub's own queue kept wherever it works |

## Project Structure

### Documentation (this feature)

```text
specs/006-release-pipeline/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── versions.md           # version files, configuration, release rule, versions.py
│   ├── deploy.md             # workflows, playbooks, run lock, compare
│   ├── runtime.md            # what every image must do; the test image (fabrica)
│   ├── registry-cleanup.md   # what terra's clean-up keeps (terra)
│   └── alerts.md             # metrics, rules, runbook entries
├── checklists/requirements.md
└── tasks.md                  # from /speckit-tasks
```

### Source (repository root)

```text
.github/workflows/
├── deploy.yml                         # new: staging; prod preview and apply
├── release-merge.yml                  # new: merges the bot's staging bumps, starts deploy
├── server.yml, databases.yml, monitoring.yml, backups.yml, restore.yml, passwords.yml
│                                      # prod/shared approval jobs leave the queue (R1)
└── drift.yml                          # unchanged; compare.sh grows
environments/
├── staging/versions.yml, staging/config.yml   # new (pons-test while it exists)
├── prod/versions.yml, prod/config.yml         # new
└── release.yml                                # new: the bot and its file
inventory/group_vars/all.yml           # + registry_host, registry_repositories (terra outputs)
playbooks/
├── deploy.yml                         # new
├── deploy-proof.yml                   # new, read-only: the isolation proof (quickstart Step 13)
└── database-remove.yml                # new
roles/apps/                            # new, with README: login, render, pull, checks, migrate, up, smoke, routes, metrics
roles/caddy/templates/Caddyfile.j2     # + import of /etc/caddy/sites/*.caddy
roles/monitoring/
├── files/pons-container-health        # new, with its unit and timer
├── files/rules/apps.yml               # new: AppUnhealthy, and rule-tests/apps.test.yml
└── templates/config.alloy.j2          # + scrape of containers labelled pons.metrics.port
secrets/<env>/apps/pons-test.sops.yaml # while the test app exists (made with the public key)
scripts/
├── versions.py                        # new
├── run_lock.py                        # new: take, wait, take over, release (called by run-playbook.sh)
├── run-playbook.sh                    # + the run lock
├── compare.sh                         # + deploy.yml previews, protected images
├── checks.sh                          # + versions.py
├── check_secrets.py                   # + secrets/<env>/apps/
└── server-level-paths.txt             # + scripts/run_lock.py (roles/apps/ is not server-level)
tests/                                 # + test_versions, test_run_lock, test_release_merge, test_apps_playbook;
                                       #   test_workflow_queues: approval jobs out of the queue, timeouts ≤ 60
docs/
├── runbook.md                         # contracts/alerts.md entries; run-stays-pending replaced
├── github-settings.md                 # fork approvals; deploy and release-merge
└── proofs/0006-release-pipeline.md    # new
```

**Structure Decision**: the guide names a `compose_project` role and `deploy.yml`; this plan calls the role `apps`, since it
deploys apps by configuration, and adds `release-merge.yml`, which the guide left to GitHub's auto-merge (research.md R2).
The guide's `apps:` version file form becomes `images:` (contracts/versions.md). `roles/apps/` is not server-level: it
changes only the environments' projects, which uat cannot run.

## Delivery

| PR | Content | Needs first |
|---|---|---|
| 1 | Run lock in `run-playbook.sh`; approval jobs out of the queue; job timeouts; tests; runbook `run-waiting-approval`, `run-lock-held`. Title: "Let a run that waits for the owner's approval stop holding up every other run" | uat run |
| 2 | Caddy imports per-environment site files. Title: "Let each environment add its own routes to the proxy on app" | uat run |
| 3 | `pons-container-health`, `AppUnhealthy`, Alloy's app metrics scrape. Title: "Alert when an app container stays unhealthy" | nothing |
| 4 | `versions.py`, empty version and configuration files, `release.yml`, `checks.sh`, `check_secrets.py`; `release-merge.yml`. Title: "Check version files, and merge the release bot's staging bumps by themselves" | O1, fabrica's bot (V2) |
| 5 | Role `apps`, `deploy.yml` playbook and workflow, `database-remove.yml`, terra outputs in `group_vars`, `compare.sh`; runbook entries. Title: "Deploy apps to staging and prod from their version files" | terra proofs 7 and 12 |
| 6 | `passwords` for `ponstest` (made by the workflow), then `databases` runs | PR 5 |
| 7 | Staging: `pons-test` configuration, secret, version 1. Title: "Deploy the pipeline's test app to staging" | PR 6, fabrica's images |
| 8 | Prod: `pons-test` promotion. Title: "Deploy the pipeline's test app to prod" | terra's clean-up change proved |
| — | Bot bumps, reverts and drills (quickstart 4 to 16) | PR 8 |
| 9 | Removal from prod, then from staging (two PRs), then `ponstest` off the product list; `database-remove` | drills recorded |
| 10 | Proof `docs/proofs/0006-release-pipeline.md`; build guide, `README.md`, `CLAUDE.md`, memory budget corrected | PR 9 |

Linked: terra (clean-up keeps the version files' digests; `docs/pons/image-registry.md`), fabrica (the bot, `pons-test`
releases 1 to 5, the guide's runtime contract and release flow).

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| Our own run lock beside GitHub's queue (XI; spec 001 R5 named its risk) | A job waiting for approval holds GitHub's queue, which would stop every automatic staging deploy behind a forgotten prod approval (FR-018) | Two approvals still hold the queue; one queue per environment lets staging and prod overlap on one server; dropping `prod`'s reviewer opens the prod key to any workflow on `main`; a git-ref lock needs write rights in the job that holds server credentials (research.md R1) |
