# Contract: workflows, playbooks and the run lock

## `deploy.yml` (new)

| Trigger | Environment | Jobs |
|---|---|---|
| push to `main` under `environments/staging/` or `secrets/staging/` | staging | `staging` |
| `workflow_dispatch`, input `environment: staging \| prod`, `main` only | as chosen | `staging`, or `preview` then `apply` |
| dispatched by `release-merge` | staging | `staging` |

| Job | GitHub environment | Queue | Does |
|---|---|---|---|
| `staging` | `staging` | `servers-prod` | checks out `main`'s head; `versions.py`; preview (`--check --diff`, summary); apply |
| `preview` | `staging` | `servers-prod` | `versions.py --promotion`; preview of prod without its secrets; records the commit |
| `apply` | `prod` (owner approves) | none (run lock) | refuses if `environments/prod/` or `secrets/prod/` changed on `main` since `preview`'s commit; `versions.py --promotion`; deploys that commit |

Timeouts: 60 minutes or less for every job that reaches a server. Permissions: `contents: read`.

Summary, per app: old → new version and digest; files changed; env files "changed"/"unchanged" only; containers
recreated; migration, health and answer results; on failure, the step and container. Never a value from a secret or an
env file.

## `release-merge.yml` (new)

- `workflow_run` of `checks`, `completed`, conclusion `success`, event `pull_request`.
- Reads the pull request through the API; never checks out its code.
- Merges (squash) only if: author is `environments/release.yml`'s `bot` on `main`; the changed files are exactly that file's
  `file`; the head commit is the one `checks` passed on; open, not a draft, mergeable.
- Then `gh workflow run deploy.yml -f environment=staging`.
- Permissions: `contents: write`, `pull-requests: write`, `actions: write`. No environment, no server credential.
- Anything else: does nothing, and says why in its summary.

## `playbooks/deploy.yml` (new)

`--extra-vars target=staging|prod`; a preview is the same playbook with `--check --diff` (reads no secret: env files
skipped and reported).
Imports `expected-servers.yml`; then the steps of research.md R4. Tags: none needed.

Exit: as `run-playbook.sh`. A failure names the app, container and step.

## `playbooks/database-remove.yml` (new)

`--extra-vars product=<name>`, `prod` only (owner approves). Refuses if the product is listed in `environments/products.yml`,
or if any of its databases lacks a backup from the same UTC day in its store. Drops `<product>_prod`, `<product>_staging`
and their logins on MySQL. `no_log` on the administrator's password, read from the vault as `databases.yml` does.

## `scripts/run-playbook.sh` (changed)

Takes the run lock (data-model.md, Run lock) on the first server of the target's set before `ansible-playbook`, and
releases it on exit. The lock commands go through the same gateway and key; they print the holder's run address and age
only.

## Other workflows (changed)

Jobs in environment `prod` or `shared` drop their `concurrency` (research.md R1): `server` `apply`, and the `prod`/`shared`
applies of `databases`, `monitoring`, `backups`, `restore`, `passwords` where they reach servers.
`tests/test_workflow_queues.py`: those jobs have no queue; all others keep theirs; every job that runs
`run-playbook.sh`, `compare.sh` or `uat-test.sh` has `timeout-minutes` of 60 or less.

## `compare.sh` and `drift` (changed)

Adds `playbooks/deploy.yml` with `--check` for `staging` and `prod`, and the registry check: every line of
`versions.py --protected` answers to `docker manifest inspect` on `app`. A missing one is a difference.
