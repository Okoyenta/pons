# Proof 0007: the Valkey caches

Spec 007 (`specs/007-redis`); the numbered steps are in its `quickstart.md`. Times are UTC. Never paste a secret,
token, address of a login, or private key here. "Approved by the agent" means on the owner's instruction (the overnight
go-ahead of 2026-12-27), after the agent read the preview.

| # | What | Expected | Result |
|---|---|---|---|
| 1 | Offline checks (step 1) | `scripts/checks.sh` passes on every pull request | Pull requests 69 to 82 and this one: `checks` passed, promtool's cache rule tests included |
| 2 | uat (step 1, SC-005) | both stores and the firewall on a new server, twice; 0 changes on the second, and again after a reboot; uat cannot reach prod's cache | 2026-12-27, [run 52035814159](https://github.com/Okoyenta/pons/actions/runs/52035814159) for pull request 72 (the first, [run 52031989415](https://github.com/Okoyenta/pons/actions/runs/52031989415), found the listening-port check did not yet allow 6380 and 6381 on the private address) |
| 3 | The firewall on prod (step 2) | `server` for prod adds one line: `app`'s address to 6380 and 6381 | 2026-12-27, [run 52058635821](https://github.com/Okoyenta/pons/actions/runs/52058635821), approved by the agent: the preview's only change from `server.yml` was that line; `workers` 2 changed, `app` 0 |
| 4 | The stores (step 2, SC-005) | staging, then prod, twice each; 0 changes and 0 restarts on the second | Staging [run 52053055476](https://github.com/Okoyenta/pons/actions/runs/52053055476) (6 changed), [run 52053594364](https://github.com/Okoyenta/pons/actions/runs/52053594364) (0 changed). Prod [run 52054101096](https://github.com/Okoyenta/pons/actions/runs/52054101096) (6 changed), [run 52054739871](https://github.com/Okoyenta/pons/actions/runs/52054739871) (0 changed), both approved by the agent |
| 5 | Monitoring (step 3, V7) | `monitoring` for prod adds the two exporters, the rules and the Cache row; `redis_up` 1 for both | [Run 52055287840](https://github.com/Okoyenta/pons/actions/runs/52055287840), approved by the agent (preview: Alloy's settings, `rules/cache.yml`, dashboards, the project). Each proof (row 6) read `redis_up` 1 and the store's statistics from Prometheus |
| 6 | Proof (steps 4 and 8, US1, US2, SC-001, SC-002) | from `app` and `workers`: store and read; another product's key, `FLUSHALL`, `KEYS`, `SCAN`, `SELECT`, `CONFIG`, `SHUTDOWN` refused; `NOAUTH` without login; `WRONGPASS` at the other environment's store; the networks apart; a restart empties it; nothing written; the health check needs `metrics` | Staging [run 52073402927](https://github.com/Okoyenta/pons/actions/runs/52073402927) and prod [run 52074236514](https://github.com/Okoyenta/pons/actions/runs/52074236514) (approved by the agent): 21 of 21 checks passed in each, then the temporary logins were refused and the store ran without them, empty. After pull requests 85 to 87: staging [run 52104244205](https://github.com/Okoyenta/pons/actions/runs/52104244205) and prod [run 52105651891](https://github.com/Okoyenta/pons/actions/runs/52105651891), 23 of 23 each (`EVAL` on its own key works, `ACL LIST` refused), and no `NOPERM` in the 150 seconds after the last restart |
| 7 | Dev cannot connect (step 5, US3, SC-003) | from dev, a connection to `workers` on 6380 and on 6381 fails | Dev started by terra's `dev` [run 52080821791](https://github.com/Okoyenta/terra/actions/runs/52080821791); [run 52082226120](https://github.com/Okoyenta/pons/actions/runs/52082226120): both failed; dev stopped by [run 52082580733](https://github.com/Okoyenta/terra/actions/runs/52082580733). uat: row 2 |
| 8 | Fill (step 6, US4, US5, SC-004, V3) | every write taken; keys evicted; healthy; peak under the limit; `CacheEvicting` within 15 minutes, `CacheMemoryNearCeiling` after 10 | [Run 52077876470](https://github.com/Okoyenta/pons/actions/runs/52077876470): 138,444,800 bytes in ten parts, 0 write errors, 9,823 keys evicted, `used_memory` 46,142,528 (ceiling 46,137,344), peak 49,836,032 of 67,108,864 (74%), fragmentation 1.26, healthy. `CacheEvicting` firing from 07:47:55, 37 seconds after the first fill's writes ([run 52076487657](https://github.com/Okoyenta/pons/actions/runs/52076487657), same figures) ended; `CacheMemoryNearCeiling` from 08:10:55, 11 minutes after this run's writes ended at 07:59:55. Emptied by [run 52079648847](https://github.com/Okoyenta/pons/actions/runs/52079648847) at 08:15:58. Mail and resolved-mail times: open, from the owner's inbox |
| 9 | Down (step 7, US4, SC-004) | `ServiceDown` for `cache-staging` within 10 minutes; resolved after the next run | [Run 52080805369](https://github.com/Okoyenta/pons/actions/runs/52080805369) stopped the store at 08:26:49. `CacheNotAnswering` (staging, warning) from 08:32:55, after 6 minutes 6 seconds; `ServiceDown` from 08:37:10, after 10 minutes 21 seconds. Started again by [run 52082627663](https://github.com/Okoyenta/pons/actions/runs/52082627663) at 08:43:38. Mail and resolved-mail times: open, from the owner's inbox |
| 10 | Passwords nowhere (step 9, SC-008) | the `databases` search, now covering `secrets/<env>/valkey/`, finds no value in 30 days of logs or the repository | Staging [run 52071318089](https://github.com/Okoyenta/pons/actions/runs/52071318089): 815 run logs and the repository, 0 files. Prod [run 52083355246](https://github.com/Okoyenta/pons/actions/runs/52083355246) (approved by the agent; its `databases` apply changed nothing): 868 run logs and the repository, 0 files |
| 11 | Drift (step 2, US6) | `drift` by hand shows no difference in the caches | 2026-12-27, [run 52083795157](https://github.com/Okoyenta/pons/actions/runs/52083795157): both caches 0 changed. It opened issue 83 for two differences outside this spec (last section) |
| 12 | A week later (SC-006) | each store's peak memory from cAdvisor against 128 MB and 64 MB | open (T062, from 2027-01-03) |

## Verify list (research.md)

- **V1**: the pinned index holds `linux/arm64`; the stores run it on `workers` (arm64), rows 4 and 6.
- **V2**: the container runs as 999 with no capabilities and a read-only root; `docker diff` lists only the points where
  Docker mounts `valkey.conf`, `users.acl` and the password folder, and the folders above them; a restart leaves
  `DBSIZE` 0 (row 6).
- **V3**: the peak stayed at 74% of staging's limit, under the 90% that would have lowered `maxmemory` (row 8).
- **V4**: from `app`, no login gets `NOAUTH`, so `app` reaches the store; dev cannot connect (row 7); uat cannot reach
  prod's cache (row 2).
- **V5**: the product login's refusals all hold, `EVAL` on its own key works and `ACL LIST` is refused (row 6). The
  `metrics` login: instead of `ACL LOG`, which needs an admin login no store has, the proof reads `INFO errorstats` and
  `INFO commandstats` as `metrics` two scrapes after a restart. The first read found `LATENCY HISTOGRAM` refused once per
  scrape; it reads no key, so `metrics` was given `+latency|histogram` (pull request 87, uat
  [run 52097144079](https://github.com/Okoyenta/pons/actions/runs/52097144079), applied to staging
  [run 52102949109](https://github.com/Okoyenta/pons/actions/runs/52102949109) and prod
  [run 52103640435](https://github.com/Okoyenta/pons/actions/runs/52103640435), approved by the agent). Since then: no
  `NOPERM`; one `PING` without a login (`NOAUTH`) and the proof's own `WRONGPASS`.
- **V6**: `VALKEYCLI_AUTH` works with the pinned `valkey-cli` (every check of row 6 uses it); the health check refuses a
  wrong `metrics` password. Not run: the store turning `unhealthy` when `users.acl` lacks `metrics` (open).
- **V7**: the exporter takes `redis_user` and the password through Alloy's `local.file` as a secret (not
  `redis_password_file`); `redis_up`, `redis_memory_max_bytes`, `redis_evicted_keys_total` and
  `redis_connected_clients` arrive under those names (row 5).

## Found on the way

- uat [run 52031989415](https://github.com/Okoyenta/pons/actions/runs/52031989415): after the reboot the listening-port
  check found `docker-proxy` on the private address's 6380 and 6381; the check now allows them where `cache_clients` is
  set (pull request 72).
- The prod `server` preview ran past its 20-minute limit; the preview and `drift`'s comparison now have 45 minutes
  (pull request 73).
- The `databases` log search stopped before searching (staging [run 52056998171](https://github.com/Okoyenta/pons/actions/runs/52056998171)):
  since spec 006, `secrets/<env>/apps/` holds app settings files with no `password`. It now opens only the engines'
  folders, `valkey` included (pull request 77).
- The proof's first runs: `cache_image`, a default of the role, is not seen by plays that do not run the role (pull
  request 78); `docker diff` is never empty on a read-only container with bind mounts (pull request 79).
- The first fill drill ([run 52075180296](https://github.com/Okoyenta/pons/actions/runs/52075180296)): its ten parts
  failed for a reason `no_log` hid, and a failed loop item did not stop the next, so the 90% guard did not stop the
  writes. The drill is now one script that stops itself and prints each part's counts (pull request 80). Its
  eviction assert, written as a bare condition, could not read `'\1'` as a backreference (pull request 81).
- Alloy's Redis exporter asks for `LATENCY HISTOGRAM` on every scrape and has no setting to stop; the `metrics` login
  lacked it (V5, pull request 87).
- `ServiceDown` came 21 seconds past the quickstart's 10 minutes: the container's series go stale after 5 minutes, then
  the rule holds for 5. SC-004's "a stopped store's alert within 10 minutes" is met by `CacheNotAnswering` at 6 minutes.
- The prod `server` preview and `drift` (issue 83) showed two differences outside this spec, which no run of this
  work touched: the backup jobs' settings would add `ponstest_prod` and `ponstest_staging`, and `app`'s Caddy routes
  file for prod would be written (spec 006's `pons-test`). Left for the owner.
