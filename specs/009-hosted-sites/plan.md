# Implementation Plan: Hosted Sites

**Branch**: `009-hosted-sites` | **Date**: 2026-12-30 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/009-hosted-sites/spec.md`

## Summary

`environments/prod/sites.yml` lists every hosted site. The workflow `site-prepare` pins the image or commit, checks it
and pushes a branch with the entry; the owner opens the pull request from a link. Merging starts the workflow `sites`,
which previews and applies without a further approval.

A new role `sites` runs each program on `app` in its own Compose project and network, with a read-only disk, few
rights, and memory, processor and process limits. Each site has two fixed local ports. An update starts beside the old
version, and Caddy switches only once the new one is healthy. A firewall rule on the sites' bridges blocks every private
address. A timer on the server asks each site for its page and feeds a new alert.

Static sites run nothing here: fabrica uploads the files to an address that never changes content, the entry pins it,
and Caddy forwards to it. Programs from source are built by fabrica and then run like any other image.

It is delivered in four steps. The first two need nothing from fabrica.

## Technical Context

**Language/Version**: Ansible and Python 3 with PyYAML as pinned; Bash; GitHub Actions YAML; nftables; Caddyfile;
Prometheus rules

**Primary Dependencies**: Docker Compose, Caddy, Alloy (all in place); Trivy (new, pinned by checksum); later
Cloudflare Pages through fabrica's workflow

**Storage**: none. No site keeps data; files written by a program are in memory

**Testing**: `unittest` for the file's rules, the plan, the rendered Compose, route and firewall files, the playbook's
order and the workflows; `promtool` for the alert; `ansible-lint`; the uat run; [quickstart.md](quickstart.md)

**Target Platform**: Ubuntu 24.04 aarch64 (`app`, uat); GitHub-hosted runners

**Project Type**: infrastructure configuration

**Performance Goals**: online within 15 minutes of starting the workflow; restarted within 1 minute; mail within 10

**Constraints**: public repository and logs; arm64; 1 GB together and 512 MB each; no lost request in an update; 0 USD

**Scale/Scope**: up to 32 programs by memory (32 MB each); static sites as many as the free plan allows (V9)

## Constitution Check

*GATE: passed before Phase 0 and again after Phase 1, with the amendments and the exception below.*

| # | Gate | Status |
|---|---|---|
| 1 | In the repository; idempotent (I) | **Pass**. One file decides what is online. The configuration label makes a second run do nothing. `drift` covers it, and asks each site through its public address. |
| 2 | By digest; rollback by revert (II) | **Pass**. Images by digest, sources by commit, static files by an address that cannot change. Hosted images are third-party, so there is no staging copy. |
| 3 | Deploy path, health, uat (III) | **Needs amendment 1**: merging the sites file is the owner's start. Preview, health wait and smoke check stay. uat runs the role, Caddy and firewall. |
| 4 | Staging and prod apart (IV) | **Pass**. Prod only. Sites reach neither environment's data. The job uses the `staging` GitHub environment for its server credentials, as `drift` does, and not its age key. |
| 5 | Secrets (V) | **Pass**. Sites get none. One new credential, which can only start fabrica's workflows, alone in its own GitHub environment. |
| 6 | Nothing public (VI) | **Pass**. `127.0.0.1` only; `cloudflared` untouched. Hosted sites are public products by the owner's choice. |
| 7 | Data (VII) | **Pass**. No data to back up; entries asking for it are refused. |
| 8 | Memory and cost (VIII) | **Exception**: 85% steady, about 93% for minutes during an update. 0 USD. |
| 9 | Observable (IX) | **Pass**. Logs, container measurements, one new alert, runbook entries. No outside monitor (terra's recorded exception). |
| 10 | Boundaries (X) | **Needs amendment 2** for step 3: Pages projects `site-*` made and deleted by fabrica's workflow on pons's request. pons builds nothing. |
| 11 | Simplest (XI) | **Pass**. The problem is named in the spec. Schema fields arrive with the step that uses them. |

**Amendments** (version 1.3.0, their own pull request, approved by the owner):

1. III: "A merge to `main` of a change to `environments/prod/sites.yml` counts as the owner's start for hosted sites
   only. No automatic merge may change that file."
2. X: "Pages projects named `site-*` are made and deleted by fabrica's sites workflow, started by pons." terra's and
   fabrica's constitutions change with it, before step 3.
3. The Runtime row gains the Compose projects `site-<name>` on `app`.

## Project Structure

### Documentation (this feature)

```text
specs/009-hosted-sites/
├── spec.md, plan.md, research.md (R1–R16, V1–V11), data-model.md, quickstart.md
├── contracts/{sites-file.md, workflows.md, server.md}
├── checklists/requirements.md
└── tasks.md             # /speckit-tasks
```

### Source Code (repository root)

```text
environments/prod/sites.yml                    # new
scripts/{sites.py, site_image.py}              # new
scripts/{checks.sh, compare.sh, install-tools.sh, uat-test.sh, server-level-paths.txt}
roles/sites/                                   # new: defaults, tasks, templates, pons-site-health and its timer, README
roles/firewall/templates/firewall.nft.j2       # site-* rules
roles/caddy/templates/Caddyfile.j2             # not-found page
roles/monitoring/files/{rules/sites.yml, rule-tests/sites.test.yml}
playbooks/{sites.yml, uat-sites.yml}           # new
.github/workflows/{site-prepare.yml, sites.yml}  # new
inventory/group_vars/all.yml                   # site_domains, reserved_hostnames
tests/{test_sites.py, test_site_image.py, test_sites_playbook.py, data/sites-uat.yml}  # new
tests/{test_firewall_rules.py, test_caddy.py, test_workflow_queues.py, test_release_merge.py}
docs/{runbook.md, github-settings.md, proofs/0009-hosted-sites.md}
.specify/memory/constitution.md, build guide (memory budget), README.md, CLAUDE.md, brainstorm/09 (Q1's change)
```

**Structure Decision**: the repository's layout. The role is separate from `apps`, whose promotion, secrets and
databases do not apply here.

## Delivery order (pull requests)

1. **Constitution 1.3.0**: amendments 1 and 3. No server change.
2. **Programs from an image**: the file and its checks; then the role, firewall, Caddy, alerts and workflows, after a uat
   run. Then `server` and `monitoring` for prod, the first site and the drills. Useful by itself.
3. **Static sites**: amendment 2 in all three repositories, V8 first, fabrica's workflow (`publish`, `delete`), the token,
   terra's contract P6.
4. **Programs from source**: fabrica's `build`, and terra's clean-up reading the sites file. Then the proof is closed.

**Rollback**: revert the pull request and start `sites` (or `server` for the base). Removing every entry removes
everything the role made.

## Complexity Tracking

| Exception | Why needed | Simpler alternative rejected because | Ends |
|---|---|---|---|
| `app` planned at about 5.6 of 6 GB (93%) for minutes during one program's update (VIII, limit 85%) | FR-035: a bad update must not take a live site down, so both versions run together | Stopping the old one first causes an outage on every update, and a lasting one on a bad update | When `app` gets more memory, or the share shrinks to 512 MB |

It is bounded: one update at a time, refused when the server lacks the new version's limit plus 256 MB of available
memory. Steady state sits exactly at 85%, so nothing else on `app` can grow without taking from this share.
