# Research: Databases and Users

Decisions for [plan.md](plan.md). Each names the problem it solves (Constitution XI). Points that only a real run can
settle are in the verify list at the end.

## R1. Where the setup runs, and with what

**Decision**: one playbook, `playbooks/databases.yml`, one role, `databases`. It runs on `workers`: the MySQL tasks
use the MySQL modules (`ansible.mysql`, where `community.mysql`'s moved; corrected at implementation) from `workers` (it can reach `10.10.2.20:3306`; CI and laptops cannot), and the
PostgreSQL tasks use `community.postgresql` modules over the database server's local socket. `workers` gets the
modules' client libraries from Ubuntu's own packages (`python3-pymysql`, `python3-psycopg2`); `app` gets
`python3-pymysql` and `python3-psycopg2` too, for the refusal proofs (R10).

**Rationale**: the modules are idempotent and report changes the way every other run here does, so "a second run
changes nothing" is checked by the existing `scripts/run_report.py`. Ubuntu's packages follow the server's own
security updates (spec 002).

**Alternatives**: a `mysql` client container per run (no idempotence, output to parse by hand); running from CI
(cannot reach MySQL).

## R2. Where the generated passwords live: one encrypted file per login

**Decision**: each password is its own SOPS file, `secrets/<env>/<engine>/<login>.sops.yaml`, holding one key,
`password`. For example `secrets/prod/mysql/lumen_prod.sops.yaml`, `secrets/staging/postgres/ai_staging.sops.yaml`,
`secrets/shared/mysql/keycloak.sops.yaml`. `.sops.yaml` gets one rule per environment for these paths, with the same
two recipients as that environment's main file. `scripts/check_secrets.py` accepts them under the same tests.

**Rationale**: the owner chose (spec FR-012) that a workflow encrypts each new password with the environment's
**public** key only. SOPS cannot add a value to an existing file without a private key: every file has one data key,
and only a private key opens it. A new file needs only the public keys. A file per login also gives a review diff of
exactly one new file per password, and leaves every existing secret untouched.

**Constitution**: Principle V and the Technical Constraints say app secrets live in `secrets/<env>.sops.yaml` only.
This layout keeps the rule's purpose (one environment's key per file, encrypted, in the repository) but not its
letter. The delivery's first PR amends the constitution (1.2.0, MINOR: a section widened) to read
"`secrets/<env>.sops.yaml` and `secrets/<env>/**/*.sops.yaml`". Recorded in plan.md, Complexity Tracking.

**Alternatives**: a job in each GitHub environment that opens the environment's file with its private key, adds the
value and writes it back (needs the private key, so prod and shared need approval just to generate; SOPS re-encrypts
every value, so the diff hides which one was added); the OCI Vault (a terra change per password; terra holds no app
secrets).

## R3. The `passwords` workflow

**Decision**: `.github/workflows/passwords.yml`, started by hand from `main` only, with one optional input,
`product`. It runs in no GitHub environment and holds no secret. With `permissions: contents: write` it:

1. checks out `main`;
2. with a product given, adds it to `environments/products.yml` (R12) and refuses an invalid or existing name;
3. runs `scripts/passwords.py`, which lists every login the data model needs for the products listed, and for each
   one whose file is missing, generates a password and writes the encrypted file;
4. commits the new files and the list change to a new branch `passwords/<run number>` and pushes it;
5. writes to the job summary the files it added (names only) and the link to open the pull request.

The owner opens the pull request from that link. `scripts/passwords.py` generates 40 characters from `A–Z a–z 0–9`
with Python's `secrets` module (about 238 bits), and hands the value to `sops encrypt` on its standard input with
`--filename-override` set to the target path, so `.sops.yaml` picks the recipients. The value is never an argument,
an environment variable, a file in plain text, or printed. The script prints only paths.

**Rationale**: the plain password exists only in the memory of two processes on a disposable runner (FR-012), and
the review is the usual pull request. The workflow pushes a branch rather than opening the pull request itself,
because a pull request opened with the workflow token does not start `checks`, which `main` requires
(`docs/github-settings.md`); one the owner opens does. The alphabet avoids characters that need quoting in a
connection string, a shell or YAML.

**Alternatives**: opening the pull request with a GitHub App token (a new credential to hold and rotate, for one
click saved); generating on the server during the run (the run would then also write to the repository).

## R4. MySQL logins and rights

**Decision**:

| Login | Rights | Host part | Connection cap |
|---|---|---|---|
| `<p>_prod`, `<p>_staging` | `ALL PRIVILEGES ON <login>.*` (no `GRANT OPTION`) | `10.10.0.0/255.255.0.0` | prod 20, staging 5 |
| `keycloak` | `ALL PRIVILEGES ON keycloak.*` | `10.10.0.0/255.255.0.0` | 15 |
| `backup_prod` | `SELECT, SHOW VIEW, TRIGGER, EVENT, LOCK TABLES` on each prod database and `keycloak` | `10.10.0.0/255.255.0.0` | 2 |
| `backup_staging` | the same on each staging database | `10.10.0.0/255.255.0.0` | 2 |
| `metrics` | `PROCESS, REPLICATION CLIENT` globally, `SELECT ON performance_schema.*` | `10.10.0.0/255.255.0.0` | 3 |

Every login `caching_sha2_password` (the server's default). `REQUIRE SSL` is not set yet (V2). Databases `utf8mb4`, collation `utf8mb4_0900_ai_ci`; `keycloak`
`utf8mb4_bin`, as Keycloak asks. Rights are set exactly (`append_privs: false`), so a right added by hand is removed
by the next run (FR-022). Passwords are set on creation only (`update_password: on_create`, FR-014); a deliberate
change uses the runbook's `database-password-change`, which passes the login's name to force it.

**Rationale**: `app` is in the app subnet (10.10.1.137) and `workers` in the data subnet (10.10.2.35, terra proof
0004), and containers leave through their server's address. The private network `10.10.0.0/16` covers both and nothing
outside it; terra's `mysql` security group narrows it to the two servers. Corrected on 2026-12-21: an earlier draft
said `10.10.1.%`, which would have shut `workers` out. The host
part cannot tell prod from staging, since both run on the same servers: passwords and rights do that. `ALL` on a
database excludes creating logins and granting. The backup rights are what `mysqldump --single-transaction
--no-tablespaces` needs. `PROCESS` lets the metrics login read storage sizes from `INNODB_TABLESPACES` and the
connection list without reading any row of app data (R8).

**Alternatives**: `%` as host (wider than needed); one backup login for both (forbidden: Constitution V).

## R5. The AI database server

**Decision**: image `pgvector/pgvector` for PostgreSQL 18 (pgvector 0.8), by index digest, checked for arm64. A Compose
project `databases` in `/opt/pons/databases` on `workers`, one service `postgres`:

- `mem_limit: 1g`; `shared_buffers=256MB`, `effective_cache_size=640MB`, `work_mem=4MB`,
  `maintenance_work_mem=64MB`, `max_connections=40`, `max_parallel_workers_per_gather=0` (one core), `shm_size: 128m`.
- Ports `127.0.0.1:5432` and `<workers' private address>:5432`, the address read from facts at run time.
- Its socket folder `/opt/pons/databases/socket` bind-mounted, owned by the container's `postgres` user, mode 0700.
- `pg_hba.conf` from the repository: `local all postgres trust` (socket only), then one `host <db> <login>
  <networks> scram-sha-256` line per login and the database it may open, then `host all all all reject`.
  `<networks>` is `10.10.1.0/24` and Docker's private range `172.16.0.0/12` (containers on `workers`, and the
  collector through the published port; verify list V3).
- The extension `vector` created in `ai_prod` and `ai_staging`; `CONNECT` revoked from `PUBLIC` on every database;
  `public` schema owned by the database's own login.
- Health check `pg_isready`; `restart: unless-stopped`; data in the volume `databases_postgres`.
- `pons_expected_container{project="databases",service="postgres"}` written to `/var/lib/pons/metrics/`, so spec
  003's `ServiceDown` covers it.

**The administrator is root on `workers`**: setup connects as `postgres` over the socket, which only root and the
container can open. No administrator password exists to generate, store or leak. Spec FR-015 is updated to say so.

**Rationale**: the image ships pgvector built for arm64; PostgreSQL 18 is supported until 2030. The memory settings fit
1 GB with headroom for 40 connections. `pg_hba.conf` binds each login to its own database before any grant is
checked, a second wall. With no superuser password, the staging run can create staging logins without holding
anything that opens prod (R6).

**Alternatives**: a superuser password in the prod file (the staging run could then not create its own logins, or
would need it, which would let staging open prod); `trust` over TCP (anyone on the server could log in).

## R6. Which run does what, and with which key

| Target (GitHub environment) | Reads | Changes |
|---|---|---|
| `prod` (owner's approval) | `secrets/prod/**`, `pons-mysql-admin` | The AI database server; MySQL `<p>_prod`, `backup_prod`, `metrics`; PostgreSQL `ai_prod`, `backup_prod`, `metrics` |
| `staging` | `secrets/staging/**`, `pons-mysql-admin` | MySQL `<p>_staging`, `backup_staging`; PostgreSQL `ai_staging`, `backup_staging`. Needs the server running: run `prod` first |
| `shared` (owner's approval) | `secrets/shared/**`, `pons-mysql-admin` | MySQL `keycloak` |
| `uat` | nothing; throwaway passwords made in the run's memory | The AI database server and its firewall rule on uat, with the logins `ai_prod` and `ai_staging`; no MySQL (unreachable) |

Every run creates the databases it owns. The preview runs in `staging` in check mode, reads the admin login and no
age key, and shows databases, logins and rights to add or change (never a value).

**Rationale**: each job holds one environment's key (FR-016). The MySQL administrator is the same for all, and the
`staging` environment can already read it (it holds the same cloud identity as `prod`, `docs/github-settings.md`),
so no new exposure. The admin password is used only by `databases.yml` (Constitution V; brief 10 adds the rotation).

## R7. The MySQL administrator login

**Decision**: read `pons-mysql-admin` from the prod vault by name with `scripts/read_secret.py`, as spec 003 reads its
secrets. Its value is `{"username": "dbadmin", "password": ...}` (terra `modules/mysql/main.tf`). Every task that
uses it is `no_log`; it is passed to modules as parameters, never on a command line; nothing writes it to a file on
the server.

## R8. Database metrics and alerts

**Decision**: the collector on `workers` (Alloy) runs its built-in MySQL and PostgreSQL exporters
(`prometheus.exporter.mysql`, `prometheus.exporter.postgres`) and sends their metrics with everything else. The two
connection strings are files in `/opt/pons/monitoring/databases/`, mode 0600 root, written by the monitoring role from
`secrets/prod/{mysql,postgres}/metrics.sops.yaml` and read by Alloy with `local.file` marked secret. Rules in
`roles/monitoring/files/rules/databases.yml` with `promtool` tests:

| Alert | Condition | For | Severity | Runbook |
|---|---|---|---|---|
| `DatabaseDown` | `mysql_up == 0` or `pg_up == 0` | 5m | critical | `database-down` |
| `DatabaseConnectionsHigh` | connections / limit > 0.80 | 10m | warning | `database-connections` |
| `DatabaseConnectionsFull` | connections / limit > 0.95 | 5m | critical | `database-connections` |
| `MySQLStorageHigh` | stored bytes / 50 GiB > 0.80 | 15m | warning | `mysql-space` |
| `MySQLStorageFull` | stored bytes / 50 GiB > 0.90 | 5m | critical | `mysql-space` |
| `AIDatabaseFillsDisk` | AI data is growing and `workers`' free disk reaches 0 within 7 days at the 24-hour rate | 1h | warning | `postgres-space` |
| `DatabaseMetricsMissing` | no `mysql_up` or no `pg_up` from `workers` | 10m | warning | `database-metrics-missing` |

MySQL's stored bytes are the sum of `INNODB_TABLESPACES` sizes (the exporter's `info_schema.innodb_tablespaces`
collector, which needs `PROCESS`, not rights on data). 50 GiB is terra's fixed size, a constant in the rule with a
comment. Labels: `server`, `engine` (`mysql`, `postgres`) and `database` (bounded by the product list). The
`ServiceDown` alert of spec 003 already covers the `postgres` container.

**Rationale**: no new container and no new memory line (XI, VIII): the exporters are part of the collector that
already runs. Spec's memory impact and SC-011 are updated to say so. terra's `prod-mysql-storage` alarm at 70% and
`mysql-unreachable` remain an earlier warning by a route that does not depend on this monitoring.

**Alternatives**: `mysqld_exporter` and `postgres_exporter` containers (about 128 MB more for the same metrics); OCI
Monitoring metrics through a cloud credential on the server (the servers hold none, by design).

## R9. Firewall: only `app` may reach the AI database

**Decision**: the firewall role's `forwarded` chain gets, above the "from another machine to a container" drop, one
line per address in `database_clients`: `ip saddr <address> tcp dport 5432 accept`. `role_workers.yml` sets
`database_clients` to `app`'s private address from facts (as `monitoring_senders`); `role_uat.yml` to uat's own
network, so the uat test covers the rule. Default: empty. The published port lives on the private address, never on
`0.0.0.0`.

**Rationale**: a port Docker publishes passes the `forwarded` chain, not `incoming`; the drop already refuses every
other machine. dev and uat have no network path to prod at all (terra); this is a second wall.

## R10. Proving the refusals

**Decision**: a playbook `playbooks/databases-proof.yml`, started from the `databases` workflow with `proof: true`.
For the run's target, from `app` and from `workers`, as each login of that target: create, write, read and drop a
table `pons_proof` in its own database, then try to open every other database on both servers and expect a refusal.
The staging proof includes every prod database, `keycloak` and `ai_prod`. It holds only its own environment's
passwords: a refusal needs none of the other's.

dev and uat are proved by the existing `connect` workflow, which runs per target with that target's own credentials:
for the `uat` and `dev` server sets its playbook tries a TCP connection to `10.10.2.20:3306` and to `workers`' private
address on 5432, and expects no answer within 10 seconds. That address is terra's output `server_private_ips`,
copied by PR into `inventory/group_vars/all.yml` (`prod_private_addresses`), because a dev run cannot read prod's
facts.

The job summary lists each pair and its result, names only.

## R11. Drift

**Decision**: `scripts/compare.sh` adds `playbooks/databases.yml` for targets on production's servers. In check mode
the playbook reads the actual databases, logins and rights with the administrator login and compares them with the
data model for **all** targets (it needs no age key: it compares names and rights, not passwords). Every difference,
including a login or database the repository does not know, shows as a changed task named after it. `drift` waits
for the delivery's last PR, as in spec 003.

## R12. The product list

**Decision**: `environments/products.yml`, one list, `products:`. It starts empty, and the first `passwords` run
adds `lumen` with its files, so the list and its passwords always arrive in one pull request. Not under `inventory/`, so adding a product
is not a server-level change and needs no uat run. `checks` refuses a name that does not match `^[a-z][a-z0-9]{1,19}$`
(it becomes `<p>_staging`, within MySQL's 32-character limit, and has no `_` that would blur the split), a listed
product without its two password files, and a password file that no listed login needs.

Removing a product from the list removes nothing: the run lists the logins and databases named `*_prod` or
`*_staging` that the list no longer has, as "kept, not listed" in the summary (FR-020).

## R13. Connection caps

**Decision**: the caps in R4 and, on PostgreSQL, `ai_prod` 15, `ai_staging` 5, backup logins 2 each, `metrics` 3
(`CONNECTION LIMIT`), with 3 reserved for the administrator. The run reads MySQL's `max_connections` and stops if the
caps plus 10 for the administrator exceed it.

**Rationale**: staging cannot take the connections prod needs (spec edge case), and the alert thresholds (80%, 95%)
mean something.

## R14. Logins in the files but not in MySQL, and the reverse

- A password file whose login is missing in the database: the run creates the login with that password.
- A login in the database that the repository expects, whose file is missing: impossible past `checks` (R12); if it
  happens anyway, the run stops before changing anything (FR-024).
- A login in the database the repository does not know: reported by the run and by `drift`, never dropped (spec
  assumption).

## R15. uat

**Decision**: `scripts/uat-test.sh` adds a run of `playbooks/databases.yml` with target `uat` twice (the second must
change nothing), then a reboot check of the AI database. With target `uat`, the playbook generates throwaway passwords
in memory, sets up the server and the logins `ai_prod` and `ai_staging`, and skips MySQL. `uat-after.yml` checks the
firewall rule.

## Verify list (settled by the first real runs)

- **V1**: MySQL.Free's `max_connections`, and whether `dbadmin` may grant `PROCESS` and `REPLICATION CLIENT`
  (HeatWave restricts some global rights). If not, the metrics login drops what it may not have, and storage comes
  from what remains visible; the alert table is corrected.
- **V2**: `REQUIRE SSL` for every login. Decided at implementation (2026-12-21) to leave it out of PR 4: the MySQL
  modules turn TLS on only when given a CA certificate, and the managed MySQL's CA is not in the repository, so the
  run's own login checks would be refused. pons's own connections still use TLS, without checking the certificate
  (the modules' `check_hostname: false`; the exporter's `tls=skip-verify`), and stay inside the private network. Revisit with brief 8, when
  apps connect: read the server's CA, then require TLS per login.
- **V3**: the source address PostgreSQL sees for connections from containers on `workers` and from the collector,
  so `pg_hba.conf` lists exactly the networks needed.
- **V4**: the pgvector image digest is a multi-architecture index with `linux/arm64`.
- **V5**: `ansible.mysql.mysql_user` with `update_password: on_create` reports no change on a second run for
  `caching_sha2_password` logins.
- **V6**: Alloy's memory, with the two exporters added, stays within its 192 MB limit (measured after a week).
