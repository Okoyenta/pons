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
- **`passwords`** makes the database passwords the repository lacks, with public keys only, and pushes a branch for
  a pull request. `product` adds a product; `renew` makes one engine's passwords again, only before its logins
  exist ([runbook](docs/runbook.md#database-product-add)).

Every day at 08:23 UTC, **`drift`** compares production with the repository, the server base, the monitoring and the
databases,
and opens an issue labelled
`drift` for the owner if they differ ([runbook](docs/runbook.md#servers-differ)).

## Versions

To change a Python version, edit `requirements.in` or `requirements-dev.in` and run the command at the top
of the matching `.txt` file. Other tools are pinned in `scripts/install-tools.sh`.
