# Contract: workflows and playbooks

Every job that reaches a server runs `scripts/run-playbook.sh` in the `servers-prod` queue (`servers-uat` for uat), as
`tests/test_workflow_queues.py` requires, and imports `playbooks/expected-servers.yml` first.

## `backups` workflow (new)

```yaml
on:
  workflow_dispatch:
    inputs:
      target:  { type: choice, options: [prod, staging], default: prod }
      start:   { type: choice, options: [none, mysql, postgres, postgres-staging-failure, restore-drill], default: none }
      drill:   { type: choice, options: [none, skip-postgres-staging], default: none }
      proof:   { type: boolean, default: false }   # prod only: research.md R15
```

| Job | Environment | Does |
|---|---|---|
| `preview` | `staging` | `playbooks/backups.yml --check --diff` for the target; reads no secret; summary from `scripts/run_report.py` |
| `apply` | the target (`prod`: owner's approval) | `playbooks/backups.yml`: reads the target's store key and heartbeat addresses from the vault, its backup and drill passwords from `secrets/<target>/`; installs files, units, timers; pulls images by digest |
| `start` | the target | if `start` ≠ `none`: starts that job's service for the target's environment on `workers` and waits; shows its journal lines (names, sizes, counts) in the summary. `restore-drill` and `postgres-staging-failure` only with their own target (prod, staging) |
| `proof` | `prod` | if `proof`: `playbooks/backups-proof.yml`; the case/result table in the summary |

Refusals before anything runs: `proof` with target `staging`; `drill` other than `none` with target `prod`;
`start: restore-drill` with target `staging`.

## `restore` workflow (new)

```yaml
on:
  workflow_dispatch:
    inputs:
      target:   { type: choice, options: [prod, staging, shared] }
      database: { type: string }  # a model database, e.g. lumen_prod
      copy:     { type: string, default: latest }  # or mysql/lumen_prod/20261224T020003Z
      into:     { type: string }  # lumen_prod_drill, or an empty model database (lumen_prod, lumen_prod_2)
```

| Job | Environment | Does |
|---|---|---|
| `preview` | `staging` | lists the chosen copy, its manifest's tables and counts, and whether `into` would be accepted (contracts/jobs.md "Restore rules"); changes nothing |
| `apply` | the target (prod and shared: owner's approval) | inputs reach the playbook as JSON, so free text cannot add a variable; writes the `into` database's own password to a run folder on `workers` (0600, removed at the end, `no_log`), runs `pons-backup restore`, shows the check's result |

A `keycloak` restore is target `shared` (its login's password is shared's); the copy is read with the prod store key
already on `workers`.

## Playbooks

| Playbook | Hosts | Notes |
|---|---|---|
| `playbooks/backups.yml` (new) | `role_workers`; `role_uat` with target `uat` | role `backups`; `target ∈ {prod, staging, uat}`; a preview may use `scope=all` for `drift`. Reads from the vault: `pons-r2-backup-<target>`, `pons-betterstack-backup-*` and (prod) `pons-betterstack-restore-drill`, each `no_log`. Every task that writes a credential file is `no_log` |
| `playbooks/backups-proof.yml` (new) | `role_workers` | research.md R15 |
| `playbooks/backups-start.yml` (new) | `role_workers` | the `backups` workflow's `start`: one job now, its journal lines |
| `playbooks/uat-backups.yml` (new) | `role_uat` | research.md R14: copies, a missing database, the drill, a lost database restored |
| `playbooks/restore.yml` (new) | `role_workers` | research.md R9 |
| `playbooks/databases.yml` (changed) | as before | `drill_prod` logins and their `pg_hba.conf` lines; scratch names known to the report; `environments/replaced.yml` through the model |

## Other workflows

| Workflow | Change |
|---|---|
| `passwords` | new boolean input `drill_logins`: switches on the drill's logins in `environments/backups.yml` and makes their two password files, in one branch; refused together with `product` or `renew` |
| `databases` | none in the workflow; the role gains the drill logins |
| `monitoring` | re-run after the rules, dashboard row and expected timers change |
| `drift` | `scripts/compare.sh` adds `playbooks/backups.yml` with `scope=all` for production's servers |
| `checks` | runs the new tests and `promtool test rules` on `backups.test.yml` (already runs every rule test) |

## Secret handling

- Vault reads with `scripts/read_secret.py`, `no_log: true`, errors reduced to the secret's name and the cloud's status.
- Store keys, passwords and addresses go to files on `workers` only, written by `ansible.builtin.copy` with `content`,
  `no_log: true`, mode 0600.
- The `restore` run's password file is removed in an `always` block.
- `search_logs`: the `backups` workflow does not repeat spec 004's search; the `databases` workflow's search already
  covers every `secrets/<env>/` file, the drill logins' included. A new `scripts/search_values.py` input adds the store
  keys and heartbeat addresses to the values searched (SC-009), counts only.
