# Data Model: Databases and Users

What the setup creates and checks. Names are exact; `<p>` is each name in `environments/products.yml`. Rights and
caps come from [research.md](research.md) R4, R5 and R13.

## Product

| Field | Rule |
|---|---|
| name | `^[a-z][a-z0-9]{1,19}$`, unique; day one: `lumen` |

Gives: databases and logins `<p>_prod`, `<p>_staging` on MySQL, and their two password files. Removing it from the
list keeps everything (reported as "kept, not listed").

## Database

| Name | Engine | Environment | Owner login | Created by target |
|---|---|---|---|---|
| `<p>_prod` | MySQL | prod | `<p>_prod` | prod |
| `<p>_staging` | MySQL | staging | `<p>_staging` | staging |
| `keycloak` | MySQL | shared (counts as prod for backups) | `keycloak` | shared |
| `ai_prod` | PostgreSQL, extension `vector` | prod | `ai_prod` | prod |
| `ai_staging` | PostgreSQL, extension `vector` | staging | `ai_staging` | staging |

Never dropped by a run. Dropping one is a separate change agreed with the owner after a fresh dump (Constitution VII).

## Login

| Login | Engine | Kind | May open | Cap | Password file |
|---|---|---|---|---|---|
| `<p>_prod` | MySQL | app | `<p>_prod` (all rights) | 20 | `secrets/prod/mysql/<p>_prod.sops.yaml` |
| `<p>_staging` | MySQL | app | `<p>_staging` (all rights) | 5 | `secrets/staging/mysql/<p>_staging.sops.yaml` |
| `keycloak` | MySQL | service | `keycloak` (all rights) | 15 | `secrets/shared/mysql/keycloak.sops.yaml` |
| `backup_prod` | MySQL | read-only | every `*_prod` and `keycloak`, read | 2 | `secrets/prod/mysql/backup_prod.sops.yaml` |
| `backup_staging` | MySQL | read-only | every `*_staging`, read | 2 | `secrets/staging/mysql/backup_staging.sops.yaml` |
| `metrics` | MySQL | read-only | server health only; no app data | 3 | `secrets/prod/mysql/metrics.sops.yaml` |
| `ai_prod` | PostgreSQL | app | `ai_prod` (owner) | 15 | `secrets/prod/postgres/ai_prod.sops.yaml` |
| `ai_staging` | PostgreSQL | app | `ai_staging` (owner) | 5 | `secrets/staging/postgres/ai_staging.sops.yaml` |
| `backup_prod` | PostgreSQL | read-only | `ai_prod`, read | 2 | `secrets/prod/postgres/backup_prod.sops.yaml` |
| `backup_staging` | PostgreSQL | read-only | `ai_staging`, read | 2 | `secrets/staging/postgres/backup_staging.sops.yaml` |
| `metrics` | PostgreSQL | read-only | `pg_monitor`; database `postgres` only | 3 | `secrets/prod/postgres/metrics.sops.yaml` |
| `dbadmin` | MySQL | administrator (terra's) | everything | none | vault `pons-mysql-admin`, never in the repository |
| `postgres` | PostgreSQL | administrator | everything, over the local socket only, as root on `workers` | reserved 3 | none: no password exists |

**Rules**

- MySQL logins: host `10.10.0.0/255.255.0.0` (the private network), `caching_sha2_password`, rights set exactly.
  `REQUIRE SSL` waits for brief 8 (research.md V2).
- PostgreSQL logins: one `pg_hba.conf` line each, for their own database only; `CONNECT` revoked from `PUBLIC`.
- No login has `GRANT OPTION`, `CREATE USER`, `SUPER`, `CREATEROLE` or `CREATEDB`.
- No read-only login may open both a prod and a staging app database (`checks` tests the table above).
- A login unknown to this table, found on a server, is reported, never dropped.

**States of a login** (per run):

```text
absent ──(file present)──▶ created with the file's password
present, rights differ ──▶ rights set to the table (changed)
present, rights equal ──▶ unchanged
expected, file missing ──▶ run stops before any change (FR-024)
present, not expected ──▶ reported ("unknown") / ("kept, not listed" if it matches *_prod or *_staging)
```

## Password file

| Field | Rule |
|---|---|
| path | `secrets/<env>/<engine>/<login>.sops.yaml`, `<env>` in `staging`, `prod`, `shared`; `<engine>` in `mysql`, `postgres` |
| content | one key, `password`, 40 characters `[A-Za-z0-9]`, encrypted |
| recipients | that environment's key and the owner's recovery key (`.sops.yaml`) |
| made by | the `passwords` workflow only (research.md R3) |
| changes | never by a run; deliberately by `database-password-change` |

## Alert

Seven rules in `roles/monitoring/files/rules/databases.yml` ([contracts/alerts.md](contracts/alerts.md)). Labels:
`severity`, `server`, `engine`, `database` where it applies. Annotation `runbook` names an existing entry.

## Expected service

`pons_expected_container{project="databases",service="postgres"} 1` on `workers`, in
`/var/lib/pons/metrics/databases.prom` (spec 003 data model).
