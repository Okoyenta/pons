# Quickstart: proving backups and the restore drill

The runs that show the spec is met, in order. Each production step needs the owner's approval for that run, naming the
environment, the servers and what changes (Constitution, Agent Working Agreements). Results go into
`docs/proofs/0005-backups.md`.

## Prerequisites

- Spec 004 is live: the `backup_prod` and `backup_staging` logins exist on both engines.
- terra spec 013's six heartbeats exist, paused; the stores and their keys exist (terra proof 0008).
- `scripts/install-tools.sh checks && scripts/checks.sh` passes on the branch.

## 1. Offline checks (every PR)

`scripts/checks.sh`, which runs:

- `python -m unittest tests/test_pons_backup.py`: row counting on sample MySQL and PostgreSQL dumps (empty tables,
  partitions, strings holding `INSERT INTO`, `\.` or newlines), names, manifest, restore rules, failure paths (one
  database of two fails: exit 1, no report), no address or password in any output.
- `tests/test_backups_model.py`: every prod, shared and staging database is in exactly one job; jobs point only at their
  own environment's folder; `environments/replaced.yml` rules; scratch names; `drill` reserved.
- `tests/test_backups_no_delete.py`: no deleting command outside `backups-proof.yml` (research.md R15).
- `promtool test rules` on `backups.test.yml`; the workflow queue test.

Expected: all pass.

## 2. uat (before merging the role)

Start terra's `uat` workflow, then `scripts/uat-test.sh` from the branch (research.md R14). Expected:

- the two PostgreSQL jobs store a copy and manifest each in the local store; a second `backups` run reports 0 changes;
- with one listed database made missing on purpose, the job stores the other, exits 1 and reports nothing (SC-006);
- the drill restores `ai_prod` into `ai_prod_drill`, counts match, nothing left after (V4, V5);
- "one lost database": `ai_staging` dropped, made again by `databases`, filled by `restore`, checks pass (SC-011).

Link the run in the PR.

## 3. Drill logins (prod)

1. `passwords` with `drill_logins: true`: the PR sets `drill_logins: true` in `environments/backups.yml` and adds
   `secrets/prod/{mysql,postgres}/drill_prod.sops.yaml`, nothing else. Merge it.
2. `databases`, target prod (approval). Expected: preview shows two logins and one `pg_hba.conf` line; the run makes
   them; a second run reports 0 changes.

## 4. Install the jobs

1. `backups`, target staging: no approval. Then target prod: approval after the preview.
2. Expected: files and timers on `workers` as in [data-model.md](data-model.md); `systemctl list-timers 'pons-backup-*'`
   (through `connect`, read-only) shows five; a second run of each reports 0 changes (SC-012).
3. `monitoring` (approval) for the rules, dashboard row and expected timers.

## 5. First night (SC-001, SC-007)

The next morning, with `backups` `start: none` or the runbook's `pons-backup list`:

- prod store: one new `mysql/lumen_prod/…`, `mysql/keycloak/…`, `postgres/ai_prod/…` pair each;
- staging store: `mysql/lumen_staging/…`, `postgres/ai_staging/…`;
- none of either in the other store; every job's last success before 04:00 on the dashboard;
- each heartbeat reported once: tell terra's owner (runbook `backup-first-report`) for its check to be switched on.

## 6. The stores' rules (SC-003, SC-004)

`backups`, target prod, `proof: true` (approval). Expected table:

| Case | Expected |
|---|---|
| prod key: overwrite `proof/<ts>.txt` | refused (409) |
| prod key: delete `proof/<ts>.txt` | refused (409) |
| staging key: list prod store | refused |
| staging key: read `proof/<ts>.txt` | refused |
| staging key: write to prod store | refused |

## 7. The drill (SC-002, SC-008)

`backups`, target prod, `start: restore-drill` (approval). Expected: per database, restored and the same tables and row
counts as the manifest; 0 `*_drill` databases afterwards; live databases unchanged (spec 004's report shows no
difference); `restore_drill` reported; finished within an hour (V3).

## 8. Alerts (SC-005)

1. `backups`, target staging, `start: postgres-staging-failure`: `BackupFailed` mail within 1 hour; Better Stack shows a
   failure for `postgres_staging`; nothing new in the staging store.
2. `backups`, target staging, `drill: skip-postgres-staging` (once `postgres_staging`'s check is switched on): no run
   that night; `BackupLate` mail at 26 h; Better Stack's alert by 30 h after the last report. Then `drill: none`.

## 9. Secrets nowhere (SC-009)

`databases` for prod and staging with `search_logs: true`, which also searches the store keys and heartbeat addresses.
Expected: 0 found for every value.

## 10. A month later (SC-010)

The dashboard's store totals below 7 GiB (terra's 8 GB warning not raised); the first timer-started drill reported on
the 1st; the units' peak memory under 256 MB (V6). Update the memory budget with the measured peak.
