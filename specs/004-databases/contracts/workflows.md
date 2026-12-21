# Contract: the passwords and databases workflows, and their playbooks

## Workflow `.github/workflows/passwords.yml`

`workflow_dispatch` only; the job refuses any ref but `refs/heads/main`. No GitHub environment, no secret.
`permissions: contents: write` on this job only.

| Input | Values | Default | Effect |
|---|---|---|---|
| `product` | empty, or a new name matching `^[a-z][a-z0-9]{1,19}$` | empty | adds the product to `environments/products.yml` first |

Steps: checkout `main` → set up tools (`sops`, `age`) → `scripts/passwords.py [--add <product>]` → commit to branch
`passwords/<run number>` → push → job summary: the files added (paths only) and the link
`https://github.com/<repo>/compare/main...passwords/<run number>?expand=1`.

With nothing to add, it pushes nothing and says so. It never prints, logs or uploads a password.

### `scripts/passwords.py`

```text
usage: scripts/passwords.py [--add <product>] [repository folder]
exit 0: done (prints each file added, or "nothing to add")   1: a sops failure (its stderr, which holds no value)
exit 2: wrong usage, invalid or existing product name
```

For every login in data-model.md "Login" with a password file, for the products listed: if the file is missing,
generate 40 characters with `secrets.choice` and run `sops encrypt --input-type yaml --output-type yaml
--filename-override <path> /dev/stdin` with `password: <value>` on standard input, writing standard output to
`<path>`. The value is never an argument, an environment variable or a plain-text file, and the variable is dropped
after use. Tested in `tests/test_passwords.py` (a stub `sops`): no value on any output stream, nothing in plain text on
disk, the exact set of files, recipients from `.sops.yaml`.

## Workflow `.github/workflows/databases.yml`

`workflow_dispatch` only, from `main`.

| Input | Values | Default | Effect |
|---|---|---|---|
| `target` | `staging`, `prod`, `shared` | `prod` | which logins and databases (research.md R6) |
| `proof` | boolean | `false` | after the run, run `playbooks/databases-proof.yml` for the same target (R10) |
| `drill` | `none`, `postgres-down` | `none` | `postgres-down` (target `prod` only) stops the `postgres` container for SC-009; `none` starts it again |
| `search_logs` | boolean | `false` | a last job, `search`, in the same environment: decrypt the target's password files in memory, read the admin login, download the logs of the repository's runs of the last 30 days, search them and the repository for every value, print only counts (SC-007) |

| Job | Environment | Queue | Does |
|---|---|---|---|
| `preview` | `staging` | `servers-prod` | `scripts/run-playbook.sh staging playbooks/databases.yml --check --diff --extra-vars scope=<target>`; reads the admin login, no age key |
| `apply` | `<target>` (owner approves `prod` and `shared`) | `servers-prod` | `scripts/run-playbook.sh <target> playbooks/databases.yml --diff`, with that environment's `SOPS_AGE_KEY`; run report in the job summary; then the proof if asked |

The proof that dev and uat cannot connect is not here: it is part of the existing `connect` workflow (below), which
already runs per target with that target's own credentials.

## Workflow `.github/workflows/connect.yml` (changed)

`playbooks/connect.yml` gains one play for targets on the `uat` and `dev` server sets: from the server, a TCP
connection to `10.10.2.20:3306` and to `prod_private_addresses.workers` on 5432, each with a 10-second limit. Either
answering fails the run. No secret is involved.

## Playbook `playbooks/databases.yml`

1. Import `expected-servers.yml`.
2. On `localhost`: refuse a target outside `staging`, `prod`, `shared`, `uat`; a check-mode run (preview, drift) may
   name `scope` (`for` is a Jinja keyword) to say which target's view to show, or `all`.
3. On `localhost`, not with target `uat`, `no_log`: read `pons-mysql-admin` (`scripts/read_secret.py prod
   pons-mysql-admin`); assert `username` and `password` are present. Not in check mode: decrypt every file in
   `secrets/<target>/` with `community.sops.load_vars`, `no_log`; assert each expected login has a 40-character
   password (FR-024), else stop before any change and name the missing file.
4. With target `uat`: make throwaway passwords in memory for `ai_prod` and `ai_staging`.
5. Read network facts on every server (the private addresses).
6. On `workers`, `become`: role `databases`:
   - packages `python3-pymysql`, `python3-psycopg2` (also on `app`, for the proof);
   - target `prod` or `uat`: the Compose project `databases` (files, `pg_hba.conf`, compose up, wait for
     `pg_isready`), the expected-container file;
   - the PostgreSQL databases, the `vector` extension, logins, `CONNECTION LIMIT`, rights, for this target;
   - not `uat`: the MySQL databases, logins, rights, caps for this target; check `max_connections` (R13);
   - report logins and databases unknown or "kept, not listed";
   - check every login of this target logs in (FR-031).
7. Check mode (preview and `drift`): compare all targets' databases, logins and rights with the data model; each
   difference is one changed task named after it; no password is read or compared.

Every task that touches a password or the admin login is `no_log: true`; templates holding one are `diff: false`.

## Checks addition: `scripts/databases_diff.py`

Run by `scripts/checks.sh` on a pull request. Builds the data model (databases, logins, rights) from
`environments/products.yml` on `main` and on the branch, and writes the difference to the job summary as
"Databases this change adds". Offline: reads no secret, reaches no server (SC-008).

## Playbook `playbooks/databases-proof.yml`

| Target | From | Does | Expects |
|---|---|---|---|
| `staging`, `prod`, `shared` | `app` and `workers` | as each login of the target: create, insert, select, drop `pons_proof` in its own database; then open every other database on both engines | own: success; others: refusal (MySQL error 1044/1045, PostgreSQL "no pg_hba.conf entry" or "permission denied") |

The job summary is a table of login, database and result. No value is printed. A pair that succeeds where it should
be refused fails the run.

## Secret handling

| Value | From | In the run | On the server |
|---|---|---|---|
| MySQL admin login | vault `pons-mysql-admin` | `no_log` fact | never written |
| App, service and read-only passwords | `secrets/<target>/**` | `no_log` facts | inside MySQL and PostgreSQL only (as their hashes) |
| Metrics passwords | `secrets/prod/*/metrics.sops.yaml` | read by the monitoring run, `no_log` | `/opt/pons/monitoring/databases/{mysql,postgres}.dsn`, mode 0600 root, `diff: false` |
| PostgreSQL administrator | none | socket as root | socket folder mode 0700 |
