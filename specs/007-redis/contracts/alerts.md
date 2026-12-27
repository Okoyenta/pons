# Contract: metrics and alerts for the stores

## Metrics kept

Scraped by Alloy's embedded Redis exporter every 60 s per store, on `127.0.0.1:<port>` (Alloy runs in the host's
network), as `metrics` with its password read by `local.file` as a secret. Labels added `job="cache"`, `env` (`prod`
or `staging`: the label every other rule and dashboard uses, not `environment`), `server` (`workers`),
`service="valkey"`. Alloy watches a store only once its metrics password file exists. Kept, all others dropped:

`redis_up`, `redis_uptime_in_seconds`, `redis_memory_used_bytes`, `redis_memory_max_bytes`,
`redis_mem_fragmentation_ratio`, `redis_evicted_keys_total`, `redis_expired_keys_total`, `redis_connected_clients`,
`redis_blocked_clients`, `redis_rejected_connections_total`, `redis_keyspace_hits_total`, `redis_keyspace_misses_total`,
`redis_commands_processed_total`, `redis_db_keys` (label `db`, only `db0`).

No key names and no per-command series. Names to be confirmed against the pinned Alloy (research V7).

## Alerts (`roles/monitoring/files/rules/cache.yml`)

| Alert | Expression (sketch) | For | Severity | Runbook |
|---|---|---|---|---|
| `ServiceDown` (existing) | expected `cache-<env>`/`valkey` not running | as spec 003 | critical | `service-down` (gains a cache paragraph) |
| `ServiceRestarting` (existing) | as spec 003 | as spec 003 | warning | `service-restarting` |
| `CacheNotAnswering` | `redis_up{job="cache"} == 0` | 5m | critical (prod), warning (staging) | `cache-not-answering` |
| `CacheMemoryNearCeiling` | `redis_memory_used_bytes / redis_memory_max_bytes > 0.9` | 10m | warning | `cache-memory-near-ceiling` |
| `CacheEvicting` | `increase(redis_evicted_keys_total[15m]) > 0` | 0m | warning | `cache-evicting` |

Each carries `env` in its labels and summary, and `runbook` in its annotations. `CacheEvicting` resolves 15
minutes after evictions stop. Tests in `roles/monitoring/files/rule-tests/cache.test.yml`, run by `promtool` in the
checks: each alert fires on sample data that should fire it, and does not on data just under its threshold.

## Runbook entries (`docs/runbook.md`)

`cache-not-answering`, `cache-memory-near-ceiling`, `cache-evicting` (which product: the store keeps no per-product
count, so compare the products' own metrics and recent releases with the memory curve; raise the ceiling only by a
budget change), `cache-password-rotate`, `cache-product-add`,
`cache-product-remove`, `cache-needs-persistence` (what to tell fabrica; a new spec), and a cache paragraph in
`service-down`.

## Dashboard

`overview.json` gains a "Cache" row: memory used against ceiling, evictions per minute, connected clients, hit ratio,
per environment.
