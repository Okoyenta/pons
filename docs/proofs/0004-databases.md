# Proof 0004: databases and logins

Spec 004 (`specs/004-databases`); the numbered steps are in its `quickstart.md`. Times are UTC. Never paste a secret,
token, address or private key here. "Approved by the agent" means on the owner's instruction, after the agent read
the preview.

| # | What | Expected | Result |
|---|---|---|---|
| 1 | Passwords (step 1) | 11 files for `lumen`, encrypted with public keys only, `check_secrets.py` passes | 2026-12-21, pull request 28, made by the `passwords` workflow. MySQL refused that form (row 6), so its six files were made again with `renew: mysql` ([run 50937103504](https://github.com/Okoyenta/pons/actions/runs/50937103504), pull request 31) before any MySQL login existed |
| 2 | The firewall (PR 1) on prod | only `workers`' rules change | 2026-12-21, `server` [run 50872326374](https://github.com/Okoyenta/pons/actions/runs/50872326374), approved by the agent: 2 changes on `workers` (rules written and loaded), all checks passed |
| 3 | PR 4 on uat (step 2) | the AI database set up twice, 0 changes on the second and after the reboot | 2026-12-22, [run 50890534546](https://github.com/Okoyenta/pons/actions/runs/50890534546) on a new uat: passed and counted for the merge. Two earlier runs found real faults (see "Found on the way") |
| 4 | dev and uat cannot connect (step 5, SC-006) | no answer from the managed MySQL or the AI database | `connect` for uat ([run 50872317239](https://github.com/Okoyenta/pons/actions/runs/50872317239)) and dev ([run 50876730557](https://github.com/Okoyenta/pons/actions/runs/50876730557), dev started and stopped through terra): "no answer within 10 seconds" from both, as required |
| 5 | `databases` for prod (step 3) | the AI database on `workers`; `lumen_prod`, `backup_prod`, `metrics` on MySQL; every login logs in | 2026-12-22, five runs, approved by the agent (see "Found on the way"). [Run 50942321494](https://github.com/Okoyenta/pons/actions/runs/50942321494): 0 changes, every login logged in, "Every login and database is in the repository" |
| 6 | `databases` for staging, then shared, twice each (SC-005) | 0 changes on the second | 2026-12-23. Staging: [run 51365528962](https://github.com/Okoyenta/pons/actions/runs/51365528962) 12 changes, [run 51367140090](https://github.com/Okoyenta/pons/actions/runs/51367140090) 0. Shared: [run 51369080228](https://github.com/Okoyenta/pons/actions/runs/51369080228) 3 changes, [run 51371044891](https://github.com/Okoyenta/pons/actions/runs/51371044891) 0. Each login logged in |
| 7 | `monitoring` (step 3) | both engines up | 2026-12-23, [run 51378291846](https://github.com/Okoyenta/pons/actions/runs/51378291846) after pull request 36: `mysql_up` 1 and `pg_up` 1 on `workers` |
| 8 | Refusals (step 4, SC-001 to SC-004) | every case as the model says, from `app` and `workers` | 2026-12-23, `proof: true`, all pass. Prod [run 51388562997](https://github.com/Okoyenta/pons/actions/runs/51388562997): 36 cases. Staging [run 51397533950](https://github.com/Okoyenta/pons/actions/runs/51397533950): 24, every prod database refused. Shared [run 51400403429](https://github.com/Okoyenta/pons/actions/runs/51400403429): 6. `backup_prod` reads `keycloak` by design (shared data is in prod's backup) |
| 9 | `postgres-down` drill and undo (step 6, SC-009) | `[CRITICAL] DatabaseDown`, then resolved | 2026-12-23. [Run 51403712969](https://github.com/Okoyenta/pons/actions/runs/51403712969) stopped it at 18:20; the owner received `DatabaseDown` for postgres, since 18:25. [Run 51407239880](https://github.com/Okoyenta/pons/actions/runs/51407239880) started it again at 18:38, every login logged in |
| 10 | Adding a product (step 7, SC-008) | three files; the review table lists its databases, logins and rights | 2026-12-23, `passwords` with `product: probe` ([run 51431928101](https://github.com/Okoyenta/pons/actions/runs/51431928101)), pull request 40: two password files and one line of `products.yml`; the table lists `probe_prod` and `probe_staging`, their logins with caps 20 and 5, and four rights. Closed without merging, branch deleted |
| 11 | Logs (step 8, SC-007) | no password in any log or file | 2026-12-23, `search_logs: true` after pull request 37: prod 7 values ([run 51393923220](https://github.com/Okoyenta/pons/actions/runs/51393923220)), staging 5, shared 2, each including the administrator's; 0 files in 344 to 346 runs' logs and the repository. The first prod search searched 1 joined value and does not count |

`drift` compares the databases too since pull request 41 (`playbooks/databases.yml` in check mode, `scope=all`), on
production's servers only.

## Verify list (research.md)

- **V1**: MySQL.Free allows 200 connections (`mysql_global_variables_max_connections`); the caps and the
  administrator's reserve need 57. `dbadmin` may grant `PROCESS`, `REPLICATION CLIENT` and `SELECT` on
  `performance_schema` (`SHOW GRANTS` in run 50939776210), but may not revoke rights on `*.*`: see pull request 32.
- **V2**: `REQUIRE SSL` stays deferred to brief 7; pons's connections use TLS without checking the certificate.
- **V3**: the proofs pass from `app` (10.10.1.0/24) and from `workers` (the collector over 127.0.0.1); `pg_hba.conf`'s
  two networks are enough.
- **V4**: the pgvector image runs on `workers` (arm64).
- **V5**: logins are made by `CREATE USER IF NOT EXISTS`, never by `mysql_user` (pull request 29); second runs report 0
  changes on every target.
- **V6**: measured as the container's working set (`container_memory_working_set_bytes`), which is what the limit
  holds: 88 MB of 192 MB on `workers` and 64 MB on `app` on 2026-12-23, 2 hours after the exporters started. The
  week's peak closes it on 2026-12-30 (row S1).

## Still open

| # | What | When | Task |
|---|---|---|---|
| S1 | A week's peaks of `max_over_time(container_memory_working_set_bytes{service=~"postgres\|alloy"}[7d])`: `postgres` within 1 GB, Alloy within 192 MB on both servers. On 2026-12-23: `postgres` 37 MB, Alloy 88 MB on `workers` | 2026-12-30, 7 days from 2026-12-23 20:59 UTC: `postgres` 102.3 MiB of its 1 GiB; Alloy 162.6 MiB on `workers` and **191.3 MiB on `app`** of their 192 MiB (`container_spec_memory_limit_bytes` 201326592). Within the limits, but Alloy on `app` with no margin: its peak came at 04:27 on 2026-12-26, 27 minutes after `app`'s 04:00 update reboot started it, and it stayed at 175 to 186 MiB that morning and about 177 MiB on 2026-12-28; 134 MiB now. It was not restarted in the week (started 2026-12-26 04:00:32), so it was never stopped for memory. Follow-up: raise Alloy's limit (owner's decision) | T077 |

Alloy's `process_resident_memory_bytes` (272 MB on `workers`, 245 MB on `app`) is above its limit and is not a fault.
Its Go runtime holds 96 MB from the system (`go_memstats_sys_bytes`; heap in use 56 MB), close to the container's
working set of 88 MB. The rest of the resident figure is Alloy's program file mapped into memory: file cache the
kernel can drop and read again, not memory Alloy allocated. Measure Alloy by its working set, never by its resident
size.

## Found on the way

- **uat, PR 4.** [Run 50874236247](https://github.com/Okoyenta/pons/actions/runs/50874236247): `community.postgresql`
  5 has no `db` parameter (now `login_db`); reading the module source also found `as_single_query` gone and a
  `mysql_user` setting that would have emptied passwords on a second run. [Run 50882697497](https://github.com/Okoyenta/pons/actions/runs/50882697497):
  after the reboot, the server check flagged `docker-proxy` on uat's private address port 5432; it is now allowed
  where the AI database runs.
- **The managed MySQL was stopped.** [Run 50903931311](https://github.com/Okoyenta/pons/actions/runs/50903931311) set
  up the AI database, then got "No route to host" from 10.10.2.20. OCI had stopped the idle free system; the owner
  started it in the console (terra's runbook `mysql-unreachable`).
- **Its password policy.** [Run 50934355527](https://github.com/Okoyenta/pons/actions/runs/50934355527) made
  `lumen_prod`; MySQL then refused all three logins. `validate_password` asks for special characters, as terra's
  administrator password has. Pull request 30 makes passwords with two of each kind (`-_.~` as specials) and shows
  MySQL's refusal without the query; pull request 31 made the MySQL files again.
- **Its administrator.** [Run 50937877753](https://github.com/Okoyenta/pons/actions/runs/50937877753) made the
  logins, then MySQL refused `REVOKE ALL ON *.*` for `metrics` (error 3879). Pull request 32 only adds server-wide
  rights and lists them each run.
- **The last check.** [Run 50939776210](https://github.com/Okoyenta/pons/actions/runs/50939776210) failed on a filter
  of the login check and reported Oracle's own logins as unknown: pull request 33.
- **Previews of a new target.** [Run 51363228238](https://github.com/Okoyenta/pons/actions/runs/51363228238): the
  staging preview could not connect to `ai_staging`, which a preview does not make. Pull request 35.
- **Alloy did not start.** [Run 51372884884](https://github.com/Okoyenta/pons/actions/runs/51372884884) wrote the
  connection strings with a trailing newline, which neither exporter parses; `workers` sent no metrics or logs from
  about 15:55 to 16:44. Pull request 36.
- **Containers never had metrics.** The `ServiceDown` mail during the drill listed every container on `workers`.
  Prometheus held no `container_*` series since its data began (2026-12-21); Alloy's log said cAdvisor could not dial
  `/run/containerd/containerd.sock`. Pull request 39 mounts it; [run 51425598620](https://github.com/Okoyenta/pons/actions/runs/51425598620)
  brought container metrics from both servers, and only `Watchdog` fires. This was a spec 003 fault: its `ServiceDown`
  drill (proof 0003, row 11) used a made-up service, which no metric of a real container could have shown.
- **Grafana's password.** The owner no longer had it; pull request 38 set a new one the agent never saw
  ([run 51416929792](https://github.com/Okoyenta/pons/actions/runs/51416929792)).
