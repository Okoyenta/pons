# Role `databases`

Databases and logins (spec 004). Run by `playbooks/databases.yml` from the `databases` workflow, on `workers`, for
one target at a time; on uat by `scripts/uat-test.sh`.

## What it sets up

| Target | The AI database server | AI database (PostgreSQL) | Managed MySQL |
|---|---|---|---|
| `prod` | the Compose project `databases` (`postgres`, pgvector), its expected-container file | `ai_prod`, its login, `backup_prod`, `metrics` | `<product>_prod` for each product, its login, `backup_prod`, `metrics` |
| `staging` | - | `ai_staging`, its login, `backup_staging` | `<product>_staging`, its login, `backup_staging` |
| `shared` | - | - | `keycloak` and its login |
| `uat` | the project, as on prod | `ai_prod` and `ai_staging` with throwaway passwords | - |

Who may open what, each login's cap and its password file come from `scripts/databases_model.py`, which reads
`environments/products.yml`. Every run then:

- reports logins and databases the repository does not know ("kept, not listed" for `*_prod` and `*_staging`,
  otherwise "unknown"); it never drops one;
- logs in as every login it manages (FR-031).

A preview (check mode) runs the same tasks for the targets it covers, with no password: each difference from the
model shows as a changed task.

## Passwords and the administrator

- Passwords come from `secrets/<target>/<engine>/<login>.sops.yaml`, opened on the runner with the target's own age
  key (`playbooks/tasks/database-passwords.yml`). They are set when a login is made and never changed by a run
  (runbook `database-password-change`).
- The managed MySQL's administrator is `pons-mysql-admin` from the vault, read on the runner and used from `workers`
  only for this setup.
- The AI database has no administrator password. The setup logs in as `postgres` over a socket in
  `/opt/pons/databases/socket`, folder mode 0700 and socket mode 0700, so only root and the database itself can use
  it; `pg_hba.conf` trusts nothing else. Accepted risk (plan.md Complexity Tracking): root on `workers` is the AI
  database's administrator, as it already is of every container there.

## Files

| On `workers` | What |
|---|---|
| `/opt/pons/databases/compose.yml` | the project: image by digest, `mem_limit` 1 GB, ports on `127.0.0.1` and the private address |
| `/opt/pons/databases/postgresql.conf` | settings sized for 1 GB |
| `/opt/pons/databases/pg_hba.conf` | each login to its own database only, from app's subnet and Docker's range |
| `/opt/pons/databases/socket/` | the setup's socket |
| `/var/lib/pons/metrics/databases.prom` | `postgres` must run (spec 003's `ServiceDown`) |

MySQL connections use TLS without checking the certificate, whose CA is not in the repository (research.md V2).
Logins do not yet require TLS.

## Drill

`drill: postgres-down` (prod only) stops the container after the run; the next run with `drill: none` starts it again
(quickstart.md, SC-009).
