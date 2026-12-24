# Data Model: Backups and Restore Drill

What exists, where, and the rules each obeys. Built from [spec.md](spec.md) and [research.md](research.md). The
databases and logins come from `scripts/databases_model.py` (spec 004), which this work extends; nothing here is a
second list.

## Backup job

One scheduled unit on `workers` with one outside check. The set of databases comes from the model (FR-002).

| Job | Target that installs it | Engine | Databases | Store | Heartbeat key | Timer (UTC) |
|---|---|---|---|---|---|---|
| `mysql-prod` | prod | MySQL | every `<product>_prod`, `keycloak` | prod | `mysql_prod` | daily 02:00 |
| `mysql-staging` | staging | MySQL | every `<product>_staging` | staging | `mysql_staging` | daily 02:30 |
| `postgres-prod` | prod | PostgreSQL | `ai_prod` | prod | `postgres_prod` | daily 02:45 |
| `postgres-staging` | staging | PostgreSQL | `ai_staging` | staging | `postgres_staging` | daily 03:00 |
| `restore-drill` | prod | both | the prod jobs' databases | prod (read) | `restore_drill` | the 1st, 10:00 |

**Rules**

- Every database of the model whose environment is `prod`, `shared` or `staging` is in exactly one dump job; the
  repository checks refuse a model where one is not (FR-002).
- A job reads through `backup_<env>` (spec 004) of its own environment only.
- A job reports success only when every database it covers has both objects stored (FR-008).
- Units: `pons-backup-<job>.service` (oneshot, `MemoryMax=256M`) and `pons-backup-<job>.timer` (`Persistent=true`).

**States of one run**: `waiting` (for the lock, at most 2 h) → `dumping` (database by database) → `stored` or `failed`
per database → `reported` (all stored: success sent) or `failed` (any failed: `/fail` sent, exit 1). A run that is killed
leaves no success, so its silence is the alert.

## Backup (object pair)

| Field | Value |
|---|---|
| Copy | `<engine>/<database>/<YYYYMMDDTHHMMSSZ>.sql.zst` |
| Manifest | the same name with `.json` |
| Store | `ai-backups-prod` for `prod` and `shared` databases; `ai-backups-staging` for `staging` ones |
| Life | prod: locked 30 days, then expires; staging: expires after 7 days. Both terra's rules |

**Rules**: the name is new (checked before upload, refused by `--immutable`, and by the lock in prod). Nothing in the
repository deletes or replaces an object (FR-014). A copy without its manifest does not count.

## Manifest

JSON, written by `pons-backup` after the copy is stored. Holds no data from the database beyond names and counts.

| Field | Meaning |
|---|---|
| `format` | `1` |
| `engine`, `database`, `environment` | what was copied; `keycloak` has environment `shared`, store prod |
| `taken_at` | UTC start of the dump, as in the name |
| `object`, `sha256`, `compressed_bytes`, `plain_bytes` | the copy and how to check it after download |
| `collation` | MySQL only: the database's default collation, used to create a restore target |
| `tables` | `{ "<schema.>table": rows }`, counted from the dump's own lines (research.md R3) |
| `views` | names of views seen in the dump (no counts) |
| `client`, `server` | versions |
| `duration_seconds` | the dump's time |

## Login and database additions (in `scripts/databases_model.py`)

| Name | Engine | Kind | Rights | Cap | Password file |
|---|---|---|---|---|---|
| `drill_prod` | MySQL | drill | `ALL` on each `<db>_drill`, for every prod MySQL database and `keycloak` | 2 | `secrets/prod/mysql/drill_prod.sops.yaml` |
| `drill_prod` | PostgreSQL | drill | `CREATEDB`; `pg_hba.conf`: `postgres` and `ai_prod_drill` only | 2 | `secrets/prod/postgres/drill_prod.sops.yaml` |

- Scratch databases: `<db>_drill` (`lumen_prod_drill`, `keycloak_drill`, `ai_prod_drill`). They exist only during a
  drill or after an inspection restore. The model lists them per engine under `scratch`, so the daily comparison knows
  them; the setup never creates them.
- No staging login has a right on, or a `pg_hba.conf` line for, a scratch database.
- `drill` joins the reserved product names.
- The two logins exist in the model only once `environments/backups.yml` says `drill_logins: true`. Only the
  `passwords` workflow sets it, with `drill_logins: true`, in the same pull request that adds their two password
  files, because the repository checks refuse a listed login without its file (research.md R7).
- uat: a throwaway `drill_prod` PostgreSQL login, as spec 004's uat logins.

## Drill switch (`environments/backups.yml`)

```yaml
drill_logins: false
```

| Rule | |
|---|---|
| Value | `true` or `false`; anything else is refused by the repository checks |
| Changed by | the `passwords` workflow only, once, from `false` to `true`, with the two password files |
| Effect | `true` adds the two `drill_prod` logins to the model, so `databases` makes them and `check_secrets.py` expects their files |

## Replacement number (`environments/replaced.yml`)

```yaml
# A database replaced by a restore (runbook backup-restore-damaged). <database>: <number>.
replaced: {}
```

| Rule | |
|---|---|
| Key | a database name of the model (`lumen_prod`, `keycloak`, `ai_prod`, ...) |
| Value | an integer ≥ 2; may only grow |
| Effect | the model names that database `<database>_<n>`; its login, backup job and scratch name follow (`lumen_prod_2`, `lumen_prod_2_drill`); the old database leaves the model and is reported, its rights removed |
| Checks | the repository checks refuse an unknown key, a non-integer, a number that went down, and a name above MySQL's 64 characters |

## Files on `workers`

| Path | Mode | Holds | Written by |
|---|---|---|---|
| `/usr/local/sbin/pons-backup` | 0755 root | the script | `backups`, either target |
| `/etc/pons/backups/<job>.json` | 0644 root | the job's databases, engine, store name, image digests, which `<env>` folder | the job's target |
| `/etc/pons/backups/<env>/` | 0700 root | that environment's credentials | the env's target |
| `.../<env>/store.env` | 0600 | rclone's R2 settings: key id, secret, endpoint, bucket | the env's target, from `pons-r2-backup-<env>` |
| `.../<env>/mysql.cnf` | 0600 | `[client]` user and password of `backup_<env>` (and, prod, a `[client_drill]` group for `drill_prod`, read with `--defaults-group-suffix=_drill`) | the env's target |
| `.../<env>/postgres.pgpass` | 0600 | the same for PostgreSQL | the env's target |
| `.../<env>/heartbeat-<key>` | 0600 | one address | the env's target |
| `/var/lib/pons-backup/work/` | 0700 root | a dump or a download, only while a job runs; removed at its end | `pons-backup` |
| `/var/lib/pons/metrics/backup-<job>.prom` | 0644 | the job's metrics (research.md R10) | `pons-backup` |

A preview compares each file's presence, owner and mode, and the content of every file without a secret; it reads no
secret (as spec 004's preview).

## Metrics

See [contracts/alerts.md](contracts/alerts.md). Labels: `backup` ∈ the five jobs, `database` ∈ the model's names, `store` ∈
{`prod`, `staging`}.
