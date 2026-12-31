# pons

The software on Applied Intelligent's servers, installed and configured with Ansible, run by GitHub
Actions.

| Repository | Owns |
|---|---|
| terra | Anything rented: servers, networks, DNS, tunnels, buckets, the MySQL system |
| **pons** | Everything installed on those servers, and the settings and secrets it runs with |
| fabrica | Application code and images, web apps, mobile apps |

The rules are in [the constitution](.specify/memory/constitution.md) and the design is in the
[build guide](pons%20Infrastructure%20Repository%20Build%20Guide.md). Work follows the briefs in
`brainstorm/`, one spec each in `specs/`.

**This repository and its workflow logs are public.** Never commit or print a secret. One that was pushed
is exposed, even if it was never merged: replace it first, then clean up.

## Checks

Every push and pull request runs [`scripts/checks.sh`](scripts/checks.sh): formatting, lint, playbook
syntax, encrypted secrets files and the script tests. `main` accepts a change only by pull request, and only
when `checks` passes.

On Linux with Python 3.13, in a virtual environment:

```bash
scripts/install-tools.sh checks
scripts/checks.sh
```

On Windows, Ansible does not run directly. With Docker Desktop started, in Git Bash:

```bash
MSYS_NO_PATHCONV=1 docker run --rm --platform linux/amd64 -v "$(pwd -W):/repo" -w /repo \
  -e GIT_CONFIG_COUNT=1 -e GIT_CONFIG_KEY_0=safe.directory -e GIT_CONFIG_VALUE_0=/repo \
  python:3.13 bash -c 'PATH="$HOME/.local/bin:$PATH"; scripts/install-tools.sh checks && scripts/checks.sh'
```

One test file on its own: `python -m unittest tests/test_refusals.py`.

## Reaching the servers

Started by hand under Actions, and changing no server:

- **`connect`** logs in to every server of a target and reports it. If it fails, the message names the step:
  see [the runbook](docs/runbook.md#connection-failed).
- **`credentials-proof`** shows that each credential opens only what it should. Run it after replacing a key.

Changing the servers:

- **`server`** sets up `app` and `workers` from `playbooks/server.yml`. For `uat` it tests a branch on a
  throwaway server: a pass is what `main` requires before a server-level change can merge (`uat-tested`). For
  `prod` it shows a preview, waits for the owner's approval, then changes `app` and after it `workers`.
  See [the runbook](docs/runbook.md#uat-test).
- **`monitoring`** runs the monitoring from `playbooks/monitoring.yml`: a collector on `app` and `workers`, and
  Prometheus, Alertmanager, Loki and Grafana on `workers` (`grafana.appliedintelligent.com`, behind Access). It
  shows a preview, waits for the owner's approval, then checks that data arrives from both servers. `test_mail`
  sends one test alert. `drill` causes a fault on purpose: `service-down`, `sender-stopped`, `mail-broken`, or
  `rebuild`, which deletes the stored data. `none` undoes any drill. Alerts link to [the runbook](docs/runbook.md).
- **`databases`** sets up one `target` (`prod`, `staging` or `shared`) from `playbooks/databases.yml`: the AI
  database on `workers` (Compose project `databases`) and each product's databases and logins there and on the
  managed MySQL. It shows a preview, waits for approval for `prod` and `shared`, then checks every login logs in.
  `proof` tries each login on every database; `search_logs` searches 30 days of logs for the passwords;
  `drill: postgres-down` stops the AI database on purpose (a normal run starts it again).
- **`passwords`** makes the database and cache passwords the repository lacks, with public keys only, and pushes a
  branch for a pull request. `product` adds a product; `cache` gives a name a login in both caches; `renew` makes one
  engine's passwords again ([runbook](docs/runbook.md#database-product-add)).
- **`cache`** sets up one environment's Valkey cache (`target`: `staging` or `prod`) on `workers` from
  `playbooks/cache.yml`: Compose project `cache-<env>`, a memory ceiling, no data on disk, one login per product
  limited to its own keys, open to `app` only. It shows a preview and waits for approval for `prod`. A changed setting
  or login restarts the store, empty ([runbook](docs/runbook.md#cache-product-add)). `proof` proves a store with two
  temporary logins; `drill` (`fill`, `down`) rehearses a full and a stopped staging store; target `dev` with `proof`
  checks that dev cannot connect ([runbook](docs/runbook.md#cache-proof-and-drills)).
- **`site-prepare`** writes the entry of a hosted site, any public image at a subdomain of ours, and pushes a branch for a
  pull request; it refuses what cannot run here, with the reason ([runbook](docs/runbook.md#site-add)). Merging a change to
  `environments/prod/sites.yml` starts **`sites`**, which deploys it to `app` with no further approval; removing an entry
  removes the site. `drill` breaks or watches a site named `stand-in` only ([runbook](docs/runbook.md#site-drill)).
- **`dev`** sets up the dev server from `playbooks/dev.yml`, by hand from `main` (`check: setup`): code-server and
  T3 Code for the owner, listening on `127.0.0.1` only behind Cloudflare Access, the tools and editor extensions in
  `inventory/group_vars/role_dev.yml`, and memory limits for agent work. It shows a preview first. `check: reach`
  proves, read-only, that dev cannot connect to prod. dev must be running (terra's `dev` workflow;
  [runbook](docs/runbook.md#dev-setup)).
- **`backups`** installs the nightly copies for one `target` (`prod` or `staging`) from `playbooks/backups.yml`:
  `pons-backup` and its timers on `workers`, which copy every database of the target to its R2 store from 02:00 UTC
  and report to their outside checks; prod's also run the restore drill on the 1st of each month. It shows a preview
  and waits for approval for `prod`. `start` runs a job now (`mysql`, `postgres`, `restore-drill`, or on staging
  `postgres-staging-failure`, a rehearsed failure); `proof` shows the stores refuse an overwrite, a delete and the
  other target's key; `drill: skip-postgres-staging` stops staging's AI database job to test the missed-copy alert.
- **`restore`** puts one copy (`copy`: `latest` or a name its preview lists) of one `database` into `into`, an empty
  database the `databases` workflow made, and checks every table's rows. Its preview lists the copies; prod and
  shared wait for approval ([runbook](docs/runbook.md#backup-restore-lost)).

Releasing apps ([runbook](docs/runbook.md); the design is spec 006):

- **`deploy`** runs one environment's apps from `environments/<env>/versions.yml` (the exact image, by digest) and
  `config.yml` (how each app runs): it shows what would change, logs in to the registry, runs the migrations before
  the switch, waits for every container to be healthy and checks each API through Caddy. Staging deploys by itself
  when its files change on `main`. Prod is started by hand from `main`: a preview, the owner's approval, then the same
  commit, and only digests staging has run. Rolling back is reverting the version change and deploying again. `proof`
  (staging) shows staging cannot reach prod's API or database.
- **`release-merge`** merges fabrica's release bot's pull request once `checks` passes, only if it changes
  `environments/staging/versions.yml` and nothing else (`environments/release.yml`), then starts the staging deploy.

Runs that change the same servers never overlap: they wait in one queue, and jobs that wait for approval take a run
lock on the servers instead, so a prod deploy waiting for the owner never holds up staging.

Every day at 08:23 UTC, **`drift`** compares production with the repository, the server base, the monitoring, the
databases, the caches, the backup jobs and the apps (and that every image a version file names can still be fetched), and opens an issue labelled
`drift` for the owner if they differ ([runbook](docs/runbook.md#servers-differ)).

## Versions

To change a Python version, edit `requirements.in` or `requirements-dev.in` and run the command at the top
of the matching `.txt` file. Other tools are pinned in `scripts/install-tools.sh`.
