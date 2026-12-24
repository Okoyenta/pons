# Contract: `pons-backup` on `workers`

One Python 3 script (standard library only; Ubuntu 24.04's `python3`), installed by the `backups` role at
`/usr/local/sbin/pons-backup`, run as root by systemd or by a playbook. Its pure parts (row counting, names, manifest,
refusal rules) are importable and tested in `tests/test_pons_backup.py`.

## Commands

| Command | Started by | Does |
|---|---|---|
| `pons-backup dump <job>` | `pons-backup-<job>.service` | Dumps each database of `/etc/pons/backups/<job>.json`, counts rows, compresses, stores copy and manifest, reports (research.md R3, R4, R6) |
| `pons-backup dump <job> --rehearse-failure` | `backups` workflow, `start: postgres-staging-failure` | As above, but fails after the first dump and before any upload: nothing stored, `/fail` sent (R16) |
| `pons-backup drill` | `pons-backup-restore-drill.service`; `backups` workflow `start: restore-drill` | research.md R8 |
| `pons-backup restore --database <db> --into <target db> [--copy <name\|latest>] [--login <name> --login-file <path>] [--check-only]` | `playbooks/restore.yml` | research.md R9; refuses per the rules below. Into a database of the model, as its own login from the file the playbook wrote; `--check-only` (the preview) prints the copy's manifest and the rules' answer, and restores nothing |
| `pons-backup list <job>` | runbook, by `restore` preview | Prints the copies of a job's databases in its store: name and age |

Every command takes the lock `/run/pons-backup.lock` (waits up to 2 hours), and works in `/var/lib/pons-backup/work/`,
which it empties at the end, success or failure.

Every command ends 10 minutes before the server's next daily reboot (`reboot`, FR-007 and SC-007). It does not start
with less than 15 minutes left (exit 3), waits for the lock only as long as that leaves 15 minutes, and a run still going
at the deadline stops: the databases not yet stored count as failed and the job reports failure. A copy is uploaded only
whole, so a stopped run leaves nothing half made in a store. Error lines show no quoted value (FR-028).

## Exit codes

`0` success; `1` a database failed (the others were still stored); `2` wrong usage or configuration (nothing done);
`3` refused (a restore rule, a name that exists, no room, too close to the reboot); `4` the lock was not free in time.

## What it prints

To the journal, one line per step: job, database, step, result, bytes, rows in total, seconds. Never a row of data, a
password, a key, an address, or the store's endpoint with credentials. Errors from a client are passed through a filter
that keeps the client's error code and first line only (the same rule as spec 004's MySQL errors).

## Restore rules (`restore`)

A restore is refused (exit 3) unless all of these hold:

1. The copy's environment matches the target's side: a copy from the prod store (prod databases and `keycloak`) only into
   `<db>_drill` or a prod or shared database of the model; a staging copy only into a staging database of the model.
   Never a prod copy into staging, nor the other way round (FR-018).
2. The target database is that copy's scratch database, or a model database that holds no table and no view (FR-017).
3. The copy's SHA-256 matches its manifest, and the restored database then passes the drill's check (tables and row
   counts equal the manifest's).
4. There is room (research.md R8 step 3).

## Job configuration (`/etc/pons/backups/<job>.json`)

```json
{
  "job": "mysql-prod",
  "engine": "mysql",
  "environment": "prod",
  "credentials": "/etc/pons/backups/prod",
  "store": "ai-backups-prod",
  "heartbeat": "mysql_prod",
  "databases": ["lumen_prod", "keycloak"],
  "image": "mysql:8.4@sha256:…",
  "rclone_image": "rclone/rclone:…@sha256:…",
  "host": "10.10.2.20",
  "port": 3306,
  "network": "bridge",
  "reboot": "04:30",
  "restorable": ["lumen_prod", "keycloak"]
}
```

`restorable`: the model's databases of the copy's side that a restore may fill (contracts "Restore rules", rule 1).
`network`: the PostgreSQL jobs' is `databases_default`, the AI database's own, with `host` `postgres`. On uat, `store` is
a path and `store_mount` the folder that holds it. `reboot`: the server's `reboot_time` (UTC); the drill's settings carry
it too.

No secret is in this file. The repository check holds that each job's `credentials` folder is its own environment's
(`keycloak`'s job is prod's).

## Containers it starts

`docker run --rm --memory 256m --network <bridge or databases_default> --env-file <env>/store.env | --volume
<env>/mysql.cnf:/run/pons/my.cnf:ro ...`. Passwords reach the client through a mounted option file (`mysql
--defaults-extra-file`) or `PGPASSFILE`, and store keys through `--env-file`: never as arguments.

## Heartbeat calls

`GET <address>` after success; `GET <address>/fail` after a failure; 10-second timeout, 3 tries. The address is read from
`<env>/heartbeat-<key>` inside the process. On uat there is no file: the job logs "no heartbeat on uat" and succeeds; on
`prod` and `staging` a missing file is a configuration error (exit 2) before anything is dumped.
