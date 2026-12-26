# Quickstart: proving the stores (spec 007)

The proof of FR-025, recorded in `docs/proofs/0007-cache.md` with each run's link and result. Every run that changes a
server needs the owner's approval for that run (Constitution, Agent Working Agreements). Nothing here prints a password:
results are `pass`/`fail` and counts.

## Before

- Merged: the passwords change (engine `valkey`, `cache: []`), then the `passwords` workflow's pull request with the
  four `metrics` files (`secrets/{prod,staging}/valkey/metrics.sops.yaml`).
- The stores' pull request has passed its uat run (step 1) and is merged.
- `scripts/checks.sh` passes; `promtool test rules` passes `cache.test.yml`.

## 1. uat (before merge)

terra's `uat` workflow creates uat; then `scripts/uat-test.sh` runs `server.yml` (firewall) and `cache.yml` with
target `uat`: both stores on uat with throwaway passwords.

Expect: both containers healthy; a second run 0 changed; from uat itself to prod `workers`' private address port 6380,
`nc -z -w 5` fails (no route); the firewall test passes. uat is destroyed.

## 2. Set up staging, then prod

`cache` workflow, `target: staging`, then `target: prod` (owner approves after the preview).

Expect: preview shows the new project, the firewall rule and the expected-container file; apply healthy; `ss -ltn` on
`workers` lists 6380/6381 on `127.0.0.1` and the private address only. Run each again: **0 changed, 0 restarted**
(SC-005).

## 3. Monitoring

`monitoring` workflow, prod. Expect in Grafana: `redis_up` 1 for both environments, memory against ceiling, the
Cache row; no `NOPERM` in the stores' logs.

## 4. Store and read; refused across environments and products

`cache` workflow, `target: staging`, `proof: true`; then `target: prod`, `proof: true`.

The proof playbook adds `proofa` and `proofb` with passwords made in memory, restarts the store, and from a throwaway
`valkey-cli` container on `app` and on `workers` (via the private address):

| Check | Expect |
|---|---|
| `proofa`: `SET proofa:k v`, `GET proofa:k` on `app` and on `workers` | `OK`, `v` (SC-001: 4 of 4 over both runs) |
| `proofa` on `proofb:k`; `FLUSHALL`; `KEYS *`; `SCAN 0`; `SELECT 1`; `CONFIG SET maxmemory 0`; `SHUTDOWN` | `NOPERM` each |
| no login: `PING`, `GET x` | `NOAUTH` |
| this run's `proofa` password against the other environment's port | `WRONGPASS` (the other store has no such login with that password) |
| from a container on `cache-staging_default` to `cache-prod`'s container address, port 6379 | no connection (separate networks) |

Then the store is restarted without `proofa`/`proofb`. Expect: `AUTH proofa <password>` gets `WRONGPASS`, and the
health check is healthy.

## 5. dev cannot connect

`dev` workflow, start; `cache` proof's dev step: `nc -z -w 5 <workers private> 6380` and `6381` from dev. Expect: both
fail. `dev` workflow, stop. (SC-003)

## 6. Fill past the ceiling (staging)

`cache` workflow, `target: staging`, `drill: fill`. A temporary login writes 10 KB values under its prefix with
`valkey-benchmark` (`SETRANGE proofa:__rand_int__ 10239 x`) until three times `maxmemory` has been written.

Expect: every write `OK`; `evicted_keys` > 0; the store healthy; the container's peak memory under 64 MB (record it and
the fragmentation ratio; research V3); `CacheEvicting` within 15 minutes and `CacheMemoryNearCeiling` after 10, both by
mail (SC-004). Then `cache`, `target: staging` (no drill): restarted empty, both alerts resolve.

## 7. Down (staging)

`cache` workflow, `target: staging`, `drill: down`. Expect `ServiceDown` for `cache-staging`/`valkey` within 10 minutes
(SC-004). Then `cache`, `target: staging`: healthy, alert resolved.

## 8. Restart empties it

During step 4's runs, before the proof logins are removed: `proofa` writes `proofa:r`, the container is restarted
(`users.acl` unchanged, so `proofa` still logs in), then `GET proofa:r` is nil and `DBSIZE` is `0`.

## 9. Logs and memory

- The `passwords`, `cache`, `deploy` and `monitoring` runs' logs and summaries searched for every cache password (the
  `databases` workflow's search, extended to `valkey`): 0 found (SC-008).
- After a week: each store's peak memory from cAdvisor under 128 MB and 64 MB (SC-006); `workers`' planned total in the
  budget 56% (research R13).

## When a product arrives

Its `cache:` name by the `passwords` workflow; `cache: <name>` in staging's config; a staging `cache` run; the deploy.
Its first staging deploy shows the app storing and reading a key under its prefix; the proof records it as the first
product.
