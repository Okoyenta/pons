# Proof 0005: nightly backups and the restore drill

Spec 005 (`specs/005-backups-restore`); the numbered steps are in its `quickstart.md`. Times are UTC. Never paste a
secret, token, address or private key here. "Approved by the agent" means on the owner's instruction, after the agent
read the preview.

| # | What | Expected | Result |
|---|---|---|---|
| 1 | Offline checks (step 1) | `scripts/checks.sh` passes on every pull request | Pull requests 44, 45, 46 and 47: `checks` passed, promtool's rule tests included |
| 2 | uat (step 2, SC-006, SC-011) | the jobs installed twice, 0 changes on the second; copies in both stores; a job with one missing database stores the rest and reports failure; the drill restores and leaves no scratch database; "one lost database" restored with its rows, a second restore refused | 2026-12-24, [run 51563154564](https://github.com/Okoyenta/pons/actions/runs/51563154564) on a new uat: passed and counted for pull request 45. `ai_staging` stored with 1,000 rows and restored with 1,000. Pull request 47: [run 51593089536](https://github.com/Okoyenta/pons/actions/runs/51593089536), passed. Two earlier runs found real faults (see "Found on the way") |
| 3 | Drill logins (step 3) | `drill_prod` on both engines; may make and drop `<db>_drill` only | 2026-12-24, pull requests 44 and 46, then `databases` for prod: [run 51543412741](https://github.com/Okoyenta/pons/actions/runs/51543412741) (four `pg_hba.conf` lines, the AI database restarted), [run 51543560110](https://github.com/Okoyenta/pons/actions/runs/51543560110) 0 changes. [Run 51571326126](https://github.com/Okoyenta/pons/actions/runs/51571326126): `vector` in `template1` (research V4a), the one expected change |
| 4 | Install the jobs (step 4, SC-012) | staging, then prod, twice each; 0 changes on the second | 2026-12-24, approved by the agent. Staging [run 51573240290](https://github.com/Okoyenta/pons/actions/runs/51573240290), then [run 51574602383](https://github.com/Okoyenta/pons/actions/runs/51574602383) 0 changes. Prod [run 51575824522](https://github.com/Okoyenta/pons/actions/runs/51575824522) (prod's files only), then [run 51577169917](https://github.com/Okoyenta/pons/actions/runs/51577169917) 0. `monitoring` [run 51578346059](https://github.com/Okoyenta/pons/actions/runs/51578346059): the rules, panels and five timers as watched units. Pull request 47's script and `reboot` field: staging [51601819090](https://github.com/Okoyenta/pons/actions/runs/51601819090), [51603323488](https://github.com/Okoyenta/pons/actions/runs/51603323488) 0; prod [51604922946](https://github.com/Okoyenta/pons/actions/runs/51604922946), [51628115003](https://github.com/Okoyenta/pons/actions/runs/51628115003) 0 |
| 5 | First night (step 5, SC-001, SC-007) | every database's copy and manifest in the right store before 04:00; four successes | open (T054) |
| 6 | Outside checks switched on (FR-012) | terra's owner told of the first reports | open (T055) |
| 7 | The stores' rules (step 6, SC-003, SC-004) | overwrite and delete refused on prod; the staging key refused 3 of 3 | open (T056) |
| 8 | The drill on prod (step 7, SC-002, SC-008) | every prod database restored and matching; 0 scratch databases left | open (T057) |
| 9 | Alerts (step 8, SC-005, SC-006) | a skipped job raises the outside alert within 30 hours; a rehearsed failure raises `BackupFailed` | open (T058) |
| 10 | Secrets nowhere (step 9, SC-009) | no store key or heartbeat address in any log, summary or file | open (T059) |
| 11 | A month later (step 10, SC-010) | the stores below 8 GB; each unit's peak memory | open (T064, from 2027-01-24) |

`drift` compares the backup jobs too, since pull request 49 (`playbooks/backups.yml` in check mode, `scope=all`, every
job of production's servers and the drill).

## Verify list (research.md)

- **V1**: the `mysql` 8.4.13 and `rclone` 1.76.1 images are pinned by digests whose index holds `linux/arm64`; both
  ran on uat (arm64).
- **V4** (PostgreSQL half) and **V4a**, **V5**: the drill restored `ai_prod` on uat as `drill_prod`. pgvector is not a
  trusted extension, so `drill_prod` could not create it; it is installed in `template1` instead.
- **V2**, **V3**, **V4** (MySQL half), **V7**, **V8**: open; settled by rows 5, 7 and 8.
- **V6**: open; settled by row 11.

## Found on the way

- uat run [51548659179](https://github.com/Okoyenta/pons/actions/runs/51548659179): Ansible evaluates a `default()`
  fallback even when it is not used, so the drill's unit read an engine it has none of. The units' task was split.
- uat run [51554043882](https://github.com/Okoyenta/pons/actions/runs/51554043882): both first copies failed, and the
  only line shown was rclone's notice that it had no settings file. The store folder did not exist yet. rclone now
  runs quietly, the error line is the one that names an error, and a missing folder counts as empty.
- pgvector's `vector.control` has no `trusted = true`: only a superuser may create it, so every drill of the AI
  database would have failed. Found by reading the file before the uat run; fixed in the `databases` role.
- `/speckit-converge` after the jobs went live: a client's error could quote a row's value into public run logs
  (FR-028), and a job waiting for the lock could still be running at `workers`' 04:30 reboot (FR-007). Both fixed in
  pull request 47.
- GitHub's runners twice failed to install an Ansible collection (a bad Galaxy cache answer) before reaching a server;
  a second start passed.
