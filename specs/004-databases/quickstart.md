# Quickstart: proving the databases work

The order of the first rollout, and how each success criterion is shown. Every step that changes a server or a
database needs the owner's approval for that step (Constitution, Agent Working Agreements). Nothing here prints a
password; if one ever appears in a log, stop and follow `encryption-key-lost-or-exposed` and
`database-password-change`.

## Before

- `scripts/install-tools.sh checks && scripts/checks.sh` passes (Linux; Docker command in `README.md` on Windows).
- PR 1 merged, and the `server` workflow applied to prod (the firewall rule).
- PR 2 merged: the `passwords` workflow and the empty product list ([plan.md](plan.md), Delivery).

## 1. Generate the passwords (FR-012, SC-007)

Start `passwords` from `main` with `product: lumen`. Open the pull request (PR 3) from the link in the job summary.
It adds `lumen` to `environments/products.yml` and 11 new files: under `secrets/prod/`, `mysql/lumen_prod`, `mysql/backup_prod`,
`mysql/metrics`, `postgres/ai_prod`, `postgres/backup_prod` and `postgres/metrics`; under `secrets/staging/`,
`mysql/lumen_staging`, `mysql/backup_staging`, `postgres/ai_staging` and `postgres/backup_staging`; under
`secrets/shared/`, `mysql/keycloak`. Expect `checks` green, and the run log with paths only. Merge.

## 2. uat (FR-032, SC-005 for PostgreSQL)

Create uat (terra), run `server` from the branch of PR 4. `scripts/uat-test.sh` runs `databases.yml` with target
`uat` twice. The second run must report 0 changes. Then it reboots and checks that the AI database answers within
5 minutes (SC-010) and that the firewall admits only uat's own network.

## 3. Production runs, in this order

| Run | Expect |
|---|---|
| `databases`, target `prod` | the AI database server up; `lumen_prod`, `ai_prod`, the backup and metrics logins created; preview listed exactly these |
| `databases`, target `prod` again | 0 changes (SC-005) |
| `databases`, target `staging`, then again | created; then 0 changes |
| `databases`, target `shared`, then again | `keycloak` created; then 0 changes |
| `monitoring` | the collector on `workers` reads both databases; the `databases` dashboard shows both up |

## 4. Refusals (SC-001 to SC-004)

Run `databases` with `proof: true` for `prod`, `staging` and `shared`. Expect every own-database pair to succeed and
every other pair to be refused, in the summary's table. In the staging proof, every row against `lumen_prod`,
`keycloak` and `ai_prod` says refused (SC-003). The backup and metrics rows match data-model.md (SC-004).

## 5. dev and uat cannot connect (SC-006)

Start dev (`dev` workflow), run `connect` for `dev`; create uat, run `connect` for `uat`. Both report that MySQL and
the AI database gave no answer within 10 seconds.

## 6. Alerts (SC-009)

`checks` runs `promtool test rules` on `databases.test.yml`. With the owner's approval, run `databases` for `prod`
with `drill: postgres-down`, which stops the `postgres` container. Expect the `DatabaseDown` mail within 10 minutes.
Then run it with `drill: none`, which starts it again, and expect the resolved mail.

## 7. Adding a product (SC-008)

Start `passwords` with `product: probe` from `main`. The pushed branch changes one line of `environments/products.yml`
and adds `secrets/prod/mysql/probe_prod.sops.yaml` and `secrets/staging/mysql/probe_staging.sops.yaml`. Open the PR
and read the `checks` summary's "Databases this change adds" table (`scripts/databases_diff.py`, which compares the
data model of `main` and the branch, offline): only `probe_prod`, `probe_staging` and `backup_prod`'s and
`backup_staging`'s rights on them. Close it without merging, and delete the branch.

## 8. Logs (SC-007)

Run `databases` with `search_logs: true` for each of `prod`, `staging` and `shared`. The job decrypts that
environment's password files, plus the admin login, in memory. It downloads the logs of this repository's runs of
the last 30 days (`actions: read`), searches the files of the repository and the logs for every value, and prints
only counts. Expect 0 everywhere. No laptop sees a value.

## 9. After a week (SC-011)

Grafana: `postgres` below 1 GB; Alloy on `workers` below its 192 MB limit with the exporters added.
