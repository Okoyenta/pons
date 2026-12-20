# Contract: the monitoring workflow and playbook

## Workflow `.github/workflows/monitoring.yml`

`workflow_dispatch` only, from `main` (the `prod` environment allows no other branch).

| Input | Values | Default | Effect |
|---|---|---|---|
| `drill` | `none`, `service-down`, `sender-stopped`, `mail-broken`, `rebuild` | `none` | research.md R16; `none` undoes any drill |
| `test_mail` | boolean | `false` | after the run, post one `TestAlert` to Alertmanager (after a rotation, FR-026) |

Jobs, as `server.yml`:

| Job | Environment | Queue | Does |
|---|---|---|---|
| `preview` | `staging` | `servers-prod` | `scripts/run-playbook.sh staging playbooks/monitoring.yml --check --diff`; secret tasks skipped |
| `apply` | `prod` (owner approves) | `servers-prod` | `scripts/run-playbook.sh prod playbooks/monitoring.yml --diff`, with `SOPS_AGE_KEY`; run report in the job summary |

`run-name` names the drill when one is chosen, so the run list shows which runs changed prod on purpose.

## Playbook `playbooks/monitoring.yml`

1. Import `expected-servers.yml`.
2. Refuse any target but `prod`, or `staging` in check mode; refuse a `drill` value not in the list.
3. On `localhost`, not in check mode, `no_log`: read `pons-alert-mail-smtp` and `pons-betterstack-heartbeat` by name
   (`scripts/read_secret.py prod <name>`); decrypt `secrets/prod.sops.yaml`.
4. `hosts: all`, `serial: 1`, sorted (`app` before `workers`), `any_errors_fatal`: import role `monitoring`.
5. In the role: expected files; on `workers`, secret files (`no_log`, `diff: false`, skipped in check mode), configs,
   rules, dashboards; Compose project `monitoring` up; wait for health; checks (data from every production server
   present, `Watchdog` firing, Grafana healthy); drill steps; `test_mail`.

## Secret handling in the run

| Value | From | In the run | On the server |
|---|---|---|---|
| SMTP host, port, from, user, password | vault | `no_log` fact | `secrets/alertmanager.yml`, mode 0400, Alertmanager's user |
| Heartbeat address | vault | `no_log` fact | the same file |
| Owner's address | SOPS | `no_log` fact | the same file |
| Grafana admin password | SOPS | `no_log` fact | `grafana.env`, mode 600, root |

Built as one secret file: `secrets/alertmanager.yml` holds the mail login, the owner's address and the heartbeat
address. Alertmanager treats the password and the webhook address as secrets and prints `<redacted>` for them;
`tests/test_alertmanager_log_safety.py` proves it against the pinned binary.

`scripts/read_secret.py` prints the secret's JSON to its standard output only (captured by a `no_log` task), never
writes a file, and its errors name the secret and the cloud's status, never a value. A test runs it against a fake
client, as `tests/test_read_access_token.py` does.

## Exit and report

Same as `server.yml`: 0 succeeded on every expected server, 1 failed, 2 wrong usage. The job summary carries
`scripts/run_report.py`'s summary of changed tasks, never their arguments.
